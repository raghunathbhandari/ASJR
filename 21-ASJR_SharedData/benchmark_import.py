"""Offline WAL fixture, not a VPS or broker benchmark."""
import json
import sqlite3
import tempfile
import time
from pathlib import Path
from .collector import Collector
from .live_writer import LiveTickWriter, SQL

def percentile(values):
    values=sorted(values)
    return round(values[(95*len(values)+99)//100-1],4)

def main():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);watch=root/"watch.csv";watch.write_text("ticker\nCOHR\n")
        c=Collector(watch,root/"runtime",demo=True)
        try:
            rows=[(c.run_id,"COHR","trade",i,time.time(),100,1,None,None,None,None,"unknown","","") for i in range(4000)]
            inline=[]
            for i,row in enumerate(rows):
                begin=time.perf_counter()
                c.db.execute(SQL,row)
                if (i+1)%512==0:c.db.commit()
                inline.append((time.perf_counter()-begin)*1000)
            c.db.commit()
            w=LiveTickWriter(c.runtime/"ticks.sqlite",run_id=c.run_id+1)
            w.start();queued=[]
            try:
                # Separate history transaction holds the SQLite writer slot briefly.
                c.db.execute("BEGIN IMMEDIATE")
                for row in rows:
                    begin=time.perf_counter();w.enqueue((c.run_id+1,*row[1:]));queued.append((time.perf_counter()-begin)*1000)
                c.db.rollback()
            finally:w.close()
            n=c.db.execute("SELECT count(*) FROM ticks WHERE run_id=?",(c.run_id+1,)).fetchone()[0]
            assert n==len(rows)==w.metrics()["committed"]
            print("SHARED_IMPORT_FIXTURE "+json.dumps(dict(records=n,inline_insert_p95_ms=percentile(inline),enqueue_p95_ms=percentile(queued),writer=w.metrics(),scope="synthetic enqueue/SQLite only; inline periodic commits; not full callback or production latency")))
        finally:c.close()

if __name__=="__main__":main()
