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
Z_CALM_THRESHOLD = 3.05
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
    try:
        r = requests.post("https://" + "api.telegram.org/bot" + TG_TOKEN + "/sendMessage", json={"chat_id": TG_CHAT_ID, "text": text, "parse_mode": "HTML"}, timeout=15)
        print("TG:", r.status_code)
    except Exception as e:
        print("TG ERR:", e)
def render_bar(val, max_val, length=8, fill="🩸", empty="▫️"):
    ratio = max(0.0, min(1.0, abs(val) / max_val))
    filled = int(round(ratio * length))
    return fill * filled + empty * (length - filled)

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
        "stats_by_side": {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "BLOOD_SHORT": {"w": 0, "l": 0, "pnl": 0.0}},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "disp_floor_pct": 0.0, "btc_regime": "NEUTRAL", "last_update": ""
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
def render_bar(val, max_val, length=8, fill="🩸", empty="▫️"):
    ratio = max(0.0, min(1.0, abs(val) / max_val))
    filled = int(round(ratio * length))
    return fill * filled + empty * (length - filled)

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
        "stats_by_side": {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "BLOOD_SHORT": {"w": 0, "l": 0, "pnl": 0.0}},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "disp_floor_pct": 0.0, "btc_regime": "NEUTRAL", "last_update": ""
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
def render_bar(val, max_val, length=8, fill="🩸", empty="▫️"):
    ratio = max(0.0, min(1.0, abs(val) / max_val))
    filled = int(round(ratio * length))
    return fill * filled + empty * (length - filled)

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
        "stats_by_side": {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "BLOOD_SHORT": {"w": 0, "l": 0, "pnl": 0.0}},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "disp_floor_pct": 0.0, "btc_regime": "NEUTRAL", "last_update": ""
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
def render_bar(val, max_val, length=8, fill="🩸", empty="▫️"):
    ratio = max(0.0, min(1.0, abs(val) / max_val))
    filled = int(round(ratio * length))
    return fill * filled + empty * (length - filled)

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
        "stats_by_side": {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "BLOOD_SHORT": {"w": 0, "l": 0, "pnl": 0.0}},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "disp_floor_pct": 0.0, "btc_regime": "NEUTRAL", "last_update": ""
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
def render_bar(val, max_val, length=8, fill="🩸", empty="▫️"):
    ratio = max(0.0, min(1.0, abs(val) / max_val))
    filled = int(round(ratio * length))
    return fill * filled + empty * (length - filled)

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
        "stats_by_side": {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "BLOOD_SHORT": {"w": 0, "l": 0, "pnl": 0.0}},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "disp_floor_pct": 0.0, "btc_regime": "NEUTRAL", "last_update": ""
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
def render_bar(val, max_val, length=8, fill="🩸", empty="▫️"):
    ratio = max(0.0, min(1.0, abs(val) / max_val))
    filled = int(round(ratio * length))
    return fill * filled + empty * (length - filled)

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
        "stats_by_side": {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "BLOOD_SHORT": {"w": 0, "l": 0, "pnl": 0.0}},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "disp_floor_pct": 0.0, "btc_regime": "NEUTRAL", "last_update": ""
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
def render_bar(val, max_val, length=8, fill="🩸", empty="▫️"):
    ratio = max(0.0, min(1.0, abs(val) / max_val))
    filled = int(round(ratio * length))
    return fill * filled + empty * (length - filled)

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
        "stats_by_side": {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "BLOOD_SHORT": {"w": 0, "l": 0, "pnl": 0.0}},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "disp_floor_pct": 0.0, "btc_regime": "NEUTRAL", "last_update": ""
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
def render_bar(val, max_val, length=8, fill="🩸", empty="▫️"):
    ratio = max(0.0, min(1.0, abs(val) / max_val))
    filled = int(round(ratio * length))
    return fill * filled + empty * (length - filled)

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
        "stats_by_side": {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "BLOOD_SHORT": {"w": 0, "l": 0, "pnl": 0.0}},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "disp_floor_pct": 0.0, "btc_regime": "NEUTRAL", "last_update": ""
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
def render_bar(val, max_val, length=8, fill="🩸", empty="▫️"):
    ratio = max(0.0, min(1.0, abs(val) / max_val))
    filled = int(round(ratio * length))
    return fill * filled + empty * (length - filled)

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
        "stats_by_side": {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "BLOOD_SHORT": {"w": 0, "l": 0, "pnl": 0.0}},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "disp_floor_pct": 0.0, "btc_regime": "NEUTRAL", "last_update": ""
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
def render_bar(val, max_val, length=8, fill="🩸", empty="▫️"):
    ratio = max(0.0, min(1.0, abs(val) / max_val))
    filled = int(round(ratio * length))
    return fill * filled + empty * (length - filled)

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
        "stats_by_side": {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "BLOOD_SHORT": {"w": 0, "l": 0, "pnl": 0.0}},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "disp_floor_pct": 0.0, "btc_regime": "NEUTRAL", "last_update": ""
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
def render_bar(val, max_val, length=8, fill="🩸", empty="▫️"):
    ratio = max(0.0, min(1.0, abs(val) / max_val))
    filled = int(round(ratio * length))
    return fill * filled + empty * (length - filled)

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
        "stats_by_side": {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "BLOOD_SHORT": {"w": 0, "l": 0, "pnl": 0.0}},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "disp_floor_pct": 0.0, "btc_regime": "NEUTRAL", "last_update": ""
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
def render_bar(val, max_val, length=8, fill="🩸", empty="▫️"):
    ratio = max(0.0, min(1.0, abs(val) / max_val))
    filled = int(round(ratio * length))
    return fill * filled + empty * (length - filled)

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
        "stats_by_side": {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "BLOOD_SHORT": {"w": 0, "l": 0, "pnl": 0.0}},
        "pnl_history": [], "equity_curve": [{"ts": int(time.time()), "bal": START_BALANCE}],
        "dispersion_pct": 0.0, "disp_floor_pct": 0.0, "btc_regime": "NEUTRAL", "last_update": ""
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
        curr_price = float(data_map[sym]["c"].iloc[-1]) if sym in data_map else float(pos.get("last_price", pos["entry"]))
        pos["last_price"] = curr_price

        direction = 1.0 if pos["side"] == "LONG" else -1.0
        btc_danger = (pos["side"] == "LONG" and btc_now < b24_now) or (pos["side"] == "BLOOD_SHORT" and btc_now > b24_now)
        if btc_danger and not pos.get("hedged", False):
            pos["hedged"] = True
            pos["hedge_eb"] = btc_now
            pos["hedge_cost"] = pos.get("hedge_cost", 0.0) + pos["size_usdt"] * pos["beta"] * BASE_COST
            send_tg(
                f"🛡 <b>АКТИВИРОВАН BETA-HEDGE • {coin}</b>\n"
                f"╭────────────────────\n"
                f"│ ⚠️ BTC вышел за EMA24 (<b>{btc_now:.0f} $</b>)\n"
                f"│ 🔒 Открыта страховка с β = <b>{pos['beta']:.2f}</b>\n"
                f"╰────────────────────"
            )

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
            state["pnl_history"].append({"ts": now_ts, "pnl": net_pnl, "side": pos["side"]})
            sd = pos["side"]
            if sd in state["stats_by_side"]:
                state["stats_by_side"][sd]["pnl"] = round(state["stats_by_side"][sd]["pnl"] + net_pnl, 2)
                state["stats_by_side"][sd]["w" if net_pnl > 0 else "l"] += 1
            if net_pnl > 0:
                state["wins"] += 1
            else:
                state["losses"] += 1
                state["cooldowns"][sym] = now_ts + COOLDOWN_HOURS * 3600
            emoji = "💚" if net_pnl > 0 else "🩸"
            log_journal(coin, sd, pos["z_entry"], pos["beta"], pos.get("hedged", False), f"{emoji} ЗАКРЫТО", net_pnl, reason)
            send_tg(
                f"{emoji} <b>ЗАКРЫТА КАПЛЯ [{sd}] • {coin}</b>\n"
                f"╭────────────────────\n"
                f"│ 💰 Итог: <b>{net_pnl:+.2f} $</b> | ⏱ <b>{hrs:.1f} ч</b>\n"
                f"│ 📝 Причина: <b>{reason}</b>\n"
                f"│ 💎 Новый баланс: <b>{state['balance']:.2f} $</b>\n"
                f"╰────────────────────"
            )
            del state["positions"][sym]
        else:
            pos["unr_pnl"] = net_pnl
            unr_total += net_pnl
    return unr_total
def run_cycle():
    state = load_state()
    state.setdefault("stats_by_side", {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "BLOOD_SHORT": {"w": 0, "l": 0, "pnl": 0.0}})
    now_ts = int(time.time())
    ex = get_exchange()
    btc_raw = fetch_candles(ex, "BTC/USDT:USDT", limit=220)
    btc_raw["ema24"] = btc_raw["c"].ewm(span=24, adjust=False).mean()
    btc_raw["ema72"] = btc_raw["c"].ewm(span=72, adjust=False).mean()
    btc_now = float(btc_raw["c"].iloc[-1])
    b24_now = float(btc_raw["ema24"].iloc[-1])
    b72_now = float(btc_raw["ema72"].iloc[-1])
    btc_diff_72 = (btc_now - b72_now) / b72_now * 100
    btc_bear = btc_now < b72_now
    state["btc_regime"] = "🩸 МЕДВЕЖИЙ (ШОРТ АКТИВЕН)" if btc_bear else "🟢 БЫЧИЙ/ФЛЭТ (ТОЛЬКО ЛОНГ)"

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
    active_z_req = Z_THRESHOLD if market_boiling else Z_CALM_THRESHOLD
    size_mult = 1.0 if market_boiling else 0.50

    for sym, df in data_map.items():
        # Используем последнюю ЗАКРЫТУЮ часовую свечу (-2) и предыдущую (-3)
        r, prev = df.iloc[-2], df.iloc[-3]
        if any(np.isnan([r["z"], prev["z"], r["vol"], r["v_avg"]])):
            continue
        z_val = float(r["z"])
        v_ratio = float(r["v"] / r["v_avg"]) if r["v_avg"] > 0 else 0.0
        coin = sym.split("/")[0]
        radar.append((abs(z_val), coin, z_val, v_ratio))

        if sym in state["positions"] or state["cooldowns"].get(sym, 0) > now_ts:
            continue
        if v_ratio >= VOL_MULT:
            if prev["z"] < active_z_req and z_val >= active_z_req:
                candidates.append((abs(z_val), sym, "LONG", r, v_ratio))
            elif prev["z"] > -active_z_req and z_val <= -active_z_req and btc_bear:
                candidates.append((abs(z_val), sym, "BLOOD_SHORT", r, v_ratio))

    radar.sort(reverse=True)
    state["radar_top"] = [{"coin": c, "z": round(z, 2), "vol_x": round(vr, 2)} for _, c, z, vr in radar[:5]]

    if not kill_active and len(state["positions"]) < MAX_SLOTS:
        candidates.sort(reverse=True)
        for z_abs, sym, side, r, v_ratio in candidates[:2]:
            if len(state["positions"]) >= MAX_SLOTS:
                break
            coin = sym.split("/")[0]
            stp = max(0.022, float(r["vol"]) * 2.2)
            raw_sz = min(state["balance"] * MAX_POS_MULT, (state["balance"] * RISK_PER_DROP) / stp)
            sz = round(raw_sz * size_mult, 2)
            entry_px = float(data_map[sym]["c"].iloc[-1])
            state["positions"][sym] = {
                "side": side, "entry": entry_px, "last_price": entry_px,
                "hedge_eb": btc_now, "beta": float(r["beta"]), "size_usdt": sz,
                "stop_pct": round(stp, 4), "max_mv": 0.0, "hedged": False,
                "hedge_cost": 0.0, "z_entry": round(float(r["z"]), 2), "opened_ts": now_ts, "unr_pnl": 0.0
            }
            icon = "🩸" if side == "BLOOD_SHORT" else "🟢"
            title = "КРОВАВАЯ КАПЛЯ [SHORT]" if side == "BLOOD_SHORT" else "ИМПУЛЬСНАЯ КАПЛЯ [LONG]"
            mode_note = "100% КИПЕНИЕ" if market_boiling else "50% ШТИЛЬ-СНАЙПЕР"
            log_journal(coin, side, float(r["z"]), float(r["beta"]), False, f"{icon} ВХОД", 0.0, f"{sz}$ | Vol x{v_ratio:.1f}")
            send_tg(
                f"{icon} <b>{title} • {coin}</b>\n"
                f"╭────────────────────\n"
                f"│ 📡 Аномалия: <b>{r['z']:+.2f}σ</b> (порог ±{active_z_req}σ)\n"
                f"│ 📊 Объём: <b>×{v_ratio:.2f}</b> | Бета: <b>{r['beta']:.2f}</b>\n"
                f"│ 💵 Ставка: <b>{sz:.2f} $</b> ({mode_note})\n"
                f"│ 🎯 Храповый стоп: <b>{stp*100:.2f}%</b>\n"
                f"╰────────────────────"
            )
    eq_now = round(state["balance"] + unr_total, 2)
    state["equity_curve"].append({"ts": now_ts, "bal": eq_now})
    state["equity_curve"] = state["equity_curve"][-150:]
    state["last_update"] = now_msk().strftime("%d.%m.%Y %H:%M МСК")
    save_state(state)

    dd_pct = (state["peak_balance"] - eq_now) / state["peak_balance"] * 100 if state["peak_balance"] > 0 else 0.0
    total_pnl = state["balance"] - START_BALANCE
    total_pct = total_pnl / START_BALANCE * 100
    s_long = state["stats_by_side"]["LONG"]
    s_short = state["stats_by_side"]["BLOOD_SHORT"]

    atm_bar = render_bar(state["dispersion_pct"], max(state["disp_floor_pct"] * 1.5, 0.1), length=8, fill="🩸", empty="🌑")
    weather = "🔥 КРОВАВЫЙ ЛИВЕНЬ (100% СТАВКА)" if market_boiling else "🌫 ТУМАН / ШТИЛЬ (СНАЙПЕР ≥3.05σ • 50%)"
    if kill_active:
        weather = "🚨 KILL-SWITCH 24Ч (ПАУЗА ПО ПРОСАДКЕ)"

    pos_lines = []
    for sym, p in state["positions"].items():
        c_name = sym.split("/")[0]
        p_icon = "🩸" if p["side"] == "BLOOD_SHORT" else "🟢"
        h_tag = "🛡 ХЕДЖ" if p.get("hedged") else "⚪ СВОБОДЕН"
        ratch = "⚡ СЖАТ" if p.get("max_mv", 0) >= p["stop_pct"] * 1.5 else f"пик +{p.get('max_mv',0)*100:.1f}%"
        hrs_p = (now_ts - p["opened_ts"]) / 3600.0
        pos_lines.append(f"│ {p_icon} <b>{c_name}</b>: <b>{p.get('unr_pnl',0):+.2f}$</b> • {hrs_p:.0f}ч • {h_tag} • {ratch}")
    pos_block = "\n".join(pos_lines) if pos_lines else "│ <i>Орбиты пусты — сканируем выброс ±{:.2f}σ</i>".format(active_z_req)

    radar_lines = []
    for _, c_name, z_v, v_r in radar[:4]:
        r_icon = "🟢" if z_v > 0 else "🩸"
        z_bar = render_bar(z_v, 3.2, length=6, fill="🩸" if z_v < 0 else "🟢", empty="▫️")
        v_mark = f"🔥×{v_r:.1f}" if v_r >= VOL_MULT else f"×{v_r:.1f}"
        radar_lines.append(f"│ {r_icon} <b>{c_name}</b> {z_bar} <b>{z_v:+.2f}σ</b> ({v_mark})")
    radar_block = "\n".join(radar_lines)

    send_tg(
        f"🩸 <b>BLOOD RAIN v2.1 QUANT PRO</b> 🩸\n"
        f"╭────────────────────\n"
        f"│ 💎 Капитал: <b>{state['balance']:.2f} $</b> (<b>{total_pnl:+.2f}$</b> / <b>{total_pct:+.2f}%</b>)\n"
        f"│ 🌊 Плавающий: <b>{unr_total:+.2f} $</b> | 24ч: <b>{day_pnl:+.2f} $</b>\n"
        f"│ 📉 Просадка: <b>{dd_pct:.2f}%</b> | Орбит: <b>{len(state['positions'])}/{MAX_SLOTS}</b>\n"
        f"╰────────────────────\n"
        f"⚔️ <b>КОНТУРЫ ({state['wins']}W / {state['losses']}L):</b>\n"
        f"╭────────────────────\n"
        f"│ 🟢 LONG: <b>{s_long['w']}W/{s_long['l']}L</b> → <b>{s_long['pnl']:+.2f} $</b>\n"
        f"│ 🩸 SHORT: <b>{s_short['w']}W/{s_short['l']}L</b> → <b>{s_short['pnl']:+.2f} $</b>\n"
        f"╰────────────────────\n"
        f"🌡 <b>АТМОСФЕРА РЫНКА (Топ-60 OKX):</b>\n"
        f"╭────────────────────\n"
        f"│ {atm_bar} <b>{state['dispersion_pct']}%</b> (порог <b>{state['disp_floor_pct']}%</b>)\n"
        f"│ ☁️ {weather}\n"
        f"│ ₿ BTC: <b>{btc_now:.0f} $</b> ({btc_diff_72:+.2f}% к EMA72)\n"
        f"│ 🧭 Режим: <b>{state['btc_regime']}</b>\n"
        f"╰────────────────────\n"
        f"🎯 <b>АКТИВНЫЕ КАПЛИ:</b>\n"
        f"╭────────────────────\n"
        f"{pos_block}\n"
        f"╰────────────────────\n"
        f"📡 <b>КВАНТОВЫЙ РАДАР (Закрытая свеча 1H):</b>\n"
        f"╭────────────────────\n"
        f"{radar_block}\n"
        f"╰────────────────────\n"
        f"🕒 <i>{state['last_update']}</i>"
    )

if __name__ == "__main__":
    run_cycle()
