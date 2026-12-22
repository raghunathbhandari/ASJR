"""Bounded structured health reports; private GitHub destination only.

Never read raw logs, environment credentials, account/order data or market prices.
The publisher is independent of the watchdog and cannot modify the code repo.
"""
import argparse
import base64
import fcntl
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.parse import urlencode
from pathlib import Path
from diagnostics import RUNTIME

LATEST=RUNTIME/"incident_report.json"
CONFIG=RUNTIME/"incident_report_repo"
PUBLISHED=RUNTIME/"incident_report_published.json"
GIT_PATH="ASJR_OrderFlow/health/latest.json"
STATUSES={"PASS","WARN","FAIL","UNKNOWN","SKIP"}
NAMES={"Disk","RAM","CPU load","Runtime","Gateway process","BOT process","Other BOT/probe","Xvfb display","Port 4002","Port 8765","Optional port 7497","Optional port 8766","Optional port 8767","Tailscale","Web API","Collector task","IBKR maintenance","IBKR API","SQLite","Watchlist","Streams","Backfill","IBKR events","Paper execution","Order journal","Chart API","Runtime checks","V2 workspace"}
EXTRA={"IBKR upgrade","Resource guard"}
REPO_RE=r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}"
# Only recognized diagnostic messages; do not pass arbitrary server error bodies.
SAFE_EVIDENCE=[
    r"\d+(?:\.\d+)?% used(?:; \d+(?:\.\d+)? GiB free)?",
    r"1m load \d+(?:\.\d+)? / \d+ CPUs",
    r"(?:Non-loopback bind; )?(?:IBKR Java|OrderFlow Python|other process|unverified)(?:, (?:IBKR Java|OrderFlow Python|other process|unverified))*",
    r"Current-time response; collector (?:CONNECTED|CONNECTING|DISCONNECTED|ERROR|IBKR_ERROR|DEMO|STARTING|UNKNOWN)",
    r"Collector (?:CONNECTED|CONNECTING|DISCONNECTED|ERROR|IBKR_ERROR|DEMO|STARTING|UNKNOWN); no connected client",
    r"Existing connection current-time request failed",
    r"\d/2 subscriptions",r"IBKR code \d{1,6}",
    r"Recent codes: (?:\d{1,6}(?:,\d{1,6})*|none in buffer)",
    r"\d+ unresolved request\(s\)",
    r"Worker active; (?:idle|[A-Z0-9.]{1,10}); \d+ recent failure/retry events \(bounded\)",
    r"No fresh trade/quote; (?:age unknown|trade age \d+s)",
    r"(?:Scheduled IBKR maintenance running|Next scheduled IBKR maintenance) \| \d{2}/\d{2}/\d{4} \d{2}:\d{2} (?:GMT|BST) to \d{2}/\d{2}/\d{4} \d{2}:\d{2} (?:GMT|BST)",
    r"(?:Scheduled reset; collector (?:CONNECTED|CONNECTING|DISCONNECTED|ERROR|IBKR_ERROR|DEMO|STARTING|UNKNOWN); no probe|New imports paused) until \d{2}/\d{2}/\d{4} \d{2}:\d{2} (?:GMT|BST)",
    r"Diagnostic endpoint unavailable \([A-Za-z]{1,35}\)",
    r"(?:Disk usage >= 90%|RAM usage >= 85%|Sustained CPU load >= 85% of capacity|Resource measurements unavailable)",
]
FIXED=set([
"Disk usage unavailable","Memory unavailable","Load unavailable","Tick DB exists","Tick DB not found",
"Managed session/service present","No managed session detected","No known conflicting session","Display lock/socket present","No display lock","Not listening","Owner not visible","ss unavailable","Non-loopback bind; Owner not visible",
"Listening; inspect concurrent service","Not required","Service active; phone route not tested","Service not confirmed","Private diagnostic endpoint responding","Running","Missing/stopped","Demo mode; no broker",
"Read query succeeds; not integrity check","Read query failed","No reported reload error","Configuration reload error","No enabled desired streams","Demo stream","Contract/subscription error","Fresh trade and quote","Nominal closed hours; no fresh trade expected","Scheduled reset; subscription checks deferred",
"Recovery disabled or demo","Historical worker not running","Execution disabled","Existing paper connection ready","Paper connection not confirmed","Journal read unavailable","Last request OK","Last request ERROR","Not yet checked","No running dashboard client available for probe","Collector/DB/backfill/order state not tested",
"Code 2172: controlled upgrade required",
"V2 idle; no active viewer","V2 active stream sampling failed","V2 upstream feed unavailable","V2 demo; no broker data","V2 active stream not verified","V2 active streams receiving","V2 monitor unavailable"])
NAMES.add('Shared API Data Import')
FIXED.update({'Importer ready','Importer idle or paused','Importer stopped intentionally','Importer heartbeat missing or stale','Importer health evidence invalid','Live persistence fault','Live persistence backlog exceeds threshold','Historical worker stopped','IBKR port change requires operator verification','Unclean live persistence; coverage unverified','Importer not connected','Historical request failure','Importer stopped unexpectedly','Interrupted capture; coverage review required'})
def allowed_name(n):
    return isinstance(n,str) and (n in NAMES or n in EXTRA or re.fullmatch(r"Stream [A-Z0-9.]{1,10}",n))
def evidence(v):
    if not isinstance(v,str):return "Detail retained locally"
    v=re.sub(r" PID \d+","",v)
    if v in FIXED or any(re.fullmatch(p,v) for p in SAFE_EVIDENCE):return v
    return "Detail retained locally"
def read_json(path,default):
    try:return json.loads(path.read_text())
    except (OSError,ValueError):return default
def write_json(path,data):
    with tempfile.NamedTemporaryFile(mode="w",dir=path.parent,prefix=".incident-",delete=False) as out:
        os.chmod(out.name,0o600)
        json.dump(data,out,indent=2)
        name=out.name
    os.replace(name,path)
def stage(data,state,startup=None):
    """Latest numbered statuses plus bounded transitions, even without Git/Discord."""
    checks=[]
    for x in data.get("checks",[]):
        n,s=x.get("name"),x.get("status")
        if allowed_name(n) and s in STATUSES:
            checks.append({"step":len(checks)+1,"check":n,"status":s,"evidence":evidence(x.get("evidence"))})
    faults=sorted(k for k in state.get("faults",{}) if allowed_name(k))
    prev=read_json(LATEST,{})
    if not isinstance(prev,dict):prev={}
    history=prev.get("history",[])
    if not isinstance(history,list):history=[]
    overall=data.get("overall") if data.get("overall") in STATUSES else "UNKNOWN"
    when=state.get("last_check","")
    if not isinstance(when,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}",when):when="unknown"
    maintenance=bool(state.get("maintenance"))
    held=bool(state.get("held"))
    previous_checks={x.get("check"):x.get("status") for x in prev.get("checks",[]) if isinstance(x,dict)}
    changed=[x for x in checks if previous_checks.get(x["check"])!=x["status"]]
    if changed or faults!=prev.get("critical_issues") or maintenance!=prev.get("maintenance") or held!=prev.get("intentional_stop") or startup:
        event={"time_uk":when,"overall":overall,"critical_issues":faults,"changed_steps":changed,"maintenance":maintenance,"intentional_stop":held}
        if startup in ("gateway requested","gateway failed","bot requested","bot failed"):event["startup"]=startup
        history=(history+[event])[-50:]
    snapshot={"schema":1,"time_uk":when,"overall":overall,"maintenance":maintenance,
              "intentional_stop":held,"critical_issues":faults,"checks":checks,"history":history}
    write_json(LATEST,snapshot)
    return snapshot
def gh(*args,body=None):
    env=dict(os.environ,GH_PROMPT_DISABLED="1",GIT_TERMINAL_PROMPT="0")
    try:
        r=subprocess.run(["gh","api","--hostname","github.com",*args],input=json.dumps(body) if body is not None else "",
             capture_output=True,text=True,env=env,timeout=12,check=False)
        if r.returncode!=0:return None
        return json.loads(r.stdout)
    except (OSError,subprocess.TimeoutExpired,ValueError):return None
def private_repo(name):
    if not re.fullmatch(REPO_RE,name) or name.lower()=="raghunathbhandari/asjr":return None
    d=gh("repos/"+name)
    if not isinstance(d,dict) or d.get("private") is not True or d.get("visibility")!="private" or str(d.get("full_name","")).lower()!=name.lower():return None
    branch=d.get("default_branch")
    if not isinstance(branch,str) or not re.fullmatch(r"[A-Za-z0-9._/-]{1,100}",branch):return None
    return branch
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def local_activity(params):
    url="http://127.0.0.1:8765/api/visual/activity?"+urlencode(params)
    opener=build_opener(NoRedirect(),ProxyHandler({}))
    with opener.open(url,timeout=2) as response:
        return json.loads(response.read(262145))

def checkpoint_key(data):
    # UTC buckets also handle the repeated hour at the BST/GMT transition.
    when=datetime.fromisoformat(data["time_uk"])
    if when.tzinfo is None:raise ValueError("Missing timezone")
    bucket=int(when.timestamp())//300
    return hashlib.sha256(json.dumps([data["history"],bucket],sort_keys=True).encode()).hexdigest()

def activity_summary(now=None,fetch=local_activity):
    """Read bounded, already-sanitized WebView events, never raw log files."""
    now=time.time() if now is None else now
    result={"status":"unavailable","window_seconds":300,"symbols":{}}
    try:
        first=fetch({"tab":"backfill"})
        stream=first["stream"]
        if not isinstance(stream,str) or not re.fullmatch(r"[a-f0-9]{32}",stream):return result
        cursor=0; rows=[]; truncated=False
        for _ in range(4):
            page=fetch({"tab":"backfill","stream":stream,"after":cursor})
            if page.get("reset") or page.get("stream")!=stream:return result
            batch=page["events"]
            if not isinstance(batch,list) or len(batch)>100:return result
            truncated=truncated or bool(page.get("truncated"))
            rows.extend(batch)
            new=page["cursor"]
            if type(new) is not int or new<cursor:return result
            if len(batch)<100 or new==cursor:break
            cursor=new
        else:truncated=True
        result["status"]="observed_bounded"
        result["buffer_truncated"]=truncated
        recent=[e for e in rows if isinstance(e,dict) and type(e.get("ts")) in (int,float) and now-300<=e["ts"]<=now]
        # A restart/eviction can remove earlier events. Counts are observations,
        # never a guarantee of complete request accounting.
        for e in recent:
            symbol=e.get("symbol","")
            if not isinstance(symbol,str) or not re.fullmatch(r"[A-Z0-9.]{1,10}",symbol):continue
            event=e.get("event");detail=e.get("detail","")
            if not isinstance(detail,str):continue
            detail=detail.removeprefix("OVERNIGHT · ")
            if event not in ("TICKFILL","FUTFILL","GAPFILL","REFFILL"):continue
            d=result["symbols"].setdefault(symbol,dict(tick_responses=0,quote_ticks_received=0,trade_ticks_received=0,
                candle_rows_accepted=0,candle_rows_received=0,schedule_responses=0,completed_windows=0,
                recovered_minutes_reported=0,observed_errors=0,observed_empty_retries=0,error_codes=[],_ms=[]))
            tick=re.fullmatch(r"(BID_ASK|TRADES) response ticks=(\d+) elapsed_ms=(\d+)",detail)
            bars=re.fullmatch(r"candles=(\d+) received=(\d+) elapsed_ms=(\d+)",detail)
            schedule=re.fullmatch(r"sessions=(\d+) elapsed_ms=(\d+)",detail)
            complete=re.fullmatch(r"window complete, recovered_minutes=(\d+)(?:, day=\d{4}-\d{2}-\d{2}, start=\d+)?",detail)
            err=re.fullmatch(r"(?:BID_ASK|TRADES|connect|history|schedule|rth|post|pre|overnight) request failed: code=(\d{1,6}) reason=(?:permission|pacing|different_ip|unsupported|no_data|timeout|connection|broker_error|local_error) elapsed_ms=\d+ retry_s=\d+",detail)
            if event=="TICKFILL" and tick:
                d["tick_responses"]+=1
                d["quote_ticks_received" if tick[1]=="BID_ASK" else "trade_ticks_received"]+=int(tick[2])
                d["_ms"].append(int(tick[3]))
            elif event=="FUTFILL" and bars:
                d["candle_rows_accepted"]+=int(bars[1]);d["candle_rows_received"]+=int(bars[2])
                d["_ms"].append(int(bars[3]))
            elif event=="FUTFILL" and schedule:
                d["schedule_responses"]+=1;d["_ms"].append(int(schedule[2]))
            elif event=="TICKFILL" and complete:
                d["completed_windows"]+=1;d["recovered_minutes_reported"]+=int(complete[1])
            elif err:
                d["observed_errors"]+=1
                if int(err[1]):d["error_codes"].append(int(err[1]))
            elif re.fullmatch(r"(?:BID_ASK|TRADES) empty/unverified; retry(?:_s=\d+ elapsed_ms=\d+)?",detail):
                d["observed_empty_retries"]+=1
        for d in result["symbols"].values():
            ms=d.pop("_ms")
            d["response_ms_mean"]=round(sum(ms)/len(ms),1) if ms else None
            d["response_ms_max"]=max(ms) if ms else None
            d["error_codes"]=sorted(set(d["error_codes"]))
    except (OSError,ValueError,KeyError,TypeError):
        return {"status":"unavailable","window_seconds":300,"symbols":{}}
    return result

def mes_job_progress(path=None):
    """Read only scheduled tick jobs for the current MES contract, not prices."""
    path=RUNTIME/"live"/"ticks.sqlite" if path is None else Path(path)
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
            row=db.execute("SELECT storage_key FROM future_contracts WHERE root='MES'").fetchone()
            if not row:return {"status":"unavailable"}
            if not re.fullmatch(r"FUT:MES:\d+",row[0]):return {"status":"unavailable"}
            rows=db.execute("""SELECT day,kind,count(*),sum(CASE WHEN done=1 THEN 1 ELSE 0 END)
                FROM gap_tick_jobs WHERE symbol=? AND day IN
                (SELECT DISTINCT day FROM gap_tick_jobs WHERE symbol=? ORDER BY day DESC LIMIT 2)
                GROUP BY day,kind ORDER BY day DESC,kind""",(row[0],row[0])).fetchall()
            days={}
            for day,kind,total,done in rows:
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}",day) and kind in ("TRADES","BID_ASK"):
                    days.setdefault(day,{})[kind]={"scheduled_windows":total,"completed_windows":done,"pending_windows":total-done}
            return {"status":"scheduled_jobs_only","days":days}
    except (OSError,sqlite3.Error,TypeError,ValueError):return {"status":"unavailable"}

def publish(force=False):
    try:
        if CONFIG.is_symlink() or CONFIG.stat().st_mode&0o077:return False
        name=CONFIG.read_text().strip()
    except OSError:
        print("GIT REPORT | private destination not configured");return False
    data=read_json(LATEST,None)
    if not isinstance(data,dict) or data.get("schema")!=1:
        print("GIT REPORT | no watchdog snapshot");return False
    # Publish incidents/status changes plus a checkpoint for each five-minute
    # snapshot bucket. The existing one-minute timer retries failed uploads.
    try:key=checkpoint_key(data)
    except (KeyError,TypeError,ValueError):
        print("GIT REPORT | invalid snapshot time");return False
    age=time.time()-datetime.fromisoformat(data["time_uk"]).timestamp()
    if age>180 or age< -30:
        print("GIT REPORT | stale watchdog snapshot; no upload");return False
    last=read_json(PUBLISHED,{})
    if not force and isinstance(last,dict) and last.get("repo")==name and last.get("key")==key:
        print("GIT REPORT | no new status change");return True
    branch=private_repo(name)
    if not branch:
        print("GIT REPORT | refused: private repository and authentication not verified");return False
    data=dict(data)
    data["activity_observed_5min"]=activity_summary()
    data["mes_tick_job_progress"]=mes_job_progress()
    data["published_at_utc"]=datetime.now(timezone.utc).isoformat(timespec="seconds")
    endpoint="repos/"+name+"/contents/"+GIT_PATH
    from urllib.parse import quote
    old=gh(endpoint+"?ref="+quote(branch,safe=""))
    body={"message":"ASJR health status "+data["time_uk"],"branch":branch,
          "content":base64.b64encode(json.dumps(data,indent=2).encode()).decode()}
    if isinstance(old,dict) and re.fullmatch(r"[a-f0-9]{40}",str(old.get("sha",""))):body["sha"]=old["sha"]
    # No force or worktree operation. Existing concurrent updates are rejected by SHA.
    if not gh("--method","PUT",endpoint,"--input","-",body=body):
        print("GIT REPORT | upload failed; retry on next cycle");return False
    write_json(PUBLISHED,{"repo":name,"key":key})
    print("GIT REPORT | private diagnostic report published");return True
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--configure",action="store_true")
    p.add_argument("--force",action="store_true")
    p.add_argument("--show",action="store_true")
    a=p.parse_args()
    RUNTIME.mkdir(mode=0o700,parents=True,exist_ok=True)
    if a.show:
        d=read_json(LATEST,None)
        if not d:print("No watchdog snapshot yet");return 1
        print(d["time_uk"]+" | "+d["overall"])
        for x in d["checks"]:print(f"{x['step']:02d} | {x['status']} | {x['check']} | {x['evidence']}")
        return 0
    with (RUNTIME/"incident_publish.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:print("GIT REPORT | busy");return 1
        if a.configure:
            name=input("Dedicated PRIVATE GitHub repository (owner/name): ").strip()
            if not private_repo(name):print("GIT REPORT | refused; private repository/authentication not verified");return 1
            with tempfile.NamedTemporaryFile(mode="w",dir=RUNTIME,prefix=".incident-repo-",delete=False) as out:
                os.chmod(out.name,0o600);out.write(name+"\n");tmp=out.name
            os.replace(tmp,CONFIG)
            print("GIT REPORT | private destination verified");return 0
        return 0 if publish(a.force) else 1
if __name__=="__main__":raise SystemExit(main())
