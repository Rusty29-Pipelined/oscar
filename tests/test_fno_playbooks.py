import unittest
import numpy as np
import pandas as pd
from oscar.fno_playbooks import features, option_features, summary, supertrend

class PlaybookTests(unittest.TestCase):
    def frame(self,n=100):
        idx=pd.date_range('2026-01-05 09:15',periods=n,freq='min',tz='Asia/Kolkata')
        c=np.arange(n,dtype=float)+26000
        return pd.DataFrame({'open':c,'high':c+2,'low':c-2,'close':c+1,'volume':100,'open_interest':100},index=idx)

    def test_indicators_do_not_change_with_future_bars(self):
        f=self.frame()
        short=features(f.iloc[:75],5)
        full=features(f,5)
        pd.testing.assert_frame_equal(short,full.loc[short.index])
        a=option_features(f.iloc[:75]);b=option_features(f)
        pd.testing.assert_frame_equal(a,b.loc[a.index])

    def test_supertrend_prefix_is_stable(self):
        f=features(self.frame(),5)
        a,d=supertrend(f.iloc[:15]);b,e=supertrend(f)
        np.testing.assert_allclose(a,b[:15],equal_nan=True)
        np.testing.assert_array_equal(d,e[:15])

    def test_win_rate_does_not_hide_negative_expectancy(self):
        result=summary([{'pnl_rupees':1}]*8+[{'pnl_rupees':-10}]*2)
        self.assertEqual(result['win_rate_pct'],80)
        self.assertEqual(result['net_pnl_rupees'],-12)
        self.assertLess(result['profit_factor'],1)
