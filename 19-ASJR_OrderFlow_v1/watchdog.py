"""Independent timer: diagnose, alert, guarded missing-service startup. No orders."""
import argparse
import fcntl
import json
import logging
import os
import re
import subprocess
import tempfile
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
from diagnostics import ROOT,RUNTIME,report,port_rows
from maintenance import active,schedule
from incident_report import stage as stage_incident

LOG=logging.getLogger("asjr.watchdog")
HOLD=RUNTIME/"watchdog_hold"
STATE=RUNTIME/"watchdog_state.json"
WEBHOOK=RUNTIME/"watchdog_discord_webhook"
HEARTBEAT=RUNTIME/"watchdog_heartbeat"
UK=ZoneInfo("Europe/London")
COOLDOWN=300
MAX_ATTEMPTS=3

def stamp():return datetime.now(UK).isoformat(timespec="seconds")
def load_state():
    try:
        d=json.loads(STATE.read_text())
        if isinstance(d,dict):return d
    except (OSError,ValueError):pass
    return {}
def save_state(data):
    with tempfile.NamedTemporaryFile(mode="w",dir=RUNTIME,prefix=".watchdog-",delete=False) as out:
        os.chmod(out.name,0o600)
        json.dump(data,out)
        name=out.name
    os.replace(name,STATE)
def private_url(path,pattern):
    try:
        if path.is_symlink() or path.stat().st_mode&0o077:return None
        v=path.read_text().strip()
        return v if re.fullmatch(pattern,v) else None
    except OSError:return None
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def request(url,payload=None,timeout=8):
    req=urllib.request.Request(url,data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type":"application/json","User-Agent":"ASJR-Watchdog/1"})
    with urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({})).open(req,timeout=timeout) as r:
        return 200<=r.status<300
def send_alert(message):
    url=private_url(WEBHOOK,r"https://(?:discord\.com|discordapp\.com)/api/webhooks/[0-9]+/[A-Za-z0-9_-]+")
    if not url:
        LOG.error("Discord alert not delivered: webhook not configured or invalid")
        return False
    try:return request(url,{"content":message[:1800],"allowed_mentions":{"parse":[]}})
    except Exception as exc:
        LOG.error("Discord delivery failed: %s",type(exc).__name__)
        return False
def heartbeat():
    url=private_url(HEARTBEAT,r"https://(?:hc-ping\.com|healthchecks\.io/ping)/[A-Za-z0-9_-]+")
    if not url:return
    try:
        if not request(url,timeout=5):LOG.warning("External heartbeat not accepted")
    except Exception as exc:LOG.warning("External heartbeat failed: %s",type(exc).__name__)
def fault_map(data,held=False,maintenance=False):
    faults={}
    for x in data.get("checks",[]):
        n,s,e=x["name"],x["status"],x["evidence"]
        broker=n in ("Gateway process","Port 4002","IBKR API","Paper execution","Backfill") or n.startswith("Stream ")
        if held and (broker or n in ("BOT process","Port 8765","Web API","Collector task","Chart API","Runtime checks","V2 workspace")):
            continue
        if maintenance and (n in ("IBKR API","Paper execution","Backfill","V2 workspace") or n.startswith("Stream ") or (broker and e in ("Not listening","No managed session detected"))):continue
        if s=="FAIL":faults[n]=e
        elif n=="Order journal" and s=="WARN":faults[n]=e+"; reconcile before trading"
        elif n=="IBKR events" and "2172" in e:faults["IBKR upgrade"]="Code 2172: controlled upgrade required"
        elif n=="Backfill" and s=="WARN" and ("RAM usage >=" in e or "Disk usage >=" in e or "Sustained CPU load" in e):
            faults["Resource guard"]=e
    return faults
def alert_changes(state,faults,now):
    old=state.get("delivered",{})
    opened=[k for k in faults if k not in old]
    closed=[k for k in old if k not in faults]
    if not opened and not closed:return
    if state.get("alert_failed") and now-state.get("last_alert_attempt",0)<60:return
    state["last_alert_attempt"]=now
    lines=["ASJR WATCHDOG | "+stamp()]
    if opened:
        lines.append("CRITICAL / ACTION REQUIRED")
        lines.extend("- "+k+": "+faults[k][:150] for k in opened)
    if closed:lines.append("Confirmed checks passed: "+", ".join(closed))
    if send_alert("\n".join(lines)):
        state["delivered"]=faults.copy()
        state["alert_failed"]=False
    else:state["alert_failed"]=True
def safe_start_candidate(data,held=False,maintenance=False):
    if held or maintenance:return None
    d={x["name"]:x for x in data.get("checks",[])}
    def status(n):return d.get(n,{}).get("status")
    def evidence(n):return d.get(n,{}).get("evidence")
    if status("Disk")!="PASS" or status("Other BOT/probe")!="PASS":return None
    if status("Gateway process")=="FAIL" and evidence("Port 4002")=="Not listening" and evidence("Xvfb display")=="No display lock":
        return "gateway"
    if status("BOT process")=="FAIL" and evidence("Port 8765")=="Not listening" and status("Gateway process")=="PASS":
        ports=port_rows()
        owners=[o for _,xs in (ports or {}).get(4002,[]) for o in xs]
        if owners and all(k=="IBKR Java" for k,_ in owners):return "bot"
    return None
def start_service(which):
    # Separate scope prevents newly created tmux server from being killed
    # when the watchdog oneshot exits. Existing lifecycle locks remain in use.
    if HOLD.exists() or active():return False
    script=ROOT/("gateway.sh" if which=="gateway" else "bot.sh")
    try:
        r=subprocess.run(["systemd-run","--scope","--quiet","--collect","/bin/bash",str(script),"start"],
            env=dict(os.environ,OF_WATCHDOG_START="1"),stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=25)
        return r.returncode==0
    except (OSError,subprocess.TimeoutExpired):return False
def cycle():
    RUNTIME.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (RUNTIME/"watchdog.lock").open("a") as lock:
        try:fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return
        state=load_state();now=time.time()
        held=HOLD.exists();maint=active();data=report()
        raw=fault_map(data,held,maint)
        counts={k:state.get("counts",{}).get(k,0)+1 for k in raw}
        state["counts"]=counts
        transient={"Web API","IBKR API","Collector task","Chart API","Runtime checks"}
        old=state.get("delivered",{})
        faults={k:v for k,v in raw.items() if k not in transient or counts[k]>=2 or k in old}
        rows={r["name"]:r["status"] for r in data["checks"]}
        # Unknown, skipped, disappeared or maintenance-suppressed checks do not
        # establish recovery. Upgrade notice requires operator verification.
        for k,v in old.items():
            if k not in faults and (rows.get(k)!="PASS" or k=="IBKR upgrade"):
                faults[k]=v
        alert_changes(state,faults,now)
        if state.get("maintenance")!=maint or state.get("held")!=held:
            LOG.info("%s | %s",schedule()["detail"],"Intentional stop; startup suspended" if held else "Automatic startup enabled")
        state.update(maintenance=maint,held=held)
        candidate=safe_start_candidate(data,held,maint)
        startup=None
        attempts=state.get("attempts",{})
        if rows.get("Gateway process")==rows.get("IBKR API")=="PASS":attempts.pop("gateway",None)
        if rows.get("BOT process")==rows.get("Web API")=="PASS":attempts.pop("bot",None)
        if candidate:
            rec=attempts.get(candidate,{"count":0,"last":0})
            if rec["count"]<MAX_ATTEMPTS and now-rec["last"]>=COOLDOWN:
                rec={"count":rec["count"]+1,"last":now}
                attempts[candidate]=rec;state["attempts"]=attempts;save_state(state)
                ok=start_service(candidate)
                startup=candidate+(" requested" if ok else " failed")
                LOG.warning("Startup %s attempt %d: %s; verify next cycle",candidate,rec["count"],"requested" if ok else "failed/refused")
            elif rec["count"]>=MAX_ATTEMPTS:LOG.warning("Startup budget exhausted for %s; manual intervention required",candidate)
        state.update(attempts=attempts,last_check=stamp(),overall=data["overall"],faults=faults)
        save_state(state)
        try:stage_incident(data,state,startup)
        except Exception as exc:LOG.warning("Incident snapshot failed: %s",type(exc).__name__)
        heartbeat()
        LOG.info("Health %s | %d active critical/action-required issues",data["overall"],len(faults))
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--test-alert",action="store_true")
    p.add_argument("--reset-budget",action="store_true")
    args=p.parse_args()
    logging.basicConfig(level=logging.INFO,format="%(message)s")
    if args.test_alert:return 0 if send_alert("ASJR WATCHDOG | "+stamp()+" | Test alert. No fault or order.") else 1
    if args.reset_budget:
        RUNTIME.mkdir(mode=0o700,parents=True,exist_ok=True)
        with (RUNTIME/"watchdog.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            state=load_state();state["attempts"]={};save_state(state)
        print("Watchdog startup retry budget reset; no service started")
        return 0
    cycle();return 0
if __name__=="__main__":
    # Same installed timer, same state/Discord delivery. No auto-start in pilot.
    import sys
    sys.path.insert(0,str(ROOT.parent))
    import incident_report
    from ASJR_SharedData.watchdog_adapter import install
    install(sys.modules[__name__],incident_report,RUNTIME/"live")
    raise SystemExit(main())
