# OSCAR P-1

Local, source-agnostic, multi-timeframe swing setup discovery. P-1 accepts normalized OHLCV CSV data and produces a ranked candidate ledger. Sahasra-derived breakout logic is only one setup family.

## CSV input

Required columns:

```text
symbol,date,timeframe,open,high,low,close,volume
```

`timeframe` values are `1h`, `4h`, `1d` or `1w`. A `timestamp` column may be used instead of `date`.

## Run

```bash
PYTHONPATH=. python3 -m oscar.cli scan --input data/ohlcv.csv --output reports/scan.csv
```

The output contains entry, stop-loss, T-1, T-2 and T-3 for each candidate, together with setup family, timeframe, status, features, reason codes and strategy version.

## Backtest

```bash
PYTHONPATH=. python3 -m oscar.cli backtest \
  --input data/ohlcv.csv \
  --output reports/trades.csv \
  --summary reports/backtest-summary.csv
```

The trade ledger records target/stop outcomes and the summary reports trade count, target win percentage, stop count and average return in R by setup family and timeframe.

P-2 also reports T-1/T-2/T-3 hit percentages, profit factor and maximum drawdown in R. Costs are controlled by `commission_pct` and `slippage_pct` in the configuration.

## Data adapters

NSE daily EQ data:

```bash
PYTHONPATH=. python3 -m oscar.cli fetch-nse --date 2026-09-25 --output data/nse.csv
```

Upstox historical candles (keep the token in the environment):

```bash
export UPSTOX_ACCESS_TOKEN="..."
PYTHONPATH=. python3 -m oscar.cli fetch-upstox \
  --instrument-key 'NSE_EQ|INE848E01016' \
  --interval hours/1 --from 2025-01-01 --to 2026-09-25 \
  --output data/upstox.csv
```

The exact Upstox interval/path available to an account should be confirmed against its current V3 documentation. Source failures are explicit; they never become trading signals.

## Public fallback

Upstox is optional. For research and initial stock selection, OSCAR can use public chart candles where the interval history is available:

```bash
PYTHONPATH=. python3 -m oscar.cli fetch-public \
  --symbol RELIANCE.NS --interval 1d --output data/reliance-public.csv
```

Public data must be cross-checked against NSE before real-money use. Daily/weekly selection can proceed with NSE/public data; intraday history is subject to the public provider's retention limits.

Automatic keyless fallback (Yahoo first, Stooq for daily data) is available through `fetch-fallback`. It keeps research scans usable when one public endpoint is unavailable. Example: `PYTHONPATH=. python3 -m oscar.cli fetch-fallback --symbol RELIANCE.NS --interval 1d --output data/reliance-fallback.csv`.

## P-3 and P-4

Create a paper ledger from a scan:

```bash
PYTHONPATH=. python3 -m oscar.cli paper-open --scan reports/scan.csv
```

Create human-review alerts without placing orders:

```bash
PYTHONPATH=. python3 -m oscar.cli alerts --scan reports/scan.csv
```

## Important limitation

The P-1 core does not download data or place orders. Data adapters for NSE and Upstox plug into the normalized CSV contract next. Backtesting consumes the same signal/level contract so scanner and backtester do not silently diverge.
# NIFTY F&O research status

The live app includes a read-only NIFTY F&O research tab. It assembles a
near-the-money option chain from Kite NFO instruments and quotes, checks
freshness, liquidity, spread, lot size and planned loss, and shows one
experimental setup per browser session per day or an explicit **NO TRADE**.
It never places orders.

The first real option-premium backtest **failed**: see
`FNO_BACKTEST_REPORT.md` and the accompanying machine-readable summaries and
trade ledgers. The planner is not approved for live trading or a daily-income
claim. The historical backtest uses a CC-BY-NC-4.0 public dataset and does not
redistribute its raw data.

## Daily option-buying research setup

The NIFTY F&O tab saves momentum A (15% SL / 15% target, ₹1,500 cap), momentum B (10% / 10%, ₹1,000 cap), and EMA9/21 (15% / 30%, ₹1,000 cap). The daily scan checks the latest completed five-minute NIFTY candle and fresh Kite option depth, then uses that fixed priority to propose one lot within available cash and the lower of the user's and strategy's loss cap. No orders are sent. This combined selector is experimental and has not been validated as a combined strategy.

A qualifying setup is saved atomically once per IST calendar date. No-trade scans do not consume the daily slot. The quote expires after one minute; saved setups never imply execution. The journal defaults to `.oscar-data/fno-daily.sqlite3`. Set `OSCAR_FNO_JOURNAL` to a path on a persistent volume to retain daily locks across container replacements; Render ephemeral storage otherwise resets on redeployment. The UI reports that limitation. Live market data must be tested with a valid Kite session during market hours before claiming end-to-end readiness.

### Watch mode and conditional entry levels

Enable **Watch automatically and alert me** in F&O trade search and leave the tab/session connected. A Streamlit fragment checks its clock every 15 seconds, with one market-data scan per completed five-minute bar (10-second settling buffer), 09:30–14:30 IST. No repeated data requests within the same candle unless the user manually searches or changes the budget. Selecting today's setup stops automatic searching for the day. This is session-based monitoring, not a background service with the browser closed.

A qualifying plan creates a toast and optional sound, deduplicated per day/contract/strategy. Test the alert sound once; browser autoplay policies may suppress it. No message is sent outside Oscar.

When an EMA candidate fits the budget but is not confirmed, the conditional watch card solves the exact next-close equality of EMA9 and EMA21, displays the required NIFTY close direction, a current option quote and the maximum premium allowed by that strategy's cap. It expires at the next bar close. It is not a prediction: confirmation and current option prices must be checked again before entry. Momentum filters still require their completed-bar confirmations; no fixed future premium is fabricated from NIFTY levels.

## Momentum, early breakout, and per-stock audit

Run Scan now checks the original breakout/retest rule plus experimental Momentum and Early breakout families on completed daily bars. Every scanned symbol has three audit rows with pass/fail details, including data/history errors. Partial alphabetic scans are labeled. A conditional watch row is not a buy signal.

Results can be downloaded with the full audit and are atomically saved in `.oscar-data/scans`; `OSCAR_SCAN_DIR` can point to a persistent volume. Backtest lets you select a family and transfer stocks from the latest scan. [Rules, actual backtests and screenshot comparison](MOMENTUM_BACKTEST_REPORT.md) disclose the negative later-period results and coverage limits. [Acceptance evidence](MOMENTUM_ACCEPTANCE.md) distinguishes real-data replay from live Kite verification.
