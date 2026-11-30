import unittest

from oscar.fno_signals import signal


class StrategyFilterTests(unittest.TestCase):
    def test_unknown_strategy_is_rejected(self):
        with self.assertRaises(ValueError):
            signal([], "unknown")

    def test_indicator_filters_fail_closed_on_short_history(self):
        for name in ("macd_adx", "squeeze"):
            self.assertIsNone(signal([], name)["side"])


if __name__ == "__main__":
    unittest.main()
