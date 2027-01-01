using System.Globalization;
namespace ASJR.Scanner;
internal sealed partial class ScannerManager : IDisposable
{
    readonly Ini config;readonly string path;readonly IBConnection ib;readonly AppLog log;readonly ScanHistory history;
    readonly DateTimeOffset connectStarted=DateTimeOffset.UtcNow;
    public string ConnectionState{get;private set;}="CONNECTING";
    public bool ApiConnected=>ConnectionState=="CONNECTED";
    public bool PortReachable{get;private set;}
    bool terminated;
    readonly Dictionary<int,string[]> scans=new();
    readonly Dictionary<int,List<(int Rank,int ConId,object Contract,string Symbol)>> pending=new();
    readonly Dictionary<string,List<(int Rank,int ConId,object Contract,string Symbol)>> results=new();
    readonly Dictionary<string,string> scanStatus=new();
    readonly Dictionary<int,Stock> stocks=new();
    readonly Dictionary<int,Stock> quoteIds=new(),historyIds=new();
    readonly Dictionary<int,DateTimeOffset> historyStarted=new();
    readonly Dictionary<int,string> historyErrors=new(),quoteErrors=new();
    readonly Dictionary<int,string> sources=new();
    readonly HashSet<int> expectedCancel=new();
    void ExpectCancel(int id){if(id<=0)return;if(expectedCancel.Count>4096)expectedCancel.Clear();expectedCancel.Add(id);}
    int[] members=[];
    string[] cycleLists=V2.Lists;
    readonly V2History candles;
    readonly Dictionary<int,(Stock Stock,int Kind,List<V2.Candle> Bars,DateTimeOffset Started)> snapshots=new();
    readonly HashSet<(int,int)> attempted=new();
    readonly HashSet<int> legacyAttempted=new();
    readonly Dictionary<(int,int),string?> snapshotPlans=new();
    sealed record Analysis(Dictionary<int,double?> Atr,Dictionary<(string,int),V2.Signal?> Signals,Dictionary<int,Row> Rows,Dictionary<int,(double? High,double? Low)> Ranges,Dictionary<int,V2.RthReview> RthReviews,Dictionary<int,LocationScanner.Result> Locations,double WorkSeconds);
    Task<Analysis>? analysisTask;
    Analysis? analysis;
    readonly HashSet<int> analyzed=new();
    int[] analyzing=[];
    readonly HashSet<string> currentRaw=new();
    sealed class CandleTiming { public bool HadBars; public string Route=""; public DateTimeOffset? Sent,Ended; public bool? Success; public double PlanSeconds; public bool EmptyResponse; }
    readonly Dictionary<(int Id,int Kind),CandleTiming> candleTiming=new();
    readonly Dictionary<string,DateTimeOffset> tabDiscoveryDone=new();
    readonly Dictionary<string,double> tabAnalysisSeconds=new();
    readonly HashSet<string> tabsReported=new();
    int discoveryRequests;
    bool legacyVolume;
    int[] RequiredKinds=>V2.DecisionKinds(legacyVolume);
    public bool LegacyVolume=>legacyVolume;
    int PacingMs=>Math.Max(legacyVolume||config.Int("Connection","Port")!=4002?1000:500,config.Int("General","RequestIntervalMs",500));
    int InitialLimit=>Math.Min(legacyVolume?3:5,config.Int("General","MaxInitialHistoryInFlight",5));
    DateTimeOffset historyBackoff=DateTimeOffset.MinValue;
    double sharedAnalysisSeconds;
    CandleTiming Timing(int id,int kind)
    {
        if(candleTiming.TryGetValue((id,kind),out var p))return p;
        p=new(){HadBars=(kind==5?candles.GetLegacy(id):candles.Get(id,kind==0)).Count>0};
        candleTiming[(id,kind)]=p;return p;
    }
    void RecordRequest(int id,int kind,DateTimeOffset now){var p=Timing(id,kind);p.Route="request";p.Sent=now;}
    void RecordEnd(int id,int kind,bool success,bool empty=false){if(candleTiming.TryGetValue((id,kind),out var p)&&p.Sent.HasValue){p.Ended=DateTimeOffset.UtcNow;p.Success=success;p.EmptyResponse=empty;}}
    sealed record ScanMetrics(int Unique,int FullyReused,int Cold,int ExistingNeedingRequests,int Unknown,int CacheHits,int StreamReuse,int Requests,int Failed,int EmptyResponses,double CachePlanSeconds,double? HistoryElapsedSeconds,double? AvgRequestSeconds);
    ScanMetrics Metrics(int[] ids)
    {
        var entries=ids.SelectMany(id=>RequiredKinds.Select(kind=>candleTiming.GetValueOrDefault((id,kind)))).ToArray();
        var requests=entries.Where(p=>p?.Sent.HasValue==true).Select(p=>p!).ToArray();
        var finished=requests.Where(p=>p.Ended.HasValue).ToArray();
        return new(ids.Length,
            ids.Count(id=>RequiredKinds.All(k=>candleTiming.GetValueOrDefault((id,k))?.Route is "cache" or "stream")),
            ids.Count(id=>RequiredKinds.All(k=>candleTiming.GetValueOrDefault((id,k)) is {HadBars:false})),
            ids.Count(id=>RequiredKinds.Any(k=>candleTiming.GetValueOrDefault((id,k))?.HadBars==true)&&RequiredKinds.Any(k=>candleTiming.GetValueOrDefault((id,k))?.Route=="request")),
            entries.Count(p=>p==null||p.Route==""),
            entries.Count(p=>p?.Route=="cache"),entries.Count(p=>p?.Route=="stream"),requests.Length,finished.Count(p=>p.Success==false),finished.Count(p=>p.EmptyResponse),
            entries.Sum(p=>p?.PlanSeconds??0),
            finished.Length==0?null:(finished.Max(p=>p.Ended!.Value)-requests.Min(p=>p.Sent!.Value)).TotalSeconds,
            finished.Length==0?null:finished.Average(p=>(p.Ended!.Value-p.Sent!.Value).TotalSeconds));
    }
    static string Seconds(double? seconds)=>seconds.HasValue?seconds.Value.ToString("0.00",CultureInfo.InvariantCulture)+"s":"N/A";
    string MetricsText(ScanMetrics p)=>$"unique {p.Unique} | fully reused {p.FullyReused} | cold {p.Cold} | existing needing requests {p.ExistingNeedingRequests} | cache hits {p.CacheHits} | streams reused {p.StreamReuse} | history requests {p.Requests} | failed {p.Failed} | empty responses {p.EmptyResponses} | unclassified timeframes {p.Unknown} | cache plan {Seconds(p.CachePlanSeconds)} | history wall span {Seconds(p.HistoryElapsedSeconds)} | avg finished request {Seconds(p.AvgRequestSeconds)}";
    void LogReadyTabs(DateTimeOffset now)
    {
        if(scans.Count!=0)return;
        foreach(var k in cycleLists.Where(k=>currentRaw.Contains(k)&&!tabsReported.Contains(k))){
            int[] all=results.GetValueOrDefault(k)?.Select(x=>x.ConId).Distinct().ToArray()??[];
            int[] selected=all.Where(stocks.ContainsKey).ToArray();
            if(selected.Any(id=>!analyzed.Contains(id)))continue;
            tabsReported.Add(k);
            var p=Metrics(selected);var elapsed=(now-cycleStart).TotalSeconds;
            var discovery=tabDiscoveryDone.TryGetValue(k,out var stamp)?(stamp-cycleStart).TotalSeconds:(double?)null;
            double work=tabAnalysisSeconds.GetValueOrDefault(k);
            log.Write("INFO",$"SCAN PERFORMANCE | {V2.Name(k)} | date {MarketMath.ET(effectiveTime):yyyy-MM-dd} | {(HistoricalMode?"Backdate":"Live")} | {scanStatus.GetValueOrDefault(k)} | discovered {all.Length} | over limit {all.Length-selected.Length} | {MetricsText(p)} | discovery {Seconds(discovery)} | shared analysis batches {Seconds(work)} | data ready {Seconds(elapsed)}");
            Archive("ScannerPerformance",new{CycleId,Scanner=k,Historical=HistoricalMode,AsOf=effectiveTime,Discovered=all.Length,OverLimit=all.Length-selected.Length,DiscoverySeconds=discovery,SharedAnalysisBatchSeconds=work,ReadySeconds=elapsed,Metrics=p,Status=scanStatus.GetValueOrDefault(k)});
        }
    }
    void LogCyclePerformance(DateTimeOffset now)
    {
        var ids=CycleMembers();var p=Metrics(ids);
        int appearances=cycleLists.Sum(k=>results.GetValueOrDefault(k)?.Count??0);
        int distinct=cycleLists.Where(results.ContainsKey).SelectMany(k=>results[k]).Select(x=>x.ConId).Distinct().Count();
        log.Write("INFO",$"SCAN PERFORMANCE | FULL CYCLE | date {MarketMath.ET(effectiveTime):yyyy-MM-dd} | tabs {cycleLists.Length} | broker discovery requests {discoveryRequests} | appearances {appearances} | unique discovered {distinct} | shared ticker appearances {appearances-distinct} | {MetricsText(p)} | shared analysis {Seconds(sharedAnalysisSeconds)} | pacing {PacingMs}ms | legacy RVOL {legacyVolume} | total {Seconds((now-cycleStart).TotalSeconds)}");
        Archive("CyclePerformance",new{CycleId,AsOf=effectiveTime,Historical=HistoricalMode,Tabs=cycleLists.Length,BrokerDiscoveryRequests=discoveryRequests,Appearances=appearances,UniqueDiscovered=distinct,Metrics=p,SharedAnalysisSeconds=sharedAnalysisSeconds,TotalSeconds=(now-cycleStart).TotalSeconds});
    }
    public bool HasCurrentRaw(string list)=>currentRaw.Contains(list);
    public bool IsAnalyzed(string symbol)=>stocks.Values.FirstOrDefault(s=>s.Symbol==symbol) is { } stock && analyzed.Contains(stock.ConId);
    public bool HistoricalMode=>Backdate.Enabled(config);
    DateTimeOffset effectiveTime;
    public DateTimeOffset EffectiveTime=>HistoricalMode?effectiveTime:DateTimeOffset.UtcNow;
    public bool AutoScan{get;private set;}
    public void SetAutoScan(bool enabled)
    {
        AutoScan=enabled&&!HistoricalMode;
        enabled=AutoScan;
        if(!enabled){
            StopEtfs();
            nextCycle=null;
            // No additional scanner/history requests until an explicit refresh.
            if(Cycling){
                foreach(int id in scans.Keys.ToArray()){ExpectCancel(id);try{ib.CancelScan(id);}catch{}}
                scans.Clear();pending.Clear();CancelWorkspaceLookup(LocationLookupSlot);
                foreach(int id in snapshots.Keys.ToArray())EndSnapshot(id,false);
                ReleaseStreams();
                Cycling=false;Status="Auto scan stopped; last results retained";Revision++;
            }
            else{
                ReleaseStreams();
                Status="Auto scan stopped; last results retained";Revision++;
            }
        }else if(ApiConnected&&!Cycling)Rescan();
    }
    void ReleaseStreams()
    {
        foreach(var s in stocks.Values){
            PersistLegacy(s,DateTimeOffset.UtcNow,!s.HistoryReady&&s.HistoryId>0);
            ExpectCancel(s.HistoryId);ExpectCancel(s.QuoteId);
            try{ib.CancelStock(s);}catch{}
            historyIds.Remove(s.HistoryId);historyStarted.Remove(s.HistoryId);quoteIds.Remove(s.QuoteId);
            s.HistoryId=0;s.QuoteId=0;
        }
    }
    public IEnumerable<string> CycleLists=>cycleLists;
    public double? Atr(string symbol)
    {
        var stock=stocks.Values.FirstOrDefault(s=>s.Symbol==symbol);
        return stock==null?null:analysis?.Atr.GetValueOrDefault(stock.ConId);
    }
    public V2.Signal? Signal(string list,string symbol,DateTimeOffset now)
    {
        var stock=stocks.Values.FirstOrDefault(s=>s.Symbol==symbol);
        return stock==null?null:analysis?.Signals.GetValueOrDefault((list,stock.ConId));
    }
    public (double? High,double? Low) Range(string symbol)
    {
        var stock=stocks.Values.FirstOrDefault(s=>s.Symbol==symbol);
        return stock==null||analysis==null?(null,null):analysis.Ranges.GetValueOrDefault(stock.ConId);
    }
    public V2.RthReview? RthReview(string symbol)
    {
        var stock=stocks.Values.FirstOrDefault(s=>s.Symbol==symbol);
        return stock==null?null:analysis?.RthReviews.GetValueOrDefault(stock.ConId);
    }
    void StartAnalysis(DateTimeOffset now,int[] ids)
    {
        var settings=Ini.Parse(config.ToString());
        analyzing=ids;
        bool historical=HistoricalMode,legacy=legacyVolume;var cutoff=historical?effectiveTime:now;
        var minute=ids.ToDictionary(id=>id,id=>historical?candles.Historical(id,cutoff,1):candles.LiveWindow(id,false));
        var daily=ids.ToDictionary(id=>id,id=>historical?candles.Historical(id,cutoff,0):candles.LiveWindow(id,true));
        var five=historical&&legacy?ids.ToDictionary(id=>id,id=>candles.Historical(id,cutoff,5)):new Dictionary<int,V2.Candle[]>();
        var symbols=ids.ToDictionary(id=>id,id=>stocks[id].Symbol);
        var locationIds=locationCycle?locationContracts.Values.Where(minute.ContainsKey).Distinct().ToArray():Array.Empty<int>();
        var locationMinute=locationIds.ToDictionary(id=>id,id=>candles.Get(id,false).Values.Where(b=>MarketMath.ET(b.At).Date>=MarketMath.ET(cutoff).Date.AddDays(-10)&&MarketMath.Completed(b.At,1,cutoff)).ToArray());
        var targets=cycleLists.Where(V2.Advanced).Where(results.ContainsKey).ToDictionary(k=>k,k=>results[k].Select(x=>x.ConId).Where(minute.ContainsKey).Distinct().ToArray());
        analysisTask=Task.Run(()=>{
            long workStart=System.Diagnostics.Stopwatch.GetTimestamp();
            var atr=daily.ToDictionary(x=>x.Key,x=>V2.Atr(x.Value));
            var signals=new Dictionary<(string,int),V2.Signal?>();
            var reviews=new Dictionary<int,V2.RthReview>();
            foreach(var pair in targets)foreach(int id in pair.Value){
                if(pair.Key=="RTHBreakout"){
                    var review=V2.ReviewPremarket(minute[id],settings,cutoff);
                    var rthLast=MarketMath.DayCandles(minute[id],MarketMath.ET(cutoff).Date,cutoff,true).LastOrDefault();
                    var prevClose=daily[id].Where(b=>V2History.Valid(b)&&b.At.UtcDateTime.Date<MarketMath.ET(cutoff).Date).OrderBy(b=>b.At).LastOrDefault()?.Close;
                    review=review with {RthGain=MarketMath.Pct(rthLast?.Close,prevClose)};reviews[id]=review;
                    var sig=review.Confirmed;signals[(pair.Key,id)]=historical||sig!=null&&sig.At>cutoff.AddMinutes(-5)?sig:null;
                }else signals[(pair.Key,id)]=historical?V2.EvaluateSession(pair.Key,minute[id],settings,cutoff):V2.EvaluateLatest(pair.Key,minute[id],settings,cutoff);
            }
            var rows=ids.ToDictionary(id=>id,id=>MarketMath.ReadMinute(symbols[id],minute[id],daily[id],settings,cutoff,historical));
            // Optional legacy RTH RVOL keeps its like-for-like RTH numerator
            // and denominator; the primary price, volume and momentum stay 24h.
            if(legacy&&historical)foreach(int id in ids){
                var st=new Stock{Symbol=symbols[id]};
                foreach(var b in five[id])st.Bars[b.At]=new(b.At,b.Open,b.Close,b.Volume);
                double mult=settings.Num("Volume","HistoricalVolumeMultiplier",1);
                if(mult>0)foreach(var b in V2.Aggregate(MarketMath.DayCandles(minute[id],MarketMath.ET(cutoff).Date,cutoff,true),5))st.Bars.TryAdd(b.At,new(b.At,b.Open,b.Close,b.Volume/mult));
                rows[id]=rows[id] with {Rvol=MarketMath.Read(st,0,settings,cutoff).Rvol};
            }
            var ranges=minute.ToDictionary(p=>p.Key,p=>V2.PremarketRange(p.Value,cutoff));
            var locations=locationIds.ToDictionary(id=>id,id=>LocationScanner.Read(locationMinute[id],daily[id],cutoff,settings));
            return new Analysis(atr,signals,rows,ranges,reviews,locations,System.Diagnostics.Stopwatch.GetElapsedTime(workStart).TotalSeconds);
        });
    }
    void PumpAnalysis(DateTimeOffset now)
    {
        if(scans.Count!=0||!locationDiscoveryReady)return;
        if(analysisTask!=null){
            if(!analysisTask.IsCompleted)return;
            if(analysisTask.IsCompletedSuccessfully){
                analysis??=new(new(),new(),new(),new(),new(),new(),0);
                foreach(var k in cycleLists.Where(k=>results.TryGetValue(k,out var raw)&&raw.Any(r=>analyzing.Contains(r.ConId))))tabAnalysisSeconds[k]=tabAnalysisSeconds.GetValueOrDefault(k)+analysisTask.Result.WorkSeconds;
                sharedAnalysisSeconds+=analysisTask.Result.WorkSeconds;
                foreach(var pair in analysisTask.Result.Atr)analysis.Atr[pair.Key]=pair.Value;
                foreach(var pair in analysisTask.Result.Signals)analysis.Signals[pair.Key]=pair.Value;
                foreach(var pair in analysisTask.Result.Rows)analysis.Rows[pair.Key]=pair.Value;
                foreach(var pair in analysisTask.Result.Ranges)analysis.Ranges[pair.Key]=pair.Value;
                foreach(var pair in analysisTask.Result.RthReviews)analysis.RthReviews[pair.Key]=pair.Value;
                foreach(var pair in analysisTask.Result.Locations)locationResults[pair.Key]=pair.Value;
            }else log.Write("WARN","V2 analysis failed: "+analysisTask.Exception?.GetBaseException().Message);
            if(analyzed.Count==0&&analysisTask.IsCompletedSuccessfully&&analyzing.Length>0)
                log.Write("INFO",$"SCAN PERFORMANCE | FIRST CALCULATED BATCH | {analyzing.Length} tickers | elapsed {Seconds((DateTimeOffset.UtcNow-cycleStart).TotalSeconds)}");
            foreach(int id in analyzing)analyzed.Add(id);
            analyzing=[];analysisTask=null;Revision++;
        }
        var ready=CycleMembers().Where(id=>!analyzed.Contains(id) &&
            (!legacyVolume||HistoricalMode||((stocks[id].HistoryReady||historyErrors.ContainsKey(id)) && (stocks[id].HistoryId>0||legacyAttempted.Contains(id)))) &&
            !snapshots.Values.Any(s=>s.Stock.ConId==id) &&
            !SnapshotNeeded(id,1,now)&&!SnapshotNeeded(id,0,now)&&(!legacyVolume||!HistoricalMode||!SnapshotNeeded(id,5,now))).ToArray();
        if(ready.Length>0)StartAnalysis(now,ready);
    }
    int[] CycleMembers(){
        var ordered=legacyVolume?cycleLists:V2.DecisionOrder.Where(cycleLists.Contains).ToArray();
        var ids=ordered.Where(results.ContainsKey).SelectMany(k=>results[k]).Select(x=>x.ConId);
        if(locationCycle)ids=locationContracts.Values.Concat(ids);
        return ids.Distinct().Where(stocks.ContainsKey).ToArray();
    }
    bool SnapshotNeeded(int id,int kind,DateTimeOffset now)
    {
        if(analyzed.Contains(id)||analyzing.Contains(id)||attempted.Contains((id,kind)))return false;
        var key=(id,kind);
        if(!snapshotPlans.TryGetValue(key,out var duration)){
            long started=System.Diagnostics.Stopwatch.GetTimestamp();var timing=Timing(id,kind);
            duration=HistoricalMode?(candles.HistoricalNeeds(id,effectiveTime,kind,config)?(kind==0?"45 D":kind==5?config.Get("Volume","HistoryDuration"):"1 D"):null):candles.Needs(id,kind==0,now)?candles.Duration(id,kind==0,now,!legacyVolume):null;
            // A single shared 5-day minute request supplies missing prior-session volume-profile data as well as today's candles.
            if(kind==1&&LocationPriorNeeds(id,HistoricalMode?effectiveTime:now))duration="5 D";
            snapshotPlans[key]=duration;timing.PlanSeconds+=System.Diagnostics.Stopwatch.GetElapsedTime(started).TotalSeconds;if(duration==null)timing.Route="cache";
            if(duration==null)log.Write("INFO",$"V2 {(kind==0?"daily":kind==5?"5m":"minute")} cache hit: {stocks[id].Symbol}");
        }
        return duration!=null;
    }
    void PumpSnapshots(DateTimeOffset now)
    {
        if(scans.Count!=0||!locationDiscoveryReady||EtfInFlight>0||WorkspaceHistoryInFlight>0||now<nextRequest||now<historyBackoff)return;
        int free=Math.Max(0,InitialLimit-historyStarted.Count-snapshots.Count);
        foreach(int cid in CycleMembers()){
            foreach(int kind in HistoricalMode?RequiredKinds:new[]{1,0}){
                if(free==0)return;
                if(!SnapshotNeeded(cid,kind,now))continue;
                attempted.Add((cid,kind));
                int id=Id();var stock=stocks[cid];
                snapshots[id]=(stock,kind,new(),now);RecordRequest(cid,kind,DateTimeOffset.UtcNow);
                try{string duration=snapshotPlans[(cid,kind)]!;if(HistoricalMode)ib.HistoricalSnapshot(id,stock.Contract,duration,kind,effectiveTime);else ib.SnapshotHistory(id,stock.Contract,duration,kind==0);free--;log.Write("INFO",$"V2 {(kind==0?"daily":kind==5?"5m":"minute")} history: {stock.Symbol} | {duration}");}
                catch(Exception ex){snapshots.Remove(id);RecordEnd(cid,kind,false);log.Write("WARN","V2 history request failed: "+ex.GetBaseException().Message);}
                nextRequest=now.AddMilliseconds(PacingMs);
                return; // one snapshot per pacing interval
            }
        }
    }
    void EndSnapshot(int id,bool success)
    {
        if(!snapshots.Remove(id,out var s))return;
        RecordEnd(s.Stock.ConId,s.Kind,success,success&&s.Bars.Count==0);
        try{if(HistoricalMode)candles.CompleteHistorical(s.Stock.ConId,effectiveTime,s.Kind,s.Bars,success);else candles.Complete(s.Stock.ConId,s.Kind==0,s.Bars,DateTimeOffset.UtcNow,success);}catch(Exception ex){log.Write("WARN","V2 cache: "+ex.Message);}
        if(s.Kind==1&&success){
            if(locationCycle&&locationContracts.Values.Contains(s.Stock.ConId)&&snapshotPlans.GetValueOrDefault((s.Stock.ConId,1))=="5 D")
                locationPriorChecked.Add((s.Stock.ConId,MarketMath.ET(HistoricalMode?effectiveTime:DateTimeOffset.UtcNow).Date));
            var limit=HistoricalMode?effectiveTime:DateTimeOffset.UtcNow;
            var a=MarketMath.DayCandles(s.Bars,MarketMath.ET(limit).Date,limit);
            if(a.Length>0)log.Write("INFO",$"V2 minute received: {s.Stock.Symbol} | {a.Length} completed current-date bars | {MarketMath.ET(a[0].At):HH:mm}–{MarketMath.ET(a[^1].At):HH:mm} ET | 24h observed");
            else log.Write("INFO",$"V2 minute received: {s.Stock.Symbol} | no completed current-date bars (broker returned {s.Bars.Count})");
        }
        if(!success){ExpectCancel(id);try{ib.CancelHistory(id);}catch{}}
        Revision++;
    }
    int requestId=1000; int Id()=>++requestId;
    DateTimeOffset nextRequest=DateTimeOffset.MinValue, cycleStart=DateTimeOffset.MinValue;
    DateTimeOffset? nextCycle;
    TimeSpan? lastCycleDuration;
    public bool Cycling{get;private set;}
    public Guid CycleId{get;private set;}
    public Guid CompletedCycleId{get;private set;}
    public DateTimeOffset CycleStartedAt=>cycleStart;
    public DateTimeOffset? CompletedCycleAt{get;private set;}
    public int Revision{get;private set;}
    public string Status{get;private set;}="Connecting to IB Gateway…";
    public string LastError{get;private set;}="";
    public ScannerManager(Ini c,string basePath,AppLog log,ScanHistory history,bool connect=true){config=c;path=basePath;this.log=log;this.history=history;candles=new(basePath);AutoScan=c.Bool("V2","AutoScan",true)&&!Backdate.Enabled(c);effectiveTime=Backdate.Now(c);Status="Checking IBKR port…";if(connect)log.Write("INFO",$"Start connection to {c.Get("Connection","Host")}:{c.Int("Connection","Port")} | client ID {c.Int("Connection","ClientId")}");ib=new(c,basePath,connect);if(!connect){terminated=true;ConnectionState="DISCONNECTED";Status="AutoConnect disabled — use Scanner / Connection menu";}}
    void Archive(string kind,object data){
        try{history.Write(kind,data,DateTimeOffset.UtcNow,backdate:HistoricalMode);}
        catch(Exception ex){log.Write("ERROR","Scan history write failed: "+ex.Message);}
    }
    void Report(string message){if(LastError!=message)log.Write("ERROR",message);LastError=message;}
    void Fail(string state,string message){terminated=true;ConnectionState=state;Status=message;Cycling=false;Report(message);FlushPendingCache();ib.Dispose();stocks.Clear();members=[];results.Clear();Revision++;}
    public void ChangeDate(Action change)
    {
        SetAutoScan(false);CancelEtfs();CancelWorkspaceLookup();StopWorkspaceHistory();StopAllWorkspaceQuotes();change();effectiveTime=Backdate.Now(config);locationResults.Clear();locationContracts.Clear();locationSymbols=[];analysis=null;analysisTask=null;analyzed.Clear();analyzing=[];currentRaw.Clear();AutoScan=!HistoricalMode&&config.Bool("V2","AutoScan",true);Revision++;
        if(ApiConnected)Rescan();
    }
    public bool Rescan(string? only=null)
    {
        if(!ApiConnected || Cycling)return false;
        if(only!=null&&!V2.Lists.Contains(only))return false;
        effectiveTime=Backdate.Now(config);cycleLists=only==null?V2.Lists:[only];legacyVolume=V2.NeedsLegacyVolume(config,cycleLists);if(!legacyVolume)ReleaseStreams();analysisTask=null;analysis=null;analyzed.Clear();analyzing=[];currentRaw.Clear();attempted.Clear();legacyAttempted.Clear();snapshotPlans.Clear();Cycling=true;CycleId=Guid.NewGuid();cycleStart=DateTimeOffset.UtcNow;candleTiming.Clear();tabDiscoveryDone.Clear();tabAnalysisSeconds.Clear();tabsReported.Clear();discoveryRequests=0;sharedAnalysisSeconds=0;if(only==null)nextCycle=cycleStart.AddSeconds(300);LastError="";
        Archive("ScanStarted",new{CycleId,StartedAt=cycleStart,MarketDataType=config.Int("Connection","MarketDataType",1),
            HistoricalCutoff=HistoricalMode?(DateTimeOffset?)effectiveTime:null, Settings=config.Sections.Where(s=>V2.Lists.Contains(s.Key)||s.Key is "V2" or "Discovery" or "Momentum" or "Volume").ToDictionary(s=>s.Key,s=>s.Value)});
        foreach(var stock in stocks.Values.Where(x=>historyErrors.ContainsKey(x.ConId)).ToArray()){
            historyIds.Remove(stock.HistoryId);historyStarted.Remove(stock.HistoryId);stock.HistoryId=0;stock.HistoryReady=false;
        }
        historyErrors.Clear();
        BeginLocationCycle(only==null);
        // Only identical broker-side queries are shared. Each tab still owns
        // its independent local settings, results and qualification rules.
        string Fingerprint(string k)=>System.Text.Json.JsonSerializer.Serialize(new{
            Code=config.DiscoveryCode(k),Instrument=config.Get(k,"Instrument"),Location=config.Get(k,"LocationCode"),Rows=config.ScanRows(k),
            Min=config.Num(k,"MinPrice"),Max=config.Num(k,"MaxPrice"),Volume=config.Num(k,"MinTodayVolume"),
            Tags=config.ScannerTags(k).OrderBy(p=>p.Key).ThenBy(p=>p.Value).ToArray()});
        foreach(var k in cycleLists.Where(k=>HistoricalMode&&results.ContainsKey(k))){currentRaw.Add(k);tabDiscoveryDone[k]=cycleStart;scanStatus[k]="Current discovery retained (not historical)";}
        foreach(var group in cycleLists.Where(k=>!HistoricalMode||!results.ContainsKey(k)).GroupBy(Fingerprint)){
            string[] aliases=group.ToArray();string list=aliases[0];
            int id=Id();scans[id]=aliases;pending[id]=new();
            foreach(string alias in aliases)scanStatus[alias]=(results.ContainsKey(alias)?"Refreshing (previous list)":"Requesting")+" "+config.DiscoveryCode(alias);
            if(aliases.Length>1)log.Write("INFO","Shared broker scan: "+string.Join(", ",aliases));
            try{discoveryRequests++;ib.Scan(id,list,config.DiscoveryCode(list),config);log.Write("INFO",$"Scan requested: {list} / {config.DiscoveryCode(list)} (request {id}) | rows {config.ScanRows(list)} | min price {config.Get(list,"MinPrice")} | max price {config.Get(list,"MaxPrice")} | today vol {config.Get(list,"MinTodayVolume")} | {string.Join(", ",config.ScannerTags(list).Select(t=>t.Key+"="+t.Value))}");}
            catch(Exception ex){CompleteScan(id,"Failed: "+ex.GetBaseException().Message,false);}
        }
        log.Write("INFO",$"Decision history mode: {(legacyVolume?"legacy RTH RVOL / 24h 1m / daily":"fast 24h 1m / daily; no RVOL history")} | pacing {PacingMs}ms | initial cap {InitialLimit}");
        Status="Discovery cycle running";Revision++;return true;
    }
    void CompleteScan(int id,string? failure=null,bool accept=true)
    {
        if(!scans.Remove(id,out var aliases))return;
        var raw=pending.GetValueOrDefault(id)??new();pending.Remove(id);
        ExpectCancel(id);try{ib.CancelScan(id);}catch(Exception ex){log.Write("WARN","Cancel scanner: "+ex.GetBaseException().Message);}
        foreach(string list in aliases){
        currentRaw.Add(list);tabDiscoveryDone[list]=DateTimeOffset.UtcNow;
        results[list]=accept?raw.OrderBy(x=>x.Rank).GroupBy(x=>x.ConId).Select(x=>x.First()).ToList():new();
        scanStatus[list]=failure??$"Complete: {results[list].Count} returned";
        log.Write(failure==null?"INFO":"WARN",$"{list} • {scanStatus[list]}");
        Archive("RawScannerResult",new{CycleId,List=list,ScanCode=config.DiscoveryCode(list),RequestId=id,Status=scanStatus[list],
            Candidates=results[list].Select((x,i)=>new{Rank=i+1,BrokerRank=x.Rank,x.ConId,x.Symbol}).ToArray()});
        }
        Reconcile();Revision++;
    }
    public void Pump()
    {
        if(terminated)return;
        try {
            long pumpStart=System.Diagnostics.Stopwatch.GetTimestamp();
            for(int i=0;i<15000 && System.Diagnostics.Stopwatch.GetElapsedTime(pumpStart)<TimeSpan.FromMilliseconds(40) && ib.TryRead(out var evt);i++) Handle(evt.Name,evt.Args);
            var now=DateTimeOffset.UtcNow;
            PumpPaperClose(now);PumpIndependent(now);ReleaseBookMarksWhenHidden();
            while(candles.TryError(out var cacheError))log.Write("WARN",cacheError??"Candle cache write failed");
            if((ConnectionState is "CONNECTING" or "PORT OPEN" or "HANDSHAKE") && now-connectStarted>TimeSpan.FromSeconds(20)){Fail("FAILED","IBKR API handshake timed out; check Gateway API settings and client ID.");return;}
            if(!ApiConnected || !ib.Ready)return;
            if(Cycling && now-cycleStart>TimeSpan.FromSeconds(config.Int("Discovery","ScanTimeoutSeconds",30)))
                foreach(var id in scans.Keys.ToArray())CompleteScan(id,"Scan timed out",false);
            if(Cycling)PumpLocationDiscovery();
            if(Cycling && locationDiscoveryReady && EtfInFlight==0 && WorkspaceHistoryInFlight==0 && legacyVolume && !HistoricalMode && now>=nextRequest && now>=historyBackoff){
                int free=Math.Max(0,InitialLimit-historyStarted.Count-snapshots.Count);
                int count=Math.Min(config.Int("General","HistoryBatchSize",5),free);
                var batch=(scans.Count==0?CycleMembers():Array.Empty<int>()).Where(id=>stocks.TryGetValue(id,out var stock)&&stock.HistoryId==0&&!historyErrors.ContainsKey(id)&&!legacyAttempted.Contains(id))
                    .Take(count).Select(id=>stocks[id]).ToArray();
                foreach(var stock in batch){
                    legacyAttempted.Add(stock.ConId);
                    try{if(stock.QuoteId==0){stock.QuoteId=Id();quoteIds[stock.QuoteId]=stock;ib.Quote(stock.QuoteId,stock.Contract);}}
                    catch(Exception ex){quoteErrors[stock.ConId]=ex.GetBaseException().Message;log.Write("WARN",$"Quote {stock.Symbol}: {quoteErrors[stock.ConId]}");}
                    try{
                        long cacheStart=System.Diagnostics.Stopwatch.GetTimestamp();var perf=Timing(stock.ConId,5);
                        LoadLegacy(stock);
                        string? duration=candles.LegacyDuration(stock.ConId,config,now);perf.PlanSeconds+=System.Diagnostics.Stopwatch.GetElapsedTime(cacheStart).TotalSeconds;
                        if(duration==null){
                            perf.Route="cache";
                            stock.HistoryReady=true;
                            log.Write("INFO",$"5m cache hit: {stock.Symbol} ({stock.Bars.Count} bars); no history request");
                        }else{
                            stock.HistoryReady=false;stock.HistoryId=Id();historyIds[stock.HistoryId]=stock;historyStarted[stock.HistoryId]=now;
                            RecordRequest(stock.ConId,5,DateTimeOffset.UtcNow);ib.History(stock.HistoryId,stock.Contract,config,duration);
                            log.Write("INFO",$"Requested 5m history: {stock.Symbol} | {duration} | cached {stock.Bars.Count} bars");
                        }
                    }
                    catch(Exception ex){FailHistory(stock,ex.GetBaseException().Message);}
                }
                if(batch.Length>0){
                    nextRequest=now.AddMilliseconds(PacingMs);Revision++;
                    log.Write("INFO",$"History batch: {batch.Length} dispatched | {historyStarted.Count} initial requests in flight");
                }
            }
            PumpWorkspaceHistory(now);
            PumpEtfs(now);
            if(Cycling)PumpSnapshots(now);
            foreach(var s in snapshots.ToArray())if(now-s.Value.Started>TimeSpan.FromSeconds(config.Int("Discovery","HistoryTimeoutSeconds",60))){log.Write("WARN","V2 snapshot timed out: "+s.Value.Stock.Symbol);EndSnapshot(s.Key,false);}
            foreach(var pair in historyStarted.ToArray()){
                if(now-pair.Value>TimeSpan.FromSeconds(config.Int("Discovery","HistoryTimeoutSeconds",60)) && historyIds.TryGetValue(pair.Key,out var stock) && !stock.HistoryReady)FailHistory(stock,"History request timed out");
            }
            if(Cycling){
                // Existing completed streaming histories need no new broker request.
                if(legacyVolume&&!HistoricalMode&&scans.Count==0)foreach(int cid in CycleMembers())if(stocks[cid].HistoryId>0&&stocks[cid].HistoryReady&&!candleTiming.ContainsKey((cid,5)))Timing(cid,5).Route="stream";
                if(EtfInFlight==0&&WorkspaceHistoryInFlight==0){PumpAnalysis(now);LogReadyTabs(DateTimeOffset.UtcNow);}
            }
            if(Cycling && locationDiscoveryReady && scans.Count==0 && CycleMembers().All(id=>analyzed.Contains(id)) && snapshots.Count==0 && EtfInFlight==0 && analysisTask==null){
                Cycling=false;if(AutoScan && (!nextCycle.HasValue||nextCycle.Value<=now))nextCycle=now.AddSeconds(300);
                lastCycleDuration=now-cycleStart;CompletedCycleId=CycleId;CompletedCycleAt=now;
                Status=$"Discovery cycle complete in {lastCycleDuration.Value.TotalSeconds:0.0}s";log.Write("INFO",Status);LogCyclePerformance(DateTimeOffset.UtcNow);Revision++;
                if(locationCycle)Archive("LocationScannerCompleted",new{CycleId,Fixed=fixedForCycle,Rows=LocationRows()});
                if(!AutoScan)ReleaseStreams();
            }
            if(!Cycling && nextCycle.HasValue && now>=nextCycle.Value && AutoScan)Rescan();
        }catch(Exception e){Report(e.GetBaseException().Message);}
    }
    void FailHistory(Stock stock,string message)
    {
        if(historyErrors.ContainsKey(stock.ConId))return;
        RecordEnd(stock.ConId,5,false);
        PersistLegacy(stock,DateTimeOffset.UtcNow,true);
        historyErrors[stock.ConId]=message;historyStarted.Remove(stock.HistoryId);historyIds.Remove(stock.HistoryId);
        ExpectCancel(stock.HistoryId);try{ib.CancelHistory(stock.HistoryId);}catch{}
        log.Write("WARN",$"History {stock.Symbol}: {message}");Revision++;
    }
    // UI-thread cache-only snapshot. Never calls IBKR, starts a scan or
    // mutates the selected date. Resolve the contract using the row's tab.
    public CachedChartSnapshot? ReadCachedChart(string list,string symbol,DateTimeOffset cutoff)
    {
        if(!results.TryGetValue(list,out var raw))return null;
        var matches=raw.Where(x=>string.Equals(x.Symbol,symbol,StringComparison.OrdinalIgnoreCase)).Select(x=>x.ConId).Distinct().ToArray();
        if(matches.Length!=1)return null;
        int id=matches[0];
        return new(cutoff,candles.Get(id,false).Values.Where(b=>MarketMath.Completed(b.At,1,cutoff)).ToArray(),
            candles.Get(id,true).Values.Where(b=>b.At.UtcDateTime.Date<MarketMath.ET(cutoff).Date).ToArray());
    }
    public string ChartSymbol(string symbol)
    {
        var normalized=symbol.Trim().Replace(' ','.');
        var item=results.Values.SelectMany(x=>x).FirstOrDefault(x=>string.Equals(x.Symbol,symbol,StringComparison.OrdinalIgnoreCase));
        string exchange="";
        if(item.Contract!=null){try{dynamic c=item.Contract;exchange=Convert.ToString(c.PrimaryExch)??"";if(string.IsNullOrWhiteSpace(exchange))exchange=Convert.ToString(c.Exchange)??"";}catch{}}
        string prefix=exchange.Trim().ToUpperInvariant() switch {"NASDAQ" or "ISLAND" or "NASDAQ.NMS" or "NASDAQ.NGM" or "NASDAQ.NCM"=>"NASDAQ","NYSE"=>"NYSE","ARCA" or "NYSEARCA" or "AMEX" or "NYSEAMERICAN"=>"AMEX",_=>""};
        return prefix.Length==0?normalized:prefix+":"+normalized;
    }
    public string[] Raw(string list)=>ApiConnected && results.TryGetValue(list,out var raw)?raw.Select(x=>x.Symbol).ToArray():[];
    public string ScanProgress(string list)=>!ApiConnected?ConnectionState:scanStatus.GetValueOrDefault(list,"Waiting");
    public string CycleProgress
    {
        get{
            if(!ApiConnected)return ConnectionState+(PortReachable?" • Port reachable":"");
            if(Cycling)return scans.Count>0?"Scanning — waiting for "+scans.Count+" response(s)":"Fetching ticker data";
            if(!AutoScan)return "Complete • Manual rescan";
            return "Complete"+(lastCycleDuration.HasValue?$" in {lastCycleDuration.Value.TotalSeconds:0.0}s":"")+" • Next scan in "+Math.Max(0,(int)Math.Ceiling(((nextCycle??DateTimeOffset.UtcNow)-DateTimeOffset.UtcNow).TotalSeconds))+"s";
        }
    }
    bool HasTodayCandle(Stock s,DateTimeOffset now)=>s.Bars.Count>0 && s.Bars.Values.Reverse().Take(2).Any(b=>b.Volume>=0 && MarketMath.ET(b.Start).Date==MarketMath.ET(now).Date && b.Start.AddMinutes(5)<=now);
    public string DataProgress
    {
        get {
            if(!ApiConnected)return ConnectionState;
            if(!legacyVolume)return $"{CycleMembers().Length} unique • minute/daily {analyzed.Count}/{CycleMembers().Length} calculated • {snapshots.Count} fetching";
            var now=DateTimeOffset.UtcNow;int ready=stocks.Values.Count(s=>s.HistoryReady), failed=historyErrors.Count;
            int loading=stocks.Values.Count(s=>!s.HistoryReady && !historyErrors.ContainsKey(s.ConId) && s.HistoryId>0), queued=stocks.Values.Count(s=>s.HistoryId==0 && !s.HistoryReady && !historyErrors.ContainsKey(s.ConId));
            var line=$"{members.Length} unique • History {ready}/{stocks.Count} ready • {loading} fetching • {queued} queued";
            if(failed>0)line+=$" • {failed} unavailable";
            if(members.Length>stocks.Count)line+=$" • {members.Length-stocks.Count} over subscription limit";
            var fetching=stocks.Values.FirstOrDefault(s=>!s.HistoryReady && historyStarted.ContainsKey(s.HistoryId));
            if(fetching!=null)line+=" • "+fetching.Symbol;
            if(ready>0 && !stocks.Values.Any(s=>HasTodayCandle(s,now)))line+=" • No current-session candles found";
            return line;
        }
    }
    public sealed record Detailed(Row Data,string Source,string Progress,bool Fresh);
    public Detailed[] Details()
    {
        if(!ApiConnected)return [];
        var now=DateTimeOffset.UtcNow;
        var items=members.Select((id,i)=>{
            var st=stocks.GetValueOrDefault(id);
            var symbol=st?.Symbol??results.Values.SelectMany(x=>x).FirstOrDefault(x=>x.ConId==id).Symbol??fixedResolved.Values.FirstOrDefault(x=>x.ConId==id)?.Symbol??"";
            if(HistoricalMode){var historical=analysis?.Rows.GetValueOrDefault(id);return new Detailed(historical??new Row(symbol,null,null,null,null,null,null,null,null,null,null,i,"BACKDATE"),sources[id],st==null?"Subscription limit":historical?.Price.HasValue==true?"Historical "+MarketMath.ET(effectiveTime).ToString("yyyy-MM-dd"):analyzed.Contains(id)?"No selected-date candles":"Fetching historical candles",false);}
            var fast=analysis?.Rows.GetValueOrDefault(id);
            var latest=st==null||fast?.Price.HasValue!=true?null:candles.Get(id,false).Values.LastOrDefault(b=>MarketMath.Completed(b.At,1,now)&&MarketMath.ET(b.At).Date==MarketMath.ET(now).Date);
            bool minuteFresh=fast?.Price.HasValue==true&&latest!=null&&now-latest.At.AddMinutes(1)<=TimeSpan.FromMinutes(2);
            var row=fast??new Row(symbol,null,null,null,null,null,null,null,null,null,null,i,"N/A");
            if(legacyVolume&&st!=null&&st.HistoryReady)row=row with {Rvol=MarketMath.Read(st,i,config,now).Rvol};
            return new Detailed(row,sources[id],st==null?"Subscription limit":fast?.Price.HasValue==true?(minuteFresh?"24h minute snapshot":"24h minute / stale"):analyzed.Contains(id)?"No current-date candles":"Fetching minute / daily",minuteFresh);
        });
        return config.Get("Discovery","Sort") switch {
            "GainDesc"=>items.OrderByDescending(x=>x.Data.Gain.HasValue).ThenByDescending(x=>x.Data.Gain).ToArray(),
            "MomentumAbs"=>items.OrderByDescending(x=>x.Data.M15.HasValue).ThenByDescending(x=>Math.Abs(x.Data.M15??0)).ToArray(),
            "VolumeDesc"=>items.OrderByDescending(x=>x.Data.TodayVol.HasValue).ThenByDescending(x=>x.Data.TodayVol).ToArray(),
            _=>items.ToArray()
        };
    }
    void Handle(string name,object?[] a)
    {
        if(terminated)return;
        try{
            PaperEvent(name,a);
            if(HandleOrderBookMark(name,a)||HandlePortfolioEvent(name,a)||HandleWorkspaceHistoryEvent(name,a)||HandleWorkspaceEvent(name,a))return;
            switch(name) {
                case "portOpen":
                    PortReachable=true;ConnectionState="PORT OPEN";Status="TCP port reachable — establishing IBKR API";log.Write("INFO",Status);break;
                case "portFailed":
                    PortReachable=false;Fail("DISCONNECTED","Port not reachable: "+Convert.ToString(a[0]));break;
                case "socketConnected":
                    ConnectionState="HANDSHAKE";Status="IBKR socket connected — waiting for nextValidId";log.Write("INFO",Status);break;
                case "nextValidId":
                    if(a.Length>0){int next=Convert.ToInt32(a[0]);if(next>=0)nextBrokerOrderId=Math.Max(nextBrokerOrderId,next);}
                    if(ib.Ready)break;
                    PortReachable=true;ConnectionState="CONNECTED";LastError="";Status="IBKR connected • API handshake confirmed";log.Write("INFO",Status);ib.MarkReady(config.Int("Connection","MarketDataType",1));
                    if(AutoScan||HistoricalMode)Rescan();
                    break;
                case "contractDetails":
                    EtfContractDetails(Convert.ToInt32(a[0]),a[1]!);break;
                case "contractDetailsEnd":
                    EndEtfLookup(Convert.ToInt32(a[0]),true);break;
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
                    CompleteScan(sid);break;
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
                    int historyId=Convert.ToInt32(a[0]);
                    if(etfHistory.TryGetValue(historyId,out var etf)){
                        if(V2History.Parse(a[1]!,etf.Kind==0,config.Num("Volume","HistoricalVolumeMultiplier",1)) is { } candle)etf.Bars.Add(candle);
                        break;
                    }
                    if(snapshots.TryGetValue(historyId,out var snap)){
                        if(V2History.Parse(a[1]!,snap.Kind==0,snap.Kind==5?1:config.Num("Volume","HistoricalVolumeMultiplier",1)) is { } candle)snap.Bars.Add(candle);
                        break;
                    }
                    if(!historyIds.TryGetValue(historyId,out var h))break;
                    if(V2History.Parse(a[1]!,false,1) is not { } five||!V2History.Valid(five))break;
                    var observed=DateTimeOffset.UtcNow;
                    // Keep raw broker volume in the 5m cache; MarketMath applies
                    // the configured multiplier exactly once.
                    h.RawFive[five.At]=five;
                    h.Bars[five.At]=new(five.At,five.Open,five.Close,five.Volume);
                    while(h.Bars.Count>0 && h.Bars.First().Key<observed.AddDays(-75)){
                        var oldest=h.Bars.First().Key;h.Bars.Remove(oldest);h.RawFive.Remove(oldest);
                    }
                    if(h.HistoryReady&&observed>=h.LegacySaved.AddMinutes(10))PersistLegacy(h,observed);
                    break;
                case "historicalDataEnd":
                    if(etfHistory.ContainsKey(Convert.ToInt32(a[0]))){EndEtfHistory(Convert.ToInt32(a[0]),true);break;}
                    if(snapshots.ContainsKey(Convert.ToInt32(a[0]))){EndSnapshot(Convert.ToInt32(a[0]),true);break;}
                    if(historyIds.TryGetValue(Convert.ToInt32(a[0]),out var done)){done.HistoryReady=true;RecordEnd(done.ConId,5,true);historyStarted.Remove(done.HistoryId);PersistLegacy(done,DateTimeOffset.UtcNow,true);log.Write("INFO",$"History ready: {done.Symbol} ({done.Bars.Count} bars)");Revision++;}break;
                case "connectionClosed":
                    terminated=true;ConnectionState="DISCONNECTED";PortReachable=false;Status="Disconnected — reconnect from menu";log.Write("INFO",Status);FlushPendingCache();ib.Dispose();stocks.Clear();members=[];results.Clear();Cycling=false;Revision++;break;
                case "localError": Fail("FAILED",Convert.ToString(a[0])??"Connection error");break;
                case "error":
                    var msg=string.Join(" | ",a.Select(x=>Convert.ToString(x,CultureInfo.InvariantCulture)));
                    int errorCode=0;if(a.Length>=4)int.TryParse(Convert.ToString(a[a.Length>=5?2:1]),out errorCode);
                    if(errorCode==1100){InvalidateWorkspaceQuote();ConnectionState="DEGRADED";Status="IBKR upstream connection lost";log.Write("WARN",Status);}
                    if(errorCode==1101){InvalidateWorkspaceQuote();ConnectionState="DEGRADED";Status="IBKR restored; reconnect to restore subscriptions";log.Write("WARN",Status);}
                    if(errorCode==1102 && ib.Ready){ConnectionState="CONNECTED";Status="IBKR upstream restored";LastError="";log.Write("INFO",Status);}
                    if(errorCode is 2104 or 2106 or 2158 or 2107 or 2108){log.Write("INFO",msg);break;}
                    int failedId=a.Length>0 && int.TryParse(Convert.ToString(a[0]),out int requestNumber)?requestNumber:-1;
                    PaperError(failedId,errorCode,msg);
                    PortfolioRequestError(failedId);
                    if(expectedCancel.Contains(failedId) && (errorCode is 162 or 365 or 366 or 300)){expectedCancel.Remove(failedId);break;}
                    if(errorCode==420||errorCode==162&&msg.Contains("pacing",StringComparison.OrdinalIgnoreCase)){
                        historyBackoff=DateTimeOffset.UtcNow.AddSeconds(15);
                        log.Write("WARN","History pacing response: paused new history requests for 15 seconds; no immediate retries.");
                    }
                    if(errorCode is (200 or 321 or 354 or 420 or 10167 or 10168 or 10186 or 10190 or 10189))WorkspaceTradeError(failedId,msg);
                    if(errorCode is (200 or 321 or 354 or 10167 or 10168 or 10186))WorkspaceQuoteError(failedId,msg);
                    if(errorCode is 162 or 165 or 166 or 200 or 321 or 366 or 420 or 354 or 10167 or 10168 or 10186){
                        if(failedId==manualChartLookupId&&failedId>0)EndWorkspaceLookup(failedId,false);
                        else if(failedId==workspaceHistoryId&&failedId>0)EndWorkspaceHistory(failedId,false);
                        else if(etfHistory.ContainsKey(failedId))EndEtfHistory(failedId,false);
                        else if(etfLookups.ContainsKey(failedId))EndEtfLookup(failedId,false);
                        else if(scans.ContainsKey(failedId))CompleteScan(failedId,"Scanner unavailable: "+errorCode,false);
                        else if(snapshots.ContainsKey(failedId))EndSnapshot(failedId,false);
                        else if(historyIds.TryGetValue(failedId,out var hfailed)&&!hfailed.HistoryReady)FailHistory(hfailed,msg);
                        else if(quoteIds.TryGetValue(failedId,out var qfailed)){quoteErrors[qfailed.ConId]=msg;Revision++;}
                    }
                    Report(msg);break;
            }
        }catch(Exception ex){Report(name+": "+ex.GetBaseException().Message);}
    }
    void Reconcile()
    {
        var selected=new Dictionary<int,(int Rank,int ConId,object Contract,string Symbol)>();
        sources.Clear();
        int limit=config.MaxScanRows;
        for(int i=0;i<limit;i++)foreach(var list in V2.Lists){
            if(!results.TryGetValue(list,out var raw)||i>=raw.Count||i>=config.ScanRows(list))continue;
            var item=raw[i];string label=V2.Name(list);
            if(selected.TryAdd(item.ConId,item))sources[item.ConId]=label;
            else if(!sources[item.ConId].Contains(label))sources[item.ConId]+=" / "+label;
        }
        if(locationCycle&&locationDiscoveryReady)foreach(var pair in fixedResolved){
            var p=pair.Value;
            if(selected.TryAdd(p.ConId,(0,p.ConId,p.Contract,p.Symbol)))sources[p.ConId]="Fixed Watchlist";
            else sources[p.ConId]+=" / Fixed Watchlist";
        }
        members=selected.Keys.ToArray();
        var priority=cycleLists.Length==1&&results.TryGetValue(cycleLists[0],out var single)?single.Select(x=>x.ConId).Concat(members).Distinct():members.AsEnumerable();
        if(locationCycle&&locationDiscoveryReady)priority=fixedResolved.Values.Select(x=>x.ConId).Concat(priority).Distinct();
        var chosen=priority.Take(config.Int("General","MaxDataSubscriptions",45)).ToHashSet();
        if(locationCycle&&locationDiscoveryReady&&!legacyVolume)chosen.UnionWith(locationContracts.Values.Where(selected.ContainsKey));
        foreach(var id in stocks.Keys.Except(chosen).ToArray()){
            var st=stocks[id];PersistLegacy(st,DateTimeOffset.UtcNow,!st.HistoryReady&&st.HistoryId>0);ExpectCancel(st.HistoryId);ExpectCancel(st.QuoteId);try{ib.CancelStock(st);}catch(Exception ex){log.Write("WARN",ex.GetBaseException().Message);}
            quoteIds.Remove(st.QuoteId);historyIds.Remove(st.HistoryId);historyStarted.Remove(st.HistoryId);historyErrors.Remove(id);quoteErrors.Remove(id);stocks.Remove(id);
        }
        foreach(var id in chosen)if(!stocks.ContainsKey(id)){var p=selected[id];stocks[id]=new(){ConId=id,Symbol=p.Symbol,Contract=p.Contract};}
    }
    void LoadLegacy(Stock s)
    {
        foreach(var bar in candles.GetLegacy(s.ConId).Values.Where(b=>b.At>=DateTimeOffset.UtcNow.AddDays(-75))){
            s.RawFive.TryAdd(bar.At,bar);
            s.Bars.TryAdd(bar.At,new(bar.At,bar.Open,bar.Close,bar.Volume));
        }
        var cached=candles.GetLegacy(s.ConId);
        if(cached.Count>0)s.LegacySaved=cached.Last().Key;
    }
    void PersistLegacy(Stock s,DateTimeOffset now,bool force=false)
    {
        // Save completed bars on initial end, then on each newly completed
        // 5m bar; partial downloads may also contribute completed bars.
        if(!s.HistoryReady&&!force)return;
        if(!force&&!s.RawFive.Reverse().Take(2).Any(p=>p.Key>s.LegacySaved&&p.Key.AddMinutes(5)<=now))return;
        var completed=s.RawFive.Values.Where(b=>b.At.AddMinutes(5)<=now).ToArray();
        if(completed.Length==0)return;
        candles.SaveLegacy(s.ConId,completed,now);
        s.LegacySaved=completed[^1].At;
    }
    void FlushPendingCache(){
        CancelWorkspaceLookup();StopWorkspaceHistory();StopAllWorkspaceQuotes();
        CancelEtfs();
        foreach(var s in stocks.Values)PersistLegacy(s,DateTimeOffset.UtcNow,!s.HistoryReady&&s.HistoryId>0);
        foreach(int id in snapshots.Keys.ToArray())EndSnapshot(id,false);
    }
    public void Dispose(){
        FlushPendingCache();
        log.Write("INFO","Closing IBKR connection.");ib.Dispose();candles.Dispose();
    }
}

