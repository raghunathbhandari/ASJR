namespace ASJR.Scanner;

internal sealed partial class ScannerManager
{
    // Reuse the existing exact-contract lookup queue; this slot never owns a
    // chart, quote feed, order, or historical workspace subscription.
    const int LocationLookupSlot=-68;
    bool locationCycle,locationDiscoveryReady;
    string[] fixedForCycle=[];
    string? fixedResolving;
    readonly Dictionary<string,WorkspaceContract> fixedResolved=new(StringComparer.OrdinalIgnoreCase);
    readonly Dictionary<string,string> fixedFailures=new(StringComparer.OrdinalIgnoreCase);
    readonly Dictionary<int,LocationScanner.Result> locationResults=new();
    readonly HashSet<(int Id,DateTime Date)> locationPriorChecked=new();
    readonly Dictionary<string,int> locationContracts=new(StringComparer.OrdinalIgnoreCase);
    string[] locationSymbols=[];
    internal sealed record LocationRow(string Symbol,bool Fixed,LocationScanner.Result? Result,string Status);
    internal LocationRow[] LocationRows()
    {
        var fixedNow=LocationScanner.Fixed(config);
        return LocationScanner.Merge(locationSymbols,fixedNow).Select(s=>{
            int id=locationContracts.GetValueOrDefault(s);
            var result=locationResults.GetValueOrDefault(id);
            string status=!ApiConnected?"Disconnected":fixedFailures.GetValueOrDefault(s)??(result?.Status??(id==0?"Waiting for discovery":stocks.ContainsKey(id)?"Collecting candles":"Data limit / awaiting next scan"));
            if(result?.AsOf is DateTimeOffset stamp&&!HistoricalMode&&DateTimeOffset.UtcNow-stamp>TimeSpan.FromMinutes(10)&&!status.Contains("Stale candle"))status="Stale candle / "+status;
            return new LocationRow(s,fixedNow.Contains(s,StringComparer.OrdinalIgnoreCase),ApiConnected?result:null,status);
        }).ToArray();
    }
    void BeginLocationCycle(bool full)
    {
        locationCycle=full;locationDiscoveryReady=!full;
        CancelWorkspaceLookup(LocationLookupSlot);fixedResolving=null;
        if(!full)return;
        fixedForCycle=LocationScanner.Fixed(config);fixedResolved.Clear();fixedFailures.Clear();locationResults.Clear();locationContracts.Clear();
        locationSymbols=fixedForCycle.ToArray();
        locationPriorChecked.RemoveWhere(x=>x.Date!=MarketMath.ET(effectiveTime).Date);
    }
    bool LocationPriorNeeds(int id,DateTimeOffset cutoff)
    {
        if(!locationCycle||!locationContracts.Values.Contains(id)||locationPriorChecked.Contains((id,MarketMath.ET(cutoff).Date)))return false;
        var previous=candles.Get(id,true).Values.LastOrDefault(b=>V2History.Valid(b)&&b.At.UtcDateTime.Date<MarketMath.ET(cutoff).Date);
        if(previous==null)return true;
        var day=previous.At.UtcDateTime.Date;
        var observed=MarketMath.DayCandles(candles.Get(id,false).Values,day,cutoff,true);
        int expected=(int)((MarketMath.RegularCloseHour(day)-9.5)*60);
        return observed.Length!=expected;
    }
    void PumpLocationDiscovery()
    {
        if(!locationCycle||locationDiscoveryReady||scans.Count!=0)return;
        var discovered=LocationScanner.Sources.Where(currentRaw.Contains).Where(results.ContainsKey).SelectMany(k=>results[k]).ToArray();
        locationSymbols=LocationScanner.Merge(discovered.Select(x=>x.Symbol),fixedForCycle);
        if(fixedResolving is {} waiting){
            var lookup=ChartHistory(LocationLookupSlot);
            if(lookup.WantedSymbol!=null)return;
            if(lookup.Resolved is {} resolved)fixedResolved[waiting]=resolved;
            else fixedFailures[waiting]=lookup.LookupStatus;
            fixedResolving=null;Revision++;
        }
        foreach(string symbol in fixedForCycle){
            if(fixedResolved.ContainsKey(symbol)||fixedFailures.ContainsKey(symbol))continue;
            var matched=discovered.Where(x=>string.Equals(x.Symbol,symbol,StringComparison.OrdinalIgnoreCase)).DistinctBy(x=>x.ConId).ToArray();
            if(matched.Length==1){var x=matched[0];fixedResolved[symbol]=new(x.ConId,x.Symbol,x.Contract);continue;}
            if(matched.Length>1){fixedFailures[symbol]="Ambiguous ticker";continue;}
            var known=WorkspaceContracts().Where(x=>string.Equals(x.Symbol,symbol,StringComparison.OrdinalIgnoreCase)).ToArray();
            if(known.Length==1){fixedResolved[symbol]=known[0];continue;}
            fixedResolving=symbol;ResolveWorkspaceSymbol(LocationLookupSlot,symbol);return;
        }
        foreach(var g in discovered.GroupBy(x=>x.Symbol,StringComparer.OrdinalIgnoreCase)){
            var matches=g.DistinctBy(x=>x.ConId).ToArray();
            if(matches.Length==1)locationContracts[g.Key]=matches[0].ConId;
            else fixedFailures[g.Key]="Ambiguous ticker";
        }
        foreach(var pair in fixedResolved)locationContracts[pair.Key]=pair.Value.ConId;
        locationDiscoveryReady=true;Reconcile();Revision++;
        log.Write("INFO",$"LOCATION | {locationSymbols.Length} unique symbols | {fixedForCycle.Length} fixed | {fixedFailures.Count} unresolved");
    }
}
