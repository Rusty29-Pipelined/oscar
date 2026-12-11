"""OSCAR: breakout-retest scanner and backtest on Kite Connect daily data. No orders are placed."""
import io
import csv
import os
from datetime import date, datetime, timedelta, timezone
import streamlit as st
from oscar.models import Candle
from oscar import retest
from oscar.equity_scans import FAMILIES, completed, scan_all, backtest as equity_backtest
from oscar.scan_store import save_scan
import json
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
st.caption("Momentum, early breakout and retest · completed NSE daily candles · research only, no orders")
login_col, status_col = st.columns([1, 4])
login_col.link_button("Login with Kite", kite_login_url())
if session.get("login_at") and datetime.now(IST) < kite_expiry(session["login_at"]):
    status_col.success(f"Kite connected · {session['user_id']} · valid until {kite_expiry(session['login_at']):%d %b, %H:%M} IST")
elif session.get("login_at"):
    status_col.warning("Kite session expired at 06:00 IST. Click Login with Kite.")
else:
    status_col.info("Not logged in. Click Login with Kite (the login resets when the server restarts or sleeps).")

scan_tab, backtest_tab = st.tabs(["Scan", "Backtest"])

with scan_tab:
    limit = st.number_input("Stocks to scan (0 = all NSE stocks, ~15 min)", min_value=0, max_value=3000, value=0, step=100)
    specific = st.text_input("Specific stocks (optional, comma-separated)", placeholder="Leave blank for the NSE universe; e.g. BAJAJ-AUTO,M&M,HDFCBANK")
    if st.button("Run scan", type="primary"):
        try:
            require_kite()
            instruments = load_kite_instruments()
            requested = sorted({s.strip().upper() for s in specific.split(",") if s.strip()})
            missing_symbols = [s for s in requested if s not in instruments]
            symbols = [s for s in requested if s in instruments] if requested else (sorted(instruments)[:int(limit)] if limit else sorted(instruments))
            if not symbols: raise RuntimeError("None of the requested symbols were found in Kite's NSE equity universe")
            nifty = completed(candles(NIFTY_50_TOKEN, "NIFTY 50", 500))
            if not nifty: raise RuntimeError("No completed NIFTY daily candles")
            regime = retest.market_regime(nifty)
            rows, audits, skipped = [], [], []
            for symbol in missing_symbols:
                audits.extend({"symbol": symbol, "strategy": f, "status": "NOT IN UNIVERSE", "as_of": "",
                               "reason": "Symbol not found in Kite NSE equity instruments; no strategy evaluation", "passed_checks": "", "checks": []} for f in FAMILIES)
            as_of = retest.day(nifty[-1])
            def check(symbol, series):
                series = completed(series)
                hits, reasons = scan_all(symbol, series, as_of=as_of)
                rows.extend(hits)
                audits.extend(reasons)
            missed = fetch_all(symbols, instruments, 500, "Scanning", check)
            for message in missed:
                symbol = message.split(":", 1)[0]
                audits.extend({"symbol": symbol, "strategy": f, "status": "DATA ERROR", "as_of": "",
                               "reason": message, "passed_checks": "", "checks": []} for f in FAMILIES)
            result = {"rows": rows, "audit": audits, "missed": missed, "skipped": skipped,
                      "as_of": as_of, "count": len(symbols), "partial_universe": bool(limit) and not requested, "specific_symbols": requested,
                      "strategies": list(FAMILIES)}
            try:
                result["saved_path"] = save_scan(result)
            except OSError as exc:
                result["save_error"] = str(exc)
            st.session_state["scan"] = result
        except Exception as exc:
            st.session_state.pop("scan", None)
            st.error(f"Scan failed: {exc}")

    result = st.session_state.get("scan")
    if result:
        st.caption(f"Data as of {result['as_of']} · {result['count']} stocks scanned")
        if result.get("missed"):
            st.warning(f"{len(result['missed'])} stock(s) could not be fetched even after retries and were not checked: " + " | ".join(result["missed"]))
        if result.get("partial_universe"):
            st.warning("Partial scan: only the first requested stocks alphabetically were checked. Set stocks to 0 to scan the full universe.")
        if result.get("specific_symbols"):
            st.caption("Requested symbol scan: " + ", ".join(result["specific_symbols"]))
        if result.get("save_error"):
            st.warning("Server snapshot could not be saved. Download the results below.")
        st.caption("Momentum and Early breakout are experimental: their later-period backtests were negative. Selection is a rule match, not a validated profit forecast.")
        chosen = st.multiselect("Show strategies", list(FAMILIES), default=list(FAMILIES))
        visible = [r for r in result["rows"] if r.get("strategy") in chosen]
        buys = [r for r in visible if r["action"].startswith("BUY")]
        watch = [r for r in visible if r["action"] == "WATCH"]
        st.subheader(f"Next-open setups · {len(buys)}")
        if buys:
            cols = ("symbol", "strategy", "signal_date", "entry", "stop_loss", "stop_pct", "target_1", "target_2", "target_3", "selection_reason")
            st.dataframe([{k: r.get(k) for k in cols} for r in buys], use_container_width=True, hide_index=True)
            st.caption("Entry reference is the completed session's close. Recheck next open: skip gaps over 3% or invalid stops. New momentum/early-breakout rules sell thirds at 1.5R, 2.5R, 3.5R; move stop to entry after T1; maximum 20 sessions. Retest retains its original targets and 40-session hold.")
        else:
            st.write("No qualifying next-open setups.")
        st.subheader(f"Conditional watch · {len(watch)}")
        if watch:
            cols = ("symbol", "strategy", "last_close", "buy_above", "buy_zone", "condition", "selection_reason")
            st.dataframe([{k: r.get(k) for k in cols} for r in watch], use_container_width=True, hide_index=True)
            st.caption("Watch rows are conditional, not buy signals. A price touch alone does not confirm a daily breakout.")
        st.subheader("Why each stock passed or failed")
        search = st.text_input("Find stock in audit", placeholder="e.g. BAJAJ-AUTO, M&M, HDFCBANK").strip().upper()
        audit = [a for a in result.get("audit", []) if a["strategy"] in chosen and (not search or search in a["symbol"])]
        if audit:
            st.dataframe([{k: a.get(k, "") for k in ("symbol", "strategy", "status", "as_of", "reason", "passed_checks")} for a in audit], use_container_width=True, hide_index=True)
        else:
            st.write("No matching audit rows. A symbol outside the scanned universe was not checked.")
        st.download_button("Download complete scan and explanations", json.dumps(result, indent=2), "oscar-scan-audit.json", "application/json")
        if result.get("audit"):
            st.download_button("Download audit CSV", csv_bytes([{k: v for k, v in a.items() if k != "checks"} for a in result["audit"]]), "oscar-audit.csv", "text/csv")
        if result["rows"]:
            st.download_button("Download setup CSV", csv_bytes(result["rows"]), "oscar-scan.csv", "text/csv")
        st.caption("Snapshots are retained on this server; deployments can reset storage unless a persistent scan directory is configured.")

with backtest_tab:
    if "bt_symbols" not in st.session_state:
        st.session_state["bt_symbols"] = NIFTY_50
    if st.button("Use stocks from latest scan", key="bt_use_scan"):
        scan_symbols = sorted({r["symbol"] for r in st.session_state.get("scan", {}).get("rows", [])})
        if scan_symbols:
            st.session_state["bt_symbols"] = ",".join(scan_symbols)
        else:
            st.info("Run a scan with selected or watch stocks first.")
    bt_symbols = st.text_area("Stocks (comma-separated)", key="bt_symbols", height=90)
    bt_family = st.selectbox("Strategy to backtest", list(FAMILIES))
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
                series = completed(series)
                problem = retest.data_problem(series) if bt_family == "Breakout retest" else None
                if problem:
                    skipped.append(f"{symbol}: {problem}")
                else:
                    trades.extend(dict(t, strategy=bt_family) for t in equity_backtest(symbol, series, bt_family))
            missed = fetch_all(symbols, instruments, days, "Backtesting", test)
            skipped += [f"{m} (not fetched)" for m in missed]
            st.session_state["backtest"] = {"trades": trades, "summary": retest.summarize(trades), "skipped": skipped,
                                            "count": len(symbols) - len(skipped), "years": bt_years, "strategy": bt_family}
        except Exception as exc:
            st.session_state.pop("backtest", None)
            st.error(f"Backtest failed: {exc}")

    result = st.session_state.get("backtest")
    if result:
        s = result["summary"]
        if not s:
            st.warning("No trades for these stocks and period.")
        else:
            st.caption(f"{result.get('strategy', 'Breakout retest')} · {result['count']} stocks · last {result['years']} years · costs 0.2% per side included")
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
