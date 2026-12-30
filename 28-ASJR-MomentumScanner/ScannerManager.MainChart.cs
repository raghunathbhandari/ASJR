using System.Globalization;
using System.Text.Json;
namespace ASJR.Scanner;

internal readonly record struct WorkspaceTradePrint(long Sequence,long Time,double Price,double Size,int Side);

internal sealed partial class ScannerManager
{
    int workspaceExecRequest,workspaceFeedGeneration;
    readonly Dictionary<int,DateTimeOffset> workspaceTradeRequests=new();
    readonly Dictionary<int,WorkspaceChartFeed> workspaceFeeds=new();
    readonly Dictionary<int,int> workspaceOwners=new();
    internal sealed class WorkspaceChartFeed(WorkspaceContract contract,int generation)
    {
        internal WorkspaceContract Contract=contract;
        internal int QuoteId,TradeId;
        internal WorkspaceQuote Quote=WorkspaceQuote.Empty;
        internal string QuoteStatus="Not subscribed",TradeStatus="Trade ticks not subscribed";
        internal bool TradeAttempted;
        internal int LiveRevision;
        internal int Generation=generation;
        internal long Sequence;
        internal readonly HashSet<int> Owners=new();
        internal readonly SortedDictionary<long,WorkspaceLiveMinute> Minutes=new();
        internal readonly Queue<WorkspaceTradePrint> Prints=new();
    }
    const int WorkspaceTradePrintLimit=20000;
    internal static WorkspaceChartFeed? FeedForSlot(int slot,IReadOnlyDictionary<int,int> owners,IReadOnlyDictionary<int,WorkspaceChartFeed> feeds)=>owners.TryGetValue(slot,out int cid)&&feeds.TryGetValue(cid,out var feed)?feed:null;
    internal static WorkspaceChartFeed? FeedForRequest(IEnumerable<WorkspaceChartFeed> feeds,int id,bool trade)=>id>0?feeds.FirstOrDefault(f=>(trade?f.TradeId:f.QuoteId)==id):null;
    internal WorkspaceChartFeed? WorkspaceFeed(int slot)=>FeedForSlot(slot,workspaceOwners,workspaceFeeds);
    internal bool HasWorkspaceQuote(int conId)=>ApiConnected&&workspaceFeeds.ContainsKey(conId);
    internal WorkspaceQuote ChartQuoteFor(int conId)=>ApiConnected&&workspaceFeeds.TryGetValue(conId,out var feed)?feed.Quote:WorkspaceQuote.Empty;
    internal void EnsureWorkspaceTrades(int slot,WorkspaceContract contract)
    {
        if(!ApiConnected||HistoricalMode||WorkspaceFeed(slot) is not {} feed||feed.Contract.ConId!=contract.ConId||feed.TradeAttempted)return;
        var now=DateTimeOffset.UtcNow;
        if(workspaceTradeRequests.TryGetValue(contract.ConId,out var previous)&&now-previous<TimeSpan.FromSeconds(15)){feed.TradeStatus="Trade ticks pacing wait";return;}
        feed.TradeAttempted=true;workspaceTradeRequests[contract.ConId]=now;feed.TradeId=Id();
        try{ib.TradeTicks(feed.TradeId,contract.Contract);feed.TradeStatus="Waiting for live trade ticks";log.Write("INFO","MainChart live Last ticks (no backfill) "+contract.Symbol);}
        catch(Exception ex){feed.TradeId=0;feed.TradeStatus="Trade ticks unavailable";log.Write("WARN",ex.GetBaseException().Message);}
        feed.LiveRevision++;
    }
    void StopWorkspaceTrades(WorkspaceChartFeed feed)
    {
        int id=feed.TradeId;feed.TradeId=0;feed.TradeAttempted=false;feed.Minutes.Clear();feed.Prints.Clear();feed.LiveRevision++;
        feed.TradeStatus="Trade ticks not subscribed";
        if(id>0){ExpectCancel(id);try{ib.CancelTradeTicks(id);}catch{}}
    }
    void WorkspaceTradeError(int id,string message)
    {
        if(id<=0||FeedForRequest(workspaceFeeds.Values,id,true) is not {} feed)return;
        feed.TradeId=0;feed.TradeStatus="Trade ticks unavailable: "+message;feed.LiveRevision++;
    }
    void WorkspaceQuoteError(int id,string message)
    {
        if(id<=0||FeedForRequest(workspaceFeeds.Values,id,false) is not {} feed)return;
        feed.Quote=WorkspaceQuote.Empty;feed.QuoteStatus=message;
    }

    public string WorkspaceAccounts{get;private set;}="";
    public string WorkspaceEnvironment=>"IBKR port "+config.Int("Connection","Port");
    readonly Dictionary<(string,int),WorkspacePosition> workspacePositions=new();
    readonly Dictionary<(int,int,int),WorkspaceOrder> workspaceOrders=new();
    readonly Dictionary<(string,int),WorkspacePosition> chartBrokerPositions=new();
    readonly Dictionary<(int,int,int),WorkspaceOrder> chartBrokerOrders=new();
    readonly Dictionary<(int,int,int),(object Contract,object Order)> recoveredOrderObjects=new();
    readonly Dictionary<(int,int,int),(object Contract,object Order)> chartRecoveredOrderObjects=new();
    readonly Dictionary<(int,int,int),double> brokerFilled=new();
    readonly Dictionary<(int,int,int),string> orderApiMetadata=new();
    readonly Dictionary<(int,int,int),string> orderHeldMetadata=new();
    DateTimeOffset chartPositionsAt,chartOrdersAt;
    bool fullReportsPending,reportIncludesExecutions,chartExecutionSnapshotRequested,brokerSnapshotDirty;
    readonly HashSet<(int Client,int Order,int Perm,string Status)> seenTerminalRefresh=new();
    internal static bool BrokerRefreshDue(TimeSpan age,bool dirty,bool force)=>force||age>=TimeSpan.FromSeconds(15)||dirty&&age>=TimeSpan.FromMilliseconds(250);
    static (int,int,int) OrderKey(int client,int id,int perm)=>id==0?(client,id,perm):(client,id,0);
    public string ChartBrokerOrderStatus=>!ApiConnected?"":workspaceReportsActive&&(!positionsDone||!ordersDone)?(DateTimeOffset.UtcNow-workspaceReportStart>TimeSpan.FromSeconds(30)?" | Orders: IBKR response delayed (last snapshot)":" | Orders: refreshing IBKR"):chartOrdersAt==default?" | Orders: waiting for IBKR":" | Orders: IBKR "+CachedChartMath.UKTime(chartOrdersAt).ToString("HH:mm:ss")+" UK";
    bool ReadOnlyBrokerSnapshotBlocked=>ActualCloseBusy||exitRestore!=null||exitPairRebuild!=null||exitPairSubmission!=null;
    public void RefreshChartBrokerOrders(bool force=false){
        if(!ApiConnected||HistoricalMode||ReadOnlyBrokerSnapshotBlocked)return;
        // Read-only snapshots can reconcile ordinary pending requests; do not freeze the chart while waiting.
        if(!BrokerRefreshDue(DateTimeOffset.UtcNow-workspaceReportStart,brokerSnapshotDirty,force))return;
        RequestWorkspaceReports(false,false,!chartExecutionSnapshotRequested||HasPendingIndependentEntry);
    }
    readonly Dictionary<string,WorkspaceExecution> workspaceExecutions=new(StringComparer.Ordinal);
    readonly Dictionary<string,(double? Fee,double? Realized,string? Currency)> pendingCommissions=new();
    bool workspaceReportsActive,workspaceJournalLoaded,workspaceReportsVisible;
    bool positionsDone,ordersDone,executionsDone;
    DateTimeOffset workspaceReportStart,workspaceReportCompleted;
    public int WorkspaceReportRevision{get;private set;}
    public string WorkspaceReportStatus=>!ApiConnected?"Disconnected — last received rows, not current":
        !workspaceReportsActive?"Reports not requested":
        positionsDone&&ordersDone&&executionsDone?"Broker snapshots completed "+CachedChartMath.UKTime(workspaceReportCompleted).ToString("HH:mm:ss")+" UK":
        DateTimeOffset.UtcNow-workspaceReportStart>TimeSpan.FromSeconds(30)?"Some broker responses missing — refresh after reconnect":"Waiting for broker callbacks";
    public WorkspacePosition[] WorkspacePositions=>workspacePositions.Values.Where(x=>x.Quantity!=0).ToArray();
    public WorkspaceOrder[] WorkspaceOrders=>workspaceOrders.Values.ToArray();
    public WorkspaceExecution[] WorkspaceExecutions=>workspaceExecutions.Values.Where(x=>WorkspaceAccounts.Split(',',StringSplitOptions.RemoveEmptyEntries|StringSplitOptions.TrimEntries).Contains(x.Account,StringComparer.Ordinal)).OrderByDescending(x=>x.Received).ToArray();

    public WorkspaceContract[] WorkspaceContracts()=>manualChartContracts.Values.Concat(results.Values.SelectMany(x=>x).Select(x=>new WorkspaceContract(x.ConId,x.Symbol,x.Contract)))
       .GroupBy(x=>x.ConId).Select(g=>g.First()).GroupBy(x=>x.Symbol,StringComparer.OrdinalIgnoreCase)
       .Where(g=>g.Count()==1).Select(g=>g.First()).OrderBy(x=>x.Symbol)
       .ToArray();
    public CachedChartSnapshot ReadWorkspaceChart(WorkspaceContract contract,DateTimeOffset cutoff)
       =>new(cutoff,candles.Get(contract.ConId,false).Values.Where(b=>MarketMath.Completed(b.At,1,cutoff)).ToArray(),
        candles.Get(contract.ConId,true).Values.Where(b=>b.At.UtcDateTime.Date<MarketMath.ET(cutoff).Date).ToArray());

    public void BeginWorkspaceQuote(int slot,WorkspaceContract contract)
    {
        if(WorkspaceFeed(slot)?.Contract.ConId==contract.ConId)return;
        StopWorkspaceQuote(slot);
        if(!ApiConnected||HistoricalMode)return;
        if(workspaceFeeds.TryGetValue(contract.ConId,out var existing)){
            existing.Owners.Add(slot);workspaceOwners[slot]=contract.ConId;log.Write("INFO",$"MainChart {slot} shares L1 {contract.Symbol}");return;
        }
        var feed=new WorkspaceChartFeed(contract,++workspaceFeedGeneration);feed.Owners.Add(slot);
        workspaceFeeds[contract.ConId]=feed;workspaceOwners[slot]=contract.ConId;feed.QuoteId=Id();
        try{ib.Quote(feed.QuoteId,contract.Contract);feed.QuoteStatus="Waiting for IBKR Level 1";log.Write("INFO",$"MainChart {slot} L1 subscription {contract.Symbol}");}
        catch(Exception ex){feed.QuoteId=0;feed.QuoteStatus=ex.GetBaseException().Message;log.Write("WARN","MainChart L1: "+feed.QuoteStatus);}
    }
    public void InvalidateWorkspaceQuote(){foreach(var feed in workspaceFeeds.Values){feed.Quote=WorkspaceQuote.Empty;feed.QuoteStatus="L1 unavailable / stale";}}
    public void StopWorkspaceQuote(int slot)
    {
        if(!workspaceOwners.Remove(slot,out int cid)||!workspaceFeeds.TryGetValue(cid,out var feed))return;
        feed.Owners.Remove(slot);if(feed.Owners.Count>0)return;
        workspaceFeeds.Remove(cid);
        StopWorkspaceTrades(feed);int id=feed.QuoteId;feed.QuoteId=0;
        if(id>0){ExpectCancel(id);try{ib.CancelQuote(id);}catch(Exception ex){log.Write("WARN","MainChart cancel L1: "+ex.GetBaseException().Message);}}
        log.Write("INFO",$"MainChart {slot} detached {feed.Contract.Symbol}");
    }
    void StopAllWorkspaceQuotes(){foreach(int slot in workspaceOwners.Keys.ToArray())StopWorkspaceQuote(slot);}
    string JournalPath=>Path.Combine(path,"MainChartExecutions.json");
    void LoadWorkspaceJournal()
    {
        if(workspaceJournalLoaded)return;workspaceJournalLoaded=true;
        try{if(File.Exists(JournalPath))foreach(var row in JsonSerializer.Deserialize<WorkspaceExecution[]>(File.ReadAllText(JournalPath))??[])workspaceExecutions[row.Account+"|"+row.ExecId]=row;}
        catch(Exception ex){log.Write("WARN","MainChart execution history could not be read: "+ex.Message);}
    }
    void SaveWorkspaceJournal()
    {
        try{File.WriteAllText(JournalPath+".tmp",JsonSerializer.Serialize(workspaceExecutions.Values.ToArray()));File.Move(JournalPath+".tmp",JournalPath,true);}
        catch(Exception ex){log.Write("WARN","MainChart execution history write failed: "+ex.Message);}
    }
    public void RequestWorkspaceReports()=>RequestWorkspaceReports(true,false);
    void RequestWorkspaceReports(bool show,bool closeCheck,bool includeExecutions=true)
    {
        if(!ApiConnected||HistoricalMode)return;
        // Never issue overlapping unnumbered open-order/position snapshots.
        workspaceReportsVisible|=show;
        if(ReadOnlyBrokerSnapshotBlocked&&!closeCheck)return;
        if(workspaceReportsActive&&(!positionsDone||!ordersDone||!executionsDone)){
            if(show&&includeExecutions&&!reportIncludesExecutions)fullReportsPending=true;
            return;
        }
        if(includeExecutions){LoadWorkspaceJournal();chartExecutionSnapshotRequested=true;}
        if(workspaceReportsActive)try{ib.StopPositions();}catch{}
        workspaceReportsActive=true;positionsDone=ordersDone=false;executionsDone=!includeExecutions;reportIncludesExecutions=includeExecutions;
        workspaceReportStart=DateTimeOffset.UtcNow;brokerSnapshotDirty=false;
        workspacePositions.Clear();workspaceOrders.Clear();recoveredOrderObjects.Clear();workspaceExecRequest=includeExecutions?Id():0;WorkspaceReportRevision++;
        try{ib.ReadPositions();ib.ReadOrders();if(includeExecutions)ib.ReadExecutions(workspaceExecRequest);}
        catch(Exception ex){log.Write("WARN","MainChart account reports: "+ex.GetBaseException().Message);}
    }
    public void StopWorkspaceReports()
    {
        workspaceReportsVisible=false;fullReportsPending=false;
        FinishWorkspaceReport();
    }
    void FinishWorkspaceReport(){
        if(!workspaceReportsActive||!positionsDone||!ordersDone||!executionsDone)return;
        workspaceReportCompleted=DateTimeOffset.UtcNow;
        ReconcileUncertainRecoveredCloses();
        if(!workspaceReportsVisible){try{ib.StopPositions();}catch{}workspaceReportsActive=false;}
        else if(fullReportsPending&&!ReadOnlyBrokerSnapshotBlocked){fullReportsPending=false;RequestWorkspaceReports(true,false);}
    }
    static object? Property(object? obj,string name)=>obj?.GetType().GetProperty(name)?.GetValue(obj);
    static string Str(object? obj,string name)=>Convert.ToString(Property(obj,name),CultureInfo.InvariantCulture)??"";
    internal static double? BrokerNumber(object? value)
    {
        if(value==null)return null;
        if(!double.TryParse(Convert.ToString(value,CultureInfo.InvariantCulture),NumberStyles.Any,CultureInfo.InvariantCulture,out var n)||!double.IsFinite(n)||Math.Abs(n)>=1e100)return null;
        return n;
    }
    static double? Num(object? obj,string name)=>BrokerNumber(Property(obj,name));
    static int Int(object? obj,string name)=>(int)(Num(obj,name)??0);
    internal static string OrderApiDetails(object order){
        string Field(string name){var value=Str(order,name);return string.IsNullOrEmpty(value)?"—":value;}
        return $"PermId={Field("PermId")} | Transmit={Field("Transmit")} | ParentId={Field("ParentId")} | OcaGroup={Field("OcaGroup")} | OcaType={Field("OcaType")} | TIF={Field("Tif")} | OutsideRth={Field("OutsideRth")} | IncludeEarly={Field("IncludeEarly")} | IncludeOvernight={Field("IncludeOvernight")} | Ref={Field("OrderRef")}";
    }
    bool HandleWorkspaceEvent(string name,object?[] a)
    {
        if(name=="tickByTickAllLast"&&a.Length>=5&&FeedForRequest(workspaceFeeds.Values,Convert.ToInt32(a[0]),true) is {} tradeFeed){
            var now=DateTimeOffset.UtcNow;long at=Convert.ToInt64(a[2]);
            if(!ApiConnected||HistoricalMode||tradeFeed.Quote.DataType!=1||at<now.ToUnixTimeSeconds()-30||at>now.ToUnixTimeSeconds()+5)return true;
            if(BrokerNumber(a[3]) is not { } price||price<=0||BrokerNumber(a[4]) is not { } size||size<=0)return true;
            long minute=at/60*60;int side=WorkspaceLiveMinute.Side(tradeFeed.Quote,now,price);
            tradeFeed.Prints.Enqueue(new(++tradeFeed.Sequence,at,price,size,side));
            while(tradeFeed.Prints.Count>WorkspaceTradePrintLimit)tradeFeed.Prints.Dequeue();
            tradeFeed.Minutes[minute]=tradeFeed.Minutes.TryGetValue(minute,out var old)?old.Add(at,price,size,side):WorkspaceLiveMinute.First(at,price,size,side);
            while(tradeFeed.Minutes.Count>1500)tradeFeed.Minutes.Remove(tradeFeed.Minutes.Keys.First());
            tradeFeed.TradeStatus="Live trade ticks";tradeFeed.LiveRevision++;return true;
        }
        if(name=="managedAccounts"){WorkspaceAccounts=Convert.ToString(a[0])??"";WorkspaceReportRevision++;return false;}
        if(a.Length>=2&&name is ("marketDataType" or "tickPrice" or "tickSize")&&FeedForRequest(workspaceFeeds.Values,Convert.ToInt32(a[0]),false) is {} quoteFeed){
            var q=quoteFeed.Quote;int field=Convert.ToInt32(a[1]);var now=DateTimeOffset.UtcNow;
            if(name=="marketDataType"){quoteFeed.Quote=q with{DataType=field};quoteFeed.QuoteStatus="IBKR L1 type "+field;return true;}
            if(a.Length<3)return true;
            double? n=BrokerNumber(a[2]);
            if(name=="tickPrice"){
                double? price=n is >0?n:null;
                quoteFeed.Quote=field switch{1 or 66=>q with{Bid=price,BidAt=now,BidSize=q.Bid==price?q.BidSize:null},2 or 67=>q with{Ask=price,AskAt=now,AskSize=q.Ask==price?q.AskSize:null},4 or 68=>q with{Last=price,LastAt=now},_=>q};
            }else{
                double? size=n is >=0?n:null;
                quoteFeed.Quote=field switch{0 or 69=>q with{BidSize=size},3 or 70=>q with{AskSize=size},_=>q};
            }
            return true;
        }
        if(!workspaceReportsActive&&name is not ("openOrder" or "orderStatus")&&!(workspaceJournalLoaded&&name is ("execDetails" or "commissionReport" or "commissionAndFeesReport"))&&!(HasPendingIndependentEntry&&name=="execDetails"))return false;
        switch(name){
            case "position":
                if(a.Length<4)return true;
                var account=Convert.ToString(a[0])??"";var c=a[1];int cid=Int(c,"ConId");
                if(cid>0&&BrokerNumber(a[2]) is { } qty){
                    if(c!=null)reportPositionContracts[cid]=c;
                    var p=new WorkspacePosition(account,cid,Str(c,"Symbol"),Str(c,"Currency"),qty,BrokerNumber(a[3])??0);
                    workspacePositions[(account,cid)]=p;
                    if(positionsDone){chartBrokerPositions[(account,cid)]=p;chartPositionsAt=DateTimeOffset.UtcNow;CheckGrossPosition(account,cid,qty);}
                }
                WorkspaceReportRevision++;return true;
            case "positionEnd":foreach(var keyForBasis in grossBasis.Keys.ToArray())CheckGrossPosition(keyForBasis.Item1,keyForBasis.Item2,workspacePositions.TryGetValue(keyForBasis,out var basisPosition)?basisPosition.Quantity:0);chartBrokerPositions.Clear();foreach(var p in workspacePositions)chartBrokerPositions[p.Key]=p.Value;chartPositionsAt=DateTimeOffset.UtcNow;positionsDone=true;FinishWorkspaceReport();WorkspaceReportRevision++;return true;
            case "openOrder":
                if(a.Length<4)return true;
                var contract=a[1];var order=a[2];int id=Convert.ToInt32(a[0]),client=Int(order,"ClientId");
                int perm=Int(order,"PermId");var orderKey=OrderKey(client,id,perm);
                var observed=new WorkspaceOrder(Str(order,"Account"),client,id,perm,Int(contract,"ConId"),Str(contract,"Symbol"),Str(order,"Action"),Str(order,"OrderType"),Num(order,"TotalQuantity")??0,Num(order,"LmtPrice"),Num(order,"AuxPrice"),Str(a[3],"Status"));
                // Unbound manual orders share order ID 0; permanent ID distinguishes them.
                if(id==0&&perm<=0)return true;
                workspaceOrders[orderKey]=observed;
                recoveredOrderObjects[orderKey]=(contract,order);ConfirmRecoveredEdit(observed);ObserveIndependent(observed);ObserveExitPairOpenOrder(observed,order);
                if(PaperAccount==observed.Account){
                    string details=OrderApiDetails(order);
                    if(!orderApiMetadata.TryGetValue(orderKey,out var oldDetails)||oldDetails!=details){
                        orderApiMetadata[orderKey]=details;AuditBrokerOrder(observed,"IBKR OPEN ORDER DETAILS",details);
                    }
                    if(orderHeldMetadata.TryGetValue(orderKey,out var heldDetails)&&!chartBrokerOrders.ContainsKey(orderKey))
                        AuditBrokerOrder(observed,"IBKR STATUS DETAILS",heldDetails);
                }
                if(PaperAccount==observed.Account&&!IsLocallyTrackedOrder(observed)&&(!chartBrokerOrders.TryGetValue(orderKey,out var previousOrder)||previousOrder!=observed)){
                    // Repeated snapshot echoes are suppressed by the last broker-visible copy.
                    AuditBrokerOrder(observed,"IBKR "+observed.Status);
                }
                if(ordersDone||!workspaceReportsActive){chartBrokerOrders[orderKey]=observed;chartRecoveredOrderObjects[orderKey]=(contract,order);}
                WorkspaceReportRevision++;return true;
            case "openOrderEnd":chartBrokerOrders.Clear();foreach(var o in workspaceOrders)chartBrokerOrders[o.Key]=o.Value;chartRecoveredOrderObjects.Clear();foreach(var o in recoveredOrderObjects)chartRecoveredOrderObjects[o.Key]=o.Value;chartOrdersAt=DateTimeOffset.UtcNow;ordersDone=true;FinishWorkspaceReport();WorkspaceReportRevision++;return true;
            case "orderStatus":
                if(a.Length>=9){
                    int oid=Convert.ToInt32(a[0]),clientId=Convert.ToInt32(a[8]);
                    var statusKey=OrderKey(clientId,oid,Convert.ToInt32(a[5]));
                    string status=Convert.ToString(a[1])??"";ObserveIndependentStatus(oid,clientId,status);
                    double filled=BrokerNumber(a[2])??0;
                    double oldFilled=brokerFilled.GetValueOrDefault(statusKey);
                    string held=Convert.ToString(a.Length>9?a[9]:null,CultureInfo.InvariantCulture)??"";
                    string statusDetails=$"PermId={Convert.ToInt32(a[5])} | ParentId={Convert.ToInt32(a[6])} | WhyHeld={(string.IsNullOrEmpty(held)?"—":held)} | Status={status} | Filled={filled} | Remaining={BrokerNumber(a[3])}";
                    if(!orderHeldMetadata.TryGetValue(statusKey,out var previousDetails)||previousDetails!=statusDetails){
                        orderHeldMetadata[statusKey]=statusDetails;
                        var metaOrder=chartBrokerOrders.GetValueOrDefault(statusKey)??workspaceOrders.GetValueOrDefault(statusKey);
                        if(metaOrder!=null&&metaOrder.Account==PaperAccount)AuditBrokerOrder(metaOrder,"IBKR STATUS DETAILS",statusDetails);
                    }
                    brokerFilled[statusKey]=Math.Max(oldFilled,filled);
                    ObserveExitPairCancellation(oid,clientId,Convert.ToInt32(a[5]),status,BrokerNumber(a[2]));ObserveExitPairStatus(oid,clientId,Convert.ToInt32(a[5]),status);ObserveClosePairTerminal(oid,clientId,Convert.ToInt32(a[5]),status,BrokerNumber(a[2]));
                    if(clientId==config.Int("Connection","ClientId")&&(filled>oldFilled||IsTerminal(status)&&seenTerminalRefresh.Add((statusKey.Item1,statusKey.Item2,statusKey.Item3,status))))brokerSnapshotDirty=true;
                    if(chartBrokerOrders.TryGetValue(statusKey,out var prior)&&prior.Account==PaperAccount&&!IsLocallyTrackedOrder(prior)&&(prior.Status!=status||filled>oldFilled))
                        AuditBrokerOrder(prior,"IBKR "+status,executed:BrokerNumber(a[4]) is >0?BrokerNumber(a[4]):null,quantity:filled);
                    if(workspaceOrders.TryGetValue(statusKey,out var o)){workspaceOrders[statusKey]=o with{Status=status};WorkspaceReportRevision++;}
                    if(chartBrokerOrders.TryGetValue(statusKey,out var co))chartBrokerOrders[statusKey]=co with{Status=status};
                    // Confirm only against the exact broker order's echoed price, not the request itself.
                    var verifiedOrder=workspaceOrders.GetValueOrDefault(statusKey)??chartBrokerOrders.GetValueOrDefault(statusKey);
                    if(verifiedOrder!=null)ConfirmRecoveredEdit(verifiedOrder);
                }return true;
            case "execDetails":
                if(a.Length<3)return true;
                LoadWorkspaceJournal();
                var ec=a[1];var x=a[2];var acct=Str(x,"AcctNumber");var exec=Str(x,"ExecId");
                if(acct.Length==0||exec.Length==0)return true;
                string key=acct+"|"+exec;
                if(!workspaceExecutions.ContainsKey(key)){if(acct==TradingAccount)brokerSnapshotDirty=true;ObserveExitPairExecution(acct,Int(ec,"ConId"));}
                var row=new WorkspaceExecution(acct,exec,Int(ec,"ConId"),Str(ec,"Symbol"),Str(x,"Side"),Num(x,"Shares")??0,Num(x,"Price")??0,Str(ec,"Currency"),Str(x,"Time"),DateTimeOffset.UtcNow);
                if(workspaceExecutions.TryGetValue(key,out var existing))row=row with{Received=existing.Received,Commission=existing.Commission,Realized=existing.Realized,CommissionCurrency=existing.CommissionCurrency};
                if(pendingCommissions.TryGetValue(exec,out var fee))row=row with{Commission=fee.Fee,Realized=fee.Realized,CommissionCurrency=fee.Currency};
                ObserveGrossExecution(row);if(!AuditIndependentExecution(row,x))AuditExecution(row,x);workspaceExecutions[key]=row;SaveWorkspaceJournal();WorkspaceReportRevision++;return true;
            case "execDetailsEnd":
                if(workspaceExecRequest>0&&a.Length>0&&Convert.ToInt32(a[0])==workspaceExecRequest){executionsDone=true;FinishWorkspaceReport();WorkspaceReportRevision++;}return true;
            case "commissionReport":
            case "commissionAndFeesReport":
                if(a.Length==0)return true;
                var report=a[0];string eid=Str(report,"ExecId");
                if(eid.Length==0)return true;
                var commission=Num(report,"CommissionAndFees")??Num(report,"Commission");var pnl=Num(report,"RealizedPNL");var curr=Str(report,"Currency");
                pendingCommissions[eid]=(commission,pnl,curr);
                foreach(var pair in workspaceExecutions.Where(z=>z.Value.ExecId==eid).ToArray())workspaceExecutions[pair.Key]=pair.Value with{Commission=commission,Realized=pnl,CommissionCurrency=curr};
                SaveWorkspaceJournal();WorkspaceReportRevision++;return true;
            default:return false;
        }
    }
}
