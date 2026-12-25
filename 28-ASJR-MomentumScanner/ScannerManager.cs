using System.Globalization;
namespace ASJR.Scanner;
internal sealed class ScannerManager : IDisposable
{
    readonly Ini config;readonly string path;readonly IBConnection ib;readonly AppLog log;
    readonly DateTimeOffset connectStarted=DateTimeOffset.UtcNow;
    public string ConnectionState{get;private set;}="CONNECTING";
    public bool ApiConnected=>ConnectionState=="CONNECTED";
    public bool PortReachable{get;private set;}
    bool terminated;
    readonly Dictionary<int,(string Group,string Code)> scans=new();
    readonly Dictionary<int,List<(int Rank,int ConId,object Contract,string Symbol)>> pending=new(),results=new();
    readonly Dictionary<int,Stock> stocks=new();
    readonly Dictionary<int,Stock> quoteIds=new(),historyIds=new();
    readonly Dictionary<string,int[]> members=new();
    int requestId=1000; int Id()=>++requestId;
    DateTimeOffset nextRequest=DateTimeOffset.MinValue;
    public string Status{get;private set;}="Connecting to IB Gateway…";
    public string LastError{get;private set;}="";
    public ScannerManager(Ini c,string basePath,AppLog log){config=c;path=basePath;this.log=log;Status="Checking IBKR port…";log.Write("INFO",$"Start connection to {c.Get("Connection","Host")}:{c.Int("Connection","Port")} | client ID {c.Int("Connection","ClientId")}");ib=new(c,basePath);}
    void Report(string message){if(LastError!=message)log.Write("ERROR",message);LastError=message;}
    void Fail(string state,string message){terminated=true;ConnectionState=state;Status=message;Report(message);ib.Dispose();stocks.Clear();members.Clear();}
    public void Pump()
    {
        if(terminated)return;
        try {
            for(int i=0;i<3000 && ib.TryRead(out var evt);i++) Handle(evt.Name,evt.Args);
            if((ConnectionState is "CONNECTING" or "PORT OPEN" or "HANDSHAKE") && DateTimeOffset.UtcNow-connectStarted>TimeSpan.FromSeconds(20)){Fail("FAILED","IBKR API handshake timed out; check Gateway API settings and client ID.");return;}
            if(ApiConnected && ib.Ready && DateTimeOffset.UtcNow>=nextRequest) {
                var stock=stocks.Values.FirstOrDefault(s=>s.HistoryId==0);
                if(stock!=null) {
                    if(stock.QuoteId==0){stock.QuoteId=Id();quoteIds[stock.QuoteId]=stock;ib.Quote(stock.QuoteId,stock.Contract);}
                    stock.HistoryId=Id();historyIds[stock.HistoryId]=stock;ib.History(stock.HistoryId,stock.Contract,config);log.Write("INFO",$"Requested quotes / history: {stock.Symbol}");
                    nextRequest=DateTimeOffset.UtcNow.AddMilliseconds(config.Int("General","RequestIntervalMs",1500));
                }
            }
        }catch(Exception e){Report(e.GetBaseException().Message);}
    }
    void Handle(string name,object?[] a)
    {
        if(terminated)return;
        try{
            switch(name) {
                case "portOpen":
                    PortReachable=true;ConnectionState="PORT OPEN";Status="TCP port reachable — establishing IBKR API";log.Write("INFO",Status);break;
                case "portFailed":
                    PortReachable=false;Fail("DISCONNECTED","Port not reachable: "+Convert.ToString(a[0]));break;
                case "socketConnected":
                    ConnectionState="HANDSHAKE";Status="IBKR socket connected — waiting for nextValidId";log.Write("INFO",Status);break;
                case "nextValidId":
                    if(ib.Ready)break;
                    PortReachable=true;ConnectionState="CONNECTED";LastError="";Status="IBKR connected • API handshake confirmed";log.Write("INFO",Status);ib.MarkReady(config.Int("Connection","MarketDataType",1));
                    foreach(var g in Ini.Groups.Where(g=>config.Bool(g,"Enabled")))
                        foreach(var code in config.Codes(g)){
                            var id=Id();scans[id]=(g,code);pending[id]=new();try{ib.Scan(id,g,code,config);log.Write("INFO",$"Scanner started: {g} / {code} (request {id})");}catch(Exception e){Report(code+": "+e.GetBaseException().Message);}
                        }
                    break;
                case "scannerParameters":
                    File.WriteAllText(Path.Combine(path,"scanner-parameters.xml"),Convert.ToString(a[0]));log.Write("INFO","Scanner parameters received and saved.");break;
                case "scannerData":
                    if(!pending.TryGetValue(Convert.ToInt32(a[0]),out var list))break;
                    int rank=Convert.ToInt32(a[1]);dynamic details=a[2]!;
                    dynamic contract=details.Contract;int cid=(int)contract.ConId;
                    if(cid>0)list.Add((rank,cid,(object)contract,(string)contract.Symbol));
                    break;
                case "scannerDataEnd":
                    int sid=Convert.ToInt32(a[0]);
                    if(!pending.ContainsKey(sid))break;
                    var count=pending[sid].Count;results[sid]=pending[sid];pending[sid]=new();Reconcile();if(ApiConnected)Status="IBKR connected • "+stocks.Count+" candidates";log.Write("INFO",$"Scanner {scans[sid].Code}: {count} candidates");break;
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
                    if(historyIds.TryGetValue(Convert.ToInt32(a[0]),out var done)){done.HistoryReady=true;log.Write("INFO",$"History ready: {done.Symbol} ({done.Bars.Count} bars)");}break;
                case "connectionClosed":
                    terminated=true;ConnectionState="DISCONNECTED";PortReachable=false;Status="Disconnected — reconnect from menu";log.Write("INFO",Status);ib.Dispose();stocks.Clear();members.Clear();break;
                case "localError": Fail("FAILED",Convert.ToString(a[0])??"Connection error");break;
                case "error":
                    var msg=string.Join(" | ",a.Select(x=>Convert.ToString(x,CultureInfo.InvariantCulture)));
                    int errorCode=0;if(a.Length>=4)int.TryParse(Convert.ToString(a[a.Length>=5?2:1]),out errorCode);
                    if(errorCode==1100){ConnectionState="DEGRADED";Status="IBKR upstream connection lost";log.Write("WARN",Status);}
                    if(errorCode==1101){ConnectionState="DEGRADED";Status="IBKR restored; reconnect to restore subscriptions";log.Write("WARN",Status);}
                    if(errorCode==1102 && ib.Ready){ConnectionState="CONNECTED";Status="IBKR upstream restored";LastError="";log.Write("INFO",Status);}
                    if(errorCode is 2104 or 2106 or 2158 or 2107 or 2108){log.Write("INFO",msg);break;}
                    Report(msg);break;
            }
        }catch(Exception ex){Report(name+": "+ex.GetBaseException().Message);}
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
        if(!ApiConnected || !members.TryGetValue(group,out var ids))return [];
        return MarketMath.Rank(ids.Where(stocks.ContainsKey).Select((id,i)=>MarketMath.Read(stocks[id],i,config,DateTimeOffset.UtcNow)),group,config).ToArray();
    }
    public void Dispose(){log.Write("INFO","Closing IBKR connection.");ib.Dispose();}
}
