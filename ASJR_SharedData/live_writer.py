"""Bounded FIFO live-tick persistence; SQLite connection belongs to writer thread.

No broker calls, no historical checkpoint writes, no retry of ambiguous commits.
An unclean marker blocks automatic restart until an operator reconciles coverage.
"""
from collections import deque
from pathlib import Path
import os
import json
import sqlite3
import threading
import time

SQL = """INSERT INTO ticks(run_id,symbol,kind,ts,received,price,size,bid,ask,bid_size,ask_size,side,exchange,conditions)
         VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)"""

class WriterFault(RuntimeError):
    pass

class LiveTickWriter:
    def __init__(self, path, capacity=10000, batch_size=512, interval=.10, busy_ms=1000, run_id=None):
        if not 1<=batch_size<=capacity or not .001<=interval<=.25 or not 1<=busy_ms<=5000:
            raise ValueError("Invalid live writer bounds")
        self.path=Path(path)
        self.run_id=run_id
        self.external_version=None
        self.external_observed=None
        self.persist_samples=deque(maxlen=256)
        self.marker=self.path.parent/"shared_live_writer_unclean"
        self.capacity,self.batch_size,self.interval,self.busy_ms=capacity,batch_size,interval,busy_ms
        self.cv=threading.Condition()
        self.queue=deque()
        self.inflight=[]
        self.accepted=self.committed=self.rejected=self.batches=0
        self.last_commit=None
        self.max_commit_ms=0.
        self.last_commit_ms=None
        self.error=None
        self.stopping=False
        self.ready=threading.Event()
        self.thread=None
        self.started=False
        self.clean=False

    def _sync_directory(self):
        fd=os.open(self.path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)

    def start(self):
        if self.started:raise WriterFault("Writer already started")
        try:
            fd=os.open(self.marker,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        except FileExistsError as exc:
            raise WriterFault("Unclean import marker: reconcile coverage before restart") from exc
        with os.fdopen(fd,"w") as f:
            json.dump({"format":1,"run_id":self.run_id,"started":time.time(),"coverage":"unclean until drained"},f)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        self._sync_directory()
        self.started=True
        self.thread=threading.Thread(target=self._run,name="asjr-live-sqlite",daemon=True)
        self.thread.start()
        if not self.ready.wait(5):
            with self.cv:
                self.error="startup_timeout";self.stopping=True;self.cv.notify_all()
            raise WriterFault("Writer startup timeout")
        self.check()

    def check(self):
        with self.cv:
            if self.error:raise WriterFault("Live writer fault: "+self.error)

    def enqueue(self,row):
        with self.cv:
            if self.error or self.stopping or not self.started or not self.ready.is_set():
                self.rejected+=1
                raise WriterFault("Live writer not accepting records")
            if len(self.queue)+len(self.inflight)>=self.capacity:
                self.error="queue_overflow"
                self.stopping=True
                self.rejected+=1
                self.cv.notify_all()
                raise WriterFault("Live writer capacity exceeded")
            self.queue.append((time.monotonic(),tuple(row)))
            self.accepted+=1
            self.cv.notify()

    def metrics(self):
        with self.cv:
            first=self.inflight[0][0] if self.inflight else self.queue[0][0] if self.queue else None
            return dict(status="FAIL" if self.error else "STOPPED" if self.clean else "READY" if self.ready.is_set() and self.started and not self.stopping else "WAITING",
                accepted=self.accepted,committed=self.committed,rejected=self.rejected,
                pending=len(self.queue)+len(self.inflight),capacity=self.capacity,batches=self.batches,
                oldest_ms=round((time.monotonic()-first)*1000,2) if first is not None else 0,
                last_commit=self.last_commit,last_commit_ms=self.last_commit_ms,
                max_commit_ms=round(self.max_commit_ms,2),error=self.error,
                persistence_p95_ms=self._p95(),external_version=self.external_version,
                external_observation_age_ms=round((time.monotonic()-self.external_observed)*1000,2) if self.external_observed is not None else None)

    def _p95(self):
        values=sorted(self.persist_samples)
        return round(values[(95*len(values)+99)//100-1],2) if values else None

    def _observe_external(self,db):
        # data_version is connection-local and excludes this connection's own
        # commits. It therefore does not change for live writer-only traffic.
        version=db.execute("PRAGMA data_version").fetchone()[0]
        with self.cv:
            self.external_version=version
            self.external_observed=time.monotonic()

    def _run(self):
        db=None
        try:
            db=sqlite3.connect(str(self.path),timeout=self.busy_ms/1000)
            db.execute("PRAGMA busy_timeout="+str(self.busy_ms))
            if db.execute("PRAGMA journal_mode").fetchone()[0].lower()!="wal":
                raise WriterFault("Expected WAL database")
            self._observe_external(db)
            self.ready.set()
            while True:
                self._observe_external(db)
                with self.cv:
                    if not self.queue and not self.stopping:self.cv.wait(.10)
                    if not self.queue:
                        if self.stopping:break
                        continue
                    deadline=self.queue[0][0]+self.interval
                    while len(self.queue)<self.batch_size and not self.stopping:
                        delay=deadline-time.monotonic()
                        if delay<=0:break
                        self.cv.wait(delay)
                    self.inflight=[self.queue.popleft() for _ in range(min(len(self.queue),self.batch_size))]
                    batch=self.inflight
                started=time.monotonic()
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    db.executemany(SQL,(row for _,row in batch))
                elapsed=(time.monotonic()-started)*1000
                with self.cv:
                    self.persist_samples.append((time.monotonic()-batch[0][0])*1000)
                    self.committed+=len(batch);self.batches+=1;self.inflight=[]
                    self.last_commit=time.time()
                    self.last_commit_ms=round(elapsed,2)
                    self.max_commit_ms=max(self.max_commit_ms,elapsed)
                    self.cv.notify_all()
        except Exception as exc:
            with self.cv:
                self.error=self.error or type(exc).__name__
                self.stopping=True
                self.cv.notify_all()
        finally:
            if db is not None:db.close()
            self.ready.set()

    def close(self,timeout=10):
        if self.clean:return
        if not self.started:return
        with self.cv:
            self.stopping=True;self.cv.notify_all()
        if self.thread:self.thread.join(timeout)
        with self.cv:
            if self.thread and self.thread.is_alive():self.error=self.error or "drain_timeout"
            if self.error or self.accepted!=self.committed or self.rejected:
                raise WriterFault("Live persistence not confirmed; reconcile unclean marker")
        self.marker.unlink()
        self._sync_directory()
        self.clean=True
