"""Historical option-premium research using licensed minute-bar files.

CLI: python -m oscar.fno_historical --spot NIFTY.parquet --options DIR
     --out reports/fno-july-2026
This is an OHLC simulation, not a reconstruction of executable bid/ask quotes.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

from .fno_signals import signal


def run(spot_path, option_dir, capital=75000, risk_pct=0.5, lot_size=65,
        slip_pct=0.5, brokerage_round_trip=40,
        start="2026-02-02", end="2026-04-28", min_target_profit=1500,
        strategy="breakout"):
    import pandas as pd

    spot = pd.read_parquet(spot_path)
    after_end = (pd.Timestamp(end) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    spot = spot[(spot["timestamp"] >= start) &
                (spot["timestamp"] < after_end)].copy()
    spot = spot.set_index("timestamp").sort_index()
    five = spot.resample("5min", origin="start_day", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    bars = [{"date": t.isoformat(), **{k: float(r[k]) for k in ("open", "high", "low", "close")}}
            for t, r in five.iterrows() if 9 <= t.hour <= 15 and
            (strategy not in {"gap_orb", "first5"} or
             (t.hour > 9 or t.hour == 9 and t.minute >= 15) and
             (t.hour < 15 or t.hour == 15 and t.minute <= 25))]
    options = pd.concat([pd.read_parquet(p) for p in sorted(Path(option_dir).glob("*.parquet"))],
                        ignore_index=True)
    options = options[(options["timestamp"] >= start) &
                      (options["timestamp"] < after_end)].copy()
    options["expiry"] = pd.to_datetime(options["expiry"]).dt.date
    options["day"] = options["timestamp"].dt.date
    options = options.sort_values("timestamp")
    options["day_volume"] = options.groupby(
        ["day", "expiry", "strike", "option_type"])["volume"].cumsum()
    daily_options = {d: frame.sort_values("timestamp") for d, frame in options.groupby("day")}
    trades = []
    counts = {"signals": 0, "missing_chain": 0, "missing_entry_bar": 0,
              "illiquid": 0, "risk_too_small": 0, "filled": 0}
    used_days = set()
    for i in range(54, len(bars) - 1):
        bar = bars[i]
        stamp = pd.Timestamp(bar["date"])
        day = stamp.date()
        if day in used_days or not (9 <= stamp.hour <= 14):
            continue
        if not (stamp.hour > 9 or stamp.minute >= 30):
            continue
        if stamp.hour == 14 and stamp.minute > 25:
            continue
        setup = signal(bars[:i + 1], strategy=strategy)
        if not setup["side"]:
            continue
        used_days.add(day)
        counts["signals"] += 1
        chain = daily_options.get(day)
        if chain is None or chain.empty:
            counts["missing_chain"] += 1
            continue
        expiry_values = sorted(e for e in chain["expiry"].unique() if e > day)
        if not expiry_values or (expiry_values[0] - day).days > 8:
            counts["missing_chain"] += 1
            continue
        signal_end = stamp + pd.Timedelta(minutes=5)
        window = chain[(chain["timestamp"] >= signal_end) &
                       (chain["timestamp"] <= signal_end + pd.Timedelta(minutes=2)) &
                       (chain["expiry"] == expiry_values[0]) &
                       (chain["option_type"] == setup["side"])]
        if window.empty:
            counts["missing_entry_bar"] += 1
            continue
        first_time = window["timestamp"].min()
        available = window[window["timestamp"] == first_time].copy()
        # Prefer the closest affordable OTM strike, as the live planner tries
        # successive near-ATM contracts when one lot breaches the risk cap.
        if setup["side"] == "CE":
            available = available[available["strike"] >= setup["entry"]]
        else:
            available = available[available["strike"] <= setup["entry"]]
        available["distance"] = (available["strike"] - setup["entry"]).abs()
        available = available.sort_values("distance")
        entry_row = None
        lots = 0
        for _, candidate in available.iterrows():
            if candidate["distance"] > 300:
                break
            if strategy == "gap_orb":
                earlier = chain[(chain["expiry"] == expiry_values[0]) &
                                (chain["option_type"] == setup["side"]) &
                                (chain["strike"] == candidate["strike"]) &
                                (chain["timestamp"] < signal_end)].tail(21)
                if (len(earlier) < 21 or
                        float(earlier.iloc[-1]["day_volume"]) < 10000 or
                        float(earlier.iloc[-1]["open_interest"]) <= 0 or
                        float(earlier.iloc[-1]["volume"]) <
                        1.5 * float(earlier.iloc[:-1]["volume"].mean())):
                    continue
            elif candidate["day_volume"] < 10000 or candidate["open_interest"] <= 0:
                continue
            candidate_entry = float(candidate["open"]) * (1 + slip_pct / 100)
            if candidate_entry <= 0:
                continue
            risk_lot = candidate_entry * .2 * lot_size
            candidate_lots = min(math.floor(capital * risk_pct / 100 / risk_lot),
                                 math.floor(capital / (candidate_entry * lot_size)))
            if candidate_lots >= 1:
                if 1.5 * risk_lot * candidate_lots < min_target_profit:
                    continue
                entry_row, lots = candidate, candidate_lots
                break
        if entry_row is None:
            counts["risk_too_small"] += 1
            continue
        contract = chain[(chain["expiry"] == expiry_values[0]) &
                         (chain["option_type"] == setup["side"]) &
                         (chain["strike"] == entry_row["strike"]) &
                         (chain["timestamp"] >= first_time) &
                         (chain["timestamp"] <= stamp.normalize() + pd.Timedelta(hours=15, minutes=15))]
        entry = float(entry_row["open"]) * (1 + slip_pct / 100)
        if entry <= 0:
            counts["illiquid"] += 1
            continue
        stop = entry * .8
        target = entry * 1.3
        exit_price = float(contract.iloc[-1]["close"])
        reason = "time"
        exit_time = contract.iloc[-1]["timestamp"]
        for _, row in contract.iterrows():
            if row["low"] <= stop:
                exit_price, reason, exit_time = stop, "stop", row["timestamp"]
                break
            if row["high"] >= target:
                exit_price, reason, exit_time = target, "target", row["timestamp"]
                break
        # Apply adverse exit slippage even when the OHLC stop/target level is touched.
        exit_net = exit_price * (1 - slip_pct / 100)
        pnl = (exit_net - entry) * lot_size * lots - brokerage_round_trip
        counts["filled"] += 1
        trades.append({"day": str(day), "signal_time": str(stamp),
                       "entry_time": str(first_time), "exit_time": str(exit_time),
                       "side": setup["side"], "expiry": str(expiry_values[0]),
                       "strike": float(entry_row["strike"]), "lots": lots,
                       "entry": round(entry, 2), "stop": round(stop, 2),
                       "target": round(target, 2), "exit": round(exit_net, 2),
                       "reason": reason, "pnl_rupees": round(pnl, 2)})
    pnl = [t["pnl_rupees"] for t in trades]
    equity = peak = drawdown = 0.0
    for value in pnl:
        equity += value
        peak = max(peak, equity)
        drawdown = min(drawdown, equity - peak)
    return trades, {"strategy": strategy, "capital": capital, "risk_pct": risk_pct, "lot_size": lot_size,
                    "min_target_profit": min_target_profit,
                    "slip_pct_each_side": slip_pct, "brokerage_round_trip": brokerage_round_trip,
                    "period": f"{start} to {end}", "trading_days": len(set(spot.index.date)),
                    "counts": counts, "net_pnl_rupees": round(sum(pnl), 2),
                    "win_rate_pct": round(100 * sum(v > 0 for v in pnl) / len(pnl), 1) if pnl else None,
                    "max_drawdown_rupees": round(drawdown, 2),
                    "data_scope": "public 1-minute OHLCV/OI; no historical bid/ask; incomplete option coverage"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spot", required=True)
    parser.add_argument("--options", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--capital", type=float, default=75000)
    parser.add_argument("--risk-pct", type=float, default=.5)
    parser.add_argument("--start", default="2026-02-02")
    parser.add_argument("--end", default="2026-04-28")
    parser.add_argument("--min-target-profit", type=float, default=1500)
    parser.add_argument("--strategy", choices=["breakout", "macd_adx", "squeeze", "gap_orb", "first5"], default="breakout")
    args = parser.parse_args()
    trades, summary = run(args.spot, args.options, args.capital, args.risk_pct,
                          start=args.start, end=args.end,
                          min_target_profit=args.min_target_profit,
                          strategy=args.strategy)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(summary, indent=2))
    with out.with_suffix(".csv").open("w", newline="") as handle:
        if trades:
            writer = csv.DictWriter(handle, fieldnames=list(trades[0]))
            writer.writeheader()
            writer.writerows(trades)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
