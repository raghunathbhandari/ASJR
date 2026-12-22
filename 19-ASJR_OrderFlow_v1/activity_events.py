"""Bounded, sanitized private dashboard events, separate from raw VPS logs."""
from collections import deque
import logging
import re
import time
import uuid

TABS=("backfill","ibkr","server","health","application")
SYMBOL=r"(?:FUT:(?:MES|MNQ):[0-9]+|OVERNIGHT:[A-Z0-9.]{1,10}|[A-Z0-9.]{1,10})"
DETAILS={
    "TICKFILL":r"(?:window complete, recovered_minutes=\d+(?:, day=\d{4}-\d{2}-\d{2}, start=\d+)?|(?:BID_ASK|TRADES) (?:window start day=\d{4}-\d{2}-\d{2} start=\d+|empty/unverified; retry|request failed: [A-Za-z_][A-Za-z0-9_]{0,60}))",
    "GAPFILL":r"(?:recovered_minutes=\d+|request failed: [A-Za-z_][A-Za-z0-9_]{0,60})",
    "FUTFILL":r"(?:sessions=\d+|candles=\d+)",
    "REFFILL":r"(?:calendar anchor=\d{4}-\d{2}-\d{2}|\d{4}-\d{2}-\d{2} (?:rth|post|pre|overnight) (?:bars=\d+|empty/unverified; retry)|(?:schedule|rth|post|pre|overnight) failed: [A-Za-z_][A-Za-z0-9_]{0,60})",
    "WATCHLIST":r"(?:ENABLED|DISABLED)",
    "FUTURES":r"contract=[A-Z0-9.]{1,20} expiry=\d{6,8}",
}

HISTORY_ERROR=r"(?:(?:BID_ASK|TRADES|connect|history|schedule|rth|post|pre|overnight) request failed: code=\d{1,6} reason=(?:permission|pacing|different_ip|unsupported|no_data|timeout|connection|broker_error|local_error) elapsed_ms=\d+ retry_s=\d+)"
HISTORY_EXTRA={
    "TICKFILL":r"(?:BID_ASK|TRADES) (?:request day=\d{4}-\d{2}-\d{2} start=\d+ cursor=\d+|response ticks=\d+ elapsed_ms=\d+|empty/unverified; retry_s=\d+ elapsed_ms=\d+)",
    "FUTFILL":r"(?:(?:schedule|bars|rth) request|sessions=\d+ elapsed_ms=\d+|candles=\d+ received=\d+ elapsed_ms=\d+)",
}

class ActivityEvents(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.stream=uuid.uuid4().hex
        self.events={tab:deque(maxlen=300) for tab in TABS}
        self.sequence={tab:0 for tab in TABS}
        self.recent={}
        self.started=time.monotonic()

    def add(self,tab,symbol,event,detail,stamp=None):
        stamp=time.time() if stamp is None else stamp
        with self.lock:
            key=(tab,symbol,event,detail)
            if "retry" in detail or "failed" in detail or event=="IBKR CODE":
                if stamp-self.recent.get(key,-1e12)<60:return
                self.recent[key]=stamp
                if len(self.recent)>500:
                    self.recent={k:v for k,v in self.recent.items() if stamp-v<60}
                    if len(self.recent)>500:self.recent.clear()
            self.sequence[tab]+=1
            self.events[tab].append(dict(id=self.sequence[tab],ts=stamp,symbol=symbol,event=event,detail=detail))

    def emit(self,record):
        # Allowlist fixed formats only. No raw files, exceptions, account IDs,
        # request IDs, or arbitrary broker messages are returned to browsers.
        msg=record.getMessage()
        ts=record.created
        if record.name=="orderflow.visual":
            if re.fullmatch(r"Visual paper client connected \| clientId=\d+",msg):
                self.add("ibkr","SYSTEM","PAPER","Execution connection ready",ts)
            elif msg=="Paper order blocked: scheduled IBKR maintenance":
                self.add("ibkr","SYSTEM","MAINTENANCE",msg,ts)
            elif msg in ("Visual paper handshake failed","Visual completed-order reconciliation unavailable"):
                self.add("ibkr","SYSTEM","PAPER",msg,ts)
            elif re.fullmatch(r"Paper multiple_trades=(?:True|False)",msg):
                self.add("server","SYSTEM","SETTINGS",msg,ts)
            elif re.fullmatch(r"Paper request (?:open|modify|cancel|close|clear_pending) (?:MES|MNQ|COHR|\*) (?:sending|acknowledged|pending|uncertain|failed|rejected)",msg):
                self.add("ibkr","SYSTEM","REQUEST",msg,ts)
            return
        if record.name!="orderflow":return
        if msg.startswith("RESOURCE | "):
            self.add("health","SYSTEM","RESOURCE",msg.split(" | ",1)[1],ts);return
        m=re.fullmatch(r"([A-Z]+) \| ("+SYMBOL+r") \| (.{1,200})",msg)
        if m and m[1] in DETAILS and (re.fullmatch(DETAILS[m[1]],m[3])
                or (m[1] in HISTORY_EXTRA and re.fullmatch(HISTORY_EXTRA[m[1]],m[3]))
                or (m[1] in ("TICKFILL","GAPFILL","REFFILL") and re.fullmatch(HISTORY_ERROR,m[3]))):
            raw=m[2]
            symbol=raw.split(":")[1] if ":" in raw else raw
            detail=("OVERNIGHT · " if raw.startswith("OVERNIGHT:") else "")+m[3]
            tab="backfill" if m[1] in ("TICKFILL","GAPFILL","FUTFILL","REFFILL") else "server"
            self.add(tab,symbol,m[1],detail,ts)
            return
        m=re.fullmatch(r"Subscribed ([A-Z0-9.]{1,10}) (BidAsk|Last)",msg)
        if m:self.add("ibkr",m[1],"STREAM","Subscribed "+m[2],ts);return
        m=re.fullmatch(r"Restored captured ([A-Z0-9.]{1,10}) trades=(\d+)",msg)
        if m:self.add("backfill",m[1],"RESTORE","Captured trades="+m[2],ts);return
        m=re.match(r"IBKR (\d{1,6}) req=",msg)
        if m:
            self.add("ibkr","SYSTEM","IBKR CODE","Broker code "+m[1],ts)
            return
        if msg in ("Collector failed; retry in 20 seconds","Gapfill worker stopped"):
            self.add("health","SYSTEM","ERROR",msg,ts)
        elif msg in ("Collector CONNECTING","Collector CONNECTED","Collector DISCONNECTED","Collector DEMO"):
            self.add("health","SYSTEM","CONNECTION",msg,ts)

    def read(self,tab,stream="",after=0):
        if tab not in TABS:raise ValueError("Unknown log tab")
        with self.lock:
            reset=stream!=self.stream or after>self.sequence[tab]
            rows=list(self.events[tab])
            if reset:rows=rows[-50:]
            else:rows=[e for e in rows if e["id"]>after]
            truncated=not reset and bool(rows and rows[0]["id"]>after+1)
            rows=rows[:100]
            return dict(stream=self.stream,events=rows,
                        cursor=rows[-1]["id"] if rows else self.sequence[tab],
                        reset=reset,truncated=truncated)
