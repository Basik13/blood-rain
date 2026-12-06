import os
import json
import csv
import time
import shutil
import requests
import ccxt
import numpy as np
import pandas as pd
from datetime import datetime, timezone, timedelta

TG_TOKEN = os.environ.get("TG_TOKEN", "")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "")
PORTFOLIO_FILE = "portfolio.json"
BACKUP_FILE = "portfolio.bak"
JOURNAL_FILE = "journal.csv"

START_BALANCE = 1000.0
MAX_SLOTS = 4
RISK_PER_DROP = 0.025
MAX_POS_CAP = 2.20
BASE_COST = 0.0009
MAX_SPREAD_PCT = 0.0015
MAX_FUNDING_COST = 0.0005
Z_THRESHOLD = 2.75
VOL_MULT = 1.45
MIN_BETA = 0.85
DISP_PERCENTILE = 45
MAX_HOLD_HOURS = 48.0
COOLDOWN_HOURS = 12.0
DAILY_KILL_PCT = -0.05

MSK = timezone(timedelta(hours=3))

def now_msk():
    return datetime.now(MSK)

def send_tg(text):
    if not TG_TOKEN or not TG_CHAT_ID:
        return
    try:
        r = requests.post("https://" + "api.telegram.org/bot" + TG_TOKEN + "/sendMessage", json={"chat_id": TG_CHAT_ID, "text": text, "parse_mode": "HTML"}, timeout=15)
        print("TG:", r.status_code)
    except Exception as e:
        print("TG ERR:", e)
def render_bar(val, max_val, length=6, fill="●", empty="○"):
    ratio = max(0.0, min(1.0, abs(val) / max_val))
    filled = int(round(ratio * length))
    return fill * filled + empty * (length - filled)

def calc_confidence(z_abs, vol_x):
    z_pts = min(65.0, max(0.0, (z_abs - 1.5) / 2.2 * 65.0))
    v_pts = min(35.0, max(0.0, (vol_x - 0.8) / 3.2 * 35.0))
    return int(round(z_pts + v_pts))

def load_state():
    default_state = {
        "balance": START_BALANCE, "peak_balance": START_BALANCE,
        "wins": 0, "losses": 0, "hot_hand": True,
        "positions": {}, "cooldowns": {},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "disp_floor_pct": 0.0, "btc_regime": "NEUTRAL", "radar_top": [], "last_update": ""
    }
    data = None
    if os.path.exists(PORTFOLIO_FILE):
        try:
            with open(PORTFOLIO_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            if os.path.exists(BACKUP_FILE):
                with open(BACKUP_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
    if isinstance(data, dict):
        for k, v in default_state.items():
            data.setdefault(k, v)
        return data
    return default_state

def save_state(state):
    if os.path.exists(PORTFOLIO_FILE):
        try:
            shutil.copyfile(PORTFOLIO_FILE, BACKUP_FILE)
        except Exception:
            pass
    with open(PORTFOLIO_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def log_journal(coin, z_val, conf, beta, hedged, status, pnl, note):
    file_exists = os.path.exists(JOURNAL_FILE)
    with open(JOURNAL_FILE, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if not file_exists:
            w.writerow(["time_msk", "coin", "z_score", "conf_pct", "beta", "hedged", "status", "pnl_usdt", "note"])
        w.writerow([now_msk().strftime("%d.%m %H:%M"), coin, round(z_val, 2), conf, round(beta, 2), "YES" if hedged else "NO", status, round(pnl, 2), note])
def get_exchange():
    ex = ccxt.okx({"enableRateLimit": True, "options": {"defaultType": "swap"}})
    ex.load_markets()
    return ex

def fetch_candles(ex, sym, limit=220):
    ohlcv = ex.fetch_ohlcv(sym, "1h", limit=limit)
    df = pd.DataFrame(ohlcv, columns=["t", "o", "h", "l", "c", "v"])
    return df.set_index(pd.to_datetime(df["t"], unit="ms"))

def fetch_funding_map(ex, symbols):
    rates = {}
    try:
        all_fr = ex.fetch_funding_rates(symbols)
        for sym, info in all_fr.items():
            rates[sym] = float(info.get("fundingRate") or 0.0)
    except Exception:
        pass
    return rates

def build_universe(ex, top_n=60):
    tickers = ex.fetch_tickers()
    ranked = []
    for sym, t in tickers.items():
        if not sym.endswith("/USDT:USDT") or sym.startswith("BTC/"):
            continue
        bid = float(t.get("bid") or 0)
        ask = float(t.get("ask") or 0)
        last = float(t.get("last") or 0)
        if bid <= 0 or ask <= 0 or last <= 0:
            continue
        if (ask - bid) / last > MAX_SPREAD_PCT:
            continue
        info = t.get("info") or {}
        vol_usdt = float(info.get("volCcy24h") or 0) * last
        if vol_usdt > 1_500_000:
            ranked.append((vol_usdt, sym))
    ranked.sort(reverse=True)
    return [s for _, s in ranked[:top_n]]

def analyze_symbol(df, btc_df):
    m = pd.DataFrame({
        "btc": btc_df["c"], "b24": btc_df["ema24"], "b72": btc_df["ema72"],
        "o": df["o"], "c": df["c"], "h": df["h"], "l": df["l"], "v": df["v"]
    }).dropna()
    if len(m) < 130:
        return None
    m["rb"] = np.log(m["btc"] / m["btc"].shift(1))
    m["ra"] = np.log(m["c"] / m["c"].shift(1))
    m["beta"] = (m["ra"].rolling(72).cov(m["rb"]) / m["rb"].rolling(72).var()).clip(0.35, 2.2).fillna(1.0)
    m["corr24"] = m["ra"].rolling(24).corr(m["rb"]).fillna(0.5)
    m["sp_ret"] = m["ra"] - m["beta"] * m["rb"]
    m["sp_win"] = m["sp_ret"].rolling(36).sum()
    mean_w = m["sp_win"].rolling(72).mean()
    std_w = m["sp_win"].rolling(72).std().replace(0, np.nan)
    m["z"] = (m["sp_win"] - mean_w) / std_w
    m["vol"] = m["sp_ret"].rolling(24).std().replace(0, np.nan)
    m["v_avg"] = m["v"].rolling(24).mean().replace(0, np.nan)
    rng = (m["h"] - m["l"]).replace(0, np.nan)
    m["lower_wick"] = ((np.minimum(m["o"], m["c"]) - m["l"]) / rng).fillna(0.0)
    m["skew24"] = m["sp_ret"].rolling(24).skew().fillna(0.0)
    m["kurt24"] = m["sp_ret"].rolling(24).kurt().fillna(0.0)
    m["jerk"] = m["sp_ret"].diff().diff().fillna(0.0)
    return m
def manage_positions(state, data_map, funding_map, btc_now, b24_now, now_ts):
    unr_total = 0.0
    for sym in list(state["positions"].keys()):
        pos = state["positions"][sym]
        coin = sym.split("/")[0]
        if sym in data_map:
            curr_price = float(data_map[sym]["c"].iloc[-1])
            bar_high = float(data_map[sym]["h"].iloc[-2])
        else:
            curr_price = float(pos.get("last_price", pos["entry"]))
            bar_high = curr_price
        pos["last_price"] = curr_price

        hrs = (now_ts - pos["opened_ts"]) / 3600.0
        cycles_8h = int(hrs // 8)
        prev_cycles = int(pos.get("funding_cycles", 0))
        if cycles_8h > prev_cycles:
            fr = funding_map.get(sym, 0.0)
            fr_cost = fr * pos["size_usdt"] * (cycles_8h - prev_cycles)
            pos["funding_paid"] = round(pos.get("funding_paid", 0.0) + fr_cost, 4)
            pos["funding_cycles"] = cycles_8h

        if btc_now < b24_now and not pos.get("hedged", False):
            pos["hedged"] = True
            pos["hedge_eb"] = btc_now
            pos["hedge_cost"] = pos.get("hedge_cost", 0.0) + pos["size_usdt"] * pos["beta"] * BASE_COST * 2.0
            send_tg(
                f"☢️ <b>АКТИВИРОВАН BETA-HEDGE • {coin}</b>\n\n"
                f"⚠️ BTC пробил EMA24 (<code>{btc_now:.0f} $</code>)\n"
                f"🎯 Включена страховка β = <code>{pos['beta']:.2f}</code>"
            )

        alt_mv = (curr_price - pos["entry"]) / pos["entry"]
        ext_mv = (bar_high - pos["entry"]) / pos["entry"]
        btc_mv = -pos["beta"] * ((btc_now - pos["hedge_eb"]) / pos["hedge_eb"]) if pos.get("hedged") else 0.0
        mv = alt_mv + btc_mv
        pos["max_mv"] = max(float(pos.get("max_mv", 0.0)), max(mv, ext_mv + btc_mv))
        dyn_trail = pos["stop_pct"] * (0.60 if pos["max_mv"] >= pos["stop_pct"] * 1.50 else 1.0)
        total_fees = pos["size_usdt"] * BASE_COST + pos.get("hedge_cost", 0.0) + pos.get("funding_paid", 0.0)
        net_pnl = mv * pos["size_usdt"] - total_fees

        if mv <= (pos["max_mv"] - dyn_trail) or hrs >= MAX_HOLD_HOURS:
            reason = "Храповый трейлинг" if mv <= (pos["max_mv"] - dyn_trail) else "Тайм-аут 48ч"
            state["balance"] += net_pnl
            state["peak_balance"] = max(state["peak_balance"], state["balance"])
            state["pnl_history"].append({"ts": now_ts, "pnl": net_pnl})
            state["hot_hand"] = (net_pnl > 0)
            if net_pnl > 0:
                state["wins"] += 1
            else:
                state["losses"] += 1
                state["cooldowns"][sym] = now_ts + COOLDOWN_HOURS * 3600
            emoji = "✨" if net_pnl > 0 else "🥀"
            hh_note = "Горячая рука 1.0x" if state["hot_hand"] else "Разведка 0.5x"
            log_journal(coin, pos["z_entry"], pos.get("conf", 80), pos["beta"], pos.get("hedged", False), f"{emoji} ЗАКРЫТО", net_pnl, reason)
            send_tg(
                f"{emoji} <b>ЗАКРЫТА КАПЛЯ • {coin}</b>\n\n"
                f"💲 Итог: <b>{net_pnl:+.2f} $</b>  •  ⏱ <code>{hrs:.1f}ч</code>\n"
                f"🎯 Причина: <i>{reason}</i> ({hh_note})\n"
                f"🫀 Капитал: <b>{state['balance']:.2f} $</b>"
            )
            del state["positions"][sym]
        else:
            pos["unr_pnl"] = net_pnl
            unr_total += net_pnl
    return unr_total
def run_cycle():
    state = load_state()
    now_ts = int(time.time())
    dt_msk = now_msk()
    hr_msk = dt_msk.hour
    is_weekend = dt_msk.weekday() >= 5
    night_sleep = hr_msk < 6

    ex = get_exchange()
    btc_raw = fetch_candles(ex, "BTC/USDT:USDT", limit=220)
    btc_raw["ema24"] = btc_raw["c"].ewm(span=24, adjust=False).mean()
    btc_raw["ema72"] = btc_raw["c"].ewm(span=72, adjust=False).mean()
    btc_now = float(btc_raw["c"].iloc[-1])
    b24_now = float(btc_raw["ema24"].iloc[-1])
    b72_now = float(btc_raw["ema72"].iloc[-1])
    btc_diff_72 = (btc_now - b72_now) / b72_now * 100
    btc_bull = btc_now > b72_now
    state["btc_regime"] = "🌹 БЫЧИЙ (Охота открыта)" if btc_bull else "🧊 МЕДВЕЖИЙ / ФЛЭТ (Ожидание)"

    universe = build_universe(ex, top_n=60)
    funding_map = fetch_funding_map(ex, universe)
    data_map = {}
    for sym in universe:
        try:
            m = analyze_symbol(fetch_candles(ex, sym, limit=220), btc_raw)
            if m is not None:
                data_map[sym] = m
        except Exception:
            continue

    unr_total = manage_positions(state, data_map, funding_map, btc_now, b24_now, now_ts)

    curr_vols = [float(df["vol"].iloc[-2]) for df in data_map.values() if not np.isnan(df["vol"].iloc[-2])]
    hist_vols = [float(df["vol"].iloc[-61:-2].median()) for df in data_map.values() if not np.isnan(df["vol"].iloc[-61:-2].median())]
    curr_disp = float(np.median(curr_vols)) if curr_vols else 0.0
    floor_disp = float(np.percentile(hist_vols, DISP_PERCENTILE)) if hist_vols else 0.0
    market_boiling = curr_disp >= floor_disp and curr_disp > 0
    state["dispersion_pct"] = round(curr_disp * 100, 2)
    state["disp_floor_pct"] = round(floor_disp * 100, 2)

    day_pnl = sum(x["pnl"] for x in state["pnl_history"] if now_ts - x["ts"] <= 86400)
    kill_active = day_pnl <= state["balance"] * DAILY_KILL_PCT

    radar = []
    candidates = []

    for sym, df in data_map.items():
        r, prev = df.iloc[-2], df.iloc[-3]
        if any(np.isnan([r["z"], prev["z"], r["vol"], r["v_avg"]])):
            continue
        z_val = float(r["z"])
        v_ratio = float(r["v"] / r["v_avg"]) if r["v_avg"] > 0 else 0.0
        conf = calc_confidence(max(0.0, z_val), v_ratio)
        coin = sym.split("/")[0]
        radar.append((z_val, coin, z_val, v_ratio, conf))

        if sym in state["positions"] or state["cooldowns"].get(sym, 0) > now_ts:
            continue
        fr = funding_map.get(sym, 0.0)
        cond_quantum = (
            r["beta"] >= MIN_BETA
            and r["lower_wick"] < 0.25
            and r["jerk"] > 0
            and v_ratio >= VOL_MULT
            and prev["z"] < Z_THRESHOLD
            and z_val >= Z_THRESHOLD
            and btc_bull
            and fr <= MAX_FUNDING_COST
        )
        if cond_quantum:
            candidates.append((z_val, sym, r, v_ratio, conf, fr))

    radar.sort(reverse=True)
    state["radar_top"] = [{"coin": c, "z": round(z, 2), "vol_x": round(vr, 2), "conf": cf} for _, c, z, vr, cf in radar[:5]]

    if market_boiling and btc_bull and not night_sleep and not kill_active and len(state["positions"]) < MAX_SLOTS:
        candidates.sort(reverse=True)
        for z_val, sym, r, v_ratio, conf, fr in candidates[:2]:
            if len(state["positions"]) >= MAX_SLOTS:
                break
            coin = sym.split("/")[0]
            stp = max(0.024, float(r["vol"]) * 2.4)

            wknd_mult = 1.50 if is_weekend else 1.00
            hh_mult = 1.00 if state.get("hot_hand", True) else 0.50
            rk_mult = 1.30 if stp > 0.035 else 1.00
            q_mult = 1.35 if abs(float(r["rb"])) < 0.0045 else 1.00
            cl_mult = 1.35 if hr_msk in [10, 11, 18, 19] else 1.00
            qs_mult = 1.30 if (float(r["corr24"]) < 0.45 or float(r["skew24"]) >= 0.80 or float(r["kurt24"]) >= 4.0) else 1.00

            tot_mult = wknd_mult * hh_mult * rk_mult * q_mult * cl_mult * qs_mult
            sz = round(min(state["balance"] * MAX_POS_CAP, (state["balance"] * RISK_PER_DROP * tot_mult) / stp), 2)
            entry_px = float(data_map[sym]["c"].iloc[-1])

            boost_tags = []
            if wknd_mult > 1:
                boost_tags.append("Wknd1.5x")
            if cl_mult > 1:
                boost_tags.append("Clear1.35x")
            if q_mult > 1:
                boost_tags.append("QuietBTC1.35x")
            if rk_mult > 1:
                boost_tags.append("Rocket1.3x")
            if qs_mult > 1:
                boost_tags.append("Quantum1.3x")
            if hh_mult < 1:
                boost_tags.append("Разведка0.5x")
            tag_str = " • ".join(boost_tags) if boost_tags else "База 1.0x"

            state["positions"][sym] = {
                "side": "LONG", "entry": entry_px, "last_price": entry_px,
                "hedge_eb": btc_now, "beta": float(r["beta"]), "size_usdt": sz,
                "stop_pct": round(stp, 4), "max_mv": 0.0, "hedged": False,
                "hedge_cost": 0.0, "funding_paid": 0.0, "funding_cycles": 0,
                "z_entry": round(z_val, 2), "conf": conf,
                "opened_ts": now_ts, "unr_pnl": round(-sz * BASE_COST, 2)
            }
            log_journal(coin, z_val, conf, float(r["beta"]), False, "🌹 ВХОД", 0.0, f"{sz}$ | {tag_str}")
            send_tg(
                f"🌹 <b>КВАНТОВАЯ КАПЛЯ • {coin}</b>\n\n"
                f"🎯 Уверенность: <b>{conf}%</b>  •  <code>{z_val:+.2f}σ</code> (<code>Jerk+</code>)\n"
                f"⛽ Объём: <code>×{v_ratio:.2f}</code>  •  β: <code>{r['beta']:.2f}</code>  •  FR: <code>{fr*100:+.3f}%</code>\n"
                f"💲 Ставка: <b>{sz:.2f} $</b> (<i>{tag_str}</i>)\n"
                f"🥀 Храповый стоп: <code>{stp*100:.2f}%</code>"
            )
    eq_now = round(state["balance"] + unr_total, 2)
    state["equity_curve"].append({"ts": now_ts, "bal": eq_now})
    state["equity_curve"] = state["equity_curve"][-150:]
    state["last_update"] = dt_msk.strftime("%d.%m.%Y %H:%M МСК")
    save_state(state)

    dd_pct = (state["peak_balance"] - eq_now) / state["peak_balance"] * 100 if state["peak_balance"] > 0 else 0.0
    total_pnl = state["balance"] - START_BALANCE
    total_pct = total_pnl / START_BALANCE * 100

    atm_bar = render_bar(state["dispersion_pct"], max(state["disp_floor_pct"] * 1.5, 0.1), length=6, fill="●", empty="○")
    if kill_active:
        weather = "🚨 Kill-Switch 24ч (пауза по просадке)"
    elif night_sleep:
        weather = "🌑 Ночной сон (00:00–06:00 МСК)"
    elif not btc_bull:
        weather = "🧊 BTC ниже EMA72 (защита капитала)"
    elif not market_boiling:
        weather = "🌫 Штиль рынка (экономия комиссий)"
    else:
        weather = "🔥 Кровавый ливень (охота активна)"

    hh_badge = "🔥 Горячая рука (1.0x)" if state.get("hot_hand", True) else "🛡 Разведка (0.5x)"

    pos_lines = []
    for sym, p in state["positions"].items():
        c_name = sym.split("/")[0]
        h_tag = "☢️ Хедж" if p.get("hedged") else "⭕ Свободен"
        ratch = "✨ Сжат" if p.get("max_mv", 0) >= p["stop_pct"] * 1.5 else f"пик +{p.get('max_mv',0)*100:.1f}%"
        hrs_p = (now_ts - p["opened_ts"]) / 3600.0
        pos_lines.append(f"🌹 <b>{c_name}</b> <code>{p.get('conf',80)}%</code> • <b>{p.get('unr_pnl',0):+.2f}$</b> (<code>{hrs_p:.0f}ч</code> • {h_tag} • {ratch})")
    pos_block = "\n".join(pos_lines) if pos_lines else f"<i>Орбиты свободны — ждём пробой +{Z_THRESHOLD:.2f}σ</i>"

    radar_lines = []
    for _, c_name, z_v, v_r, cf in radar[:4]:
        r_icon = "🌹" if z_v > 0 else "🩸"
        z_bar = render_bar(max(0.0, z_v), 3.0, length=5, fill="●", empty="○")
        v_tag = f"🔥×{v_r:.1f}" if v_r >= VOL_MULT else f"×{v_r:.1f}"
        radar_lines.append(f"{r_icon} <b>{c_name}</b>  <code>{z_bar} {z_v:+.2f}σ</code>  (<code>{v_tag}</code> • <code>{cf}%</code>)")
    radar_block = "\n".join(radar_lines)

    send_tg(
        f"🍷 <b>BLOOD RAIN</b>  <code>v5.0 QUANTUM APEX</code>\n\n"
        f"🫀 Капитал: <b>{state['balance']:.2f} $</b> (<code>{total_pnl:+.2f}$ / {total_pct:+.2f}%</code>)\n"
        f"🩸 Плавающий: <b>{unr_total:+.2f} $</b>  •  24ч: <code>{day_pnl:+.2f} $</code>\n"
        f"⚠️ Просадка: <code>{dd_pct:.2f}%</code>  •  Орбит: <code>{len(state['positions'])}/{MAX_SLOTS}</code>  •  Счёт: <code>{state['wins']}W/{state['losses']}L</code>\n\n"
        f"<b>Атмосфера рынка</b>\n"
        f"⛽ Дисперсия: <code>{atm_bar} {state['dispersion_pct']}%</code> (порог <code>{state['disp_floor_pct']}%</code>)\n"
        f"🌡 Статус: <i>{weather}</i>\n"
        f"⚡ Режим: <i>{hh_badge}</i>  •  BTC: <code>{btc_now:.0f} $</code> (<code>{btc_diff_72:+.2f}%</code>)\n\n"
        f"<b>Активные капли</b>\n"
        f"{pos_block}\n\n"
        f"<b>Квантовый радар (Лидеры силы)</b>\n"
        f"{radar_block}\n\n"
        f"🥀 <i>{state['last_update']}</i>"
    )

if __name__ == "__main__":
    run_cycle()
