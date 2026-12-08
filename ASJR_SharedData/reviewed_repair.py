"""Reviewed replacement overlay for stopped-owner restore, not raw mutation.

No code creates an approval, archives/clears a hold, or starts an owner.
The original captured tape is preserved. Replacement records bind to private
archived scope/hold evidence and the exact effective projection fingerprint.
"""
import hashlib
import heapq
import json
import math
import re
import time
from pathlib import Path
from .health import COVERAGE_HOLD
from .repair_scope import SCOPE,private_bytes,parse_scope
from .repair_projection import replacement

REVIEWED="shared_import_reviewed_repairs.json"
MAX_MINUTES=32
MAX_PRINTS=100000

def sha(raw):return hashlib.sha256(raw).hexdigest()

def archive_path(root,kind,digest):
    if not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest):
        raise ValueError("Invalid evidence digest")
    return Path(root)/f"shared_import_reviewed_{kind}_{digest}.json"

def within(scopes,key,day,minute):
    return any(k==key and d==day and a<=minute<b for k,d,a,b in scopes)

def project_record(runtime,key,day,minute,bin_cents,big_size,now=None):
    root=Path(runtime);now=time.time() if now is None else now
    hold=private_bytes(root/COVERAGE_HOLD);scope=private_bytes(root/SCOPE)
    if not within(parse_scope(scope,hold,now),key,day,minute):
        raise ValueError("Minute not in reviewed scope")
    result=replacement(root,key,day,minute,bin_cents,big_size,now=now)
    if result["status"]=="REVIEW_REQUIRED":
        result["proposed_record"]=dict(key=key,day=day,minute=minute,bin_cents=bin_cents,big_size=float(big_size),
            evidence_sha256=result["evidence_sha256"],hold_sha256=sha(hold),scope_sha256=sha(scope))
    return result

def load_reviewed(runtime,now=None):
    root=Path(runtime);path=root/REVIEWED
    if not path.exists() and not path.is_symlink():return {}
    now=time.time() if now is None else now
    data=json.loads(private_bytes(path))
    if not isinstance(data,dict) or data.get("format")!=1 or data.get("reviewed") is not True:
        raise ValueError("Reviewed replacement manifest required")
    entries=data.get("entries")
    if not isinstance(entries,list) or not 1<=len(entries)<=MAX_MINUTES:
        raise ValueError("Reviewed replacement minute budget exceeded")
    out={};archives={};count=0
    for entry in entries:
        if not isinstance(entry,dict):raise ValueError("Invalid replacement record")
        key,day,minute,bin_cents,big_size,evidence,hold_hash,scope_hash=(entry.get(k) for k in
            ("key","day","minute","bin_cents","big_size","evidence_sha256","hold_sha256","scope_sha256"))
        if (not isinstance(key,str) or not isinstance(day,str) or type(minute) is not int or minute%60
                or minute+60>now or type(bin_cents) is not int or bin_cents<=0
                or type(big_size) not in (int,float) or not math.isfinite(big_size) or big_size<=0
                or not isinstance(evidence,str) or not re.fullmatch(r"[0-9a-f]{64}",evidence)):
            raise ValueError("Invalid replacement record")
        hold_path=archive_path(root,"hold",hold_hash);scope_path=archive_path(root,"scope",scope_hash)
        pair=(hold_hash,scope_hash)
        if pair not in archives:
            hold=private_bytes(hold_path);scope=private_bytes(scope_path)
            if sha(hold)!=hold_hash or sha(scope)!=scope_hash:raise ValueError("Archived repair evidence changed")
            archives[pair]=parse_scope(scope,hold,now)
        if not within(archives[pair],key,day,minute) or (key,minute) in out:
            raise ValueError("Replacement outside reviewed scope or duplicate")
        result=replacement(root,key,day,minute,bin_cents,big_size,now=now,include_prints=True)
        if result["status"]!="REVIEW_REQUIRED" or result.get("evidence_sha256")!=evidence:
            raise ValueError("Reviewed replacement evidence changed")
        prints=result["prints"];count+=len(prints)
        if count>MAX_PRINTS:raise ValueError("Reviewed replacement print budget exceeded")
        out[(key,minute)]=(day,bin_cents,float(big_size),prints)
    return out

def restore_rows(rows,records,key,start,stop,flow):
    """Yield one chronological stream with each reviewed minute replaced once."""
    selected={minute:record for (storage,minute),record in records.items() if storage==key and start<=minute<stop}
    if not selected:return rows,set()
    for minute,(day,bin_cents,big_size,_) in selected.items():
        if flow.day_fn(minute)!=day or (flow.bin_cents,float(flow.big_size))!=(bin_cents,big_size):
            raise ValueError("Reviewed replacement settings mismatch")
    captured=(row for row in rows if row[1]//60*60 not in selected)
    recovered=((None,*print_row) for minute in sorted(selected) for print_row in selected[minute][3])
    return heapq.merge(captured,recovered,key=lambda row:row[1]),set(selected)

def annotate(state,flow,minutes):
    repaired=getattr(flow,"reviewed_repair_minutes",set())
    if not repaired:return state
    groups={}
    for minute in repaired:
        bucket=minute//(minutes*60)*(minutes*60)
        groups[bucket]=groups.get(bucket,0)+1
    state["reviewed_repair_minutes"]=len(repaired)
    state["repair_provenance"]="Reviewed historical replacement; exchange coverage not certified"
    for bar in state["bars"]:
        n=groups.get(bar["time"],0)
        if n:
            bar["reviewed_repair_minutes"]=n
            bar["source"]="historical" if minutes==1 else "mixed"
            if "captured_minutes" in bar:bar["captured_minutes"]=max(0,bar["captured_minutes"]-n)
    state["bubbles"]=[dict(b,source="reviewed historical repair") if b["time"]//60*60 in repaired else b for b in state["bubbles"]]
    return state
