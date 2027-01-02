using System.Globalization;
namespace ASJR.Scanner;

internal sealed partial class ScannerManager
{
    int nextBrokerOrderId=-1;
    sealed class PaperBracket(WorkspaceContract contract,string account,ChartOrderDraft draft,int first)
    {
        public WorkspaceContract Contract=contract;
        public string Account=account;
        public ChartOrderDraft Draft=draft;
        public int First=first;
        public object?[] Orders=new object?[3];
        public string[] States=["Waiting","Waiting","Waiting"];
        public double[] Filled=[0,0,0];
        public bool[] Seen=new bool[3];
        public bool Confirmed,Failed,CancelPending,ClosedAtMarket;
        public double MarketExitFilled;
        public int EditLeg=-1,CancelLeg=-1;
        public double?[] AvgFill=new double?[3];
        public double EditPrice;
        public double? EditEchoPrice;
        public DateTimeOffset Sent=DateTimeOffset.UtcNow,LastUpdate=DateTimeOffset.UtcNow;
    }
    readonly Dictionary<int,PaperBracket> papers=new();
    internal static T? FindBracket<T>(IReadOnlyDictionary<int,T> ids,int id) where T:class=>ids.TryGetValue(id,out var p)?p:ids.TryGetValue(id-1,out p)?p:ids.TryGetValue(id-2,out p)?p:null;
    PaperBracket? FindPaper(int id)=>FindBracket(papers,id);
    static bool Finished(PaperBracket p)=>p.Confirmed&&!p.Failed&&p.EditLeg<0&&!p.CancelPending&&p.States.All(IsTerminal)&&(p.ClosedAtMarket||Math.Abs(RemainingPaper(p))<.000001);
    IEnumerable<PaperBracket> ActivePapers(int conId,string? account)=>papers.Values.Where(p=>p.Contract.ConId==conId&&p.Account==account&&!Finished(p));
    string paperMessage="";
    public string PaperOrderMessage{
        get{
            foreach(var p in papers.Values)if(!p.Failed&&(!p.Confirmed||p.EditLeg>=0||p.CancelPending)&&DateTimeOffset.UtcNow-p.Sent>TimeSpan.FromSeconds(30)){
                p.Failed=true;paperMessage="Broker acknowledgement incomplete. Check Gateway/TWS; do not resend.";
                log.Write("WARN",paperMessage+" | "+p.First);Audit(p,-1,"ACK TIMEOUT",paperMessage);
            }
            return paperMessage;
        }
    }
    public string? PaperStartBlock(int conId,bool buy,string account,bool hasExits=false){
        if(IndependentChanging)return "A broker order change is being reconciled; wait for its result.";
        if(PaperCloseBusy)return "A confirmed market close is being reconciled; wait for its result.";
        if(ActivePapers(conId,account).Any(p=>p.Failed||!p.Confirmed||p.EditLeg>=0||p.CancelPending))return "An order for this ticker is unresolved; inspect broker before adding another.";
        if(chartPositionsAt==default||chartOrdersAt==default||DateTimeOffset.UtcNow-chartPositionsAt>TimeSpan.FromSeconds(45)||DateTimeOffset.UtcNow-chartOrdersAt>TimeSpan.FromSeconds(45))return "Wait for a fresh IBKR position and working-order snapshot.";
        var working=WorkingFor(conId,account);
        bool opposite=ActivePapers(conId,account).Any(p=>p.Draft.Buy!=buy)||working.Any(o=>!IsNamedExit(o)&&o.Action!=(buy?"BUY":"SELL"))||
            chartBrokerPositions.TryGetValue((account,conId),out var position)&&position.Quantity!=0&&(position.Quantity>0)!=buy;
        if(opposite&&(hasExits||working.Length>0||ActivePapers(conId,account).Any()))return "Opposite order would change the net position while other orders or TP/SL exist. Cancel conflicting working exits/orders before submitting a standalone opposite order.";
        return null;
    }
    static bool IsTerminal(string s)=>s is "Filled" or "Cancelled" or "ApiCancelled";
    internal static (double? Price,bool IsCost) RecoveredExitReference(int exitSide,double positionQty,double brokerAverage,double? fillReference){
        if(exitSide is not (1 or -1)||!double.IsFinite(positionQty)||positionQty*exitSide>=0)return (null,false);
        if(fillReference is >0&&double.IsFinite(fillReference.Value))return (fillReference,false);
        return brokerAverage>0&&double.IsFinite(brokerAverage)?(brokerAverage,true):(null,false);
    }
    public ChartTradeLine[] PaperDisplay(int conId){
        if(HistoricalMode||!ApiConnected)return [];
        var active=ActivePapers(conId,PaperAccount).ToArray();
        var lines=active.SelectMany(p=>{
            bool openPosition=!p.ClosedAtMarket&&RemainingPaper(p)>0;
            var result=new List<ChartTradeLine>();
            foreach(var x in p.Draft.Lines(false)){
                int leg=LineLeg(x.Name),id=p.First+leg;
                if(IsTerminal(p.States[leg]))continue;
                double orderQuantity=Num(p.Orders[leg],"TotalQuantity")??p.Draft.Quantity;
                double? brokerPrice=Num(p.Orders[leg],leg==2?"AuxPrice":"LmtPrice");double price=(leg!=0||!p.Draft.Market)&&brokerPrice is >0?brokerPrice.Value:x.Price;
                result.Add(x with{Price=price,Caption=(leg==0?(p.Draft.Buy?"BUY":"SELL")+" entry":x.Name)+" #"+p.First,Confirmed=p.Seen[leg],Movable=PaperCanMoveLeg(conId,leg,id),CanCancel=PaperCanCancelLeg(conId,leg,id),OrderId=id,ClosePosition=false,Side=p.Draft.Buy?1:-1,Quantity=Math.Max(0,orderQuantity-p.Filled[leg]),EntryReference=p.AvgFill[0]??p.Draft.Entry,OrderType=leg==0?(p.Draft.Market?"MKT":"LMT"):leg==1?"LMT":"STP"});
            }
            if(openPosition&&p.AvgFill[0] is >0){
                var pos=p.Draft.Lines(false).First(x=>x.Name=="Entry");
                result.Add(pos with{Price=p.AvgFill[0]!.Value,Caption=$"{(p.Draft.Buy?"BUY":"SELL")} filled #{p.First}"+(IsTerminal(p.States[0])?"":" — cancel pending entry remainder first"),Confirmed=p.Seen[0],Movable=false,CanCancel=PaperCanClosePosition(conId,p.First),OrderId=p.First,ClosePosition=true,Side=p.Draft.Buy?1:-1,Quantity=RemainingPaper(p),EntryReference=p.AvgFill[0],OrderType="POS"});
            }
            return result.Where(x=>double.IsFinite(x.Price)&&x.Price>0);
        }).ToList();
        // The connected broker is the source of recovered orders and net positions.
        // No local journal or saved order rows are consulted for recovery.
        var managed=ManagedAccountIds().ToHashSet(StringComparer.Ordinal);
        foreach(var pos in chartBrokerPositions.Values.Where(p=>p.ConId==conId&&managed.Contains(p.Account)&&p.Quantity!=0&&p.Average>0)){
            var tracked=papers.Values.Where(p=>p.Contract.ConId==conId&&p.Account==pos.Account).ToArray();
            if(tracked.Length>0&&chartPositionsAt<tracked.Max(p=>p.LastUpdate))continue;
            double qty=active.Where(p=>p.Account==pos.Account&&!p.ClosedAtMarket).Sum(p=>(p.Draft.Buy?1:-1)*RemainingPaper(p));
            if(Math.Abs(qty-pos.Quantity)<.000001)continue;
            double? fillReference=GrossFillReference(pos.Account,conId,pos.Quantity);
            double linePrice=fillReference??pos.Average;
            lines.Add(new("Entry",linePrice,pos.Quantity>0?Color.MediumSeaGreen:Color.IndianRed,false,true,Caption:$"IBKR {(fillReference.HasValue?"execution average":"cost basis")} ({pos.Quantity:0.####}) {pos.Account}",OrderId:RecoveredPositionActionId,CanCancel:PaperCanCloseRecovered(conId,RecoveredPositionActionId),ClosePosition:true,Side:pos.Quantity>0?1:-1,Quantity:Math.Abs(pos.Quantity),EntryReference:fillReference,OrderType:"POS"));
        }
        int client=config.Int("Connection","ClientId");
        foreach(var pair in chartBrokerOrders.Where(k=>k.Value.ConId==conId&&managed.Contains(k.Value.Account)&&!IsTerminal(k.Value.Status))){
            var order=pair.Value;
            var owned=FindPaper(order.Id);
            if(order.ClientId==client&&owned!=null&&owned.Account==order.Account&&owned.Contract.ConId==conId)continue;
            // A still-working close limit is also a broker order; show it until it is terminal.
            // Only identify bracket exits when IBKR supplies a parent ID. Do not guess from price alone.
            int side=order.Action=="BUY"?1:order.Action=="SELL"?-1:0;
            double quantity=order.Quantity;int parentId=0;
            if(chartRecoveredOrderObjects.TryGetValue(pair.Key,out var source)){
                quantity=Num(source.Order,"TotalQuantity")??order.Quantity;parentId=Int(source.Order,"ParentId");
            }
            string name="Entry";double? reference=null;bool referenceIsCost=false;int displaySide=side;
            if((parentId>0||chartRecoveredOrderObjects.TryGetValue(pair.Key,out var exitSource)&&Str(exitSource.Order,"OrderRef").StartsWith("ASJR-EXIT-",StringComparison.Ordinal))&&side!=0&&order.Type is ("LMT" or "STP")){
                var parent=chartBrokerOrders.Values.FirstOrDefault(o=>o.Id==parentId&&o.ClientId==order.ClientId&&o.Account==order.Account&&o.ConId==conId&&o.Action!=order.Action&&o.Action is ("BUY" or "SELL"));
                if(parent is {Type:"LMT",Limit:>0}&&!IsTerminal(parent.Status))reference=parent.Limit;
                else if((parentId==0||parent is null||parent.Status=="Filled")&&chartBrokerPositions.TryGetValue((order.Account,conId),out var position)&&position.Quantity*side<0){
                    (reference,referenceIsCost)=RecoveredExitReference(side,position.Quantity,position.Average,GrossFillReference(position.Account,conId,position.Quantity));
                }
                name=order.Type=="STP"?"SL":"TP";displaySide=-side;
            }
            quantity=Math.Max(0,quantity-brokerFilled.GetValueOrDefault(pair.Key));
            lines.AddRange(BrokerOrderLines(order).Select(x=>x with{Name=name,OrderId=order.Id,CanCancel=PaperCanCancelRecovered(conId,order.Id),Movable=PaperCanMoveRecovered(conId,order.Id),Side=displaySide,Quantity=quantity,EntryReference=reference,ReferenceIsCost=referenceIsCost,OrderType=order.Type}));
        }
        // Link only broker-confirmed paired working ASJR exits, never coincident prices or draft legs.
        var linked=LinkedExitIds(conId,PaperAccount);
        return lines.Select(x=>x.Name is ("TP" or "SL")&&linked.Contains(x.OrderId)?x with{OcaLinked=true}:x).ToArray();
    }
    internal static bool VerifiedExitLink(WorkspaceOrder a,WorkspaceOrder b,string groupA,string groupB,int typeA,int typeB,bool transmitA,bool transmitB,int parentA,int parentB)=>
        a.Id>0&&b.Id>0&&a.Id!=b.Id&&a.PermId>0&&b.PermId>0&&a.PermId!=b.PermId&&a.ClientId==b.ClientId&&a.Account==b.Account&&a.ConId==b.ConId&&
        a.Action==b.Action&&a.Action is ("BUY" or "SELL")&&((a.Type=="LMT"&&b.Type=="STP")||(a.Type=="STP"&&b.Type=="LMT"))&&
        CanModifyBrokerState(a.Status)&&CanModifyBrokerState(b.Status)&&transmitA&&transmitB&&parentA==parentB&&
        ExitGroupVerified(groupA,groupB,typeA)&&typeB==2;
    HashSet<int> LinkedExitIds(int conId,string? account){
        var linked=new HashSet<int>();
        if(account==null)return linked;
        int client=config.Int("Connection","ClientId");
        var all=chartBrokerOrders.Values.Where(o=>o.ConId==conId&&o.Account==account&&!IsTerminal(o.Status)).ToArray();
        var candidates=all.Where(o=>o.ClientId==client&&IsNamedExit(o)&&all.Count(x=>x.Id==o.Id)==1).ToArray();
        foreach(var group in candidates.GroupBy(o=>Str(ExitSource(o),"OcaGroup"))){
            var pair=group.ToArray();if(pair.Length!=2)continue;
            var a=pair[0];var b=pair[1];var sa=ExitSource(a);var sb=ExitSource(b);
            if(VerifiedExitLink(a,b,group.Key,group.Key,Int(sa,"OcaType"),Int(sb,"OcaType"),
               Str(sa,"Transmit").Equals("True",StringComparison.OrdinalIgnoreCase),Str(sb,"Transmit").Equals("True",StringComparison.OrdinalIgnoreCase),
               Int(sa,"ParentId"),Int(sb,"ParentId"))){linked.Add(a.Id);linked.Add(b.Id);}
        }
        return linked;
    }
    internal static ChartTradeLine[] BrokerOrderLines(WorkspaceOrder o){
        if(IsTerminal(o.Status))return [];
        var result=new List<ChartTradeLine>();
        string type=o.Type.Trim().ToUpperInvariant();
        var color=o.Action=="BUY"?Color.MediumSeaGreen:Color.IndianRed;
        string label=$"IBKR {o.Action} {type} #{(o.Id>0?o.Id:o.PermId)} · C{o.ClientId} · {o.Account}";
        void Add(double? price,string suffix){
            if(price is >0&&double.IsFinite(price.Value))result.Add(new("Entry",price.Value,color,false,true,Caption:label+suffix));
        }
        if(type is "LMT" or "STP LMT" or "LIT" or "LOC")Add(o.Limit,type=="STP LMT"?" limit":"");
        if(type is "STP" or "STP LMT" or "MIT" or "LIT")Add(o.Stop,type=="STP LMT"?" trigger":"");
        return result.ToArray();
    }
    static int LineLeg(string name)=>name switch{"Entry"=>0,"TP"=>1,"SL"=>2,_=>-1};
    public bool PaperDraftValid(ChartOrderDraft d,bool editing)=>editing?d.Quantity>0&&double.IsFinite(d.Entry)&&double.IsFinite(d.Stop)&&double.IsFinite(d.Target)&&d.Entry>0&&d.Stop>0&&d.Target>0&&(d.Buy?d.Stop<d.Target:d.Stop>d.Target):d.Valid;
    // Cancel a broker-observed leg independently of whether its parent has filled.
    internal static bool CanCancelBrokerState(string state)=>state is "Submitted" or "PreSubmitted" or "PendingSubmit" or "Inactive";
    internal static bool CanModifyBrokerState(string state)=>state is "Submitted" or "PreSubmitted";
    internal static bool IsScheduledOrderWarning(int code,string message)=>code==399&&message.Contains("Your order will not be placed at the exchange until",StringComparison.OrdinalIgnoreCase);
    public bool PaperCanCancelLeg(int conId,int leg,int id)=>!PaperCloseBusy&&leg>=0&&leg<=2&&ApiConnected&&ib.Ready&&!HistoricalMode&&PaperAccount!=null&&FindPaper(id) is {EditLeg:<0,CancelPending:false} p&&p.First+leg==id&&p.Contract.ConId==conId&&p.Account==PaperAccount&&p.Seen[leg]&&p.Filled[leg]<(Num(p.Orders[leg],"TotalQuantity")??p.Draft.Quantity)&&CanCancelBrokerState(p.States[leg]);
    readonly HashSet<int> recoveredCancelRequested=new();
    bool IsLocallyTrackedOrder(WorkspaceOrder o)=>o.ClientId==config.Int("Connection","ClientId")&&((FindPaper(o.Id) is { } p&&p.Account==o.Account&&p.Contract.ConId==o.ConId)||closeOrders.ContainsKey(o.Id)||recoveredClose?.ExitId==o.Id);
    void AuditBrokerOrder(WorkspaceOrder o,string evt,string? detail=null,double? requested=null,double? executed=null,double? quantity=null){
        if(o.Account!=PaperAccount)return;
        double? price=requested??(o.Type=="STP"?o.Stop:o.Type=="LMT"?o.Limit:null);
        AddPaperActivity(new(DateTimeOffset.UtcNow,o.Account,o.Symbol,o.Id,"Broker",evt,price,o.Type,executed,quantity??o.Quantity,Detail:detail));
    }
    public string LogChartCancelRejected(WorkspaceContract c,string account,string name,int id,string? reason=null){
        reason??=PositionChangeBlocked(account,c.ConId)?PositionChangeBlockReason(account,c.ConId):"Order is not verified as working under this API client/account, or cancellation already requested.";
        AddPaperActivity(new(DateTimeOffset.UtcNow,account,c.Symbol,id,name,"CANCEL NOT SENT",Detail:reason));return paperMessage=reason;
    }
    public bool PaperCanCancelRecovered(int conId,int id)
    {
        if(id<=0||exitRestore!=null||ActualCloseBusy||!ApiConnected||!ib.Ready||HistoricalMode||PaperAccount is not { } account||FindPaper(id)!=null||recoveredCancelRequested.Contains(id)||DateTimeOffset.UtcNow-chartOrdersAt>TimeSpan.FromSeconds(30))return false;
        int client=config.Int("Connection","ClientId");
        var matched=chartBrokerOrders.Values.Where(o=>o.Id==id&&o.ClientId==client&&o.Account==account&&o.ConId==conId&&o.PermId>0&&CanCancelBrokerState(o.Status)).ToArray();
        return matched.Length==1&&(!PositionChangeBlocked(account,conId)||PairXRecoveryAvailable&&IsNamedExit(matched[0]));
    }
    readonly Dictionary<int,DateTimeOffset> recoveredEditRequested=new();
    readonly Dictionary<int,double> recoveredEditPrice=new();
    internal static bool ConfirmedEditPrice(string status,double? actual,double expected)=>CanModifyBrokerState(status)&&actual.HasValue&&Math.Abs(actual.Value-expected)<.000001;
    void ConfirmRecoveredEdit(WorkspaceOrder observed){
        if(observed.ClientId!=config.Int("Connection","ClientId")||observed.Account!=PaperAccount||!recoveredEditPrice.TryGetValue(observed.Id,out var expected))return;
        if(IsTerminal(observed.Status)){recoveredEditRequested.Remove(observed.Id);recoveredEditPrice.Remove(observed.Id);return;}
        double? actual=observed.Type=="STP"?observed.Stop:observed.Limit;
        if(actual is double confirmed&&ConfirmedEditPrice(observed.Status,confirmed,expected)){recoveredEditRequested.Remove(observed.Id);recoveredEditPrice.Remove(observed.Id);UpdateIndependentRequestPrice(observed.Id,confirmed);AuditBrokerOrder(observed,"MODIFY CONFIRMED",requested:actual);OrderTing.Play();}
    }
    public bool PaperCanMoveRecovered(int conId,int id)
    {
        if(PaperAccount is not {} account||PositionChangeBlocked(account,conId)||!PaperCanCancelRecovered(conId,id)||closeOrders.TryGetValue(id,out var close)&&!close.WorkingLimit)return false;
        // A pending audit is not a permission lock for same-ID limit price changes.
        int client=config.Int("Connection","ClientId");
        return chartBrokerOrders.Any(k=>k.Value.Id==id&&k.Value.ClientId==client&&k.Value.Account==PaperAccount&&k.Value.ConId==conId&&k.Value.Type is ("LMT" or "STP")&&(!recoveredEditRequested.ContainsKey(id)||k.Value.Type=="LMT")&&CanModifyBrokerState(k.Value.Status)&&brokerFilled.GetValueOrDefault(k.Key)<k.Value.Quantity&&(k.Value.Type!="STP"||brokerFilled.GetValueOrDefault(k.Key)==0)&&chartRecoveredOrderObjects.ContainsKey(k.Key));
    }
    public string MoveRecoveredPaperOrder(WorkspaceContract c,string account,int id,double price)
    {
        if(PaperAccount!=account||!PaperCanMoveRecovered(c.ConId,id)||!double.IsFinite(price)||price<=0)return "Recovered order is not verified for modification.";
        price=ChartOrderDraft.Round(price);
        int client=config.Int("Connection","ClientId");
        var pair=chartBrokerOrders.Single(k=>k.Value.Id==id&&k.Value.ClientId==client&&k.Value.Account==account&&k.Value.ConId==c.ConId);
        var o=pair.Value;var source=chartRecoveredOrderObjects[pair.Key];
        if(o.Action is not ("BUY" or "SELL"))return "Unsupported order side.";
        if(o.Type=="STP"&&HasWorkspaceQuote(c.ConId)&&ChartQuoteFor(c.ConId).Fresh(DateTimeOffset.UtcNow)&&(o.Action=="BUY"?price<=ChartQuoteFor(c.ConId).Ask!.Value:price>=ChartQuoteFor(c.ConId).Bid!.Value))return "Stop must remain on the correct side of the live spread.";
        recoveredEditRequested[id]=DateTimeOffset.UtcNow;recoveredEditPrice[id]=price;
        try{AuditBrokerOrder(o,"MODIFY REQUEST",requested:price);ib.ModifyPaperPrice(id,source.Contract,source.Order,o.Type=="STP"?2:1,price);return $"Modification requested for recovered order #{id} at {price:0.00}; verify IBKR acknowledgement.";}
        catch(Exception e){return "Modification uncertain — check Gateway/TWS: "+e.GetBaseException().Message;}
    }
    public string CancelRecoveredPaperOrder(WorkspaceContract c,string account,int id)
    {
        if(PaperAccount!=account||!PaperCanCancelRecovered(c.ConId,id))return "Recovered order is no longer verified; check IBKR.";
        var o=chartBrokerOrders.Values.Single(x=>x.Id==id&&x.ClientId==config.Int("Connection","ClientId")&&x.Account==account&&x.ConId==c.ConId);
        if(IsNamedExit(o)&&HasExitSibling(c,account,o)){PrepareExitRestore(c,account,o);if(exitRestore==null)return "Cannot verify the linked sibling safely yet; refresh IBKR orders before cancellation.";}
        if(PairXRecoveryAvailable){StopPairVerificationForExitCancel(account,c.ConId);AuditBrokerOrder(o,"OCA EXIT CANCEL RECOVERY",detail:"Cancel selected verified exit only; outstanding pair IDs retained until broker reconciliation.");}
        recoveredCancelRequested.Add(id);
        try{AuditBrokerOrder(o,"CANCEL REQUEST");ib.CancelPaperOrder(id);return $"Cancellation requested for recovered order #{id}; verify broker status and attached exits.";}
        catch(Exception e){return "Cancellation uncertain — check Gateway/TWS: "+e.GetBaseException().Message;}
    }
    public string CancelPaperLeg(WorkspaceContract c,string account,int leg,int orderId){
        if(!PaperCanCancelLeg(c.ConId,leg,orderId)||FindPaper(orderId) is not { } p||p.First+leg!=orderId||PaperAccount!=account||account!=p.Account)return "No verified matching unfilled working order to cancel.";
        p.CancelPending=true;p.CancelLeg=leg;p.Sent=DateTimeOffset.UtcNow;
        paperMessage=$"Cancellation requested for {LegName(leg)} #{orderId}; awaiting broker. Check attached exits.";
        Audit(p,leg,"CANCEL REQUEST",paperMessage);
        try{ib.CancelPaperOrder(orderId);log.Write("INFO",paperMessage);}catch(Exception e){p.Failed=true;paperMessage="Cancellation uncertain — check Gateway/TWS: "+e.GetBaseException().Message;Audit(p,leg,"CANCEL UNCERTAIN",paperMessage);log.Write("WARN",paperMessage);}
        return paperMessage;
    }
    public bool PaperCanMoveLeg(int conId,int leg,int id)=>!PaperCloseBusy&&leg>=0&&leg<=2&&ApiConnected&&ib.Ready&&!HistoricalMode&&FindPaper(id) is {Failed:false,EditLeg:<0,CancelPending:false} p&&p.First+leg==id&&p.Contract.ConId==conId&&p.Account==PaperAccount&&p.Seen[leg]&&p.Orders[leg]!=null&&p.Filled[leg]<p.Draft.Quantity&&CanModifyBrokerState(p.States[leg])&&(leg!=2||p.Filled[leg]==0)&&(leg!=0||!p.Draft.Market);
    public ChartOrderDraft? PaperEditable(int conId,int first)=>!PaperCloseBusy&&FindPaper(first) is {Failed:false,EditLeg:<0,CancelPending:false} p&&p.First==first&&p.Contract.ConId==conId&&p.Account==PaperAccount&&Enumerable.Range(0,3).Any(i=>PaperCanMoveLeg(conId,i,first+i))?p.Draft:null;
    internal static string? VerifiedTradingAccount(string managedAccounts){
        var accounts=managedAccounts.Split(',',StringSplitOptions.TrimEntries|StringSplitOptions.RemoveEmptyEntries);
        if(accounts.Length!=1)return null;
        string account=accounts[0];
        int prefix=account.StartsWith("DU",StringComparison.Ordinal)?2:account.StartsWith("U",StringComparison.Ordinal)?1:0;
        return prefix>0&&account.Length>prefix&&account[prefix..].All(c=>c>='0'&&c<='9')?account:null;
    }
    public string? TradingAccount=>VerifiedTradingAccount(WorkspaceAccounts);
    // Legacy helper name retained for the existing order/audit code; it is no longer a paper-port gate.
    public string? PaperAccount=>IBConnection.DraftMutationAccount(WorkspaceAccounts,config.Get("Safety","ExpectedPaperAccount"));
    void ObserveOrderId(int id){if(id>=0&&id<int.MaxValue-8){nextBrokerOrderId=Math.Max(nextBrokerOrderId,id+1);requestId=Math.Max(requestId,id);}}
    public string? ValidatePaper(WorkspaceContract c,ChartOrderDraft draft,string account,bool sl=true,bool tp=true)
    {
        if(!ApiConnected||!ib.Ready||HistoricalMode||PaperAccount!=account||nextBrokerOrderId<0)return "One verified IBKR account, current date and ready API required.";
        if(c.ConId<=0||Str(c.Contract,"SecType")!="STK"||Str(c.Contract,"Currency")!="USD"||Str(c.Contract,"Exchange")!="SMART"||!HasWorkspaceQuote(c.ConId))return "Resolved USD stock/ETF and matching quote required.";
        var now=DateTimeOffset.UtcNow;
        if(EntrySubmissionKind(draft.Market,now)==null)return "Market orders require the US stock regular trading session (RTH). Use LIMIT outside RTH.";
        if(!OptionalDraftValid(draft,sl,tp))return "Valid order prices and quantity required.";
        if(RequiresFreshEntryQuote(draft.Market,now)&&!ChartQuoteFor(c.ConId).Fresh(now))return "Fresh real-time bid/ask required for this entry.";
        var q=ChartQuoteFor(c.ConId);
        if(draft.Market&&((sl&&(draft.Buy?draft.Stop>=q.Bid!.Value:draft.Stop<=q.Ask!.Value))||(tp&&(draft.Buy?draft.Target<=q.Ask!.Value:draft.Target>=q.Bid!.Value))))return "SL/TP must remain on the correct side of the live spread for a market entry.";
        return null;
    }
    internal static string? EntrySubmissionKind(bool market,DateTimeOffset now)=>market?(IsRegularOrderSession(now)?"MKT":null):"LMT";
    internal static bool RequiresFreshEntryQuote(bool market,DateTimeOffset now)=>market;
    internal static ChartOrderDraft EffectiveEntryDraft(ChartOrderDraft draft,string session)=>draft;
    internal static bool OptionalDraftValid(ChartOrderDraft d,bool sl,bool tp)=>d.Quantity>0&&double.IsFinite(d.Entry)&&d.Entry>0&&
        (!sl||double.IsFinite(d.Stop)&&d.Stop>0&&(d.Buy?d.Stop<d.Entry:d.Stop>d.Entry))&&
        (!tp||double.IsFinite(d.Target)&&d.Target>0&&(d.Buy?d.Target>d.Entry:d.Target<d.Entry));
    public string LogEntryBlocked(WorkspaceContract c,ChartOrderDraft draft,string account,string reason){
        AddPaperActivity(new(DateTimeOffset.UtcNow,account,c.Symbol,0,"Entry","ENTRY NOT SENT",draft.Entry,draft.Market?"MKT ref":"LMT",Quantity:draft.Quantity,Detail:(draft.Buy?"BUY":"SELL")+" | "+reason));
        return paperMessage=reason;
    }
    public string SubmitPaper(WorkspaceContract c,ChartOrderDraft draft,string account,string session,bool sl=true,bool tp=true)
    {
        if(EntrySubmissionKind(draft.Market,DateTimeOffset.UtcNow)!=session)return LogEntryBlocked(c,draft,account,"Session or order type changed; market orders require RTH. Use LIMIT outside RTH.");
        if(PaperStartBlock(c.ConId,draft.Buy,account,sl||tp) is { } block)return LogEntryBlocked(c,draft,account,block);
        if(ValidatePaper(c,draft,account,sl,tp) is { } error)return LogEntryBlocked(c,draft,account,error);
        if(!draft.Market&&!ChartQuoteFor(c.ConId).Fresh(DateTimeOffset.UtcNow))AddPaperActivity(new(DateTimeOffset.UtcNow,account,c.Symbol,0,"Entry","LIMIT PRICE NOTICE",draft.Entry,"LMT",Quantity:draft.Quantity,Detail:"Explicit reviewed limit price; live bid/ask not fresh."));
        draft=EffectiveEntryDraft(draft,session);
        if(requestId>int.MaxValue-8||nextBrokerOrderId>int.MaxValue-8)return LogEntryBlocked(c,draft,account,"Order ID limit reached.");
        int first=Math.Max(nextBrokerOrderId,requestId+1);
        requestId=first+2;nextBrokerOrderId=first+3;
        object[] orders;
        try{orders=ib.BuildPaperBracket(first,account,draft,sl,tp);}
        catch(Exception ex){return LogEntryBlocked(c,draft,account,"SDK order construction failed: "+ex.GetBaseException().Message);}
        LoadWorkspaceJournal();
        BeginGrossBasis(c,account);
        // New submissions are displayed/recovered by broker identity, never by a locally assumed three-ID bracket.
        try{
            foreach(var order in orders)RegisterIndependent(c,account,order);
            foreach(var order in orders)ib.PlacePaperOrder(Int(order,"OrderId"),c.Contract,order);
            return paperMessage=$"Entry #{first} submitted; awaiting IBKR acknowledgement."+(sl?" Native stop execution outside regular hours depends on IBKR support.":"");
        }catch(Exception ex){return paperMessage="Submission uncertain — inspect Gateway/TWS before retrying: "+ex.GetBaseException().Message;}
    }
    public string ModifyPaper(WorkspaceContract c,ChartOrderDraft change,string account,int first)
    {
        if(PaperCloseBusy||FindPaper(first) is not {Failed:false,EditLeg:<0,CancelPending:false} p||p.First!=first||p.Contract.ConId!=c.ConId||p.Account!=account)return "No acknowledged matching order bracket.";
        int[] changed=Enumerable.Range(0,3).Where(i=>Price(p.Draft,i)!=Price(change,i)).ToArray();
        if(changed.Length!=1||change.Buy!=p.Draft.Buy||change.Market!=p.Draft.Market||change.Quantity!=p.Draft.Quantity)return "Modify one price at a time; quantity and direction cannot change.";
        int leg=changed[0];if(leg==0&&(p.Draft.Market||p.Filled[0]>=p.Draft.Quantity))return "Only the working remainder of a limit entry can be modified.";
        if(!PaperCanMoveLeg(c.ConId,leg,first+leg))return "Leg is not confirmed working/unfilled. Check broker reports.";
        // Market parent reference is historical after entry; validate the edited exits against the live spread, not a moving entry reference.
        if(!ApiConnected||!ib.Ready||HistoricalMode||PaperAccount!=account)return "Verified IBKR session required.";
        if(!double.IsFinite(Price(change,leg))||Price(change,leg)<=0)return "Invalid modified order price.";
        bool stopWorking=!IsTerminal(p.States[2]),targetWorking=!IsTerminal(p.States[1]);
        if(p.Filled[0]==0&&((stopWorking&&(change.Buy?change.Stop>=change.Entry:change.Stop<=change.Entry))||(targetWorking&&(change.Buy?change.Target<=change.Entry:change.Target>=change.Entry))))return "Before entry fills, working SL/TP must bracket entry.";
        if(stopWorking&&targetWorking&&(change.Buy?change.Stop>=change.Target:change.Stop<=change.Target))return "Working SL and TP must remain in the correct order.";
        if(p.Filled[0]>0&&leg==2&&HasWorkspaceQuote(c.ConId)&&ChartQuoteFor(c.ConId).Fresh(DateTimeOffset.UtcNow)&&(change.Buy?change.Stop>=ChartQuoteFor(c.ConId).Bid!.Value:change.Stop<=ChartQuoteFor(c.ConId).Ask!.Value))return "Stop must remain on the correct side of the live spread.";
        double price=Price(change,leg);
        p.EditLeg=leg;p.EditPrice=price;p.EditEchoPrice=null;p.Sent=DateTimeOffset.UtcNow;
        paperMessage=$"Modifying order {p.First+leg}; awaiting IBKR acknowledgement.";
        Audit(p,leg,"MODIFY REQUEST",requested:price,qty:change.Quantity);
        try{ib.ModifyPaperPrice(p.First+leg,c.Contract,p.Orders[leg]!,leg,price);log.Write("INFO",paperMessage+" | "+price.ToString(CultureInfo.InvariantCulture));}
        catch(Exception ex){p.Failed=true;paperMessage="Modification uncertain — inspect Gateway/TWS: "+ex.GetBaseException().Message;log.Write("ERROR",paperMessage);Audit(p,leg,"MODIFY UNCERTAIN",paperMessage);}
        return paperMessage;
    }
    static double Price(ChartOrderDraft d,int leg)=>leg==0?d.Entry:leg==1?d.Target:d.Stop;
    void PaperError(int id,int code,string message)
    {
        if(CloseError(id,code,message))return;
        if(recoveredEditRequested.ContainsKey(id)&&DefinitiveSubmissionReject(code,message)&&chartBrokerOrders.Values.FirstOrDefault(o=>o.Id==id&&o.ClientId==config.Int("Connection","ClientId")&&o.Account==PaperAccount) is {} rejectedEdit){
            // Rejection of an edit is not rejection of the existing working order.
            recoveredEditRequested.Remove(id);recoveredEditPrice.Remove(id);brokerSnapshotDirty=true;
            paperMessage=$"IBKR modification rejected #{id}: {message}";
            AuditBrokerOrder(rejectedEdit,"IBKR RESPONSE "+code,message);return;
        }
        if(independentPending.TryGetValue(id,out var pending)){AddPaperActivity(new(DateTimeOffset.UtcNow,pending.Account,pending.Symbol,id,"Broker","IBKR RESPONSE "+code,Detail:message));if(!IsScheduledOrderWarning(code,message)&&code!=202)paperMessage="IBKR order response — "+message;ObserveIndependentRejection(id,code,message);}
        if(FindPaper(id) is not { } p||id<p.First||id>p.First+2){var o=chartBrokerOrders.Values.FirstOrDefault(o=>o.Id==id&&o.ClientId==config.Int("Connection","ClientId")&&o.Account==PaperAccount);if(o!=null)AuditBrokerOrder(o,"IBKR RESPONSE "+code,message);return;}
        Audit(p,id-p.First,"IBKR RESPONSE "+code,message);
        if(code==202){paperMessage="Broker cancellation reported: "+message;return;}
        if(IsScheduledOrderWarning(code,message)){paperMessage="IBKR scheduled order warning; waiting for individual broker acknowledgement.";log.Write("INFO",message);return;}
        // Any order-specific error/warning is conservatively treated as requiring reconciliation.
        p.Failed=true;paperMessage="IBKR order response — inspect Gateway/TWS: "+message;log.Write("WARN",paperMessage);
    }
    void PaperEvent(string name,object?[] a)
    {
        if(name is not ("openOrder" or "orderStatus")||a.Length<2)return;
        int id=Convert.ToInt32(a[0]);ObserveOrderId(id);
        if(CloseEvent(name,a,id))return;
        if(FindPaper(id) is not { } p||id<p.First||id>p.First+2)return;
        int leg=id-p.First;string priorState=p.States[leg];double priorFilled=p.Filled[leg];double? priorAvg=p.AvgFill[leg];
        if(name=="openOrder"&&a.Length>=4){
            object? order=a[2];if(order==null||Int(order,"ClientId")!=config.Int("Connection","ClientId")||Str(order,"Account")!=p.Account||Int(a[1],"ConId")!=p.Contract.ConId)return;
            if(Int(order,"ParentId")!=(leg==0?0:p.First)||Str(order,"Action")!=(leg==0?(p.Draft.Buy?"BUY":"SELL"):(p.Draft.Buy?"SELL":"BUY"))){p.Failed=true;paperMessage="IBKR bracket identity mismatch — check Gateway/TWS.";log.Write("WARN",paperMessage);Audit(p,leg,"IDENTITY MISMATCH",paperMessage);return;}
            p.Orders[leg]=order;p.Seen[leg]=true;var observed=Str(a[3],"Status");if(!IsTerminal(p.States[leg]))p.States[leg]=observed;
            if(Num(order,"TotalQuantity") is double brokerQty&&Math.Abs(brokerQty-p.Draft.Quantity)>.000001){p.Failed=true;paperMessage="Broker order quantity changed; reconcile before modifying or closing.";Audit(p,leg,"BROKER QUANTITY CHANGE",paperMessage);}
            if(p.EditLeg!=leg&&Num(order,leg==2?"AuxPrice":"LmtPrice") is double observedPrice&&observedPrice>0&&(leg!=0||!p.Draft.Market)&&Math.Abs(Price(p.Draft,leg)-observedPrice)>.000001){
                p.Draft=p.Draft.Move(leg==0?"Entry":leg==1?"TP":"SL",observedPrice);p.LastUpdate=DateTimeOffset.UtcNow;Audit(p,leg,"IBKR PRICE UPDATE",requested:observedPrice);
            }
            if(p.EditLeg==leg)p.EditEchoPrice=Num(order,leg==2?"AuxPrice":"LmtPrice");
        }else if(name=="orderStatus"&&a.Length>=9&&Convert.ToInt32(a[8])==config.Int("Connection","ClientId")){
            string incoming=Convert.ToString(a[1])??"";if(!IsTerminal(p.States[leg])||incoming=="Filled")p.States[leg]=incoming;p.Filled[leg]=Math.Max(p.Filled[leg],BrokerNumber(a[2])??0);
            if(a.Length>4&&BrokerNumber(a[4]) is double avg&&avg>0)p.AvgFill[leg]=avg;
        }else return;
        // openOrder may echo the new price before a separate working orderStatus arrives.
        if(p.EditLeg==leg&&ConfirmedEditPrice(p.States[leg],p.EditEchoPrice,p.EditPrice)&&p.EditEchoPrice is double actual){
            p.Draft=p.Draft.Move(leg==0?"Entry":leg==1?"TP":"SL",actual);p.EditLeg=-1;p.EditEchoPrice=null;
            paperMessage=$"IBKR confirmed modification {id} | {actual:0.00}";Audit(p,leg,"MODIFY CONFIRMED",requested:actual);log.Write("INFO",paperMessage);OrderTing.Play();
        }
        if(priorState!=p.States[leg]||priorFilled!=p.Filled[leg]||priorAvg!=p.AvgFill[leg]){
            p.LastUpdate=DateTimeOffset.UtcNow;
            Audit(p,leg,"IBKR "+p.States[leg],p.AvgFill[leg].HasValue?"Status average fill; exact execution time/price comes from execDetails.":null,
                executed:p.AvgFill[leg],qty:p.Filled[leg]>0?p.Filled[leg]:null);}
        if(p.EditLeg==leg&&IsTerminal(p.States[leg]))p.EditLeg=-1;
        if(p.CancelPending&&p.CancelLeg==leg&&IsTerminal(p.States[leg])){
            p.CancelPending=false;p.CancelLeg=-1;if(p.States[leg]!="Filled")OrderTing.Play();Audit(p,leg,p.States[leg]=="Filled"?"CANCEL RACED FILL":"CANCEL CONFIRMED","Verify attached orders at broker.");
        }
        if(p.Failed)return;
        if(!p.Confirmed&&p.Seen.All(x=>x)&&p.States.All(x=>x is "Submitted" or "PreSubmitted" or "Filled" or "Cancelled" or "ApiCancelled")){
            p.Confirmed=true;paperMessage=$"IBKR confirmed order bracket {p.First} | "+string.Join(" / ",p.States);log.Write("INFO",paperMessage);Audit(p,-1,"BRACKET ACKNOWLEDGED",paperMessage);OrderTing.Play();
        }else if(p.Confirmed&&p.EditLeg<0&&!PaperCloseBusy)paperMessage=$"Order bracket {p.First} | Entry {p.States[0]} | TP {p.States[1]} | SL {p.States[2]}";
    }
}
