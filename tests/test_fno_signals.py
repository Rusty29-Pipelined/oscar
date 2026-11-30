import unittest
from datetime import datetime, timedelta

from oscar.fno_signals import signal


class StrategyFilterTests(unittest.TestCase):
    def test_unknown_strategy_is_rejected(self):
        with self.assertRaises(ValueError):
            signal([], "unknown")

    def test_indicator_filters_fail_closed_on_short_history(self):
        for name in ("macd_adx", "squeeze"):
            self.assertIsNone(signal([], name)["side"])

    def test_gap_orb_uses_completed_opening_range_and_prior_high(self):
        prior_start = datetime(2026, 1, 5, 9, 15)
        today_start = datetime(2026, 1, 6, 9, 15)
        bars = [{"date": (prior_start + timedelta(minutes=5*i)).isoformat(),
                 "open": 26000, "high": 26050, "low": 25950, "close": 26000}
                for i in range(75)]
        bars += [{"date": (today_start + timedelta(minutes=5*i)).isoformat(),
                  "open": 26030, "high": 26060, "low": 26010, "close": 26040}
                 for i in range(3)]
        bars.append({"date": (today_start + timedelta(minutes=15)).isoformat(),
                     "open": 26040, "high": 26110, "low": 26035, "close": 26100})
        self.assertEqual(signal(bars, "gap_orb")["side"], "CE")
        self.assertIsNone(signal(bars[:-1], "gap_orb")["side"])

    def test_first_five_minute_signal_waits_for_next_completed_bar(self):
        opening = {"date": "2026-01-06T09:15:00+05:30", "open": 26000,
                   "high": 26020, "low": 25980, "close": 26010}
        breakout = {"date": "2026-01-06T09:20:00+05:30", "open": 26010,
                    "high": 26040, "low": 26005, "close": 26030}
        self.assertIsNone(signal([opening], "first5")["side"])
        self.assertEqual(signal([opening, breakout], "first5")["side"], "CE")


if __name__ == "__main__":
    unittest.main()
