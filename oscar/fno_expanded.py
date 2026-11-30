"""Exploratory long-option strategy matrix, all trials disclosed.
No broker API, credentials, or orders. Rules fixed before the run.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
import talib
from .fno_playbooks import features, summary

RULES = ('mean_reversion', 'rsi_recovery', 'ema9_21', 'orb15', 'orb30', 'dd_momentum')
EXITS = ((.10,.10),(.10,.20),(.15,.15),(.15,.30))


def signals(frame, rule):
    out=[]
    for day,g in frame.groupby(frame.index.date):
        for j in range(1,len(g)):
            b=g.iloc[j];a=g.iloc[j-1]
            if not pd.Timestamp('09:30').time() <= b.end.time() <= pd.Timestamp('14:30').time():
                continue
            side=None
            if rule=='mean_reversion':
                # AI-trader's raw RSI+BB branch: 2/3 conditions; no futures VWAP invented.
                if b.rsi<30 and b.close<=b.bblower*1.002: side='CE'
                elif b.rsi>70 and b.close>=b.bbupper*.998: side='PE'
            elif rule=='rsi_recovery':
                if a.rsi<30<=b.rsi: side='CE'
                elif a.rsi>70>=b.rsi: side='PE'
            elif rule=='ema9_21':
                if a.ema9<=a.ema21 and b.ema9>b.ema21: side='CE'
                elif a.ema9>=a.ema21 and b.ema9<b.ema21: side='PE'
            elif rule in ('orb15','orb30'):
                n=3 if rule=='orb15' else 6
                if j<n: continue
                upper=g.iloc[:n].high.max();lower=g.iloc[:n].low.min()
                if a.close<=upper<b.close: side='CE'
                elif a.close>=lower>b.close: side='PE'
            elif rule=='dd_momentum':
                if b.direction==1 and b.rsi>70 and b.close>b.r1 and b.close>b.bbupper: side='CE'
                elif b.direction==-1 and b.rsi<30 and b.close<b.s1 and b.close<b.bblower: side='PE'
            if side: out.append((b.end,side,float(b.close)))
    return out


def simulate_exit(bars, entry, stop_pct, target_pct):
    stop,target=entry*(1-stop_pct),entry*(1+target_pct)
    for stamp,row in bars.iterrows():
        if row.low<=stop:
            return stamp,min(stop,float(row.open)),'stop'
        if row.high>=target:
            return stamp,target,'target'
    return bars.index[-1],float(bars.iloc[-1].close),'time'


def run(spot_path,option_dir,out,start='2026-01-01',end='2026-06-09',frozen=False):
    after_end=(pd.Timestamp(end)+pd.Timedelta(days=1)).strftime('%Y-%m-%d')
    spot=pd.read_parquet(spot_path).set_index('timestamp').sort_index()
    spot=spot[(spot.index>='2025-12-01') & (spot.index<after_end)].between_time('09:15','15:29')
    f=features(spot,5)
    f['ema9']=talib.EMA(f.close.to_numpy(float),timeperiod=9)
    f['ema21']=talib.EMA(f.close.to_numpy(float),timeperiod=21)
    planned={r:signals(f,r) for r in RULES}
    keys=[(r,sl,tp,risk) for r in RULES for sl,tp in EXITS for risk in (1000,1500,2000)]
    if frozen:
        keys=[('dd_momentum',.15,.15,1500),('dd_momentum',.10,.10,1000),('ema9_21',.15,.30,1000)]
    balances={k:20000. for k in keys}; used={k:set() for k in keys}
    ledgers={k:[] for k in keys}; counts={k:{'signals':0,'missing_chain':0,'no_contract_fits':0} for k in keys}
    raw=pd.concat([pd.read_parquet(p) for p in sorted(Path(option_dir).glob('*.parquet'))],ignore_index=True)
    raw=raw[(raw.timestamp>=start) & (raw.timestamp<after_end)].copy()
    raw['expiry']=pd.to_datetime(raw.expiry).dt.date;raw['day']=raw.timestamp.dt.date
    for day,chain in raw.groupby('day',sort=True):
        expiries=sorted(e for e in chain.expiry.unique() if e>day and (e-day).days<=8)
        if not expiries: continue
        chain=chain[chain.expiry==expiries[0]]
        contracts={}
        for (side,strike),g in chain.groupby(['option_type','strike']):
            g=g.set_index('timestamp').sort_index().copy();g['cum_volume']=g.volume.cumsum()
            contracts[(side,float(strike))]=g
        for rule in RULES:
            today=[s for s in planned[rule] if s[0].date()==day]
            for when,side,spot_price in today:
                # Contract selection depends only on pre-entry observations and known strike.
                candidates=[]
                for (right,strike),g in contracts.items():
                    if right!=side or abs(strike-spot_price)>200: continue
                    before=g[g.index<when]
                    if before.empty or (when-before.index[-1]).total_seconds()>60: continue
                    b=before.iloc[-1]
                    if b.cum_volume<10000 or b.open_interest<=0 or b.close<=0: continue
                    # Nearest strike first, liquidity from completed minutes breaks ties.
                    candidates.append((abs(strike-spot_price),-float(b.cum_volume),strike,g,float(b.close)))
                candidates.sort(key=lambda x:x[:3])
                for key in [k for k in keys if k[0]==rule]:
                    if day in used[key]: continue
                    counts[key]['signals']+=1
                    _,sl,tp,budget=key
                    chosen=None
                    for _,_,strike,g,known_close in candidates:
                        estimated_entry=known_close*1.005
                        estimated_cost=(estimated_entry*sl+estimated_entry*(1-sl)*.005)*65+40+.002*(estimated_entry+estimated_entry*(1-sl)*.995)*65
                        # Pick one contract by prior price; never search future opens for better prices.
                        if estimated_entry*65+50<=balances[key] and estimated_cost<=budget:
                            chosen=(strike,g);break
                    if chosen is None:
                        counts[key]['no_contract_fits']+=1;continue
                    strike,g=chosen
                    future=g[(g.index>=when)&(g.index<when.normalize()+pd.Timedelta(hours=15,minutes=15))]
                    if future.empty or future.index[0]!=when:
                        counts[key]['missing_chain']+=1;continue
                    # Require continuous traded minutes through exit window, no gap interpolation.
                    entry=float(future.iloc[0].open)*1.005
                    risk=(entry*sl+entry*(1-sl)*.005)*65+40+.002*(entry+entry*(1-sl)*.995)*65
                    used[key].add(day)
                    if entry*65+50>balances[key] or risk>budget:
                        counts[key]['no_contract_fits']+=1;continue
                    exit_time,exit_raw,reason=simulate_exit(future,entry,sl,tp)
                    observed=future.loc[:exit_time]
                    if len(observed)>1 and observed.index.to_series().diff().dropna().max()>pd.Timedelta(minutes=1):
                        counts[key]['missing_chain']+=1;continue
                    sell=exit_raw*.995;charges=40+.002*(entry+sell)*65
                    pnl=(sell-entry)*65-charges;balances[key]+=pnl
                    ledgers[key].append({'day':str(day),'entry_time':str(when),'exit_time':str(exit_time),
                        'side':side,'strike':strike,'expiry':str(expiries[0]),'entry':round(entry,2),
                        'stop':round(entry*(1-sl),2),'target':round(entry*(1+tp),2),'exit':round(sell,2),
                        'planned_loss':round(risk,2),'reason':reason,'pnl_rupees':round(pnl,2),'balance':round(balances[key],2)})
    result=[];out=Path(out);out.mkdir(parents=True,exist_ok=True)
    for key,trades in ledgers.items():
        rule,sl,tp,budget=key;name=f'{rule}-sl{sl:.0%}-tp{tp:.0%}-risk{budget}'
        row={'name':name,'rule':rule,'stop_pct':sl*100,'target_pct':tp*100,'risk_rupees':budget,'counts':counts[key]}
        for label,period_start,period_end in [('early','2026-01-01','2026-04-30'),('later','2026-05-01','2026-06-09'),('all',start,end)]:
            row[label]=summary([t for t in trades if period_start<=t['day']<=period_end])
        result.append(row)
        if trades: pd.DataFrame(trades).to_csv(out/f'{name}.csv',index=False)
    (out/'matrix.json').write_text(json.dumps(result,indent=2))
    ranked=sorted([r for r in result if r['all']['trades']>=10],key=lambda x:(x['all']['win_rate_pct'],x['all']['net_pnl_rupees']),reverse=True)
    print(json.dumps({'trials':len(result),'profitable_total':sum(r['all']['net_pnl_rupees']>0 for r in result),
                      'top_win_rate_min10trades':ranked[:3],
                      'best_pnl':sorted(result,key=lambda r:r['all']['net_pnl_rupees'],reverse=True)[:3]},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--spot',required=True);p.add_argument('--options',required=True);p.add_argument('--out',required=True)
    p.add_argument('--start',default='2026-01-01');p.add_argument('--end',default='2026-06-09');p.add_argument('--frozen-finalists',action='store_true')
    a=p.parse_args();run(a.spot,a.options,a.out,a.start,a.end,a.frozen_finalists)
