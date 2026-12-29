namespace ASJR.Scanner;

// Manual MainChart lookup and minute/daily history on the existing connection.
// The same conId-keyed CandleCacheV2 serves scanner and chart. No historical ticks.
internal sealed partial class ScannerManager
{
    readonly Dictionary<string,WorkspaceContract> manualChartContracts=new(StringComparer.OrdinalIgnoreCase);
    string? manualChartSymbol;
    int manualChartLookupId;
    DateTimeOffset manualChartLookupStarted;
    readonly List<WorkspaceContract> manualChartMatches=new();
    public int WorkspaceLookupRevision{get;private set;}
    public string WorkspaceLookupStatus{get;private set;}="";
    public WorkspaceContract? WorkspaceResolved{get;private set;}
    WorkspaceContract? workspaceHistoryTarget;
    DateTimeOffset workspaceHistoryCutoff,workspaceHistoryNext;
    bool workspaceHistoryHistorical;
    readonly Queue<int> workspaceHistoryKinds=new();
    int workspaceHistoryId,workspaceHistoryKind;
    DateTimeOffset workspaceHistoryStarted,workspaceHistoryRequestCutoff;
    readonly List<V2.Candle> workspaceHistoryBars=new();
    
    public int WorkspaceHistoryRevision{get;private set;}
    public string WorkspaceHistoryStatus{get;private set;}="";
    int WorkspaceHistoryInFlight=>(manualChartLookupId>0?1:0)+(workspaceHistoryId>0?1:0);

    internal static string? NormalizeWorkspaceSymbol(string? text)
    {
        string s=(text??"").Trim().ToUpperInvariant();
        return s.Length is >0 and <=20&&s.Any(c=>c is >= 'A' and <= 'Z')&&s.All(c=>c is >= 'A' and <= 'Z' or >= '0' and <= '9' or '.' or '-' or ' ')?s:null;
    }
    public void ResolveWorkspaceSymbol(string text)
    {
        var symbol=NormalizeWorkspaceSymbol(text);
        if(symbol==null){WorkspaceLookupStatus="Enter a US ticker (e.g. ANT, COHR)";WorkspaceLookupRevision++;return;}
        if(!ApiConnected){WorkspaceLookupStatus="Connect IBKR first";WorkspaceLookupRevision++;return;}
        // A new request supersedes the desired symbol, but the old unnumbered
        // completion can never select an old ticker.
        manualChartSymbol=symbol;WorkspaceResolved=null;
        if(manualChartContracts.TryGetValue(symbol,out var known)){
            manualChartSymbol=null;WorkspaceResolved=known;WorkspaceLookupStatus="Resolved "+known.Symbol;WorkspaceLookupRevision++;return;
        }
        WorkspaceLookupStatus="Resolving "+symbol+" through IBKR";WorkspaceLookupRevision++;
    }
    public void CancelWorkspaceLookup(){manualChartSymbol=null;WorkspaceResolved=null;WorkspaceLookupStatus="";WorkspaceLookupRevision++;}
    string? manualChartLookupSymbol;
    void EndWorkspaceLookup(int id,bool success)
    {
        if(id!=manualChartLookupId)return;
        var symbol=manualChartLookupSymbol;manualChartLookupId=0;manualChartLookupSymbol=null;
        var matches=manualChartMatches.DistinctBy(x=>x.ConId).ToArray();manualChartMatches.Clear();
        if(success&&matches.Length==1&&symbol!=null)manualChartContracts[symbol]=matches[0];
        if(manualChartSymbol!=symbol)return; // superseded or closed
        manualChartSymbol=null;WorkspaceResolved=success&&matches.Length==1?matches[0]:null;
        WorkspaceLookupStatus=WorkspaceResolved!=null?"Resolved "+WorkspaceResolved.Symbol:
            matches.Length>1?"Ambiguous ticker — multiple IBKR contracts; no ticker selected":"No matching SMART/USD stock or ETF contract";
        WorkspaceLookupRevision++;
        log.Write(WorkspaceResolved==null?"WARN":"INFO","MainChart lookup "+symbol+" | "+WorkspaceLookupStatus);
    }
    public void BeginWorkspaceHistory(WorkspaceContract contract,DateTimeOffset cutoff,bool historical)
    {
        StopWorkspaceHistory();workspaceHistoryTarget=contract;workspaceHistoryCutoff=cutoff;workspaceHistoryHistorical=historical;
        workspaceHistoryNext=DateTimeOffset.MinValue;WorkspaceHistoryStatus="Checking shared candle cache";WorkspaceHistoryRevision++;
    }
    public void RefreshWorkspaceHistory(){if(workspaceHistoryTarget!=null&&workspaceHistoryId==0&&workspaceHistoryKinds.Count==0)workspaceHistoryNext=DateTimeOffset.MinValue;}
    public void StopWorkspaceHistory()
    {
        if(workspaceHistoryId>0)EndWorkspaceHistory(workspaceHistoryId,false);
        workspaceHistoryTarget=null;workspaceHistoryKinds.Clear();workspaceHistoryNext=DateTimeOffset.MaxValue;
        WorkspaceHistoryStatus="";WorkspaceHistoryRevision++;
    }
    void EndWorkspaceHistory(int id,bool success)
    {
        if(id!=workspaceHistoryId||workspaceHistoryTarget is not { } contract)return;
        int kind=workspaceHistoryKind;int count=workspaceHistoryBars.Count;
        workspaceHistoryId=0;
        try{
            if(workspaceHistoryHistorical)candles.CompleteHistorical(contract.ConId,workspaceHistoryRequestCutoff,kind,workspaceHistoryBars,success);
            else candles.Complete(contract.ConId,kind==0,workspaceHistoryBars,DateTimeOffset.UtcNow,success);
        }catch(Exception ex){success=false;log.Write("WARN","MainChart cache: "+ex.Message);}
        workspaceHistoryBars.Clear();
        if(!success){ExpectCancel(id);try{ib.CancelHistory(id);}catch{}}
        // No scanner plan should assume the pre-chart cache is still current.
        snapshotPlans.Remove((contract.ConId,kind));
        
        WorkspaceHistoryStatus=$"{contract.Symbol} {(kind==0?"daily":"1m")}: {(success?$"{count} received":"failed / timeout")}";
        WorkspaceHistoryRevision++;
        log.Write(success?"INFO":"WARN","MAINCHART HISTORY | "+WorkspaceHistoryStatus);
    }
    void PumpWorkspaceHistory(DateTimeOffset now)
    {
        int timeout=config.Int("Discovery","HistoryTimeoutSeconds",60);
        if(manualChartLookupId>0&&now-manualChartLookupStarted>TimeSpan.FromSeconds(Math.Min(30,timeout)))EndWorkspaceLookup(manualChartLookupId,false);
        if(workspaceHistoryId>0&&now-workspaceHistoryStarted>TimeSpan.FromSeconds(timeout))EndWorkspaceHistory(workspaceHistoryId,false);
        if(!ApiConnected||!ib.Ready)return;
        // Critical scanner work retains priority; chart work consumes a shared
        // pacing slot only when no scanner or Market View request is active.
        if(EtfInFlight>0||now<nextRequest||now<historyBackoff||historyStarted.Count+snapshots.Count+WorkspaceHistoryInFlight>=InitialLimit)return;
        if(manualChartSymbol!=null&&manualChartLookupId==0){
            int id=Id();manualChartLookupId=id;manualChartLookupSymbol=manualChartSymbol;manualChartLookupStarted=now;manualChartMatches.Clear();
            nextRequest=now.AddMilliseconds(PacingMs);
            try{ib.LookupEtf(id,manualChartSymbol);}catch(Exception ex){log.Write("WARN","MainChart lookup: "+ex.GetBaseException().Message);EndWorkspaceLookup(id,false);}
            return;
        }
        if(Cycling||workspaceHistoryTarget is not { } contract||workspaceHistoryId>0){if(Cycling&&workspaceHistoryTarget!=null&&workspaceHistoryId==0&&now>=workspaceHistoryNext)WorkspaceHistoryStatus="Waiting for current scanner cycle — cached candles shown if available";return;}
        if(workspaceHistoryHistorical!=HistoricalMode||workspaceHistoryHistorical&&workspaceHistoryCutoff!=EffectiveTime){StopWorkspaceHistory();return;}
        var reference=workspaceHistoryHistorical?workspaceHistoryCutoff:now;
        if(workspaceHistoryKinds.Count==0){
            if(now<workspaceHistoryNext)return;
            foreach(int kind in new[]{1,0}){
                bool need=workspaceHistoryHistorical?candles.HistoricalNeeds(contract.ConId,reference,kind,config):candles.Needs(contract.ConId,kind==0,reference);
                if(need)workspaceHistoryKinds.Enqueue(kind);
            }
            // Only one pass each minute; a backdate is evaluated once until refresh.
            workspaceHistoryNext=workspaceHistoryHistorical?DateTimeOffset.MaxValue:now.AddMinutes(1);
            if(workspaceHistoryKinds.Count==0){WorkspaceHistoryStatus="Shared candle cache ready";WorkspaceHistoryRevision++;return;}
        }
        int nextKind=workspaceHistoryKinds.Dequeue();bool daily=nextKind==0;
        string duration=workspaceHistoryHistorical?(daily?"45 D":"1 D"):candles.Duration(contract.ConId,daily,reference,true);
        workspaceHistoryId=Id();workspaceHistoryKind=nextKind;workspaceHistoryStarted=now;workspaceHistoryRequestCutoff=reference;workspaceHistoryBars.Clear();
        nextRequest=now.AddMilliseconds(PacingMs);
        WorkspaceHistoryStatus=$"Loading {contract.Symbol} {(daily?"daily":"1m")} candles | {duration}";WorkspaceHistoryRevision++;
        try{
            if(workspaceHistoryHistorical)ib.HistoricalSnapshot(workspaceHistoryId,contract.Contract,duration,nextKind,reference);
            else ib.SnapshotHistory(workspaceHistoryId,contract.Contract,duration,daily);
            log.Write("INFO","MAINCHART HISTORY | "+WorkspaceHistoryStatus);
        }catch(Exception ex){log.Write("WARN","MainChart history: "+ex.GetBaseException().Message);EndWorkspaceHistory(workspaceHistoryId,false);}
    }
    bool HandleWorkspaceHistoryEvent(string name,object?[] a)
    {
        if(a.Length==0||name is not ("contractDetails" or "contractDetailsEnd" or "historicalData" or "historicalDataEnd"))return false;
        int id=Convert.ToInt32(a[0]);
        if(id==manualChartLookupId&&id>0){
            if(name=="contractDetails"&&a.Length>=2&&Property(a[1],"Contract") is { } contract){
                string symbol=Str(contract,"Symbol");
                if(Int(contract,"ConId")>0&&Str(contract,"SecType")=="STK"&&Str(contract,"Currency")=="USD"&&
                   string.Equals(symbol,manualChartLookupSymbol,StringComparison.OrdinalIgnoreCase))
                    manualChartMatches.Add(new(Int(contract,"ConId"),symbol,contract));
            }
            if(name=="contractDetailsEnd")EndWorkspaceLookup(id,true);
            return true;
        }
        if(id==workspaceHistoryId&&id>0){
            if(name=="historicalData"&&a.Length>=2&&V2History.Parse(a[1]!,workspaceHistoryKind==0,config.Num("Volume","HistoricalVolumeMultiplier",1)) is { } b)workspaceHistoryBars.Add(b);
            if(name=="historicalDataEnd")EndWorkspaceHistory(id,true);
            return true;
        }
        return false;
    }
}
