"""Prespecified YouTube-inspired long-option research; never places orders.

Rules are adaptations, not exact replications of discretionary videos.
Run: python -m oscar.fno_playbooks --spot FILE --options DIR --out DIR
"""
import argparse
import json
import math
from pathlib import Path
import numpy as np
import pandas as pd
import talib


def supertrend(frame, period=10, multiplier=3):
    h, l, c = (frame[k].to_numpy(float) for k in ('high', 'low', 'close'))
    atr = talib.ATR(h, l, c, timeperiod=period)
    upper, lower = (h+l)/2+multiplier*atr, (h+l)/2-multiplier*atr
    direction = np.ones(len(c), dtype=int)
    line = np.full(len(c), np.nan)
    for i in range(period, len(c)):
        if i > period:
            if c[i-1] <= upper[i-1]:
                upper[i] = min(upper[i], upper[i-1])
            if c[i-1] >= lower[i-1]:
                lower[i] = max(lower[i], lower[i-1])
            direction[i] = direction[i-1]
            if direction[i-1] == -1 and c[i] > upper[i-1]:
                direction[i] = 1
            elif direction[i-1] == 1 and c[i] < lower[i-1]:
                direction[i] = -1
        line[i] = lower[i] if direction[i] == 1 else upper[i]
    return line, direction


def features(spot, minutes):
    f = spot.resample(f'{minutes}min', origin='start_day', offset='15min').agg(
        {'open':'first','high':'max','low':'min','close':'last'}).dropna()
    f = f[(f.index.time >= pd.Timestamp('09:15').time()) &
          (f.index.time < pd.Timestamp('15:30').time())].copy()
    f['end'] = f.index + pd.Timedelta(minutes=minutes)
    c = f.close.to_numpy(float)
    f['ema5'] = talib.EMA(c, timeperiod=5)
    f['ema50'] = talib.EMA(c, timeperiod=50)
    f['rsi'] = talib.RSI(c, timeperiod=14)
    f['bbupper'], _, f['bblower'] = talib.BBANDS(c, timeperiod=20)
    f['st'], f['direction'] = supertrend(f)
    daily = spot.groupby(spot.index.date).agg({'high':'max','low':'min','close':'last'})
    prior = daily.shift(1)
    piv = (prior.high + prior.low + prior.close) / 3
    f['r1'] = [2*piv.get(d, np.nan)-prior.low.get(d, np.nan) for d in f.index.date]
    f['s1'] = [2*piv.get(d, np.nan)-prior.high.get(d, np.nan) for d in f.index.date]
    return f


def option_features(frame):
    f = frame.sort_index().copy()
    typical = (f.high + f.low + f.close) / 3
    vol = f.volume.cumsum()
    f['vwap'] = (typical*f.volume).cumsum() / vol.replace(0, np.nan)
    variance = (typical.pow(2)*f.volume).cumsum()/vol.replace(0,np.nan)-f.vwap.pow(2)
    f['vwap_upper'] = f.vwap + np.sqrt(variance.clip(lower=0))
    f['rsi'] = talib.RSI(f.close.to_numpy(float), timeperiod=14)
    f['cum_volume'] = vol
    return f


def summary(trades, capital=20000):
    pnl = np.array([t['pnl_rupees'] for t in trades])
    equity = np.r_[0, np.cumsum(pnl)]
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    n = len(pnl)
    # Wilson 95% interval shows uncertainty for small trade counts.
    p = len(wins)/n if n else 0
    z = 1.96
    denominator = 1+z*z/n if n else 1
    center = (p+z*z/(2*n))/denominator if n else 0
    spread = z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/denominator if n else 0
    return {'trades': n, 'win_rate_pct': round(100*p,2) if n else None,
            'win_rate_95pct_interval': [round(100*(center-spread),1),round(100*(center+spread),1)] if n else None,
            'net_pnl_rupees': round(float(pnl.sum()),2),
            'return_on_initial_capital_pct': round(float(pnl.sum())/capital*100,2),
            'profit_factor': round(float(wins.sum()/abs(losses.sum())),3) if len(losses) else None,
            'max_drawdown_rupees': round(float((equity-np.maximum.accumulate(equity)).min()),2)}


def run(spot_path, option_dir, out, fixed_one_lot=False, capital=20000, risk_rupees=1500):
    spot = pd.read_parquet(spot_path).set_index('timestamp').sort_index()
    spot = spot[(spot.index >= '2025-12-01') & (spot.index < '2026-06-10')]
    spot = spot.between_time('09:15','15:29')
    five, fifteen = features(spot,5), features(spot,15)
    raw = pd.concat([pd.read_parquet(p) for p in sorted(Path(option_dir).glob('*.parquet'))],ignore_index=True)
    raw = raw[(raw.timestamp >= '2026-01-01') & (raw.timestamp < '2026-06-10')].copy()
    raw['expiry'] = pd.to_datetime(raw.expiry).dt.date
    raw['day'] = raw.timestamp.dt.date
    all_trades = []
    balances = {name: capital for name in ('ema5_alert', 'dd_confirmation', 'vwap_rsi')}
    counts = {name: {'signals':0,'missing_or_illiquid':0,'risk_rejected':0} for name in ('ema5_alert','dd_confirmation','vwap_rsi')}
    for day, chain in raw.groupby('day',sort=True):
        expiry = sorted(e for e in chain.expiry.unique() if e > day)
        if not expiry or (expiry[0]-day).days > 8:
            continue
        chain = chain[chain.expiry == expiry[0]]
        contracts = {(right,float(strike)): option_features(g.set_index('timestamp'))
                     for (right,strike),g in chain.groupby(['option_type','strike'])}
        d5, d15 = five[five.index.date==day], fifteen[fifteen.index.date==day]
        for name in counts:
            signals = []
            if name == 'ema5_alert':
                # Put: 5m alert fully above EMA; call: 15m alert fully below EMA.
                for bars, right in ((d5,'PE'),(d15,'CE')):
                    for j in range(1,len(bars)):
                        a,b=bars.iloc[j-1],bars.iloc[j]
                        valid=(a.low>a.ema5 and b.close<a.low) if right=='PE' else (a.high<a.ema5 and b.close>a.high)
                        if valid:
                            stop=float(a.high if right=='PE' else a.low)
                            risk=(float(b.close)-stop)*(1 if right=='CE' else -1)
                            if risk>0:
                                signals.append((b.end,right,float(b.close),stop,risk))
            elif name == 'dd_confirmation':
                for _,b in d5.iterrows():
                    if b.direction==1 and b.rsi>70 and b.close>b.r1 and b.close>b.bbupper:
                        signals.append((b.end,'CE',float(b.close),float(b.st),float(b.close-b.st)))
                    elif b.direction==-1 and b.rsi<30 and b.close<b.s1 and b.close<b.bblower:
                        signals.append((b.end,'PE',float(b.close),float(b.st),float(b.st-b.close)))
            else:
                # Written YouTube rule: index trend/RSI then selected option VWAP+1 SD break.
                for _,b in d5.iterrows():
                    if b.rsi>60 and b.close>b.ema50:
                        signals.append((b.end,'CE',float(b.close),0,0))
                    elif b.rsi<40 and b.close<b.ema50:
                        signals.append((b.end,'PE',float(b.close),0,0))
            # One entry per day per strategy, no waiting for a more favourable later result.
            for when,right,index_entry,index_stop,index_risk in sorted(signals,key=lambda x:x[0]):
                if not (pd.Timestamp('09:30').time() <= when.time() <= pd.Timestamp('14:30').time()):
                    continue
                counts[name]['signals']+=1
                atm=round(index_entry/50)*50
                option=contracts.get((right,float(atm)))
                if option is None:
                    counts[name]['missing_or_illiquid']+=1
                    continue
                before=option[option.index<when]
                after=option[option.index>=when]
                if before.empty or after.empty or after.index[0]!=when or (when-before.index[-1]).total_seconds()>60:
                    counts[name]['missing_or_illiquid']+=1
                    continue
                last=before.iloc[-1]
                if last.cum_volume<10000 or last.open_interest<=0:
                    counts[name]['missing_or_illiquid']+=1
                    continue
                if name=='vwap_rsi':
                    if len(before)<21 or not (last.close>last.vwap_upper and last.rsi>60 and before.iloc[-2].close<=before.iloc[-2].vwap_upper):
                        continue
                entry=float(after.iloc[0].open)*1.005
                premium_stop=float(last.vwap) if name=='vwap_rsi' else entry*.7
                # Include adverse exit slippage and a cost allowance in risk sizing.
                risk_per_lot=(entry-premium_stop*.995)*65+100
                lots=min(math.floor(min(risk_rupees,balances[name])/risk_per_lot),math.floor(balances[name]/(entry*65))) if risk_per_lot>0 else 0
                if fixed_one_lot:
                    lots = int(risk_per_lot > 0 and entry*65 <= balances[name])
                if lots<1:
                    counts[name]['risk_rejected']+=1
                    break
                future=after.between_time('09:15','15:14')
                if future.empty:
                    break
                exit_price=float(future.iloc[-1].close); exit_time=future.index[-1]; reason='time'
                target=entry+2*(entry-premium_stop)
                for timestamp,row in future.iterrows():
                    if row.low<=premium_stop:
                        exit_price=min(premium_stop,float(row.open));exit_time=timestamp;reason='premium_stop';break
                    if name=='vwap_rsi' and row.high>=target:
                        exit_price=target;exit_time=timestamp;reason='target';break
                    # Index exits known only at minute close: fill NEXT option minute open.
                    upto=spot[spot.index<=timestamp]
                    if upto.empty:
                        continue
                    index=float(upto.iloc[-1].close)
                    direction=1 if right=='CE' else -1
                    exit_signal=False
                    if name=='ema5_alert':
                        move=direction*(index-index_entry)
                        exit_signal=move<=-index_risk or move>=3*index_risk
                    elif name=='dd_confirmation':
                        closed=d5[d5.end<=timestamp+pd.Timedelta(minutes=1)]
                        exit_signal=not closed.empty and int(closed.iloc[-1].direction)!=direction
                    if exit_signal:
                        nxt=future[future.index>timestamp]
                        if not nxt.empty:
                            exit_time=nxt.index[0];exit_price=float(nxt.iloc[0].open);reason='index_exit'
                        break
                sell=exit_price*.995
                # Extra 0.2% turnover allowance for unmodeled statutory costs, not exact tax calculation.
                charges=40*lots+.002*(entry+sell)*65*lots
                pnl=(sell-entry)*65*lots-charges
                balances[name] += pnl
                all_trades.append({'strategy':name,'day':str(day),'entry_time':str(when),'exit_time':str(exit_time),
                                   'expiry':str(expiry[0]),'side':right,'strike':atm,'lots':lots,
                                   'entry':round(entry,2),'premium_stop':round(premium_stop,2),'planned_risk_rupees':round(risk_per_lot*lots,2),'balance_after':round(balances[name],2),'exit':round(sell,2),'reason':reason,'pnl_rupees':round(pnl,2)})
                break
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(all_trades).to_csv(out/'playbook-trades.csv',index=False)
    report={'capital':capital,'risk_rupees':None if fixed_one_lot else risk_rupees,
            'sizing':'fixed one lot, risk cap bypassed for diagnostics' if fixed_one_lot else 'fixed rupee risk cap and evolving available cash',
            'slippage_each_side_pct':.5,
            'charges':'Rs40 round trip per lot plus 0.2% turnover allowance; approximate, not exact taxes',
            'counts':counts,'results':{}}
    for name in counts:
        report['results'][name]={label:summary([t for t in all_trades if t['strategy']==name and start<=t['day']<=end],capital)
             for label,start,end in [('janapr','2026-01-01','2026-04-30'),('mayjun','2026-05-01','2026-06-09')]}
    (out/'playbook-summary.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--spot',required=True);p.add_argument('--options',required=True);p.add_argument('--out',required=True)
    p.add_argument('--fixed-one-lot',action='store_true')
    p.add_argument('--capital',type=float,default=20000)
    p.add_argument('--risk-rupees',type=float,default=1500)
    a=p.parse_args();run(a.spot,a.options,a.out,a.fixed_one_lot,a.capital,a.risk_rupees)
