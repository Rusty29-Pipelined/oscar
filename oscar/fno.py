"""Read-only NIFTY intraday option planner. No order placement."""
from __future__ import annotations

import csv
import io
import json
import math
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .sources import _kite_headers, _request, kite_candles

IST = ZoneInfo("Asia/Kolkata")


def _number(value, default=0.0):
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def nifty_contracts(raw: bytes, today=None):
    """Return current NIFTY index CE/PE instruments, excluding expired contracts."""
    today = today or datetime.now(IST).date()
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    contracts = []
    for row in rows:
        if row.get("segment") != "NFO-OPT" or row.get("name") != "NIFTY":
            continue
        if row.get("instrument_type") not in ("CE", "PE"):
            continue
        try:
            expiry = datetime.strptime(row["expiry"], "%Y-%m-%d").date()
            strike = float(row["strike"])
            lot = int(row["lot_size"])
        except (ValueError, KeyError):
            continue
        if expiry >= today and lot > 0:
            contracts.append({"symbol": row["tradingsymbol"], "expiry": expiry,
                              "strike": strike, "side": row["instrument_type"],
                              "lot_size": lot, "token": int(row["instrument_token"])})
    return contracts


def fetch_chain(spot, now=None, strikes_each_side=3):
    """Fetch a small paired chain through official Kite instrument and quote APIs."""
    now = now or datetime.now(IST)
    raw = _request("https://api.kite.trade/instruments/NFO", _kite_headers())
    contracts = nifty_contracts(raw, now.date())
    if not contracts:
        raise RuntimeError("No current NIFTY option contracts in Kite NFO instruments")
    future = [c for c in contracts if c["expiry"] > now.date()]
    if not future:
        raise RuntimeError("No non-expiry-day NIFTY option contracts available")
    expiry = min(c["expiry"] for c in future)
    current = [c for c in contracts if c["expiry"] == expiry]
    strikes = sorted({c["strike"] for c in current}, key=lambda s: abs(s - spot))[:2 * strikes_each_side + 1]
    selected = [c for c in current if c["strike"] in strikes]
    keys = ["NFO:" + c["symbol"] for c in selected]
    if not keys:
        raise RuntimeError("No option strikes near NIFTY spot")
    from urllib.parse import urlencode
    payload = json.loads(_request("https://api.kite.trade/quote?" + urlencode({"i": keys}, doseq=True), _kite_headers()))
    quotes = payload.get("data", {})
    for contract in selected:
        contract["quote"] = quotes.get("NFO:" + contract["symbol"], {})
    return selected


def fetch_nifty_index(now=None, history_days=30):
    """Resolve NIFTY 50 token and return spot quote plus completed 5-minute bars."""
    now = now or datetime.now(IST)
    raw = _request("https://api.kite.trade/instruments/NSE", _kite_headers())
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    match = next((r for r in rows if r.get("tradingsymbol") == "NIFTY 50" and r.get("segment") == "INDICES"), None)
    if not match:
        raise RuntimeError("NIFTY 50 index token missing from Kite NSE instruments")
    from urllib.parse import urlencode
    quote = json.loads(_request("https://api.kite.trade/quote?" + urlencode({"i": "NSE:NIFTY 50"}), _kite_headers()))
    index_quote = quote.get("data", {}).get("NSE:NIFTY 50") or {}
    spot = _number(index_quote.get("last_price"))
    if spot <= 0:
        raise RuntimeError("Kite did not return a positive NIFTY spot price")
    if not _fresh_quote({"quote": index_quote}, now):
        raise RuntimeError("NIFTY spot quote is missing or older than two minutes")
    candles = kite_candles(int(match["instrument_token"]), "5minute", now.date().isoformat(),
                           (now.date() - timedelta(days=history_days)).isoformat(), "NIFTY 50")
    complete = []
    for candle in candles:
        stamp = datetime.fromisoformat(candle["date"].replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=IST)
        if stamp + timedelta(minutes=5) <= now:
            complete.append(candle)
    return spot, complete


def _fresh_quote(contract, now, max_age_seconds=120):
    q = contract.get("quote") or {}
    stamp = q.get("exchange_timestamp") or q.get("timestamp")
    try:
        seen = datetime.fromisoformat(stamp.replace(" ", "T"))
        if seen.tzinfo is None:
            seen = seen.replace(tzinfo=IST)
    except (ValueError, AttributeError):
        return False
    return timedelta(0) <= now - seen <= timedelta(seconds=max_age_seconds)


def _ema(values, period):
    alpha = 2 / (period + 1)
    result = values[0]
    for value in values[1:]:
        result = alpha * value + (1 - alpha) * result
    return result


def signal(candles):
    """Signal from completed 5-minute index bars only; no index-volume assumption."""
    if len(candles) < 55:
        return {"side": None, "reason": "Need at least 55 completed five-minute NIFTY candles"}
    closes = [_number(c["close"]) for c in candles]
    highs = [_number(c["high"]) for c in candles]
    lows = [_number(c["low"]) for c in candles]
    fast, slow = _ema(closes[-50:], 20), _ema(closes, 50)
    high_12 = max(highs[-13:-1])
    low_12 = min(lows[-13:-1])
    last = closes[-1]
    ranges = [highs[i] - lows[i] for i in range(-14, 0)]
    atr = sum(ranges) / len(ranges)
    if atr <= 0:
        return {"side": None, "reason": "Invalid index candle ranges"}
    if fast > slow and last > high_12:
        side = "CE"
        stop = min(lows[-5:])
    elif fast < slow and last < low_12:
        side = "PE"
        stop = max(highs[-5:])
    else:
        return {"side": None, "reason": "No trend-aligned 12-bar breakout"}
    risk = abs(last - stop)
    if risk < 0.5 * atr or risk > 2.5 * atr:
        return {"side": None, "reason": "Index stop distance outside 0.5–2.5 candle ranges"}
    direction = 1 if side == "CE" else -1
    return {"side": side, "entry": last, "stop": stop,
            "target_1": last + direction * 1.5 * risk,
            "target_2": last + direction * 2 * risk,
            "risk_points": risk, "signal_time": candles[-1]["date"]}


def plan(candles, contracts, spot, now=None, capital=75000, max_risk_pct=0.5,
         min_volume=10000, max_spread_pct=2.0, min_target_profit=0,
         strategy="breakout"):
    """Return a single conditional plan or an explicit no-trade result."""
    now = now or datetime.now(IST)
    if now.tzinfo is None:
        now = now.replace(tzinfo=IST)
    if not (time(9, 30) <= now.time() <= time(14, 30)):
        return {"status": "NO TRADE", "reason": "Entry window is 09:30–14:30 IST"}
    if capital <= 0 or not (0 < max_risk_pct <= 10):
        return {"status": "NO TRADE", "reason": "Invalid capital or risk limit"}
    if min_target_profit > 1.5 * capital * max_risk_pct / 100:
        return {"status": "NO TRADE", "reason": "Desired T1 gain exceeds 1.5× the allowed risk, before costs"}
    if strategy == "breakout":
        setup = signal(candles)
    else:
        from .fno_signals import signal as filtered_signal
        setup = filtered_signal(candles, strategy)
    if not setup["side"]:
        return {"status": "NO TRADE", "reason": setup["reason"]}
    if abs(spot - setup["entry"]) / spot > 0.002:
        return {"status": "NO TRADE", "reason": "Spot moved more than 0.2% from signal close"}
    candidates = [c for c in contracts if c["side"] == setup["side"] and
                  c["expiry"] > now.date() and _fresh_quote(c, now) and
                  0 <= (c["strike"] - spot) * (1 if setup["side"] == "CE" else -1) <= 300]
    # Avoid expiry-day gamma and execution risk. ATM is chosen for liquidity.
    candidates.sort(key=lambda c: abs(c["strike"] - spot))
    for contract in candidates:
        q = contract["quote"]
        buy = (q.get("depth") or {}).get("buy") or []
        sell = (q.get("depth") or {}).get("sell") or []
        if not buy or not sell:
            continue
        bid, ask = _number(buy[0].get("price")), _number(sell[0].get("price"))
        if bid <= 0 or ask <= bid or _number(q.get("volume")) < min_volume or _number(q.get("oi")) <= 0:
            continue
        spread_pct = 100 * (ask - bid) / ((ask + bid) / 2)
        if spread_pct > max_spread_pct:
            continue
        premium_stop = round(ask * 0.8, 2)
        per_lot_risk = (ask - premium_stop) * contract["lot_size"]
        lots = min(math.floor((capital * max_risk_pct / 100) / per_lot_risk),
                   math.floor(capital / (ask * contract["lot_size"])))
        if lots < 1:
            continue
        if 1.5 * per_lot_risk * lots < min_target_profit:
            continue
        return {"status": "PLAN", "direction": setup["side"], "signal_time": setup["signal_time"],
                "spot": spot, "index_entry": round(setup["entry"], 2),
                "index_stop": round(setup["stop"], 2),
                "index_target_1": round(setup["target_1"], 2),
                "index_target_2": round(setup["target_2"], 2),
                "contract": contract["symbol"], "expiry": str(contract["expiry"]),
                "strike": contract["strike"], "lot_size": contract["lot_size"],
                "lots": lots, "premium_entry_limit": ask, "premium_stop": premium_stop,
                "premium_target_1": round(ask + 1.5 * (ask - premium_stop), 2),
                "premium_target_2": round(ask + 2 * (ask - premium_stop), 2),
                "max_planned_loss": round(per_lot_risk * lots, 2),
                "capital_required": round(ask * contract["lot_size"] * lots, 2),
                "spread_pct": round(spread_pct, 2), "volume": q["volume"], "oi": q["oi"],
                "exit_by": "15:15 IST same day", "execution": "Manual Kite order only"}
    return {"status": "NO TRADE", "reason": "No fresh, liquid contract fits spread, expiry, risk, and target limits"}


def backtest_index(candles, friction_points=2.0):
    """Conservative index-level proxy, entering next bar open; no option P&L claim."""
    trades = []
    until = -1
    traded_days = set()
    for i in range(54, len(candles) - 1):
        if i <= until:
            continue
        row = candles[i]
        nxt = candles[i + 1]
        day = row["date"][:10]
        if day in traded_days:
            continue
        if nxt["date"][:10] != day:
            continue
        moment = datetime.fromisoformat(row["date"].replace(" ", "T"))
        if not time(9, 30) <= moment.time() <= time(14, 30):
            continue
        setup = signal(candles[:i + 1])
        if not setup["side"]:
            continue
        direction = 1 if setup["side"] == "CE" else -1
        entry = _number(nxt["open"])
        stop = setup["stop"]
        risk = direction * (entry - stop)
        if risk <= 0 or abs(entry - setup["entry"]) / entry > .002:
            continue
        target = entry + direction * 1.5 * risk
        exit_price = _number(nxt["close"])
        reason = "time"
        for j in range(i + 1, len(candles)):
            bar = candles[j]
            if bar["date"][:10] != day:
                until = j - 1
                break
            high, low = _number(bar["high"]), _number(bar["low"])
            # Stop first when both levels appear in one OHLC bar.
            if (low <= stop if direction == 1 else high >= stop):
                exit_price, reason, until = stop, "stop", j
                break
            if (high >= target if direction == 1 else low <= target):
                exit_price, reason, until = target, "target", j
                break
            exit_price, until = _number(bar["close"]), j
        trades.append({"date": day, "side": setup["side"], "entry": round(entry, 2),
                       "stop": round(stop, 2), "target": round(target, 2),
                       "exit": round(exit_price, 2), "reason": reason,
                       "net_points": round(direction * (exit_price - entry) - friction_points, 2)})
        traded_days.add(day)
    return trades
