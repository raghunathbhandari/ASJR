"""Read-only first-cutover readiness report for the existing VPS.

No order submission, restart, database write, new broker client, registry
creation or activation-marker mutation. Online checks are NOT authorization.
"""
from pathlib import Path
import json
import subprocess
import urllib.request
import urllib.error

ROOT=Path(__file__).resolve().parent.parent
RUNTIME=Path("/root/trading/ASJR_OrderFlow_runtime/live")
BASE="http://127.0.0.1:8765"
PRIMARY=("MES","COHR","MNQ")
HOLDS=("shared_import_port_hold","shared_live_writer_unclean",
       "shared_import_coverage_hold.json","shared_import_recovery_approval.json",
       "shared_import_reviewed_repairs.json")
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))

def api(path,payload=None):
    data=None if payload is None else json.dumps(payload).encode()
    request=urllib.request.Request(BASE+path,data=data,headers={
        "Origin":BASE,"Content-Type":"application/json","Accept":"application/json"})
    with opener.open(request,timeout=35) as response:
        result=json.loads(response.read(1024*1024))
    if not isinstance(result,dict):raise ValueError("Invalid API response")
    return result

def git(*args):
    return subprocess.run(["git",*args],cwd=ROOT,check=True,capture_output=True,
                          text=True,timeout=10).stdout.strip()

def plan(watch):
    """Use actual requested tick streams; preserve every saved extra symbol."""
    symbols=watch.get("watchlist")
    desired=watch.get("desired")
    enabled=watch.get("enabled")
    types=watch.get("futures")
    if not isinstance(symbols,list) or not isinstance(desired,list) or not isinstance(enabled,dict) or not isinstance(types,dict):
        raise ValueError("Watchlist state unavailable")
    if not all(isinstance(s,str) for s in symbols+desired) or len(set(symbols))!=len(symbols):
        raise ValueError("Invalid saved roster")
    active=[s for s in PRIMARY if s in desired]
    extra=[s for s in symbols if s not in PRIMARY]
    if len(active)>2 or any(s not in symbols for s in desired):raise ValueError("Unexpected requested streams")
    if any(s not in symbols for s in PRIMARY):raise ValueError("Review missing primary")
    if any(types.get(s) is True for s in extra):raise ValueError("Review non-primary futures before migration")
    if len(extra)>5:raise ValueError("Review secondary capacity before migration")
    return {"primary_enabled":active,"primary_disabled":[s for s in PRIMARY if s not in active],
            "secondary_saved":[{"symbol":s,"enabled":enabled.get(s) is not False} for s in extra],
            "note":"Secondary entries require broker qualification; preserve legacy watchlist. No migration performed."}

def main():
    blockers=[]
    def check(name,fn):
        try:return fn()
        except Exception as exc:
            blockers.append(name+" unavailable ("+type(exc).__name__+")")
            return None
    head=check("Git",lambda:git("rev-parse","HEAD"))
    if head:print("SOURCE |",head)
    dirty=check("Tracked source",lambda:git("status","--porcelain","--untracked-files=no"))
    if dirty:blockers.append("Tracked source changes present")
    release=check("Running version",lambda:api("/api/v2/version"))
    if release:print("RUNNING |",release.get("version"),release.get("commit"))
    multi=check("Ticker service",lambda:api("/api/v2/tickers"))
    if multi and multi.get("available") is True:
        print("ACTIVE | shared ticker service responding")
        return 0
    print("SECONDARY | not active or not verified")
    for name in HOLDS:
        path=RUNTIME/name
        if path.exists() or path.is_symlink():blockers.append("Existing hold/review marker: "+name)
    for name in ("enable_shared_import_v2","shared_import_pilot_approval.json","multi_ticker_registry.json"):
        path=RUNTIME/name
        if path.exists() or path.is_symlink():blockers.append("Existing shared configuration; review before first cutover: "+name)
    if not (RUNTIME/"ticks.sqlite").is_file():blockers.append("Existing tick database missing")
    watch=check("Watchlist",lambda:api("/api/watchlist"))
    if watch is not None:
        migration=check("Migration plan",lambda:plan(watch))
        if migration:print("PLAN |",json.dumps(migration,sort_keys=True))
    paper=check("PAPER reconciliation",lambda:api("/api/v2/trading-mode/validate",{"mode":"PAPER"}))
    if paper:
        counts={k:paper.get(k) for k in ("positions","working_orders","unresolved")}
        print("PAPER |",json.dumps({"verified":paper.get("account_verified") is True,**counts}))
        if paper.get("valid") is not True or paper.get("account_verified") is not True or any(type(v) is not int or v!=0 for v in counts.values()):
            blockers.append("Positive flat PAPER account, zero working orders and zero unresolved requests required")
    health=check("Health",lambda:api("/api/diagnostics",{}))
    if health:
        rows=health.get("checks",[])
        if not isinstance(rows,list):blockers.append("Invalid diagnostic checks")
        else:
            by={r.get("name"):r for r in rows if isinstance(r,dict)}
            for name in ("IBKR maintenance","Collector task","IBKR API","SQLite","Paper execution","Order journal"):
                if by.get(name,{}).get("status")!="PASS":blockers.append(name+" not verified PASS")
            for name,r in by.items():
                if r.get("status") in ("FAIL","UNKNOWN") and name not in ("IBKR maintenance","Collector task","IBKR API","SQLite","Paper execution","Order journal"):
                    blockers.append(str(name)+" "+r["status"])
    if blockers:
        for b in dict.fromkeys(blockers):print("BLOCKED |",b)
    else:
        print("ONLINE CHECKS PASS | stopped-owner, backup, coverage, exact CI and historical cooldown review still required")
    print("NO ACTIVATION | no runtime changes; use reviewed one-time shared cutover")
    return 1 if blockers else 0

if __name__=="__main__":
    raise SystemExit(main())
