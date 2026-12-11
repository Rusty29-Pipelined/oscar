import json,tempfile,unittest
from datetime import datetime,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from oscar.models import Candle
from oscar.equity_scans import completed,scan_all,assess,backtest,FAMILIES
from oscar.scan_store import save_scan


def candles(n=100):
    out=[]
    for i in range(n):
        c=100+i*.12
        out.append(Candle('X',(datetime(2025,1,1)+timedelta(days=i)).date().isoformat(),'1d',c-.1,c+.2,c-.6,c,2e7))
    last=out[-1];c=last.close+2.3
    out[-1]=Candle('X',last.timestamp,'1d',last.open,c+.1,last.low,c,4e7)
    return out

class EquityScanTests(unittest.TestCase):
    def test_all_families_explain_short_history(self):
        hits,audits=scan_all('X',[])
        self.assertFalse(hits);self.assertEqual(len(audits),3)
        self.assertTrue(all('History' in a['reason'] for a in audits))

    def test_partial_daily_candle_is_excluded(self):
        cs=candles();last=datetime.fromisoformat(cs[-1].timestamp).replace(tzinfo=ZoneInfo('Asia/Kolkata'))
        self.assertEqual(len(completed(cs,last.replace(hour=12))),len(cs)-1)
        self.assertEqual(len(completed(cs,last.replace(hour=16))),len(cs))

    def test_momentum_and_short_breakout_can_pass_without_200dma(self):
        cs=candles()
        for family in ('Momentum','Early breakout'):
            h,a=assess('X',cs,family)
            self.assertEqual(a['status'],'SELECTED',a['reason'])
            self.assertLess(h['stop_loss'],h['entry'])
        _,a=assess('X',cs,'Breakout retest')
        self.assertEqual(a['status'],'REJECTED')

    def test_stale_and_invalid_data_never_select(self):
        cs=candles();h,a=scan_all('X',cs,'2099-01-01')
        self.assertFalse(h);self.assertTrue(all('Stale' in x['reason'] for x in a))
        cs[-1].volume=float('nan')
        h,a=scan_all('X',cs)
        self.assertFalse(h);self.assertTrue(all(x['status']=='REJECTED' for x in a))

    def test_backtest_enters_after_signal_and_keeps_closed_prefix(self):
        cs=candles(160)
        # Several separate momentum bursts followed by enough bars to settle exits.
        for i in (80,110):
            b=cs[i];cs[i]=Candle('X',b.timestamp,'1d',b.open,b.close+2.4,b.low,b.close+2.3,4e7)
        early=backtest('X',cs[:140],'Momentum')
        full=backtest('X',cs,'Momentum')
        self.assertTrue(early)
        self.assertTrue(all(t['entry_date']>t['signal_date'] for t in full))
        self.assertTrue(all(t['days_held']<=20 for t in full))
        self.assertEqual(early,[t for t in full if t['exit_date']<=cs[139].timestamp])

    def test_snapshot_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            p=save_scan({'rows':[],'audit':[{'symbol':'X','reason':'Volume too low'}]},d)
            self.assertEqual(json.loads(Path(p).read_text())['audit'][0]['symbol'],'X')
