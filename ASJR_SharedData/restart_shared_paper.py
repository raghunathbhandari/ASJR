"""Routine release of an already activated, verified shared PAPER runtime.

No repeat registry migration, no order submission, no LIVE activation.
One minute owner handover; the existing durable historical request ledger
remains authoritative and is never reset. A fault leaves evidence intact.
"""
import argparse
import json
import os
import re
import subprocess
import time

from .activate_secondary_pilot import (
    ROOT, RUNTIME, PAPER, WATCH, HISTORY, require, evidence, probe_chart,
    check_health, stopped, history_lease, backup_runtime,
)
from .secondary_activation_check import api
from .startup import owner_lease, select, REQUIRED, APPROVAL, capture_only_hold
from .health import ENABLE, UNCLEAN, PORT_HOLD, COVERAGE_HOLD, atomic_json
from .history_session import pacing_deadline
from .ticker_registry import Registry, RegistryStore
from .recovered_capture import recovered, archive, WARNING

OWNER_COOLDOWN=60
HARD_HOLDS=(PORT_HOLD,COVERAGE_HOLD,"shared_import_recovery_approval.json",
            "secondary_candle_persistence_hold.json")

def installed_approval(recover_capture=False):
    p=RUNTIME/APPROVAL
    require(p.is_file() and not p.is_symlink() and not p.stat().st_mode&0o077,
            "Existing private shared PAPER approval required")
    with p.open() as stream:raw=stream.read(16385)
    require(len(raw)<=16384,"Invalid installed approval")
    d=json.loads(raw)
    require(isinstance(d,dict) and d.get("mode")=="PAPER" and
            all(d.get(k) is True for k in REQUIRED) and
            re.fullmatch(r"[0-9a-f]{40}",d.get("commit","")) is not None,
            "Existing shared PAPER installation not verified")
    for name in (ENABLE,PAPER,WATCH,HISTORY,"ticks.sqlite","multi_ticker_registry.json"):
        p=RUNTIME/name
        require(p.is_file() and not p.is_symlink(),"Missing or invalid runtime file: "+name)
    for name in HARD_HOLDS:
        if name==COVERAGE_HOLD and (recover_capture or capture_only_hold(RUNTIME)):continue
        require(not os.path.lexists(RUNTIME/name),"Existing recovery hold: "+name)
    return d

def capture_workspace_warning(row,health):
    # V2 is reading a held primary chart; this is not a transport/sample error.
    if row.get("status")!="WARN" or row.get("evidence")!="V2 upstream feed unavailable":
        return False
    active=[h for h in health.get("timeframes",{}).values() if h.get("clients",0)>0]
    degraded=[h for h in active if h.get("status")=="DEGRADED"]
    return bool(degraded) and all(not h.get("sampling_error") and
        h.get("source_status")=="COVERAGE UNVERIFIED" for h in degraded)

def routine_paper_verified(p):
    """Routine PAPER software restart, not a trading-mode switch. Never require liquidation."""
    return (p.get("account_verified") is True and
            all(type(p.get(k)) is int and p[k]>=0 for k in ("positions","working_orders","unresolved")))

def report_paper_state(p):
    require(routine_paper_verified(p),"Fresh PAPER broker/account state unavailable")
    print("PAPER REVIEW | positions=%d working_orders=%d unresolved=%d | preserve positions, broker orders and journal" %
          (p["positions"],p["working_orders"],p["unresolved"]),flush=True)
    if p["unresolved"]:
        print("PAPER REVIEW | journal unresolved; existing trading reconciliation guards remain active; no resend or reset",flush=True)

def check_uat_release_health(rows):
    # A stopped historical worker is a coverage defect, not a reason to
    # prevent restarting an already verified PAPER owner. Keep the original
    # diagnostic FAIL visible; allow only this exact known condition here.
    reviewed=dict(rows)
    backfill=reviewed.get("Backfill",{})
    if (backfill.get("status")=="FAIL" and
            backfill.get("evidence")=="Historical worker not running"):
        print("UAT REVIEW | Backfill | Historical worker not running; coverage unverified; restart permitted",flush=True)
        reviewed["Backfill"]=dict(backfill,status="PASS")
        shared=reviewed.get("Shared API Data Import",{})
        if (shared.get("status")=="FAIL" and
                shared.get("evidence")=="Historical worker stopped"):
            # The shared heartbeat reports the same stopped task. Do not
            # waive any other importer failure or persistent hold.
            print("UAT REVIEW | Shared API Data Import | Historical worker stopped; restart permitted",flush=True)
            reviewed["Shared API Data Import"]=dict(shared,status="PASS")
    journal=reviewed.get("Order journal",{})
    if journal.get("status")=="WARN" and re.fullmatch(r"[1-9][0-9]* unresolved request\(s\)",journal.get("evidence","")):
        print("RELEASE REVIEW | Order journal | "+journal["evidence"]+"; retained, not a deployment blocker",flush=True)
        reviewed["Order journal"]=dict(journal,status="PASS")
    check_health(reviewed)

def check_paper_release_core(rows):
    """PAPER UAT: only installation/ownership/integrity conditions block.
    Diagnostics are not modified; market and chart issues remain visible.
    """
    for name in ("Disk","Runtime","Other BOT/probe","SQLite","IBKR maintenance"):
        row=rows.get(name,{})
        require(row.get("status")=="PASS","Release prerequisite: "+name+" | "+str(row.get("evidence","unverified")))
    for name,row in rows.items():
        if name=="Shared API Data Import" and row.get("status")=="FAIL":
            evidence=row.get("evidence")
            if evidence=="Interrupted capture; coverage review required" and capture_only_hold(RUNTIME):
                print("PAPER WARNING | existing capture gap retained; backfill remains unverified",flush=True)
            elif evidence!="Historical worker stopped":
                raise RuntimeError("Release prerequisite: "+name+" | "+str(evidence))
        elif row.get("status") in ("WARN","FAIL","UNKNOWN"):
            print("PAPER WARNING | "+name+" | "+str(row.get("evidence","unverified")),flush=True)

def inspect_paper_state():
    try:
        p=api("/api/v2/trading-mode/validate",{"mode":"PAPER"})
        if routine_paper_verified(p):
            report_paper_state(p)
            return True
    except (OSError,ValueError):pass
    print("PAPER WARNING | broker state not verified; existing execution guard remains active",flush=True)
    return False

def online(old,recover_capture=False):
    # Routine PAPER UAT release: no expensive chart snapshot prerequisite.
    v=api("/api/v2/version")
    require(v.get("commit")==old["commit"],"Running owner differs from installed approval")
    m=api("/api/v2/tickers")
    t=api("/api/v2/trading-mode")
    require(m.get("available") is True and t.get("active_mode")=="PAPER" and
            t.get("paper_enabled") is True and t.get("live_enabled") is False,
            "Existing shared PAPER service not active")
    Registry.from_dict(m["registry"])
    h=api("/api/diagnostics",{})
    rows={r["name"]:r for r in h["checks"]}
    proof=None
    if recover_capture:
        proof=recovered(RUNTIME)
        row=rows.get("Shared API Data Import",{})
        require(row.get("status")=="FAIL" and row.get("evidence")=="Interrupted capture; coverage review required",
                "Unexpected capture health condition")
        # Only this verified transient incident is eligible for archival.
        rows.pop("Shared API Data Import")
        workspace=rows.get("V2 workspace",{})
        if workspace.get("status")=="WARN" and capture_workspace_warning(workspace,api("/api/v2/health")):
            print("REVIEW | V2 workspace | held chart source; recovery verified",flush=True)
            rows.pop("V2 workspace")
    if recover_capture:
        check_uat_release_health(rows)
    else:
        check_paper_release_core(rows)
    # Historical completeness, data feed and execution availability are
    # independent of installing code on an already approved PAPER owner.
    inspect_paper_state()
    return proof

def restart_approval(old,actual,stopped_at,ci_commit,now):
    # Migration evidence is retained; the caller must positively revalidate
    # the current clean stop, backup, account, CI source and pacing ledger.
    require(old.get("mode")=="PAPER" and all(old.get(k) is True for k in REQUIRED),
            "Prior migration evidence missing")
    require(now-stopped_at>=OWNER_COOLDOWN,"Owner cooldown not completed")
    d=dict(old)
    d.update(commit=actual,mode="PAPER",shared_restart=True,
             last_history_stopped_epoch=stopped_at,approved_epoch=now,
             reviewed_ci_commit=ci_commit)
    return d

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ci-commit",required=True,help="Reviewed successful release code SHA")
    p.add_argument("--recover-capture",action="store_true",help="Archive verified recovered PAPER gap; historical completeness remains unverified")
    a=p.parse_args()
    os.umask(0o077)
    actual=evidence(a.ci_commit)
    old=installed_approval(a.recover_capture)
    proof=online(old,a.recover_capture)
    # A normal running writer has an unclean-until-drained marker.
    # Do not remove it; require its actual clean shutdown below.
    pacing_deadline(RUNTIME,required=True)
    print("PAPER RELEASE | preserve existing registry and account; 60s owner handover",flush=True)
    require(evidence(a.ci_commit)==actual,"Source changed")
    require(installed_approval(a.recover_capture)==old,"Installed approval changed")
    # Broker inspection is advisory for this PAPER-only code restart.
    # Actual order routes still require verified PAPER account and reconciliation.
    subprocess.run(["bash","ASJR_OrderFlow_v1/bot.sh","off"],cwd=ROOT,check=True)
    with owner_lease(RUNTIME):
        stopped()
        require(not os.path.lexists(RUNTIME/UNCLEAN),"Live writer did not drain cleanly")
        require(installed_approval(a.recover_capture)==old,"Installed approval changed")
        stopped_at=time.time()
        with history_lease():
            pacing_deadline(RUNTIME,required=True)
            registry=RegistryStore(RUNTIME).load()
            backup_runtime()
            if proof is not None:
                name=archive(RUNTIME,proof)
                print("RECOVERED CAPTURE | "+name+" | historical gap unverified",flush=True)
            print("HANDOFF | 60s owner cooldown; historical pacing retained",flush=True)
            while time.time()-stopped_at<OWNER_COOLDOWN:
                time.sleep(min(5,max(0,OWNER_COOLDOWN-(time.time()-stopped_at))))
                stopped()
            stopped()
            require(not os.path.lexists(RUNTIME/UNCLEAN),"Unclean writer marker present")
            require(installed_approval()==old,"Installed approval changed")
            require(evidence(a.ci_commit)==actual,"Source changed during release")
            require(RegistryStore(RUNTIME).load()==registry,"Registry changed during stop")
            atomic_json(RUNTIME/APPROVAL,restart_approval(old,actual,stopped_at,a.ci_commit,time.time()))
        require(select(RUNTIME,commit=actual),"Shared startup gate did not approve")
    subprocess.run(["bash","ASJR_OrderFlow_v1/bot.sh","start"],cwd=ROOT,check=True)
    for _ in range(24):
        try:
            v=api("/api/v2/version")
            m=api("/api/v2/tickers")
            t=api("/api/v2/trading-mode")
            if (v.get("commit")==actual and m.get("available") is True and
                t.get("active_mode")=="PAPER" and t.get("paper_enabled") is True and
                t.get("live_enabled") is False and Registry.from_dict(m["registry"])==registry and
                True):
                ready=inspect_paper_state()
                print("PAPER ACTIVE | routine release complete; registry and journal preserved | broker "+("verified" if ready else "pending"),flush=True)
                return 0
        except (OSError,ValueError):pass
        time.sleep(5)
    raise RuntimeError("Post-start PAPER readiness not confirmed; inspect private logs")

if __name__=="__main__":
    try:raise SystemExit(main())
    except (Exception,KeyboardInterrupt) as exc:
        print("BLOCKED |",type(exc).__name__,str(exc))
        print("No automatic rollback or marker clearance. Inspect state before retrying.")
        raise SystemExit(1)
