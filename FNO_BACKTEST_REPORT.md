# OSCAR NIFTY option-buying research, first real-data check

Status: **failed research gate; no live-trading recommendation**.

## Data and method

- Source: TradeMarkk `india-index-options-1m` public dataset, CC-BY-NC-4.0, downloaded 30 Nov 2026. NIFTY spot file plus 13 consecutive weekly NIFTY option-expiry files covering 2 Feb–28 Apr 2026.
- Sample: 57 NIFTY trading days. One trend-aligned 12-bar breakout signal per day at most, using completed five-minute index bars.
- Contract: first liquid out-of-the-money option within 300 index points, nearest expiry more than one day away; historical minute volume accumulated to at least 10,000 and positive OI.
- Entry: first option minute bar up to two minutes after the completed index signal. Option premium stop 20%, target 30%, same-day exit by 15:15 IST. Stop wins if a minute OHLC bar crosses both levels.
- Sizing: 65 shares per lot, at most the chosen risk percentage of capital or available cash. One lot minimum. The historical lot size follows NSE's October 2025 circular for 2026 contracts.
- Costs: adverse 0.5% premium slippage on both entry and exit, plus ₹40 round-trip brokerage. Other statutory charges and taxes are **not** included, so net results may be overstated.
- Historical files do not have bid/ask depth. The historical liquidity and fill tests are therefore weaker than OSCAR's live quote checks.

## Results

All rows require at least ₹1,500 indicative gross Target 1 gain. These are fixed, stated risk scenarios, not optimized parameters.

| Capital | Planned risk limit | Index signals | Option trades | Net simulated P&L | Win rate | Worst running drawdown |
|---:|---:|---:|---:|---:|---:|---:|
| ₹75,000 | 0.5% | 52 | 0 | ₹0 | N/A | ₹0 |
| ₹75,000 | 2.0% | 52 | 13 | **−₹3,648.33** | 38.5% | −₹7,633.94 |
| ₹1,00,000 | 0.5% | 52 | 0 | ₹0 | N/A | ₹0 |
| ₹1,00,000 | 2.0% | 52 | 15 | **−₹3,273.24** | 40.0% | −₹9,798.46 |

The 0.5% setting cannot meet the ₹1,500 target under the 1.5R plan: its maximum theoretical T1 gross gain is ₹562.50 on ₹75,000 or ₹750 on ₹1 lakh. At 2% risk the sample loses money. This does not support a claim of daily ₹1,000–₹2,000 profit.

## Decision and next validation

Do not use this version for live option buying. Keep the planner read-only and label outputs experimental. Before a live recommendation, freeze improved rules *before* testing them on a separate unseen period, model full charges, independently cross-check sampled option candles and contract specifications, and paper trade prospective signals and actual fills. A larger dataset and a durable live quote archive are needed.

## External strategy research and follow-up tests

I reviewed the official [TA-Lib indicator project](https://github.com/TA-Lib/ta-lib-python), [Zerodha's Kite client](https://github.com/zerodha/pykiteconnect) and [Zerodha Varsity's options education](https://zerodha.com/varsity/chapter/summarizing-call-put-options/). TA-Lib is now an OSCAR dependency. Two additional **long-option-only** signal hypotheses are in `oscar/fno_signals.py`:

- **MACD/ADX:** the original index breakout plus direction-aligned, rising MACD histogram and ADX at least 20.
- **Bollinger squeeze:** the original breakout plus a prior low-width Bollinger band, an outside-band close, and direction-aligned, rising MACD histogram.

The backtest runner uses the same 20% option-premium stop, 30% target, expiry, volume, OI, sizing, and cost assumptions for all three. Capital is ₹75,000, planned risk limit 2%, and minimum indicative Target 1 gain ₹1,500.

| Strategy | Jan–Apr 2026 (78 days) | May–9 Jun 2026 (21 later days) |
|---|---:|---:|
| Original breakout | 20 trades, **−₹818.94** | 8 trades, **−₹10,257.89** |
| MACD/ADX | 15 trades, **+₹2,084.66** | 4 trades, **−₹5,843.01** |
| Bollinger squeeze | 4 trades, **−₹3,422.94** | 2 trades, **−₹1,452.41** |

February–March alone was negative for all three variants. April was positive for two variants on only two to four trades. The later May–June period was negative for **all three**. The small positive Jan–Apr MACD/ADX total is not stable evidence of an edge. The public option files have gaps (two May–June signal days lacked a usable nearest-expiry chain), and no historical bid/ask; full statutory charges remain unmodeled. No strategy is approved for live trading.

The `fno-research/` directory contains the JSON summaries and CSV trade ledgers for each strategy and period. `train` is February–March; `validate` is April; `janapr` and `mayjun` are the broader robustness periods.

## Published directional option-buying setup: gap and opening-range breakout

I also reviewed [Zerodha Varsity's range-breakout and volume discussion](https://zerodha.com/varsity/chapter/dow-theory-part-2/), its [volume chapter](https://zerodha.com/varsity/chapter/volumes/), [Options Industry Council's long-call](https://www.optionseducation.org/strategies/all-strategies/long-call) and [long-put](https://www.optionseducation.org/strategies/all-strategies/long-put) explanations, and the public [NIFTY ORB backtest repository](https://github.com/rajneesh1997/nifty_backtest). The repository and educational pages are research inputs, **not audited proof of profitable trades**. OSCAR implements a new, explicit hypothesis instead of copying a repo's claimed returns.

`gap_orb` buys **one directional option only**. A CE requires a 0.1–1% gap up, a strong completed five-minute bullish candle closing above the first 15-minute range and prior day's high. A PE is the mirror image. The selected option's last completed minute volume must exceed 1.5 times its previous 20-minute average, with at least 10,000 cumulative contracts and positive OI. Entry is the next option-minute open; option premium stop is 20%, target 30%, with the same sizing and friction stated above. The thresholds are research hypotheses, not thresholds supplied by the cited sources. Only completed bars are used for the signal and volume check. This rule is in the historical runner only; it is **not offered as a live Kite signal** because live relative-volume parity has not been built or verified.

| Period | Trading days | Signals | Filled trades | Net simulated P&L | Win rate |
|---|---:|---:|---:|---:|---:|
| Jan–Apr 2026 | 80 | 24 | 3 | **−₹1,055.39** | 33.3% |
| May–9 Jun 2026 | 21 | 8 | 2 | **−₹2,952.48** | 0% |

The sample is small and loses money in both periods. This setup fails the live-trading gate. Its minute-bar volume check may still overstate real fill quality because the dataset has no bid/ask depth, and statutory costs beyond brokerage are omitted.

Other published ideas such as gap-fill reversals, VWAP, candlestick patterns, and option-chain OI changes require separate prespecified rules and reliable historical data. OSCAR does not treat a list of indicators or an unverified trader claim as a validated strategy.

## Specific trader-published and community playbooks reviewed

I separately checked [Quantsapp's first-five-minute NIFTY option-buying strategy](https://www.quantsapp.com/backtesting/strategies/first-5min-candle-break-option-buy), a [YouTube NIFTY ORB backtest by Groww](https://www.youtube.com/watch?v=A0PszCOfm5s), a [Reddit trader's NIFTY gap-and-go/Williams account](https://www.reddit.com/r/IndiaAlgoTrading/comments/1xebjqi/i_promised_to_share_algo_strategy_backtested_on/), and a [Reddit SPY 0DTE long-option ORB](https://www.reddit.com/r/options/comments/1rkx5vr/0dte_opening_range_breakout_strategy_on_spy_full/). These are **published claims**, not independently verified trading records. The Reddit NIFTY trader reports that gap-and-go alone averaged a small loss in 2026 while a separate Williams back-up contributed most of that year's gain; copying the gap rule alone would misrepresent the claimed system. The SPY rules use another market and expiry regime. Quantsapp's displayed first-five-minute NIFTY result is **before costs**.

OSCAR added `first5` as a **testable adaptation**, not an exact Quantsapp replication: it uses NIFTY spot five-minute completed-bar closes instead of futures ticks, buys the nearest affordable OTM weekly CE or PE rather than an ATM contract, and uses the existing 20% premium stop / 30% premium target rather than a 30/60-point underlying stop/target. First close outside the 09:15–09:20 range is the only signal, with at most one attempt per day. These execution differences matter and the published result cannot be transferred to this version.

| Period | Trading days | Signals | Filled trades | Net simulated P&L | Win rate |
|---|---:|---:|---:|---:|---:|
| Jan–Apr 2026 | 80 | 80 | 17 | **−₹295.47** | 41.2% |
| May–9 Jun 2026 | 21 | 20 | 10 | **−₹10,789.32** | 10.0% |

This test is also research-only and fails the later-period gate. No claim of a "proven" winning setup is warranted from a video, post, or backtest headline. Reproducing the Reddit trader's combined gap/Williams strategy requires the full exact public specification and comparable historical option quotes; the available summary alone is insufficient. None of these sources authorizes a live signal in OSCAR.

Machine-readable runs and trade ledgers are adjacent to this report. Reproduce with `python -m oscar.fno_historical --spot PATH --options DIR --out reports/run --capital 75000 --risk-pct 2`.


## ₹20,000 account update · 1 December 2026

See [YouTube playbook report](FNO_YOUTUBE_20K_REPORT.md) for ₹1,000/₹1,500/₹2,000 risk scenarios, exact adaptation choices and trade ledgers. None qualified as a validated profitable setup.


## Expanded search update · 1 December 2026

[Expanded report](FNO_EXPANDED_REPORT.md) records 72 additional scenarios, 12 profitable historical configurations and the frozen later losses. Earlier negative results apply only to their stated rules. No live edge has been established.
