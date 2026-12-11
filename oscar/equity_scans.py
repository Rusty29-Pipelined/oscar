"""Causal daily momentum/early-breakout scans with explicit gate diagnostics."""
from datetime import datetime,time
from zoneinfo import ZoneInfo
import math
from . import retest

FAMILIES=('Breakout retest','Momentum','Early breakout')


def completed(candles,now=None):
    now=now or datetime.now(ZoneInfo('Asia/Kolkata'))
    cutoff=now.date().isoformat()
    return [c for c in candles if retest.day(c)<cutoff or retest.day(c)==cutoff and now.time()>=time(15,40)]


def problem(cs):
    if not cs: return 'No completed daily candles'
    days=[retest.day(c) for c in cs]
    if days!=sorted(set(days)): return 'Duplicate or unordered daily candles'
    for c in cs:
        vals=(c.open,c.high,c.low,c.close,c.volume)
        if not all(math.isfinite(v) for v in vals) or min(vals[:4])<=0 or c.volume<0:
            return 'Invalid OHLCV values'
        if c.low>min(c.open,c.close) or c.high<max(c.open,c.close) or c.high<c.low:
            return 'Inconsistent OHLC values'
    return retest.data_problem(cs[-300:])


def _gate(name,passed,detail):
    return {'gate':name,'passed':bool(passed),'detail':detail}


def explain(symbol,cs,family):
    minimum=251 if family=='Breakout retest' else 61
    gates=[_gate('History',len(cs)>=minimum,f'{len(cs)} completed sessions; need {minimum}')]
    issue=problem(cs)
    gates.append(_gate('Data quality',not issue,issue or 'OHLCV and corporate-action gap checks passed'))
    if issue or len(cs)<minimum: return gates
    b=cs[-1];close=b.close
    average=lambda data:sum(data)/len(data)
    s20=average([c.close for c in cs[-20:]])
    s50=average([c.close for c in cs[-50:]])
    atv=average([c.close*c.volume for c in cs[-50:]])
    vol=average([c.volume for c in cs[-21:-1]])
    ratio=b.volume/vol if vol else 0
    gates += [_gate('Price',close>=50,f'₹{close:.2f}; minimum ₹50'),
              _gate('Liquidity',atv>=1e8,f'50-session average turnover ₹{atv/1e7:.2f} crore; minimum ₹10 crore'),
              _gate('Active trading',all(c.volume>0 for c in cs[-50:]),'Require positive volume in all last 50 sessions')]
    if family=='Breakout retest':
        s=retest._Series(cs,{})
        eligible=[(i,s.breakout(i)) for i in range(max(250,len(cs)-11),len(cs))]
        eligible=[(i,r) for i,r in eligible if r]
        gates.append(_gate('Recent qualifying breakout',bool(eligible),'59-session high, rising 200-DMA and ≥1.5× volume within last 11 sessions'))
        if not eligible:
            old=average([c.close for c in cs[-221:-21]])
            current=average([c.close for c in cs[-200:]])
            level=max(c.high for c in cs[-60:-1])
            gates += [_gate('200-DMA trend',close>current>old,f'Close {close:.2f}, 200-DMA {current:.2f}, 21 sessions earlier {old:.2f}'),
                      _gate('59-session breakout today',close>level,f'Close {close:.2f}; prior high {level:.2f}'),
                      _gate('Breakout volume today',ratio>=1.5,f'{ratio:.2f}× prior 20-session volume; need 1.50×')]
        else:
            i,r=eligible[-1];rs=[k for k in range(i+1,len(cs)) if s.retest(k,r)]
            gates.append(_gate('Fresh retest',bool(rs) and rs[0]==len(cs)-1,
                               'Retest occurred today' if rs and rs[0]==len(cs)-1 else 'Already triggered earlier' if rs else 'Breakout detected; waiting for a later retest'))
        return gates
    trend=close>s20>s50 if family=='Momentum' else close>s50 and s20>s50 and s50>average([c.close for c in cs[-60:-10]])
    gates.append(_gate('Trend',trend,f'Close {close:.2f}; SMA20 {s20:.2f}; SMA50 {s50:.2f}'))
    stop=min(c.low for c in cs[-5:])*.995 if family=='Momentum' else min(c.low for c in cs[-10:])*.995
    risk=(close-stop)/close
    gates.append(_gate('Stop distance',.01<=risk<=.08,f'{risk*100:.2f}%; require 1–8%, using actual recent lows'))
    if family=='Momentum':
        roc=100*(close/cs[-11].close-1);gain=100*(close/cs[-2].close-1)
        position=(close-b.low)/(b.high-b.low) if b.high>b.low else 0
        gates += [_gate('10-session momentum',3<=roc<=20,f'{roc:.2f}%; require 3–20%'),
                  _gate('Daily strength',gain>=1,f'{gain:.2f}%; require ≥1%'),
                  _gate('Volume confirmation',ratio>=1.2,f'{ratio:.2f}×; require ≥1.20×'),
                  _gate('Strong close',position>=.65,f'Close at {position*100:.1f}% of daily range; require ≥65%')]
    else:
        level=max(c.high for c in cs[-21:-1])
        gates += [_gate('20-session breakout',close>level,f'Close {close:.2f}; prior high {level:.2f}'),
                  _gate('No chasing',close<=level*1.03,f'Close must be no more than 3% above {level:.2f}'),
                  _gate('Volume confirmation',ratio>=1.3,f'{ratio:.2f}×; require ≥1.30×')]
    return gates


def assess(symbol,cs,family):
    gates=explain(symbol,cs,family)
    status='REJECTED';hit=None
    if len(cs)>=251 and not problem(cs) and family=='Breakout retest':
        hit=retest.scan(symbol,cs,{})
        if not hit:
            hit=retest.ready(symbol,cs)
            if hit: hit.update(action='WATCH',condition='Close above buy_above on 1.5× volume, then await retest')
        if hit: status='SELECTED' if hit['action'].startswith('BUY') else 'WATCH'
    elif all(g['passed'] for g in gates):
        close=cs[-1].close;n=5 if family=='Momentum' else 10
        stop=min(c.low for c in cs[-n:])*.995;risk=close-stop
        hit={'symbol':symbol,'action':'BUY at next open','last_close':round(close,2),
             **retest.levels(close,stop,[close+risk*m for m in (1.5,2.5,3.5)])}
        status='SELECTED'
    elif family=='Early breakout' and len(cs)>=61 and not problem(cs):
        # A watch condition is NOT a buy signal or included in executed backtests.
        failing={g['gate'] for g in gates if not g['passed']}
        level=max(c.high for c in cs[-21:-1])
        if failing<={'20-session breakout','Volume confirmation'} and level*.98<=cs[-1].close<=level:
            status='WATCH'
            hit={'symbol':symbol,'action':'WATCH','last_close':round(cs[-1].close,2),
                 'buy_above':round(level*1.001,2),'condition':'Daily close above trigger with ≥1.30× volume; recheck stop and trend, enter next open only'}
    failures=[f"{g['gate']}: {g['detail']}" for g in gates if not g['passed']]
    audit={'symbol':symbol,'strategy':family,'status':status,'as_of':retest.day(cs[-1]) if cs else '',
           'reason':'; '.join(failures) if failures else 'All entry filters passed',
           'passed_checks':'; '.join(f"{g['gate']}: {g['detail']}" for g in gates if g['passed']),
           'checks':gates}
    if hit: hit.update(strategy=family,signal_date=retest.day(cs[-1]),selection_reason=audit['reason'])
    return hit,audit


def scan_all(symbol,cs,as_of=None):
    pairs=[assess(symbol,cs,f) for f in FAMILIES]
    if as_of and (not cs or retest.day(cs[-1])!=as_of):
        for h,a in pairs:
            a['status']='REJECTED'
            a['reason']=f'Stale data: last candle {a["as_of"] or "missing"}; expected {as_of}'
            a['checks'].append(_gate('Data freshness',False,a['reason']))
        return [],[a for h,a in pairs]
    return [h for h,a in pairs if h],[a for h,a in pairs]


def backtest(symbol,cs,family):
    """Next-open entries, actual stop, three exits and 20-session maximum hold."""
    if family=='Breakout retest': return retest.backtest(symbol,cs,{})
    trades=[];i=60
    while i<len(cs)-1:
        if problem(cs[max(0,i-299):i+1]): i+=1;continue
        gates=explain(symbol,cs[:i+1],family)
        if not all(g['passed'] for g in gates): i+=1;continue
        entry=cs[i+1].open;stop=min(c.low for c in cs[i-(4 if family=='Momentum' else 9):i+1])*.995
        risk=entry-stop
        if not entry>stop or entry>cs[i].close*1.03 or not .01<=risk/entry<=.10:
            i+=1;continue
        targets=[entry+risk*m for m in (1.5,2.5,3.5)]
        hit=0;legs=[];active_stop=stop;end=min(i+20,len(cs)-1);reason='time limit';closed=False
        for j in range(i+1,end+1):
            b=cs[j]
            if b.low<=active_stop:
                legs.append(((3-hit)/3,min(b.open,active_stop)));reason='stop loss' if not hit else 'breakeven';closed=True;break
            while hit<3 and b.high>=targets[hit]:
                legs.append((1/3,targets[hit]));hit+=1;active_stop=max(active_stop,entry)
                if hit<3 and b.low<=active_stop:
                    # OHLC cannot establish whether a retrace followed T1.
                    # Resolve this ambiguity against the strategy.
                    legs.append(((3-hit)/3,active_stop));reason='breakeven intrabar ambiguity';closed=True;break
            if closed: break
            if hit==3: reason='T-3';closed=True;break
        if not closed:
            if i+20>=len(cs): break  # unresolved last-sample trade is not fabricated as closed
            legs.append(((3-hit)/3,cs[end].close));j=end
        net=sum(w*(price*.998-entry*1.002) for w,price in legs)
        trades.append({'symbol':symbol,'strategy':family,'signal_date':retest.day(cs[i]),'entry_date':retest.day(cs[i+1]),
                       'exit_date':retest.day(cs[j]),'exit_reason':reason,'targets_hit':hit,'days_held':j-i,
                       'return_pct':round(net/entry*100,2),**retest.levels(entry,stop,targets)})
        i=j+1
    return trades
