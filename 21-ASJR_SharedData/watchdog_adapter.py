"""Opt-in adapter for the existing 30-second watchdog, installed only at cutover.

No new timer, process, webhook or autonomous recovery. Existing watchdog
owns fault/recovery delivery, retry/deduplication and incident publication.
"""
from pathlib import Path
from .health import NAME,EVIDENCE,row,startup_blocked
from .startup import legacy_fenced

def augment_report(data,runtime,held=False):
    check=row(runtime,held)
    if check is None:return data
    checks=[x for x in data["checks"] if x["name"]!=NAME]+[check]
    first=next((x for x in checks if x["status"]=="FAIL"),None)
    overall="FAIL" if first else "WARN" if any(x["status"] in ("WARN","UNKNOWN") for x in checks) else "PASS"
    return dict(data,checks=checks,first_failure=first,overall=overall)

def install(watchdog,incident,runtime):
    """Wire existing functions once, from the future approved startup entrypoint."""
    root=Path(runtime)
    if getattr(watchdog,"_shared_import_adapter",False):return
    original_report=watchdog.report
    original_candidate=watchdog.safe_start_candidate
    original_start=watchdog.start_service
    original_faults=watchdog.fault_map
    incident.NAMES.add(NAME)
    incident.FIXED.update(EVIDENCE)
    def report():return augment_report(original_report(),root,watchdog.HOLD.exists())
    def candidate(data,held=False,maintenance=False):
        if startup_blocked(root) or legacy_fenced(root):return None
        return original_candidate(data,held,maintenance)
    def start(which):
        if startup_blocked(root) or legacy_fenced(root):return False
        return original_start(which)
    def faults(data,held=False,maintenance=False):
        result=original_faults(data,held,maintenance)
        # Report warning states too, but don't turn routine maintenance or
        # transient disconnected states into new alerts. Holds remain critical.
        for x in data.get("checks",[]):
            if x["name"]==NAME and x["status"]=="WARN" and x["evidence"]=="Historical request failure" and not maintenance:
                result[NAME]=x["evidence"]
        return result
    watchdog.report=report
    watchdog.safe_start_candidate=candidate
    watchdog.start_service=start
    watchdog.fault_map=faults
    watchdog._shared_import_adapter=True
