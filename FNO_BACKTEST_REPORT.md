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

Machine-readable runs and trade ledgers are adjacent to this report. Reproduce with `python -m oscar.fno_historical --spot PATH --options DIR --out reports/run --capital 75000 --risk-pct 2`.
