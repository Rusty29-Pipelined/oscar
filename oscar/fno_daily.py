"""Saved option-buying research strategies and one daily setup. No orders."""
from datetime import datetime, time, timedelta
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3

import pandas as pd
import talib

from .fno import IST, _fresh_quote, _number
from .fno_playbooks import features

STRATEGIES = (
    {'id':'momentum_a','name':'DD-style momentum A','stop':.15,'target':.15,'risk':1500,
     'win_rate':71.43,'trades':21,'net':8094.24,'drawdown':3139.06,'july':-1231.67},
    {'id':'momentum_b','name':'DD-style momentum B','stop':.10,'target':.10,'risk':1000,
     'win_rate':71.43,'trades':21,'net':4567.23,'drawdown':1461.42,'july':-857.06},
    {'id':'ema9_21','name':'EMA 9/21 crossover','stop':.15,'target':.30,'risk':1000,
     'win_rate':44.0,'trades':25,'net':5184.03,'drawdown':3767.57,'july':-966.51},
)


def db_path():
    return Path(os.environ.get('OSCAR_FNO_JOURNAL', '.oscar-data/fno-daily.sqlite3'))


@contextmanager
def connection(path=None):
    path=Path(path) if path else db_path()
    path.parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(path,timeout=10)
    try:
        with conn:
            conn.execute('CREATE TABLE IF NOT EXISTS daily_setup (day TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            yield conn
    finally:
        conn.close()


def saved_plan(day,path=None):
    with connection(path) as conn:
        row=conn.execute('SELECT payload FROM daily_setup WHERE day=?',(str(day),)).fetchone()
    return json.loads(row[0]) if row else None


def save_once(plan,day,path=None):
    """Atomic unique day prevents concurrent scans from allocating multiple setups."""
    if plan.get('status')!='PLAN':
        return plan
    with connection(path) as conn:
        conn.execute('INSERT OR IGNORE INTO daily_setup(day,payload) VALUES (?,?)',
                     (str(day),json.dumps(plan)))
        row=conn.execute('SELECT payload FROM daily_setup WHERE day=?',(str(day),)).fetchone()
    return json.loads(row[0])


def journal(path=None):
    with connection(path) as conn:
        rows=conn.execute('SELECT payload FROM daily_setup ORDER BY day DESC LIMIT 30').fetchall()
    return [json.loads(row[0]) for row in rows]


def signals(candles,now):
    if len(candles)<60:
        return {},'Need at least 60 completed five-minute candles'
    raw=pd.DataFrame(candles)
    raw.index=pd.to_datetime(raw.pop('date'),utc=True).dt.tz_convert(IST)
    raw=raw.sort_index()
    raw=raw[raw.index+pd.Timedelta(minutes=5)<=now]
    if raw.empty:
        return {},'No completed candles'
    stamp=raw.index[-1]
    if stamp.date()!=now.date() or not timedelta(0)<=now-(stamp.to_pydatetime()+timedelta(minutes=5))<=timedelta(minutes=5):
        return {},'Latest completed index candle is stale'
    f=features(raw,5)
    f['ema9']=talib.EMA(f.close.to_numpy(float),timeperiod=9)
    f['ema21']=talib.EMA(f.close.to_numpy(float),timeperiod=21)
    if len(f)<2:
        return {},'Need indicator history'
    a,b=f.iloc[-2],f.iloc[-1]
    found={}
    if b.direction==1 and b.rsi>70 and b.close>b.r1 and b.close>b.bbupper:
        found['momentum_a']=found['momentum_b']='CE'
    elif b.direction==-1 and b.rsi<30 and b.close<b.s1 and b.close<b.bblower:
        found['momentum_a']=found['momentum_b']='PE'
    if a.ema9<=a.ema21 and b.ema9>b.ema21:
        found['ema9_21']='CE'
    elif a.ema9>=a.ema21 and b.ema9<b.ema21:
        found['ema9_21']='PE'
    return found,{'time':stamp.isoformat(),'close':float(b.close),'rsi':round(float(b.rsi),2)}


def daily_plan(candles,contracts,spot,now=None,capital=20000,risk_limit=1500):
    now=now or datetime.now(IST)
    if now.tzinfo is None: now=now.replace(tzinfo=IST)
    if now.weekday()>4 or not time(9,30)<=now.time()<=time(14,30):
        return {'status':'NO TRADE','reason':'Scan on a trading day from 09:30 to 14:30 IST'}
    if capital<1000 or risk_limit not in (1000,1500,2000):
        return {'status':'NO TRADE','reason':'Choose valid capital and ₹1,000 / ₹1,500 / ₹2,000 loss limit'}
    found,context=signals(candles,now)
    if not isinstance(context,dict):
        return {'status':'NO TRADE','reason':context}
    if spot<=0 or abs(spot-context['close'])/spot>.002:
        return {'status':'NO TRADE','reason':'NIFTY moved more than 0.2% from the signal; wait for a fresh candle'}
    if not found:
        return {'status':'NO TRADE','reason':'No saved strategy qualifies on the latest completed candle'}
    return quote_plan(found,context,contracts,spot,now,capital,risk_limit)


def quote_plan(found,context,contracts,spot,now,capital,risk_limit):
    expiry=sorted({c['expiry'] for c in contracts if 0<(c['expiry']-now.date()).days<=8})
    if not expiry:
        return {'status':'NO TRADE','reason':'No eligible non-expiry-day weekly option'}
    for strategy in STRATEGIES:
        side=found.get(strategy['id'])
        if not side: continue
        budget=min(risk_limit,strategy['risk'])
        candidates=[c for c in contracts if c['side']==side and c['expiry']==expiry[0] and abs(c['strike']-spot)<=200]
        candidates.sort(key=lambda c:abs(c['strike']-spot))
        for c in candidates:
            if not _fresh_quote(c,now,max_age_seconds=60): continue
            q=c.get('quote') or {};depth=q.get('depth') or {}
            buys,sells=depth.get('buy') or [],depth.get('sell') or []
            if not buys or not sells: continue
            bid,ask=_number(buys[0].get('price')),_number(sells[0].get('price'))
            if bid<=0 or ask<bid or ask<=0: continue
            spread=100*(ask-bid)/((ask+bid)/2)
            if spread>2 or _number(q.get('volume'))<10000 or _number(q.get('oi'))<=0: continue
            lot=int(c['lot_size'])
            stop=round(ask*(1-strategy['stop']),2);target=round(ask*(1+strategy['target']),2)
            loss=(ask-stop*.995)*lot+40+.002*(ask+stop*.995)*lot
            cash=ask*lot+50
            if loss>budget or cash>capital: continue
            return {'status':'PLAN','strategy_id':strategy['id'],'strategy':strategy['name'],
                'day':now.date().isoformat(),'checked_at':now.isoformat(),'signal_time':context['time'],
                'direction':side,'contract':c['symbol'],'expiry':str(c['expiry']),'strike':c['strike'],
                'lot_size':lot,'lots':1,'quantity':lot,'entry_limit':ask,'premium_stop':stop,'premium_target':target,
                'estimated_loss_with_costs':round(loss,2),'risk_cap':budget,'capital_required_with_buffer':round(cash,2),
                'estimated_target_net':round((target*.995-ask)*lot-40-.002*(ask+target*.995)*lot,2),
                'spread_pct':round(spread,2),'exit_by':'15:15 IST today','valid_until':(now+timedelta(minutes=1)).isoformat(),
                'execution':'Manual review in Kite; no order placed','research_status':'Experimental; not live validated',
                'selection':'Priority: momentum A, momentum B, EMA; not a validated combined backtest'}
    return {'status':'NO TRADE','reason':'Signals found, but no fresh liquid one-lot option fits the saved strategy risk cap, spread and available capital'}
