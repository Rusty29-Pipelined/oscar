import unittest
from datetime import datetime,timedelta
from oscar.fno import IST
from oscar.fno_watch import scan_slot,next_ema_cross,watch_setup,alert_wav

class WatchTests(unittest.TestCase):
    def test_same_candle_does_not_request_new_scan(self):
        a=datetime(2026,12,1,10,0,15,tzinfo=IST)
        self.assertEqual(scan_slot(a),scan_slot(a+timedelta(minutes=4)))
        self.assertNotEqual(scan_slot(a),scan_slot(a+timedelta(minutes=5)))
        self.assertIsNone(scan_slot(a.replace(hour=15)))
        self.assertIsNone(scan_slot(a.replace(day=5)))

    def test_next_close_cross_solves_both_emas_together(self):
        for fast,slow in ((26000,26010),(26010,26000)):
            p=next_ema_cross(fast,slow)
            self.assertAlmostEqual(.2*p+.8*fast,(2/22)*p+(20/22)*slow)
            self.assertGreater(.2*(p+1)+.8*fast,(2/22)*(p+1)+(20/22)*slow)

    def test_missing_history_is_not_a_watch_order(self):
        self.assertIsNone(watch_setup([],[],26000,datetime(2026,12,1,10,tzinfo=IST)))
        self.assertTrue(alert_wav().startswith(b'RIFF'))
