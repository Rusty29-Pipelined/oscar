"""OSCAR: breakout-retest scanner and backtest on Kite Connect daily data. No orders are placed."""
import io
import csv
import os
import json
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
import streamlit as st
from oscar.fno_daily import STRATEGIES, daily_plan, saved_plan, save_once, journal
from oscar.models import Candle
from oscar import retest
from oscar.fno import fetch_nifty_index, fetch_chain, plan as fno_plan, backtest_index
from oscar.sources import kite_equity_instruments, kite_candles, kite_login_url, kite_exchange_request_token

st.set_page_config(page_title="OSCAR · Research desk", page_icon="◈", layout="wide")
st.markdown("""<style>
.stApp{background:#0A0B0D;color:#F2F3F5}.block-container{max-width:1400px;padding-top:2rem}
[data-testid="stMetric"]{background:#131418;border:1px solid #23252B;border-radius:12px;padding:12px}
div.stButton>button{border:1px solid #2E3138;background:#1B1D22;color:#F2F3F5;border-radius:10px}
</style>""", unsafe_allow_html=True)

IST = timezone(timedelta(hours=5, minutes=30))
NIFTY_50_TOKEN = 256265  # Kite instrument token for the NIFTY 50 index
NIFTY_50 = ("ADANIENT,ADANIPORTS,APOLLOHOSP,ASIANPAINT,AXISBANK,BAJAJ-AUTO,BAJFINANCE,BAJAJFINSV,BEL,BHARTIARTL,"
            "CIPLA,COALINDIA,DRREDDY,EICHERMOT,GRASIM,HCLTECH,HDFCBANK,HDFCLIFE,HINDALCO,HINDUNILVR,"
            "ICICIBANK,INDIGO,INFY,ITC,JSWSTEEL,KOTAKBANK,LT,M&M,MARUTI,MAXHEALTH,"
            "NESTLEIND,NTPC,ONGC,POWERGRID,RELIANCE,SBILIFE,SHRIRAMFIN,SBIN,SUNPHARMA,TCS,"
            "TATACONSUM,TATASTEEL,TECHM,TITAN,TRENT,ULTRACEMCO,WIPRO,BRITANNIA,HEROMOTOCO,DIVISLAB")


@st.cache_data(ttl=3600, show_spinner=False)
def load_kite_instruments():
    return kite_equity_instruments()


@st.cache_resource
def kite_session():
    """Process-wide Kite login state; the token lives only in server memory."""
    return {}


def kite_expiry(login_at):
    """Kite access tokens expire at 06:00 IST the morning after login."""
    expiry = login_at.replace(hour=6, minute=0, second=0, microsecond=0)
    return expiry if login_at < expiry else expiry + timedelta(days=1)


def candles(token, symbol, days):
    end = date.today()
    rows = kite_candles(token, "1day", str(end), str(end - timedelta(days=days)), symbol)
    return [Candle(symbol, str(r["date"]), "1d", float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]), float(r["volume"])) for r in rows]


MAX_MISSED = 0.02  # beyond 2% of symbols unfetchable after retries, the run is treated as failed


def fetch_all(symbols, instruments, days, label, handle):
    """Fetch and process one symbol at a time so candles are not all held in memory.

    Each request already retries timeouts and server errors; symbols that still fail get a second pass.
    A handful left after that (at most MAX_MISSED, e.g. a suspended stock) are returned by name and shown
    to the user as not checked. An expired login or a wider outage stops the run with no results.
    """
    def attempt(symbol):
        try:
            series = candles(instruments[symbol], symbol, days)
        except Exception as exc:
            return f"{symbol}: {exc}"
        try:
            handle(symbol, series)
        except Exception as exc:  # a bug on one stock's data must not sink the whole scan
            return f"{symbol}: could not be analysed ({type(exc).__name__}: {exc})"
        return None

    bar = st.progress(0, text=f"{label}: 0/{len(symbols)}")
    failures = []
    for i, symbol in enumerate(symbols, 1):
        error = attempt(symbol)
        if error:
            failures.append((symbol, error))
            if "HTTP Error 403" in error:
                bar.empty()
                raise RuntimeError("Kite session expired or was rejected, so no results are shown. Click Login with Kite and run again. " + error)
        bar.progress(i / len(symbols), text=f"{label}: {i}/{len(symbols)}")
    bar.empty()
    missed = [e for e in (attempt(sym) for sym, _ in failures) if e]
    if len(missed) > max(1, int(len(symbols) * MAX_MISSED)):
        raise RuntimeError(f"{len(missed)} of {len(symbols)} symbols failed, so no results are shown. " + " | ".join(missed[:5]))
    return missed


def csv_bytes(rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    out = io.StringIO(); writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader(); writer.writerows(rows)
    return out.getvalue()


def require_kite():
    if not (os.environ.get("KITE_API_KEY") and os.environ.get("KITE_ACCESS_TOKEN")):
        raise RuntimeError("Kite is not connected: click Login with Kite first")


session = kite_session()
request_token = st.query_params.get("request_token")
if request_token:
    try:
        data = kite_exchange_request_token(request_token)
        os.environ["KITE_ACCESS_TOKEN"] = data["access_token"]
        session.update(user_id=data.get("user_id", ""), login_at=datetime.now(IST))
        st.query_params.clear()
        st.rerun()
    except Exception as exc:
        st.query_params.clear()
        st.error(str(exc))

st.title("OSCAR")
st.caption("Breakout-retest swing scanner · NSE daily · research only, no orders")
login_col, status_col = st.columns([1, 4])
login_col.link_button("Login with Kite", kite_login_url())
if session.get("login_at") and datetime.now(IST) < kite_expiry(session["login_at"]):
    status_col.success(f"Kite connected · {session['user_id']} · valid until {kite_expiry(session['login_at']):%d %b, %H:%M} IST")
elif session.get("login_at"):
    status_col.warning("Kite session expired at 06:00 IST. Click Login with Kite.")
else:
    status_col.info("Not logged in. Click Login with Kite (the login resets when the server restarts or sleeps).")

scan_tab, backtest_tab, fno_tab = st.tabs(["Scan", "Backtest", "NIFTY F&O research"])

with scan_tab:
    limit = st.number_input("Stocks to scan (0 = all NSE stocks, ~15 min)", min_value=0, max_value=3000, value=0, step=100)
    if st.button("Run scan", type="primary"):
        try:
            require_kite()
            instruments = load_kite_instruments()
            symbols = sorted(instruments)[:int(limit)] if limit else sorted(instruments)
            nifty = candles(NIFTY_50_TOKEN, "NIFTY 50", 500)
            regime = retest.market_regime(nifty)
            rows, ready, skipped = [], [], []

            def check(symbol, series):
                problem = retest.data_problem(series[-300:])
                if problem:
                    skipped.append(f"{symbol}: {problem}")
                elif len(series) >= 251:
                    hit = retest.scan(symbol, series, regime)
                    if hit:
                        rows.append(hit)
                    else:
                        near = retest.ready(symbol, series)
                        if near:
                            ready.append(near)
            missed = fetch_all(symbols, instruments, 500, "Scanning", check)
            st.session_state["scan"] = {"rows": rows, "missed": missed, "ready": sorted(ready, key=lambda r: r["pct_away"]), "skipped": skipped, "market_ok": regime.get(retest.day(nifty[-1]), False),
                                        "as_of": retest.day(nifty[-1]), "count": len(symbols)}
        except Exception as exc:
            st.session_state.pop("scan", None)
            st.error(f"Scan failed: {exc}")

    result = st.session_state.get("scan")
    if result:
        st.caption(f"Data as of {result['as_of']} · {result['count']} stocks scanned")
        if result.get("missed"):
            st.warning(f"{len(result['missed'])} stock(s) could not be fetched even after retries and were not checked: " + " | ".join(result["missed"]))
        buys = [r for r in result["rows"] if r["action"].startswith("BUY")]
        watch = [r for r in result["rows"] if r["action"] == "WATCH"]
        cols = ["symbol", "entry", "stop_loss", "stop_pct", "target_1", "target_2", "target_3", "t1_pct", "breakout_date"]
        st.subheader(f"Buy at next open · {len(buys)}")
        if buys:
            st.dataframe([{k: r[k] for k in cols} for r in buys], use_container_width=True, hide_index=True)
            st.caption("Entry shown at today's close. Stop is the base low, max 10%. Targets are the next chart resistance levels (prior swing highs, else measured moves). Sell a third at each target, move the stop to entry after T-1, close the rest after 40 sessions.")
        else:
            st.write("None today.")
        st.subheader(f"Watchlist (broke out, waiting for retest) · {len(watch)}")
        if watch:
            st.dataframe([{"symbol": r["symbol"], "buy_zone": r["buy_zone"], "stop_loss": r["stop_loss"], "target_1": r["target_1"], "target_2": r["target_2"], "target_3": r["target_3"], "last_close": r["last_close"], "breakout_date": r["breakout_date"]} for r in watch],
                         use_container_width=True, hide_index=True)
        else:
            st.write("None today.")
        near = result.get("ready", [])
        st.subheader(f"Ready to break out (within 5% of the 60-day high) · {len(near)}")
        if near:
            st.dataframe([{k: r[k] for k in ("symbol", "last_close", "buy_above", "pct_away", "stop_loss", "stop_pct", "target_1", "target_2", "target_3")} for r in near],
                         use_container_width=True, hide_index=True)
            st.caption("Heads-up list, not a buy signal. A stock moves to the Watchlist when it closes above buy_above on 1.5x volume, then to Buy on the retest.")
        else:
            st.write("None today.")
        if result["rows"]:
            st.download_button("Download scan CSV", csv_bytes(result["rows"]), "oscar-scan.csv", "text/csv")
        if result["skipped"]:
            with st.expander(f"Skipped for data problems · {len(result['skipped'])}"):
                st.write("\n".join(result["skipped"]))

with backtest_tab:
    bt_symbols = st.text_area("Stocks (comma-separated)", value=NIFTY_50, height=90)
    bt_years = st.slider("Years of history", 3, 7, 7)
    if st.button("Run backtest", type="primary"):
        try:
            require_kite()
            symbols = [s.strip().upper() for s in bt_symbols.split(",") if s.strip()]
            instruments = load_kite_instruments()
            missing = [s for s in symbols if s not in instruments]
            if missing:
                raise ValueError("Not found in Kite NSE equities: " + ", ".join(missing))
            days = int(bt_years * 365.25)
            regime = retest.market_regime(candles(NIFTY_50_TOKEN, "NIFTY 50", days))
            trades, skipped = [], []

            def test(symbol, series):
                problem = retest.data_problem(series)
                if problem:
                    skipped.append(f"{symbol}: {problem}")
                else:
                    trades.extend(retest.backtest(symbol, series, regime))
            missed = fetch_all(symbols, instruments, days, "Backtesting", test)
            skipped += [f"{m} (not fetched)" for m in missed]
            st.session_state["backtest"] = {"trades": trades, "summary": retest.summarize(trades), "skipped": skipped,
                                            "count": len(symbols) - len(skipped), "years": bt_years}
        except Exception as exc:
            st.session_state.pop("backtest", None)
            st.error(f"Backtest failed: {exc}")

    result = st.session_state.get("backtest")
    if result:
        s = result["summary"]
        if not s:
            st.warning("No trades for these stocks and period.")
        else:
            st.caption(f"{result['count']} stocks · last {result['years']} years · costs 0.2% per side included")
            a, b, c, d = st.columns(4)
            a.metric("Win rate", f"{s['win_rate']}%", f"{s['trades']} trades", delta_color="off")
            b.metric("Average per trade", f"{s['avg_return']:+.2f}%")
            c.metric("Profit factor", s["profit_factor"] if s["profit_factor"] is not None else "n/a")
            d.metric("Worst trade", f"{s['worst']:.1f}%", f"max losing streak {s['max_losing_streak']}", delta_color="off")
            st.caption(f"Average win {s['avg_win']:+.2f}% · average loss {s['avg_loss']:.2f}% · targets hit: T-1 {s['t1_hit_pct']}%, T-2 {s['t2_hit_pct']}%, T-3 {s['t3_hit_pct']}% · average {s['avg_days']} days per trade")
            st.download_button("Download trade ledger", csv_bytes(result["trades"]), "oscar-backtest.csv", "text/csv")
        if result["skipped"]:
            with st.expander(f"Skipped for data problems · {len(result['skipped'])}"):
                st.write("\n".join(result["skipped"]))


with fno_tab:
    st.subheader("NIFTY F&O research")
    st.warning("Research gate failed: the first real option-premium backtest was negative. This is a read-only experimental planner, not a live trade recommendation. No orders are placed.")
    st.markdown("### Daily option-buying setup")
    st.caption("The three saved research strategies are checked together. At most one setup is saved per day. A qualifying trade is not guaranteed every day. No orders are placed.")
    st.dataframe([{"Saved strategy": x["name"], "Premium SL": f"{x['stop']:.0%}",
                   "Premium target": f"{x['target']:.0%}", "Strategy loss cap ₹": x["risk"],
                   "Historical net win %": x["win_rate"], "Backtest trades": x["trades"]}
                  for x in STRATEGIES], use_container_width=True, hide_index=True)
    st.caption("Win rates are exploratory Jan–Jun 2026 results. Each finalist lost its one July check trade. The combined daily selection has not been backtested as a portfolio.")
    capital = st.number_input("Available F&O capital (₹)", min_value=1000, value=20000, step=1000, key="fno_capital_daily")
    risk_rupees = st.selectbox("Your maximum planned loss per trade (₹)", [1000, 1500, 2000], index=1, key="fno_daily_risk")
    st.caption("Each strategy keeps its saved loss cap: A ₹1,500; B and EMA ₹1,000. Your setting can reduce that cap. Stops can slip. One lot only; contract size comes from Kite.")
    now = datetime.now(IST)
    try:
        recorded = saved_plan(now.date())
    except Exception as exc:
        recorded = None
        st.error("Daily journal unavailable; scan is disabled until storage is restored.")
        st.session_state["fno_storage_error"] = str(exc)
    if st.button("Find today's option-buying setup", key="fno_daily_scan", disabled="fno_storage_error" in st.session_state):
        try:
            if recorded:
                st.session_state["fno_daily_result"] = recorded
            else:
                require_kite()
                with st.spinner("Checking NIFTY candles, saved strategies and live option quotes…"):
                    now = datetime.now(IST)
                    if now.weekday() > 4 or not (now.replace(hour=9, minute=30, second=0) <= now <= now.replace(hour=14, minute=30, second=0)):
                        result = {"status": "NO TRADE", "reason": "Scan on a trading day from 09:30 to 14:30 IST"}
                    else:
                        spot, bars = fetch_nifty_index(now)
                        chain = fetch_chain(spot, now, strikes_each_side=5)
                        result = daily_plan(bars, chain, spot, now, float(capital), int(risk_rupees))
                        if result["status"] == "PLAN":
                            result = save_once(result, now.date())
                    st.session_state["fno_daily_result"] = result
        except Exception as exc:
            st.error(f"Unable to produce a setup: {exc}")
    result = recorded or st.session_state.get("fno_daily_result")
    if result:
        if result["status"] == "NO TRADE":
            st.info("NO TRADE · " + result["reason"])
            st.caption("You can scan again after the next five-minute candle closes.")
        elif result.get("day") == now.date().isoformat():
            st.success(f"Today's saved research setup · {result['strategy']} · BUY {result['direction']}")
            st.write(f"**{result['contract']}** · {result['lots']} lot · {result['quantity']} units · expiry {result['expiry']}")
            entry_col, sl_col, target_col = st.columns(3)
            entry_col.metric("Entry limit", f"₹{result['entry_limit']:,.2f}")
            sl_col.metric("Stop-loss premium", f"₹{result['premium_stop']:,.2f}")
            target_col.metric("Target premium", f"₹{result['premium_target']:,.2f}")
            st.write(f"Estimated loss including costs: **₹{result['estimated_loss_with_costs']:,.0f}** · Capital with buffer: **₹{result['capital_required_with_buffer']:,.0f}** · Target net scenario: **₹{result['estimated_target_net']:,.0f}**")
            st.caption(f"Saved {result['checked_at']} · Signal {result['signal_time']} · Exit by {result['exit_by']} · Entry quote expires {result['valid_until']}")
            st.warning("This is the one saved setup for today. The displayed quote is a snapshot: after its validity ends, recheck price, spread and risk in Kite. Do not chase the entry. A saved setup is not an executed order or a live validated recommendation.")
            st.download_button("Download today's setup", json.dumps(result, indent=2), f"oscar-option-setup-{result['day']}.json", "application/json")
    with st.expander("Saved daily setups"):
        try:
            saved_rows = journal()
            if saved_rows:
                st.dataframe(saved_rows, use_container_width=True, hide_index=True)
            else:
                st.caption("No qualifying setup has been saved yet.")
        except Exception:
            st.caption("Journal storage unavailable.")
        st.caption("Saved setups survive refreshes on this server. A server redeployment can reset the journal unless persistent storage is configured.")
    st.markdown("### Historical option-premium backtest")
    st.caption("Public 1-minute data, 2 Feb–28 Apr 2026; 57 trading days. Historical bid/ask is unavailable. Adverse 0.5% slippage each side and ₹40 round-trip brokerage modeled; other charges excluded.")
    st.dataframe([
        {"Capital": "₹75,000", "Risk limit": "0.5%", "Trades": 0, "Net simulated P&L": "₹0"},
        {"Capital": "₹75,000", "Risk limit": "2.0%", "Trades": 13, "Net simulated P&L": "−₹3,648.33"},
        {"Capital": "₹1,00,000", "Risk limit": "0.5%", "Trades": 0, "Net simulated P&L": "₹0"},
        {"Capital": "₹1,00,000", "Risk limit": "2.0%", "Trades": 15, "Net simulated P&L": "−₹3,273.24"},
    ], use_container_width=True, hide_index=True)
    st.caption("The tested setup did not achieve the ₹1,500 daily target. Results do not justify live trading. Full methodology and trade ledger are in the source repository's FNO_BACKTEST_REPORT.md.")
    st.markdown("### Strategy research: option buying only")
    st.caption("TA-Lib MACD/ADX and Bollinger squeeze filters were tested with the same option stop, target, sizing and cost assumptions. ₹75,000 capital; 2% planned risk limit; ₹1,500 minimum indicative Target 1 gain.")
    st.dataframe([
        {"Strategy": "Original breakout", "Jan–Apr 2026": "20 trades · −₹819", "May–Jun 2026": "8 trades · −₹10,258"},
        {"Strategy": "MACD / ADX", "Jan–Apr 2026": "15 trades · +₹2,085", "May–Jun 2026": "4 trades · −₹5,843"},
        {"Strategy": "Bollinger squeeze", "Jan–Apr 2026": "4 trades · −₹3,423", "May–Jun 2026": "2 trades · −₹1,452"},
    ], use_container_width=True, hide_index=True)
    st.warning("All three variants lost money in the later period. No version is cleared for live option buying.")
    st.markdown("### YouTube playbook tests · ₹20,000 capital")
    st.caption("Adaptations of published rules; next-minute option entries, approximate charges and evolving cash. These setups remain historical research only.")
    research_rows = []
    for loss_limit in (1000, 1500, 2000):
        report_path = Path(__file__).parent / f"fno-research/capital20k-risk{loss_limit}/playbook-summary.json"
        if report_path.exists():
            report = json.loads(report_path.read_text())
            for name, periods in report["results"].items():
                for period, result in periods.items():
                    research_rows.append({"Strategy": name, "Loss limit ₹": loss_limit,
                                          "Period": period, "Trades": result["trades"],
                                          "Win rate %": result["win_rate_pct"],
                                          "Simulated net ₹": result["net_pnl_rupees"],
                                          "Drawdown ₹": result["max_drawdown_rupees"]})
    if research_rows:
        st.dataframe(research_rows, use_container_width=True, hide_index=True)
    st.markdown("### Expanded research: profitable historical candidates")
    st.caption("Selected from 72 exploratory trials, Jan–9 Jun 2026. ₹20,000 per separate account. These are adaptations; the first two share the same entry family. July 1–2 frozen check: one losing trade each. Paper research only.")
    st.dataframe([
        {"Candidate": "DD-style momentum A", "Stop / target": "15% / 15%", "Risk cap ₹": 1500, "Trades": 21, "Net win rate %": 71.43, "Simulated net ₹": 8094.24, "Drawdown ₹": 3139.06, "July check ₹": -1231.67},
        {"Candidate": "DD-style momentum B", "Stop / target": "10% / 10%", "Risk cap ₹": 1000, "Trades": 21, "Net win rate %": 71.43, "Simulated net ₹": 4567.23, "Drawdown ₹": 1461.42, "July check ₹": -857.06},
        {"Candidate": "EMA 9/21 crossover", "Stop / target": "15% / 30%", "Risk cap ₹": 1000, "Trades": 25, "Net win rate %": 44.0, "Simulated net ₹": 5184.03, "Drawdown ₹": 3767.57, "July check ₹": -966.51},
    ], use_container_width=True, hide_index=True)
    st.markdown("[Expanded rules, sources and all trials](https://github.com/Rusty29-Pipelined/oscar/blob/main/FNO_EXPANDED_REPORT.md)")
