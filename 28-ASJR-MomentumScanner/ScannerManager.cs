using System.Globalization;
namespace ASJR.Scanner;
internal sealed class ScannerManager : IDisposable
{
    readonly Ini config;readonly string path;readonly IBConnection ib;
    readonly Dictionary<int,(string Group,string Code)> scans=new();
    readonly Dictionary<int,List<(int Rank,int ConId,object Contract,string Symbol)>> pending=new(),results=new();
    readonly Dictionary<int,Stock> stocks=new();
    readonly Dictionary<int,Stock> quoteIds=new(),historyIds=new();
    readonly Dictionary<string,int[]> members=new();
    int requestId=1000; int Id()=>++requestId;
    DateTimeOffset nextRequest=DateTimeOffset.MinValue;
    public string Status{get;private set;}="Connecting to IB Gateway…";
    public string LastError{get;private set;}="";
    public ScannerManager(Ini c,string basePath){config=c;path=basePath;ib=new(c,basePath);}
    public void Pump()
    {
        try {
            for(int i=0;i<3000 && ib.TryRead(out var evt);i++) Handle(evt.Name,evt.Args);
            if(ib.Ready && DateTimeOffset.UtcNow>=nextRequest) {
                var stock=stocks.Values.FirstOrDefault(s=>s.HistoryId==0);
                if(stock!=null) {
                    if(stock.QuoteId==0){stock.QuoteId=Id();quoteIds[stock.QuoteId]=stock;ib.Quote(stock.QuoteId,stock.Contract);}
                    stock.HistoryId=Id();historyIds[stock.HistoryId]=stock;ib.History(stock.HistoryId,stock.Contract,config);
                    nextRequest=DateTimeOffset.UtcNow.AddMilliseconds(config.Int("General","RequestIntervalMs",1500));
                }
            }
        }catch(Exception e){LastError=e.GetBaseException().Message;}
    }
    void Handle(string name,object?[] a)
    {
        try{
            switch(name) {
                case "nextValidId":
                    if(ib.Ready)break;
                    ib.MarkReady(config.Int("Connection","MarketDataType",1));Status="IBKR connected • waiting for scans";
                    foreach(var g in Ini.Groups.Where(g=>config.Bool(g,"Enabled")))
                        foreach(var code in config.Codes(g)){
                            var id=Id();scans[id]=(g,code);pending[id]=new();try{ib.Scan(id,g,code,config);}catch(Exception e){LastError=code+": "+e.GetBaseException().Message;}
                        }
                    break;
                case "scannerParameters":
                    File.WriteAllText(Path.Combine(path,"scanner-parameters.xml"),Convert.ToString(a[0]));break;
                case "scannerData":
                    if(!pending.TryGetValue(Convert.ToInt32(a[0]),out var list))break;
                    int rank=Convert.ToInt32(a[1]);dynamic details=a[2]!;
                    dynamic contract=details.Contract;int cid=(int)contract.ConId;
                    if(cid>0)list.Add((rank,cid,(object)contract,(string)contract.Symbol));
                    break;
                case "scannerDataEnd":
                    int sid=Convert.ToInt32(a[0]);
                    if(!pending.ContainsKey(sid))break;
                    results[sid]=pending[sid];pending[sid]=new();Reconcile();Status="IBKR connected • "+stocks.Count+" candidates";break;
                case "marketDataType":
                    if(quoteIds.TryGetValue(Convert.ToInt32(a[0]),out var q))q.DataType=Convert.ToInt32(a[1]);break;
                case "tickPrice":
                    if(!quoteIds.TryGetValue(Convert.ToInt32(a[0]),out var s))break;
                    var field=Convert.ToInt32(a[1]);var value=Convert.ToDouble(a[2]);
                    if(value<=0 || !double.IsFinite(value))break;
                    if(field==4){s.Last=value;s.LastAt=DateTimeOffset.UtcNow;}
                    if(field==9)s.PreviousClose=value;if(field==14)s.Open=value;
                    break;
                case "historicalData":
                case "historicalDataUpdate":
                    if(!historyIds.TryGetValue(Convert.ToInt32(a[0]),out var h))break;
                    dynamic b=a[1]!;
                    if(!long.TryParse((string)b.Time,NumberStyles.Integer,CultureInfo.InvariantCulture,out long stamp))break;
                    var time=DateTimeOffset.FromUnixTimeSeconds(stamp);
                    double vol=Convert.ToDouble((object)b.Volume,CultureInfo.InvariantCulture);
                    h.Bars[time]=new(time,(double)b.Open,(double)b.Close,vol);
                    // Bounded cache; 75 calendar days max.
                    while(h.Bars.Count>0 && h.Bars.First().Key<DateTimeOffset.UtcNow.AddDays(-75))h.Bars.Remove(h.Bars.First().Key);
                    break;
                case "historicalDataEnd":
                    if(historyIds.TryGetValue(Convert.ToInt32(a[0]),out var done))done.HistoryReady=true;break;
                case "connectionClosed":
                    Status="Disconnected — reconnect from menu";ib.Dispose();stocks.Clear();members.Clear();break;
                case "localError": LastError=Convert.ToString(a[0])??"Connection error";Status="Connection failed";ib.Dispose();stocks.Clear();members.Clear();break;
                case "error":
                    LastError=string.Join(" | ",a.Select(x=>Convert.ToString(x,CultureInfo.InvariantCulture)));break;
            }
        }catch(Exception ex){LastError=name+": "+ex.GetBaseException().Message;}
    }
    void Reconcile()
    {
        var picks=new Dictionary<string,(int Rank,int ConId,object Contract,string Symbol)[]>();
        foreach(var g in Ini.Groups){
            picks[g]=results.Where(r=>scans[r.Key].Group==g).SelectMany(r=>r.Value).OrderBy(r=>r.Rank).GroupBy(r=>r.ConId).Select(r=>r.First()).Take(config.Int("General","CandidatesPerGroup",15)).ToArray();
        }
        // Fair round-robin cap across groups. A contract shared across groups has one subscription.
        var chosen=new Dictionary<int,(int Rank,int ConId,object Contract,string Symbol)>();
        for(int i=0;i<config.Int("General","CandidatesPerGroup",15);i++)
            foreach(var g in Ini.Groups){
                if(i>=picks[g].Length)continue;
                var item=picks[g][i];if(chosen.Count<config.Int("General","MaxDataSubscriptions",45))chosen.TryAdd(item.ConId,item);
            }
        foreach(var id in stocks.Keys.Except(chosen.Keys).ToArray()){
            var s=stocks[id];ib.CancelStock(s);quoteIds.Remove(s.QuoteId);historyIds.Remove(s.HistoryId);stocks.Remove(id);
        }
        foreach(var p in chosen.Values)
            if(!stocks.ContainsKey(p.ConId))stocks[p.ConId]=new(){ConId=p.ConId,Symbol=p.Symbol,Contract=p.Contract};
        foreach(var g in Ini.Groups)members[g]=picks[g].Where(p=>chosen.ContainsKey(p.ConId)).Select(p=>p.ConId).ToArray();
    }
    public Row[] Rows(string group)
    {
        if(!members.TryGetValue(group,out var ids))return [];
        return MarketMath.Rank(ids.Where(stocks.ContainsKey).Select((id,i)=>MarketMath.Read(stocks[id],i,config,DateTimeOffset.UtcNow)),group,config).ToArray();
    }
    public void Dispose()=>ib.Dispose();
}
