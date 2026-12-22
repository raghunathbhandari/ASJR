"""Protect live collection and execution by throttling historical imports only."""
import os
import shutil
import time
import logging
from pathlib import Path
LOG=logging.getLogger("orderflow")
RUNTIME=Path("/root/trading/ASJR_OrderFlow_runtime")

class ResourceGuard:
    def __init__(self):
        self.last=0
        self.cpu_since=None
        self.good_since=None
        self.reason=""
        self.cpu=None
        self.mem=None
        self.disk=None
    def sample(self,now=None):
        now=time.monotonic() if now is None else now
        if self.last and now-self.last<15:return self.reason
        self.last=now
        try:
            self.cpu=os.getloadavg()[0]/max(1,os.cpu_count() or 1)
            mem={p[0].rstrip(":"):int(p[1]) for l in Path("/proc/meminfo").read_text().splitlines() if len(p:=l.split())>=2}
            self.mem=1-mem["MemAvailable"]/mem["MemTotal"]
            d=shutil.disk_usage(RUNTIME)
            self.disk=1-d.free/d.total
        except (OSError,ValueError,KeyError,ZeroDivisionError):
            return self.set_reason("Resource measurements unavailable")
        if self.cpu>=.85:
            if self.cpu_since is None:self.cpu_since=now
        else:self.cpu_since=None
        problem=("Disk usage >= 90%" if self.disk>=.90 else "RAM usage >= 85%" if self.mem>=.85 else
                 "Sustained CPU load >= 85% of capacity" if self.cpu_since is not None and now-self.cpu_since>=300 else "")
        if problem:
            self.good_since=None
            return self.set_reason(problem)
        if self.reason:
            if self.cpu<.70 and self.mem<.80 and self.disk<.85:
                if self.good_since is None:self.good_since=now
                if now-self.good_since>=120:return self.set_reason("")
            else:self.good_since=None
        return self.reason
    def set_reason(self,reason):
        if reason!=self.reason:
            self.reason=reason
            LOG.info("RESOURCE | %s","Historical imports paused: "+reason if reason else "Historical imports resumed")
        return self.reason

GUARD=ResourceGuard()
