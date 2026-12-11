# Momentum and early-breakout report · 12 December 2026

Status: implemented and tested on representative real histories. Live Kite scan verification is pending a connected session. Rules were fixed before running these tests; no parameter optimization followed the results.

## Screenshot session verified

The screenshot's eleven visible prices match the official NSE EQ closes on **11 December 2026**. For example BAJAJ-AUTO closed ₹10,450 from ₹10,225, M&M ₹3,480 from ₹3,406, TMCV ₹426.40 from ₹416.60. Source: [NSE UDiFF bhavcopy](https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261211_F_0000.csv.zip).

An earlier catch means a scan using only sessions strictly BEFORE 11 December, not the event candle. We checked the preceding ten trading sessions. Watch conditions are reported separately from buy setups; they do not imply a trade was entered or profitable.

| Stock | Earlier next-open setup | Earliest conditional watch in window |
|---|---|---|
| TMCV | None | None |
| BAJAJ-AUTO | None | None |
| M&M | None | Early breakout 2026-11-30 |
| BAJFINANCE | None | Breakout retest 2026-11-30 |
| KOTAKBANK | None | Breakout retest 2026-11-27; Early breakout 2026-11-30 |
| BANKBARODA | Momentum 2026-11-30 | Early breakout 2026-12-04 |
| HDFCLIFE | None | Early breakout 2026-11-30 |
| INDHOTEL | None | Breakout retest 2026-11-27; Early breakout 2026-12-01 |
| ASIANPAINT | None | Breakout retest 2026-12-08 |
| BAJAJFINSV | None | None |
| HDFCBANK | None | Early breakout 2026-11-27 |

Momentum added a BANKBARODA setup on 30 November for the next session's open. Early breakout added conditional watches for BANKBARODA, HDFCBANK, HDFCLIFE, INDHOTEL, KOTAKBANK and M&M. It did **not** generate early confirmed buy setups for all eleven. In particular, BAJAJ-AUTO, TMCV, ASIANPAINT, BAJAJFINSV and BAJFINANCE still failed the two NEW entry families in the tested window. The per-stock CSV records their exact failing trend, volume, price-level and risk conditions as of 10 December. The 30 November BANKBARODA trade has not reached its maximum hold date by the sample end; no closed profit is invented for it.

## Frozen daily rules

All families require valid completed OHLCV, price ≥₹50, average 50-session close×volume ≥₹10 crore, and positive volume in the last 50 sessions. Duplicate/unordered candles, invalid values and unadjusted-looking gaps over 35% reject the data. The live scanner also rejects histories whose last session differs from the completed NIFTY session. An unfinished current-day candle is removed until 15:40 IST.

**Momentum:** at least 61 sessions; close>SMA20>SMA50; 10-session return 3–20%; today's gain≥1%; volume≥1.2× previous 20-session average; close in top 35% of the day's range. Stop 0.5% below the five-session low, with actual close-to-stop distance 1–8%.

**Early breakout:** at least 61 sessions; close>SMA50, SMA20>SMA50 and SMA50 rising versus ten sessions earlier. Close above the prior 20-session high, no more than 3% above that high; volume≥1.3× prior 20-session average. Stop 0.5% below ten-session low, risk 1–8%. If trend/liquidity/risk pass but price is within 2% below that high, show WATCH with a conditional close/volume confirmation. A price touch is insufficient. The watch trigger is a reference, not a backtested stop-entry order.

**Breakout retest:** original 59-session breakout, rising 200-DMA and ≥1.5× volume followed by retest, retaining its chart targets and 40-session hold. Original ready/watch list is retained. Diagnostic rows explain recent breakout/retest state and today's missing conditions.

Thresholds are OSCAR research hypotheses informed by [Zerodha's breakout discussion](https://zerodha.com/varsity/chapter/dow-theory-part-2/) and [volume education](https://zerodha.com/varsity/chapter/volumes/), not claims of officially endorsed profitable thresholds.

## Backtest

Sample: app's configured 50-stock list plus the three additional screenshot symbols = 53 current symbols. Histories from 13 December 2021 through 11 December 2026; Yahoo chart OHLCV, with the last daily candle replaced by official NSE EQ values. All 53 Yahoo latest candles had missing closes; no missing close was imputed. Other historical bars were provided by Yahoo; full multi-year values have not been independently verified against NSE. Corporate-action continuity for renamed/demerged symbols such as TMCV still requires independent verification; the gap guard alone does not certify adjusted history. Source hashes and coverage are in manifest.json. No failed symbol downloads.

The sample has current-universe/survivorship bias and screenshot-selection bias. It is not an all-NSE or point-in-time constituent test. 2022–2024 and 2025–11 December 2026 are chronological diagnostics; the universe and rules were chosen with current knowledge, so the later block is not a claim of untouched forward validation.

New families enter next session's open, skipping opening gaps above the signal close by >3%, invalid stops and actual opening risk outside 1–10%. Targets are 1.5R/2.5R/3.5R; sell one third at each, raise stop to entry after T1, maximum 20 sessions. Stop-first if both target and original stop appear in one bar; after T1, ambiguous same-bar breakeven is resolved against the strategy. Stops gapping lower use the worse open. Costs/slippage are 0.2% each side, an estimate rather than exact date-specific taxes. Unresolved end-sample new-family trades are excluded from closed-trade statistics.

### Later period: 2025–11 December 2026

| Family | Closed trades | Net win rate | Mean net return / trade | Profit factor |
|---|---:|---:|---:|---:|
| Breakout retest | 96 | 43.8% | -0.17% | 0.95 |
| Momentum | 153 | 40.5% | -0.42% | 0.83 |
| Early breakout | 95 | 42.1% | -0.86% | 0.68 |

Both new families lose on average in the later period. Broader detection does **not** establish improved investment returns. These statistics are per trade, not the return of a ₹1 lakh portfolio; simultaneous correlated trades, capital allocation, dividends and cash interest are not modeled. The baseline retains its existing backtest engine/40-session convention, so these are separate rule reports, not a fully harmonized portfolio comparison. Trade ledgers and both period summaries are retained; no weak results were hidden.

## UI and persistence

Run Scan checks all three families and shows next-open setups, conditional watches and a searchable audit for **every scanned symbol × strategy**. Missing fetches are DATA ERROR, not strategy rejections. Partial alphabetic universe scans are explicitly labeled. Entry/SL/three targets and explanations are downloadable; server JSON snapshots use atomic writes. `OSCAR_SCAN_DIR` can point to persistent storage; default server storage may reset on deployment.

Backtest selects each family separately. **Use stocks from latest scan** transfers the actual selected/watch universe into the backtest input. The full market-data-to-scan-to-snapshot-to-backtest UI was replayed using the downloaded real histories, with the broker transport mocked; that is not a live Kite API verification.

## Evidence and limitations

- 53 regression tests passed, including completed-day exclusion, explicit rejects, new-family selection, stale/invalid data rejection, next-open timing, stable closed-trade prefixes and snapshot round-trip.
- Replay UI evidence and final deployment status are recorded in MOMENTUM_ACCEPTANCE.md.
- `screenshot-earlier.csv`: every screenshot symbol/family, prior setup/watch dates and exact 10 December reasons.
- `selection-audit.csv`: full 11 December audit for all 53 symbols.
- `trades.csv`, `summary.json`, `manifest.json`: reproducible closed-trade evidence and data provenance.

Reproduce: `python scripts/equity_research.py --cache CACHE --out OUTPUT --bhav NSE_ZIP`. It downloads public Yahoo histories and uses the supplied 11 December NSE zip. No credentials or raw account data are stored.
