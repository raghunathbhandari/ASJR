#!/usr/bin/env python3
"""Daily SPY 2R2G research, using existing ASJR OHLC data. Standard library only."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCE = ROOT.parent / "Backtesting/BacktestData/IBKR/MarketData/4h/SPY_4h.csv"

@dataclass
class Bar:
    date: str
    o: float
    h: float
    l: float
    c: float
    v: float
    e7: float = 0
    e14: float = 0
    e50: float = 0

    @property
    def color(self):
        return (self.c > self.o) - (self.c < self.o)

@dataclass(frozen=True)
class Config:
    trail: bool = False
    trend: bool = False
    rr: float = 2.0
    wait: int = 5
    strict: bool = True
    pattern_only: bool = False
    direction: int = 0   # 0 = both, 1 = long, -1 = short
    cost_per_side: float = .0002

CONFIGS = {
    "A_fixed_2R": Config(),
    "B_EMA_early_exit": Config(trail=True),
    "C_EMA_early_plus_trend": Config(trail=True, trend=True),
    "D_pattern_only_control": Config(pattern_only=True),
    "E_last_close_beyond_EMAs": Config(trail=True, strict=False),
    "F_long_only_strict": Config(trail=True, direction=1),
    "G_long_only_relaxed": Config(trail=True, strict=False, direction=1),
}

def load_daily(path):
    """Aggregate exchange-session UTC 4h rows by day; accept scanner daily CSV too."""
    grouped, seen, times = {}, set(), Counter()
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for r0 in reader:
            r = {k.lower(): v for k, v in r0.items()}
            t = r.get("datetime") or r.get("date")
            d = t[:10]
            dt = datetime.fromisoformat(d)
            if t in seen or dt.weekday() >= 5:
                raise ValueError(f"Duplicate timestamp or weekend: {t}")
            seen.add(t)
            o,h,l,c,v = (float(r[k]) for k in ("open","high","low","close","volume"))
            if not (h >= max(o,c) and l <= min(o,c) and l > 0 and v >= 0):
                raise ValueError(f"Invalid OHLCV: {t}")
            grouped.setdefault(d, []).append((t,o,h,l,c,v))
    bars = []
    for d, rows in sorted(grouped.items()):
        rows.sort()
        times[",".join(x[0][11:16] for x in rows)] += 1
        bars.append(Bar(d,rows[0][1],max(x[2] for x in rows),
                        min(x[3] for x in rows),rows[-1][4],sum(x[5] for x in rows)))
    if len(bars) <= 50:
        raise ValueError("Need over 50 daily bars for EMA warmup")
    for n in (7,14,50):
        ema = bars[0].c
        for b in bars:
            ema += (b.c-ema)*2/(n+1)
            setattr(b,f"e{n}",ema)
    return bars, {"source_rows": len(seen), "daily_bars":len(bars),
                  "first":bars[0].date,"last":bars[-1].date,
                  "UTC_bar_starts":dict(times),"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}

def fill_exit(b, pos):
    """Gap through stop gets open; target fills at limit; ambiguous bar is stop-first."""
    s,sl,tp = pos["side"],pos["active_stop"],pos["target"]
    stop_reason = "SL" if sl == pos["stop"] else "EMA trail"
    gap_sl = b.o <= sl if s == 1 else b.o >= sl
    gap_tp = b.o >= tp if s == 1 else b.o <= tp
    hit_sl = b.l <= sl if s == 1 else b.h >= sl
    hit_tp = b.h >= tp if s == 1 else b.l <= tp
    if gap_sl: return b.o,stop_reason,False
    if gap_tp: return tp,"TP",False
    if hit_sl: return sl,stop_reason,hit_tp
    if hit_tp: return tp,"TP",False
    return None

def backtest(bars, cfg):
    setup = pending = pos = None
    trades = []
    counts = Counter(patterns=0, signals=0, skipped_gap=0, ambiguous=0)
    def finish(i, price, reason):
        nonlocal pos
        gross = pos["side"]*(price-pos["entry"])
        cost = cfg.cost_per_side*(price+pos["entry"])
        trades.append({**pos,"exit":price,"exit_date":bars[i].date,"reason":reason,
                       "hold":i-pos["idx"]+1,"r":gross/pos["risk"],
                       "net_r":(gross-cost)/pos["risk"],"net_price_pct":100*(gross-cost)/pos["entry"]})
        pos = None
    for i in range(50,len(bars)):
        b, prev = bars[i],bars[i-1]
        if pending:
            risk = pending["side"]*(b.o-pending["stop"])
            if risk > 0:
                pos = {**pending,"idx":i,"entry_date":b.date,"entry":b.o,"risk":risk,
                       "target":b.o+pending["side"]*cfg.rr*risk,"active_stop":pending["stop"]}
            else: counts["skipped_gap"] += 1
            pending = None
        if pos:
            outcome = fill_exit(b,pos)
            if outcome:
                price,reason,ambiguous = outcome
                counts["ambiguous"] += int(ambiguous)
                finish(i,price,reason)
            elif cfg.trail:
                s = pos["side"]
                cross = (prev.e7 >= prev.e14 and b.e7 < b.e14) if s == 1 else (prev.e7 <= prev.e14 and b.e7 > b.e14)
                if cross:
                    pos["active_stop"] = max(pos["active_stop"],b.l) if s == 1 else min(pos["active_stop"],b.h)
        if pos or pending:
            setup = None
            continue
        four = bars[i-3:i+1]
        colors = tuple(x.color for x in four)
        side = 1 if colors == (-1,-1,1,1) else -1 if colors == (1,1,-1,-1) else 0
        if side and cfg.direction in (0,side):
            loc = all(x.c < min(x.e7,x.e14) if side == 1 else x.c > max(x.e7,x.e14)
                      for x in (four if cfg.strict else [b]))
            if loc or cfg.pattern_only:
                counts["patterns"] += 1
                setup = dict(side=side,pattern_date=b.date,pattern_idx=i,
                             stop=min(x.l for x in four) if side == 1 else max(x.h for x in four))
                if cfg.pattern_only:
                    counts["signals"] += 1
                    pending = {**setup,"signal_date":b.date}
                    setup = None
                    continue
        if setup and i > setup["pattern_idx"]:
            s = setup["side"]
            if i-setup["pattern_idx"] > cfg.wait or (b.l <= setup["stop"] if s == 1 else b.h >= setup["stop"]):
                setup = None
                continue
            confirm = b.color == s and (
                b.c > max(b.e7,b.e14) and prev.c <= max(prev.e7,prev.e14) if s == 1
                else b.c < min(b.e7,b.e14) and prev.c >= min(prev.e7,prev.e14))
            trend_ok = not cfg.trend or (b.c > b.e50 and b.e50 > bars[i-5].e50 if s == 1
                                          else b.c < b.e50 and b.e50 < bars[i-5].e50)
            if confirm:
                if trend_ok:
                    counts["signals"] += 1
                    pending = {**setup,"signal_date":b.date}
                setup = None
    open_trade = bool(pos)
    if pos: finish(len(bars)-1,bars[-1].c,"END")
    return trades,dict(counts),open_trade,bool(pending)

def summarize(t):
    n = len(t)
    wins = [x for x in t if x["net_r"] > 0]
    losses = [x for x in t if x["net_r"] < 0]
    sr = lambda a: sum(x["net_r"] for x in a)
    eq = peak = dd = 0
    for x in t:
        eq += x["net_r"]
        peak = max(peak,eq)
        dd = max(dd,peak-eq)
    return dict(n=n,wins=len(wins),losses=len(losses),flat=n-len(wins)-len(losses),
                win_rate_pct=100*len(wins)/n if n else None,net_r=sr(t),
                gross_r=sum(x["r"] for x in t),profit_factor=sr(wins)/-sr(losses) if losses else None,
                expectancy_r=sr(t)/n if n else None,closed_trade_drawdown_r=dd,
                avg_hold_sessions=sum(x["hold"] for x in t)/n if n else None,
                avg_win_r=sr(wins)/len(wins) if wins else None,avg_loss_r=sr(losses)/len(losses) if losses else None,
                exit_reasons=dict(Counter(x["reason"] for x in t)))

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,default=DEFAULT_SOURCE)
    p.add_argument("--output",type=Path,default=ROOT/"results")
    args = p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    bars,meta = load_daily(args.source)
    report = {"data":meta,"warmup_sessions":50,"variants":{}}
    all_trades = []
    for name,cfg in CONFIGS.items():
        trades,counts,opened,pending = backtest(bars,cfg)
        closed = [t for t in trades if t["reason"] != "END"]
        report["variants"][name] = {
            "config":asdict(cfg),"counts":counts,"open_at_end":opened,"pending_at_end":pending,
            "all":summarize(closed),"long":summarize([t for t in closed if t["side"]==1]),
            "short":summarize([t for t in closed if t["side"]==-1]),
            "before_2022":summarize([t for t in closed if t["entry_date"]<"2022-01-01"]),
            "2022_onward":summarize([t for t in closed if t["entry_date"]>="2022-01-01"])}
        for t in trades: all_trades.append({"variant":name,**t})
    (args.output/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    with (args.output/"trades.csv").open("w",newline="") as f:
        w = csv.DictWriter(f,fieldnames=list(all_trades[0]) if all_trades else ["variant"])
        w.writeheader()
        w.writerows(all_trades)
    print(json.dumps({k:v["all"] for k,v in report["variants"].items()},indent=2))

if __name__ == "__main__":
    main()
