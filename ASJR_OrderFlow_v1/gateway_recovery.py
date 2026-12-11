"""Single managed PAPER Gateway recovery preflight. No order or data mutations."""
import asyncio
import logging
import os
from pathlib import Path
import subprocess

LOG = logging.getLogger("orderflow")
ROOT = Path(__file__).resolve().parent
MANAGED_RUNTIME = Path("/root/trading/ASJR_OrderFlow_runtime/live")
SCRIPT = ROOT / "gateway.sh"


def managed(runtime):
    return (Path(runtime).resolve() == MANAGED_RUNTIME
            and os.getenv("OF_IB_HOST", "127.0.0.1") == "127.0.0.1"
            and os.getenv("OF_IB_PORT", "4002") == "4002")


async def _command(action):
    try:
        result = await asyncio.to_thread(
            subprocess.run, ["/bin/bash", str(SCRIPT), action],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, timeout=85, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        LOG.warning("GATEWAY AUTO | %s | %s", action, type(exc).__name__)
        return False
    # Shell outputs fixed statuses and classified log events only.
    for line in result.stdout.splitlines():
        if line.startswith(("GATEWAY AUTO |", "GATEWAY |", "GATEWAY LOG |")):
            LOG.info("%s", line[:220])
    return result.returncode == 0


async def ensure_gateway(runtime):
    """Check on every attempt; never manage a remote/test/unowned runtime."""
    if not managed(runtime):
        return True
    return await _command("ensure")


async def acknowledge_gateway(runtime):
    """Reset the outage budget only after successful IB API handshake."""
    if managed(runtime):
        await _command("acknowledge")
