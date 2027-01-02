namespace ASJR.Scanner;

internal sealed partial class ScannerManager
{
    // Only request/acknowledgement locks are local. Working orders and positions remain broker sourced.
    readonly Dictionary<int,(string Account,int Contract,string Symbol,DateTimeOffset Sent)> independentPending=new();
    // Broker execution prices are separate from commission-adjusted position AvgCost.
    sealed record IndependentRequest(string Account,int ConId,string Role,string Type,double? Price,string Action,double Quantity);
    readonly Dictionary<int,IndependentRequest> independentRequests=new();
    readonly Dictionary<(string Account,int ConId),DateTimeOffset> exitSnapshotRequiredAt=new();
    bool HasPendingIndependentEntry=>independentPending.Keys.Any(id=>independentRequests.TryGetValue(id,out var r)&&r.Role=="Entry");
    sealed record GrossBasis(double Quantity,double Average);
    readonly Dictionary<(string,int),GrossBasis> grossBasis=new();
    readonly HashSet<(string,int)> grossVerified=new();
    readonly HashSet<string> basisExecutions=new(StringComparer.Ordinal);
    DateTimeOffset independentChangedAt;
    void RememberIndependentRequest(WorkspaceContract c,string account,object order,string role){
        string type=Str(order,"OrderType");
        double? price=type=="STP"?Num(order,"AuxPrice"):type=="LMT"?Num(order,"LmtPrice"):null;
        independentRequests[Int(order,"OrderId")]=new(account,c.ConId,role,type,price,Str(order,"Action"),Num(order,"TotalQuantity")??0);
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
    // IBKR may deliver an immediate fill through execDetails without a usable orderStatus/openOrder callback.
    internal static bool FullEntryExecutionMatches(string action,string side,double requested,double shares,double? cumulative,double price,int permId){
        if(permId<=0||!double.IsFinite(requested)||requested<=0||!double.IsFinite(shares)||shares<=0||
           !double.IsFinite(price)||price<=0||!((action=="BUY"&&side=="BOT")||(action=="SELL"&&side=="SLD")))return false;
        double total=cumulative??shares;
        if(total==0)total=shares; // Older SDK/default: only one exact full-size execution is sufficient.
        return double.IsFinite(total)&&Math.Abs(total-requested)<.000001&&shares<=total;
    }
    void AcknowledgeFullEntryExecution(WorkspaceExecution row,object execution,int id,IndependentRequest request){
        if(request.Role!="Entry"||!independentPending.TryGetValue(id,out var pending)||pending.Account!=row.Account||pending.Contract!=row.ConId)return;
        int perm=Int(execution,"PermId");
        double shares=Num(execution,"Shares")??0,price=Num(execution,"Price")??0;
        if(!FullEntryExecutionMatches(request.Action,row.Side,request.Quantity,shares,Num(execution,"CumQty"),price,perm))return;
        var now=DateTimeOffset.UtcNow;
        independentPending.Remove(id);
        independentChangedAt=now;exitSnapshotRequiredAt[(row.Account,row.ConId)]=now;brokerSnapshotDirty=true;
        terminalIndependent[id]="Filled";
        var orderKey=OrderKey(config.Int("Connection","ClientId"),id,perm);
        brokerFilled[orderKey]=Math.Max(brokerFilled.GetValueOrDefault(orderKey),request.Quantity);
        BeepOrderAcknowledgement(id,"Filled");
        paperMessage=$"IBKR execution confirmed full entry #{id}; refreshing position/orders.";
        AddPaperActivity(new(now,row.Account,row.Symbol,id,"Entry","ENTRY FILL ACKNOWLEDGED",request.Price,request.Type,price,request.Quantity,Detail:$"IBKR execDetails | PermId={perm} | Full entry quantity verified; refreshing broker snapshots."));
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
            AcknowledgeFullEntryExecution(row,execution,id,request);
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
    sealed record ExitPairRebuild(WorkspaceContract Contract,string Account,WorkspaceOrder Existing,double Position,double Average,bool Buy,double Stop,double Target,string Group,DateTimeOffset Started);
    ExitPairRebuild? exitPairRebuild;
    DateTimeOffset pairSnapshot,pairNextCheck,pairCancelledAt;
    bool pairExecutionChanged;
    sealed record ExitPairSubmission(WorkspaceContract Contract,string Account,WorkspaceOrder Previous,int StopId,int TargetId,bool Buy,int Quantity,double Stop,double Target,DateTimeOffset Started);
    ExitPairSubmission? exitPairSubmission;
    DateTimeOffset pairSubmissionNextSnapshot;
    readonly Dictionary<int,(WorkspaceOrder Order,string Group,int Type,bool Transmit,int Parent)> pairEchoes=new();
    // Retain exact local pair IDs until positive joint confirmation or terminal reconciliation.
    // This is session-only recovery metadata, not a source of broker orders/positions.
    readonly Dictionary<(string Account,int Contract),HashSet<int>> uncertainPairIds=new();
    internal static bool PairXAllowed(bool actualClose,bool siblingRestore,bool pairExists,bool onlyPairPending)=>!actualClose&&!siblingRestore&&pairExists&&onlyPairPending;
    bool PairXRecoveryAvailable=>PairXAllowed(ActualCloseBusy,exitRestore!=null,exitPairRebuild!=null||exitPairSubmission!=null||uncertainPairIds.Count>0,
        independentPending.All(p=>uncertainPairIds.TryGetValue((p.Value.Account,p.Value.Contract),out var ids)&&ids.Contains(p.Key)));
    void RetainPairIds(ExitPairSubmission pair){
        var key=(pair.Account,pair.Contract.ConId);
        if(!uncertainPairIds.TryGetValue(key,out var ids))uncertainPairIds[key]=ids=[];
        ids.Add(pair.StopId);ids.Add(pair.TargetId);
    }
    void ClearPairIds(string account,int conId,IEnumerable<int> resolved){
        var key=(account,conId);
        if(!uncertainPairIds.TryGetValue(key,out var ids))return;
        ids.ExceptWith(resolved);if(ids.Count==0)uncertainPairIds.Remove(key);
    }
    HashSet<int> StopPairForPositionClose(string account,int conId){
        var ids=uncertainPairIds.TryGetValue((account,conId),out var remembered)?new HashSet<int>(remembered):new HashSet<int>();
        if(exitPairRebuild is {} rebuild&&rebuild.Account==account&&rebuild.Contract.ConId==conId){
            ids.Add(rebuild.Existing.Id);exitPairRebuild=null;pairSnapshot=pairCancelledAt=default;
        }
        if(exitPairSubmission is {} pair&&pair.Account==account&&pair.Contract.ConId==conId){
            RetainPairIds(pair);ids.Add(pair.StopId);ids.Add(pair.TargetId);
            exitPairSubmission=null;pairEchoes.Clear();
        }
        return ids;
    }
    void StopPairVerificationForExitCancel(string account,int conId){
        if(exitPairSubmission is {} pair&&pair.Account==account&&pair.Contract.ConId==conId){
            RetainPairIds(pair);exitPairSubmission=null;pairEchoes.Clear();
        }
    }
    bool IndependentChanging=>independentPending.Count>0||exitRestore!=null||exitPairRebuild!=null||exitPairSubmission!=null;
    // A pending submission on another ticker must not disable actions on this verified position.
    // Actual close / OCA reconciliation still serializes its own broker snapshot sequence.
    internal static bool PositionActionsBlocked(bool actualClose,bool reconciliation,bool samePositionPending)=>actualClose||reconciliation||samePositionPending;
    bool PositionChangeBlocked(string account,int conId)=>PositionActionsBlocked(ActualCloseBusy,exitRestore!=null||exitPairRebuild!=null||exitPairSubmission!=null,independentPending.Values.Any(p=>p.Account==account&&p.Contract==conId));
    string PositionChangeBlockReason(string account,int conId){
        if(ActualCloseBusy)return "A position close is still being verified by IBKR.";
        if(exitRestore!=null||exitPairRebuild!=null||exitPairSubmission!=null)return "An OCA/exit reconciliation is still being verified by IBKR.";
        var ids=independentPending.Where(p=>p.Value.Account==account&&p.Value.Contract==conId).Select(p=>"#"+p.Key).ToArray();
        return ids.Length==0?"Broker position/order not verified.":$"Awaiting IBKR acknowledgement for {string.Join(", ",ids)} on this ticker; no duplicate order sent.";
    }
    internal static bool CanRebuildStandaloneExit(int parent,string group,int ocaType)=>parent==0&&string.IsNullOrWhiteSpace(group)&&ocaType is 0 or 2 or 3;
    internal static string FirstExitGroup(int parent,string group)=>group;
    string NewExitGroup()=> "ASJR-P-"+Math.Max(nextBrokerOrderId,requestId+1)+"-"+Guid.NewGuid().ToString("N")[..12];
    internal static bool CanJoinExitGroup(int perm,int existingParent,int requestedParent,string group,int type,bool transmit,bool changing)=>perm>0&&existingParent==requestedParent&&ExitGroupVerified(group,group,type)&&transmit&&!changing;
    internal static bool ExitGroupVerified(string expected,string observed,int type)=>!string.IsNullOrWhiteSpace(expected)&&expected==observed&&type==2;
    internal static bool PairOrderMatches(WorkspaceOrder existing,WorkspaceOrder observed,double position,double expectedPosition,double filled,bool owned,int parent)=>
        position==expectedPosition&&position!=0&&owned&&filled==0&&parent==0&&existing.PermId>0&&
        observed.Id==existing.Id&&observed.ClientId==existing.ClientId&&observed.PermId==existing.PermId&&observed.Account==existing.Account&&observed.ConId==existing.ConId&&
        observed.Action==existing.Action&&observed.Type==existing.Type&&observed.Quantity==Math.Abs(position)&&observed.Limit==existing.Limit&&observed.Stop==existing.Stop;
    internal static bool PairCancelVerified(WorkspaceOrder existing,int id,int client,int perm,string status,double? filled)=>
        existing.PermId>0&&id==existing.Id&&client==existing.ClientId&&perm==existing.PermId&&status is ("Cancelled" or "ApiCancelled")&&filled==0;
    internal static bool PairRebuildSnapshotValid(double position,double expectedPosition,double average,double expectedAverage,int workingCount,bool executionChanged,double filled)=>
        position!=0&&position==expectedPosition&&average>0&&Math.Abs(average-expectedAverage)<.000001&&workingCount==0&&!executionChanged&&filled==0;
    internal static bool PairPricesValid(bool buy,double stop,double target)=>double.IsFinite(stop)&&double.IsFinite(target)&&stop>0&&target>0&&(buy?stop<target:stop>target);
    internal static bool PairStopSafe(bool buy,double stop,WorkspaceQuote q,DateTimeOffset now)=>q.Fresh(now)&&(buy?stop<q.Bid!.Value:stop>q.Ask!.Value);
    void RegisterIndependent(WorkspaceContract c,string account,object order){
        int id=Int(order,"OrderId");
        independentPending.Add(id,(account,c.ConId,c.Symbol,DateTimeOffset.UtcNow));
        independentChangedAt=DateTimeOffset.UtcNow;
        string type=Str(order,"OrderType"),role=Str(order,"OrderRef").StartsWith("ASJR-EXIT-",StringComparison.Ordinal)?(type=="STP"?"SL":"TP"):"Entry";
        RememberIndependentRequest(c,account,order,role);
        brokerSnapshotDirty=true;
        AddPaperActivity(new(DateTimeOffset.UtcNow,account,c.Symbol,id,role,"SUBMIT REQUEST",Num(order,type=="STP"?"AuxPrice":"LmtPrice"),type,null,Num(order,"TotalQuantity"),Detail:Str(order,"Action")+" | "+OrderApiDetails(order)));
    }
    void ObserveIndependent(WorkspaceOrder o){
        if(o.ClientId!=config.Int("Connection","ClientId")||!independentPending.TryGetValue(o.Id,out var p)||p.Account!=o.Account||p.Contract!=o.ConId)return;
        BeepOrderAcknowledgement(o.Id,o.Status);
        if(o.Status is "Submitted" or "PreSubmitted" or "Filled" or "Cancelled" or "ApiCancelled"){
            independentPending.Remove(o.Id);independentChangedAt=DateTimeOffset.UtcNow;brokerSnapshotDirty=true;paperMessage=$"IBKR {o.Status} #{o.Id}";
        }
    }
    bool ExitSnapshotFresh()=>chartPositionsAt!=default&&chartOrdersAt!=default&&
        DateTimeOffset.UtcNow-chartPositionsAt<TimeSpan.FromSeconds(30)&&DateTimeOffset.UtcNow-chartOrdersAt<TimeSpan.FromSeconds(30)&&
        chartPositionsAt>=independentChangedAt&&chartOrdersAt>=independentChangedAt&&(!workspaceReportsActive||positionsDone&&ordersDone);
    WorkspaceOrder[] WorkingFor(int conId,string account)=>chartBrokerOrders.Values.Where(o=>o.ConId==conId&&(o.Account==account||string.IsNullOrWhiteSpace(o.Account))&&!IsTerminal(o.Status)).ToArray();
    object? ExitSource(WorkspaceOrder o)=>chartRecoveredOrderObjects.TryGetValue(OrderKey(o.ClientId,o.Id,o.PermId),out var source)?source.Order:null;
    double ObservedFilled(WorkspaceOrder o)=>brokerFilled.GetValueOrDefault(OrderKey(o.ClientId,o.Id,o.PermId));
    bool OwnedWorking(WorkspaceOrder o,string account)=>o.Account==account&&o.ClientId==config.Int("Connection","ClientId")&&o.Id>0&&o.PermId>0&&CanModifyBrokerState(o.Status)&&ExitSource(o)!=null;
    bool IsNamedExit(WorkspaceOrder o)=>Int(ExitSource(o),"ParentId")>0||Str(ExitSource(o),"OrderRef").StartsWith("ASJR-EXIT-",StringComparison.Ordinal);
    public string LogExitRejection(WorkspaceContract c,string account,bool stop,double price,string reason){
        AddPaperActivity(new(DateTimeOffset.UtcNow,account,c.Symbol,0,stop?"SL":"TP","EXIT NOT SENT",double.IsFinite(price)&&price>0?price:null,stop?"STP":"LMT",Detail:reason));
        return paperMessage=reason;
    }
    public string AddIndependentExit(WorkspaceContract c,string account,bool stop,double price,bool explicitPrice=false){
        string Reject(string reason)=>LogExitRejection(c,account,stop,price,reason);
        if(PaperAccount!=account||!ApiConnected||!ib.Ready||HistoricalMode)return Reject("Verified IBKR account and connection required.");
        if(PositionChangeBlocked(account,c.ConId))return Reject(PositionChangeBlockReason(account,c.ConId));
        if(!ExitSnapshotFresh()||exitSnapshotRequiredAt.TryGetValue((account,c.ConId),out var fillAt)&&workspaceReportStart<fillAt)return Reject("Wait for a fresh IBKR position and order snapshot; retry after refresh.");
        if(!double.IsFinite(price)||price<=0)return Reject("Enter a valid exit price.");
        if(ActivePapers(c.ConId,account).Any())return Reject("Reconnect to recover existing tracked orders before adding exits.");
        var all=WorkingFor(c.ConId,account);
        if(all.Any(o=>!OwnedWorking(o,account)))return Reject("Unverified or other-client orders exist; cannot safely add an exit.");
        double pos=chartBrokerPositions.TryGetValue((account,c.ConId),out var position)?position.Quantity:0;
        var entries=all.Where(o=>!IsNamedExit(o)).ToArray();
        var exits=all.Where(IsNamedExit).ToArray();
        int parent=0;double qty;bool buy;double reference;
        if(pos==0&&entries.Length==1&&entries[0].Type=="LMT"&&ObservedFilled(entries[0])==0&&entries[0].Limit is >0){
            var entry=entries[0];parent=entry.Id;qty=entry.Quantity;buy=entry.Action=="BUY";reference=entry.Limit.Value;
            if(exits.Any(o=>Int(ExitSource(o),"ParentId")!=parent))return Reject("Ambiguous entry/exit association.");
        }else if(pos!=0&&entries.Length==0&&position is not null&&position.Average>0){
            qty=Math.Abs(pos);buy=pos>0;reference=GrossFillReference(account,c.ConId,pos)??position.Average;
        }else return Reject("Select a ticker with one unfilled limit entry or a verified filled position and no other pending entries.");
        if(qty<=0||qty>int.MaxValue||qty!=Math.Truncate(qty))return Reject("Unsupported exit quantity.");
        if(exits.Any(o=>o.Type==(stop?"STP":"LMT")))return Reject("That exit already exists; drag its chart line instead.");
        if(exits.Length>1||exits.Any(o=>o.Action!=(buy?"SELL":"BUY")||o.Quantity!=qty||ObservedFilled(o)!=0||o.Type is not ("LMT" or "STP")))return Reject("Existing exits are not safe to pair.");
        string group=exits.Length==0?FirstExitGroup(parent,NewExitGroup()):Str(ExitSource(exits[0]),"OcaGroup");
        price=ChartOrderDraft.Round(price);
        if(parent>0&&(stop?(buy?price>=reference:price<=reference):(buy?price<=reference:price>=reference)))return Reject("Exit must be on the correct side of the pending entry.");
        if(parent==0&&stop){
            var now=DateTimeOffset.UtcNow;
            bool matching=HasWorkspaceQuote(c.ConId);
            if(!StopSubmissionAllowed(buy,price,ChartQuoteFor(c.ConId),matching,explicitPrice,now))return Reject("Stop must be on the correct side of a fresh matching spread. Outside RTH without a fresh quote, drag or enter an explicit stop price.");
            if(!ChartQuoteFor(c.ConId).Fresh(now))AddPaperActivity(new(now,account,c.Symbol,0,"SL","STOP PRICE NOTICE",price,"STP",Detail:"Explicit stop without fresh quote; execution can occur on next eligible session. Overnight native stop execution is not guaranteed."));
        }
        if(exits.Length==1){double? other=exits[0].Type=="STP"?exits[0].Stop:exits[0].Limit;if(other is not >0||(stop?(buy?price>=other.Value:price<=other.Value):(buy?price<=other.Value:price>=other.Value)))return Reject("TP and SL prices cross.");}
        // Reserve a unique OCA group on the first exit, and join only its broker-verified group.
        // Never revise OCA properties or cancel an existing exit just to add a second one.
        WorkspaceOrder? sibling=null;
        if(exits.Length==1){
            var old=exits[0];var source=ExitSource(old);
            if(!CanJoinExitGroup(old.PermId,Int(source,"ParentId"),parent,group,Int(source,"OcaType"),
                Str(source,"Transmit").Equals("True",StringComparison.OrdinalIgnoreCase),recoveredEditRequested.ContainsKey(old.Id)||recoveredCancelRequested.Contains(old.Id)))
                return Reject("Existing exit has no matching broker-confirmed OCA type 2 group. It was left unchanged; cancel and recreate only if you choose to migrate it.");
            sibling=old;
        }
        return SendIndependentExit(c,account,buy,(int)qty,parent,stop,price,group,sibling);
    }
    internal static bool StopSubmissionAllowed(bool buy,double stop,WorkspaceQuote quote,bool matching,bool explicitPrice,DateTimeOffset now)=>
        matching&&double.IsFinite(stop)&&stop>0&&(quote.Fresh(now)?(buy?stop<quote.Bid!.Value:stop>quote.Ask!.Value):explicitPrice&&!IsRegularOrderSession(now));
    string SendIndependentExit(WorkspaceContract c,string account,bool buy,int qty,int parent,bool stop,double price,string group,WorkspaceOrder? sibling=null){
        string Reject(string reason)=>LogExitRejection(c,account,stop,price,reason);
        if(nextBrokerOrderId<0||nextBrokerOrderId>int.MaxValue-8||requestId>int.MaxValue-8)return Reject("Broker order ID unavailable.");
        int id=Math.Max(nextBrokerOrderId,requestId+1);
        requestId=id;nextBrokerOrderId=id+1;
        try{var order=ib.BuildPaperExit(id,account,buy,qty,parent,stop,price,group,true);
            if(sibling is {} old){
                AuditBrokerOrder(old,"OCA JOIN REQUEST",detail:$"Join {(stop?"SL":"TP")} #{id} to broker group {group}; existing order untouched.");
                if(parent==0){
                    int stopId=stop?id:old.Id,targetId=stop?old.Id:id;
                    double stopPrice=stop?price:old.Stop!.Value,targetPrice=stop?old.Limit!.Value:price;
                    var pair=new ExitPairSubmission(c,account,old,stopId,targetId,buy,qty,stopPrice,targetPrice,DateTimeOffset.UtcNow);
                    exitPairSubmission=pair;RetainPairIds(pair);pairEchoes.Clear();
                    pairEchoes[old.Id]=(old,group,2,true,0);pairSubmissionNextSnapshot=DateTimeOffset.UtcNow.AddSeconds(1);
                }
            }
            RegisterIndependent(c,account,order);ib.PlacePaperOrder(id,c.Contract,order);
            return paperMessage=$"{(stop?"SL":"TP")} #{id} submitted; waiting for IBKR.";}
        catch(Exception ex){return Reject("Exit submission uncertain — check Gateway/TWS: "+ex.GetBaseException().Message);}
    }
    string BeginExitPairRebuild(WorkspaceContract c,string account,WorkspaceOrder existing,double pos,bool buy,bool newStop,double newPrice){
        var key=OrderKey(existing.ClientId,existing.Id,existing.PermId);
        if(existing.PermId<=0||!chartRecoveredOrderObjects.TryGetValue(key,out _)||nextBrokerOrderId<0||nextBrokerOrderId>int.MaxValue-8||requestId>int.MaxValue-8||
           !PaperCanCancelRecovered(c.ConId,existing.Id)||!chartBrokerPositions.TryGetValue((account,c.ConId),out var position)||
           !PairOrderMatches(existing,existing,position.Quantity,pos,ObservedFilled(existing),OwnedWorking(existing,account),Int(ExitSource(existing),"ParentId")))
            return "Cannot verify the existing exit or position for OCA rebuild.";
        double stop=newStop?newPrice:existing.Stop??0,target=newStop?existing.Limit??0:newPrice;
        var now=DateTimeOffset.UtcNow;
        if(!PairPricesValid(buy,stop,target)||!PairStopSafe(buy,stop,TradingQuote(c.ConId,now),now))
            return "Stop/target prices are not valid against a fresh spread; existing exit left unchanged.";
        string group="ASJR-P-"+existing.Id+"-"+Guid.NewGuid().ToString("N")[..12];
        exitPairRebuild=new(c,account,existing,pos,position.Average,buy,stop,target,group,now);
        independentChangedAt=now;pairSnapshot=pairCancelledAt=default;pairNextCheck=now;pairExecutionChanged=false;
        recoveredCancelRequested.Add(existing.Id);
        try{
            AuditBrokerOrder(existing,"OCA REBUILD CANCEL REQUEST",detail:$"Cancel standalone #{existing.Id}; TP {target:0.00}, SL {stop:0.00}. Await zero-fill cancellation and fresh position.");
            ib.CancelPaperOrder(existing.Id);
            return paperMessage="Rebuilding exits: waiting for confirmed cancellation before sending the OCA pair. Protection may be temporarily absent.";
        }catch(Exception e){return paperMessage="Cancellation uncertain; no replacement pair sent. Check IBKR: "+e.GetBaseException().Message;}
    }
    void ObserveExitPairCancellation(int id,int client,int perm,string status,double? filled){
        if(exitPairRebuild is not {} r||id!=r.Existing.Id||client!=r.Existing.ClientId||perm!=r.Existing.PermId)return;
        if(filled is >0||status=="Filled")pairExecutionChanged=true;
        if(pairCancelledAt==default&&PairCancelVerified(r.Existing,id,client,perm,status,filled))pairCancelledAt=DateTimeOffset.UtcNow;
    }
    void ObserveExitPairExecution(string account,int conId){
        if(exitPairRebuild is {} r&&r.Account==account&&r.Contract.ConId==conId)pairExecutionChanged=true;
    }
    void PumpExitPairRebuild(DateTimeOffset now){
        if(exitPairRebuild is not {} r)return;
        void Finish(string msg){AuditBrokerOrder(r.Existing,"OCA REBUILD RESULT",msg);paperMessage=msg;exitPairRebuild=null;pairSnapshot=pairCancelledAt=default;independentChangedAt=now;}
        if(!ApiConnected||!ib.Ready||PaperAccount!=r.Account||HistoricalMode||now-r.Started>TimeSpan.FromSeconds(30)){
            Finish("Cancellation/rebuild not verified; no replacement pair sent. Inspect IBKR immediately; protection may be absent.");return;
        }
        if(pairExecutionChanged||ObservedFilled(r.Existing)!=0){
            Finish("Execution changed during cancellation; no replacement pair sent. Verify position and protection.");return;
        }
        if(pairCancelledAt==default||now<pairNextCheck)return;
        if(pairSnapshot==default){
            if(workspaceReportsActive&&(!positionsDone||!ordersDone||!executionsDone))return;
            var prior=workspaceReportStart;RequestWorkspaceReports(false,true,false);
            if(workspaceReportStart!=prior)pairSnapshot=workspaceReportStart;
            return;
        }
        if(workspaceReportStart!=pairSnapshot){pairSnapshot=default;pairNextCheck=now.AddSeconds(1);return;}
        if(pairSnapshot<pairCancelledAt||!positionsDone||!ordersDone||!executionsDone||workspaceReportCompleted<pairSnapshot||chartPositionsAt<pairSnapshot||chartOrdersAt<pairSnapshot)return;
        var orders=WorkingFor(r.Contract.ConId,r.Account);
        var position=chartBrokerPositions.GetValueOrDefault((r.Account,r.Contract.ConId));
        if(orders.Any(o=>o.Id==r.Existing.Id&&o.ClientId==r.Existing.ClientId&&o.PermId==r.Existing.PermId)&&orders.Length==1){
            pairSnapshot=default;pairNextCheck=now.AddSeconds(1);return;
        }
        if(position==null||!PairRebuildSnapshotValid(position.Quantity,r.Position,position.Average,r.Average,orders.Length,pairExecutionChanged,ObservedFilled(r.Existing))){
            Finish("Position or working orders changed after cancellation; no replacement pair sent. Verify protection.");return;
        }
        if(!PairPricesValid(r.Buy,r.Stop,r.Target)||!PairStopSafe(r.Buy,r.Stop,TradingQuote(r.Contract.ConId,now),now)){
            Finish("Stop is not valid against a fresh spread after cancellation; no replacement pair sent. Inspect protection.");return;
        }
        Finish("Zero-fill cancellation and unchanged position confirmed; sending both OCA exits together.");
        SendRebuiltExitPair(r,now);
    }
    void SendRebuiltExitPair(ExitPairRebuild r,DateTimeOffset now){
        if(nextBrokerOrderId<0||nextBrokerOrderId>int.MaxValue-8||requestId>int.MaxValue-8){
            paperMessage="OCA pair IDs unavailable after cancellation; inspect protection immediately.";AuditBrokerOrder(r.Existing,"OCA PAIR NOT SENT",paperMessage);return;
        }
        int first=Math.Max(nextBrokerOrderId,requestId+1),qty=(int)Math.Abs(r.Position);
        requestId=first+1;nextBrokerOrderId=first+2;
        try{
            var sl=ib.BuildPaperExit(first,r.Account,r.Buy,qty,0,true,r.Stop,r.Group,false);
            var tp=ib.BuildPaperExit(first+1,r.Account,r.Buy,qty,0,false,r.Target,r.Group,true);
            exitPairSubmission=new(r.Contract,r.Account,r.Existing,first,first+1,r.Buy,qty,r.Stop,r.Target,now);
            if(exitPairSubmission is {} sentPair)RetainPairIds(sentPair);pairEchoes.Clear();pairSubmissionNextSnapshot=now.AddSeconds(1);
            RegisterIndependent(r.Contract,r.Account,sl);RegisterIndependent(r.Contract,r.Account,tp);
            ib.PlacePaperOrder(first,r.Contract.Contract,sl);ib.PlacePaperOrder(first+1,r.Contract.Contract,tp);
            paperMessage=$"OCA pair SL #{first}, TP #{first+1} sent; waiting for broker-confirmed grouping.";
        }catch(Exception e){
            paperMessage="OCA pair submission uncertain after cancellation — inspect Gateway/TWS immediately. No automatic resend. "+e.GetBaseException().Message;
            AuditBrokerOrder(r.Existing,"OCA PAIR SEND UNCERTAIN",paperMessage);
        }
    }
    void ObserveExitPairOpenOrder(WorkspaceOrder o,object order){
        if(exitPairSubmission is not {} r||o.Account!=r.Account||o.ConId!=r.Contract.ConId||o.ClientId!=config.Int("Connection","ClientId")||
           (o.Id!=r.StopId&&o.Id!=r.TargetId))return;
        pairEchoes[o.Id]=(o,Str(order,"OcaGroup"),Int(order,"OcaType"),Str(order,"Transmit").Equals("True",StringComparison.OrdinalIgnoreCase),Int(order,"ParentId"));
        TryConfirmExitPair();
    }
    void ObserveExitPairStatus(int id,int client,int perm,string status){
        if(exitPairSubmission is not {} r||client!=config.Int("Connection","ClientId")||(id!=r.StopId&&id!=r.TargetId)||
           !pairEchoes.TryGetValue(id,out var echo)||echo.Order.PermId!=perm)return;
        pairEchoes[id]=(echo.Order with{Status=status},echo.Group,echo.Type,echo.Transmit,echo.Parent);TryConfirmExitPair();
    }
    void TryConfirmExitPair(){
        if(exitPairSubmission is not {} r||!pairEchoes.TryGetValue(r.StopId,out var sl)||!pairEchoes.TryGetValue(r.TargetId,out var tp))return;
        if(sl.Parent!=0||tp.Parent!=0||terminalIndependent.ContainsKey(r.StopId)||terminalIndependent.ContainsKey(r.TargetId)||
           !VerifiedExitLink(sl.Order,tp.Order,sl.Group,tp.Group,sl.Type,tp.Type,sl.Transmit,tp.Transmit,sl.Parent,tp.Parent)||
           sl.Order.Action!=(r.Buy?"SELL":"BUY")||sl.Order.Type!="STP"||tp.Order.Type!="LMT"||
           sl.Order.Quantity!=r.Quantity||tp.Order.Quantity!=r.Quantity||sl.Order.Stop!=r.Stop||tp.Order.Limit!=r.Target||
           ObservedFilled(sl.Order)!=0||ObservedFilled(tp.Order)!=0)return;
        paperMessage=$"IBKR confirmed OCA exits #{r.StopId}/#{r.TargetId}, group {sl.Group}.";
        AuditBrokerOrder(r.Previous,"OCA PAIR CONFIRMED",paperMessage);
        orderBeepAcks.Add((r.StopId,"Accepted"));orderBeepAcks.Add((r.TargetId,"Accepted"));OrderTing.Play();
        ClearPairIds(r.Account,r.Contract.ConId,[r.StopId,r.TargetId]);exitPairSubmission=null;pairEchoes.Clear();independentChangedAt=DateTimeOffset.UtcNow;brokerSnapshotDirty=true;
    }
    void PumpExitPairSubmission(DateTimeOffset now){
        if(exitPairSubmission is not {} r)return;
        if(!ApiConnected||!ib.Ready||PaperAccount!=r.Account||HistoricalMode||now-r.Started>TimeSpan.FromSeconds(30)||
           terminalIndependent.ContainsKey(r.StopId)||terminalIndependent.ContainsKey(r.TargetId)){
            paperMessage="OCA pair not jointly confirmed, or an exit became terminal; verify IBKR. No automatic resend.";
            AuditBrokerOrder(r.Previous,"OCA PAIR VERIFY",paperMessage);exitPairSubmission=null;pairEchoes.Clear();independentChangedAt=now;return;
        }
        if(now>=pairSubmissionNextSnapshot&&(!workspaceReportsActive||positionsDone&&ordersDone&&executionsDone)){
            pairSubmissionNextSnapshot=now.AddSeconds(3);RequestWorkspaceReports(false,true,false);
        }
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
        if(ActualCloseBusy)return; // Close owns snapshot reconciliation; no pair rebuild while closing.
        if(independentPending.Count>0&&independentPending.Values.Any(p=>now-p.Sent>TimeSpan.FromSeconds(30)))
            paperMessage="Unacknowledged order request; verify Gateway/TWS before restarting. No automatic resend.";
        PumpExitPairRebuild(now);PumpExitPairSubmission(now);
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
        SendIndependentExit(r.Contract,r.Account,buy,(int)qty,parent,r.Keep.Type=="STP",r.Price,FirstExitGroup(parent,NewExitGroup()));
    }
    readonly Dictionary<int,string> terminalIndependent=new();
    readonly HashSet<(int,string)> orderBeepAcks=new();
    void BeepOrderAcknowledgement(int id,string status){
        string? action=(status is "Submitted" or "PreSubmitted" or "Filled")&&independentRequests.ContainsKey(id)?"Accepted":
            (status is "Cancelled" or "ApiCancelled")&&recoveredCancelRequested.Contains(id)?"Cancelled":null;
        if(action=="Accepted"&&exitPairSubmission is {} pair&&(id==pair.StopId||id==pair.TargetId))return;
        if(action!=null&&orderBeepAcks.Add((id,action)))OrderTing.Play();
    }
    // Only explicit submit rejections resolve a pending request. Warnings (e.g. 2109/399),
    // connectivity errors and cancellation notices still await actual broker order evidence.
    internal static bool DefinitiveSubmissionReject(int code,string message)=>
        code==201||code==10052&&message.Contains("Invalid time in force",StringComparison.OrdinalIgnoreCase);
    void ObserveIndependentRejection(int id,int code,string message){
        if(!DefinitiveSubmissionReject(code,message)||!independentPending.TryGetValue(id,out var p)||!independentRequests.TryGetValue(id,out var request)||
           request.Account!=p.Account||request.ConId!=p.Contract)return;
        var now=DateTimeOffset.UtcNow;
        independentPending.Remove(id);terminalIndependent[id]="Rejected";
        independentChangedAt=now;exitSnapshotRequiredAt[(p.Account,p.Contract)]=now;brokerSnapshotDirty=true;
        // A rejected join never resends or cancels the previous sibling. Re-read the broker.
        if(exitPairSubmission is {} pair&&pair.Account==p.Account&&pair.Contract.ConId==p.Contract&&(id==pair.StopId||id==pair.TargetId)){
            if(pair.Previous.Id==pair.StopId||pair.Previous.Id==pair.TargetId)
                ClearPairIds(p.Account,p.Contract,[pair.StopId,pair.TargetId]); // single new leg joined an existing verified sibling
            else ClearPairIds(p.Account,p.Contract,[id]); // rebuild: preserve the other new leg's exact ID
            exitPairSubmission=null;pairEchoes.Clear();
        }else ClearPairIds(p.Account,p.Contract,[id]);
        paperMessage=$"IBKR rejected #{id} ({code}): {message} — refreshing broker position and orders.";
        AddPaperActivity(new(now,p.Account,p.Symbol,id,request.Role,"SUBMISSION REJECTED",request.Price,request.Type,Detail:paperMessage));
    }
    void ObserveIndependentStatus(int id,int client,string status){
        if(client!=config.Int("Connection","ClientId"))return;
        BeepOrderAcknowledgement(id,status);
        if(IsTerminal(status))terminalIndependent[id]=status;
        if(independentRequests.ContainsKey(id))paperMessage=$"IBKR {status} #{id}";
        if(independentPending.TryGetValue(id,out var pending)&&(IsTerminal(status)||CanModifyBrokerState(status)&&chartBrokerOrders.Values.Concat(workspaceOrders.Values).Any(o=>o.Id==id&&o.ClientId==client&&o.Account==pending.Account&&o.ConId==pending.Contract))){independentPending.Remove(id);independentChangedAt=DateTimeOffset.UtcNow;brokerSnapshotDirty=true;}
    }
}
