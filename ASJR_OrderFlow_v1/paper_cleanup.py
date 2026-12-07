"""Manual account-wide paper cleanup through the local authenticated dashboard."""
import json
import sys
import uuid
from urllib.request import Request,urlopen
from urllib.error import HTTPError

ROOT="http://127.0.0.1:8765"
def call(path,data=None):
    headers={"Origin":ROOT,"Content-Type":"application/json"}
    r=Request(ROOT+path,data=json.dumps(data).encode() if data is not None else None,headers=headers)
    with urlopen(r,timeout=600) as res:return json.load(res)

def main():
    s=call("/api/paper-account")
    print("PAPER ACCOUNT | positions:",len(s["positions"]),"open orders:",len(s["orders"]))
    for p in s["positions"]:print("POSITION",p["contract"],p["type"],p["quantity"])
    for o in s["orders"]:print("ORDER",o["contract"],o["side"],o["quantity"],o["status"])
    print("Unresolved ASJR requests:",len(s["unresolved"]))
    if len(sys.argv)<2 or sys.argv[1]!="close-all":
        print("Read-only. Run with close-all to request account-wide flatten.")
        return
    if input("Cancel ALL paper orders and market-close ALL positions? Type CLOSE ALL PAPER: ")!="CLOSE ALL PAPER":
        print("No orders sent.");return
    print(call("/api/paper-account/action",dict(action="flatten",confirmed=True,
          token=s["token"],request_id=str(uuid.uuid4()))))
if __name__=="__main__":
    try:main()
    except HTTPError as e:
        print("STOP:",e.code,e.read().decode());raise SystemExit(1)
    except Exception as e:
        print("STOP:",type(e).__name__,str(e),"; inspect IBKR before retrying");raise SystemExit(1)
