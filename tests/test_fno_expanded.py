import unittest
import pandas as pd
from oscar.fno_expanded import simulate_exit

class ConservativeFillTests(unittest.TestCase):
    def bars(self,opened,high,low,close):
        return pd.DataFrame({'open':[opened],'high':[high],'low':[low],'close':[close]},index=pd.date_range('2026-01-05 10:00',periods=1,tz='Asia/Kolkata'))

    def test_stop_wins_if_both_levels_cross(self):
        _,price,reason=simulate_exit(self.bars(100,130,80,110),100,.1,.2)
        self.assertEqual((price,reason),(90,'stop'))

    def test_stop_gap_is_not_filled_at_better_stop(self):
        _,price,reason=simulate_exit(self.bars(75,85,70,80),100,.1,.2)
        self.assertEqual((price,reason),(75,'stop'))

    def test_time_exit_uses_last_close(self):
        _,price,reason=simulate_exit(self.bars(100,105,95,102),100,.1,.2)
        self.assertEqual((price,reason),(102,'time'))
