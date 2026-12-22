"""First shared-import PAPER test cutover, one VPS operation.

Preserves existing PAPER execution; does not submit orders or clear holds. Existing startup.select
remains authoritative. Operator attests the coverage/watchdog/CI evidence
that cannot be established automatically. Never automatically roll back.
"""
import argparse
import asyncio
import fcntl
import os
import re
import shutil
import sqlite3
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

from .secondary_activation_check import ROOT, RUNTIME, BASE, opener, api, git, plan, HOLDS
from .startup import owner_lease, checked_commit, select, REQUIRED, APPROVAL
from .health import ENABLE, atomic_json
from .ticker_registry import Registry, RegistryStore, PrimaryTicker, QualifiedStock, PRIMARY
from .maintenance import active as maintenance_active

PAPER="enable_mckv2_paper_execution"
WATCH="TodayWatchlist.csv"
HISTORY="historical_import.lock"
DOCS={"ASJR_OrderFlow_v2/README.md","ASJR_OrderFlow_v2/docs/14_DEVELOPMENT_PROGRESS.md",
      "ASJR_SharedData/SESSION_HANDOVER.md","ASJR_SharedData/CUTOVER.md"}

def require(condition,message):
    if not condition:raise RuntimeError(message)

def run(*args,timeout=15):
    return subprocess.run(args,cwd=ROOT,check=True,capture_output=True,text=True,timeout=timeout).stdout.strip()

def evidence(ci_commit):
    actual=checked_commit()
    require(re.fullmatch(r"[a-f0-9]{40}",ci_commit),"Exact successful CI commit required")
    run("git","merge-base","--is-ancestor",ci_commit,actual)
    require(set(git("diff","--name-only",ci_commit,actual).splitlines())<=DOCS,
            "Deployed code differs from reviewed CI")
    return actual

def markers():
    for name in (*HOLDS,ENABLE,APPROVAL,"multi_ticker_registry.json","secondary_candle_persistence_hold.json"):
        require(not os.path.lexists(RUNTIME/name),"Existing hold or configuration: "+name)
    for name in (WATCH,"ticks.sqlite",HISTORY,PAPER,"enable_mckv2_preview"):
        p=RUNTIME/name
        require(p.is_file() and not p.is_symlink(),"Required private runtime file missing or invalid: "+name)

def probe_chart():
    # Successful HTTP response is enough for the existing chart health check;
    # avoid decoding an arbitrarily large full footprint snapshot.
    with opener.open(BASE+"/api/state?symbol=MES&minutes=5&view=v2",timeout=35) as response:
        require(response.status==200,"Chart endpoint did not respond successfully")

def paper_verified(p):
    return (p.get("valid") is True and p.get("account_verified") is True and
            all(type(p.get(k)) is int and p[k]==0 for k in ("positions","working_orders","unresolved")))

def check_health(rows):
    # A running legacy history worker with recent bounded retries is not an
    # ownership or integrity failure. The stopped-owner and 600s handoff gates
    # still apply. Do not accept resource-guard, maintenance or failed workers.
    backfill=rows.get("Backfill",{})
    bounded_retry=(backfill.get("status")=="WARN" and
                   re.fullmatch(r"Worker active; (?:idle|[A-Z0-9.]{1,10}); [1-9][0-9]* recent failure/retry events \(bounded\)",
                                backfill.get("evidence","")) is not None)
    allowed_warnings={"Port 4002","IBKR events"}
    shared=rows.get("Shared API Data Import",{})
    if shared.get("status")=="WARN" and shared.get("evidence")=="Capture resumed; historical gap unverified":
        allowed_warnings.add("Shared API Data Import")
    if bounded_retry:
        allowed_warnings.add("Backfill")
        print("REVIEW | Backfill | "+backfill["evidence"],flush=True)
    for n in ("Disk","RAM","CPU load","Runtime","Gateway process","BOT process","Other BOT/probe",
              "Port 8765","Web API","IBKR maintenance","Collector task","IBKR API","SQLite",
              "Watchlist","Backfill","Paper execution","Order journal","Chart API"):
        r=rows.get(n,{})
        require(r.get("status")=="PASS" or (n=="Backfill" and bounded_retry),
                "Health not verified: "+n+" | "+str(r.get("status","MISSING"))+" | "+str(r.get("evidence","")))
    for n,r in rows.items():
        require(r["status"] not in ("FAIL","UNKNOWN"),"Health blocker: "+n+" | "+str(r.get("evidence","")))
        require(r["status"]!="WARN" or n in allowed_warnings,
                "Review health warning: "+n+" | "+str(r.get("evidence","")))

def online():
    probe_chart()
    current=api("/api/v2/tickers")
    require(current.get("available") is False,"Not a first shared cutover")
    h=api("/api/diagnostics",{})
    rows={r["name"]:r for r in h["checks"]}
    check_health(rows)
    p=api("/api/v2/trading-mode/validate",{"mode":"PAPER"})
    require(paper_verified(p),
            "Fresh broker flat/no orders/zero unresolved not verified")
    result=plan(api("/api/watchlist"))
    require(set(result["primary_enabled"])=={"MES","COHR"} and result["primary_disabled"]==["MNQ"],
            "Primary plan changed; review before migration")
    require(result["secondary_saved"]==[{"symbol":"AMD","enabled":False}],
            "Saved secondary plan changed; review before migration")
    return result

def stopped():
    require(not maintenance_active(),"Scheduled maintenance active")
    require((RUNTIME.parent/"watchdog_hold").is_file(),"Watchdog hold missing")
    sessions=run("tmux","list-sessions","-F","#{session_name}").splitlines()
    require(not set(sessions)&{"orderflow_bot","orderflow_probe","trading_bot","candle_import"},
            "Known competing BOT/history tmux session present")
    require(subprocess.run(["systemctl","is-active","--quiet","asjr-orderflow-v1.service"]).returncode!=0,
            "Legacy service still active")
    require(not run("ss","-H","-ltn","sport = :8765"),"Old web listener remains")
    require(not run("ss","-H","-tn","state","established","dport = :4002"),
            "Another connected local Gateway client remains")
    require(bool(run("ss","-H","-ltn","sport = :4002")),"Paper Gateway unavailable")

@contextmanager
def history_lease():
    with (RUNTIME/HISTORY).open("r+b") as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield

def backup_runtime():
    # Copy stopped private runtime, including journal and original marker. Do
    # not overwrite a backup, remove original rows or expose private data.
    dest=RUNTIME.parent/("shared-cutover-backup-"+str(time.time_ns()))
    for p in RUNTIME.rglob("*"):
        require(not p.is_symlink() and (p.is_file() or p.is_dir()),"Unexpected runtime file type")
    size=sum(p.stat().st_size for p in RUNTIME.rglob("*") if p.is_file())
    require(shutil.disk_usage(RUNTIME.parent).free>size*2+128*1024*1024,"Insufficient private backup space")
    dest.mkdir(mode=0o700)
    shutil.copytree(RUNTIME,dest/"live")
    for p in (dest/"live").rglob("*.sqlite"):
        with sqlite3.connect(p) as db:
            require(db.execute("PRAGMA quick_check").fetchall()==[("ok",)],"Backup integrity check failed")
    require((dest/"live"/"ticks.sqlite").is_file() and
            (dest/"live"/"visual_requests.sqlite").is_file(),"Backup database/journal missing")
    require((dest/"live"/PAPER).is_file(),"Original PAPER marker not backed up")
    print("BACKUP | private runtime copy and SQLite checks passed",flush=True)
    return dest

async def qualify_amd():
    # Reuse existing read-only paced historical client and contract checks.
    from ib_insync import IB, Stock
    from .history_session import HistorySession
    session=HistorySession(RUNTIME,IB,allowed=lambda:not maintenance_active())
    try:
        require(await session.ensure(),"Historical lease/pacing unavailable")
        accounts=session.ib.managedAccounts()
        require(len(accounts)==1 and re.fullmatch(r"DU[0-9]+",accounts[0]),"Expected PAPER account")
        details=await session.reqContractDetailsAsync(Stock("AMD","SMART","USD"))
        matches={}
        for d in details:
            c=d.contract
            if (c.symbol,c.secType,c.currency)!=("AMD","STK","USD"):continue
            if c.primaryExchange not in ("NASDAQ","NYSE","ARCA","AMEX","BATS","IEX","NYSEARCA","ISLAND","NYSEAMERICAN"):continue
            q=QualifiedStock("AMD",c.conId,c.primaryExchange,str(d.minTick))
            matches[q.con_id]=q
        require(len(matches)==1,"AMD qualification not unique")
        return next(iter(matches.values()))
    finally:session.close()

def migration_registry(meta):
    require(meta.symbol=="AMD","Wrong qualified ticker")
    return Registry(tuple(PrimaryTicker(s,s in ("MES","COHR")) for s in PRIMARY)).add_secondary(meta,enabled=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ci-commit",required=True,help="Reviewed successful offline CI code commit")
    a=p.parse_args()
    os.umask(0o077)
    for k,v in {"OF_IB_HOST":"127.0.0.1","OF_IB_PORT":"4002","OF_BACKFILL_CLIENT_ID":"184"}.items():
        os.environ[k]=v
    actual=evidence(a.ci_commit)
    markers()
    result=online()
    print("PLAN |",result,flush=True)
    print("PAPER test: existing PAPER execution stays enabled. AMD remains disabled; Add available.\n"
          "Confirm no other operators or manual/history jobs, no maintenance, prior coverage reviewed,\n"
          "private Gateway/firewall and watchdog wiring reviewed, and CI passed for the specified commit.\n"
          "Existing startup gates remain. No automatic rollback. Historical handoff requires 600 seconds.",flush=True)
    require(input("Type START PAPER to confirm the review items above: ").strip()=="START PAPER","Not approved")
    require(evidence(a.ci_commit)==actual,"Source changed")
    markers()
    require(online()==result,"Current configuration changed")
    subprocess.run(["bash","ASJR_OrderFlow_v1/bot.sh","off"],cwd=ROOT,check=True)
    with owner_lease(RUNTIME):
        stopped()
        stopped_at=time.time()
        with history_lease():
            backup_runtime()
            print("HANDOFF | enforcing 600s legacy history cooldown",flush=True)
            while time.time()-stopped_at<600:
                time.sleep(min(10,max(0,600-(time.time()-stopped_at))))
                stopped()
        stopped()
        markers()
        meta=asyncio.run(qualify_amd())
        stopped()
        markers()
        require(evidence(a.ci_commit)==actual,"Source changed during cutover")
        RegistryStore(RUNTIME).initialize(migration_registry(meta))
        # Record the explicitly reviewed evidence only after real local checks.
        # Preserve the existing PAPER marker and its verified backup.
        approval=dict(old_bot_stopped=True,history_stopped=True,execution_reconciled=True,
                      backup_verified=True,release_ci_passed=True,coverage_reviewed=True,
                      no_maintenance=True,watchdog_wiring_ready=True,operator_approval=True,
                      mode="PAPER",commit=actual,last_history_stopped_epoch=stopped_at,
                      approved_epoch=time.time(),reviewed_ci_commit=a.ci_commit)
        require(all(approval.get(k) is True for k in REQUIRED),"Required evidence incomplete")
        atomic_json(RUNTIME/APPROVAL,approval)
        with (RUNTIME/ENABLE).open("x"):pass
        require(select(RUNTIME,commit=actual),"Shared startup gate did not approve")
    subprocess.run(["bash","ASJR_OrderFlow_v1/bot.sh","start"],cwd=ROOT,check=True)
    for _ in range(24):
        try:
            v=api("/api/v2/version")
            m=api("/api/v2/tickers")
            t=api("/api/v2/trading-mode")
            if v.get("commit")==actual and m.get("available") is True and t.get("paper_enabled") is True and t.get("active_mode")=="PAPER":
                reg=Registry.from_dict(m["registry"])
                require(reg.desired_ticks()==("MES","COHR") and any(s.instrument.symbol=="AMD" and not s.enabled for s in reg.secondary),
                        "Unexpected active registry")
                p=api("/api/v2/trading-mode/validate",{"mode":"PAPER"})
                if not (paper_verified(p)):
                    time.sleep(5)
                    continue
                print("PAPER ACTIVE | Secondary Add available; verified flat PAPER account. Test secondary feed and chart readiness in the UI.")
                return 0
        except (OSError,ValueError):pass
        time.sleep(5)
    raise RuntimeError("Pilot readiness not confirmed; inspect logs, no automatic restart/rollback")

if __name__=="__main__":
    try:raise SystemExit(main())
    except (Exception,KeyboardInterrupt) as exc:
        print("BLOCKED |",type(exc).__name__,str(exc))
        print("No automatic rollback or marker clearance. If BOT stopped, preserve state and inspect before restart.")
        raise SystemExit(1)
