"""Isolated integration factory and read-only cutover checklist.

No live activation entrypoint in this phase. Existing V1 service remains intact.
"""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
import fcntl
import asyncio
import sys
import time
from .collector import Collector
from .health import ENABLE,PORT_HOLD,UNCLEAN,COVERAGE_HOLD,row
from .december_ohlcv import HISTORY_LOCK

ROOT=Path(__file__).resolve().parent.parent
V1=ROOT/"ASJR_OrderFlow_v1"

def make_fixture_app(watchlist,runtime):
    # Isolated module globals: no patch of the imported production server.
    # Always demo, no live broker or order activity.
    root=Path(runtime).resolve()
    if root.name!="demo":
        raise ValueError("Candidate fixture requires a separate demo runtime")
    if not root.is_dir():raise ValueError("Create isolated demo directory first")
    if any((root/name).exists() for name in (PORT_HOLD,UNCLEAN,COVERAGE_HOLD)):
        raise ValueError("Fixture runtime safety hold")
    if str(V1) not in sys.path:sys.path.insert(0,str(V1))
    spec=spec_from_file_location("_asjr_shared_fixture_server",V1/"server.py")
    module=module_from_spec(spec)
    # IsolatedAsyncioTestCase clears the main-thread loop; eventkit's first
    # import requires one. Keep the fixture loop alive until app construction.
    try:loop=asyncio.get_event_loop()
    except RuntimeError:
        loop=asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    spec.loader.exec_module(module)
    module.Collector=Collector
    original=module.runtime_checks
    async def checks(c,*args,**kwargs):
        result=await original(c,*args,**kwargs)
        check=row(c.runtime)
        if check is not None:result.append(check)
        return result
    module.runtime_checks=checks
    return module.make_app(Path(watchlist),root,True)

def preflight(runtime,observed,now=None):
    """Read-only evidence evaluation, never approves or performs a cutover.

    observed comes from an operator-reviewed stopped-state checklist,
    not inferred from a browser table. No lock is retained by this probe.
    """
    root=Path(runtime)
    now=time.time() if now is None else now
    blockers=[]
    if not root.is_dir() or not (root/"ticks.sqlite").is_file():blockers.append("Existing runtime/database not verified")
    for name in (PORT_HOLD,UNCLEAN,COVERAGE_HOLD,"shared_import_pilot_approval.json","shared_import_recovery_approval.json","enable_mckv2_paper_execution"):
        if (root/name).exists():blockers.append("Runtime safety/activation marker present: "+name)
    if (root/ENABLE).exists():blockers.append("Shared importer activation marker already present")
    required={
        "old_bot_stopped":"Old BOT stopped and live client 182 disconnected",
        "history_stopped":"Historical client 184 and legacy manual import stopped",
        "execution_reconciled":"Positive IBKR paper flat/no orders and zero unresolved requests",
        "watchdog_held":"Existing watchdog startup held",
        "backup_verified":"Private database backup/checkpoint verified",
        "release_ci_passed":"CI passed on exact reviewed release commit",
        "coverage_reviewed":"Coverage and partial-minute repair/holds reviewed",
        "no_maintenance":"No maintenance or resource pressure",
        "watchdog_wiring_ready":"Shared watchdog and legacy command fencing reviewed",
        "operator_approval":"Explicit cutover approval",
    }
    for key,label in required.items():
        if observed.get(key) is not True:blockers.append(label+" — evidence missing")
    stopped_at=observed.get("last_history_stopped_epoch")
    if type(stopped_at) not in (int,float) or not 600<=now-stopped_at:
        blockers.append("Wait at least 600s after last legacy historical request/owner stop")
    # Read existing lock only; missing file is not positive ownership evidence.
    lease_path=root/HISTORY_LOCK
    if not lease_path.is_file():
        blockers.append("Historical lease file not verified")
    else:
        try:
            with lease_path.open("rb") as lease:
                fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
                fcntl.flock(lease,fcntl.LOCK_UN)
        except OSError:blockers.append("Historical lease unavailable or held")
    return dict(status="BLOCKED" if blockers else "REVIEW_READY",blockers=blockers,
                activation_supported=False,production_changed=False,
                note="Checklist only; not a race-free startup lock or authorization")
