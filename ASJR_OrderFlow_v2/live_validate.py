"""Opt-in, read-only live validation on the existing VPS. No broker commands.

Run in baseline mode before promotion, candidate mode after an approved read-only
candidate activation. No subscriptions or symbol switches. Outputs aggregate
measurements only; no market prices, account identifiers, raw logs or payloads.
"""
import argparse
import asyncio
import hashlib
import json
import math
import os
import statistics
import time
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

BASE = "http://127.0.0.1:8765"
VENDOR_SHA256 = "bcdca2a528db7c9b386918c99c544bde3eda3f0204ec2d23a64411d4cb4686c9"
IDENTITY = ("symbol", "contract", "day")
FIELDS = ("reference_levels", "levels", "profile", "previous_session_profile",
          "current_session_profile", "reference_status", "tick_coverage_by_day")
LIMIT = 16 * 1024 * 1024
TIMEFRAMES = (1, 5, 15, 60, 240)


def frames_arg(raw):
    try: values = tuple(int(v) for v in raw.split(","))
    except (ValueError, AttributeError): raise argparse.ArgumentTypeError("Invalid timeframe list")
    if not 1 <= len(values) <= 3 or len(set(values)) != len(values) or any(v not in TIMEFRAMES for v in values):
        raise argparse.ArgumentTypeError("Choose 1–3 distinct supported timeframes")
    return values
OPENER = build_opener(ProxyHandler({}))


def get(path):
    with OPENER.open(BASE + path, timeout=10) as response:
        content = response.read(LIMIT + 1)
    if len(content) > LIMIT:
        raise ValueError("Oversized API response")
    return json.loads(content), len(content)


def fresh(s):
    age, stamp = s.get("age"), s.get("last_ts")
    return (s.get("status") == "RECEIVING" and not s.get("demo")
            and not s.get("error") and not s.get("source_error")
            and type(age) in (int, float) and 0 <= age <= 30
            and type(stamp) in (int, float) and -5 <= time.time()-stamp <= 30)


def key(s):
    return tuple(s.get(k) for k in IDENTITY)


def apply(previous, message):
    revision = message.get("revision")
    if type(revision) is not int or revision < 1:
        raise ValueError("Invalid revision")
    if message.get("type") == "snapshot":
        data = message.get("data")
        if not isinstance(data, dict) or not isinstance(data.get("bars"), list):
            raise ValueError("Invalid snapshot")
        if previous and revision <= previous[0]:
            raise ValueError("Old snapshot")
        return revision, data
    if (message.get("type") != "patch" or not previous
            or message.get("base_revision") != previous[0] or revision != previous[0]+1):
        raise ValueError("Invalid patch sequence")
    changed, removed = message.get("set"), message.get("remove")
    if not isinstance(changed, dict) or not isinstance(removed, list):
        raise ValueError("Invalid patch fields")
    if any(k in (*IDENTITY, "timeframe", "bars") for k in list(changed)+removed):
        raise ValueError("Identity changed in patch")
    data = dict(previous[1], **changed)
    for name in removed:
        data.pop(name, None)
    if "bars" in message:
        start, tail = message["bars"]["start"], message["bars"]["tail"]
        if type(start) is not int or not 0 <= start <= len(data["bars"]) or not isinstance(tail, list):
            raise ValueError("Invalid bar offset")
        data["bars"] = data["bars"][:start]+tail
    return revision, data


def compare(before, candidate, after, cutoff):
    """Only compare data unchanged across the two bracketing V1 reads."""
    if not (key(before) == key(candidate) == key(after)):
        return {"status": "INCONCLUSIVE", "reason": "Ticker/session changed"}
    def indexed(s):
        return {b["time"]: b for b in s["bars"] if b["time"] < cutoff}
    a, b, c = map(indexed, (before, candidate, after))
    stable = [t for t in a if t in c and a[t] == c[t]]
    mismatch = sum(t not in b or a[t] != b[t] for t in stable)
    extra = sum(t not in a and t not in c for t in b)
    comparable = [k for k in FIELDS if k in before and k in after and before[k] == after[k]]
    def equal_section(k):
        actual=candidate.get(k)
        if k=='reference_levels' and isinstance(actual,dict) and isinstance(before[k],dict) and candidate.get('opening_range_minutes')==15 and candidate.get('opening_range_status')=='15m RTH official OHLCV':
            actual={name:value for name,value in actual.items() if name not in ('orh','orl') or name in before[k]}
        return k in candidate and actual==before[k]
    unequal = [k for k in comparable if not equal_section(k)]
    return {"status": "FAIL" if mismatch or extra or unequal else "PASS" if stable else "INCONCLUSIVE",
            "stable_closed_bars": len(stable), "mismatched_bars": mismatch,
            "extra_bars": extra, "stable_sections": comparable, "mismatched_sections": unequal}


def proc(pid):
    root = Path("/proc")
    fields = (root/str(pid)/"stat").read_text().rsplit(")", 1)[1].split()
    info = dict(line.split(":", 1) for line in (root/"meminfo").read_text().splitlines())
    kb = lambda name: int(info[name].split()[0])
    return {"start": int(fields[19]), "ticks": int(fields[11])+int(fields[12]),
            "rss_mib": int(fields[21])*os.sysconf("SC_PAGE_SIZE")/1048576,
            "ram_percent": 100*(1-kb("MemAvailable")/kb("MemTotal")),
            "swap_used_mib": (kb("SwapTotal")-kb("SwapFree"))/1024,
            "monotonic": time.monotonic()}


def resource_summary(samples):
    first, last = samples[0], samples[-1]
    if any(x["start"] != first["start"] for x in samples):
        raise ValueError("Server process changed during measurement")
    elapsed = last["monotonic"]-first["monotonic"]
    if elapsed <= 0:
        raise ValueError("Insufficient resource measurements")
    return {"duration_seconds": round(elapsed, 2),
            "average_cpu_cores": round((last["ticks"]-first["ticks"])/os.sysconf("SC_CLK_TCK")/elapsed, 3),
            "peak_rss_mib": round(max(x["rss_mib"] for x in samples), 1),
            "peak_host_ram_percent": round(max(x["ram_percent"] for x in samples), 1),
            "swap_growth_mib": round(max(0, max(x["swap_used_mib"] for x in samples)-first["swap_used_mib"]), 1)}


def latency(values):
    if not values:
        return None
    vals = sorted(values)
    return {"p50_ms": round(statistics.median(vals), 2),
            "p95_ms": round(vals[math.ceil(len(vals)*.95)-1], 2),
            "samples": len(vals)}


def baseline(pid, minutes, seconds):
    frames = (minutes,) if isinstance(minutes, int) else tuple(minutes)
    samples = [proc(pid)]
    results = {m: dict(times=[], bytes=0, messages=0) for m in frames}
    end = time.monotonic()+seconds
    original = None
    while time.monotonic() < end:
        round_start = time.monotonic()
        for m in frames:
            start = time.monotonic()
            state, size = get("/api/state?minutes="+str(m))
            if not fresh(state):
                raise ValueError("V1 source unavailable/stale")
            if original is None: original = key(state)
            if key(state) != original:
                raise ValueError("Selected instrument/session changed")
            r = results[m]
            r["times"].append((time.monotonic()-start)*1000)
            r["bytes"] += size
            r["messages"] += 1
            samples.append(proc(pid))
            if samples[-1]["ram_percent"] >= 85:
                raise ValueError("RAM resource guard threshold reached")
        time.sleep(max(0,min(2-(time.monotonic()-round_start),end-time.monotonic())))
    samples.append(proc(pid))
    return {"mode":"V1 market-only", "messages":sum(r["messages"] for r in results.values()),
            "payload_bytes":sum(r["bytes"] for r in results.values()),
            "frames":{str(m):dict(messages=r["messages"],payload_bytes=r["bytes"],
                                  api_wall_time=latency(r["times"])) for m,r in results.items()},
            "resources":resource_summary(samples)}


def overall_parity(results):
    statuses = [r.get("status") for r in results.values()]
    return "FAIL" if "FAIL" in statuses else "PASS" if statuses and all(s=="PASS" for s in statuses) else "INCONCLUSIVE"


async def candidate(pid, minutes, seconds):
    import websockets
    frames = (minutes,) if isinstance(minutes,int) else tuple(minutes)
    capability,_ = await asyncio.to_thread(get,"/api/v2/paper/capability")
    if capability.get("enabled") is not False:
        raise ValueError("Disable V2 paper execution before read-only validation")
    before={}
    for m in frames:
        before[m],_ = await asyncio.to_thread(get,"/api/state?minutes="+str(m))
    original=key(before[frames[0]])
    if any(not fresh(s) or key(s)!=original for s in before.values()):
        raise ValueError("V1 source stale or identity changed")
    cutoffs={m:int(time.time())//(m*60)*(m*60) for m in frames}
    stats={m:dict(current=None,initial=None,times=[],builds=[],messages=0,
                  snapshots=0,patches=0,bytes=0,updates=0,stamp=None) for m in frames}
    samples=[proc(pid)]
    url="ws://127.0.0.1:8765/api/v2/stream?frames="+",".join(map(str,frames))
    async with websockets.connect(url,origin=BASE,open_timeout=8,max_size=LIMIT) as ws:
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            try: raw=await asyncio.wait_for(ws.recv(),min(20,max(.01,end-time.monotonic())))
            except asyncio.TimeoutError:
                if time.monotonic()>=end: break
                raise
            start=time.monotonic()
            message=json.loads(raw)
            m=message.get("timeframe")
            if type(m) is not int or m not in stats:
                raise ValueError("Unexpected timeframe")
            r=stats[m]
            r["bytes"]+=len(raw.encode() if isinstance(raw,str) else raw)
            r["messages"]+=1
            typ=message.get("type")
            if typ=="waiting": raise ValueError("V2 sampling degraded")
            if typ in ("snapshot","patch"):
                r["current"]=apply(r["current"],message)
                state=r["current"][1]
                if not fresh(state) or key(state)!=original or state.get("timeframe")!=m:
                    raise ValueError("V2 feed stale or identity changed")
                if r["initial"] is None: r["initial"]=state
                stamp=state.get("last_ts")
                if r["stamp"] is not None and stamp>r["stamp"]:r["updates"]+=1
                r["stamp"]=stamp
                r["snapshots"]+=int(typ=="snapshot")
                r["patches"]+=int(typ=="patch")
                value=message.get("health",{}).get("elapsed_ms")
                if type(value) in (int,float) and math.isfinite(value) and value>=0:r["builds"].append(value)
            elif typ!="heartbeat" or not r["current"] or message.get("revision")!=r["current"][0]:
                raise ValueError("Invalid heartbeat")
            r["times"].append((time.monotonic()-start)*1000)
            samples.append(proc(pid))
            if samples[-1]["ram_percent"]>=85:raise ValueError("RAM resource guard threshold reached")
    samples.append(proc(pid))
    result={}
    for m,r in stats.items():
        after,_=await asyncio.to_thread(get,"/api/state?minutes="+str(m))
        if r["initial"] is None or not fresh(after):raise ValueError("No comparable fresh data")
        parity=compare(before[m],r["initial"],after,cutoffs[m])
        if (not r["updates"] or not fresh(r["current"][1])) and parity["status"]=="PASS":
            parity["status"]="INCONCLUSIVE"
            parity["reason"]="No advancing or fresh final trade timestamp"
        result[str(m)]=dict(messages=r["messages"],snapshots=r["snapshots"],patches=r["patches"],
                            payload_bytes=r["bytes"],advancing_trade_timestamps=r["updates"],
                            server_snapshot_build_time=latency(r["builds"]),
                            probe_decode_apply_time=latency(r["times"]),parity=parity)
    return dict(mode="V2 market-only",messages=sum(r["messages"] for r in result.values()),
                payload_bytes=sum(r["payload_bytes"] for r in result.values()),
                frames=result,resources=resource_summary(samples),
                parity=dict(status=overall_parity({m:r["parity"] for m,r in result.items()})))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("baseline","candidate"))
    parser.add_argument("--pid", type=int, required=True, help="Confirmed OrderFlow server PID, port 8765")
    selection=parser.add_mutually_exclusive_group()
    selection.add_argument("--minutes", type=int, choices=TIMEFRAMES, default=5)
    selection.add_argument("--frames", type=frames_arg, help="Up to three distinct timeframes, e.g. 5,15,60")
    parser.add_argument("--seconds", type=int, default=60)
    args=parser.parse_args()
    if not 15<=args.seconds<=3600 or args.pid<=1:
        parser.error("Use 15–3600 seconds and the confirmed server PID")
    try:
        cmdline=(Path("/proc")/str(args.pid)/"cmdline").read_bytes().split(b"\0")
        if not any(Path(os.fsdecode(v)).name=="server.py" for v in cmdline):
            raise ValueError("PID is not the expected server.py process")
        if proc(args.pid)["ram_percent"]>=85:
            raise ValueError("RAM resource guard threshold reached")
        vendor=Path(__file__).resolve().parent.parent/"ASJR_OrderFlow_v1/web/vendor/lightweight-charts.standalone.production.js"
        verified=hashlib.sha256(vendor.read_bytes()).hexdigest()==VENDOR_SHA256
        if not verified:
            raise ValueError("V1 vendor differs from CI-tested artifact")
        frames=args.frames or (args.minutes,)
        data=baseline(args.pid,frames,args.seconds) if args.mode=="baseline" else asyncio.run(candidate(args.pid,frames,args.seconds))
        data.update(timeframes=list(frames),vendor_matches_ci=True,scope="market transport only; not browser or broker latency")
        print(json.dumps(data,indent=2,allow_nan=False))
        return 1 if data.get("parity",{}).get("status","PASS")!="PASS" else 0
    except (OSError,ValueError,KeyError,TypeError,asyncio.TimeoutError) as exc:
        # Only our fixed messages are emitted. External errors remain private.
        print(json.dumps({"status":"BLOCKED","error_type":type(exc).__name__}))
        return 1

if __name__=="__main__":
    raise SystemExit(main())
