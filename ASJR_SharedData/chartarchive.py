"""Display-only archived OHLCV; never feed profile or tick-recovery calculations."""
import time

START="2026-12-01"

class ChartArchive:
    def __init__(self,db):
        self.db=db
        self.cache={}

    def add(self,snapshot,key,minutes,lower,upper=None,stock=False):
        # Only prepend complete chart buckets before the current calculation scope.
        bars=snapshot.get("bars",[])
        step=minutes*60
        cutoff=(min(b["time"] for b in bars) if bars else
                int(time.time())//step*step if upper is None else upper//step*step)
        if upper is not None:cutoff=min(cutoff,upper//step*step)
        cache_key=(key,minutes,stock)
        sig=(lower,cutoff)
        old=self.cache.get(cache_key)
        if old and old[0]==sig and time.monotonic()-old[1]<30:
            extra=old[2]
        else:
            if stock:
                rows=self.db.execute("""SELECT ts,open,high,low,close,volume FROM reference_bars
                    WHERE symbol=? AND day>=? AND ts<? ORDER BY ts""",(key,lower,cutoff))
            else:
                rows=self.db.execute("""SELECT ts,open,high,low,close,volume FROM future_bars
                    WHERE storage_key=? AND ts>=? AND ts<? ORDER BY ts""",(key,lower,cutoff))
            groups={}
            for ts,o,h,l,c,v in rows:
                t=ts//step*step
                if t>=cutoff:continue
                b=groups.get(t)
                if b is None:
                    groups[t]=dict(time=t,open=o,high=h,low=l,close=c,volume=v,
                        delta=None,unknown=None,footprint=[],source="historical",
                        session="Candle archive",archive_only=True,backfill_minutes=1,
                        captured_minutes=0,backfill_volume=v)
                else:
                    b["high"]=max(b["high"],h)
                    b["low"]=min(b["low"],l)
                    b["close"]=c
                    b["volume"]+=v
                    b["backfill_minutes"]+=1
                    b["backfill_volume"]+=v
            extra=list(groups.values())
            self.cache[cache_key]=(sig,time.monotonic(),extra)
        # Keep all metrics and current bars intact; archive rows only change chart display.
        snapshot["bars"]=[dict(b,footprint=[]) for b in extra]+bars
        snapshot["archive_chart_bars"]=len(extra)
        snapshot["chart_history_start"]=START
        snapshot["reference_chart_bars"]=sum(b.get("source")=="historical" for b in snapshot["bars"])
        if extra:
            snapshot["reference_status"]=snapshot.get("reference_status","")+" | Chart archive from Dec 1 (OHLCV only); profile scope unchanged"
        return snapshot
