"""Read-only unclean import evidence; never clears markers or modifies ticks."""
import argparse
import json
import sqlite3
import time
from pathlib import Path

def report(runtime):
    root=Path(runtime)
    marker=root/"shared_live_writer_unclean"
    hold=root/"shared_import_coverage_hold.json"
    coverage=None
    if hold.exists():
        try:
            with hold.open() as stream:raw=stream.read(16385)
            if len(raw)>16384:raise ValueError("oversize")
            coverage=json.loads(raw)
            if not isinstance(coverage,dict):raise ValueError("invalid")
        except (OSError,ValueError):coverage={"reason":"Invalid coverage hold; retain original evidence"}
    if not marker.exists():
        return {"status":"BLOCKED","coverage":"unverified","coverage_hold":coverage,"warning":"Review every affected stream; accepted timestamps are not durable commit proof"} if coverage is not None else {"status":"NO MARKER","coverage":"not certified"}
    try:data=json.loads(marker.read_text())
    except (OSError,ValueError):data={}
    run=data.get("run_id") if isinstance(data,dict) else None
    started=data.get("started") if isinstance(data,dict) else None
    result={"status":"BLOCKED","coverage":"unverified; no automatic repair or marker clearance",
            "warning":"Marker may belong to a running writer; verify stopped ownership before reconciliation"}
    if coverage is not None:result["coverage_hold"]=coverage
    if type(run) is not int or type(started) not in (int,float):
        result["reason"]="Legacy or invalid marker; affected run cannot be identified"
        return result
    db=sqlite3.connect((root/"ticks.sqlite").resolve().as_uri()+"?mode=ro",uri=True,timeout=2)
    try:
        rows=db.execute("""SELECT symbol,kind,count(*),min(ts),max(ts),max(received)
                    FROM ticks WHERE run_id=? GROUP BY symbol,kind ORDER BY symbol,kind""",(run,)).fetchall()
    finally:db.close()
    result.update(started_epoch=started,inspected_epoch=time.time(),
                  committed_streams=[dict(storage_key=s,kind=k,rows=n,first_ts=lo,last_ts=hi,
                      last_received=received,review_from_minute=hi//60*60) for s,k,n,lo,hi,received in rows],
                  reason="Review each stream's last committed minute through confirmed outage end, plus streams with no committed rows; partial live minutes cannot be assumed complete.")
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime",required=True)
    parser.add_argument("--review",nargs=6,metavar=("KEY","DAY","START","STOP","BIN","BIG"),
                        help="Read-only minute evidence; epoch seconds, explicit storage key and settings")
    parser.add_argument('--project',nargs=5,metavar=('KEY','DAY','MINUTE','BIN','BIG'),help='Read-only proposed replacement record within reviewed scope')
    args=parser.parse_args()
    if args.project:
        from .reviewed_repair import project_record
        key,day,minute,bin_cents,big=args.project
        data=project_record(args.runtime,key,day,int(minute),int(bin_cents),float(big))
    elif args.review:
        from .coverage_review import plan
        key,day,start,stop,bin_cents,big=args.review
        data=plan(args.runtime,key,day,int(start),int(stop),int(bin_cents),float(big))
    else:data=report(args.runtime)
    print(json.dumps(data,indent=2,allow_nan=False))
    return 0

if __name__=="__main__":raise SystemExit(main())
