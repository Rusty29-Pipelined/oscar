import tempfile
import unittest
from datetime import datetime,date,timedelta
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from oscar.fno import IST
from oscar.fno_daily import daily_plan,save_once,saved_plan,signals,STRATEGIES

class DailyPlanTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,1,10,30,tzinfo=IST)
        self.contract={'symbol':'NIFTYTESTCE','side':'CE','expiry':date(2026,12,8),
                       'strike':26000,'lot_size':65,'quote':{
                       'exchange_timestamp':'2026-12-01 10:29:45','volume':20000,'oi':1000,
                       'depth':{'buy':[{'price':99.5}],'sell':[{'price':100}]}}}
        self.context={'time':'2026-12-01T10:25:00+05:30','close':26000}

    def test_priority_and_one_lot_cost_budget(self):
        with patch('oscar.fno_daily.signals',return_value=({'momentum_a':'CE','momentum_b':'CE'},self.context)):
            p=daily_plan([], [self.contract],26000,self.now,20000,1500)
            self.assertEqual(p['strategy_id'],'momentum_a')
            self.assertEqual(p['quantity'],65)
            self.assertLessEqual(p['estimated_loss_with_costs'],1500)
            self.assertEqual(p['premium_stop'],85)
            self.assertEqual(p['premium_target'],115)
            p=daily_plan([], [self.contract],26000,self.now,20000,1000)
            self.assertEqual(p['strategy_id'],'momentum_b')
            self.assertLessEqual(p['estimated_loss_with_costs'],1000)

    def test_stale_quote_cash_and_expiry_fail_closed(self):
        with patch('oscar.fno_daily.signals',return_value=({'momentum_a':'CE'},self.context)):
            self.assertEqual(daily_plan([], [self.contract],26000,self.now,1000,1500)['status'],'NO TRADE')
            self.contract['quote']['exchange_timestamp']='2026-12-01 10:20:00'
            self.assertEqual(daily_plan([], [self.contract],26000,self.now)['status'],'NO TRADE')
            self.contract['quote']['exchange_timestamp']='2026-12-01 10:29:45'
            self.contract['expiry']=self.now.date()
            self.assertEqual(daily_plan([], [self.contract],26000,self.now)['status'],'NO TRADE')

    def test_no_signal_is_not_forced_trade(self):
        with patch('oscar.fno_daily.signals',return_value=({},self.context)):
            self.assertEqual(daily_plan([], [self.contract],26000,self.now)['status'],'NO TRADE')

    def test_saved_day_is_atomic_and_survives_new_connection(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'journal.sqlite3'
            saved_plan('2026-12-01',path)
            plans=[{'status':'PLAN','contract':str(i)} for i in range(8)]
            with ThreadPoolExecutor(max_workers=4) as pool:
                results=list(pool.map(lambda p:save_once(p,'2026-12-01',path),plans))
            self.assertEqual(len({x['contract'] for x in results}),1)
            self.assertEqual(saved_plan('2026-12-01',path),results[0])
            self.assertIsNone(saved_plan('2026-12-02',path))
            save_once({'status':'NO TRADE'},'2026-12-02',path)
            self.assertIsNone(saved_plan('2026-12-02',path))

    def test_completed_signal_input_rejects_yesterday(self):
        bars=[{'date':(self.now-timedelta(days=1,minutes=5*i)).isoformat(),
               'open':26000,'high':26010,'low':25990,'close':26000} for i in range(60)]
        found,reason=signals(bars,self.now)
        self.assertFalse(found)
        self.assertIn('stale',reason)
