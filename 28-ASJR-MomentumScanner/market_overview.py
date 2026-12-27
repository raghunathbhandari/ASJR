"""Previous US session and calendar seasonality from Yahoo daily bars.
Run --self-test without network or third-party packages. No trading signals.
"""
import argparse
import datetime as dt
import json
import math
import statistics
from collections import defaultdict

INDEX = {"SPY":"S&P 500", "QQQ":"Nasdaq-100", "DIA":"Dow Jones", "IWM":"Russell 2000"}
SECTORS = {"XLB":"Materials","XLC":"Communication","XLE":"Energy","XLF":"Financials",
           "XLI":"Industrials","XLK":"Technology","XLP":"Consumer Staples","XLRE":"Real Estate",
           "XLU":"Utilities","XLV":"Health Care","XLY":"Consumer Discretionary"}
INDUSTRIES = {"SMH":"Semiconductors","IGV":"Software"}
ALL = {**INDEX, **SECTORS, **INDUSTRIES}

def finite(v):
    try:
        n=float(v)
        return n if math.isfinite(n) and n>0 else None
    except (ValueError, TypeError, OverflowError):
        return None

def monday(d):
    return d-dt.timedelta(days=d.weekday())

def month_key(d):
    return d.year,d.month

def week_bucket(d):
    return (d.day-1)//7+1

def returns(values):
    return [(d,100*(v/p-1)) for ((_,p),(d,v)) in zip(values,values[1:]) if p>0 and (d-_).days<=7]

def rollups(values, key, complete, adjacent):
    groups=defaultdict(list)
    for day,price in values:
        groups[key(day)].append((day,price))
    keys=sorted(groups)
    result=[]
    for prev,cur in zip(keys,keys[1:]):
        if not complete(cur) or not adjacent(prev,cur):
            continue
        result.append((cur,100*(groups[cur][-1][1]/groups[prev][-1][1]-1)))
    return result

def stats(symbol, period, bucket, items):
    values=[v for v in items if math.isfinite(v)]
    n=len(values)
    up=sum(v>1e-9 for v in values)
    down=sum(v< -1e-9 for v in values)
    flat=n-up-down
    return {"Symbol":symbol,"Period":period,"Bucket":bucket,"Samples":n,
            "UpPct":100*up/n if n else None,"DownPct":100*down/n if n else None,
            "FlatPct":100*flat/n if n else None,"Average":statistics.mean(values) if n else None,
            "Bias":("More down" if down>up else "More up" if up>down else "Mixed") if n else "Unavailable"}

def seasonal(symbol, series, as_of):
    values=sorted((d,v) for d,v in series.items() if d<as_of and v>0)
    start=as_of-dt.timedelta(days=3653)
    # Only returns whose period end is inside the requested ten-year window.
    monthly=rollups(values,month_key,lambda k:k<month_key(as_of),
                    lambda a,b:b[0]*12+b[1]==a[0]*12+a[1]+1)
    weekly=rollups(values,monday,lambda k:k<monday(as_of),lambda a,b:b-a==dt.timedelta(days=7))
    daily=returns(values)
    return [
        stats(symbol,"This Month",as_of.strftime("%B"),[v for k,v in monthly if k[1]==as_of.month and dt.date(k[0],k[1],1)>=start]),
        stats(symbol,"This Week",f"Week {week_bucket(monday(as_of))} (Monday's month)",[v for k,v in weekly if k>=start and week_bucket(k)==week_bucket(monday(as_of))]),
        stats(symbol,"Today",as_of.strftime("%A"),[v for d,v in daily if d>=start and d.weekday()==as_of.weekday()])
    ]

def previous_rows(data, as_of):
    # Anchor dates to SPY; do not compare other assets against their own stale date.
    dates=sorted(d for d in data.get("SPY",{}) if d<as_of)
    if len(dates)<2:
        return None,[]
    prev,last=dates[-2:]
    output=[]
    for symbol,name in ALL.items():
        p=data.get(symbol,{}).get(prev);v=data.get(symbol,{}).get(last)
        output.append({"Symbol":symbol,"Name":name,
                       "Group":"Index ETF" if symbol in INDEX else "Sector" if symbol in SECTORS else "Industry",
                       "Close":v,"ChangePct":100*(v/p-1) if p and v else None})
    return last.isoformat(),output

def fetch(symbol, start, as_of, adjusted):
    import yfinance as yf
    history=yf.Ticker(symbol).history(start=start.isoformat(),end=as_of.isoformat(),
                                     interval="1d",auto_adjust=adjusted,timeout=15)
    out={}
    for stamp,value in history.get("Close",{}).items():
        day=stamp.date()
        price=finite(value)
        if day<as_of and price is not None:
            out[day]=price
    return out

def run(as_of):
    from concurrent.futures import ThreadPoolExecutor
    bars,adjusted,errors={},{},[]
    def get(symbol):
        result,calendar,issues={}, {}, []
        try:
            result=fetch(symbol,as_of-dt.timedelta(days=20),as_of,False)
            if not result: issues.append(symbol+": no price history")
        except Exception as e:
            issues.append(symbol+": "+str(e))
        if symbol in ("SPY","QQQ"):
            try:
                calendar=fetch(symbol,as_of-dt.timedelta(days=3700),as_of,True)
                if not calendar: issues.append(symbol+": no adjusted calendar history")
            except Exception as e:
                issues.append(symbol+" seasonality: "+str(e))
        return symbol,result,calendar,issues
    with ThreadPoolExecutor(max_workers=3) as pool:
        for symbol,price,cal,issues in pool.map(get,ALL):
            bars[symbol]=price
            if symbol in ("SPY","QQQ"):adjusted[symbol]=cal
            errors.extend(issues)
    session,rows=previous_rows(bars,as_of)
    calendar=[r for s in ("SPY","QQQ") for r in seasonal(s,adjusted.get(s,{}),as_of)]
    return {"AsOf":as_of.isoformat(),"Session":session,"FetchedAt":dt.datetime.now(dt.timezone.utc).isoformat(),
            "Source":"Yahoo Finance / yfinance","Rows":rows,"Calendar":calendar,"Errors":errors}

def self_test():
    d=dt.date
    asof=d(2026,7,13)
    data={"SPY":{d(2026,7,9):100,d(2026,7,10):101,d(2026,7,13):999},
          "QQQ":{d(2026,7,8):90,d(2026,7,9):100}}
    session,rows=previous_rows(data,asof)
    assert session=="2026-07-10" and abs(rows[0]["ChangePct"]-1)<1e-9
    assert rows[1]["ChangePct"] is None
    assert stats("SPY","Today","Monday",[2,-1,0])["Samples"]==3
    assert stats("SPY","Today","Monday",[])["UpPct"] is None
    series={d(2025,6,27):99,d(2025,6,30):100,d(2025,7,31):110,d(2025,8,29):108,d(2026,6,30):120,d(2026,7,13):500}
    out=seasonal("SPY",series,asof)
    assert out[0]["Samples"]==1 and abs(out[0]["Average"]-10)<1e-8
    assert out[2]["Samples"]==1  # only historical Monday closes; as-of excluded
    week=rollups([(d(2026,6,26),100),(d(2026,7,2),102),(d(2026,7,10),99),(d(2026,7,13),200)],monday,
                 lambda k:k<monday(asof),lambda a,b:b-a==dt.timedelta(days=7))
    assert len(week)==2 and week[0][0]==d(2026,6,29)
    print("Market calendar self-test passed")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--as-of")
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:self_test()
    else:print(json.dumps(run(dt.date.fromisoformat(args.as_of)),allow_nan=False))
