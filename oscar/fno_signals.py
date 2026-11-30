"""Predeclared option-buying signal filters using the TA-Lib project.

These are research hypotheses, not claims of profitable strategies.
"""
from __future__ import annotations

import numpy as np
import talib

from .fno import signal as base_breakout


def signal(candles, strategy="breakout"):
    if strategy not in {"breakout", "macd_adx", "squeeze"}:
        raise ValueError("Unknown option-buying strategy")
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
