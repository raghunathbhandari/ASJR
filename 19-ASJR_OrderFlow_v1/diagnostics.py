"""ASJR one-shot diagnostics. Read-only; no service changes or new IBKR clients."""
import argparse
import asyncio
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import urllib.request
from zoneinfo import ZoneInfo
from maintenance import schedule as maintenance_schedule

ROOT=Path(__file__).resolve().parent
RUNTIME=Path("/root/trading/ASJR_OrderFlow_runtime")
UK=ZoneInfo("Europe/London")
ET=ZoneInfo("America/New_York")
STATUSES={"PASS","WARN","FAIL","UNKNOWN","SKIP"}

def row(name,status,evidence,action=""):
    return dict(name=name,status=status,evidence=evidence,action=action)

def command(*argv,timeout=2):
    try:
        r=subprocess.run(argv,capture_output=True,text=True,stdin=subprocess.DEVNULL,timeout=timeout,check=False)
        return r.returncode,r.stdout
    except (OSError,subprocess.TimeoutExpired):
        return None,""

def sessions():
    code,out=command("tmux","list-sessions","-F","#{session_name}")
    return (set(out.splitlines()) if code==0 else set()) if code is not None else None

def port_rows():
    code,out=command("ss","-H","-ltnp")
    if code!=0:return None
    ports={}
    for line in out.splitlines():
        cols=line.split()
        if len(cols)<5:continue
        address=cols[3]
        try:p=int(address.rsplit(":",1)[1])
        except (ValueError,IndexError):continue
        if p not in (4002,7497,8765,8766,8767):continue
        owners=[]
        for pid in set(re.findall(r"pid=(\d+)",line)):
            try:
                proc=Path("/proc")/pid
                cmd=(proc/"cmdline").read_bytes().lower()
                name=(proc/"comm").read_text().strip().lower()
                cwd=str((proc/"cwd").resolve())
                if "java" in name and (b"ibgateway" in cmd or b"jts" in cmd or b"ibcalpha" in cmd):
                    kind="IBKR Java"
                elif "python" in name and b"server.py" in cmd and Path(cwd)==ROOT:
                    kind="OrderFlow Python"
                else:kind="other process"
                owners.append((kind,int(pid)))
            except (OSError,ValueError):
                owners.append(("unverified",int(pid)))
        ports.setdefault(p,[]).append((address.rsplit(":",1)[0],owners))
    return ports

def port_check(ports,p,kind,required=True):
    if ports is None:return row(f"Port {p}","UNKNOWN","ss unavailable","Inspect local listeners")
    found=ports.get(p,[])
    if not found:
        return row(f"Port {p}","FAIL" if required else "SKIP","Not listening","Check service startup" if required else "")
    owners=[o for _,xs in found for o in xs]
    evidence=", ".join(f"{k} PID {pid}" for k,pid in sorted(set(owners))) or "Owner not visible"
    if any(k=="other process" for k,_ in owners):
        return row(f"Port {p}","FAIL" if required else "WARN",evidence,"Inspect conflicting process; do not kill blindly")
    if any(addr not in ("127.0.0.1","[::1]","::1") for addr,_ in found):
        return row(f"Port {p}","WARN","Non-loopback bind; "+evidence,"Verify private binding/firewall")
    if not owners or any(k=="unverified" for k,_ in owners) or not all(k==kind for k,_ in owners):
        return row(f"Port {p}","UNKNOWN",evidence,"Verify owner")
    return row(f"Port {p}","PASS",evidence)

def host_checks(runtime=RUNTIME):
    rows=[]
    try:
        disk=shutil.disk_usage(runtime if runtime.exists() else ROOT)
        used=100*(disk.total-disk.free)/disk.total
        rows.append(row("Disk","FAIL" if used>=95 else "WARN" if used>=80 else "PASS",
                        f"{used:.1f}% used; {disk.free/2**30:.1f} GiB free","Inspect retention; preserve databases" if used>=80 else ""))
    except OSError:rows.append(row("Disk","UNKNOWN","Disk usage unavailable"))
    try:
        mem={k.rstrip(":"):int(v) for k,v,*_ in (l.split() for l in Path("/proc/meminfo").read_text().splitlines())}
        used=100*(1-mem["MemAvailable"]/mem["MemTotal"])
        rows.append(row("RAM","WARN" if used>=85 else "PASS",f"{used:.1f}% used","Inspect memory pressure" if used>=85 else ""))
    except (OSError,ValueError,KeyError):rows.append(row("RAM","UNKNOWN","Memory unavailable"))
    try:
        load=os.getloadavg()[0];cpus=os.cpu_count() or 1
        rows.append(row("CPU load","WARN" if load>=cpus else "PASS",f"1m load {load:.2f} / {cpus} CPUs","Inspect sustained load" if load>=cpus else ""))
    except OSError:rows.append(row("CPU load","UNKNOWN","Load unavailable"))
    rows.append(row("Runtime","PASS" if (runtime/"live"/"ticks.sqlite").is_file() else "WARN",
                    "Tick DB exists" if (runtime/"live"/"ticks.sqlite").is_file() else "Tick DB not found","Verify runtime path"))
    sess=sessions()
    gwcode,_=command("systemctl","is-active","--quiet","asjr-ibc-gateway.service")
    legacy,_=command("systemctl","is-active","--quiet","asjr-orderflow-v1.service")
    gw=bool(sess is not None and "ibgateway" in sess) or gwcode==0
    bot=bool(sess is not None and "orderflow_bot" in sess) or legacy==0
    for name,on,action in (("Gateway process",gw,"Inspect Gateway / login before starting"),("BOT process",bot,"Check BOT status and startup logs")):
        rows.append(row(name,"PASS" if on else "UNKNOWN" if sess is None else "FAIL",
                        "Managed session/service present" if on else "No managed session detected",action if not on else ""))
    conflict=sorted((sess or set())&{"trading_bot","orderflow_probe"})
    rows.append(row("Other BOT/probe","WARN" if conflict or legacy==0 else "UNKNOWN" if sess is None else "PASS",
                    ", ".join(conflict+(["legacy service"] if legacy==0 else [])) or "No known conflicting session",
                    "Inspect; never stop another bot automatically" if conflict or legacy==0 else ""))
    display=Path("/tmp/.X99-lock").exists() or Path("/tmp/.X11-unix/X99").exists()
    rows.append(row("Xvfb display","WARN" if display and not gw else "PASS",
                    "Display lock/socket present" if display else "No display lock",
                    "Verify owner before touching lock" if display and not gw else ""))
    ports=port_rows()
    rows.extend([port_check(ports,4002,"IBKR Java"),port_check(ports,8765,"OrderFlow Python")])
    for p in (7497,8766,8767):
        found=ports is not None and p in ports
        rows.append(row(f"Optional port {p}","WARN" if found else "UNKNOWN" if ports is None else "SKIP",
                        "Listening; inspect concurrent service" if found else "Not required"))
    tailscale,_=command("systemctl","is-active","--quiet","tailscaled")
    rows.append(row("Tailscale","PASS" if tailscale==0 else "WARN" if (runtime/"mobile_https_host").is_file() else "SKIP",
                    "Service active; phone route not tested" if tailscale==0 else "Service not confirmed",
                    "Check private mobile proxy if needed"))
    return rows

def nominal_closed(symbol,is_future,now):
    d=datetime.fromtimestamp(now,ET)
    hour=d.hour+d.minute/60
    if is_future:
        return d.weekday()==5 or (d.weekday()==6 and hour<18) or (d.weekday()==4 and hour>=17) or (d.weekday()<4 and 17<=hour<18)
    return d.weekday()>=5 or not 4<=hour<20

async def runtime_checks(c,visual,task,events,chart_health,demo=False):
    maint=maintenance_schedule()
    rows=[row("Web API","PASS","Private diagnostic endpoint responding"),row("IBKR maintenance","SKIP" if maint["active"] else "PASS",maint["detail"])]
    rows.append(row("Collector task","PASS" if task and not task.done() else "FAIL",
                    "Running" if task and not task.done() else "Missing/stopped","Inspect collector task failure"))
    ib=getattr(c,"ib",None)
    connected=bool(ib and ib.isConnected())
    state=getattr(c,"state","UNKNOWN")
    safe_state=state if state in ("CONNECTED","CONNECTING","DISCONNECTED","ERROR","IBKR_ERROR","DEMO","STARTING") else "UNKNOWN"
    if demo:rows.append(row("IBKR API","SKIP","Demo mode; no broker"))
    elif maint["active"]:rows.append(row("IBKR API","SKIP","Scheduled reset; collector "+safe_state+"; no probe until "+maint["end"]))
    elif connected:
        try:
            # Existing readonly client only; no subscriptions, orders or new login.
            await asyncio.wait_for(ib.reqCurrentTimeAsync(),3)
            rows.append(row("IBKR API","PASS" if state=="CONNECTED" else "WARN","Current-time response; collector "+safe_state,"Inspect collector status" if state!="CONNECTED" else ""))
        except Exception:
            rows.append(row("IBKR API","FAIL","Existing connection current-time request failed","Inspect Gateway/API and IBKR codes"))
    else:
        rows.append(row("IBKR API","FAIL","Collector "+safe_state+"; no connected client","Inspect Gateway login/API; no duplicate client"))
    try:
        c.db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
        rows.append(row("SQLite","PASS","Read query succeeds; not integrity check"))
    except Exception:rows.append(row("SQLite","FAIL","Read query failed","Inspect database/storage; do not delete"))
    if getattr(c,"watch_error",""):rows.append(row("Watchlist","WARN","Configuration reload error","Inspect watchlist privately"))
    else:rows.append(row("Watchlist","PASS","No reported reload error"))
    desired=c.desired()
    if not desired:rows.append(row("Streams","SKIP","No enabled desired streams"))
    for s in desired:
        if not re.fullmatch(r"[A-Z0-9.]{1,10}",s):continue
        if demo:
            rows.append(row("Stream "+s,"SKIP","Demo stream"));continue
        kinds=c.active.get(s,(None,[]))[1]
        error=getattr(c,"errors",{}).get(s,"")
        last=c.last_trade.get(s);q=c.quotes.get(s)
        age=None if last is None else max(0,int(time.monotonic()-last))
        fresh=age is not None and age<=30 and q is not None and time.monotonic()-q[3]<=15
        if maint["active"]:rows.append(row("Stream "+s,"SKIP","Scheduled reset; subscription checks deferred"))
        elif error:
            code=re.match(r"(\d{1,6}):",error)
            rows.append(row("Stream "+s,"FAIL","IBKR code "+code[1] if code else "Contract/subscription error","Inspect IBKR Activity"))
        elif len(kinds)<2:rows.append(row("Stream "+s,"WARN",f"{len(kinds)}/2 subscriptions","Check qualification and entitlement"))
        elif fresh:rows.append(row("Stream "+s,"PASS","Fresh trade and quote"))
        elif nominal_closed(s,c.futures.get(s,False),time.time()):rows.append(row("Stream "+s,"SKIP","Nominal closed hours; no fresh trade expected"))
        else:rows.append(row("Stream "+s,"WARN","No fresh trade/quote; "+("age unknown" if age is None else f"trade age {age}s"),"Confirm exchange session/holiday and entitlement"))
    gap=getattr(c,"gapfill",None)
    gt=getattr(c,"gap_task",None)
    if not gap:rows.append(row("Backfill","SKIP","Recovery disabled or demo"))
    elif maint["active"]:rows.append(row("Backfill","SKIP","New imports paused until "+maint["end"]))
    elif __import__("resource_guard").GUARD.reason:rows.append(row("Backfill","WARN",__import__("resource_guard").GUARD.reason,"Resource guard will resume when healthy"))
    elif not gt or gt.done():
        rows.append(row("Backfill","FAIL" if connected else "UNKNOWN","Historical worker not running","Inspect worker logs"))
    else:
        recent=events.read("backfill")["events"]
        errors=[e for e in recent if time.time()-e["ts"]<900 and ("failed" in e["detail"] or "retry" in e["detail"])]
        running=getattr(gap,"running_symbol",None)
        running=running if isinstance(running,str) and re.fullmatch(r"[A-Z0-9.]{1,10}",running) else "idle"
        rows.append(row("Backfill","WARN" if errors else "PASS",f"Worker active; {running}; {len(errors)} recent failure/retry events (bounded)","Inspect Backfill tab; completeness not tested" if errors else ""))
    recent=events.read("ibkr")["events"]
    codes=[e["detail"].split()[-1] for e in recent if e["event"]=="IBKR CODE" and time.time()-e["ts"]<900]
    codes=[v for v in dict.fromkeys(codes) if v.isdecimal()][-8:]
    rows.append(row("IBKR events","WARN" if any(v not in ({"2104","2106","2107","2108","2158"}|({"1100","1101","1102","2103","2105","2110","2157"} if maint["active"] else set())) for v in codes) else "PASS",
                    "Recent codes: "+(",".join(codes) or "none in buffer"),"Check code meanings and recovery events"))
    if not visual or not visual.enabled:rows.append(row("Paper execution","SKIP","Execution disabled"))
    else:
        v=getattr(visual,"ib",None)
        paper=bool(v and v.isConnected() and getattr(visual,"account",None))
        rows.append(row("Paper execution","PASS" if paper else "SKIP" if maint["active"] else "WARN","Existing paper connection ready" if paper else "Paper connection not confirmed","Scheduled reset; no diagnostic reconnect" if maint["active"] else "Inspect broker state; no order test"))
        try:
            n=visual.db.execute("SELECT count(*) FROM requests WHERE state IN ('sending','uncertain','pending')").fetchone()[0]
            rows.append(row("Order journal","WARN" if n else "PASS",f"{n} unresolved request(s)","Reconcile with IBKR; never resend" if n else ""))
        except Exception:rows.append(row("Order journal","UNKNOWN","Journal read unavailable","Inspect privately"))
    status=chart_health.get("status")
    rows.append(row("Chart API","PASS" if status=="OK" else "FAIL" if status=="ERROR" else "UNKNOWN",
                    "Last request "+str(status) if status in ("OK","ERROR") else "Not yet checked","Inspect Application Health"))
    return rows

def fetch_runtime():
    # Fixed loopback URL. Never accept a URL from web or Discord users.
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open("http://127.0.0.1:8765/api/diagnostics/runtime",timeout=8) as r:
            data=json.load(r)
        rows=data["checks"]
        if data.get("kind")!="ASJR diagnostics" or not isinstance(rows,list) or len(rows)>30:
            raise ValueError("Unexpected response")
        # Runtime emits only fixed sanitized diagnostic strings.
        if any(not isinstance(x,dict) or x.get("status") not in STATUSES or not all(isinstance(x.get(k),str) for k in ("name","evidence","action")) for x in rows):
            raise ValueError("Unexpected checks")
        return rows
    except Exception as exc:
        return [row("Web API","FAIL","Diagnostic endpoint unavailable ("+type(exc).__name__+")","Check port 8765, BOT logs and deployed version"),
                row("IBKR API","UNKNOWN","No running dashboard client available for probe","Check Gateway/login; no new client opened"),
                row("Runtime checks","UNKNOWN","Collector/DB/backfill/order state not tested","Restore API or inspect local logs")]

def report():
    maint=maintenance_schedule()
    host=host_checks()
    if maint["active"]:
        for x in host:
            if x["name"] in ("Gateway process","Port 4002") and x["status"]=="FAIL" and x["evidence"] in ("Not listening","No managed session detected"):
                x.update(status="SKIP",action="Scheduled reset; defer broker startup until "+maint["end"])
    rows=host+fetch_runtime()
    if not any(x["name"]=="IBKR maintenance" for x in rows):rows.append(row("IBKR maintenance","SKIP" if maint["active"] else "PASS",maint["detail"]))
    first=next((x for x in rows if x["status"]=="FAIL"),None)
    overall="FAIL" if first else "WARN" if any(x["status"] in ("WARN","UNKNOWN") for x in rows) else "PASS"
    return dict(kind="ASJR diagnostics",time=datetime.now(UK).strftime("%d/%m/%Y %H:%M:%S %Z"),
                overall=overall,first_failure=first,checks=rows)

def format_report(data,compact=False):
    lines=[f"ASJR HEALTH CHECK | {data['time']} | {data['overall']}"]
    if data["first_failure"]:
        x=data["first_failure"];lines.append("FIRST FAILURE: "+x["name"]+" | "+x["action"])
    else:lines.append("No definite failure; inspect WARN/UNKNOWN.")
    for i,x in enumerate(data["checks"],1):
        detail=x["evidence"][:44] if compact else x["evidence"]
        lines.append(f"{i:02d} {x['status']} {x['name']} | {detail}")
        if not compact and x["action"] and x["status"] in ("FAIL","WARN","UNKNOWN"):lines.append("   Next: "+x["action"])
    lines.append("Read-only. No repair or order sent.")
    return "\n".join(lines)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--compact",action="store_true");p.add_argument("--json",action="store_true")
    args=p.parse_args()
    data=report()
    print(json.dumps(data) if args.json else format_report(data,args.compact))
    raise SystemExit(2 if data["overall"]=="FAIL" else 0)
