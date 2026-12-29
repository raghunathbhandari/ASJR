"""Previous US session and calendar seasonality from Yahoo daily bars.
Run --self-test without network or third-party packages. No trading signals.
"""
import argparse
import datetime as dt
import json
import math
import statistics
import csv
from pathlib import Path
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

# Next-session direction conditioned on the observed streak, not on the
# eventual end of the streak. A four-up session can be followed by either sign.
# Thresholds are descriptive research heuristics, not calibrated probabilities.
MIN_STREAK_SAMPLE=30
WATCH_MARGIN_PP=5.0

def direction(v):
    return 1 if v>1e-9 else -1 if v< -1e-9 else 0

def aligned_returns(series, expected, as_of):
    days=sorted(set(d for d in expected if d<as_of))
    out=[]
    for prev,day in zip(days,days[1:]):
        p=finite(series.get(prev));v=finite(series.get(day))
        r=100*(v/p-1) if p is not None and v is not None and (day-prev).days<=7 else None
        out.append((day,r))
    return out

def percentile75(values):
    if not values:return None
    ordered=sorted(values)
    k=(len(ordered)-1)*0.75
    lo=math.floor(k);hi=math.ceil(k)
    return ordered[lo]+(ordered[hi]-ordered[lo])*(k-lo)

def streak_watch(side, row, base):
    if row["Samples"]<MIN_STREAK_SAMPLE or not base["Samples"]:return "Low sample"
    if row["DownPct"]-base["DownPct"]>=WATCH_MARGIN_PP:
        return "Sell-off watch" if side>0 else "Downtrend continuation watch"
    if row["UpPct"]-base["UpPct"]>=WATCH_MARGIN_PP:
        return "Rebound watch" if side<0 else "Uptrend continuation watch"
    return "No clear edge"

def streak_analysis(symbol, series, expected, as_of, session):
    start=as_of-dt.timedelta(days=3653)
    daily=aligned_returns(series,expected,as_of)
    baseline=stats(symbol,"Baseline","All sessions",[v for d,v in daily if d>=start and v is not None])
    events=defaultdict(list)
    run=[];side=0
    current=None
    for i,(day,value) in enumerate(daily):
        sign=direction(value) if value is not None else 0
        if sign==0:
            run=[];side=0;current=None
            continue
        if sign!=side:run=[];side=sign
        run.append(value)
        bucket=min(len(run),6)
        magnitude=abs(100*(math.prod(1+v/100 for v in run[-bucket:])-1))
        current=(day,side,len(run),bucket,magnitude)
        # The next return is the outcome, never part of the predictor.
        if day>=start and i+1<len(daily) and daily[i+1][1] is not None:
            next_return=daily[i+1][1]
            events[(side,bucket)].append((magnitude,next_return))
    rows=[]
    current_summary={"Symbol":symbol,"Session":session,"Side":None,"Days":0,
                     "MovePct":None,"Strong":False,"ThresholdPct":None,"Samples":0,
                     "UpPct":None,"DownPct":None,"Average":None,
                     "BaselineUpPct":baseline["UpPct"],"BaselineDownPct":baseline["DownPct"],
                     "Watch":"Unavailable"}
    if current and current[0].isoformat()!=session:current=None
    if current:
        day,sign,days,bucket,magnitude=current
        current_summary.update({"Side":"Up" if sign>0 else "Down","Days":days,
                                "MovePct":magnitude*sign,"Session":day.isoformat()})
    for sign in (1,-1):
        for length in (1,2,3,4,5,6):
            records=events[(sign,length)]
            threshold=percentile75([m for m,_ in records])
            for strong in (False,True):
                outcomes=[v for m,v in records if not strong or (threshold is not None and m>=threshold)]
                row=stats(symbol,"Next session",str(length) if length<6 else "6+",outcomes)
                is_current=bool(current and current[1]==sign and current[3]==length)
                is_strong=bool(is_current and threshold is not None and current[4]>=threshold)
                row.update({"Side":"Up" if sign>0 else "Down","Length":str(length) if length<6 else "6+",
                            "Strength":"Strong" if strong else "All","ThresholdPct":threshold if strong else None,
                            "BaselineUpPct":baseline["UpPct"],"BaselineDownPct":baseline["DownPct"],
                            "Watch":streak_watch(sign,row,baseline),"Current":is_current and (not strong or is_strong)})
                rows.append(row)
                if is_current and strong==is_strong:
                    current_summary.update({"Strong":is_strong,"ThresholdPct":threshold,"Samples":row["Samples"],
                                            "UpPct":row["UpPct"],"DownPct":row["DownPct"],"Average":row["Average"],
                                            "Watch":row["Watch"]})
    return rows,current_summary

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

HISTORY_FIELDS=("Date","Open","High","Low","Close","AdjClose","Volume","Dividends","StockSplits")

def nonnegative(value):
    try:
        n=float(value)
        return n if math.isfinite(n) and n>=0 else None
    except (ValueError,TypeError,OverflowError):
        return None

def load_daily(path):
    if not path.exists():return {}
    rows={}
    with path.open(newline="",encoding="utf-8") as f:
        for row in csv.DictReader(f):
            day=dt.date.fromisoformat(row["Date"])
            close=finite(row.get("Close"));adj=finite(row.get("AdjClose"))
            if close is None or adj is None:continue
            rows[day]={"Date":day.isoformat(),"Open":finite(row.get("Open")),"High":finite(row.get("High")),
                       "Low":finite(row.get("Low")),"Close":close,"AdjClose":adj,
                       "Volume":nonnegative(row.get("Volume")),"Dividends":nonnegative(row.get("Dividends")),
                       "StockSplits":nonnegative(row.get("StockSplits"))}
    return rows

def save_daily(path, rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    with tmp.open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=HISTORY_FIELDS);writer.writeheader()
        for day in sorted(rows):writer.writerow(rows[day])
    tmp.replace(path)

def download_daily(symbol,start,as_of):
    import yfinance as yf
    history=yf.Ticker(symbol).history(start=start.isoformat(),end=as_of.isoformat(),
                                     interval="1d",auto_adjust=False,actions=True,timeout=20)
    out={}
    for stamp,row in history.iterrows():
        day=stamp.date()
        close=finite(row.get("Close"));adj=finite(row.get("Adj Close"))
        if day>=as_of or close is None or adj is None:continue
        out[day]={"Date":day.isoformat(),"Open":finite(row.get("Open")),"High":finite(row.get("High")),
                  "Low":finite(row.get("Low")),"Close":close,"AdjClose":adj,
                  "Volume":nonnegative(row.get("Volume")),"Dividends":nonnegative(row.get("Dividends")),
                  "StockSplits":nonnegative(row.get("Stock Splits"))}
    return out

def needs_rebase(old,new):
    overlap=set(old)&set(new)
    return (not overlap or any(abs(new[d]["AdjClose"]/old[d]["AdjClose"]-1)>0.0001 for d in overlap)
            or any(d not in old and ((r.get("Dividends") or 0)>0 or (r.get("StockSplits") or 0)>0) for d,r in new.items()))

def cached_history(symbol,as_of,history_dir,lookback=3700):
    path=history_dir/(symbol+".csv");issues=[]
    try:old=load_daily(path)
    except Exception as e:
        old={};issues.append(symbol+": history CSV invalid: "+str(e))
    if any(d>=as_of for d in old):
        # A historical as-of run is read-only. Never truncate the reusable CSV.
        return {d:r for d,r in old.items() if d<as_of},issues
    start=as_of-dt.timedelta(days=lookback)
    target=as_of-dt.timedelta(days=1)
    while target.weekday()>=5:target-=dt.timedelta(days=1)
    # Existing complete coverage: use disk only. A recent observed session
    # does not prove older missing dates are holidays; gap checks are separate.
    if old and min(old)<=start+dt.timedelta(days=min(30,lookback//2)) and target in old:
        return old,issues
    try:
        if not old or min(old)>start+dt.timedelta(days=min(30,lookback//2)):
            new=download_daily(symbol,start,as_of)
            if not new:raise RuntimeError("no daily OHLCV returned")
            combined=new
        else:
            # Keep overlap for corrections; refresh the whole analysis window
            # if Yahoo restates adjusted prices or a corporate action arrives.
            new=download_daily(symbol,max(min(old),max(old)-dt.timedelta(days=10)),as_of)
            if not new:raise RuntimeError("no incremental daily OHLCV returned")
            if needs_rebase(old,new):
                refresh_start=min(start,min(old))
                new=download_daily(symbol,refresh_start,as_of)
                if not new or min(new)>refresh_start+dt.timedelta(days=30):
                    raise RuntimeError("full adjusted history refresh incomplete")
                combined=new
            else:combined={**old,**new}
        save_daily(path,combined)
        return combined,issues
    except Exception as e:
        issues.append(symbol+": daily history refresh failed; cached data only: "+str(e))
        return old,issues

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

def run(as_of,history_dir,seasonality_only=False):
    from concurrent.futures import ThreadPoolExecutor
    bars,adjusted,errors={},{},[]
    symbols=("SPY","QQQ") if seasonality_only else ALL
    def get(symbol):
        history,issues=cached_history(symbol,as_of,history_dir,3700 if symbol in ("SPY","QQQ") else 20)
        if not history:issues.append(symbol+": no price history")
        return symbol,history,issues
    with ThreadPoolExecutor(max_workers=3) as pool:
        histories={}
        for symbol,history,issues in pool.map(get,symbols):
            histories[symbol]=history
            errors.extend(issues)
    # All market-view instruments trade US sessions. Use known SPY/QQQ
    # dates to identify internal holes, never assume weekdays are sessions.
    expected=set(histories.get("SPY",{}))|set(histories.get("QQQ",{}))
    def repair(symbol):
        history=histories[symbol]
        if not history:return symbol,history,[]
        try:
            if any(d>=as_of for d in load_daily(history_dir/(symbol+".csv"))):return symbol,history,[]
        except Exception:return symbol,history,[]
        first_day,last_day=min(history),max(history)
        missing=sorted(d for d in expected if first_day<=d<=last_day and d not in history)
        if not missing:return symbol,history,[]
        # Bound repairs to one hole/window per symbol per run. An overlap
        # protects the adjustment basis; unexplained adjustment changes
        # stay visible rather than mixing price bases.
        first=missing[0]
        stop=min(as_of,first+dt.timedelta(days=7))
        start=max(first_day,first-dt.timedelta(days=3))
        try:
            fill=download_daily(symbol,start,stop)
            if not fill or needs_rebase(history,fill):
                return symbol,history,[symbol+": gap repair unavailable or adjustment mismatch"]
            merged={**history,**fill}
            if len(merged)>len(history) and not any(d>=as_of for d in load_daily(history_dir/(symbol+".csv"))):
                save_daily(history_dir/(symbol+".csv"),merged)
            left=sum(d not in merged for d in missing)
            return symbol,merged,([symbol+f": {left} known session gaps remain"] if left else [])
        except Exception as e:
            return symbol,history,[symbol+": gap repair failed: "+str(e)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for symbol,history,issues in pool.map(repair,symbols):
            bars[symbol]={d:r["Close"] for d,r in history.items() if d>=as_of-dt.timedelta(days=20)}
            if symbol in ("SPY","QQQ"):adjusted[symbol]={d:r["AdjClose"] for d,r in history.items()}
            errors.extend(issues)
    session,rows=previous_rows(bars,as_of)
    if seasonality_only:rows=[]
    calendar=[r for s in ("SPY","QQQ") for r in seasonal(s,adjusted.get(s,{}),as_of)]
    expected=set().union(*(set(values) for values in adjusted.values()))
    streaks,current_streaks=[],[]
    for symbol in ("SPY","QQQ"):
        history,current=streak_analysis(symbol,adjusted.get(symbol,{}),expected,as_of,session)
        streaks.extend(history);current_streaks.append(current)
    return {"AsOf":as_of.isoformat(),"Session":session,"FetchedAt":dt.datetime.now(dt.timezone.utc).isoformat(),
            "Source":"Yahoo Finance / yfinance","Rows":rows,"Calendar":calendar,
            "Streaks":streaks,"CurrentStreaks":current_streaks,"Errors":errors}

def read_minutes(path):
    bars={}
    if path.exists():
        with path.open(newline="",encoding="utf-8") as f:
            for row in csv.DictReader(f):
                try:
                    at=dt.datetime.fromisoformat(row["At"]).astimezone(dt.timezone.utc)
                    values=[finite(row[k]) for k in ("Open","High","Low","Close")]
                    volume=float(row["Volume"])
                    if all(v is not None for v in values) and math.isfinite(volume) and volume>=0:
                        bars[at]=dict(zip(("Open","High","Low","Close","Volume"),values+[volume]))
                except (ValueError,TypeError,KeyError):continue
    return bars

def write_minutes(path,bars):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    with tmp.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["At","Open","High","Low","Close","Volume"])
        w.writeheader()
        for at,row in sorted(bars.items()):w.writerow({"At":at.isoformat(),**row})
    tmp.replace(path)

def download_minutes(symbol,start,end):
    import yfinance as yf
    frame=yf.Ticker(symbol).history(start=start,end=end,interval="1m",prepost=True,
                                    auto_adjust=False,actions=False,timeout=15)
    bars={}
    for timestamp,row in frame.iterrows():
        at=timestamp.to_pydatetime()
        if at.tzinfo is None:continue
        at=at.astimezone(dt.timezone.utc)
        values=[finite(row.get(k)) for k in ("Open","High","Low","Close")]
        try:volume=float(row.get("Volume"))
        except (TypeError,ValueError):continue
        if all(v is not None for v in values) and math.isfinite(volume) and volume>=0:
            bars[at]=dict(zip(("Open","High","Low","Close","Volume"),values+[volume]))
    return bars

def today_quote(symbol,as_of,start,cutoff,history_dir,prior,download=download_minutes):
    path=history_dir.parent/"Intraday"/symbol/(as_of.isoformat()+".csv")
    minute=dt.timedelta(minutes=1)
    cached={at:row for at,row in read_minutes(path).items() if start<=at<start+dt.timedelta(hours=25)}
    visible=lambda bars:{at:row for at,row in bars.items() if start<=at and at+minute<=cutoff}
    valid=visible(cached)
    # Small overlap for corrections; keep existing history even when viewing an earlier cutoff.
    request_start=max(start,max(valid)-2*minute) if valid else start
    errors=[]; fresh={}
    if request_start+minute<=cutoff:
        try:fresh=visible(download(symbol,request_start,cutoff))
        except Exception as e:errors.append(symbol+": "+str(e))
    if fresh:
        cached.update(fresh);write_minutes(path,cached)
    valid=visible(cached)
    at=max(valid) if valid else None
    price=valid[at]["Close"] if at else None
    prev=finite(load_daily(history_dir/(symbol+".csv")).get(prior,{}).get("Close")) if prior else None
    return {"Symbol":symbol,"Name":ALL[symbol],"Group":"Index ETF" if symbol in INDEX else "Sector" if symbol in SECTORS else "Industry",
            "Price":price,"ChangePct":100*(price/prev-1) if price is not None and prev is not None else None,
            "At":at.isoformat() if at else None,"State":"Yahoo" if at in fresh else "Cached" if at else "Unavailable"},errors

def run_today(as_of,history_dir,start,cutoff):
    from concurrent.futures import ThreadPoolExecutor
    prior=max((d for d in load_daily(history_dir/"SPY.csv") if d<as_of),default=None)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results=list(pool.map(lambda s:today_quote(s,as_of,start,cutoff,history_dir,prior),ALL))
    return {"AsOf":as_of.isoformat(),"Session":prior.isoformat() if prior else None,
            "FetchedAt":dt.datetime.now(dt.timezone.utc).isoformat(),"Source":"Yahoo Finance / yfinance",
            "Rows":[row for row,_ in results],"Errors":[e for _,errors in results for e in errors]}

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
    # Two observed four-up runs: one reverses, one continues; a final four-up
    # run has no outcome yet and must never be included in the historical sample.
    seq=[100,101,102,103,104,103,104,105,106,107,108,107,108,109,110,111]
    keys=[d(2026,5,1)+dt.timedelta(days=i) for i in range(len(seq))]
    prices=dict(zip(keys,seq))
    future=d(2026,6,1);prices[future]=999
    history,current=streak_analysis("SPY",prices,prices,future,keys[-1].isoformat())
    row=next(r for r in history if r["Side"]=="Up" and r["Length"]=="4" and r["Strength"]=="All")
    assert row["Samples"]==2 and row["UpPct"]==50 and row["DownPct"]==50
    assert current["Days"]==4 and current["Side"]=="Up" and current["Watch"]=="Low sample"
    assert current["MovePct"]>0
    missing=dict(prices);missing.pop(keys[-2])
    _,incomplete=streak_analysis("SPY",missing,prices,future,keys[-1].isoformat())
    assert incomplete["Days"]==0 and incomplete["Watch"]=="Unavailable"
    _,stale=streak_analysis("SPY",prices,prices,future,"2026-05-31")
    assert stale["Watch"]=="Unavailable"
    assert streak_watch(1,{"Samples":50,"UpPct":42,"DownPct":58},{"Samples":100,"UpPct":55,"DownPct":45})=="Sell-off watch"
    assert streak_watch(-1,{"Samples":50,"UpPct":65,"DownPct":35},{"Samples":100,"UpPct":55,"DownPct":45})=="Rebound watch"
    global cached_history
    import tempfile
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/"SPY.csv"
        oldrow={"Date":"2026-05-01","Open":100,"High":102,"Low":99,"Close":101,"AdjClose":100,"Volume":5000,"Dividends":0,"StockSplits":0}
        old={d(2026,5,1):oldrow}
        save_daily(path,old)
        loaded=load_daily(path)
        assert loaded==old and not needs_rebase(loaded,old)
        revised={d(2026,5,1):{**oldrow,"AdjClose":98}}
        assert needs_rebase(loaded,revised)
        historic,issues=cached_history("SPY",d(2026,5,1),Path(temp))
        assert historic=={} and load_daily(path)==old  # historical view never truncates cache
        # No vendor request if an already downloaded short-window instrument
        # has its latest expected completed session; missing tail is merged.
        short={d(2026,4,13):{**oldrow,"Date":"2026-04-13"},
               d(2026,5,1):oldrow}
        sector=Path(temp)/"XLK.csv";save_daily(sector,short)
        calls=[]
        def fake(symbol,start,end):
            calls.append((symbol,start,end))
            return {**short,d(2026,5,4):{**oldrow,"Date":"2026-05-04"}}
        global download_daily
        original=download_daily
        download_daily=fake
        try:
            warm,issues=cached_history("XLK",d(2026,5,4),Path(temp),20)
            assert warm==short and not calls and not issues
            updated,issues=cached_history("XLK",d(2026,5,5),Path(temp),20)
            assert len(calls)==1 and calls[0][1]>min(short) and not issues and d(2026,5,4) in updated
            assert load_daily(sector)==updated
        finally:download_daily=original
        daily=Path(temp)/"Daily";save_daily(daily/"SPY.csv",old)
        start=dt.datetime(2026,5,4,4,tzinfo=dt.timezone.utc)
        minute=dt.timedelta(minutes=1)
        bar={"Open":101,"High":103,"Low":100,"Close":102,"Volume":12}
        calls=[]
        def fake_minutes(symbol,a,b):
            calls.append((a,b))
            return {start-minute:bar,start:bar,start+minute:{**bar,"Close":104},start+2*minute:{**bar,"Close":999}}
        q,_=today_quote("SPY",d(2026,5,4),start,start+2*minute,daily,d(2026,5,1),fake_minutes)
        assert q["Price"]==104 and abs(q["ChangePct"]-100*(104/101-1))<1e-9
        q,_=today_quote("SPY",d(2026,5,4),start,start+minute,daily,d(2026,5,1),lambda *a:{})
        assert q["Price"]==102 and q["State"]=="Cached"
        q,_=today_quote("SPY",d(2026,5,5),start+dt.timedelta(days=1),start+dt.timedelta(days=1,minutes=2),daily,d(2026,5,1),lambda *a:{})
        assert q["Price"] is None and q["ChangePct"] is None
        # Application's Yahoo worker now fetches only the seasonality symbols.
        original_cached=cached_history
        history_calls=[]
        def fake_cached(symbol,date,folder,days):
            history_calls.append(symbol)
            return old,[]
        cached_history=fake_cached
        try:
            result=run(d(2026,5,4),daily,seasonality_only=True)
            assert sorted(history_calls)==["QQQ","SPY"] and not result["Rows"] and len(result["Calendar"])==6
        finally:cached_history=original_cached
    print("Market calendar, streak, reusable history and intraday cutoff self-tests passed")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--as-of")
    parser.add_argument("--history-dir",default="MarketHistory/Daily")
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--today",action="store_true")
    parser.add_argument("--seasonality-only",action="store_true")
    parser.add_argument("--day-start")
    parser.add_argument("--cutoff")
    args=parser.parse_args()
    if args.self_test:self_test()
    elif args.today:print(json.dumps(run_today(dt.date.fromisoformat(args.as_of),Path(args.history_dir),dt.datetime.fromisoformat(args.day_start),dt.datetime.fromisoformat(args.cutoff)),allow_nan=False))
    else:print(json.dumps(run(dt.date.fromisoformat(args.as_of),Path(args.history_dir),args.seasonality_only),allow_nan=False))
