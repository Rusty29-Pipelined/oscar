# NIFTY F&O planner acceptance

Status: prototype until a live Kite NFO session and deployment are verified.

- [ ] Build the current NIFTY option chain from Kite NFO instruments and full quotes; reject stale or missing quotes. Parser and quote guards tested; live NFO access unverified.
- [x] Produce at most one daily plan in a browser session with underlying and option entry, stop, targets, lot risk, and a no-trade reason.
- [x] Never imply a daily profit is guaranteed; cap risk independently of the desired rupee gain.
- [x] Exclude incomplete candles and avoid lookahead in the historical underlying-signal backtest. Synthetic next-bar test passes.
- [x] Report historical option P&L only when archived option quotes exist; otherwise label the backtest as underlying proxy.
- [x] Verify tests and a representative local workflow: 24 unit tests pass; Streamlit AppTest renders F&O section with zero exceptions.
- [x] Run a real NIFTY option-premium backtest using 13 public weekly expiry files. Results and limitations are in `reports/FNO_BACKTEST_REPORT.md`. It fails the profitability gate.
- [x] Verify the F&O research tab and negative backtest summary render in the deployed OSCAR app.
- [ ] Verify the live NFO quote and index-candle path after Kite login. The Render restart cleared the in-memory session.

Independent review: deployed read-only research feature, not a trading-ready system. The daily-plan limit is Streamlit session state, not durable across browser sessions or server restarts. The public historical option data provides actual premium OHLCV/OI but lacks bid/ask, so execution claims remain uncertain. The tested strategy has negative simulated returns; live trading is not approved.
