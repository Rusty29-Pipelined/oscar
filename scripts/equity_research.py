"""Download a disclosed current-universe sample; audit/backtest without fitting rules."""
import argparse,ast,csv,hashlib,io,json,sys,urllib.parse,urllib.request,zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from oscar.models import Candle
from oscar import retest
from oscar.equity_scans import FAMILIES,scan_all,backtest
SCREENSHOT=['TMCV','BAJAJ-AUTO','M&M','BAJFINANCE','KOTAKBANK','BANKBARODA','HDFCLIFE','INDHOTEL','ASIANPAINT','BAJAJFINSV','HDFCBANK']


def download(symbol,cache):
    path=cache/(urllib.parse.quote(symbol,safe='')+'.json')
    if not path.exists():
        url='https://query1.finance.yahoo.com/v8/finance/chart/'+urllib.parse.quote(symbol+'.NS',safe='')+'?range=5y&interval=1d'
        req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
        with urllib.request.urlopen(req,timeout=45) as r:path.write_bytes(r.read())
    result=json.loads(path.read_text())['chart']['result'][0];q=result['indicators']['quote'][0]
    bars=[];dropped=0
    for i,t in enumerate(result['timestamp']):
        day=datetime.fromtimestamp(t,timezone.utc).date().isoformat()
        if day>'2026-12-11':continue
        vals=[q[k][i] for k in ('open','high','low','close','volume')]
        if any(v is None for v in vals):dropped+=1;continue
        bars.append(Candle(symbol,day,'1d',*map(float,vals)))
    return bars,{'symbol':symbol,'source':'Yahoo chart OHLCV; final 2026-12-11 candle replaced by NSE UDiFF EQ',
                 'raw_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'dropped_incomplete_rows':dropped}


def write_csv(path,rows):
    if not rows:return
    keys=list(dict.fromkeys(k for r in rows for k in r))
    with path.open('w',newline='') as h:
        w=csv.DictWriter(h,fieldnames=keys);w.writeheader();w.writerows(rows)


def main():
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True);p.add_argument('--bhav',required=True)
    args=p.parse_args();cache=Path(args.cache);cache.mkdir(parents=True,exist_ok=True);out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    tree=ast.parse(Path('streamlit_app.py').read_text());universe=[]
    for node in tree.body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='NIFTY_50' for t in node.targets): universe=ast.literal_eval(node.value).split(',')
    symbols=sorted(set(universe+SCREENSHOT))
    with zipfile.ZipFile(args.bhav) as z: bhav={r['TckrSymb']:r for r in csv.DictReader(io.StringIO(z.read(z.namelist()[0]).decode())) if r['SctySrs']=='EQ'}
    all_series={};manifest=[];failures=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures={s:pool.submit(download,s,cache) for s in symbols}
        for s,f in futures.items():
            try:
                cs,m=f.result();official=bhav.get(s)
                if official:
                    cs=[c for c in cs if retest.day(c)<'2026-12-11']
                    cs.append(Candle(s,'2026-12-11','1d',*[float(official[k]) for k in ('OpnPric','HghPric','LwPric','ClsPric','TtlTradgVol')]))
                m.update(first_date=retest.day(cs[0]),last_date=retest.day(cs[-1]),bars=len(cs));manifest.append(m);all_series[s]=cs
            except Exception as e:failures.append({'symbol':s,'error':str(e)})
    ledgers=[];audits=[];snapshot=[];earlier=[]
    for s,cs in all_series.items():
        hits,audit=scan_all(s,cs);snapshot.extend(hits);audits.extend(audit)
        for family in FAMILIES:
            ledgers.extend(dict(t,strategy=family) for t in backtest(s,cs,family))
        if s in SCREENSHOT:
            prior=[c for c in cs if retest.day(c)<'2026-12-11']
            for family in FAMILIES:
                dates=[];watch=[]
                for i in range(max(0,len(prior)-10),len(prior)):
                    from oscar.equity_scans import assess
                    h,a=assess(s,prior[:i+1],family)
                    if h:
                        (dates if h['action'].startswith('BUY') else watch).append(retest.day(prior[i]))
                _,last_a=__import__('oscar.equity_scans',fromlist=['assess']).assess(s,prior,family)
                official=bhav.get(s,{})
                earlier.append({'symbol':s,'strategy':family,'event_session':'2026-12-11',
                    'event_close':official.get('ClsPric'),'event_gain_pct':round((float(official['ClsPric'])/float(official['PrvsClsgPric'])-1)*100,2) if official else None,
                    'prior_10_sessions_buy_dates':'; '.join(dates),'prior_10_sessions_watch_dates':'; '.join(watch),
                    'dec10_status':last_a['status'],'dec10_reason':last_a['reason']})
    summaries=[]
    for family in FAMILIES:
        for label,start,end in [('development','2022-01-01','2024-12-31'),('later','2025-01-01','2026-12-11')]:
            # Boundary trades excluded so exits do not leak across periods.
            ts=[t for t in ledgers if t['strategy']==family and start<=t['signal_date']<=t['exit_date']<=end]
            summaries.append({'strategy':family,'period':label,'start':start,'end':end,**retest.summarize(ts)})
    write_csv(out/'trades.csv',ledgers);write_csv(out/'screen-snapshot.csv',snapshot)
    write_csv(out/'selection-audit.csv',[{k:v for k,v in a.items() if k!='checks'} for a in audits]);write_csv(out/'screenshot-earlier.csv',earlier)
    (out/'summary.json').write_text(json.dumps({'requested_symbols':len(symbols),'loaded_symbols':len(all_series),'failures':failures,'results':summaries},indent=2))
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps({'requested':len(symbols),'loaded':len(all_series),'failures':failures,'summary':summaries},indent=2))
if __name__=='__main__':main()
