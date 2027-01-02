namespace ASJR.Scanner;

internal sealed partial class ScannerManager
{
    // One explicitly confirmed paper exit; never automatically resubmit an uncertain order.
    sealed class PaperClose(PaperBracket bracket,string kind){
        public string Kind=kind;
        public PaperBracket Bracket=bracket;
        public int Stage,PendingLeg=-1,Id=-1,Quantity;
        public DateTimeOffset Deadline=DateTimeOffset.UtcNow.AddSeconds(30),Snapshot;
        public double Reference;
        public double? OtherNet;
        public bool Done,Failed,Seen,Acknowledged,WorkingLimit;
        public string State="";
    }
    PaperClose? paperClose;
    readonly Dictionary<int,PaperClose> closeOrders=new();
    bool ActualCloseBusy=>paperClose is {Done:false,Failed:false,WorkingLimit:false}||recoveredClose!=null;
    bool PaperCloseBusy=>IndependentChanging||ActualCloseBusy;
    static double RemainingPaper(PaperBracket p)=>p.Filled[0]-p.Filled[1]-p.Filled[2]-p.MarketExitFilled;
    public bool PaperCanClosePosition(int conId,int id)=>(!PaperCloseBusy||PairXRecoveryAvailable&&PaperAccount is {} pairAccount&&!uncertainPairIds.ContainsKey((pairAccount,conId))&&!(exitPairRebuild is {} r&&r.Account==pairAccount&&r.Contract.ConId==conId))&&ApiConnected&&ib.Ready&&!HistoricalMode&&FindPaper(id) is {Confirmed:true,Failed:false,EditLeg:<0,CancelPending:false,ClosedAtMarket:false} p&&p.First==id&&p.Contract.ConId==conId&&p.Account==PaperAccount&&IsTerminal(p.States[0])&&RemainingPaper(p)>0&&!closeOrders.Values.Any(c=>c.Bracket==p&&!c.Done&&!c.Failed);
    // Preserve the RTH-only policy for market entries; X uses a normal limit exit outside RTH.
    internal static bool IsRegularOrderSession(DateTimeOffset now){
        var et=MarketMath.ET(now);
        return et.DayOfWeek is not (DayOfWeek.Saturday or DayOfWeek.Sunday)&&et.TimeOfDay>=TimeSpan.FromHours(9.5)&&et.TimeOfDay<TimeSpan.FromHours(MarketMath.RegularCloseHour(et.Date));
    }
    internal static string PaperCloseKind(DateTimeOffset now)=>IsRegularOrderSession(now)?"MKT":"LMT";
    internal static double? CloseLimitPrice(WorkspaceQuote q,bool buy,DateTimeOffset now){
        if(!q.Fresh(now))return null;
        double? price=buy?q.Ask:q.Bid;
        return price is >0&&double.IsFinite(price.Value)?price:null;
    }
    bool CloseQuoteReady(int conId,string kind,DateTimeOffset now){var q=TradingQuote(conId,now);return PaperCloseKind(now)==kind&&CloseLimitPrice(q,true,now).HasValue&&CloseLimitPrice(q,false,now).HasValue;}
    public string BeginPaperClose(WorkspaceContract c,string account,int id,string kind){
        if(!PaperCanClosePosition(c.ConId,id)||FindPaper(id) is not { } p||p.Account!=account)return "No verified filled entry to close.";
        if(!CloseQuoteReady(c.ConId,kind,DateTimeOffset.UtcNow))return "Close session changed or matching fresh real-time bid/ask unavailable.";
        paperClose=new(p,kind);paperMessage=$"Position {kind} close requested: verifying position and working orders.";
        Audit(p,0,kind+" CLOSE REQUEST",paperMessage,qty:RemainingPaper(p));return paperMessage;
    }
    void CloseFail(PaperClose c,string message){
        c.Failed=true;c.Bracket.Failed=true;paperMessage="Position close stopped — "+message+" Check Gateway/TWS immediately; do not resend.";
        AuditClose(c,"CLOSE UNCERTAIN",paperMessage);
    }
    void AuditClose(PaperClose c,string ev,string? detail=null,double? executed=null,double? qty=null){
        var p=c.Bracket;
        AddPaperActivity(new(DateTimeOffset.UtcNow,p.Account,p.Contract.Symbol,c.Id>0?c.Id:p.First,"Close",ev,c.Reference>0?c.Reference:null,c.Kind=="MKT"?"MKT ref":"LMT",executed,qty,Detail:detail));
    }
    bool CloseSnapshotReady(PaperClose c){
        if(c.Snapshot==default){
            if(workspaceReportsActive&&(!positionsDone||!ordersDone||!executionsDone))return false;
            RequestWorkspaceReports(false,true,false);c.Snapshot=workspaceReportStart;return false;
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
        double trackedNet=p.Draft.Buy?aggregate:-aggregate,extra=actual-trackedNet;
        if(remaining<0||remaining>int.MaxValue||remaining!=Math.Truncate(remaining)||Math.Abs(extra)>0.000001&&Math.Sign(extra)!=(p.Draft.Buy?1:-1)){
            CloseFail(c,"Broker position does not cover the tracked bracket remainder.");return false;
        }
        if(c.OtherNet.HasValue&&Math.Abs(extra-c.OtherNet.Value)>0.000001){CloseFail(c,"Untracked net position changed during close.");return false;}
        c.OtherNet=extra;
        int client=config.Int("Connection","ClientId");
        var working=workspaceOrders.Values.Where(o=>o.ConId==p.Contract.ConId&&(o.Account==p.Account||string.IsNullOrWhiteSpace(o.Account))&&!IsTerminal(o.Status)).ToArray();
        if(working.Any(o=>o.Account!=p.Account||o.ClientId!=client||
            (o.Id>=p.First&&o.Id<=p.First+2 ? final||o.Id==p.First : !other.Any(b=>o.Id>=b.First&&o.Id<=b.First+2&&!IsTerminal(b.States[o.Id-b.First]))&&!IsVerifiedOtherExit(o,extra,p.Draft.Buy)))){
            CloseFail(c,"Other or unresolved working orders remain for this contract.");return false;
        }
        qty=(int)remaining;return true;
    }
    bool IsVerifiedOtherExit(WorkspaceOrder o,double extra,bool buy){
        if(Math.Abs(extra)<.000001||o.Action!=(buy?"SELL":"BUY")||o.Type is not ("STP" or "LMT")||o.Quantity>Math.Abs(extra))return false;
        return chartRecoveredOrderObjects.TryGetValue(OrderKey(o.ClientId,o.Id,o.PermId),out var source)&&Int(source.Order,"ParentId")>0;
    }
    void PumpPaperClose(DateTimeOffset now){
        if(recoveredClose!=null){PumpRecoveredClose(now);return;}
        if(paperClose is not {Done:false,Failed:false,WorkingLimit:false} c)return;
        var p=c.Bracket;
        if(!ApiConnected||!ib.Ready||HistoricalMode||PaperAccount!=p.Account||p.Failed){CloseFail(c,"Connection or verification unavailable.");return;}
        try{
            if(now>c.Deadline){
                CloseFail(c,"Acknowledgement or verification timeout.");return;
            }
            if(c.Stage==0){
                if(!CloseSnapshotReady(c))return;
                if(!CheckCloseSnapshot(c,false,out _))return;
                if(!CloseQuoteReady(p.Contract.ConId,c.Kind,now)){CloseFail(c,"Session or fresh quote unavailable before cancelling exits.");return;}
                c.Stage=1;c.Deadline=now.AddSeconds(30);paperMessage="Position close: cancelling attached exits.";
            }
            if(c.Stage==1){
                if(!CloseQuoteReady(p.Contract.ConId,c.Kind,now)){CloseFail(c,"Close session or matching fresh quote unavailable while cancelling exits.");return;}
                if(c.PendingLeg>=0){if(!IsTerminal(p.States[c.PendingLeg]))return;c.PendingLeg=-1;c.Stage=0;c.Snapshot=default;c.Deadline=now.AddSeconds(30);return;}
                int leg=Enumerable.Range(1,2).FirstOrDefault(i=>workspaceOrders.Values.Any(o=>o.Id==p.First+i&&o.ClientId==config.Int("Connection","ClientId")&&o.Account==p.Account&&o.ConId==p.Contract.ConId&&!IsTerminal(o.Status)));
                if(leg>0){
                    if(!p.Seen[leg]||!CanCancelBrokerState(p.States[leg]))return;
                    c.PendingLeg=leg;c.Deadline=now.AddSeconds(30);
                    Audit(p,leg,"CLOSE: CANCEL EXIT REQUEST");ib.CancelPaperOrder(p.First+leg);return;
                }
                c.Stage=2;c.Snapshot=default;c.Deadline=now.AddSeconds(30);paperMessage="Position close: rechecking remaining position.";
            }
            if(c.Stage==2){
                if(!CloseSnapshotReady(c))return;
                if(!CheckCloseSnapshot(c,true,out int qty))return;
                if(qty==0){c.Done=true;p.ClosedAtMarket=true;p.LastUpdate=DateTimeOffset.UtcNow;paperMessage="Position already flat; no exit sent.";AuditClose(c,"ALREADY FLAT");return;}
                if(!CloseQuoteReady(p.Contract.ConId,c.Kind,now)){CloseFail(c,"Close session or matching fresh quote unavailable after cancelling exits.");return;}
                if(requestId>int.MaxValue-8||nextBrokerOrderId<0||nextBrokerOrderId>int.MaxValue-8){CloseFail(c,"Order ID unavailable.");return;}
                int id=Math.Max(nextBrokerOrderId,requestId+1);
                c.Reference=CloseLimitPrice(TradingQuote(p.Contract.ConId,now),!p.Draft.Buy,now)!.Value;
                var order=ib.BuildPaperPositionClose(id,p.Account,!p.Draft.Buy,qty,p.First,c.Kind,c.Reference);
                requestId=id;nextBrokerOrderId=id+1;c.Id=id;closeOrders.Add(id,c);c.Quantity=qty;
                c.Stage=3;c.Deadline=now.AddSeconds(30);
                paperMessage=$"Position {c.Kind} exit #{id} submitted{(c.Kind=="LMT"?$" at {c.Reference:0.####}":"")}; awaiting broker.";
                AuditClose(c,c.Kind+" EXIT SUBMIT",p.Draft.Buy?"SELL":"BUY",qty:qty);
                ib.PlacePaperOrder(id,p.Contract.Contract,order);
            }
        }catch(Exception ex){CloseFail(c,ex.GetBaseException().Message);}
    }
    internal static bool CloseProcessingNotice(int code,string message)=>code==2109&&message.Contains("Outside Regular Trading Hours",StringComparison.OrdinalIgnoreCase)&&message.Contains("ignored",StringComparison.OrdinalIgnoreCase)&&message.Contains("being processed",StringComparison.OrdinalIgnoreCase);
    bool CloseError(int id,int code,string message){
        if(recoveredClose is { } recovered&&recovered.ExitId>0&&recovered.ExitId==id){
            AuditRecoveredClose(recovered,"IBKR RESPONSE "+code,message);if(code!=202&&!IsScheduledOrderWarning(code,message)&&!CloseProcessingNotice(code,message))FailRecoveredClose(recovered,$"IBKR {code}: {message}");
            return true;
        }
        if(!closeOrders.TryGetValue(id,out var c))return false;
        if(code==202||IsScheduledOrderWarning(code,message)||CloseProcessingNotice(code,message)){AuditClose(c,"IBKR RESPONSE "+code,message);return true;} // Wait for the terminal status and actual filled quantity.
        if(!c.Done&&!c.Failed)CloseFail(c,$"IBKR {code}: {message}");return true;
    }
    bool CloseEvent(string name,object?[] a,int id){
        if(recoveredClose is { } recovered&&recovered.ExitId>0&&id==recovered.ExitId){
            if(name=="orderStatus"&&a.Length>=9&&Convert.ToInt32(a[8])==config.Int("Connection","ClientId")){
                string state=Convert.ToString(a[1])??"";
                double filled=BrokerNumber(a[2])??0;
                if(recovered.LastState!=state||filled!=recovered.LastFilled){recovered.LastState=state;recovered.LastFilled=filled;AuditRecoveredClose(recovered,"IBKR "+state,quantity:filled,executed:BrokerNumber(a[4]));}
                if(state is "Cancelled" or "ApiCancelled" or "Filled"){
                    if(filled<0||filled>recovered.ExitQuantity||(state=="Filled"&&filled!=recovered.ExitQuantity)){FailRecoveredClose(recovered,"Exit fill quantity mismatch.");return true;}
                    if(recovered.TerminalAt==default){recovered.TerminalAt=DateTimeOffset.UtcNow;recovered.TerminalFilled=filled;recovered.Deadline=DateTimeOffset.UtcNow.AddSeconds(30);}
                    int perm=Convert.ToInt32(a[5]);if(CloseTerminalProof(perm,state,BrokerNumber(a[2]),recovered.ExitQuantity))recovered.TerminalPerm=perm;
                    paperMessage=$"Recovered exit #{id} {state}; verifying remaining position.";
                }else if(state=="Inactive")FailRecoveredClose(recovered,$"Exit #{id} inactive; verify remaining position.");
                else if(state is "Submitted" or "PreSubmitted")paperMessage=$"Recovered {recovered.Kind} exit #{id}: {state}, filled {filled:0.####}; awaiting broker position.";
            }
            return true;
        }
        // A late terminal callback can resolve a previously uncertain sent close.
        var uncertain=uncertainRecoveredCloses.Values.FirstOrDefault(x=>x.ExitId==id);
        if(uncertain!=null){
            if(name=="orderStatus"&&a.Length>=9&&Convert.ToInt32(a[8])==config.Int("Connection","ClientId")){
                string status=Convert.ToString(a[1])??"";int perm=Convert.ToInt32(a[5]);double? filled=BrokerNumber(a[2]);
                if(CloseTerminalProof(perm,status,filled,uncertain.ExitQuantity)&&uncertain.TerminalPerm==0){
                    uncertain.TerminalPerm=perm;uncertain.TerminalAt=DateTimeOffset.UtcNow;uncertain.TerminalFilled=filled!.Value;
                    brokerSnapshotDirty=true;AuditRecoveredClose(uncertain,"CLOSE TERMINAL RECEIVED",status,filled);
                }
            }
            return true;
        }
        if(!closeOrders.TryGetValue(id,out var c))return false;
        var p=c.Bracket;
        if(name=="openOrder"&&a.Length>=4){
            var o=a[2];
            if(Int(o,"ClientId")!=config.Int("Connection","ClientId")||Str(o,"Account")!=p.Account||Int(a[1],"ConId")!=p.Contract.ConId||Str(o,"OrderType")!=c.Kind||Int(o,"ParentId")!=0||Str(o,"Action")!=(p.Draft.Buy?"SELL":"BUY"))return true;
            c.Seen=true;
            if(c.Kind=="LMT"&&!c.Done&&!c.Failed&&!c.WorkingLimit&&Int(o,"PermId")>0&&Num(o,"TotalQuantity")==c.Quantity&&Num(o,"LmtPrice")==c.Reference&&CanModifyBrokerState(Str(a[3],"Status"))){
                c.WorkingLimit=true;paperMessage=$"IBKR limit exit #{id} working at {c.Reference:0.####}; move or cancel its chart line.";
                AuditClose(c,"LMT EXIT WORKING",paperMessage,qty:c.Quantity);
            }
        }else if(name=="orderStatus"&&a.Length>=9&&Convert.ToInt32(a[8])==config.Int("Connection","ClientId")){
            string state=Convert.ToString(a[1])??"";
            double filled=BrokerNumber(a[2])??0;double? avg=BrokerNumber(a[4]);
            if(c.State!=state){c.State=state;AuditClose(c,"IBKR "+state,executed:avg>0?avg:null,qty:filled);}
            if(c.Failed||c.Done)return true;
            if((state is "Submitted" or "PreSubmitted" or "Filled")&&!c.Acknowledged){c.Acknowledged=true;OrderTing.Play();}
            if(state=="Filled"&&filled==c.Quantity){c.Done=true;p.MarketExitFilled+=filled;p.ClosedAtMarket=true;p.LastUpdate=DateTimeOffset.UtcNow;paperMessage=$"IBKR {c.Kind} exit filled #{id} | {filled} @ {avg:0.00}";}
            else if(state is ("Cancelled" or "ApiCancelled")&&filled>=0&&filled<=c.Quantity){
                // Confirmed terminal order, not an uncertain submission. A later explicit X re-verifies the broker remainder before sending anything.
                c.Done=true;p.MarketExitFilled+=filled;p.ClosedAtMarket=RemainingPaper(p)==0;p.LastUpdate=DateTimeOffset.UtcNow;
                paperMessage=$"Position {c.Kind} close {state}; filled {filled:0.####}, bracket remainder {RemainingPaper(p):0.####}. Review position/protection before another close.";
            }
            else if(state is "Inactive" or "Filled" or "Cancelled" or "ApiCancelled")CloseFail(c,$"{c.Kind} exit {state}, filled {filled:0.####}; verify remaining position.");
        }
        return true;
    }
    const int RecoveredPositionActionId=int.MaxValue;
    sealed class RecoveredClose(WorkspaceContract contract,string account,double quantity,string kind){
        public string Kind=kind;
        public WorkspaceContract Contract=contract;
        public string Account=account;
        public double Quantity=quantity;
        public DateTimeOffset Deadline=DateTimeOffset.UtcNow.AddSeconds(60),Snapshot,NextSnapshot;
        public int Stage,ExitId,ExitQuantity;
        public DateTimeOffset TerminalAt,FailedAt;
        public int TerminalPerm;
        public double TerminalFilled;
        public double Reference,LastFilled;
        public string LastState="";
        public HashSet<int> Cancelled=new();
        public Dictionary<int,int> PairResolution=new();
        public HashSet<int> PairTerminal=new();
    }
    RecoveredClose? recoveredClose;
    readonly Dictionary<(string,int),RecoveredClose> uncertainRecoveredCloses=new();
    public bool PaperCanCloseRecovered(int conId,int id)=>id==RecoveredPositionActionId&&ApiConnected&&ib.Ready&&!HistoricalMode&&PaperAccount is { } account&&(!PositionChangeBlocked(account,conId)||PairXRecoveryAvailable)&&!uncertainRecoveredCloses.ContainsKey((account,conId))&&!ActivePapers(conId,account).Any()&&chartBrokerPositions.TryGetValue((account,conId),out var pos)&&pos.Quantity!=0&&Math.Abs(pos.Quantity)<=int.MaxValue&&pos.Quantity==Math.Truncate(pos.Quantity);
    readonly Dictionary<int,(int Perm,string Status,double Filled)> pairTerminalEvidence=new();
    public string LogPositionCloseBlocked(WorkspaceContract c,string account,string? reason=null){
        reason??=PositionChangeBlocked(account,c.ConId)?PositionChangeBlockReason(account,c.ConId):
            uncertainRecoveredCloses.ContainsKey((account,c.ConId))?"Prior close outcome uncertain; verify IBKR before another close.":"Position is not verified for a close; refresh broker reports.";
        AddPaperActivity(new(DateTimeOffset.UtcNow,account,c.Symbol,0,"Close","CLOSE NOT SENT",Detail:reason));
        return paperMessage=reason;
    }
    public string BeginRecoveredClose(WorkspaceContract c,string account,int id,string kind){
        if(PaperAccount!=account||!PaperCanCloseRecovered(c.ConId,id))return "No verified recovered position to close.";
        if(!CloseQuoteReady(c.ConId,kind,DateTimeOffset.UtcNow))return "Close session changed or matching fresh real-time bid/ask unavailable.";
        var existing=WorkingFor(c.ConId,account).FirstOrDefault(o=>IsCloseLimitReference(o,ExitSource(o)));
        if(existing!=null)return LogPositionCloseBlocked(c,account,$"Limit close #{existing.Id} already working; use its own chart line to move or cancel.");
        var close=new RecoveredClose(c,account,chartBrokerPositions[(account,c.ConId)].Quantity,kind);
        foreach(int pairId in StopPairForPositionClose(account,c.ConId)){
            var order=chartBrokerOrders.Values.FirstOrDefault(o=>o.Id==pairId&&o.ClientId==config.Int("Connection","ClientId")&&o.Account==account&&o.ConId==c.ConId);
            close.PairResolution[pairId]=order?.PermId??0;
            if(pairTerminalEvidence.TryGetValue(pairId,out var terminal)&&PairCloseTerminalMatches(close.PairResolution[pairId],terminal.Perm,terminal.Status,terminal.Filled))close.PairTerminal.Add(pairId);
        }
        recoveredClose=close;
        if(close.PairResolution.Count>0)AuditRecoveredClose(close,"CLOSE ABORT OCA REBUILD",detail:"Resolve exact pair IDs "+string.Join(",",close.PairResolution.Keys)+" before exit.");
        AuditRecoveredClose(recoveredClose,"CLOSE REQUEST",quantity:Math.Abs(recoveredClose.Quantity));return paperMessage=$"Recovered {kind} close: verifying broker position and exits.";
    }
    void AuditRecoveredClose(RecoveredClose c,string evt,string? detail=null,double? quantity=null,double? executed=null){
        AddPaperActivity(new(DateTimeOffset.UtcNow,c.Account,c.Contract.Symbol,c.ExitId>0?c.ExitId:0,"Close",evt,c.Reference>0?c.Reference:null,c.Kind=="MKT"?"MKT ref":"LMT",executed,quantity,Detail:detail));
    }
    void FailRecoveredClose(RecoveredClose c,string reason){
        c.FailedAt=DateTimeOffset.UtcNow;recoveredClose=null;brokerSnapshotDirty=true;
        // A pre-submit failure cannot leave a live close order. The next explicit X must
        // still run the full position/order verification; never retry automatically.
        if(!CloseFailureNeedsBrokerProof(c.ExitId)){
            paperMessage="Recovered close stopped before submission: "+reason+" No close order sent; X can reverify IBKR.";
            log.Write("WARN",paperMessage);AuditRecoveredClose(c,"CLOSE NOT SENT",paperMessage);return;
        }
        uncertainRecoveredCloses[(c.Account,c.Contract.ConId)]=c;
        paperMessage="Recovered close stopped: "+reason+" Check IBKR immediately; do not resend.";
        log.Write("WARN",paperMessage);AuditRecoveredClose(c,"CLOSE UNCERTAIN",reason);
    }
    internal static bool CloseFailureNeedsBrokerProof(int exitId)=>exitId>0;
    internal static bool CloseTerminalProof(int perm,string status,double? filled,int quantity)=>
        perm>0&&quantity>0&&filled.HasValue&&double.IsFinite(filled.Value)&&filled.Value>=0&&filled.Value<=quantity&&
        (status is "Cancelled" or "ApiCancelled"||status=="Filled"&&filled.Value==quantity);
    internal static bool CanClearUncertainClose(bool terminalProven,bool freshSnapshot,bool priorStillWorking)=>
        terminalProven&&freshSnapshot&&!priorStillWorking;
    void ReconcileUncertainRecoveredCloses(){
        foreach(var pair in uncertainRecoveredCloses.ToArray()){
            var c=pair.Value;
            if(workspaceReportStart<=c.FailedAt||workspaceReportCompleted<workspaceReportStart)continue;
            var working=workspaceOrders.Values.Where(o=>o.ConId==c.Contract.ConId&&(o.Account==c.Account||string.IsNullOrEmpty(o.Account))&&!IsTerminal(o.Status)).ToArray();
            int client=config.Int("Connection","ClientId");
            bool priorWorking=working.Any(o=>o.Id==c.ExitId&&o.ClientId==client);
            bool terminal=CanClearUncertainClose(c.TerminalPerm>0&&c.TerminalAt!=default,workspaceReportStart>c.TerminalAt,priorWorking);
            double actual=workspacePositions.TryGetValue(pair.Key,out var p)?p.Quantity:0;
            bool limitWorking=c.Kind=="LMT"&&working.Length==1&&VerifiedWorkingCloseLimit(working[0],c.Account,c.Contract.ConId,client,c.ExitId,c.Quantity>0?"SELL":"BUY",c.ExitQuantity,c.Reference,brokerFilled.GetValueOrDefault(OrderKey(client,c.ExitId,working[0].PermId)),actual)&&recoveredOrderObjects.TryGetValue(OrderKey(client,c.ExitId,working[0].PermId),out var source)&&IsCloseLimitReference(working[0],source.Order);
            if(!terminal&&!limitWorking)continue;
            uncertainRecoveredCloses.Remove(pair.Key);
            AuditRecoveredClose(c,"CLOSE RECONCILED",limitWorking?"Exact limit close is working; use its chart line.":"Exact prior exit is terminal; fresh broker snapshot verified. X can recheck the current position.");
        }
    }
    internal static bool PairCloseTerminalMatches(int expectedPerm,int actualPerm,string status,double? filled)=>
        (expectedPerm==0||expectedPerm==actualPerm)&&status is ("Cancelled" or "ApiCancelled" or "Filled")&&filled.HasValue&&double.IsFinite(filled.Value)&&filled.Value>=0&&(status!="Filled"||filled.Value>0);
    void ObserveClosePairTerminal(int id,int client,int perm,string status,double? filled){
        if(client!=config.Int("Connection","ClientId"))return;
        if(PairCloseTerminalMatches(0,perm,status,filled))pairTerminalEvidence[id]=(perm,status,filled!.Value);
        if(recoveredClose is not {} c||!c.PairResolution.TryGetValue(id,out int expectedPerm)||
           !PairCloseTerminalMatches(expectedPerm,perm,status,filled))return;
        if(c.PairTerminal.Add(id))AuditRecoveredClose(c,"CLOSE PAIR TERMINAL",detail:$"#{id} {status}, filled {filled}; exact terminal acknowledgement.");
    }
    bool ResolvePairBeforeClose(RecoveredClose c){
        if(c.PairResolution.Count==0)return true;
        foreach(var item in c.PairResolution){
            int id=item.Key;
            if(c.PairTerminal.Contains(id)||!recoveredCancelRequested.Add(id))continue;
            AuditRecoveredClose(c,"CLOSE CANCEL PAIR REQUEST",detail:$"Exact local order #{id}; awaiting terminal acknowledgement.");
            try{ib.CancelPaperOrder(id);}catch(Exception ex){AuditRecoveredClose(c,"CLOSE PAIR CANCEL UNCERTAIN",detail:$"#{id}: {ex.GetBaseException().Message}");}
        }
        if(c.PairTerminal.Count!=c.PairResolution.Count)return false;
        foreach(int id in c.PairResolution.Keys)independentPending.Remove(id);
        ClearPairIds(c.Account,c.Contract.ConId,c.PairResolution.Keys);
        c.PairResolution.Clear();c.PairTerminal.Clear();c.Snapshot=default;
        AuditRecoveredClose(c,"CLOSE PAIR RESOLVED",detail:"All requested pair IDs terminal; refreshing broker position before normal close.");
        return true;
    }
    static bool IsCloseLimitReference(WorkspaceOrder o,object? source)=>o.Type=="LMT"&&Str(source,"OrderRef").StartsWith("ASJR-PAPER-CLOSE-",StringComparison.Ordinal);
    internal static bool VerifiedWorkingCloseLimit(WorkspaceOrder o,string account,int conId,int client,int id,string action,int qty,double price,double filled,double position)=>
        o.Account==account&&o.ConId==conId&&o.ClientId==client&&o.Id==id&&o.PermId>0&&o.Action==action&&o.Type=="LMT"&&
        o.Quantity==qty&&o.Limit.HasValue&&Math.Abs(o.Limit.Value-price)<.000001&&CanModifyBrokerState(o.Status)&&
        double.IsFinite(filled)&&filled>=0&&filled<qty&&Math.Abs(position-(action=="SELL"?1:-1)*(qty-filled))<.000001;
    void PumpRecoveredClose(DateTimeOffset now){
        if(recoveredClose is not { } c)return;
        if(!ApiConnected||!ib.Ready||HistoricalMode||PaperAccount!=c.Account){FailRecoveredClose(c,"Connection unavailable.");return;}
        try{
            if(now>c.Deadline){
                FailRecoveredClose(c,"Acknowledgement or verification timeout.");return;
            }
            if(!ResolvePairBeforeClose(c))return;
            if(c.Snapshot==default){
                if(now<c.NextSnapshot||workspaceReportsActive&&(!positionsDone||!ordersDone||!executionsDone))return;
                RequestWorkspaceReports(false,true,false);c.Snapshot=workspaceReportStart;c.NextSnapshot=now.AddSeconds(1);return;
            }
            if(workspaceReportStart!=c.Snapshot||!positionsDone||!ordersDone||!executionsDone||workspaceReportCompleted<c.Snapshot)return;
            double actual=workspacePositions.TryGetValue((c.Account,c.Contract.ConId),out var pos)?pos.Quantity:0;
            var working=workspaceOrders.Values.Where(o=>o.ConId==c.Contract.ConId&&(o.Account==c.Account||string.IsNullOrWhiteSpace(o.Account))&&!IsTerminal(o.Status)).ToArray();
            if(c.Stage>=2){
                if(c.TerminalAt!=default&&c.Snapshot<c.TerminalAt){c.Snapshot=default;return;}
                if(actual==0&&working.Length==0){recoveredClose=null;paperMessage="Recovered position flat, confirmed by IBKR.";return;}
                // A verified non-terminal limit close is an ordinary broker order, not a close lock.
                if(c.Kind=="LMT"&&c.TerminalAt==default&&working.Length==1){
                    var o=working[0];var key=OrderKey(o.ClientId,o.Id,o.PermId);
                    if(VerifiedWorkingCloseLimit(o,c.Account,c.Contract.ConId,config.Int("Connection","ClientId"),c.ExitId,c.Quantity>0?"SELL":"BUY",c.ExitQuantity,c.Reference,brokerFilled.GetValueOrDefault(key),actual)){
                        recoveredClose=null;paperMessage=$"IBKR limit exit #{o.Id} working at {c.Reference:0.####}; move or cancel its chart line.";
                        AuditRecoveredClose(c,"LMT EXIT WORKING",paperMessage,quantity:o.Quantity);return;
                    }
                }
                if(c.TerminalAt!=default&&working.Length==0&&Math.Abs(actual-Math.Sign(c.Quantity)*(c.ExitQuantity-c.TerminalFilled))<.000001){
                    recoveredClose=null;paperMessage=$"Recovered exit ended; IBKR confirms remaining position {actual:0.####}. Review protection; X can request another close.";return;
                }
                c.Snapshot=default;return;
            }
            if(actual!=0&&(Math.Sign(actual)!=Math.Sign(c.Quantity)||Math.Abs(actual)>Math.Abs(c.Quantity)||actual!=Math.Truncate(actual))){FailRecoveredClose(c,"Position changed unexpectedly.");return;}
            int client=config.Int("Connection","ClientId");
            if(working.Any(o=>o.Account!=c.Account||o.ClientId!=client||o.Id<=0||o.Action!=(c.Quantity>0?"SELL":"BUY")||o.Type is not ("LMT" or "STP")||o.Quantity>Math.Abs(c.Quantity))){FailRecoveredClose(c,"Unrelated or unverified working orders.");return;}
            var existingClose=working.FirstOrDefault(o=>recoveredOrderObjects.TryGetValue(OrderKey(o.ClientId,o.Id,o.PermId),out var source)&&IsCloseLimitReference(o,source.Order));
            if(existingClose!=null){recoveredClose=null;LogPositionCloseBlocked(c.Contract,c.Account,$"Limit close #{existingClose.Id} already working; use its own chart line.");return;}
            if(working.Length>0){
                if(!CloseQuoteReady(c.Contract.ConId,c.Kind,now)){FailRecoveredClose(c,"Close session or matching fresh quote unavailable before cancelling exits.");return;}
                var next=working.FirstOrDefault(o=>!c.Cancelled.Contains(o.Id));
                if(next!=null&&working.All(o=>!c.Cancelled.Contains(o.Id))&&CanCancelBrokerState(next.Status)){
                    c.Cancelled.Add(next.Id);AuditBrokerOrder(next,"CLOSE: CANCEL EXIT REQUEST");ib.CancelPaperOrder(next.Id);
                }
                c.Snapshot=default;return;
            }
            if(actual==0){recoveredClose=null;paperMessage="Position already flat.";return;}
            if(!CloseQuoteReady(c.Contract.ConId,c.Kind,now)||nextBrokerOrderId<0||nextBrokerOrderId>int.MaxValue-8||requestId>int.MaxValue-8){FailRecoveredClose(c,"Market session, quote or order ID unavailable.");return;}
            int id=Math.Max(nextBrokerOrderId,requestId+1);
            double reference=CloseLimitPrice(TradingQuote(c.Contract.ConId,now),actual<0,now)!.Value;c.Reference=reference;
            var order=ib.BuildPaperPositionClose(id,c.Account,actual<0,(int)Math.Abs(actual),0,c.Kind,reference);
            requestId=id;nextBrokerOrderId=id+1;c.ExitId=id;c.ExitQuantity=(int)Math.Abs(actual);c.Stage=2;c.Snapshot=default;c.Deadline=now.AddSeconds(c.Kind=="LMT"?30:60);
            paperMessage=$"Recovered {c.Kind} exit #{id} submitted{(c.Kind=="LMT"?$" at {reference:0.####}":"")}; awaiting broker position.";
            RememberIndependentRequest(c.Contract,c.Account,order,"Close");AuditRecoveredClose(c,c.Kind+" EXIT SUBMIT",quantity:Math.Abs(actual));ib.PlacePaperOrder(id,c.Contract.Contract,order);
        }catch(Exception ex){FailRecoveredClose(c,ex.GetBaseException().Message);}
    }
}
