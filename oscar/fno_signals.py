"""Predeclared option-buying signal filters using the TA-Lib project.

These are research hypotheses, not claims of profitable strategies.
"""
from __future__ import annotations

import numpy as np
import talib
from datetime import datetime

from .fno import signal as base_breakout


def signal(candles, strategy="breakout"):
    if strategy not in {"breakout", "macd_adx", "squeeze", "gap_orb", "first5"}:
        raise ValueError("Unknown option-buying strategy")
    if strategy == "gap_orb":
        return gap_orb(candles)
    if strategy == "first5":
        return first5(candles)
    setup = base_breakout(candles)
    if strategy == "breakout" or not setup.get("side"):
        return setup
    if len(candles) < (120 if strategy == "squeeze" else 60):
        return {"side": None, "reason": "Insufficient completed candles for indicator filter"}
    closes = np.asarray([float(c["close"]) for c in candles], dtype=float)
    highs = np.asarray([float(c["high"]) for c in candles], dtype=float)
    lows = np.asarray([float(c["low"]) for c in candles], dtype=float)
    macd, macd_signal, hist = talib.MACD(closes, fastperiod=12, slowperiod=26, signalperiod=9)
    adx = talib.ADX(highs, lows, closes, timeperiod=14)
    direction = 1 if setup["side"] == "CE" else -1
    if not np.isfinite(hist[-1]) or direction * hist[-1] <= 0 or direction * (hist[-1] - hist[-2]) <= 0:
        return {"side": None, "reason": "MACD momentum does not confirm breakout"}
    if strategy == "macd_adx":
        if not np.isfinite(adx[-1]) or adx[-1] < 20:
            return {"side": None, "reason": "ADX trend strength below 20"}
        return setup
    upper, middle, lower = talib.BBANDS(closes, timeperiod=20, nbdevup=2, nbdevdn=2)
    width = (upper - lower) / middle
    prior = width[-101:-1]
    if not np.all(np.isfinite(prior)) or width[-2] > np.quantile(prior, .25):
        return {"side": None, "reason": "No prior Bollinger squeeze"}
    if (closes[-1] <= upper[-1] if direction == 1 else closes[-1] >= lower[-1]):
        return {"side": None, "reason": "Price did not break the Bollinger band"}
    return setup


def gap_orb(candles):
    """Directional gap plus 15-minute opening-range break, on completed bars."""
    if len(candles) < 55:
        return {"side": None, "reason": "Need prior-session candles"}
    last = candles[-1]
    stamp = datetime.fromisoformat(str(last["date"]).replace("Z", "+00:00"))
    if not (stamp.hour == 9 and stamp.minute >= 30 or stamp.hour in (10, 11) and
            (stamp.hour < 11 or stamp.minute <= 25)):
        return {"side": None, "reason": "Outside morning opening-range window"}
    day = str(last["date"])[:10]
    today = [c for c in candles if str(c["date"])[:10] == day]
    prior = [c for c in candles if str(c["date"])[:10] < day]
    if len(today) < 4 or not prior:
        return {"side": None, "reason": "Opening range or previous close unavailable"}
    previous_day = str(prior[-1]["date"])[:10]
    previous = [c for c in prior if str(c["date"])[:10] == previous_day]
    prev_close = float(previous[-1]["close"])
    gap = (float(today[0]["open"]) / prev_close - 1) * 100
    opening = today[:3]
    range_high = max(float(c["high"]) for c in opening)
    range_low = min(float(c["low"]) for c in opening)
    close = float(last["close"])
    high, low, opened = (float(last[k]) for k in ("high", "low", "open"))
    candle_range = high - low
    if candle_range <= 0 or abs(close - opened) < .55 * candle_range:
        return {"side": None, "reason": "Breakout candle lacks body strength"}
    if .1 <= gap <= 1.0 and close > range_high and close > max(float(c["high"]) for c in previous):
        side, stop, direction = "CE", range_low, 1
    elif -1.0 <= gap <= -.1 and close < range_low and close < min(float(c["low"]) for c in previous):
        side, stop, direction = "PE", range_high, -1
    else:
        return {"side": None, "reason": "No gap-aligned opening-range and previous-day break"}
    risk = direction * (close - stop)
    if risk <= 0 or risk > .0075 * close:
        return {"side": None, "reason": "Opening-range stop too wide"}
    return {"side": side, "entry": close, "stop": stop,
            "target_1": close + direction * 1.5 * risk,
            "target_2": close + direction * 2 * risk,
            "risk_points": risk, "signal_time": last["date"]}


def first5(candles):
    """First completed five-minute NIFTY spot bar break, one signal per day upstream."""
    if len(candles) < 2:
        return {"side": None, "reason": "Need opening and signal bars"}
    day = str(candles[-1]["date"])[:10]
    today = [c for c in candles if str(c["date"])[:10] == day]
    if len(today) < 2:
        return {"side": None, "reason": "Opening bar incomplete"}
    opening = today[0]
    first_stamp = datetime.fromisoformat(str(opening["date"]).replace("Z", "+00:00"))
    if first_stamp.hour != 9 or first_stamp.minute != 15:
        return {"side": None, "reason": "09:15 opening bar unavailable"}
    last = candles[-1]
    stamp = datetime.fromisoformat(str(last["date"]).replace("Z", "+00:00"))
    if (stamp.hour, stamp.minute) > (14, 25):
        return {"side": None, "reason": "Past last entry"}
    close = float(last["close"])
    upper, lower = float(opening["high"]), float(opening["low"])
    if close > upper:
        side, stop, direction = "CE", lower, 1
    elif close < lower:
        side, stop, direction = "PE", upper, -1
    else:
        return {"side": None, "reason": "No first-five-minute range break"}
    risk = direction * (close - stop)
    return {"side": side, "entry": close, "stop": stop,
            "target_1": close + direction * 1.5 * risk,
            "target_2": close + direction * 2 * risk,
            "risk_points": risk, "signal_time": last["date"]}
