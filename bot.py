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
MAX_SLOTS = 6
RISK_PER_DROP = 0.0175
MAX_POS_MULT = 1.10
BASE_COST = 0.0009
Z_THRESHOLD = 2.80
VOL_MULT = 1.35
DISP_PERCENTILE = 45
MAX_HOLD_HOURS = 48.0
COOLDOWN_HOURS = 12.0
DAILY_KILL_PCT = -0.0444

MSK = timezone(timedelta(hours=3))

def now_msk():
    return datetime.now(MSK)

def send_tg(text):
    if not TG_TOKEN or not TG_CHAT_ID:
        return
    url = f"https://telegram.org{TG_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": TG_CHAT_ID, "text": text, "parse_mode": "HTML"}, timeout=15)
    except Exception:
        pass
def send_tg(text):
    if not TG_TOKEN or not TG_CHAT_ID:
        return
    url = f"https://telegram.org{TG_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": TG_CHAT_ID, "text": text, "parse_mode": "HTML"}, timeout=15)
    except Exception:
        pass

def load_state():
    if os.path.exists(PORTFOLIO_FILE):
        try:
            with open(PORTFOLIO_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            if os.path.exists(BACKUP_FILE):
                with open(BACKUP_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
    return {
        "balance": START_BALANCE, "peak_balance": START_BALANCE,
        "wins": 0, "losses": 0, "positions": {}, "cooldowns": {},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "btc_regime": "NEUTRAL", "last_update": ""
    }

def save_state(state):
    if os.path.exists(PORTFOLIO_FILE):
        try:
            shutil.copyfile(PORTFOLIO_FILE, BACKUP_FILE)
        except Exception:
            pass
    with open(PORTFOLIO_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def log_journal(coin, side, z_val, beta, hedged, status, pnl, note):
    file_exists = os.path.exists(JOURNAL_FILE)
    with open(JOURNAL_FILE, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if not file_exists:
            w.writerow(["time_msk", "coin", "side", "z_score", "beta", "hedged", "status", "pnl_usdt", "note"])
        w.writerow([now_msk().strftime("%d.%m %H:%M"), coin, side, round(z_val, 2), round(beta, 2), "YES" if hedged else "NO", status, round(pnl, 2), note])
      def get_exchange():
    ex = ccxt.okx({"enableRateLimit": True, "options": {"defaultType": "swap"}})
    ex.load_markets()
    return ex

def fetch_candles(ex, sym, limit=220):
    ohlcv = ex.fetch_ohlcv(sym, "1h", limit=limit)
    df = pd.DataFrame(ohlcv, columns=["t", "o", "h", "l", "c", "v"])
    return df.set_index(pd.to_datetime(df["t"], unit="ms"))

def build_universe(ex, top_n=60):
    tickers = ex.fetch_tickers()
    ranked = []
    for sym, t in tickers.items():
        if not sym.endswith("/USDT:USDT") or sym.startswith("BTC/"):
            continue
        info = t.get("info") or {}
        vol_usdt = float(info.get("volCcy24h") or 0) * float(t.get("last") or 0)
        if vol_usdt > 1_500_000:
            ranked.append((vol_usdt, sym))
    ranked.sort(reverse=True)
    return [s for _, s in ranked[:top_n]]

def analyze_symbol(df, btc_df):
    m = pd.DataFrame({
        "btc": btc_df["c"], "b24": btc_df["ema24"], "b72": btc_df["ema72"],
        "c": df["c"], "v": df["v"]
    }).dropna()
    if len(m) < 130:
        return None
    m["rb"] = np.log(m["btc"] / m["btc"].shift(1))
    m["ra"] = np.log(m["c"] / m["c"].shift(1))
    m["beta"] = (m["ra"].rolling(72).cov(m["rb"]) / m["rb"].rolling(72).var()).clip(0.35, 2.2).fillna(1.0)
    m["sp_ret"] = m["ra"] - m["beta"] * m["rb"]
    m["sp_idx"] = m["sp_ret"].cumsum()
    ema = m["sp_idx"].ewm(span=48, adjust=False).mean()
    std = (m["sp_idx"] - ema).rolling(72).std().replace(0, np.nan)
    m["z"] = (m["sp_idx"] - ema) / std
    m["vol"] = m["sp_ret"].rolling(24).std().replace(0, np.nan)
    m["v_avg"] = m["v"].rolling(24).mean().replace(0, np.nan)
    return m
def manage_positions(state, data_map, btc_now, b24_now, now_ts):
    unr_total = 0.0
    for sym in list(state["positions"].keys()):
        pos = state["positions"][sym]
        coin = sym.split("/")[0]
        if sym in data_map:
            curr_price = float(data_map[sym]["c"].iloc[-1])
            pos["last_price"] = curr_price
        else:
            curr_price = float(pos.get("last_price", pos["entry"]))

        direction = 1.0 if pos["side"] == "LONG" else -1.0
        btc_danger = (pos["side"] == "LONG" and btc_now < b24_now) or (pos["side"] == "BLOOD_SHORT" and btc_now > b24_now)
        if btc_danger and not pos.get("hedged", False):
            pos["hedged"] = True
            pos["hedge_eb"] = btc_now
            pos["hedge_cost"] = pos.get("hedge_cost", 0.0) + pos["size_usdt"] * pos["beta"] * BASE_COST
            send_tg(f"🛡 <b>АКТИВИРОВАН BETA-HEDGE: {coin}</b>\nBTC вышел за EMA24 ({btc_now:.1f}$). Включена страховка β={pos['beta']:.2f}")

        alt_mv = direction * ((curr_price - pos["entry"]) / pos["entry"])
        btc_mv = -direction * pos["beta"] * ((btc_now - pos["hedge_eb"]) / pos["hedge_eb"]) if pos.get("hedged") else 0.0
        mv = alt_mv + btc_mv
        pos["max_mv"] = max(float(pos.get("max_mv", 0.0)), mv)
        dyn_trail = pos["stop_pct"] * (0.60 if pos["max_mv"] >= pos["stop_pct"] * 1.50 else 1.0)
        net_pnl = mv * pos["size_usdt"] - (pos["size_usdt"] * BASE_COST + pos.get("hedge_cost", 0.0))
        hrs = (now_ts - pos["opened_ts"]) / 3600.0

        if mv <= (pos["max_mv"] - dyn_trail) or hrs >= MAX_HOLD_HOURS:
            reason = "Храповый трейлинг" if mv <= (pos["max_mv"] - dyn_trail) else "Тайм-аут 48ч"
            state["balance"] += net_pnl
            state["peak_balance"] = max(state["peak_balance"], state["balance"])
            state["pnl_history"].append({"ts": now_ts, "pnl": net_pnl})
            if net_pnl > 0:
                state["wins"] += 1
            else:
                state["losses"] += 1
                state["cooldowns"][sym] = now_ts + COOLDOWN_HOURS * 3600
            emoji = "💚" if net_pnl > 0 else "🩸"
            log_journal(coin, pos["side"], pos["z_entry"], pos["beta"], pos.get("hedged", False), f"{emoji} ЗАКРЫТО", net_pnl, reason)
            send_tg(f"{emoji} <b>ЗАКРЫТА КАПЛЯ [{pos['side']}]: {coin}</b>\n💰 Итог: <b>{net_pnl:+.2f} $</b> | ⏱ {hrs:.1f}ч\n📝 {reason} | Баланс: <b>{state['balance']:.2f} $</b>")
            del state["positions"][sym]
        else:
            pos["unr_pnl"] = net_pnl
            unr_total += net_pnl
    return unr_total
def run_cycle():
    state = load_state()
    now_ts = int(time.time())
    ex = get_exchange()
    btc_raw = fetch_candles(ex, "BTC/USDT:USDT", limit=220)
    btc_raw["ema24"] = btc_raw["c"].ewm(span=24, adjust=False).mean()
    btc_raw["ema72"] = btc_raw["c"].ewm(span=72, adjust=False).mean()
    btc_now = float(btc_raw["c"].iloc[-1])
    b24_now = float(btc_raw["ema24"].iloc[-1])
    b72_now = float(btc_raw["ema72"].iloc[-1])
    btc_bear = btc_now < b72_now
    state["btc_regime"] = "BEAR (BLOOD SHORT ON)" if btc_bear else "BULL/FLAT (LONG ONLY)"

    universe = build_universe(ex, top_n=60)
    data_map = {}
    for sym in universe:
        try:
            m = analyze_symbol(fetch_candles(ex, sym, limit=220), btc_raw)
            if m is not None:
                data_map[sym] = m
        except Exception:
            continue

    unr_total = manage_positions(state, data_map, btc_now, b24_now, now_ts)

    # Расчёт индекса дисперсии рынка (сравнение текущей медианной волатильности с исторической)
    curr_vols = [float(df["vol"].iloc[-1]) for df in data_map.values() if not np.isnan(df["vol"].iloc[-1])]
    hist_vols = [float(df["vol"].iloc[-60:-1].median()) for df in data_map.values() if not np.isnan(df["vol"].iloc[-60:-1].median())]
    curr_disp = float(np.median(curr_vols)) if curr_vols else 0.0
    floor_disp = float(np.percentile(hist_vols, DISP_PERCENTILE)) if hist_vols else 0.0
    market_boiling = curr_disp >= floor_disp and curr_disp > 0
    state["dispersion_pct"] = round(curr_disp * 100, 2)

    day_pnl = sum(x["pnl"] for x in state["pnl_history"] if now_ts - x["ts"] <= 86400)
    kill_active = day_pnl <= state["balance"] * DAILY_KILL_PCT

    if market_boiling and not kill_active and len(state["positions"]) < MAX_SLOTS:
        candidates = []
        for sym, df in data_map.items():
            if sym in state["positions"] or state["cooldowns"].get(sym, 0) > now_ts:
                continue
            r, prev = df.iloc[-1], df.iloc[-2]
            if any(np.isnan([r["z"], prev["z"], r["vol"], r["v_avg"]])):
                continue
            if r["v"] >= r["v_avg"] * VOL_MULT:
                if prev["z"] < Z_THRESHOLD and r["z"] >= Z_THRESHOLD:
                    candidates.append((abs(float(r["z"])), sym, "LONG", r))
                elif prev["z"] > -Z_THRESHOLD and r["z"] <= -Z_THRESHOLD and btc_bear:
                    candidates.append((abs(float(r["z"])), sym, "BLOOD_SHORT", r))

        candidates.sort(reverse=True)
        for z_abs, sym, side, r in candidates[:2]:
            if len(state["positions"]) >= MAX_SLOTS:
                break
            coin = sym.split("/")[0]
            stp = max(0.022, float(r["vol"]) * 2.2)
            sz = min(state["balance"] * MAX_POS_MULT, (state["balance"] * RISK_PER_DROP) / stp)
            state["positions"][sym] = {
                "side": side, "entry": float(r["c"]), "last_price": float(r["c"]),
                "hedge_eb": btc_now, "beta": float(r["beta"]), "size_usdt": round(sz, 2),
                "stop_pct": round(stp, 4), "max_mv": 0.0, "hedged": False,
                "hedge_cost": 0.0, "z_entry": round(float(r["z"]), 2), "opened_ts": now_ts, "unr_pnl": 0.0
            }
            icon = "🩸" if side == "BLOOD_SHORT" else "🟢"
            log_journal(coin, side, float(r["z"]), float(r["beta"]), False, f"{icon} ВХОД", 0.0, f"Ставка {sz:.1f}$")
            send_tg(f"{icon} <b>НОВАЯ КАПЛЯ [{side}]: {coin}</b>\n📊 Z-Score: <b>{r['z']:+.2f}σ</b> | β: <b>{r['beta']:.2f}</b>\n💵 Объём: <b>{sz:.2f} $</b> | Стоп-трейл: <b>{stp*100:.2f}%</b>")

    state["equity_curve"].append({"ts": now_ts, "bal": round(state["balance"] + unr_total, 2)})
    state["equity_curve"] = state["equity_curve"][-150:]
    state["last_update"] = now_msk().strftime("%d.%m.%Y %H:%M МСК")
    save_state(state)

    status_disp = "🔥 РЫНОК КИПИТ" if market_boiling else "❄️ ШТИЛЬ (ОЖИДАНИЕ)"
    send_tg(
        f"🩸 <b>BLOOD RAIN v1.0 TEST • ПУЛЬС</b>\n"
        f"💎 Баланс: <b>{state['balance']:.2f} $</b> (Плав: <b>{unr_total:+.2f} $</b>)\n"
        f"🏆 Счёт: <b>{state['wins']}W / {state['losses']}L</b> | Орбит: <b>{len(state['positions'])}/{MAX_SLOTS}</b>\n"
        f"🌡 Дисперсия: <b>{state['dispersion_pct']}%</b> ({status_disp})\n"
        f"₿ BTC: <b>{btc_now:.0f} $</b> ({state['btc_regime']})"
    )

if __name__ == "__main__":
    run_cycle()
