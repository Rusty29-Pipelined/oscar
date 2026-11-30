import unittest
from datetime import datetime, date, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from oscar.fno import nifty_contracts, plan, backtest_index, signal

IST = ZoneInfo("Asia/Kolkata")


class FnoTests(unittest.TestCase):
    def test_contracts_only_current_nifty_options(self):
        raw = ("instrument_token,tradingsymbol,name,expiry,strike,lot_size,instrument_type,segment\n"
               "1,NIFTY26D0126000CE,NIFTY,2026-12-01,26000,75,CE,NFO-OPT\n"
               "2,NIFTY26D0126000PE,NIFTY,2026-12-01,26000,75,PE,NFO-OPT\n"
               "3,BANKNIFTY26D0126000CE,BANKNIFTY,2026-12-01,26000,30,CE,NFO-OPT\n"
               "4,NIFTY26N2626000CE,NIFTY,2026-11-26,26000,75,CE,NFO-OPT\n").encode()
        result = nifty_contracts(raw, date(2026, 11, 30))
        self.assertEqual([r["token"] for r in result], [1, 2])

    def test_no_trade_outside_window_and_ambiguous_signal(self):
        now = datetime(2026, 11, 30, 15, 0, tzinfo=IST)
        self.assertEqual(plan([], [], 26000, now)["status"], "NO TRADE")
        self.assertIn("55", signal([])["reason"])

    def test_liquid_plan_and_risk_cap(self):
        now = datetime(2026, 11, 30, 10, 30, tzinfo=IST)
        contract = {"symbol": "NIFTY26D0326000CE", "expiry": date(2026, 12, 3),
                    "strike": 26000, "side": "CE", "lot_size": 75,
                    "quote": {"exchange_timestamp": "2026-11-30 10:29:30",
                              "volume": 20000, "oi": 100000,
                              "depth": {"buy": [{"price": 99}], "sell": [{"price": 100}]}}}
        setup = {"side": "CE", "entry": 26000, "stop": 25980,
                 "target_1": 26030, "target_2": 26040,
                 "signal_time": "2026-11-30T10:25:00"}
        with patch("oscar.fno.signal", return_value=setup):
            result = plan([], [contract], 26000, now, capital=75000, max_risk_pct=.5)
            self.assertEqual(result["status"], "NO TRADE")  # one lot risks ₹1,500 > ₹375
            result = plan([], [contract], 26000, now, capital=75000, max_risk_pct=.5,
                          min_target_profit=1500)
            self.assertIn("Desired T1 gain", result["reason"])
            result = plan([], [contract], 26000, now, capital=75000, max_risk_pct=2)
            self.assertEqual(result["lots"], 1)
            self.assertEqual(result["max_planned_loss"], 1500)
            contract["quote"]["exchange_timestamp"] = "2026-11-30 10:20:00"
            self.assertEqual(plan([], [contract], 26000, now, 75000, 2)["status"], "NO TRADE")

    def test_proxy_requires_completed_forward_bar(self):
        bars = [{"date": "2026-11-30T10:00:00", "open": 26000, "high": 26005,
                 "low": 25995, "close": 26000} for _ in range(55)]
        self.assertEqual(backtest_index(bars), [])

    def test_proxy_next_bar_target_and_one_trade_per_day(self):
        base = datetime(2026, 11, 30, 9, 15)
        bars = []
        for i in range(55):
            bars.append({"date": (base + timedelta(minutes=5 * i)).isoformat(),
                         "open": 100, "high": 101, "low": 99, "close": 100})
        bars[-1].update(open=100, high=104, low=100, close=103)
        bars.append({"date": (base + timedelta(minutes=5 * 55)).isoformat(),
                     "open": 103, "high": 110, "low": 102, "close": 109})
        self.assertEqual(signal(bars[:55])["side"], "CE")
        trades = backtest_index(bars)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["reason"], "target")
        self.assertEqual(trades[0]["net_points"], 4)


if __name__ == "__main__":
    unittest.main()
