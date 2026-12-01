"""Conditional next-candle watch levels. No prediction or broker order."""
from datetime import datetime,timedelta,time
import io
import math
import struct
import wave
import pandas as pd
import talib
from .fno import IST
from .fno_playbooks import features
from .fno_daily import quote_plan


def scan_slot(now):
    """One automatic request per completed five-minute candle, after a 10s buffer."""
    now=now.astimezone(IST)
    if now.weekday()>4 or not time(9,30)<=now.time()<=time(14,30): return None
    settled=now-timedelta(seconds=10)
    return settled.replace(minute=settled.minute//5*5,second=0,microsecond=0).isoformat()


def next_ema_cross(fast,slow):
    alpha9,alpha21=2/10,2/22
    return ((1-alpha21)*slow-(1-alpha9)*fast)/(alpha9-alpha21)


def watch_setup(candles,contracts,spot,now=None,capital=20000,risk_limit=1500):
    now=now or datetime.now(IST)
    if not scan_slot(now) or len(candles)<60: return None
    raw=pd.DataFrame(candles)
    raw.index=pd.to_datetime(raw.pop('date'),utc=True).dt.tz_convert(IST)
    raw=raw.sort_index();raw=raw[raw.index+pd.Timedelta(minutes=5)<=now]
    if raw.empty or raw.index[-1].date()!=now.date(): return None
    end=raw.index[-1]+pd.Timedelta(minutes=5)
    if not timedelta(0)<=now-end.to_pydatetime()<=timedelta(minutes=5): return None
    f=features(raw,5);closes=f.close.to_numpy(float)
    fast=talib.EMA(closes,timeperiod=9)[-1];slow=talib.EMA(closes,timeperiod=21)[-1]
    if not math.isfinite(fast+slow) or fast==slow: return None
    # Next bar's EMA9 == EMA21. Both EMAs depend on that SAME next close.
    trigger=next_ema_cross(fast,slow)
    side='CE' if fast<=slow else 'PE'
    context={'time':raw.index[-1].isoformat(),'close':float(f.close.iloc[-1])}
    preview=quote_plan({'ema9_21':side},context,contracts,spot,now,capital,risk_limit)
    if preview['status']!='PLAN': return None
    lot=preview['lot_size'];budget=min(risk_limit,1000);sl=.15
    coefficient=sl+.005*(1-sl)+.002*(1+(1-sl)*.995)
    maximum=min((budget-40)/(coefficient*lot),(capital-50)/lot)
    preview.update(status='WATCH',index_trigger=round(float(trigger),2),
                   trigger_direction='above' if side=='CE' else 'below',
                   trigger_valid_until=(end+pd.Timedelta(minutes=5)).isoformat(),
                   max_option_premium=round(maximum-.01,2),
                   condition='Next completed five-minute NIFTY close must cross the EMA level; then recheck the option quote and risk. An intrabar touch does not qualify.')
    return preview


def alert_wav():
    buffer=io.BytesIO();rate=16000
    # Three distinct chimes, with short fades to avoid clicks. Peak stays
    # below full scale; actual listening volume follows the user's device.
    frames=[]
    for frequency in (880,1100,1320):
        length=int(rate*.45)
        for i in range(length):
            envelope=min(1.,i/(rate*.015),(length-1-i)/(rate*.06))
            frames.append(struct.pack('<h',int(15000*envelope*math.sin(2*math.pi*frequency*i/rate))))
        frames.extend([b'\x00\x00']*int(rate*.12))
    with wave.open(buffer,'wb') as sound:
        sound.setnchannels(1);sound.setsampwidth(2);sound.setframerate(rate)
        sound.writeframes(b''.join(frames))
    return buffer.getvalue()
