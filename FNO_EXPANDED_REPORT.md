# Expanded option-buying research · 1 December 2026

**Profitable historical candidates found; none is established as a reliable live strategy.** This report supersedes any inference that every option-buying strategy loses. Earlier reports evaluated a narrow set of adaptations with different rules.

## Three finalists for further paper evaluation

All begin with ₹20,000. Each is a separate account; results cannot be added together. One option lot and one filled trade per session, with ₹1,000/₹1,500 planned loss limits as shown. The first two are variants of the SAME entry family, not distinct independent strategies.

| Candidate | Premium stop / target | Risk cap | Trades | Net win rate | Simulated net P&L | Running drawdown |
|---|---:|---:|---:|---:|---:|---:|
| DD-style momentum A | 15% / 15% | ₹1,500 | 21 | **71.43%** | **+₹8,094.24** | ₹3,139.06 |
| DD-style momentum B | 10% / 10% | ₹1,000 | 21 | **71.43%** | **+₹4,567.23** | ₹1,461.42 |
| EMA 9/21 crossover | 15% / 30% | ₹1,000 | 25 | **44.00%** | **+₹5,184.03** | ₹3,767.57 |

These are 1 January–9 June 2026 totals, not daily returns. Net win rate means profitable trades after modeled friction, not just target touches. Momentum A's 15 wins / 21 trades imply a wide 95% Wilson interval, approximately 50–86%; selection among many trials makes that interval insufficient to establish a stable edge.

| Candidate | Jan–Apr | May–9 Jun |
|---|---|---|
| Momentum A | 17 trades, 70.59% wins, +₹6,136.77 | 4 trades, 75% wins, +₹1,957.47 |
| Momentum B | 16 trades, 75% wins, +₹4,312.31 | 5 trades, 60% wins, +₹254.92 |
| EMA crossover | 19 trades, 42.11% wins, +₹2,912.17 | 6 trades, 50% wins, +₹2,271.86 |

## Entry rules and what changed

**Momentum A/B:** completed five-minute NIFTY spot close above Supertrend(10,3), RSI(14)>70, above previous-day pivot R1 and upper Bollinger(20,2) buys CE. Mirror: below Supertrend, RSI<30, below S1 and lower band buys PE. R1=2×pivot−previous low, S1=2×pivot−previous high, pivot=(previous high+low+close)/3. Indicators carry prior-session history. Premium stop/target are the fixed scenarios above; the signal does not require a new crossover of every filter.

**EMA crossover:** completed five-minute EMA9 crossing above EMA21 buys CE, crossing below buys PE. Premium stop 15%, target 30%.

The new matrix removes the earlier arbitrary 30% catastrophe stop, searches for affordable nearby strikes using only prior-minute information, and continues scanning when no contract fits the budget. These are material changes, so results do not contradict the prior narrower tests. They are OSCAR hypotheses inspired by published playbooks, not exact replications or proof of an original trader's win rate.

## Search scope and attribution

Reviewed YouTube and public-source descriptions including [DD Nifty / Upsurge Club](https://www.youtube.com/watch?v=NzqslNnAGiw), [Groww ORB research](https://www.youtube.com/watch?v=A0PszCOfm5s), [ORB options implementation](https://www.youtube.com/watch?v=erjnU13EYjk), [VWAP/RSI claimed 80% setup](https://www.youtube.com/watch?v=pTbdrtwaWvM), the original-source [AI-trader repository](https://github.com/dhruvYadavjii/AI-trader) and [QuantInsti index-momentum long-option research](https://blog.quantinsti.com/trading-index-options-index-momentum/). Full video transcripts were unavailable through the accessible search pages; no claim is made to have watched or reproduced every video.

AI-trader README reports 71% across 49 trades over 18 days and 78% for its mean-reversion component. Reviewed commit ff47aa41dcb758c4f4e7e8dca5d1d1c42cf941e2. Its replay imports missing public `config.settings`, `config.risk_profiles` and `backtest.option_resolver`; tick data and trained model artifacts are absent. Therefore its claimed results could NOT be independently reproduced. Only its public raw RSI/Bollinger entry branch inspired one disclosed test; the trained ML filters were not copied or fabricated. Source review is not installation of a verified winning system.

QuantInsti's long-call/put daily SMA system is a multi-day model with different expiry/capital demands; it was reviewed but not mislabeled as an intraday ₹20,000 reproduction. Repositories offering only option selling or private entry rules were excluded. This is a broad targeted search, not an exhaustive search of the internet.

## All trials disclosed

Six entry families: RSI/Bollinger mean reversion, RSI 30/70 recovery, EMA9/21 crossover, 15-minute ORB, 30-minute ORB, and DD-style momentum. Four fixed premium stop/target scenarios (10/10%, 10/20%, 15/15%, 15/30%), three risk budgets (₹1,000/₹1,500/₹2,000): **72 trials**. 12 were net profitable on the explored Jan–June sample. `all-trials.csv` and `matrix.json` disclose every result, not only winners.

The finalists were selected AFTER inspecting results across this period. May–June is a later-period diagnostic, **not untouched validation**. A third high-win-rate independent strategy was not established; two of the finalists share one entry family. The maximum-profit configuration was momentum 15/15 with ₹2,000 risk (+₹8,653.91, 66.67% wins, 27 trades), but it takes more risk and did not have the highest win rate.

## Frozen later check

After selecting the three finalists, rules were frozen and checked on the available 1–2 July 2026 spot/option slice, restarting each at ₹20,000. Each generated only one filled trade and each lost: momentum A −₹1,231.67; momentum B −₹857.06; EMA −₹966.51. One trade cannot establish or reject a strategy, but these losses are disclosed and prevent a claim of unbroken success. No further tuning was performed after this check. Additional June weekly files are absent in this source, and spot data ends 2 July, limiting validation.

## Execution assumptions and limitations

TradeMarkk india-index-options-1m, CC-BY-NC-4.0. 65 units per 2026 lot. Entry signals only from completed five-minute bars, 09:30–14:30 IST. Nearest non-expiry-day weekly contract within eight days; candidate strikes within ±200 points, nearest strike preferred. Contract selection uses only completed option-minute price, cumulative volume≥10,000 dataset units, positive OI and a quote-age proxy≤60 seconds. A forecast premium is checked against cash and risk before choosing; actual next-minute open is checked again. No better-priced strike is selected after observing that open. Sizing is one lot, without borrowing; available cash carries forward across days. A gap making the selected trade unaffordable cancels that day's attempt.

Exit at premium stop, target, or last recorded minute before 15:15. Stop takes precedence when both hit in the same minute; a gap through stop uses worse opening price. Trades with missing intermediate minute bars are excluded and counted, not interpolated. This is still OHLC research without bid/ask depth, tick sequence or executable-fill proof. Missing chains/strikes and liquidity filters materially limit coverage and may bias the sample.

Friction: adverse 0.5% premium slippage on entry and exit, ₹40 round trip, plus 0.2% of premium turnover as an approximate additional statutory-cost allowance. Not an exact historical tax schedule. Planned risk includes this allowance but a stop gap can exceed it. Cash reserve ₹50 at entry is approximate. Returns are not income forecasts or live recommendations.

The ₹20,000 budgets, sources, all trials, finalists and frozen later losses must be preserved together. Before real-money use: a larger genuinely fresh dataset and prospective paper fills are needed; no winner is automatically enabled for orders.

Reproduce: `python -m oscar.fno_expanded --spot PATH --options DIR --out OUTPUT`. Frozen later check: add `--start 2026-07-01 --end 2026-07-02 --frozen-finalists`.
