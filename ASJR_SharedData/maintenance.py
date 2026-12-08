"""Published North American paper-server reset schedule, not a live outage detector."""
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import time
ET=ZoneInfo("America/New_York")
UK=ZoneInfo("Europe/London")
SOURCE="https://www.interactivebrokers.com/en/software/systemStatus.php"
def schedule(now=None):
    d=datetime.fromtimestamp(time.time() if now is None else now,ET)
    def bounds(day):
        sat=day.weekday()==5
        return (day.replace(hour=0,minute=0 if sat else 15,second=0,microsecond=0),
                day.replace(hour=2 if sat else 1,minute=0 if sat else 45,second=0,microsecond=0))
    start,end=bounds(d)
    active=start<=d<end
    if d>=end:start,end=bounds(d+timedelta(days=1))
    fmt=lambda x:x.astimezone(UK).strftime("%d/%m/%Y %H:%M %Z")
    return dict(active=active,start=fmt(start),end=fmt(end),
                detail=("Scheduled IBKR maintenance running" if active else "Next scheduled IBKR maintenance")+" | "+fmt(start)+" to "+fmt(end),source=SOURCE)
def active(now=None):return schedule(now)["active"]
def blocked_message():return "Scheduled IBKR maintenance running; new orders paused until "+schedule()["end"]
