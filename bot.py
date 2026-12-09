import os
import json
import time
import math
import hmac
import base64
import hashlib
import urllib.request
import urllib.parse
from datetime import datetime, timezone, timedelta

# ==============================================================================
# 🪽 ARCHANGEL • LUX CORE v36.0 — FULL DUAL-WING QUANTUM & ARBITRAGE ENGINE
# ==============================================================================
ENGINE_NAME = "ARCHANGEL • LUX CORE v36.0"

OKX_API_KEY = os.getenv("OKX_API_KEY", "").strip()
OKX_SECRET_KEY = os.getenv("OKX_SECRET_KEY", "").strip()
OKX_PASSPHRASE = os.getenv("OKX_PASSPHRASE", "").strip()
TG_TOKEN = os.getenv("TG_BOT_TOKEN", "").strip()
TG_CHAT_ID = os.getenv("TG_CHAT_ID", "").strip()

MODE = os.getenv("BOT_MODE", "PAPER").strip().upper()
DRY_RUN = os.getenv("DRY_RUN", "1").strip() == "1"
START_BALANCE = 1000.0
STATE_FILE = "state.json"

OKX_HOST = "https://www." + "okx.com"
BINANCE_HOST = "https://api." + "binance.com"
FG_HOST = "https://api." + "alternative.me"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

TOXIC_HOURS = {14, 19, 21}
GOLDEN_HOURS = {6, 11, 15}


def msk_now():
    return datetime.now(timezone.utc) + timedelta(hours=3)


def http_get_json(url, params=None, headers=None, timeout=10):
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers=headers or HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_tg(text):
    if not TG_TOKEN or not TG_CHAT_ID:
        return
    try:
        url = f"https://telegram.org{TG_TOKEN}/sendMessage"
        payload = json.dumps({
            "chat_id": TG_CHAT_ID,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True
        }).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=8)
    except Exception as e:
        print(f"[TG ERROR] {e}")


def fetch_fear_greed():
    try:
        url = "/".join([FG_HOST, "fng", ""])
        res = http_get_json(url, {"limit": "1", "format": "json"}, timeout=6).get("data", [])
        if res:
            return int(res[0]["value"]), str(res[0].get("value_classification", "Neutral"))
    except Exception:
        pass
    return 50, "Neutral"


def okx_private_post(path, body_dict):
    if not (OKX_API_KEY and OKX_SECRET_KEY and OKX_PASSPHRASE):
        return {"code": "-1", "msg": "No API keys"}
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    body_str = json.dumps(body_dict)
    sign_str = ts + "POST" + path + body_str
    mac = hmac.new(OKX_SECRET_KEY.encode("utf-8"), sign_str.encode("utf-8"), hashlib.sha256)
    sign = base64.b64encode(mac.digest()).decode("utf-8")
    hdrs = {
        "OK-ACCESS-KEY": OKX_API_KEY,
        "OK-ACCESS-SIGN": sign,
        "OK-ACCESS-TIMESTAMP": ts,
        "OK-ACCESS-PASSPHRASE": OKX_PASSPHRASE,
        "Content-Type": "application/json",
        "User-Agent": HEADERS["User-Agent"]
    }
    req = urllib.request.Request(OKX_HOST + path, data=body_str.encode("utf-8"), headers=hdrs, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def default_state():
    now = msk_now()
    return {
        "engine": ENGINE_NAME,
        "mode": MODE,
        "dry_run": DRY_RUN,
        "balance": START_BALANCE,
        "peak_balance": START_BALANCE,
        "max_dd_pct": 0.0,
        "wins": 0,
        "losses": 0,
        "gross_win": 0.0,
        "gross_loss": 0.0,
        "hot_hand": True,
        "day_str": now.strftime("%Y-%m-%d"),
        "day_start_bal": START_BALANCE,
        "halted_day": False,
        "positions": {},
        "history": [],
        "equity_curve": [{"ts": now.strftime("%d.%m %H:%M"), "bal": START_BALANCE}],
        "prev_ricci": {},
        "telemetry": {
            "fng_val": 50,
            "fng_label": "Neutral",
            "btc_regime": "SCANNING",
            "net_sync": 0.0,
            "dispersion": 0.0,
            "radar_coins": [],
            "msk_hour": now.hour
        },
        "trinity_shadow": {
            "balance": START_BALANCE,
            "trades": 0,
            "wins": 0,
            "pnl_total": 0.0,
            "last_l2_ratio": 1.0,
            "last_lead_lag": 0.0,
            "recent_signals": []
        },
        "last_update": ""
    }


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                st = json.load(f)
                base = default_state()
                for k, v in base.items():
                    st.setdefault(k, v)
                for k, v in base["telemetry"].items():
                    st["telemetry"].setdefault(k, v)
                for k, v in base["trinity_shadow"].items():
                    st["trinity_shadow"].setdefault(k, v)
                return st
        except Exception:
            pass
    return default_state()


def save_state(st):
    st["engine"] = ENGINE_NAME
    st["mode"] = MODE
    st["dry_run"] = DRY_RUN
    st["last_update"] = msk_now().strftime("%Y-%m-%d %H:%M:%S МСК")
    if len(st["equity_curve"]) > 400:
        st["equity_curve"] = st["equity_curve"][-400:]
    if len(st["history"]) > 150:
        st["history"] = st["history"][-150:]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)
# ==============================================================================
# 🪽 МОДУЛЬ 2: КВАНТОВАЯ ТОПОЛОГИЯ РИЧЧИ, ХЁРСТ И ЗАГРУЗКА ДАННЫХ OKX
# ==============================================================================
def fetch_okx_candles(inst_id, limit=70):
    url = "/".join([OKX_HOST, "api", "v5", "market", "candles"])
    try:
        res = http_get_json(url, {"instId": inst_id, "bar": "1H", "limit": str(limit)}, timeout=8)
        raw = res.get("data", [])
        if not raw or len(raw) < 62:
            return None
        raw = list(reversed(raw))
        closed = raw[:-1]
        ts = [int(x[0]) for x in closed]
        o = [float(x[1]) for x in closed]
        h = [float(x[2]) for x in closed]
        l = [float(x[3]) for x in closed]
        c = [float(x[4]) for x in closed]
        v = [float(x[5]) for x in closed]
        ret = [0.0] + [(c[i] - c[i - 1]) / max(1e-12, c[i - 1]) for i in range(1, len(c))]
        tr = [h[0] - l[0]] + [
            max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
            for i in range(1, len(c))
        ]
        atr_pct = (sum(tr[-14:]) / 14.0) / max(1e-12, c[-1])
        vol_ma = sum(v[-25:-1]) / 24.0 if len(v) >= 25 else (sum(v[:-1]) / max(1, len(v) - 1))
        vol_x = v[-1] / max(1e-12, vol_ma)
        return {
            "inst": inst_id,
            "ts": ts,
            "o": o,
            "h": h,
            "l": l,
            "c": c,
            "v": v,
            "ret": ret,
            "atr_pct": atr_pct,
            "vol_x": vol_x
        }
    except Exception:
        return None


def get_top_okx_swaps(top_n=35):
    url = "/".join([OKX_HOST, "api", "v5", "market", "tickers"])
    res = http_get_json(url, {"instType": "SWAP"}, timeout=10).get("data", [])
    cands = []
    for item in res:
        inst = item.get("instId", "")
        if inst.endswith("-USDT-SWAP") and not inst.startswith(("BTC-", "USDC-", "USDT-", "EURT-")):
            vol = float(item.get("volCcy24h") or 0.0)
            cands.append((inst, vol))
    cands.sort(key=lambda x: x[1], reverse=True)
    return [x[0] for x in cands[:top_n]]


def calc_ema(vals, span):
    alpha = 2.0 / (span + 1.0)
    ema = [vals[0]]
    for x in vals[1:]:
        ema.append(alpha * x + (1.0 - alpha) * ema[-1])
    return ema


def pearson_corr(x, y):
    n = len(x)
    if n < 5:
        return 0.0
    mx = sum(x) / n
    my = sum(y) / n
    num = sum((x[i] - mx) * (y[i] - my) for i in range(n))
    den_x = sum((x[i] - mx) ** 2 for i in range(n))
    den_y = sum((y[i] - my) ** 2 for i in range(n))
    den = math.sqrt(den_x * den_y)
    return (num / den) if den > 1e-12 else 0.0


def calc_hurst_and_efficiency(c_arr, r_arr):
    c24 = c_arr[-24:]
    r24 = r_arr[-24:]
    path = sum(abs(c24[i] - c24[i - 1]) for i in range(1, len(c24)))
    eff = abs(c24[-1] - c24[0]) / max(1e-12, path)
    mean_r = sum(r24) / len(r24)
    dev, s = [], 0.0
    for r in r24:
        s += (r - mean_r)
        dev.append(s)
    std_r = math.sqrt(sum((r - mean_r) ** 2 for r in r24) / len(r24))
    rs = (max(dev) - min(dev)) / max(1e-12, std_r)
    hurst = math.log(max(1.01, rs)) / math.log(24.0)
    return hurst, eff


def compute_ricci_topology(market_map):
    syms = list(market_map.keys())
    n = len(syms)
    if n < 6:
        return 0.0, {}
    d_mat = [[0.0] * n for _ in range(n)]
    sum_c = 0.0
    sum_d = 0.0
    for i in range(n):
        ri = market_map[syms[i]]["ret"][-24:]
        for j in range(i + 1, n):
            rj = market_map[syms[j]]["ret"][-24:]
            c = max(-1.0, min(1.0, pearson_corr(ri, rj)))
            d = math.sqrt(max(0.0, 2.0 * (1.0 - c)))
            d_mat[i][j] = d
            d_mat[j][i] = d
            sum_c += 2.0 * c
            sum_d += 2.0 * d
    net_sync = sum_c / max(1, n * (n - 1))
    mean_d = sum_d / max(1, n * n)
    ricci_map = {}
    for i in range(n):
        neighbors = sorted(d_mat[i])[1:5]
        local_d = sum(neighbors) / max(1, len(neighbors))
        ricci_map[syms[i]] = 1.0 - (local_d / max(1e-6, mean_d))
    return net_sync, ricci_map
# ==============================================================================
# 🪽 МОДУЛЬ 3: ИСПОЛНИТЕЛЬНЫЙ КОНТУР МАКРО-КРЫЛА И ТЕЛЕМЕТРИЯ РАДАРОВ
# ==============================================================================
def place_okx_order(inst_id, side, notional_usdt, px):
    if MODE != "LIVE" or DRY_RUN:
        return True, "PAPER_OK"
    try:
        sz = max(1, int(round(notional_usdt / max(1e-9, px))))
        body = {
            "instId": inst_id,
            "tdMode": "cross",
            "side": "buy" if side == "LONG" else "sell",
            "posSide": "long" if side == "LONG" else "short",
            "ordType": "market",
            "sz": str(sz)
        }
        res = okx_private_post("/api/v5/trade/order", body)
        return str(res.get("code")) == "0", str(res.get("msg", ""))
    except Exception as e:
        return False, str(e)


def close_okx_order(inst_id, side, notional_usdt, px):
    if MODE != "LIVE" or DRY_RUN:
        return True, "PAPER_CLOSED"
    try:
        sz = max(1, int(round(notional_usdt / max(1e-9, px))))
        body = {
            "instId": inst_id,
            "tdMode": "cross",
            "side": "sell" if side == "LONG" else "buy",
            "posSide": "long" if side == "LONG" else "short",
            "ordType": "market",
            "reduceOnly": True,
            "sz": str(sz)
        }
        res = okx_private_post("/api/v5/trade/order", body)
        return str(res.get("code")) == "0", str(res.get("msg", ""))
    except Exception as e:
        return False, str(e)


def run_macro_seraphim_cycle(st):
    now = msk_now()
    day_str = now.strftime("%Y-%m-%d")
    msk_h = now.hour
    st["telemetry"]["msk_hour"] = msk_h
    if st.get("day_str") != day_str:
        st["day_str"] = day_str
        st["day_start_bal"] = st["balance"]
        st["halted_day"] = False

    fng_val, fng_label = fetch_fear_greed()
    st["telemetry"]["fng_val"] = fng_val
    st["telemetry"]["fng_label"] = fng_label

    btc = fetch_okx_candles("BTC-USDT-SWAP", limit=70)
    if not btc:
        print("[MACRO] Ошибка загрузки BTC")
        return

    ema20 = calc_ema(btc["c"], 20)
    ema50 = calc_ema(btc["c"], 50)
    btc_px = btc["c"][-1]
    btc_ret = btc["ret"][-1]
    is_bull = (btc_px > ema50[-1]) and (ema20[-1] > ema50[-1]) and (ema20[-1] > ema20[-2]) and (btc_ret > -0.010)
    is_bear = (btc_px < ema50[-1]) and (ema20[-1] < ema50[-1]) and (ema20[-1] < ema20[-2]) and (btc_ret < 0.010)
    regime_str = "☀️ SOLAR BULL" if is_bull else ("🌑 ECLIPSE BEAR" if is_bear else "⚖️ EQUILIBRIUM")
    st["telemetry"]["btc_regime"] = regime_str

    top_insts = get_top_okx_swaps(35)
    market_map = {}
    for inst in top_insts:
        d = fetch_okx_candles(inst, limit=70)
        if d is not None:
            market_map[inst] = d
        time.sleep(0.04)

    net_sync, ricci_map = compute_ricci_topology(market_map)
    st["telemetry"]["net_sync"] = round(net_sync, 4)

    # 1. Сопровождение открытых позиций
    for inst in list(st["positions"].keys()):
        pos = st["positions"][inst]
        d = market_map.get(inst) or fetch_okx_candles(inst, limit=15)
        if not d:
            continue
        px, hi, lo = d["c"][-1], d["h"][-1], d["l"][-1]
        side, entry, src = pos["side"], pos["entry"], pos["src"]
        if side == "LONG":
            pos["best"] = max(pos.get("best", entry), hi, px)
            move_pct = (px - entry) / entry
            best_pct = (pos["best"] - entry) / entry
        else:
            pos["best"] = min(pos.get("best", entry), lo, px)
            move_pct = (entry - px) / entry
            best_pct = (entry - pos["best"]) / entry

        pos["hours_open"] = pos.get("hours_open", 0) + 1
        size = pos["size"]
        tp_lvl = 0.025 if src == "CLEAR_03" else (0.036 if src in ("RICCI_L", "RICCI_S") else 0.045)

        if move_pct >= tp_lvl and not pos.get("partial", False) and size >= 25.0:
            half = round(size * 0.5, 2)
            ok, _ = close_okx_order(inst, side, half, px)
            if ok:
                p_pnl = half * move_pct - half * 0.001
                st["balance"] = round(st["balance"] + p_pnl, 2)
                pos["size"] = round(size - half, 2)
                size = pos["size"]
                pos["partial"] = True
                pos["stop"] = 0.003
                if p_pnl >= 0:
                    st["gross_win"] = round(st["gross_win"] + p_pnl, 2)
                else:
                    st["gross_loss"] = round(st["gross_loss"] + abs(p_pnl), 2)
                send_tg(
                    f"✨ <b>ARCHANGEL • ЧАСТИЧНЫЙ СВЕТ (50%)</b>\n"
                    f"🪽 Актив: <b>{inst.replace('-USDT-SWAP','')}</b> ({side} • {src})\n"
                    f"💫 Профит 50%: <b>{p_pnl:+.2f} $</b> ({move_pct*100:+.2f}%)\n"
                    f"🛡️ Остаток переведён в <b>Безубыток (+0.3%)</b>"
                )

        close_reason = None
        if best_pct >= (tp_lvl * 0.85) and (best_pct - move_pct) >= pos["trail"]:
            close_reason = "ATR-Трейлинг Света"
        elif move_pct <= pos["stop"]:
            close_reason = "Защита Безубытка" if pos.get("partial") else "Световой Стоп-Щит"
        elif pos["hours_open"] >= pos["max_h"]:
            close_reason = "Временной Предел"

        if close_reason:
            ok, _ = close_okx_order(inst, side, size, px)
            if ok:
                net_pnl = size * move_pct - size * 0.001
                st["balance"] = round(st["balance"] + net_pnl, 2)
                if net_pnl >= 0:
                    st["wins"] += 1
                    st["gross_win"] = round(st["gross_win"] + net_pnl, 2)
                    st["hot_hand"] = True
                else:
                    st["losses"] += 1
                    st["gross_loss"] = round(st["gross_loss"] + abs(net_pnl), 2)
                    st["hot_hand"] = False
                st["history"].append({
                    "ts": now.strftime("%d.%m %H:%M"),
                    "inst": inst.replace("-USDT-SWAP", ""),
                    "side": side,
                    "src": src,
                    "pnl": round(net_pnl, 2),
                    "pct": round(move_pct * 100, 2),
                    "reason": close_reason
                })
                badge = "🌟" if net_pnl >= 0 else "🌘"
                send_tg(
                    f"{badge} <b>ARCHANGEL • ЗАКРЫТИЕ ПОТОКА</b>\n"
                    f"🪽 Пара: <b>{inst.replace('-USDT-SWAP','')}</b> ({side} • {src})\n"
                    f"⚡ Итог: <b>{net_pnl:+.2f} $</b> ({move_pct*100:+.2f}%)\n"
                    f"🧭 Причина: <i>{close_reason}</i>\n"
                    f"💎 Баланс Ядра: <b>{st['balance']:.2f} $</b>"
                )
                del st["positions"][inst]

    if st["day_start_bal"] > 0 and ((st["balance"] - st["day_start_bal"]) / st["day_start_bal"]) <= -0.040:
        st["halted_day"] = True

    st["peak_balance"] = max(st["peak_balance"], st["balance"])
    dd_now = (st["peak_balance"] - st["balance"]) / max(1.0, st["peak_balance"])
    st["max_dd_pct"] = round(max(st["max_dd_pct"], dd_now * 100.0), 2)
    st["equity_curve"].append({"ts": now.strftime("%d.%m %H:%M"), "bal": st["balance"]})

    # 2. Сканирование 35 пар и сбор телеметрии для живых радаров
    btc_win = btc["ret"][-60:]
    mean_b = sum(btc_win) / len(btc_win)
    var_b = sum((x - mean_b) ** 2 for x in btc_win) / len(btc_win)
    prev_ricci = st.get("prev_ricci", {})
    rets_now = []
    cands = []
    radar_coins = []

    for inst, d in market_map.items():
        rets_now.append(d["ret"][-1])
        r_node = ricci_map.get(inst, 0.0)
        d_ricci = r_node - prev_ricci.get(inst, r_node)
        prev_ricci[inst] = r_node
        c_arr = d["c"]
        r_arr = d["ret"]
        hurst, eff = calc_hurst_and_efficiency(c_arr, r_arr)
        vol_x = d["vol_x"]
        atr_p = d["atr_pct"]

        power_pct = min(99, max(5, int(abs(r_node) * 110 + vol_x * 12 + eff * 35)))
        radar_coins.append({
            "sym": inst.replace("-USDT-SWAP", ""),
            "imp": round(r_arr[-1] * 100, 2),
            "vx": round(vol_x, 2),
            "ricci": round(r_node, 3),
            "eff": round(eff * 100, 1),
            "hurst": round(hurst * 100, 1),
            "power": power_pct
        })

        if (msk_h in TOXIC_HOURS) or st["halted_day"] or len(st["positions"]) >= 4 or inst in st["positions"] or var_b <= 1e-10:
            continue
        move_6h = (c_arr[-1] - c_arr[-7]) / max(1e-12, c_arr[-7])
        d_stop = -max(0.016, min(0.034, atr_p * 1.70))
        d_trail = max(0.009, min(0.022, atr_p * 1.15))

        if msk_h == 3 and move_6h < -0.050 and vol_x >= 1.50 and btc_ret > -0.015:
            k_c03 = 1.70 if fng_val < 35 else 1.50
            cands.append((abs(move_6h) * 45.0 + vol_x * 2.0, inst, "LONG", "CLEAR_03", c_arr[-1], d_stop, d_trail, k_c03, 4, r_arr[-48:], r_node))
            continue
        if msk_h < 6:
            continue
        if r_node > 0.35 and d_ricci > 0.025 and move_6h < -0.060 and vol_x >= 1.70 and btc_ret > -0.012:
            k_rl = 1.95 if fng_val < 35 else 1.80
            cands.append((r_node * 18.0 + d_ricci * 35.0 + abs(move_6h) * 25.0, inst, "LONG", "RICCI_L", c_arr[-1], d_stop, d_trail, k_rl, 8, r_arr[-48:], r_node))
            continue
        if r_node > 0.32 and d_ricci > 0.020 and move_6h > 0.068 and hurst < 0.65 and vol_x >= 1.80 and btc_ret < 0.008 and fng_val > 42:
            k_rs = 1.75 if fng_val > 68 else 1.45
            cands.append((r_node * 16.0 + move_6h * 22.0, inst, "SHORT", "RICCI_S", c_arr[-1], d_stop, d_trail, k_rs, 8, r_arr[-48:], r_node))
            continue
        if atr_p > 0.034:
            continue
        a_win = r_arr[-60:]
        mean_a = sum(a_win) / len(a_win)
        cov_ab = sum((a_win[k] - mean_a) * (btc_win[k] - mean_b) for k in range(60)) / 60.0
        beta = max(0.3, min(2.8, cov_ab / var_b))
        resid = [a_win[k] - beta * btc_win[k] for k in range(60)]
        mean_res = sum(resid[:-1]) / 59.0
        std_r = math.sqrt(sum((x - mean_res) ** 2 for x in resid[:-1]) / 59.0)
        if std_r <= 1e-6:
            continue
        z_now = resid[-1] / std_r
        z_prev = resid[-2] / std_r
        rng = max(1e-9, d["h"][-1] - d["l"][-1])
        o_px, h_px, l_px, c_px = d["o"][-1], d["h"][-1], d["l"][-1], d["c"][-1]
        is_laminar = (eff >= 0.45 and hurst >= 0.62)
        kelly_mult = 1.25 if is_laminar else 0.95
        if is_bull:
            u_wick = (h_px - max(o_px, c_px)) / rng
            c_pos = (c_px - l_px) / rng
            if vol_x < 1.55 or z_now < 2.85 or (z_now - z_prev) <= 0.18 or u_wick > 0.30 or c_pos < 0.66 or btc_ret < -0.010:
                continue
            cands.append((z_now * (1.2 if is_laminar else 1.0), inst, "LONG", "TREND", c_px, d_stop, d_trail, kelly_mult, 24, r_arr[-48:], r_node))
        elif is_bear and net_sync <= 0.65:
            l_wick = (min(o_px, c_px) - l_px) / rng
            c_pos = (h_px - c_px) / rng
            if move_6h < -0.090:
                continue
            if vol_x < 1.85 or z_now > -2.85 or (z_prev - z_now) <= 0.30 or l_wick > 0.22 or c_pos < 0.72:
                continue
            cands.append((abs(z_now) * (1.2 if is_laminar else 1.0), inst, "SHORT", "TREND", c_px, d_stop, d_trail, kelly_mult, 24, r_arr[-48:], r_node))

    st["prev_ricci"] = prev_ricci
    disp = math.sqrt(sum((x - (sum(rets_now) / max(1, len(rets_now)))) ** 2 for x in rets_now) / max(1, len(rets_now))) if len(rets_now) >= 10 else 0.0
    radar_coins.sort(key=lambda x: x["power"], reverse=True)
    st["telemetry"]["dispersion"] = round(disp * 100, 2)
    st["telemetry"]["radar_coins"] = radar_coins[:6]

    cands.sort(key=lambda x: x[0], reverse=True)
    eq_len = len(st["equity_curve"])
    b15 = st["equity_curve"][-360]["bal"] if eq_len >= 360 else START_BALANCE
    post_euph = ((st["balance"] - b15) / max(1.0, b15)) > 0.30
    mult = (1.25 if msk_h in GOLDEN_HOURS else 1.0) * (1.0 if st["hot_hand"] else 0.60) * (0.65 if post_euph else 1.0)

    for score, inst, side, src, px, d_stop, d_trail, k_mult, max_h, ar48, r_node in cands:
        if len(st["positions"]) >= 4:
            break
        if src == "TREND" and disp < 0.010:
            continue
        corr_lim = 0.85 if src in ("RICCI_L", "RICCI_S", "CLEAR_03") else 0.70
        if any(o in market_map and pearson_corr(ar48, market_map[o]["ret"][-48:]) > corr_lim for o in st["positions"]):
            continue
        slot_cap = 2.90 if src in ("RICCI_L", "RICCI_S", "CLEAR_03") else 1.90
        notional = min(st["balance"] * slot_cap, st["balance"] * (0.022 / abs(d_stop)) * mult * k_mult)
        if notional < 15.0:
            continue
        ok, _ = place_okx_order(inst, side, notional, px)
        if ok:
            st["positions"][inst] = {
                "side": side,
                "src": src,
                "entry": px,
                "best": px,
                "size": round(notional, 2),
                "stop": d_stop,
                "trail": d_trail,
                "partial": False,
                "hours_open": 0,
                "max_h": max_h,
                "opened_at": now.strftime("%d.%m %H:%M")
            }
            dir_icon = "☀️ LONG" if side == "LONG" else "🌑 SHORT"
            send_tg(
                f"🪽 <b>ARCHANGEL • ЛУЧ ВХОДА ({src})</b>\n"
                f"✨ Актив: <b>{inst.replace('-USDT-SWAP','')}</b> | {dir_icon}\n"
                f"💎 Объём: <b>{notional:.2f} $</b> | Вход: <code>{px}</code>\n"
                f"🔮 Риччи: <b>{r_node:+.2f}</b> | Страх/Жадность: <b>{fng_val}</b>\n"
                f"🛡️ Стоп-щит: <b>{d_stop*100:.2f}%</b> | Трейлинг: <b>{d_trail*100:.2f}%</b>"
            )


# ==============================================================================
# ⚡ МОДУЛЬ 4: МИКРО-КРЫЛО TRINITY LUX (ЖИВОЙ СКАН СТАКАНОВ L2 И СПРЕДОВ)
# ==============================================================================
def check_orderbook_l2_vacuum(inst_id, side):
    url = "/".join([OKX_HOST, "api", "v5", "market", "books"])
    try:
        data = http_get_json(url, {"instId": inst_id, "sz": "20"}, timeout=5).get("data", [])
        if not data:
            return False, 1.0
        asks = data[0].get("asks", [])
        bids = data[0].get("bids", [])
        bid_vol = sum(float(x[1]) * float(x[0]) for x in bids[:10])
        ask_vol = sum(float(x[1]) * float(x[0]) for x in asks[:10])
        if side == "LONG":
            ratio = bid_vol / max(1e-6, ask_vol)
            return ratio >= 2.8, round(ratio, 2)
        else:
            ratio = ask_vol / max(1e-6, bid_vol)
            return ratio >= 2.8, round(ratio, 2)
    except Exception:
        return False, 1.0


def run_trinity_micro_wing(st, duration_sec=600):
    shadow = st["trinity_shadow"]
    start_t = time.time()
    prev_bin = {}
    open_micro = {}
    watch_coins = ["ETH", "SOL", "XRP", "DOGE", "SUI", "PEPE", "LINK", "AVAX", "ADA", "TON"]

    while (time.time() - start_t) < duration_sec:
        try:
            bin_all = http_get_json("/".join([BINANCE_HOST, "api", "v3", "ticker", "price"]), timeout=5)
            bin_map = {x["symbol"]: float(x["price"]) for x in bin_all if x["symbol"].endswith("USDT")}
            okx_swap = http_get_json("/".join([OKX_HOST, "api", "v5", "market", "tickers"]), {"instType": "SWAP"}, timeout=5).get("data", [])
            okx_spot = http_get_json("/".join([OKX_HOST, "api", "v5", "market", "tickers"]), {"instType": "SPOT"}, timeout=5).get("data", [])
            swap_map = {x["instId"]: float(x["last"]) for x in okx_swap if x["instId"].endswith("-USDT-SWAP")}
            spot_map = {x["instId"]: float(x["last"]) for x in okx_spot if x["instId"].endswith("-USDT")}
        except Exception:
            time.sleep(5)
            continue

        for sym in list(open_micro.keys()):
            pos = open_micro[sym]
            cur_px = swap_map.get(f"{sym}-USDT-SWAP", pos["entry"])
            mv = ((cur_px - pos["entry"]) / pos["entry"]) if pos["side"] == "LONG" else ((pos["entry"] - cur_px) / pos["entry"])
            age = time.time() - pos["t0"]
            if mv >= 0.0065 or mv <= -0.0040 or age >= 180:
                net_pct = mv - 0.001
                pnl = round(pos["size"] * net_pct, 2)
                shadow["balance"] = round(shadow["balance"] + pnl, 2)
                shadow["pnl_total"] = round(shadow["pnl_total"] + pnl, 2)
                shadow["trades"] += 1
                if pnl >= 0:
                    shadow["wins"] += 1
                shadow["recent_signals"].append({
                    "ts": msk_now().strftime("%H:%M:%S"),
                    "sym": sym,
                    "side": pos["side"],
                    "edge": pos["edge"],
                    "pnl": pnl,
                    "pct": round(net_pct * 100, 2)
                })
                if len(shadow["recent_signals"]) > 30:
                    shadow["recent_signals"] = shadow["recent_signals"][-30:]
                del open_micro[sym]

        max_ll = 0.0
        for sym in watch_coins:
            b_px = bin_map.get(f"{sym}USDT")
            o_perp = swap_map.get(f"{sym}-USDT-SWAP")
            o_spot = spot_map.get(f"{sym}-USDT")
            if not (b_px and o_perp and o_spot):
                continue
            p_prev = prev_bin.get(sym, b_px)
            prev_bin[sym] = b_px
            lead_lag = (b_px - o_perp) / max(1e-12, o_perp)
            if abs(lead_lag) > abs(max_ll):
                max_ll = lead_lag
            if sym in open_micro or len(open_micro) >= 2:
                continue
            bin_impulse = (b_px - p_prev) / max(1e-12, p_prev)
            basis_gap = (o_spot - o_perp) / max(1e-12, o_perp)

            if bin_impulse > 0.0025 and lead_lag > 0.0032 and basis_gap > 0.0015:
                vac_ok, l2_rat = check_orderbook_l2_vacuum(f"{sym}-USDT-SWAP", "LONG")
                shadow["last_l2_ratio"] = l2_rat
                if vac_ok:
                    sz = round(min(400.0, shadow["balance"] * 0.25), 2)
                    open_micro[sym] = {
                        "side": "LONG",
                        "entry": o_perp,
                        "size": sz,
                        "t0": time.time(),
                        "edge": f"Lead+{lead_lag*100:.2f}% | L2×{l2_rat}"
                    }
            elif bin_impulse < -0.0025 and lead_lag < -0.0032 and basis_gap < -0.0015:
                vac_ok, l2_rat = check_orderbook_l2_vacuum(f"{sym}-USDT-SWAP", "SHORT")
                shadow["last_l2_ratio"] = l2_rat
                if vac_ok:
                    sz = round(min(400.0, shadow["balance"] * 0.25), 2)
                    open_micro[sym] = {
                        "side": "SHORT",
                        "entry": o_perp,
                        "size": sz,
                        "t0": time.time(),
                        "edge": f"Lead{lead_lag*100:.2f}% | L2×{l2_rat}"
                    }
        shadow["last_lead_lag"] = round(max_ll * 100, 3)
        time.sleep(5)


def main():
    st = load_state()
    run_macro_seraphim_cycle(st)
    save_state(st)
    run_trinity_micro_wing(st, duration_sec=600)
    save_state(st)


if __name__ == "__main__":
    main()
