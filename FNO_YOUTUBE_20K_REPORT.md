# YouTube option-buying playbooks: ₹20,000 account

Completed 1 December 2026. **No tested adaptation qualifies as a validated profitable strategy for this account.**

These are explicit adaptations of accessible published descriptions, not exact replications of the original videos. Full video transcripts could not be retrieved. The measured percentages below belong to OSCAR's rules only; they do not verify or disprove an original trader's performance.

## Sources and frozen rules

- [DD Nifty interview, Upsurge Club](https://www.youtube.com/watch?v=NzqslNnAGiw): describes Supertrend, RSI, pivots, Bollinger confirmation and trailing exits. OSCAR tests five-minute NIFTY spot Supertrend(10,3), RSI(14)>70, previous-day pivot R1 and upper Bollinger(20,2) for CE, mirrored conditions for PE. ATM nearest non-expiry-day weekly option. Exit on completed Supertrend reversal at next option-minute open; additional 30% premium catastrophe stop. Exact parameters and ATM selection are our assumptions, not verified transcript rules.
- [Power of Stocks 5 EMA strategy video reference](https://www.youtube.com/watch?v=alE-eURayIM): OSCAR tests an alert bar fully above EMA5 on five-minute spot bars, followed by a close below its low for PE; mirror on 15-minute bars for CE. Underlying stop at alert extreme, target 3R, exit after minute-close trigger at next option-minute open, plus 30% premium catastrophe stop. Close confirmation, 3R and catastrophe stop are explicit adaptation choices.
- [Vikas Kaduskar VWAP/RSI video and written rules](https://www.youtube.com/watch?v=pTbdrtwaWvM): description claims 80% success and a 2R target. OSCAR uses five-minute spot RSI>60 and close>EMA50 for CE, mirrored for PE, then requires the selected ATM option's last minute to cross above session VWAP+one volume-weighted standard deviation with RSI>60. Stop is option VWAP, target 2R. Ordinary traded candles replace the description's Heikin Ashi candles; five-minute underlying checks replace one-minute checks. These differences prevent claiming an exact replication.

Signals are accepted 09:30–14:30 IST, one filled trade per day per strategy, all positions closed by 15:15. Volume/OI checks use only minutes before entry. Each strategy has its own ₹20,000 initial cash balance, carried forward across the entire period; they are not a combined portfolio. Sizing uses a fixed rupee loss budget and remaining cash, with 65 units per lot. No borrowing and no compulsory daily trade. An unaffordable first qualifying risk setup ends that day's attempt.

## Results: 1 January–9 June 2026

| Adaptation | Loss budget/trade | Trades | Net win rate | Simulated net P&L | Running drawdown |
|---|---:|---:|---:|---:|---:|
| ema5_alert | ₹1,000 | 0 | N/A | ₹0 | ₹0 |
| dd_confirmation | ₹1,000 | 0 | N/A | ₹0 | ₹0 |
| vwap_rsi | ₹1,000 | 4 | 0.0% | ₹-3,134.17 | ₹-3,134.17 |
| ema5_alert | ₹1,500 | 2 | 0.0% | ₹-1,966.00 | ₹-1,966.00 |
| dd_confirmation | ₹1,500 | 0 | N/A | ₹0 | ₹0 |
| vwap_rsi | ₹1,500 | 12 | 8.3% | ₹-7,999.15 | ₹-10,519.67 |
| ema5_alert | ₹2,000 | 8 | 12.5% | ₹-6,949.30 | ₹-6,949.30 |
| dd_confirmation | ₹2,000 | 5 | 40.0% | ₹-27.26 | ₹-1,720.26 |
| vwap_rsi | ₹2,000 | 11 | 9.1% | ₹-10,728.63 | ₹-13,249.15 |

The least-negative tested case is DD confirmation at ₹2,000 risk: 5 Jan–Apr trades, 40% wins, −₹27.26; no qualifying May–June trades. This is an insufficient sample, not a successful strategy. The later period retains the earlier period's closing cash balance. Strategy selection has already inspected these periods, so they cannot now be called untouched out-of-sample evidence.

## Method and limits

Source data: TradeMarkk india-index-options-1m public OHLCV/OI files, CC-BY-NC-4.0; same local files used in previous reports. Complete spot minutes and active weekly files are incomplete and sparse for some option strikes. Missing or stale option minutes, positive-OI and volume requirements reject many signals, which limits generalization. Cumulative dataset volume threshold is 10,000 **units as supplied**, not an independently verified count of contracts.

Costs: adverse 0.5% premium slippage each side, ₹40 round trip per lot, plus 0.2% of premium turnover as a conservative additional cost allowance. This is not an exact historical tax/brokerage schedule. Stop gaps fill at the worse opening price; stop takes precedence when a minute crosses both stop and target. Actual execution can be worse because historical bid/ask and tick order are absent. Approximate sizing includes costs; it cannot guarantee a maximum realized loss.

The code carries indicator history from December for warm-up and uses completed bars; EMA/Supertrend prefix tests confirm future bars do not alter earlier indicators. No parameters were tuned after these runs to produce a winner. No new playbook is enabled for live recommendation or orders.

Reproduce: `python -m oscar.fno_playbooks --spot PATH --options DIR --out OUTPUT --capital 20000 --risk-rupees 2000`. JSON summaries and CSV trade ledgers are under `fno-research/capital20k-risk1000`, `capital20k-risk1500`, and `capital20k-risk2000`. The earlier ₹75,000 diagnostic is not evidence for this account.


## Expanded search update · 1 December 2026

[Expanded report](FNO_EXPANDED_REPORT.md) records 72 additional scenarios, 12 profitable historical configurations and the frozen later losses. Earlier negative results apply only to their stated rules. No live edge has been established.
