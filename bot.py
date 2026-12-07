import os
import json
import time
import requests
import numpy as np
import pandas as pd
from datetime import datetime, timezone, timedelta
import ccxt
TG_TOKEN = os.environ.get("TG_TOKEN", "")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "")
WEBAPP_URL = os.environ.get("WEBAPP_URL", "")
CMD_ACTION = os.environ.get("CMD_ACTION", "SCAN").strip().upper()
PORTFOLIO_FILE = "portfolio.json"
JOURNAL_FILE = "journal.csv"
MAX_SLOTS = 4
BASE_RISK_PCT = 0.032
MAX_LEV = 5.0
Z_THRESH = 2.75
VOL_MULT_MIN = 1.45
DISP_FLOOR = 0.0090
TRAIL_ACTIVATE = 0.022
TRAIL_STEP = 0.011
HARD_STOP = -0.028
MAX_HOLD_HOURS = 18
TAKER_FEE = 0.0005
def now_msk():
    return datetime.now(timezone.utc) + timedelta(hours=3)
def ensure_journal():
    if not os.path.exists(JOURNAL_FILE):
        with open(JOURNAL_FILE, "w", encoding="utf-8") as f:
            f.write("time_msk,coin,z_score,conf,beta,hedged,status,pnl,note\n")
def send_tg(text: str):
    if not TG_TOKEN or not TG_CHAT_ID:
        return
    url = "https://" + "api.telegram.org/bot" + TG_TOKEN + "/sendMessage"
    payload = {
        "chat_id": TG_CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if WEBAPP_URL:
        payload["reply_markup"] = {
            "inline_keyboard": [
                [{"text": "🩸 ОТКРЫТЬ ТЕРМИНАЛ", "web_app": {"url": WEBAPP_URL}}]
            ]
        }
    try:
        requests.post(url, json=payload, timeout=12)
    except Exception:
        pass
def load_portfolio():
    ensure_journal()
    default = {
        "balance": 1000.0,
        "peak_balance": 1000.0,
        "wins": 0,
        "losses": 0,
        "hot_hand": True,
        "halted": False,
        "risk_override": None,
        "positions": {},
        "equity_curve": [],
        "radar_top": [],
        "dispersion_pct": 0.0,
        "disp_floor_pct": round(DISP_FLOOR * 100, 2),
        "btc_regime": "СКАНИРОВАНИЕ",
        "last_update": "",
    }
    if not os.path.exists(PORTFOLIO_FILE):
        return default
    try:
        with open(PORTFOLIO_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        for k, v in default.items():
            if k not in data:
                data[k] = v
        return data
    except Exception:
        return default
def save_portfolio(pf):
    ensure_journal()
    pf["peak_balance"] = max(float(pf.get("peak_balance", 1000.0)), float(pf["balance"]))
    pf["last_update"] = now_msk().strftime("%d.%m.%Y %H:%M МСК")
    curve = pf.get("equity_curve", [])
    curve.append({"ts": int(time.time()), "bal": round(float(pf["balance"]), 2)})
    pf["equity_curve"] = curve[-400:]
    with open(PORTFOLIO_FILE, "w", encoding="utf-8") as f:
        json.dump(pf, f, ensure_ascii=False, indent=2)
def log_trade(coin, z, conf, beta, hedged, status, pnl, note):
    ensure_journal()
    row = f"{now_msk().strftime('%d.%m %H:%M')},{coin},{z:.2f},{conf},{beta:.2f},{'ДА' if hedged else 'НЕТ'},{status},{pnl:.2f},{note}\n"
    with open(JOURNAL_FILE, "a", encoding="utf-8") as f:
        f.write(row)
def init_exchange():
    ex = ccxt.okx({"enableRateLimit": True, "options": {"defaultType": "swap"}})
    ex.load_markets()
    return ex
def get_top_symbols(ex, limit=60):
    tickers = ex.fetch_tickers()
    pairs = []
    for sym, tk in tickers.items():
        if "/USDT:USDT" not in sym:
            continue
        if sym.startswith(("BTC/", "USDC/", "EURT/", "USDT/")):
            continue
        info = tk.get("info") or {}
        vol = float(tk.get("quoteVolume") or info.get("volCcy24h") or tk.get("baseVolume") or 0.0)
        pairs.append((sym, vol))
    pairs.sort(key=lambda x: x[1], reverse=True)
    return [p[0] for p in pairs[:limit]]
def fetch_ohlcv_df(ex, sym, tf="1h", limit=120):
    try:
        raw = ex.fetch_ohlcv(sym, timeframe=tf, limit=limit)
        if not raw or len(raw) < 60:
            return None
        df = pd.DataFrame(raw, columns=["ts", "o", "h", "l", "c", "v"])
        df["ret"] = df["c"].pct_change().fillna(0.0)
        return df
    except Exception:
        return None
def analyze_btc_regime(ex):
    df = fetch_ohlcv_df(ex, "BTC/USDT:USDT", "1h", 120)
    if df is None:
        return None, "НЕТ СВЯЗИ BTC", False
    c = df["c"]
    ema20 = c.ewm(span=20, adjust=False).mean().iloc[-1]
    ema50 = c.ewm(span=50, adjust=False).mean().iloc[-1]
    ret1h = float(df["ret"].iloc[-1])
    is_bull = (c.iloc[-1] > ema50) and (ema20 >= ema50 * 0.998) and (ret1h > -0.012)
    label = "🐂 БЫЧИЙ (ОХОТА)" if is_bull else "🧊 МЕДВЕЖИЙ / ФЛЭТ (ОЖИДАНИЕ)"
    return df, label, is_bull

def build_pulse_report(pf, btc_df, disp, is_night):
    bal = float(pf["balance"])
    diff = bal - 1000.0
    pct = (diff / 1000.0) * 100.0
    unr = sum(float(p.get("unr_pnl", 0.0)) for p in pf.get("positions", {}).values())
    pk = float(pf.get("peak_balance", bal))
    dd = max(0.0, ((pk - (bal + unr)) / pk) * 100.0) if pk > 0 else 0.0
    filled = min(6, max(0, int(round((disp / DISP_FLOOR) * 5))))
    bar = "●" * filled + "○" * (6 - filled)
    if pf.get("halted"):
        st_line = "⏸ Заморозка с пульта (HALT)"
    elif is_night:
        st_line = "🌑 Ночной сон (00:00–06:00 МСК)"
    elif disp < DISP_FLOOR:
        st_line = "🌲 Штиль атмосферы (ожидание)"
    else:
        st_line = "🔥 Охота активна (сканер в бою)"
    btc_px = float(btc_df["c"].iloc[-1]) if btc_df is not None else 0.0
    btc_ch = float(btc_df["ret"].iloc[-1]) * 100.0 if btc_df is not None else 0.0
    hh_txt = "Горячая рука (1.0x)" if pf.get("hot_hand", True) else "Разведка (0.5x)"
    pos_dict = pf.get("positions", {})
    if not pos_dict:
        pos_txt = "Орбиты свободны — ждём пробой +2.75σ"
    else:
        pos_txt = "\n".join(
            f"🌹 <b>{s.split('/')[0]}</b>: {'+' if p.get('unr_pnl',0)>=0 else ''}{p.get('unr_pnl',0):.2f} $"
            for s, p in pos_dict.items()
        )
    radar = pf.get("radar_top", [])
    if not radar:
        rad_txt = "Сканирование эфира..."
    else:
        lines = []
        for it in radar[:4]:
            z = float(it.get("z", 0))
            dots = min(5, max(0, int(round((max(0.0, z) / Z_THRESH) * 5))))
            d_bar = "●" * dots + "○" * (5 - dots)
            ico = "🌹" if z > 0 else "🩸"
            lines.append(f"{ico} <b>{it['coin']}</b> {d_bar} {'+' if z>=0 else ''}{z:.2f}σ (×{it.get('vol_x',0):.1f} • {it.get('conf',0)}%)")
        rad_txt = "\n".join(lines)
    return (
        f"🍷 <b>BLOOD RAIN v5.0 QUANTUM APEX</b>\n\n"
        f"🧠 <b>Капитал:</b> {bal:.2f} $ ({'+' if diff>=0 else ''}{diff:.2f}$ / {'+' if pct>=0 else ''}{pct:.2f}%)\n"
        f"🩸 <b>Плавающий:</b> {'+' if unr>=0 else ''}{unr:.2f} $\n"
        f"⚠️ <b>Просадка:</b> {dd:.2f}% • <b>Орбит:</b> {len(pos_dict)}/4 • <b>Счёт:</b> {pf.get('wins',0)}W/{pf.get('losses',0)}L\n\n"
        f"<b>Атмосфера рынка</b>\n"
        f"🏮 <b>Дисперсия:</b> {bar} {disp*100:.2f}% (порог {DISP_FLOOR*100:.1f}%)\n"
        f"🌑 <b>Статус:</b> {st_line}\n"
        f"⚡ <b>Режим:</b> {hh_txt} • BTC: {btc_px:.0f} $ ({'+' if btc_ch>=0 else ''}{btc_ch:.2f}%)\n\n"
        f"<b>Активные капли</b>\n{pos_txt}\n\n"
        f"<b>Квантовый радар (Лидеры силы)</b>\n{rad_txt}\n\n"
        f"🥀 <i>{now_msk().strftime('%d.%m.%Y %H:%M МСК')}</i>"
    )

def score_candidate(df, btc_df):
    if df is None or btc_df is None or len(df) < 60:
        return None
    aligned = pd.DataFrame({
        "alt": df["ret"].iloc[-60:].values,
        "btc": btc_df["ret"].iloc[-60:].values,
    })
    var_btc = float(aligned["btc"].var())
    if var_btc <= 1e-10:
        return None
    cov = float(aligned["alt"].cov(aligned["btc"]))
    beta = max(0.3, min(2.8, cov / var_btc))
    resid = aligned["alt"] - beta * aligned["btc"]
    std_res = float(resid.iloc[:-1].std())
    if std_res <= 1e-6:
        return None
    z_now = float(resid.iloc[-1] / std_res)
    z_prev = float(resid.iloc[-2] / std_res)
    jerk = z_now - z_prev
    vol_ma = float(df["v"].iloc[-25:-1].mean())
    vol_x = float(df["v"].iloc[-1] / vol_ma) if vol_ma > 0 else 0.0
    o_last = float(df["o"].iloc[-1])
    h_last = float(df["h"].iloc[-1])
    l_last = float(df["l"].iloc[-1])
    c_last = float(df["c"].iloc[-1])
    rng = max(1e-9, h_last - l_last)
    upper_wick = (h_last - max(o_last, c_last)) / rng
    close_pos = (c_last - l_last) / rng
    raw_conf = 50 + (z_now - Z_THRESH) * 28 + (vol_x - VOL_MULT_MIN) * 14 + jerk * 6
    conf = int(max(0, min(99, round(raw_conf))))
    return {
        "z": z_now,
        "jerk": jerk,
        "beta": beta,
        "vol_x": vol_x,
        "upper_wick": upper_wick,
        "close_pos": close_pos,
        "price": c_last,
        "conf": conf,
    }

def manage_open_positions(ex, pf, btc_df):
    positions = pf.get("positions", {})
    if not positions:
        return
    btc_ret = float(btc_df["ret"].iloc[-1]) if btc_df is not None else 0.0
    btc_price = float(btc_df["c"].iloc[-1]) if btc_df is not None else 0.0
    now_ts = int(time.time())
    for sym in list(positions.keys()):
        pos = positions[sym]
        df = fetch_ohlcv_df(ex, sym, "1h", 30)
        if df is None:
            continue
        px = float(df["c"].iloc[-1])
        pos["last_price"] = px
        entry = float(pos["entry"])
        peak_px = max(float(pos.get("peak_price", entry)), px)
        pos["peak_price"] = peak_px
        move_pct = (px - entry) / entry
        peak_pct = (peak_px - entry) / entry
        size = float(pos["size_usdt"])
        beta = float(pos.get("beta", 1.0))
        hedge_pnl = 0.0
        if btc_ret <= -0.008 and not pos.get("hedged", False) and btc_price > 0:
            pos["hedged"] = True
            pos["hedge_btc_entry"] = btc_price
            pos["hedge_notional"] = size * beta * 0.65
            send_tg(f"☢️ <b>BETA-HEDGE АКТИВИРОВАН</b> • {sym.split('/')[0]}\nВстречная страховка против пролива BTC выставлена.")
        elif pos.get("hedged", False) and btc_price > 0:
            h_entry = float(pos.get("hedge_btc_entry", btc_price))
            h_notional = float(pos.get("hedge_notional", 0.0))
            hedge_pnl = h_notional * ((h_entry - btc_price) / h_entry)
            if btc_ret >= 0.003:
                pf["balance"] += hedge_pnl
                pos["hedged"] = False
                pos["hedge_notional"] = 0.0
                hedge_pnl = 0.0
        gross_pnl = size * move_pct + hedge_pnl
        pos["unr_pnl"] = round(gross_pnl, 2)
        close_reason = None
        if peak_pct >= TRAIL_ACTIVATE and (peak_pct - move_pct) >= TRAIL_STEP:
            close_reason = "Трейлинг-храповик"
        elif move_pct <= HARD_STOP:
            close_reason = "Защитный стоп"
        elif (now_ts - int(pos.get("open_ts", now_ts))) >= MAX_HOLD_HOURS * 3600:
            close_reason = "Тайм-аут 18ч"
        if close_reason:
            fee = size * TAKER_FEE * 2
            net_pnl = gross_pnl - fee
            pf["balance"] = round(float(pf["balance"]) + net_pnl, 2)
            if net_pnl >= 0:
                pf["wins"] = int(pf.get("wins", 0)) + 1
                pf["hot_hand"] = True
            else:
                pf["losses"] = int(pf.get("losses", 0)) + 1
                pf["hot_hand"] = False
            coin = sym.split("/")[0]
            log_trade(coin, pos.get("z", 0), pos.get("conf", 0), beta, pos.get("hedged", False), "ЗАКРЫТО", net_pnl, close_reason)
            sign = "+" if net_pnl >= 0 else ""
            emoji = "🌹" if net_pnl >= 0 else "🩸"
            send_tg(
                f"{emoji} <b>СДЕЛКА ЗАКРЫТА • {coin}</b>\n"
                f"Причина: <b>{close_reason}</b>\n"
                f"Результат: <b>{sign}{net_pnl:.2f} USDT</b>\n"
                f"Депозит контура: <b>{pf['balance']:.2f} USDT</b>"
            )
            del positions[sym]

def main():
    pf = load_portfolio()
    if CMD_ACTION == "TOGGLE_HALT":
        pf["halted"] = not pf.get("halted", False)
        st_txt = (
            "⏸ <b>ЗАМОРОЗКА ОХОТЫ ВКЛЮЧЕНА</b>\nНовые входы поставлены на паузу. Открытые орбиты продолжают вестись защитным контуром."
            if pf["halted"]
            else "▶️ <b>ОХОТА РАЗМОРОЖЕНА</b>\nКвантовый контур вернулся в штатный режим сканирования."
        )
        send_tg(f"🎛 <b>КОМАНДНЫЙ МОСТИК:</b>\n{st_txt}")
        save_portfolio(pf)
        return
    if CMD_ACTION == "TOGGLE_RISK":
        cur_ov = pf.get("risk_override")
        pf["risk_override"] = 0.5 if cur_ov != 0.5 else None
        st_txt = (
            "🛡 <b>ЛИМИТ РИСКА: 0.5× (РАЗВЕДКА)</b>\nРазмер каждой новой сделки принудительно снижен вдвое."
            if pf["risk_override"] == 0.5
            else "🔥 <b>ЛИМИТ РИСКА: 1.0× (ПОЛНАЯ МОЩНОСТЬ)</b>\nСняты ручные ограничения объёма."
        )
        send_tg(f"🎛 <b>КОМАНДНЫЙ МОСТИК:</b>\n{st_txt}")
        save_portfolio(pf)
        return
    if CMD_ACTION == "PANIC_CLOSE":
        closed_n = 0
        for sym, pos in list(pf.get("positions", {}).items()):
            px = float(pos.get("last_price", pos["entry"]))
            entry = float(pos["entry"])
            size = float(pos["size_usdt"])
            pnl = size * ((px - entry) / entry) - size * TAKER_FEE * 2
            pf["balance"] = round(float(pf["balance"]) + pnl, 2)
            if pnl >= 0:
                pf["wins"] = int(pf.get("wins", 0)) + 1
            else:
                pf["losses"] = int(pf.get("losses", 0)) + 1
            coin = sym.split("/")[0]
            log_trade(coin, pos.get("z", 0), pos.get("conf", 0), pos.get("beta", 1.0), pos.get("hedged", False), "PANIC-ВЫХОД", pnl, "Стоп-кран")
            del pf["positions"][sym]
            closed_n += 1
        pf["halted"] = True
        send_tg(
            f"☢️ <b>АВАРИЙНЫЙ СТОП-КРАН ВЫПОЛНЕН</b>\n"
            f"Экстренно закрыто орбит: <b>{closed_n}</b>\n"
            f"Контур переведён в режим заморозки (HALT).\n"
            f"Депозит: <b>{pf['balance']:.2f} USDT</b>"
        )
        save_portfolio(pf)
        return


    try:
        ex = init_exchange()
    except Exception as e:
        send_tg(f"⚠️ Ошибка подключения к бирже OKX: {e}")
        return
    btc_df, btc_label, is_bull = analyze_btc_regime(ex)
    pf["btc_regime"] = btc_label
    manage_open_positions(ex, pf, btc_df)
    symbols = get_top_symbols(ex, limit=60)
    scored_list = []
    returns_1h = []
    for sym in symbols:
        df = fetch_ohlcv_df(ex, sym, "1h", 80)
        if df is None:
            continue
        returns_1h.append(float(df["ret"].iloc[-1]))
        sc = score_candidate(df, btc_df)
        if sc is not None:
            sc["sym"] = sym
            sc["coin"] = sym.split("/")[0]
            scored_list.append(sc)
    disp = float(np.std(returns_1h)) if len(returns_1h) >= 10 else 0.0
    pf["dispersion_pct"] = round(disp * 100, 2)
    pf["disp_floor_pct"] = round(DISP_FLOOR * 100, 2)
    scored_list.sort(key=lambda x: x["z"], reverse=True)
    pf["radar_top"] = [
        {
            "coin": item["coin"],
            "z": round(item["z"], 2),
            "vol_x": round(item["vol_x"], 2),
            "conf": item["conf"],
        }
        for item in scored_list[:5]
    ]
    msk_hour = now_msk().hour
    is_night = msk_hour < 6
    if is_night or pf.get("halted", False) or not is_bull or disp < DISP_FLOOR:
        save_portfolio(pf)
        send_tg(build_pulse_report(pf, btc_df, disp, is_night))
        return


    positions = pf.get("positions", {})
    free_slots = MAX_SLOTS - len(positions)
    if free_slots <= 0:
        save_portfolio(pf)
        send_tg(build_pulse_report(pf, btc_df, disp, is_night))
        return
    mult = 1.0
    if msk_hour in (10, 11, 18, 19):
        mult *= 1.35
    if not pf.get("hot_hand", True):
        mult *= 0.5
    if pf.get("risk_override"):
        mult *= float(pf["risk_override"])
    opened_now = 0
    for cand in scored_list:
        if opened_now >= free_slots:
            break
        sym = cand["sym"]
        if sym in positions:
            continue
        if cand["z"] < Z_THRESH:
            continue
        if cand["vol_x"] < VOL_MULT_MIN:
            continue
        if cand["jerk"] <= 0.15:
            continue
        if cand["upper_wick"] > 0.35 or cand["close_pos"] < 0.62:
            continue
        z_boost = 1.0 + min(0.65, max(0.0, (cand["z"] - Z_THRESH) * 0.45))
        eff_mult = min(2.2, mult * z_boost)
        notional = min(
            float(pf["balance"]) * MAX_LEV * 0.24,
            float(pf["balance"]) * (BASE_RISK_PCT / abs(HARD_STOP)) * eff_mult,
        )
        if notional < 15.0:
            continue
        positions[sym] = {
            "entry": cand["price"],
            "last_price": cand["price"],
            "peak_price": cand["price"],
            "size_usdt": round(notional, 2),
            "beta": round(cand["beta"], 2),
            "z": round(cand["z"], 2),
            "conf": cand["conf"],
            "hedged": False,
            "unr_pnl": 0.0,
            "open_ts": int(time.time()),
        }
        coin = cand["coin"]
        log_trade(coin, cand["z"], cand["conf"], cand["beta"], False, "ВХОД", 0.0, f"Множитель {eff_mult:.2f}x")
        send_tg(
            f"🌹 <b>НОВЫЙ ПРОБОЙ • {coin}</b>\n"
            f"Импульс: <b>+{cand['z']:.2f}σ</b> • Объём: <b>×{cand['vol_x']:.2f}</b>\n"
            f"Ставка: <b>{notional:.0f} USDT</b> (множитель {eff_mult:.2f}×)"
        )
        opened_now += 1
    save_portfolio(pf)
    send_tg(build_pulse_report(pf, btc_df, disp, is_night))
if __name__ == "__main__":
    main()
