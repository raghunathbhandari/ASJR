namespace ASJR.Scanner;

internal sealed partial class ScannerManager
{
    // Only request/acknowledgement locks are local. Working orders and positions remain broker sourced.
    readonly Dictionary<int,(string Account,int Contract,string Symbol,DateTimeOffset Sent)> independentPending=new();
    // Broker execution prices are separate from commission-adjusted position AvgCost.
    sealed record IndependentRequest(string Account,int ConId,string Role,string Type,double? Price);
    readonly Dictionary<int,IndependentRequest> independentRequests=new();
    sealed record GrossBasis(double Quantity,double Average);
    readonly Dictionary<(string,int),GrossBasis> grossBasis=new();
    readonly HashSet<(string,int)> grossVerified=new();
    readonly HashSet<string> basisExecutions=new(StringComparer.Ordinal);
    DateTimeOffset independentChangedAt;
    void RememberIndependentRequest(WorkspaceContract c,string account,object order,string role){
        string type=Str(order,"OrderType");
        double? price=type=="STP"?Num(order,"AuxPrice"):type=="LMT"?Num(order,"LmtPrice"):null;
        independentRequests[Int(order,"OrderId")]=new(account,c.ConId,role,type,price);
    }
    // Establish a known-flat starting point only from a verified broker snapshot, not a local log.
    void BeginGrossBasis(WorkspaceContract c,string account){
        var key=(account,c.ConId);
        double actual=chartBrokerPositions.TryGetValue(key,out var pos)?pos.Quantity:0;
        if(actual==0&&!WorkingFor(c.ConId,account).Any()){grossBasis[key]=new(0,0);grossVerified.Remove(key);}
        else if(grossBasis.TryGetValue(key,out var existing)&&Math.Abs(existing.Quantity-actual)>.000001)grossBasis.Remove(key);
    }
    internal static (double Quantity,double Average) ApplyGrossFill(double quantity,double average,double signedFill,double price){
        double next=quantity+signedFill;
        if(Math.Abs(next)<.000001)return (0,0);
        if(quantity==0||Math.Sign(quantity)!=Math.Sign(next))return (next,price);
        if(Math.Sign(quantity)==Math.Sign(signedFill))return (next,(Math.Abs(quantity)*average+Math.Abs(signedFill)*price)/Math.Abs(next));
        return (next,average);
    }
    double? GrossFillReference(string account,int conId,double quantity){
        if(grossBasis.TryGetValue((account,conId),out var basis)&&Math.Abs(basis.Quantity-quantity)<.000001&&basis.Average>0){grossVerified.Add((account,conId));return basis.Average;}
        return ReconcileBrokerExecutionBasis(account,conId,quantity);
    }
    void CheckGrossPosition(string account,int conId,double quantity){
        // A verified flat position ends the previous round trip. Never reuse a prior fill at the same quantity.
        if(quantity==0&&grossVerified.Contains((account,conId))&&grossBasis.TryGetValue((account,conId),out var basis)&&basis.Quantity!=0&&
           !independentPending.Values.Any(x=>x.Account==account&&x.Contract==conId)&&!WorkingFor(conId,account).Any()){grossBasis.Remove((account,conId));grossVerified.Remove((account,conId));}
    }
    bool AuditIndependentExecution(WorkspaceExecution row,object execution){
        int id=Int(execution,"OrderId"),client=Int(execution,"ClientId");
        bool matched=client==config.Int("Connection","ClientId")&&independentRequests.TryGetValue(id,out var req)&&req.Account==row.Account&&req.ConId==row.ConId;
        string key=row.Account+"|"+row.ExecId;
        double executedQty=Num(execution,"Shares")??0,executedPrice=Num(execution,"Price")??0;
        // Ignore replayed execution IDs; the persisted journal is only a deduplication/audit record, never a price source.
        bool first=basisExecutions.Add(key)&&!workspaceExecutions.ContainsKey(key);
        var posKey=(row.Account,row.ConId);
        if(first&&grossBasis.TryGetValue(posKey,out var basis)){
            if(!matched||row.Side is not ("BOT" or "SLD")||executedQty<=0||executedPrice<=0)grossBasis.Remove(posKey);
            else{
                var next=ApplyGrossFill(basis.Quantity,basis.Average,row.Side=="BOT"?executedQty:-executedQty,executedPrice);
                grossBasis[posKey]=new(next.Quantity,next.Average);
            }
        }
        if(!matched)return false;
        if(first){
            var request=independentRequests[id];
            AddPaperActivity(new(DateTimeOffset.UtcNow,row.Account,row.Symbol,id,row.Side,"IBKR EXECUTION",request.Price,request.Type,executedPrice,executedQty,Str(execution,"Time"),row.ExecId,Detail:"Matched original in-memory order request."));
        }
        return true;
    }
    void UpdateIndependentRequestPrice(int id,double price){
        if(independentRequests.TryGetValue(id,out var request))independentRequests[id]=request with{Price=price};
    }
    sealed record ExitRestore(WorkspaceContract Contract,string Account,WorkspaceOrder Removed,WorkspaceOrder Keep,int Parent,double Position,
        double Price,DateTimeOffset Started);
    ExitRestore? exitRestore;
    DateTimeOffset restoreSnapshot;
    sealed record ExitPairPromotion(WorkspaceContract Contract,string Account,WorkspaceOrder Existing,double Position,bool Buy,bool NewStop,double NewPrice,string Group,DateTimeOffset Started);
    ExitPairPromotion? exitPairPromotion;
    DateTimeOffset pairSnapshot,pairNextCheck;
    bool IndependentChanging=>independentPending.Count>0||exitRestore!=null||exitPairPromotion!=null;
    internal static bool CanPromoteStandaloneExit(int parent,string group,int ocaType)=>parent==0&&string.IsNullOrWhiteSpace(group)&&ocaType is 0 or 2 or 3;
    internal static string FirstExitGroup(int parent,string group)=>parent==0?"":group;
    internal static bool PairOrderMatches(WorkspaceOrder existing,WorkspaceOrder observed,double position,double expectedPosition,double filled,bool owned,int parent)=>
        position==expectedPosition&&position!=0&&owned&&filled==0&&parent==0&&existing.PermId>0&&
        observed.Id==existing.Id&&observed.ClientId==existing.ClientId&&observed.PermId==existing.PermId&&observed.Account==existing.Account&&observed.ConId==existing.ConId&&
        observed.Action==existing.Action&&observed.Type==existing.Type&&observed.Quantity==Math.Abs(position)&&observed.Limit==existing.Limit&&observed.Stop==existing.Stop;
    internal static bool ExitGroupVerified(string expected,string observed,int type)=>!string.IsNullOrWhiteSpace(expected)&&expected==observed&&type==2;
    void RegisterIndependent(WorkspaceContract c,string account,object order){
        int id=Int(order,"OrderId");
        independentPending.Add(id,(account,c.ConId,c.Symbol,DateTimeOffset.UtcNow));
        independentChangedAt=DateTimeOffset.UtcNow;
        string type=Str(order,"OrderType"),role=Str(order,"OrderRef").StartsWith("ASJR-EXIT-",StringComparison.Ordinal)?(type=="STP"?"SL":"TP"):"Entry";
        RememberIndependentRequest(c,account,order,role);
        AddPaperActivity(new(DateTimeOffset.UtcNow,account,c.Symbol,id,role,"SUBMIT REQUEST",Num(order,type=="STP"?"AuxPrice":"LmtPrice"),type,null,Num(order,"TotalQuantity"),Detail:Str(order,"Action")+" | "+OrderApiDetails(order)));
    }
    void ObserveIndependent(WorkspaceOrder o){
        if(o.ClientId!=config.Int("Connection","ClientId")||!independentPending.TryGetValue(o.Id,out var p)||p.Account!=o.Account||p.Contract!=o.ConId)return;
        BeepOrderAcknowledgement(o.Id,o.Status);
        if(o.Status is "Submitted" or "PreSubmitted" or "Filled" or "Cancelled" or "ApiCancelled"){
            independentPending.Remove(o.Id);independentChangedAt=DateTimeOffset.UtcNow;paperMessage=$"IBKR {o.Status} #{o.Id}";
        }
    }
    bool ExitSnapshotFresh()=>chartPositionsAt!=default&&chartOrdersAt!=default&&
        DateTimeOffset.UtcNow-chartPositionsAt<TimeSpan.FromSeconds(30)&&DateTimeOffset.UtcNow-chartOrdersAt<TimeSpan.FromSeconds(30)&&
        chartPositionsAt>=independentChangedAt&&chartOrdersAt>=independentChangedAt&&(!workspaceReportsActive||positionsDone&&ordersDone);
    WorkspaceOrder[] WorkingFor(int conId,string account)=>chartBrokerOrders.Values.Where(o=>o.ConId==conId&&(o.Account==account||string.IsNullOrWhiteSpace(o.Account))&&!IsTerminal(o.Status)).ToArray();
    object? ExitSource(WorkspaceOrder o)=>chartRecoveredOrderObjects.TryGetValue(OrderKey(o.ClientId,o.Id,o.PermId),out var source)?source.Order:null;
    double ObservedFilled(WorkspaceOrder o)=>brokerFilled.GetValueOrDefault(OrderKey(o.ClientId,o.Id,o.PermId));
    bool OwnedWorking(WorkspaceOrder o,string account)=>o.Account==account&&o.ClientId==config.Int("Connection","ClientId")&&o.Id>0&&CanModifyBrokerState(o.Status)&&ExitSource(o)!=null;
    bool IsNamedExit(WorkspaceOrder o)=>Int(ExitSource(o),"ParentId")>0||Str(ExitSource(o),"OrderRef").StartsWith("ASJR-EXIT-",StringComparison.Ordinal);
    public string AddIndependentExit(WorkspaceContract c,string account,bool stop,double price){
        if(PaperAccount!=account||!ApiConnected||!ib.Ready||HistoricalMode||PaperCloseBusy||IndependentChanging||!ExitSnapshotFresh())return "Wait for a fresh verified IBKR order and position snapshot.";
        if(!double.IsFinite(price)||price<=0)return "Enter a valid exit price.";
        if(ActivePapers(c.ConId,account).Any())return "Reconnect to recover existing tracked orders before adding exits.";
        var all=WorkingFor(c.ConId,account);
        if(all.Any(o=>!OwnedWorking(o,account)))return "Unverified or other-client orders exist; cannot safely add an exit.";
        double pos=chartBrokerPositions.TryGetValue((account,c.ConId),out var position)?position.Quantity:0;
        var entries=all.Where(o=>!IsNamedExit(o)).ToArray();
        var exits=all.Where(IsNamedExit).ToArray();
        int parent=0;double qty;bool buy;double reference;
        if(pos==0&&entries.Length==1&&entries[0].Type=="LMT"&&ObservedFilled(entries[0])==0&&entries[0].Limit is >0){
            var entry=entries[0];parent=entry.Id;qty=entry.Quantity;buy=entry.Action=="BUY";reference=entry.Limit.Value;
            if(exits.Any(o=>Int(ExitSource(o),"ParentId")!=parent))return "Ambiguous entry/exit association.";
        }else if(pos!=0&&entries.Length==0&&position is not null&&position.Average>0){
            qty=Math.Abs(pos);buy=pos>0;reference=GrossFillReference(account,c.ConId,pos)??position.Average;
        }else return "Select a ticker with one unfilled limit entry or a verified filled position and no other pending entries.";
        if(qty<=0||qty>int.MaxValue||qty!=Math.Truncate(qty))return "Unsupported exit quantity.";
        if(exits.Any(o=>o.Type==(stop?"STP":"LMT")))return "That exit already exists; drag its chart line instead.";
        if(exits.Length>1||exits.Any(o=>o.Action!=(buy?"SELL":"BUY")||o.Quantity!=qty||ObservedFilled(o)!=0||o.Type is not ("LMT" or "STP")))return "Existing exits are not safe to pair.";
        string group=exits.Length==0?FirstExitGroup(parent,"ASJR-EXIT-"+account+"-"+Math.Max(nextBrokerOrderId,requestId+1)):Str(ExitSource(exits[0]),"OcaGroup");
        price=ChartOrderDraft.Round(price);
        if(parent>0&&(stop?(buy?price>=reference:price<=reference):(buy?price<=reference:price>=reference)))return "Exit must be on the correct side of the pending entry.";
        if(parent==0&&stop&&(!ChartQuote.Fresh(DateTimeOffset.UtcNow)||WorkspaceQuoteConId!=c.ConId||(buy?price>=ChartQuote.Bid!.Value:price<=ChartQuote.Ask!.Value)))return "Stop must be on the correct side of a fresh matching spread.";
        if(exits.Length==1){double? other=exits[0].Type=="STP"?exits[0].Stop:exits[0].Limit;if(other is not >0||(stop?(buy?price>=other.Value:price<=other.Value):(buy?price<=other.Value:price>=other.Value)))return "TP and SL prices cross.";}
        // An exit attached to a still-working parent keeps the original OCA policy.
        // A single exit on an already-filled position is an ordinary standalone order.
        if(exits.Length==1&&!ExitGroupVerified(group,group,Int(ExitSource(exits[0]),"OcaType"))){
            var old=exits[0];var source=ExitSource(old);
            if(pos==0||!CanPromoteStandaloneExit(Int(source,"ParentId"),group,Int(source,"OcaType"))||recoveredEditRequested.ContainsKey(old.Id)||recoveredCancelRequested.Contains(old.Id))
                return "Existing exit lacks verified overfill-protected grouping; no second exit submitted.";
            return BeginExitPairPromotion(c,account,old,pos,buy,stop,price);
        }
        return SendIndependentExit(c,account,buy,(int)qty,parent,stop,price,group);
    }
    string SendIndependentExit(WorkspaceContract c,string account,bool buy,int qty,int parent,bool stop,double price,string group){
        if(nextBrokerOrderId<0||nextBrokerOrderId>int.MaxValue-8||requestId>int.MaxValue-8)return "Broker order ID unavailable.";
        int id=Math.Max(nextBrokerOrderId,requestId+1);
        requestId=id;nextBrokerOrderId=id+1;
        try{var order=ib.BuildPaperExit(id,account,buy,qty,parent,stop,price,group);RegisterIndependent(c,account,order);ib.PlacePaperOrder(id,c.Contract,order);
            return paperMessage=$"{(stop?"SL":"TP")} #{id} submitted; waiting for IBKR.";}
        catch(Exception ex){return paperMessage="Exit submission uncertain — check Gateway/TWS: "+ex.GetBaseException().Message;}
    }
    string BeginExitPairPromotion(WorkspaceContract c,string account,WorkspaceOrder existing,double pos,bool buy,bool stop,double price){
        var key=OrderKey(existing.ClientId,existing.Id,existing.PermId);
        if(existing.PermId<=0||!chartRecoveredOrderObjects.TryGetValue(key,out var source)||nextBrokerOrderId<0||nextBrokerOrderId>int.MaxValue-8||requestId>int.MaxValue-8)
            return "Cannot verify the existing order or allocate the pair.";
        string group="ASJR-P-"+existing.Id+"-"+Guid.NewGuid().ToString("N")[..12];
        var now=DateTimeOffset.UtcNow;
        exitPairPromotion=new(c,account,existing,pos,buy,stop,price,group,now);
        independentChangedAt=now;pairSnapshot=default;pairNextCheck=now.AddSeconds(1);
        try{
            AuditBrokerOrder(existing,"OCA ASSIGN REQUEST",detail:"Existing order retained; new exit waits for broker confirmation. Group="+group);
            ib.AssignExitOcaGroup(existing.Id,source.Contract,source.Order,group);
            return paperMessage="Waiting for verified OCA assignment before sending the second exit.";
        }catch(Exception e){return paperMessage="OCA assignment uncertain; no second exit sent. Check IBKR: "+e.GetBaseException().Message;}
    }
    void PumpExitPairPromotion(DateTimeOffset now){
        if(exitPairPromotion is not {} r)return;
        void Finish(string msg){AuditBrokerOrder(r.Existing,"OCA PAIR RESULT",msg);paperMessage=msg;exitPairPromotion=null;pairSnapshot=default;independentChangedAt=now;}
        if(!ApiConnected||!ib.Ready||PaperAccount!=r.Account||HistoricalMode||now-r.Started>TimeSpan.FromSeconds(30)){
            Finish("OCA assignment not verified; no second exit sent. Existing exit may have changed — inspect IBKR.");return;
        }
        if(ObservedFilled(r.Existing)!=0||terminalIndependent.ContainsKey(r.Existing.Id)){
            Finish("Existing exit changed or filled during OCA assignment; no second exit sent.");return;
        }
        if(now<pairNextCheck)return;
        if(pairSnapshot==default){
            if(workspaceReportsActive&&(!positionsDone||!ordersDone||!executionsDone))return;
            var prior=workspaceReportStart;RequestWorkspaceReports(false,true,false);
            if(workspaceReportStart!=prior)pairSnapshot=workspaceReportStart;
            return;
        }
        if(workspaceReportStart!=pairSnapshot){pairSnapshot=default;pairNextCheck=now.AddSeconds(1);return;}
        if(!positionsDone||!ordersDone||!executionsDone||workspaceReportCompleted<pairSnapshot||chartPositionsAt<pairSnapshot||chartOrdersAt<pairSnapshot)return;
        var orders=WorkingFor(r.Contract.ConId,r.Account);
        double pos=chartBrokerPositions.TryGetValue((r.Account,r.Contract.ConId),out var position)?position.Quantity:0;
        if(orders.Length!=1||!PairOrderMatches(r.Existing,orders[0],pos,r.Position,ObservedFilled(orders[0]),OwnedWorking(orders[0],r.Account),Int(ExitSource(orders[0]),"ParentId"))){
            Finish("Order or position changed during OCA assignment; no second exit sent.");return;
        }
        var current=orders[0];var source=ExitSource(current);
        if(!ExitGroupVerified(r.Group,Str(source,"OcaGroup"),Int(source,"OcaType"))){
            // Retry read-only snapshots, never the assignment or the exit request.
            pairSnapshot=default;pairNextCheck=now.AddSeconds(1);return;
        }
        double? other=current.Type=="STP"?current.Stop:current.Limit;
        if(other is not >0||(r.NewStop?(r.Buy?r.NewPrice>=other.Value:r.NewPrice<=other.Value):(r.Buy?r.NewPrice<=other.Value:r.NewPrice>=other.Value))){
            Finish("Exit prices cross after OCA assignment; no second exit sent.");return;
        }
        if(r.NewStop||current.Type=="STP"){
            double stopPrice=r.NewStop?r.NewPrice:other.Value;var q=TradingQuote(r.Contract.ConId,now);
            if(!q.Fresh(now)||(r.Buy?stopPrice>=q.Bid!.Value:stopPrice<=q.Ask!.Value)){
                Finish("Stop is not valid against a fresh spread; no second exit sent.");return;
            }
        }
        Finish("Existing order confirmed in overfill-protected OCA group; sending second exit.");
        SendIndependentExit(r.Contract,r.Account,r.Buy,(int)Math.Abs(pos),0,r.NewStop,r.NewPrice,r.Group);
    }
    // IBKR may cancel an entire OCA group on a manual cancel. Preserve the other exit only
    // after terminal zero-fill observations and a new, unambiguous broker snapshot. Never recreate an entry.
    bool HasExitSibling(WorkspaceContract c,string account,WorkspaceOrder remove){
        int parent=Int(ExitSource(remove),"ParentId");string group=Str(ExitSource(remove),"OcaGroup");
        return WorkingFor(c.ConId,account).Any(o=>o.Id!=remove.Id&&IsNamedExit(o)&&(parent>0&&Int(ExitSource(o),"ParentId")==parent||group.Length>0&&Str(ExitSource(o),"OcaGroup")==group));
    }
    void PrepareExitRestore(WorkspaceContract c,string account,WorkspaceOrder remove){
        if(!IsNamedExit(remove)||!ExitSnapshotFresh()||IndependentChanging||ObservedFilled(remove)!=0)return;
        int parent=Int(ExitSource(remove),"ParentId");string group=Str(ExitSource(remove),"OcaGroup");
        var all=WorkingFor(c.ConId,account);
        var siblings=all.Where(o=>o.Id!=remove.Id&&IsNamedExit(o)&&o.Type!=remove.Type&&o.Action==remove.Action&&
            (parent>0&&Int(ExitSource(o),"ParentId")==parent||group.Length>0&&Str(ExitSource(o),"OcaGroup")==group)).ToArray();
        if(siblings.Length!=1)return;
        var keep=siblings[0];double? price=keep.Type=="STP"?keep.Stop:keep.Limit;
        if(!OwnedWorking(keep,account)||ObservedFilled(keep)!=0||keep.Quantity!=remove.Quantity||price is not >0)return;
        double pos=chartBrokerPositions.TryGetValue((account,c.ConId),out var p)?p.Quantity:0;
        if(all.Any(o=>o.Id!=remove.Id&&o.Id!=keep.Id&&!(pos==0&&parent>0&&o.Id==parent)))return;
        exitRestore=new(c,account,remove,keep,parent,pos,price.Value,DateTimeOffset.UtcNow);restoreSnapshot=default;
        AuditBrokerOrder(remove,"PRESERVE SIBLING REQUEST",detail:$"Keep #{keep.Id} if IBKR cascades cancellation.");
    }
    void PumpIndependent(DateTimeOffset now){
        if(independentPending.Count>0&&independentPending.Values.Any(p=>now-p.Sent>TimeSpan.FromSeconds(30)))
            paperMessage="Unacknowledged order request; verify Gateway/TWS before restarting. No automatic resend.";
        PumpExitPairPromotion(now);
        if(exitRestore is not {} r)return;
        void Finish(string msg){paperMessage=msg;AuditBrokerOrder(r.Keep,"SIBLING RECONCILIATION",msg);exitRestore=null;restoreSnapshot=default;}
        if(!ApiConnected||!ib.Ready||PaperAccount!=r.Account||HistoricalMode||now-r.Started>TimeSpan.FromSeconds(30)){Finish("Exit cancellation reconciliation uncertain — inspect IBKR; the other exit may have been cancelled.");return;}
        if(ObservedFilled(r.Keep)!=0||ObservedFilled(r.Removed)!=0){Finish("Exit filled during cancellation; no replacement sent. Verify position.");return;}
        if(now-r.Started<TimeSpan.FromSeconds(2))return;
        if(restoreSnapshot==default){
            if(workspaceReportsActive&&(!positionsDone||!ordersDone||!executionsDone))return;
            RequestWorkspaceReports(false,true,false);restoreSnapshot=workspaceReportStart;return;
        }
        if(workspaceReportStart!=restoreSnapshot||!positionsDone||!ordersDone||!executionsDone||workspaceReportCompleted<restoreSnapshot)return;
        var working=WorkingFor(r.Contract.ConId,r.Account);
        if(working.Any(o=>o.Id==r.Removed.Id)){restoreSnapshot=default;return;}
        if(working.Any(o=>o.Id==r.Keep.Id)){Finish("Requested exit cancelled; sibling still working at IBKR.");return;}
        // Absence alone is not confirmation of cancellation; require terminal callbacks.
        if(!terminalIndependent.TryGetValue(r.Removed.Id,out var removed)||removed is not ("Cancelled" or "ApiCancelled")||
           !terminalIndependent.TryGetValue(r.Keep.Id,out var kept)||kept is not ("Cancelled" or "ApiCancelled")){restoreSnapshot=default;return;}
        double pos=chartBrokerPositions.TryGetValue((r.Account,r.Contract.ConId),out var p)?p.Quantity:0;
        int parent=0;double qty;bool buy=r.Keep.Action=="SELL";
        if(pos!=r.Position){Finish("Position changed; sibling cannot safely be replaced.");return;}
        if(pos==0){
            var entry=working.SingleOrDefault(o=>o.Id==r.Parent&&OwnedWorking(o,r.Account)&&ObservedFilled(o)==0&&o.Quantity==r.Keep.Quantity&&o.Action==(buy?"BUY":"SELL"));
            if(entry==null||working.Length!=1){Finish("Parent is no longer verified working; no replacement sent.");return;}
            parent=entry.Id;qty=entry.Quantity;
        }else{
            if(working.Length!=0||Math.Sign(pos)!=(buy?1:-1)||Math.Abs(pos)!=r.Keep.Quantity){Finish("Position or other orders changed; no replacement sent.");return;}
            qty=Math.Abs(pos);
            var q=TradingQuote(r.Contract.ConId,now);
            if(r.Keep.Type=="STP"&&(!q.Fresh(now)||(buy?r.Price>=q.Bid!.Value:r.Price<=q.Ask!.Value))){Finish("Cannot safely replace stop at its old price; review IBKR immediately.");return;}
        }
        if(qty<=0||qty>int.MaxValue||qty!=Math.Truncate(qty)){Finish("Invalid remaining quantity; no replacement sent.");return;}
        Finish("IBKR cancelled both exits; replacing only the preserved sibling with a new broker ID.");
        SendIndependentExit(r.Contract,r.Account,buy,(int)qty,parent,r.Keep.Type=="STP",r.Price,parent==0?"":"ASJR-EXIT-"+r.Account+"-"+Math.Max(nextBrokerOrderId,requestId+1));
    }
    readonly Dictionary<int,string> terminalIndependent=new();
    readonly HashSet<(int,string)> orderBeepAcks=new();
    void BeepOrderAcknowledgement(int id,string status){
        string? action=(status is "Submitted" or "PreSubmitted" or "Filled")&&independentRequests.ContainsKey(id)?"Accepted":
            (status is "Cancelled" or "ApiCancelled")&&recoveredCancelRequested.Contains(id)?"Cancelled":null;
        if(action!=null&&orderBeepAcks.Add((id,action)))try{System.Media.SystemSounds.Beep.Play();}catch{}
    }
    void ObserveIndependentStatus(int id,int client,string status){
        if(client!=config.Int("Connection","ClientId"))return;
        BeepOrderAcknowledgement(id,status);
        if(IsTerminal(status))terminalIndependent[id]=status;
        if(independentRequests.ContainsKey(id))paperMessage=$"IBKR {status} #{id}";
        if(independentPending.ContainsKey(id)&&(IsTerminal(status)||CanModifyBrokerState(status)&&chartBrokerOrders.Values.Any(o=>o.Id==id&&o.ClientId==client&&o.Account==independentPending[id].Account&&o.ConId==independentPending[id].Contract))){independentPending.Remove(id);independentChangedAt=DateTimeOffset.UtcNow;}
    }
}
