namespace ASJR.Scanner;

internal sealed partial class ScannerManager
{
    // One explicitly confirmed paper exit; never automatically resubmit an uncertain order.
    sealed class PaperClose(PaperBracket bracket){
        public PaperBracket Bracket=bracket;
        public int Stage,PendingLeg=-1,Id=-1,Quantity;
        public DateTimeOffset Deadline=DateTimeOffset.UtcNow.AddSeconds(30),Snapshot;
        public double Reference;
        public bool Done,Failed,Seen,Acknowledged;
        public string State="";
    }
    PaperClose? paperClose;
    readonly Dictionary<int,PaperClose> closeOrders=new();
    bool PaperCloseBusy=>paperClose is {Done:false,Failed:false};
    static double RemainingPaper(PaperBracket p)=>p.Filled[0]-p.Filled[1]-p.Filled[2];
    public bool PaperCanClosePosition(int conId,int id)=>!PaperCloseBusy&&ApiConnected&&ib.Ready&&!HistoricalMode&&FindPaper(id) is {Confirmed:true,Failed:false,EditLeg:<0,CancelPending:false,ClosedAtMarket:false} p&&p.First==id&&p.Contract.ConId==conId&&p.Account==PaperAccount&&p.States[0]=="Filled"&&RemainingPaper(p)>0;
    public string BeginPaperClose(WorkspaceContract c,string account,int id){
        if(!PaperCanClosePosition(c.ConId,id)||FindPaper(id) is not { } p||p.Account!=account)return "No verified filled paper entry to close.";
        if(!MarketMath.IsRth(DateTimeOffset.UtcNow))return "Market close order is regular-hours only; use Gateway outside that window.";
        if(WorkspaceQuoteConId!=c.ConId||!ChartQuote.Fresh(DateTimeOffset.UtcNow))return "Fresh matching paper quote required.";
        paperClose=new(p);paperMessage="Paper close requested: verifying position and working orders.";
        Audit(p,0,"MARKET CLOSE REQUEST",paperMessage,qty:RemainingPaper(p));return paperMessage;
    }
    void CloseFail(PaperClose c,string message){
        c.Failed=true;c.Bracket.Failed=true;paperMessage="Paper close stopped — "+message+" Check Gateway/TWS immediately; do not resend.";
        AuditClose(c,"CLOSE UNCERTAIN",paperMessage);
    }
    void AuditClose(PaperClose c,string ev,string? detail=null,double? executed=null,double? qty=null){
        var p=c.Bracket;
        AddPaperActivity(new(DateTimeOffset.UtcNow,p.Account,p.Contract.Symbol,c.Id>0?c.Id:p.First,"Close",ev,c.Reference>0?c.Reference:null,"MKT ref",executed,qty,Detail:detail));
    }
    bool CloseSnapshotReady(PaperClose c){
        if(c.Snapshot==default){
            if(workspaceReportsActive&&(!positionsDone||!ordersDone||!executionsDone))return false;
            RequestWorkspaceReports(false,true);c.Snapshot=workspaceReportStart;return false;
        }
        return workspaceReportStart==c.Snapshot&&positionsDone&&ordersDone&&executionsDone&&workspaceReportCompleted>=c.Snapshot;
    }
    bool CheckCloseSnapshot(PaperClose c,bool final,out int qty){
        qty=0;var p=c.Bracket;double remaining=RemainingPaper(p);
        var other=ActivePapers(p.Contract.ConId,p.Account).Where(o=>o!=p).ToArray();
        if(other.Any(o=>o.Failed||!o.Confirmed||o.EditLeg>=0||o.CancelPending||o.Draft.Buy!=p.Draft.Buy||RemainingPaper(o)<0)){
            CloseFail(c,"Another bracket on this ticker is unresolved or opposite.");return false;
        }
        double aggregate=remaining+other.Sum(o=>o.ClosedAtMarket?0:RemainingPaper(o));
        double actual=workspacePositions.TryGetValue((p.Account,p.Contract.ConId),out var pos)?pos.Quantity:0;
        if(remaining<0||remaining>int.MaxValue||remaining!=Math.Truncate(remaining)||Math.Abs(actual-(p.Draft.Buy?aggregate:-aggregate))>0.000001){
            CloseFail(c,"Broker position does not match tracked bracket remainder.");return false;
        }
        int client=config.Int("Connection","ClientId");
        var working=workspaceOrders.Values.Where(o=>o.ConId==p.Contract.ConId&&(o.Account==p.Account||string.IsNullOrWhiteSpace(o.Account))&&!IsTerminal(o.Status)).ToArray();
        if(working.Any(o=>o.Account!=p.Account||o.ClientId!=client||
            (o.Id>=p.First&&o.Id<=p.First+2 ? final||o.Id==p.First : !other.Any(b=>o.Id>=b.First&&o.Id<=b.First+2&&!IsTerminal(b.States[o.Id-b.First]))))){
            CloseFail(c,"Other or unresolved working orders remain for this contract.");return false;
        }
        qty=(int)remaining;return true;
    }
    void PumpPaperClose(DateTimeOffset now){
        if(paperClose is not {Done:false,Failed:false} c)return;
        var p=c.Bracket;
        if(!ApiConnected||!ib.Ready||HistoricalMode||PaperAccount!=p.Account||p.Failed||now>c.Deadline){CloseFail(c,"Connection, acknowledgement or verification unavailable.");return;}
        try{
            if(c.Stage==0){
                if(!CloseSnapshotReady(c))return;
                if(!CheckCloseSnapshot(c,false,out _))return;
                c.Stage=1;c.Deadline=now.AddSeconds(30);paperMessage="Paper close: cancelling attached exits.";
            }
            if(c.Stage==1){
                if(c.PendingLeg>=0){if(!IsTerminal(p.States[c.PendingLeg]))return;c.PendingLeg=-1;}
                int leg=Enumerable.Range(1,2).FirstOrDefault(i=>!IsTerminal(p.States[i]));
                if(leg>0){
                    if(p.States[leg] is not ("Submitted" or "PreSubmitted"))return;
                    c.PendingLeg=leg;c.Deadline=now.AddSeconds(30);
                    Audit(p,leg,"CLOSE: CANCEL EXIT REQUEST");ib.CancelPaperOrder(p.First+leg);return;
                }
                c.Stage=2;c.Snapshot=default;c.Deadline=now.AddSeconds(30);paperMessage="Paper close: rechecking remaining position.";
            }
            if(c.Stage==2){
                if(!CloseSnapshotReady(c))return;
                if(!CheckCloseSnapshot(c,true,out int qty))return;
                if(qty==0){c.Done=true;p.ClosedAtMarket=true;p.LastUpdate=DateTimeOffset.UtcNow;paperMessage="Position already flat; no market exit sent.";AuditClose(c,"ALREADY FLAT");return;}
                if(!MarketMath.IsRth(now)||WorkspaceQuoteConId!=p.Contract.ConId||!ChartQuote.Fresh(now)){CloseFail(c,"Market session or matching fresh quote unavailable after cancelling exits.");return;}
                if(requestId>int.MaxValue-8||nextBrokerOrderId<0||nextBrokerOrderId>int.MaxValue-8){CloseFail(c,"Order ID unavailable.");return;}
                int id=Math.Max(nextBrokerOrderId,requestId+1);
                var order=ib.BuildPaperMarketClose(id,p.Account,!p.Draft.Buy,qty,p.First);
                requestId=id;nextBrokerOrderId=id+1;c.Id=id;closeOrders.Add(id,c);c.Quantity=qty;c.Reference=p.Draft.Buy?ChartQuote.Bid!.Value:ChartQuote.Ask!.Value;
                c.Stage=3;c.Deadline=now.AddSeconds(30);
                paperMessage=$"Paper market exit #{id} submitted; awaiting broker.";
                AuditClose(c,"MARKET EXIT SUBMIT",p.Draft.Buy?"SELL":"BUY",qty:qty);
                ib.PlacePaperOrder(id,p.Contract.Contract,order);
            }
        }catch(Exception ex){CloseFail(c,ex.GetBaseException().Message);}
    }
    bool CloseError(int id,int code,string message){
        if(!closeOrders.TryGetValue(id,out var c))return false;
        if(!c.Done&&!c.Failed)CloseFail(c,$"IBKR {code}: {message}");return true;
    }
    bool CloseEvent(string name,object?[] a,int id){
        if(paperClose is not { } c||c.Id<0||id!=c.Id)return false;
        var p=c.Bracket;
        if(name=="openOrder"&&a.Length>=4){
            var o=a[2];
            if(Int(o,"ClientId")!=config.Int("Connection","ClientId")||Str(o,"Account")!=p.Account||Int(a[1],"ConId")!=p.Contract.ConId||Str(o,"OrderType")!="MKT"||Int(o,"ParentId")!=0||Str(o,"Action")!=(p.Draft.Buy?"SELL":"BUY"))return true;
            c.Seen=true;
        }else if(name=="orderStatus"&&a.Length>=9&&Convert.ToInt32(a[8])==config.Int("Connection","ClientId")){
            string state=Convert.ToString(a[1])??"";
            double filled=BrokerNumber(a[2])??0;double? avg=BrokerNumber(a[4]);
            if(c.State!=state){c.State=state;AuditClose(c,"IBKR "+state,executed:avg>0?avg:null,qty:filled);}
            if(c.Failed||c.Done)return true;
            if((state is "Submitted" or "PreSubmitted" or "Filled")&&!c.Acknowledged){c.Acknowledged=true;try{System.Media.SystemSounds.Beep.Play();}catch{}}
            if(state=="Filled"&&filled==c.Quantity){c.Done=true;p.ClosedAtMarket=true;p.LastUpdate=DateTimeOffset.UtcNow;paperMessage=$"IBKR paper market exit filled #{id} | {filled} @ {avg:0.00}";}
            else if(state is "Cancelled" or "ApiCancelled" or "Inactive" or "Filled")CloseFail(c,"Market exit cancelled, inactive or fill quantity mismatch.");
        }
        return true;
    }
}
