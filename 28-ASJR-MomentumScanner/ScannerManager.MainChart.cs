using System.Globalization;
using System.Text.Json;
namespace ASJR.Scanner;

internal sealed partial class ScannerManager
{
    int workspaceQuoteId,workspaceConId,workspaceExecRequest;
    WorkspaceQuote workspaceQuote=WorkspaceQuote.Empty;
    string workspaceQuoteStatus="Not subscribed";
    public string WorkspaceQuoteStatus=>workspaceQuoteStatus;
    public int WorkspaceQuoteConId=>ApiConnected?workspaceConId:0;
    public WorkspaceQuote ChartQuote=>ApiConnected?workspaceQuote:WorkspaceQuote.Empty;
    public string WorkspaceAccounts{get;private set;}="";
    public string WorkspaceEnvironment=>config.Int("Connection","Port") switch{4001=>"LIVE port",4002=>"PAPER port",_=>"Custom port"};
    readonly Dictionary<(string,int),WorkspacePosition> workspacePositions=new();
    readonly Dictionary<(int,int),WorkspaceOrder> workspaceOrders=new();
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

    public void BeginWorkspaceQuote(WorkspaceContract contract)
    {
        StopWorkspaceQuote();
        if(!ApiConnected||HistoricalMode){workspaceQuoteStatus="Live L1 disabled in backdate/disconnected mode";return;}
        workspaceConId=contract.ConId;workspaceQuoteId=Id();
        try{ib.Quote(workspaceQuoteId,contract.Contract);workspaceQuoteStatus="Waiting for IBKR Level 1";log.Write("INFO","MainChart L1 subscription "+contract.Symbol);}
        catch(Exception ex){workspaceQuoteId=0;workspaceQuoteStatus=ex.GetBaseException().Message;log.Write("WARN","MainChart L1: "+workspaceQuoteStatus);}
    }
    public void InvalidateWorkspaceQuote(){workspaceQuote=WorkspaceQuote.Empty;workspaceQuoteStatus="L1 unavailable / stale";}
    public void StopWorkspaceQuote()
    {
        int id=workspaceQuoteId;workspaceQuoteId=workspaceConId=0;InvalidateWorkspaceQuote();
        if(id>0){ExpectCancel(id);try{ib.CancelQuote(id);}catch(Exception ex){log.Write("WARN","MainChart cancel L1: "+ex.GetBaseException().Message);}}
    }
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
    public void RequestWorkspaceReports()
    {
        if(!ApiConnected||HistoricalMode)return;
        // Never issue overlapping unnumbered open-order/position snapshots.
        workspaceReportsVisible=true;
        if(workspaceReportsActive&&(!positionsDone||!ordersDone||!executionsDone))return;
        LoadWorkspaceJournal();
        if(workspaceReportsActive)try{ib.StopPositions();}catch{}
        workspaceReportsActive=true;positionsDone=ordersDone=executionsDone=false;
        workspaceReportStart=DateTimeOffset.UtcNow;
        workspacePositions.Clear();workspaceOrders.Clear();workspaceExecRequest=Id();WorkspaceReportRevision++;
        try{ib.ReadPositions();ib.ReadOrders();ib.ReadExecutions(workspaceExecRequest);}
        catch(Exception ex){log.Write("WARN","MainChart account reports: "+ex.GetBaseException().Message);}
    }
    public void StopWorkspaceReports()
    {
        workspaceReportsVisible=false;
        FinishWorkspaceReport();
    }
    void FinishWorkspaceReport(){
        if(!workspaceReportsActive||!positionsDone||!ordersDone||!executionsDone)return;
        workspaceReportCompleted=DateTimeOffset.UtcNow;
        if(!workspaceReportsVisible){try{ib.StopPositions();}catch{}workspaceReportsActive=false;}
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
    bool HandleWorkspaceEvent(string name,object?[] a)
    {
        if(name=="managedAccounts"){WorkspaceAccounts=Convert.ToString(a[0])??"";WorkspaceReportRevision++;return false;}
        if(workspaceQuoteId>0&&a.Length>=2&&name is ("marketDataType" or "tickPrice" or "tickSize")&&Convert.ToInt32(a[0])==workspaceQuoteId){
            var q=workspaceQuote;int field=Convert.ToInt32(a[1]);var now=DateTimeOffset.UtcNow;
            if(name=="marketDataType"){workspaceQuote=q with{DataType=field};workspaceQuoteStatus="IBKR L1 type "+field;return true;}
            if(a.Length<3)return true;
            double? n=BrokerNumber(a[2]);
            if(name=="tickPrice"){
                double? price=n is >0?n:null;
                workspaceQuote=field switch{1 or 66=>q with{Bid=price,BidAt=now,BidSize=q.Bid==price?q.BidSize:null},2 or 67=>q with{Ask=price,AskAt=now,AskSize=q.Ask==price?q.AskSize:null},4 or 68=>q with{Last=price,LastAt=now},_=>q};
            }else{
                double? size=n is >=0?n:null;
                workspaceQuote=field switch{0 or 69=>q with{BidSize=size},3 or 70=>q with{AskSize=size},_=>q};
            }
            return true;
        }
        if(!workspaceReportsActive&&!(workspaceJournalLoaded&&name is ("execDetails" or "commissionReport" or "commissionAndFeesReport")))return false;
        switch(name){
            case "position":
                if(a.Length<4)return true;
                var account=Convert.ToString(a[0])??"";var c=a[1];int cid=Int(c,"ConId");
                if(cid>0&&BrokerNumber(a[2]) is { } qty)workspacePositions[(account,cid)]=new(account,cid,Str(c,"Symbol"),Str(c,"Currency"),qty,BrokerNumber(a[3])??0);
                WorkspaceReportRevision++;return true;
            case "positionEnd":positionsDone=true;FinishWorkspaceReport();WorkspaceReportRevision++;return true;
            case "openOrder":
                if(a.Length<4)return true;
                var contract=a[1];var order=a[2];int id=Convert.ToInt32(a[0]),client=Int(order,"ClientId");
                workspaceOrders[(client,id)]=new(Str(order,"Account"),client,id,Int(order,"PermId"),Int(contract,"ConId"),Str(contract,"Symbol"),Str(order,"Action"),Str(order,"OrderType"),Num(order,"TotalQuantity")??0,Num(order,"LmtPrice"),Num(order,"AuxPrice"),Str(a[3],"Status"));
                WorkspaceReportRevision++;return true;
            case "openOrderEnd":ordersDone=true;FinishWorkspaceReport();WorkspaceReportRevision++;return true;
            case "orderStatus":
                if(a.Length>=9){
                    int oid=Convert.ToInt32(a[0]),clientId=Convert.ToInt32(a[8]);
                    if(workspaceOrders.TryGetValue((clientId,oid),out var o)){workspaceOrders[(clientId,oid)]=o with{Status=Convert.ToString(a[1])??""};WorkspaceReportRevision++;}
                }return true;
            case "execDetails":
                if(a.Length<3)return true;
                var ec=a[1];var x=a[2];var acct=Str(x,"AcctNumber");var exec=Str(x,"ExecId");
                if(acct.Length==0||exec.Length==0)return true;
                string key=acct+"|"+exec;
                var row=new WorkspaceExecution(acct,exec,Int(ec,"ConId"),Str(ec,"Symbol"),Str(x,"Side"),Num(x,"Shares")??0,Num(x,"Price")??0,Str(ec,"Currency"),Str(x,"Time"),DateTimeOffset.UtcNow);
                if(workspaceExecutions.TryGetValue(key,out var existing))row=row with{Received=existing.Received,Commission=existing.Commission,Realized=existing.Realized,CommissionCurrency=existing.CommissionCurrency};
                if(pendingCommissions.TryGetValue(exec,out var fee))row=row with{Commission=fee.Fee,Realized=fee.Realized,CommissionCurrency=fee.Currency};
                workspaceExecutions[key]=row;SaveWorkspaceJournal();WorkspaceReportRevision++;return true;
            case "execDetailsEnd":
                if(a.Length>0&&Convert.ToInt32(a[0])==workspaceExecRequest){executionsDone=true;FinishWorkspaceReport();WorkspaceReportRevision++;}return true;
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
