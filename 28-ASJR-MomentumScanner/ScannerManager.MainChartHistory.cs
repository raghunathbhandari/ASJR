namespace ASJR.Scanner;

// Manual MainChart lookup and minute/daily history on the existing connection.
// The same conId-keyed CandleCacheV2 serves scanner and chart. No historical ticks.
internal sealed partial class ScannerManager
{
    readonly Dictionary<string,WorkspaceContract> manualChartContracts=new(StringComparer.OrdinalIgnoreCase);
    internal sealed class WorkspaceChartHistory
    {
        internal string? WantedSymbol;
        internal DateTimeOffset LookupRequested;
        internal int LookupRevision,HistoryRevision;
        internal string LookupStatus="",HistoryStatus="";
        internal WorkspaceContract? Resolved,Target;
        internal DateTimeOffset Cutoff,Next=DateTimeOffset.MaxValue;
        internal bool Historical;
        internal readonly Queue<int> Kinds=new();
    }
    readonly Dictionary<int,WorkspaceChartHistory> workspaceChartHistory=new();
    internal WorkspaceChartHistory ChartHistory(int slot)
    {
        if(!workspaceChartHistory.TryGetValue(slot,out var state))workspaceChartHistory[slot]=state=new();
        return state;
    }
    int manualChartLookupId,workspaceHistoryId,workspaceHistoryKind,workspaceHistorySlot,lastHistorySlot;
    DateTimeOffset manualChartLookupStarted,workspaceHistoryStarted,workspaceHistoryRequestCutoff;
    string? manualChartLookupSymbol;
    readonly List<WorkspaceContract> manualChartMatches=new();
    readonly List<V2.Candle> workspaceHistoryBars=new();
    int WorkspaceHistoryInFlight=>(manualChartLookupId>0?1:0)+(workspaceHistoryId>0?1:0);

    internal static string? NormalizeWorkspaceSymbol(string? text)
    {
        string s=(text??"").Trim().ToUpperInvariant();
        return s.Length is >0 and <=20&&s.Any(c=>c is >= 'A' and <= 'Z')&&s.All(c=>c is >= 'A' and <= 'Z' or >= '0' and <= '9' or '.' or '-' or ' ')?s:null;
    }
    public void ResolveWorkspaceSymbol(int slot,string text)
    {
        var state=ChartHistory(slot);var symbol=NormalizeWorkspaceSymbol(text);
        if(symbol==null){state.LookupStatus="Enter a US ticker (e.g. ANT, COHR)";state.LookupRevision++;return;}
        if(!ApiConnected){state.LookupStatus="Connect IBKR first";state.LookupRevision++;return;}
        state.WantedSymbol=symbol;state.Resolved=null;state.LookupRequested=DateTimeOffset.UtcNow;
        if(manualChartContracts.TryGetValue(symbol,out var known)){
            state.WantedSymbol=null;state.Resolved=known;state.LookupStatus="Resolved "+known.Symbol;state.LookupRevision++;return;
        }
        state.LookupStatus="Resolving "+symbol+" through IBKR";state.LookupRevision++;
    }
    public void CancelWorkspaceLookup(int slot){
        var state=ChartHistory(slot);state.WantedSymbol=null;state.Resolved=null;state.LookupStatus="";state.LookupRevision++;
    }
    void CancelWorkspaceLookup(){foreach(int slot in workspaceChartHistory.Keys.ToArray())CancelWorkspaceLookup(slot);}
    void EndWorkspaceLookup(int id,bool success)
    {
        if(id!=manualChartLookupId)return;
        var symbol=manualChartLookupSymbol;manualChartLookupId=0;manualChartLookupSymbol=null;
        var matches=manualChartMatches.DistinctBy(x=>x.ConId).ToArray();manualChartMatches.Clear();
        if(success&&matches.Length==1&&symbol!=null)manualChartContracts[symbol]=matches[0];
        foreach(var (slot,state) in workspaceChartHistory.Where(x=>x.Value.WantedSymbol==symbol&&symbol!=null)){
            state.WantedSymbol=null;state.Resolved=success&&matches.Length==1?matches[0]:null;
            state.LookupStatus=state.Resolved!=null?"Resolved "+state.Resolved.Symbol:
                matches.Length>1?"Ambiguous ticker — multiple IBKR contracts; no ticker selected":"No matching SMART/USD stock or ETF contract";
            state.LookupRevision++;
            log.Write(state.Resolved==null?"WARN":"INFO",$"MainChart {slot} lookup {symbol} | {state.LookupStatus}");
        }
    }
    public void BeginWorkspaceHistory(int slot,WorkspaceContract contract,DateTimeOffset cutoff,bool historical)
    {
        StopWorkspaceHistory(slot);var state=ChartHistory(slot);state.Target=contract;state.Cutoff=cutoff;state.Historical=historical;
        state.Next=DateTimeOffset.MinValue;state.HistoryStatus="Checking shared candle cache";state.HistoryRevision++;
    }
    public void RefreshWorkspaceHistory(int slot){
        var state=ChartHistory(slot);if(state.Target!=null&&(workspaceHistoryId==0||workspaceHistorySlot!=slot)&&state.Kinds.Count==0)state.Next=DateTimeOffset.MinValue;
    }
    public void StopWorkspaceHistory(int slot)
    {
        var state=ChartHistory(slot);
        if(workspaceHistoryId>0&&workspaceHistorySlot==slot)EndWorkspaceHistory(workspaceHistoryId,false);
        state.Target=null;state.Kinds.Clear();state.Next=DateTimeOffset.MaxValue;state.HistoryStatus="";state.HistoryRevision++;
    }
    void StopWorkspaceHistory(){foreach(int slot in workspaceChartHistory.Keys.ToArray())StopWorkspaceHistory(slot);}
    void EndWorkspaceHistory(int id,bool success)
    {
        if(id!=workspaceHistoryId||!workspaceChartHistory.TryGetValue(workspaceHistorySlot,out var state)||state.Target is not {} contract)return;
        int slot=workspaceHistorySlot,kind=workspaceHistoryKind,count=workspaceHistoryBars.Count;
        workspaceHistoryId=0;workspaceHistorySlot=0;
        try{
            if(state.Historical)candles.CompleteHistorical(contract.ConId,workspaceHistoryRequestCutoff,kind,workspaceHistoryBars,success);
            else candles.Complete(contract.ConId,kind==0,workspaceHistoryBars,DateTimeOffset.UtcNow,success);
        }catch(Exception ex){success=false;log.Write("WARN","MainChart cache: "+ex.Message);}
        workspaceHistoryBars.Clear();
        if(!success){ExpectCancel(id);try{ib.CancelHistory(id);}catch{}}
        snapshotPlans.Remove((contract.ConId,kind));
        state.HistoryStatus=$"{contract.Symbol} {(kind==0?"daily":"1m")}: {(success?$"{count} received":"failed / timeout")}";
        state.HistoryRevision++;
        // Other windows displaying this contract read the same cache, never another ticker's candles.
        foreach(var peer in workspaceChartHistory.Values.Where(p=>!ReferenceEquals(p,state)&&p.Target?.ConId==contract.ConId))peer.HistoryRevision++;
        log.Write(success?"INFO":"WARN",$"MAINCHART {slot} HISTORY | {state.HistoryStatus}");
    }
    void PumpWorkspaceHistory(DateTimeOffset now)
    {
        int timeout=config.Int("Discovery","HistoryTimeoutSeconds",60);
        if(manualChartLookupId>0&&now-manualChartLookupStarted>TimeSpan.FromSeconds(Math.Min(30,timeout)))EndWorkspaceLookup(manualChartLookupId,false);
        if(workspaceHistoryId>0&&now-workspaceHistoryStarted>TimeSpan.FromSeconds(timeout))EndWorkspaceHistory(workspaceHistoryId,false);
        if(!ApiConnected||!ib.Ready)return;
        if(EtfInFlight>0||now<nextRequest||now<historyBackoff||historyStarted.Count+snapshots.Count+WorkspaceHistoryInFlight>=InitialLimit)return;
        var lookup=workspaceChartHistory.Values.Where(s=>s.WantedSymbol!=null).OrderBy(s=>s.LookupRequested).FirstOrDefault();
        if(lookup?.WantedSymbol is {} wanted&&manualChartLookupId==0){
            int id=Id();manualChartLookupId=id;manualChartLookupSymbol=wanted;manualChartLookupStarted=now;manualChartMatches.Clear();
            nextRequest=now.AddMilliseconds(PacingMs);
            try{ib.LookupEtf(id,wanted);}catch(Exception ex){log.Write("WARN","MainChart lookup: "+ex.GetBaseException().Message);EndWorkspaceLookup(id,false);}
            return;
        }
        if(Cycling){foreach(var state in workspaceChartHistory.Values.Where(s=>s.Target!=null&&now>=s.Next))state.HistoryStatus="Waiting for current scanner cycle — cached candles shown if available";return;}
        if(workspaceHistoryId>0)return;
        // Keep one outstanding historical request with round-robin service for both chart owners.
        foreach(var (slot,state) in workspaceChartHistory.OrderBy(x=>x.Key<=lastHistorySlot?1:0).ThenBy(x=>x.Key)){
            if(state.Target is not {} contract)continue;
            if(state.Historical!=HistoricalMode||state.Historical&&state.Cutoff!=EffectiveTime){StopWorkspaceHistory(slot);continue;}
            var reference=state.Historical?state.Cutoff:now;
            if(state.Kinds.Count==0){
                if(now<state.Next)continue;
                foreach(int kind in new[]{1,0}){
                    bool need=state.Historical?candles.HistoricalNeeds(contract.ConId,reference,kind,config):candles.Needs(contract.ConId,kind==0,reference);
                    if(need)state.Kinds.Enqueue(kind);
                }
                state.Next=state.Historical?DateTimeOffset.MaxValue:now.AddMinutes(1);
                if(state.Kinds.Count==0){state.HistoryStatus="Shared candle cache ready";state.HistoryRevision++;continue;}
            }
            int nextKind=state.Kinds.Dequeue();bool daily=nextKind==0;
            // A peer may already have filled this exact shared cache while this request was queued.
            bool stillNeeded=state.Historical?candles.HistoricalNeeds(contract.ConId,reference,nextKind,config):candles.Needs(contract.ConId,daily,reference);
            if(!stillNeeded){state.HistoryStatus="Shared candle cache ready";state.HistoryRevision++;continue;}
            string duration=state.Historical?(daily?"45 D":"1 D"):candles.Duration(contract.ConId,daily,reference,true);
            workspaceHistoryId=Id();workspaceHistorySlot=slot;lastHistorySlot=slot;workspaceHistoryKind=nextKind;workspaceHistoryStarted=now;workspaceHistoryRequestCutoff=reference;workspaceHistoryBars.Clear();
            nextRequest=now.AddMilliseconds(PacingMs);
            state.HistoryStatus=$"Loading {contract.Symbol} {(daily?"daily":"1m")} candles | {duration}";state.HistoryRevision++;
            try{
                if(state.Historical)ib.HistoricalSnapshot(workspaceHistoryId,contract.Contract,duration,nextKind,reference);
                else ib.SnapshotHistory(workspaceHistoryId,contract.Contract,duration,daily);
                log.Write("INFO",$"MAINCHART {slot} HISTORY | {state.HistoryStatus}");
            }catch(Exception ex){log.Write("WARN","MainChart history: "+ex.GetBaseException().Message);EndWorkspaceHistory(workspaceHistoryId,false);}
            return;
        }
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
