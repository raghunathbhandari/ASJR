"""Optional hook for the external existing admin bot. Not registered automatically."""
import subprocess
from pathlib import Path
from ASJR_Analyst.Utils.discord_server_commands import _authorized, _short

SCRIPT=Path(__file__).resolve().parent/"bot.sh"
COMMANDS={"!ofstart":"start","!ofoff":"off","!ofstatus":"status","!oflogs":"logs"}

def handle_orderflow(text,author_id,*,is_admin=False,guild_id=None,channel_id=None):
    command=str(text).strip().lower()
    if command not in COMMANDS:
        return None
    if not _authorized(author_id,is_admin,channel_id,guild_id):
        return "ORDERFLOW | DENIED"
    try:
        p=subprocess.run(["/bin/bash",str(SCRIPT),COMMANDS[command]],capture_output=True,
                         text=True,timeout=30,stdin=subprocess.DEVNULL)
        return "ORDERFLOW | exit=%s\n%s"%(p.returncode,_short(p.stdout+"\n"+p.stderr))
    except (OSError,subprocess.TimeoutExpired) as exc:
        return "ORDERFLOW | ERROR | "+type(exc).__name__
