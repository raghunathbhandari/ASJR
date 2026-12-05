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
from pathlib import Path
from diagnostics import RUNTIME

LATEST=RUNTIME/"incident_report.json"
CONFIG=RUNTIME/"incident_report_repo"
PUBLISHED=RUNTIME/"incident_report_published.json"
GIT_PATH="ASJR_OrderFlow/health/latest.json"
STATUSES={"PASS","WARN","FAIL","UNKNOWN","SKIP"}
NAMES={"Disk","RAM","CPU load","Runtime","Gateway process","BOT process","Other BOT/probe","Xvfb display","Port 4002","Port 8765","Optional port 7497","Optional port 8766","Optional port 8767","Tailscale","Web API","Collector task","IBKR maintenance","IBKR API","SQLite","Watchlist","Streams","Backfill","IBKR events","Paper execution","Order journal","Chart API","Runtime checks"}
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
"Code 2172: controlled upgrade required"])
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
def publish(force=False):
    try:
        if CONFIG.is_symlink() or CONFIG.stat().st_mode&0o077:return False
        name=CONFIG.read_text().strip()
    except OSError:
        print("GIT REPORT | private destination not configured");return False
    data=read_json(LATEST,None)
    if not isinstance(data,dict) or data.get("schema")!=1:
        print("GIT REPORT | no watchdog snapshot");return False
    # Publish incidents/status changes, plus at most one normal hourly checkpoint.
    key=hashlib.sha256(json.dumps([data["history"],data["time_uk"][:13]],sort_keys=True).encode()).hexdigest()
    last=read_json(PUBLISHED,{})
    if not force and isinstance(last,dict) and last.get("repo")==name and last.get("key")==key:
        print("GIT REPORT | no new status change");return True
    branch=private_repo(name)
    if not branch:
        print("GIT REPORT | refused: private repository and authentication not verified");return False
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
