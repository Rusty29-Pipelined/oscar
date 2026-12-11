# Momentum and early-breakout acceptance

Status: implementation in progress; end-to-end verification pending.

- Add fixed, documented daily momentum and early-breakout rules, retaining existing retest rules.
- Use completed daily candles only; label next-open setups and conditional watch entries clearly.
- Explain selection/rejection for every scanned symbol and distinguish fetch/data errors.
- Save scan results and audit rows on server and offer downloads; disclose deployment storage limits.
- Backtest each family independently with next-open execution, stop-first gaps, costs and closed-trade counts.
- Compare screenshot symbols against a specified session, using strictly earlier signal dates.
- Report actual source date coverage; do not substitute old data for December 2026 or invent screenshot results.
- Test causal prefix stability, data filtering, entry/exit timing, audit completeness and Streamlit workflow.
- Deploy and verify the real scan/backtest flow where live Kite access is available. If unavailable, identify incomplete gates.
- Review final diff against all items and preserve evidence in the report.

## Evidence before deployment

- Fixed rules implemented in `oscar/equity_scans.py`; no parameter optimization after results.
- Completed-bar, data-quality, explicit history/volume/trend/risk reasons and stale-data rejection: `tests/test_equity_scans.py`.
- 53 regression tests passed in a fresh isolated environment.
- Downloaded 53 real stock histories; final daily candle cross-checked/replaced using NSE UDiFF, with hashes and coverage in `equity-research/2026-12-11/manifest.json`.
- All 53 loaded; scan replay produced 159 audit rows and 30 setup/watch rows. Atomic snapshot verified.
- Exact UI replay: Run Scan -> transfer selected/watch symbols -> Momentum backtest; 21 symbols, 247 closed trades at that intermediate engine revision, zero UI exceptions. Final 20-session boundary correction rechecked by regression tests and full research rerun; final figures are in summary.json.
- Six-family screenshot analysis (three families per each of eleven symbols) uses dates strictly before the verified 11 December event; watches distinguished from buy setups. No promise to detect all gainers.
- Both new strategies lose on average in the later sample; UI and report label them experimental.
- Diff reviewed for all requirements, no F&O UI reintroduced, no broker orders or credentials in artifacts.

Remaining gate: deploy and inspect live UI; fresh real Kite transport/universe scan cannot be claimed from mocked-transport replay. Product status remains **prototype pending live Kite verification**, even if deployment succeeds. The completed research report is independently reviewable.
