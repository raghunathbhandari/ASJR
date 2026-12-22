"""One-shot, allowlisted recovery. No orders, destructive cleanup or arbitrary shell."""
import argparse
import asyncio
import fcntl
import json
import logging
import os
from pathlib import Path
import time
import urllib.request
from diagnostics import ROOT,RUNTIME,report,command,port_rows,format_report
from maintenance import active
from resource_guard import GUARD

LOG=logging.getLogger("orderflow")
URL="http://127.0.0.1:8765"
LOG_PATH=RUNTIME/"recovery.log"

def result(code,status,detail):
    return dict(code=code,status=status,detail=detail)

def lookup(data,name):
    return next((x for x in data["checks"] if x["name"]==name),{})
def bad(data,name):
    return lookup(data,name).get("status") in ("FAIL","WARN","UNKNOWN")
def failed(data,name):
    return lookup(data,name).get("status")=="FAIL"
def local_api(path,payload=None,timeout=8):
    req=urllib.request.Request(URL+path, data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type":"application/json","Origin":URL} if payload is not None else {})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=timeout) as r:
        return json.load(r)
def firewall_check():
    code,zones=command("firewall-cmd","--get-active-zones",timeout=3)
    if code!=0:return result("R05","MANUAL","Firewall zone check unavailable; verify host and provider firewall")
    names=[l.strip() for l in zones.splitlines() if l and not l[0].isspace() and len(l.split())==1]
    if not names:return result("R05","MANUAL","No active firewalld zones found; external exposure not verified")
    opened=False;unknown=False
    for zone in names:
        code,_=command("firewall-cmd","--zone="+zone,"--query-port=4002/tcp",timeout=3)
        if code==0:opened=True
        elif code!=1:unknown=True
    return result("R05","MANUAL",("Explicit 4002/tcp allowance detected" if opened else "Port rule check inconclusive" if unknown else "No explicit 4002/tcp allowance in active zones")+"; review zone targets, rich rules and provider firewall")
def append_log(items):
    try:
        RUNTIME.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd=os.open(LOG_PATH,os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"a") as out:
            from datetime import datetime
            from zoneinfo import ZoneInfo
            stamp=datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
            for x in items:out.write(stamp+" | "+x["code"]+" | "+x["status"]+" | "+x["detail"]+"\n")
    except OSError:pass

async def runtime_resolve(c,visual,task,events,chart_health):
    """Runs within server event loop; all broker actions serialized with existing lock."""
    items=[]
    reason=GUARD.sample()
    items.append(result("R01/R02/R03","DEFERRED" if reason else "OK",reason or "Resource guard allows imports; no files deleted"))
    if active():
        items.append(result("R10","DEFERRED","Scheduled maintenance; broker actions paused"))
    else:
        ib=getattr(c,"ib",None)
        if not ib or not ib.isConnected():
            items.append(result("R09","DEFERRED","Existing collector reconnect loop handles recovery; no duplicate client"))
        elif c.state=="CONNECTED":
            # The collector owns all subscriptions; never manually duplicate them.
            incomplete=any(len(c.active.get(s,(None,[]))[1])<2 for s in c.desired())
            if incomplete:
                items.append(result("R13","DEFERRED","Existing paced subscription loop continues; recheck after 16-second interval"))
            else:items.append(result("R13","OK","All desired symbols have both subscription requests; freshness separate"))
        else:items.append(result("R09","DEFERRED","Collector not ready; existing reconnect loop continues"))
        if visual and visual.enabled:
            try:
                # get() performs existing positive-evidence reconciliation under lock;
                # it does not submit/cancel/modify orders.
                state=await asyncio.wait_for(visual.get("MES"),32)
                if state.get("connected"):
                    n=visual.db.execute("SELECT count(*) FROM requests WHERE state IN ('sending','uncertain','pending')").fetchone()[0]
                    items.append(result("R16","OK","Paper account connection and broker state verified"))
                    items.append(result("R17","MANUAL" if n else "OK",f"{n} unresolved requests after reconciliation; never resend" if n else "No unresolved journal requests"))
                else:items.append(result("R16/R17","MANUAL","Paper reconciliation unavailable; journal retained"))
            except Exception:
                items.append(result("R16/R17","MANUAL","Paper reconciliation timed out or failed; journal retained"))
    if getattr(c,"gapfill",None):
        gt=getattr(c,"gap_task",None)
        items.append(result("R14","DEFERRED" if active() or reason else "OK" if gt and not gt.done() else "MANUAL",
                            "Imports paused" if active() or reason else "Existing checkpoint/retry worker running" if gt and not gt.done() else "Worker stopped; inspect logs; no destructive restart"))
    try:
        c.db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
        items.append(result("R15","OK","SQLite read succeeds"))
    except Exception:items.append(result("R15","MANUAL","SQLite read failed; preserve database and inspect storage/lock"))
    try:
        s=c.snapshot(c.selected,5)
        if not isinstance(s.get("bars"),list):raise ValueError("Missing bars")
        chart_health.update(status="OK",last_success=time.time())
        items.append(result("R18","OK","Fresh selected-chart snapshot computed"))
    except Exception:
        chart_health["status"]="ERROR"
        items.append(result("R18","MANUAL","Chart snapshot failed; inspect application log"))
    for x in items:events.add("health","SYSTEM","RECOVERY",x["code"]+" | "+x["status"]+" | "+x["detail"])
    return items

def resolve(allow_start=True):
    RUNTIME.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (RUNTIME/"resolve.lock").open("a") as lock:
        try:fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return {"actions":[result("RESOLVE","BUSY","Another recovery is running")],"after":None}
        before=report();items=[]
        if any((RUNTIME/'live'/n).exists() for n in ('enable_shared_import_v2','shared_import_pilot_approval.json','shared_import_port_hold','shared_live_writer_unclean','shared_import_coverage_hold.json')):
            allow_start=False
            items.append(result('SHARED','MANUAL','Shared import pilot or coverage hold; automatic startup refused'))
        # Missing managed processes only; never restart or kill a running one.
        if bad(before,"Port 4002"):items.append(firewall_check())
        if bad(before,"Port 8765") and lookup(before,"Port 8765").get("evidence")!="Not listening":
            items.append(result("R06","MANUAL","Inspect port owner; no process killed"))
        safe_disk=lookup(before,"Disk").get("status")=="PASS"
        no_conflict=lookup(before,"Other BOT/probe").get("status")=="PASS"
        if not active() and allow_start and safe_disk and no_conflict and failed(before,"Gateway process") and lookup(before,"Port 4002").get("evidence")=="Not listening" and lookup(before,"Xvfb display").get("evidence")=="No display lock":
            code,_=command("/bin/bash",str(ROOT/"gateway.sh"),"start",timeout=20)
            items.append(result("R04","ATTEMPTED" if code==0 else "MANUAL","Gateway start requested; authentication/API not yet verified" if code==0 else "Gateway start refused/failed; inspect private log"))
        elif failed(before,"Gateway process") or failed(before,"Port 4002"):
            items.append(result("R04","MANUAL","Gateway startup prerequisites not verified; no restart"))
        if active():items.append(result("R10","DEFERRED","Scheduled maintenance; broker startup deferred"))
        ports=port_rows()
        gateway_ok=ports is not None and any(k=="IBKR Java" for _,owners in ports.get(4002,[]) for k,_ in owners) and all(k=="IBKR Java" for _,owners in ports.get(4002,[]) for k,_ in owners)
        if allow_start and not active() and safe_disk and no_conflict and failed(before,"BOT process") and ports is not None and not ports.get(8765) and gateway_ok:
            code,_=command("/bin/bash",str(ROOT/"bot.sh"),"start",timeout=20)
            items.append(result("R07","ATTEMPTED" if code==0 else "MANUAL","BOT start requested; verify below" if code==0 else "BOT start refused/failed; inspect private log"))
        elif failed(before,"BOT process"):items.append(result("R07","MANUAL","Safe BOT startup prerequisites not verified"))
        elif failed(before,"Web API"):items.append(result("R08","MANUAL","Existing BOT may be frozen or old version; no blind restart while orders may exist"))
        if bad(before,"Disk"):items.append(result("R03","MANUAL","Resource guard pauses imports at critical threshold; review log rotation/retention; no data deleted"))
        if bad(before,"RAM") or bad(before,"CPU load"):items.append(result("R01/R02","DEFERRED","Resource guard throttles imports at configured thresholds; no arbitrary process kill or cache purge"))
        if bad(before,"Tailscale"):items.append(result("R19","MANUAL","Check configured tailnet service and proxy; no network change from remote session"))
        codes=lookup(before,"IBKR events").get("evidence","")
        if "2172" in codes:items.append(result("R20","MANUAL","IBKR 2172: application version will be desupported; controlled upgrade required"))
        if any(v in codes for v in ("10197","10189","326")):items.append(result("R12","MANUAL","Competing session/client or subscription error; inspect IBKR code; no session terminated"))
        if failed(before,"IBKR API"):items.append(result("R09/R11","DEFERRED","Existing collector reconnect loop; inspect login/2FA if failure persists"))
        if not active():
            try:
                r=local_api("/api/recovery/runtime",{},timeout=45)
                if r.get("kind")!="ASJR recovery" or not isinstance(r.get("actions"),list):raise ValueError("Invalid recovery response")
                items.extend(r["actions"])
            except Exception:items.append(result("R09/R13-R18","MANUAL","Runtime recovery unavailable; restore web API first"))
        else:items.append(result("R09/R13-R18","DEFERRED","Broker maintenance; runtime recovery deferred"))
        after=report()
        append_log(items)
        return {"actions":items,"after":after}

def cli():
    p=argparse.ArgumentParser()
    p.add_argument("--compact",action="store_true")
    a=p.parse_args()
    r=resolve()
    print("ASJR RESOLVE & RECHECK")
    for x in r["actions"]:print(x["code"]+" | "+x["status"]+" | "+x["detail"])
    if r["after"]:
        print("RECHECK | "+r["after"]["overall"]+" | "+r["after"]["time"])
        for x in r["after"]["checks"]:
            if x["status"] in ("FAIL","WARN","UNKNOWN"):print(x["status"]+" | "+x["name"]+" | "+x["evidence"])
    print("No order sent; no unknown process killed; no data deleted.")
    return 2 if not r["after"] or r["after"]["overall"]=="FAIL" else 0
if __name__=="__main__":raise SystemExit(cli())
