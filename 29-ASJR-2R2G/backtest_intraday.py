#!/usr/bin/env python3
"""COHR regular-session 5-minute Backfoot research; no overnight positions."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from dataclasses import asdict
from backtest import Bar, CONFIGS, fill_exit, summarize

ROOT = Path(__file__).resolve().parent
DEFAULT = ROOT.parent / "three_candle/data/ibkr_bridge/research-1796026023010/COHR_2026-10-01_2026-10-31_5min_UTC.csv"
NY = ZoneInfo("America/New_York")
UK = ZoneInfo("Europe/London")

def load_rth(path):
    rows = []
    seen = set()
    total = 0
    with path.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            total += 1
            t = datetime.fromisoformat(row["Datetime_UTC"])
            ny = t.astimezone(NY)
            if ny.weekday() >= 5 or not (570 <= ny.hour*60+ny.minute < 960):
                continue
            if t in seen or ny.minute % 5 or ny.second:
                raise ValueError(f"Duplicate/misaligned {t}")
            seen.add(t)
            o,h,l,c,v = (float(row[k]) for k in ("Open","High","Low","Close","Volume"))
            if not (h >= max(o,c) and l <= min(o,c) and l > 0 and v >= 0):
                raise ValueError(f"Invalid OHLCV {t}")
            rows.append((t,Bar(t.isoformat(),o,h,l,c,v)))
    rows.sort(key=lambda pair:pair[0])
    by_day = {}
    for t,b in rows:
        by_day.setdefault(t.astimezone(NY).date().isoformat(),[]).append(t)
    for d, ts in by_day.items():
        first=ts[0].astimezone(NY)
        if (first.hour,first.minute)!=(9,30) or len(ts)!=78 or any(b-a!=timedelta(minutes=5) for a,b in zip(ts,ts[1:])):
            raise ValueError(f"Incomplete full regular session {d}; early closes require separate handling")
    bars=[b for _,b in rows]
    for n in (7,14,50):
        ema=bars[0].c
        for b in bars:
            ema+=(b.c-ema)*2/(n+1)
            setattr(b,f"e{n}",ema)
    return bars,dict(source_rows=total,rth_bars=len(bars),sessions=len(by_day),
                     first=next(iter(by_day)),last=next(reversed(by_day)),
                     per_session_bars=78,sha256=hashlib.sha256(path.read_bytes()).hexdigest())

def simulate(bars,cfg,after_uk=None):
    setup=pending=pos=None
    trades=[]
    counts=Counter(patterns=0,signals=0,skipped_gap=0,ambiguous=0)
    def finish(i,price,reason):
        nonlocal pos
        gross=pos["side"]*(price-pos["entry"])
        cost=cfg.cost_per_side*(pos["entry"]+price)
        trades.append({**pos,"exit":price,"exit_date":bars[i].date,
                       "reason":reason,"hold":i-pos["idx"]+1,
                       "r":gross/pos["risk"],"net_r":(gross-cost)/pos["risk"],
                       "net_price_pct":100*(gross-cost)/pos["entry"]})
        pos=None
    for i in range(50,len(bars)):
        b,prev=bars[i],bars[i-1]
        day=b.date[:10]
        new_day=day!=prev.date[:10]
        last=i==len(bars)-1 or bars[i+1].date[:10]!=day
        if new_day:
            assert pos is None and pending is None
            setup=None
        if pending:
            risk=pending["side"]*(b.o-pending["stop"])
            if risk>0:
                pos={**pending,"idx":i,"entry_date":b.date,"entry":b.o,"risk":risk,
                     "target":b.o+pending["side"]*cfg.rr*risk,"active_stop":pending["stop"]}
            else: counts["skipped_gap"]+=1
            pending=None
        if pos:
            outcome=fill_exit(b,pos)
            if outcome:
                price,reason,ambiguous=outcome
                counts["ambiguous"]+=int(ambiguous)
                finish(i,price,reason)
            elif last:
                finish(i,b.c,"EOD")
            elif cfg.trail:
                s=pos["side"]
                cross=(prev.e7>=prev.e14 and b.e7<b.e14) if s==1 else (prev.e7<=prev.e14 and b.e7>b.e14)
                if cross:
                    pos["active_stop"]=max(pos["active_stop"],b.l) if s==1 else min(pos["active_stop"],b.h)
        if last:
            setup=None
            continue
        if pos:
            setup=None
            continue
        next_uk=datetime.fromisoformat(bars[i+1].date).astimezone(UK)
        entry_allowed=after_uk is None or next_uk.hour*60+next_uk.minute>=after_uk
        four=bars[i-3:i+1]
        colors=tuple(x.color for x in four)
        side=1 if colors==(-1,-1,1,1) else -1 if colors==(1,1,-1,-1) else 0
        if side and four[0].date[:10]==day and cfg.direction in (0,side):
            loc=all(x.c<min(x.e7,x.e14) if side==1 else x.c>max(x.e7,x.e14)
                    for x in (four if cfg.strict else [b]))
            if loc or cfg.pattern_only:
                counts["patterns"]+=1
                setup=dict(side=side,pattern_date=b.date,pattern_idx=i,
                           stop=min(x.l for x in four) if side==1 else max(x.h for x in four))
                if cfg.pattern_only:
                    if entry_allowed:
                        counts["signals"]+=1
                        pending={**setup,"signal_date":b.date}
                    setup=None
                    continue
        if setup and i>setup["pattern_idx"]:
            s=setup["side"]
            if i-setup["pattern_idx"]>cfg.wait or (b.l<=setup["stop"] if s==1 else b.h>=setup["stop"]):
                setup=None
                continue
            confirm=b.color==s and (b.c>max(b.e7,b.e14) and prev.c<=max(prev.e7,prev.e14) if s==1
                                    else b.c<min(b.e7,b.e14) and prev.c>=min(prev.e7,prev.e14))
            trend_ok=not cfg.trend or (b.c>b.e50 and b.e50>bars[i-5].e50 if s==1
                                      else b.c<b.e50 and b.e50<bars[i-5].e50)
            if confirm:
                if trend_ok and entry_allowed:
                    counts["signals"]+=1
                    pending={**setup,"signal_date":b.date}
                setup=None
    assert pos is None and pending is None
    assert all(t["entry_date"][:10]==t["exit_date"][:10] for t in trades)
    return trades,dict(counts)

def summarize_intraday(trades):
    result=summarize(trades)
    result["avg_hold_bars"]=result.pop("avg_hold_sessions")
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,default=DEFAULT)
    parser.add_argument("--output",type=Path,default=ROOT/"results/cohr_2026_10_5m")
    args=parser.parse_args()
    bars,meta=load_rth(args.source)
    args.output.mkdir(parents=True,exist_ok=True)
    report={"data":meta,"warmup_bars":50,"variants":{}}
    all_trades=[]
    configs={k:(v,None) for k,v in CONFIGS.items()}
    configs["H_EMA_early_after_16UK"]=(CONFIGS["B_EMA_early_exit"],960)
    for name,(cfg,after_uk) in configs.items():
        trades,counts=simulate(bars,cfg,after_uk)
        report["variants"][name]=dict(config=asdict(cfg),after_uk_minutes=after_uk,counts=counts,
            all=summarize_intraday(trades),long=summarize_intraday([t for t in trades if t["side"]==1]),
            short=summarize_intraday([t for t in trades if t["side"]==-1]))
        all_trades.extend({"variant":name,**t} for t in trades)
    (args.output/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    with (args.output/"trades.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(all_trades[0]) if all_trades else ["variant"])
        w.writeheader();w.writerows(all_trades)
    for k,v in report["variants"].items():
        print(k,v["all"])
if __name__=="__main__":
    main()
