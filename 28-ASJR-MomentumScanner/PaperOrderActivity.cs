using System.Globalization;
using System.Text.Json;
namespace ASJR.Scanner;

// Audit events, not execution commands or durable order ownership.
internal sealed record PaperActivity(DateTimeOffset Received,string Account,string Symbol,int OrderId,string Leg,string Event,
    double? Requested=null,string? RequestKind=null,double? Executed=null,double? Quantity=null,string? BrokerTime=null,
    string? ExecutionId=null,string? Detail=null)
{
    static string F(double n)=>n.ToString("0.####",CultureInfo.InvariantCulture);
    public string Display(){
        string s=$"{CachedChartMath.UKTime(Received):dd MMM HH:mm:ss} UK | {Symbol} {Leg}"+(OrderId>0?$" #{OrderId}":"")+"\n"+Event;
        if(Requested.HasValue)s+=" | "+(RequestKind??"Req")+" "+F(Requested.Value);
        else if(Executed.HasValue)s+=" | Req N/A";
        if(Executed.HasValue)s+=" | "+(ExecutionId!=null?"Fill":"Avg fill")+" "+F(Executed.Value);
        if(Quantity.HasValue)s+=" | Qty "+F(Quantity.Value);
        if(!string.IsNullOrWhiteSpace(BrokerTime))s+="\nIBKR time: "+BrokerTime;
        if(!string.IsNullOrWhiteSpace(Detail))s+="\n"+Detail;
        return s;
    }
}
internal sealed partial class ScannerManager{
    readonly List<PaperActivity> paperActivity=[];
    readonly HashSet<string> activityExecIds=new(StringComparer.Ordinal);
    bool activityLoaded;
    string PaperActivityPath=>Path.Combine(path,"MainChartOrderActivity.jsonl");
    public int PaperActivityRevision{get;private set;}
    void LoadPaperActivity(){
        if(activityLoaded)return;activityLoaded=true;
        try{
            if(File.Exists(PaperActivityPath))foreach(string line in File.ReadLines(PaperActivityPath)){
                try{if(JsonSerializer.Deserialize<PaperActivity>(line) is { } item){paperActivity.Add(item);if(item.ExecutionId is {Length:>0} eid)activityExecIds.Add(item.Account+"|"+eid);}}catch(JsonException){}
            }
        }catch(Exception ex){log.Write("WARN","Paper activity history read: "+ex.Message);}
        PaperActivityRevision++;
    }
    void AddPaperActivity(PaperActivity item){
        LoadPaperActivity();
        if(item.ExecutionId is {Length:>0} exec&&!activityExecIds.Add(item.Account+"|"+exec))return;
        paperActivity.Add(item);PaperActivityRevision++;
        try{File.AppendAllText(PaperActivityPath,JsonSerializer.Serialize(item)+Environment.NewLine);}
        catch(Exception ex){log.Write("WARN","Paper activity history write: "+ex.Message);}
        log.Write("INFO","PAPER ACTIVITY | "+item.Display().Replace("\n"," | "));
    }
    public PaperActivity[] PaperActivityRows(){
        LoadPaperActivity();
        if(PaperAccount is not { } account)return [];
        // Import already observed executions from the old journal without inventing a request price.
        LoadWorkspaceJournal();
        foreach(var x in workspaceExecutions.Values.Where(x=>x.Account==account).ToArray()){
            if(activityExecIds.Contains(x.Account+"|"+x.ExecId))continue;
            AddPaperActivity(new(x.Received,x.Account,x.Symbol,0,x.Side,"IBKR execution (previously observed)",Executed:x.Price,Quantity:x.Quantity,BrokerTime:x.BrokerTime,ExecutionId:x.ExecId,Detail:"Request price not recorded by earlier build."));
        }
        return paperActivity.Where(x=>x.Account==account).TakeLast(250).ToArray();
    }
    static string LegName(int leg)=>leg switch{0=>"Entry",1=>"TP",2=>"SL",_=>"Bracket"};
    static string RequestKind(ChartOrderDraft d,int leg)=>leg==0&&d.Market?"MKT ref":leg==2?"Stop req":"Limit req";
    void Audit(PaperBracket p,int leg,string ev,string? detail=null,double? requested=null,double? executed=null,double? qty=null){
        AddPaperActivity(new(DateTimeOffset.UtcNow,p.Account,p.Contract.Symbol,leg>=0?p.First+leg:p.First,LegName(leg),ev,
            requested??(leg>=0?Price(p.Draft,leg):null),leg>=0?RequestKind(p.Draft,leg):null,executed,qty,Detail:detail));
    }
    void AuditExecution(WorkspaceExecution x,object? execution){
        if(PaperAccount!=x.Account||x.Price<=0||x.Quantity<=0)return;
        int oid=Int(execution,"OrderId"),client=Int(execution,"ClientId");
        if(closeOrders.TryGetValue(oid,out var close)&&close.Id==oid&&close.Bracket.Account==x.Account&&close.Bracket.Contract.ConId==x.ConId&&client==config.Int("Connection","ClientId")){
            AddPaperActivity(new(x.Received,x.Account,x.Symbol,oid,"Close","IBKR EXECUTION "+x.Side,close.Reference,"MKT ref",x.Price,x.Quantity,x.BrokerTime,x.ExecId));
        }else if(FindPaper(oid) is { } p&&p.Account==x.Account&&p.Contract.ConId==x.ConId&&client==config.Int("Connection","ClientId")&&oid>=p.First&&oid<=p.First+2){
            int leg=oid-p.First;
            if(Num(execution,"CumQty") is double cum&&cum>=p.Filled[leg]&&cum<=p.Draft.Quantity&&Num(execution,"AvgPrice") is double average&&average>0){p.Filled[leg]=cum;p.AvgFill[leg]=average;}
            AddPaperActivity(new(x.Received,x.Account,x.Symbol,oid,LegName(leg),"IBKR EXECUTION "+x.Side,Price(p.Draft,leg),RequestKind(p.Draft,leg),x.Price,x.Quantity,x.BrokerTime,x.ExecId,p.EditLeg==leg?"Last acknowledged request; modification pending.":null));
        }else{
            AddPaperActivity(new(x.Received,x.Account,x.Symbol,oid,x.Side,"IBKR EXECUTION",Executed:x.Price,Quantity:x.Quantity,BrokerTime:x.BrokerTime,ExecutionId:x.ExecId,Detail:"No matching in-memory request; request price unknown."));
        }
    }
}
