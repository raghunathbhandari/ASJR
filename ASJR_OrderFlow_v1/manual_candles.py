"""Fixed, operator-triggered candle repair; no shell, no trade actions."""
import asyncio
from collections import deque
from contextlib import suppress
import os
from pathlib import Path
import re
import sys
import time
from december_ohlcv import RUNTIME, shared_fenced
from maintenance import active
from resource_guard import GUARD

SCRIPT=Path(__file__).resolve().parent.parent/"ASJR_OrderFlow_v2/docs/tools/recover_d0_d1_candles.py"
# Never expose raw broker exceptions, account IDs or subprocess output to a browser.
PREFIX=r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} (?:GMT|BST) "
SYM=r"(?:MES|MNQ|COHR)"
DAY=r"\d{4}-\d{2}-\d{2}"
SEG=r"(?:CME|rth|pre|post|early)"
STAMP=r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}"
SAFE=re.compile(PREFIX+r"(?:"+rf"COMPLETE {SYM} {DAY} {SEG} no missing candles|REQUEST {SYM} {DAY} {SEG} {STAMP} {STAMP}|RESULT {SYM} {DAY} {SEG} valid_returned=\d+ new_rows=\d+|COVERAGE {SYM} {DAY} \d+/\d+ absent=\d+|ABSENT {SYM} {STAMP} {STAMP}|Additional absent ranges: \d+|UNVERIFIED {SYM} {DAY} (?:No confirmed prior session|No confirmed broker session|Current RTH schedule pending; overnight only)"+r")")
FAIL=re.compile(PREFIX+rf"FAILED ({SYM})(?: ({DAY}) ({SEG}))? ([A-Za-z_][A-Za-z0-9_]{{0,60}})(?: .*)?")
def safe_line(line):
    line=line.strip()
    if SAFE.fullmatch(line):return line
    m=FAIL.fullmatch(line)
    if m:return "FAILED "+" ".join(x for x in m.groups() if x)
    # Known fixed refusal reasons only; never echo arbitrary exception details.
    for reason in ("Shared import ownership or hold; manual import refused","Maintenance/resource guard active; rerun later","History lease busy; retry later","Existing live database missing"):
        if re.fullmatch(PREFIX+r"STOP RuntimeError "+re.escape(reason),line):
            return "STOP "+reason
    return None

class ManualCandles:
    def __init__(self,runtime,disabled=False):
        self.runtime=Path(runtime)
        self.disabled=disabled
        self.task=None
        self.state="IDLE"
        self.started=None
        self.finished=None
        self.logs=deque(maxlen=180)
    def available(self):
        return not self.disabled and self.runtime.resolve()==RUNTIME.resolve() and SCRIPT.is_file() and (self.runtime/"ticks.sqlite").is_file() and not shared_fenced(self.runtime)
    def status(self):
        return dict(state=self.state,available=self.available(),started=self.started,finished=self.finished,logs=list(self.logs))
    def start(self,collector):
        if self.task and not self.task.done():raise ValueError("Downloader already running")
        if not self.available():raise ValueError("Manual downloader unavailable for this importer")
        if active() or GUARD.sample():raise ValueError("Maintenance or resource guard active")
        if not getattr(collector,"ib",None) or not collector.ib.isConnected():raise ValueError("Collector is not connected")
        self.state="RUNNING";self.started=time.time();self.finished=None;self.logs.clear()
        self.logs.append("Waiting for exclusive historical-import lease. Live collection continues.")
        self.task=asyncio.create_task(self.run(collector))
    async def run(self,collector):
        process=None
        try:
            env=dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parent),PYTHONUNBUFFERED="1")
            process=await asyncio.create_subprocess_exec(sys.executable,str(SCRIPT),cwd=str(Path(__file__).resolve().parent),
                env=env,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT)
            async def collect():
                async for raw in process.stdout:
                    line=safe_line(raw.decode("utf-8","replace"))
                    if line:self.logs.append(line)
                return await process.wait()
            code=await asyncio.wait_for(collect(),timeout=1500)
            self.state="COMPLETE" if code==0 else "INCOMPLETE"
            self.logs.append("Finished. Refresh coverage; remaining gaps can be no-trade minutes." if code==0 else "Stopped or incomplete; some windows may still have gaps. Refresh coverage before rerunning.")
        except asyncio.CancelledError:
            self.state="STOPPED"
            raise
        except Exception:
            self.state="FAILED"
            self.logs.append("Downloader failed or timed out. Check coverage; retry only after the issue is resolved.")
        finally:
            if process and process.returncode is None:
                with suppress(ProcessLookupError):process.terminate()
                try:await asyncio.wait_for(process.wait(),5)
                except asyncio.TimeoutError:
                    with suppress(ProcessLookupError):process.kill()
                    await process.wait()
            # External DB commits also invalidate normal gapfill caches through data_version.
            try:
                collector.future_fill.cache.clear()
                if collector.gapfill:
                    ref=collector.gapfill.reference
                    for cache in (ref.cache,ref.chart_cache,ref.swing_cache):cache.clear()
                collector.clear_v2_cache()
            except Exception:
                self.logs.append("Cache refresh pending; normal collector refresh will retry.")
            self.finished=time.time()
    async def stop(self):
        if self.task and not self.task.done():
            self.task.cancel()
            with suppress(asyncio.CancelledError):await self.task
