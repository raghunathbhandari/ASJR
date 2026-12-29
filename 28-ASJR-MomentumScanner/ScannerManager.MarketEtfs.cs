using System.Globalization;
namespace ASJR.Scanner;

internal sealed record MarketEtf(string Symbol,string Name,string Group);
internal sealed record MarketPriorSnapshot(string AsOf,string? Session,DateTimeOffset FetchedAt,MarketQuote[] Rows,double ScanSeconds);
internal static class MarketEtfMath
{
    public static readonly MarketEtf[] Instruments=[
        new("SPY","S&P 500","Index ETF"),new("QQQ","Nasdaq-100","Index ETF"),new("DIA","Dow Jones","Index ETF"),new("IWM","Russell 2000","Index ETF"),
        new("XLB","Materials","Sector"),new("XLC","Communication","Sector"),new("XLE","Energy","Sector"),new("XLF","Financials","Sector"),
        new("XLI","Industrials","Sector"),new("XLK","Technology","Sector"),new("XLP","Consumer Staples","Sector"),new("XLRE","Real Estate","Sector"),
        new("XLU","Utilities","Sector"),new("XLV","Health Care","Sector"),new("XLY","Consumer Discretionary","Sector"),
        new("SMH","Semiconductors","Industry"),new("IGV","Software","Industry")];
    public static V2.Candle[] Daily(IEnumerable<V2.Candle> bars,DateTime day)=>bars.Where(b=>V2History.Valid(b)&&b.At.UtcDateTime.Date<day.Date).OrderBy(b=>b.At).ToArray();
    public static double? Close(IEnumerable<V2.Candle> bars,DateTime? session)=>session.HasValue?bars.LastOrDefault(b=>V2History.Valid(b)&&b.At.UtcDateTime.Date==session.Value.Date)?.Close:null;
    public static double? Change(double? price,double? baseline)=>price is >0&&baseline is >0?100*(price.Value/baseline.Value-1):null;
    public static V2.Candle? Last(IEnumerable<V2.Candle> bars,DateTimeOffset cutoff)=>MarketMath.DayCandles(bars,MarketMath.ET(cutoff).Date,cutoff).LastOrDefault();
}

internal sealed partial class ScannerManager
{
    // Contract details are resolved once per connection, never guessed. All
    // history uses the same V2History instance, request IDs and pacing clock.
    readonly Dictionary<string,Stock> etfContracts=new(StringComparer.Ordinal);
    readonly Dictionary<int,(string Symbol,DateTimeOffset Started,List<Stock> Matches)> etfLookups=new();
    readonly Dictionary<int,(Stock Stock,int Kind,DateTimeOffset Started,DateTimeOffset Cutoff,bool Historical,List<V2.Candle> Bars)> etfHistory=new();
    readonly HashSet<string> etfLookupFailed=new();
    readonly HashSet<(string Symbol,int Kind)> etfDone=new(),etfFailed=new(),etfFetched=new();
    string? etfDate,etfTodayAttempt,etfPriorAttempt;
    DateTimeOffset etfCutoff,etfNext;
    DateTimeOffset? etfTodayStart,etfPriorStart;
    public MarketTodaySnapshot? EtfToday{get;private set;}
    public MarketPriorSnapshot? EtfPrior{get;private set;}
    public bool EtfTodayBusy=>etfTodayStart.HasValue;
    public bool EtfPriorBusy=>etfPriorStart.HasValue;
    public string EtfTodayStatus{get;private set;}="Waiting for IBKR";
    public string EtfPriorStatus{get;private set;}="Waiting for IBKR";
    public int EtfRevision{get;private set;}
    int EtfInFlight=>etfHistory.Count+etfLookups.Count;
    bool EtfBusy=>EtfTodayBusy||EtfPriorBusy;

    public void ScheduleEtfs(bool auto,bool today=false,bool prior=false)
    {
        if(!ApiConnected)return;
        string date=Backdate.Day(config);
        if(etfDate!=date){
            CancelEtfs();etfDate=date;etfTodayAttempt=null;etfPriorAttempt=null;
            EtfToday=null;EtfPrior=null;EtfRevision++;
        }
        bool startToday=!EtfTodayBusy&&(today||etfTodayAttempt!=date||auto&&!HistoricalMode&&DateTimeOffset.UtcNow>=etfNext);
        bool startPrior=!EtfPriorBusy&&(prior||etfPriorAttempt!=date);
        if(!startToday&&!startPrior)return;
        if(!EtfBusy){
            etfDone.Clear();etfFailed.Clear();etfFetched.Clear();etfLookupFailed.Clear();
            etfCutoff=Backdate.Now(config);
        }else{
            // Joining an existing scan shares its daily results; a newly
            // requested Today refresh must evaluate minutes again.
            if(startToday){etfDone.RemoveWhere(x=>x.Kind==1);etfFailed.RemoveWhere(x=>x.Kind==1);etfFetched.RemoveWhere(x=>x.Kind==1);}
        }
        var now=DateTimeOffset.UtcNow;
        if(startToday){etfTodayStart=now;etfTodayAttempt=date;EtfTodayStatus="Queued — IBKR candles";}
        if(startPrior){etfPriorStart=now;etfPriorAttempt=date;EtfPriorStatus="Queued — IBKR daily candles";}
        EtfRevision++;
    }
    void StopEtfs()
    {
        CancelEtfs();
        etfDate=etfTodayAttempt=etfPriorAttempt=Backdate.Day(config);
        etfNext=DateTimeOffset.MinValue;
        EtfTodayStatus=EtfPriorStatus="Stopped — last results retained";EtfRevision++;
    }
    void CancelEtfs()
    {
        foreach(int id in etfHistory.Keys.ToArray())EndEtfHistory(id,false);
        etfLookups.Clear();etfTodayStart=null;etfPriorStart=null;
        etfDone.Clear();etfFailed.Clear();etfFetched.Clear();etfLookupFailed.Clear();
    }
    static Stock? EtfStock(object contract,string symbol)
    {
        dynamic c=contract;
        if((string)c.Symbol!=symbol||(string)c.SecType!="STK"||(string)c.Currency!="USD"||(int)c.ConId<=0)return null;
        return new(){ConId=(int)c.ConId,Symbol=symbol,Contract=contract};
    }
    void EtfContractDetails(int id,object details)
    {
        if(!etfLookups.TryGetValue(id,out var lookup))return;
        dynamic d=details;
        if(EtfStock((object)d.Contract,lookup.Symbol) is { } stock)lookup.Matches.Add(stock);
    }
    void EndEtfLookup(int id,bool success)
    {
        if(!etfLookups.Remove(id,out var p))return;
        var matches=p.Matches.DistinctBy(s=>s.ConId).ToArray();
        if(success&&matches.Length==1)etfContracts[p.Symbol]=matches[0];
        else{etfLookupFailed.Add(p.Symbol);log.Write("WARN",$"Market ETF {p.Symbol}: contract unavailable or ambiguous ({matches.Length} matches)");}
        EtfRevision++;
    }
    void EndEtfHistory(int id,bool success)
    {
        if(!etfHistory.Remove(id,out var p))return;
        var key=(p.Stock.Symbol,p.Kind);
        etfDone.Add(key);
        if(success&&p.Bars.Count>0)etfFetched.Add(key);else etfFailed.Add(key);
        try{
            if(p.Historical)candles.CompleteHistorical(p.Stock.ConId,p.Cutoff,p.Kind,p.Bars,success);
            else candles.Complete(p.Stock.ConId,p.Kind==0,p.Bars,DateTimeOffset.UtcNow,success);
        }catch(Exception ex){etfFailed.Add(key);log.Write("WARN","ETF cache: "+ex.Message);}
        if(!success){ExpectCancel(id);try{ib.CancelHistory(id);}catch{}}
        // If discovery started while an ETF request was in flight, discard
        // its pre-request plan so it can see the newly shared cache.
        snapshotPlans.Remove((p.Stock.ConId,p.Kind));
        log.Write("INFO",$"MARKET ETF | {p.Stock.Symbol} | {(p.Kind==0?"daily":"1m")} | {(success?"completed":"failed")} | {p.Bars.Count} bars");
        EtfRevision++;
    }
    void PumpEtfs(DateTimeOffset now)
    {
        var timeout=TimeSpan.FromSeconds(config.Int("Discovery","HistoryTimeoutSeconds",60));
        foreach(var p in etfHistory.ToArray())if(now-p.Value.Started>timeout)EndEtfHistory(p.Key,false);
        foreach(var p in etfLookups.ToArray())if(now-p.Value.Started>timeout)EndEtfLookup(p.Key,false);
        if(!EtfBusy)return;
        if(etfDate!=Backdate.Day(config)){CancelEtfs();return;}
        // Do not let a market overview slow the momentum discovery/analysis.
        // In-flight requests finish and are shared; no new market requests
        // are dispatched during a scanner cycle.
        void Status(string todayStatus,string priorStatus){
            if(EtfTodayBusy&&EtfTodayStatus!=todayStatus){EtfTodayStatus=todayStatus;EtfRevision++;}
            if(EtfPriorBusy&&EtfPriorStatus!=priorStatus){EtfPriorStatus=priorStatus;EtfRevision++;}
        }
        if(Cycling||WorkspaceHistoryInFlight>0){Status("Waiting for scanner / chart requests","Waiting for scanner / chart requests");return;}
        Status("Loading IBKR 1m / daily","Loading IBKR daily");
        int free=InitialLimit-historyStarted.Count-snapshots.Count-EtfInFlight;
        bool minutePhase=EtfTodayBusy&&!EtfPriorBusy;
        foreach(var etf in MarketEtfMath.Instruments){
            if(etfLookupFailed.Contains(etf.Symbol)){
                etfDone.Add((etf.Symbol,0));etfDone.Add((etf.Symbol,1));continue;
            }
            if(!etfContracts.TryGetValue(etf.Symbol,out var stock)){
                var matches=stocks.Values.Where(s=>s.Symbol==etf.Symbol).Select(s=>EtfStock(s.Contract,etf.Symbol)).Where(s=>s!=null).ToArray();
                if(matches.Length==1)etfContracts[etf.Symbol]=stock=matches[0]!;
                else{
                    if(!etfLookups.Values.Any(x=>x.Symbol==etf.Symbol)&&free>0&&now>=nextRequest&&now>=historyBackoff){
                        int id=Id();etfLookups[id]=(etf.Symbol,now,new());
                        try{ib.LookupEtf(id,etf.Symbol);}catch(Exception ex){log.Write("WARN","ETF lookup: "+ex.Message);EndEtfLookup(id,false);}
                        nextRequest=now.AddMilliseconds(PacingMs);free--;
                    }
                    continue;
                }
            }
            // Daily first, because both tabs use the same regular-session baseline.
            foreach(int kind in minutePhase?new[]{0,1}:new[]{0}){
                var key=(etf.Symbol,kind);
                if(etfDone.Contains(key)||etfHistory.Values.Any(p=>p.Stock.Symbol==etf.Symbol&&p.Kind==kind))continue;
                var reference=HistoricalMode?etfCutoff:now;
                bool need=HistoricalMode?candles.HistoricalNeeds(stock.ConId,reference,kind,config):candles.Needs(stock.ConId,kind==0,reference);
                if(!need){etfDone.Add(key);continue;}
                if(free<=0||now<nextRequest||now<historyBackoff)continue;
                string duration=HistoricalMode?(kind==0?"45 D":"1 D"):candles.Duration(stock.ConId,kind==0,reference,true);
                int id=Id();etfHistory[id]=(stock,kind,now,reference,HistoricalMode,new());
                try{
                    if(HistoricalMode)ib.HistoricalSnapshot(id,stock.Contract,duration,kind,reference);
                    else ib.SnapshotHistory(id,stock.Contract,duration,kind==0);
                }catch(Exception ex){log.Write("WARN","ETF history request: "+ex.Message);EndEtfHistory(id,false);}
                nextRequest=now.AddMilliseconds(PacingMs);free--;
            }
        }
        bool dailyReady=MarketEtfMath.Instruments.All(x=>etfDone.Contains((x.Symbol,0)));
        if(!dailyReady)return;
        if(EtfPriorBusy)PublishEtfs(false,now);
        if(EtfTodayBusy&&MarketEtfMath.Instruments.All(x=>etfDone.Contains((x.Symbol,1))))PublishEtfs(true,now);
    }
    void PublishEtfs(bool today,DateTimeOffset now)
    {
        var cutoff=HistoricalMode?etfCutoff:now;
        var date=MarketMath.ET(cutoff).Date;
        var day=etfDate!;
        V2.Candle[] Bars(string symbol,bool daily)=>etfContracts.TryGetValue(symbol,out var s)?candles.Get(s.ConId,daily).Values.ToArray():[];
        var spy=MarketEtfMath.Daily(Bars("SPY",true),date);
        DateTime? prior=spy.LastOrDefault()?.At.UtcDateTime.Date;
        DateTime? earlier=spy.Length>=2?spy[^2].At.UtcDateTime.Date:null;
        if(today){
            var rows=MarketEtfMath.Instruments.Select(x=>{
                var last=MarketEtfMath.Last(Bars(x.Symbol,false),cutoff);
                var prev=MarketEtfMath.Close(Bars(x.Symbol,true),prior);
                string state=last==null?"Unavailable":etfFailed.Contains((x.Symbol,1))?"IBKR cached":etfFetched.Contains((x.Symbol,1))?"IBKR":"IBKR cache";
                return new MarketTodayQuote(x.Symbol,x.Name,x.Group,last?.Close,MarketEtfMath.Change(last?.Close,prev),last?.At,state);
            }).ToArray();
            double seconds=(now-etfTodayStart!.Value).TotalSeconds;
            EtfToday=new(day,prior?.ToString("yyyy-MM-dd",CultureInfo.InvariantCulture),now,"IBKR",rows,[],seconds);
            EtfTodayStatus=$"IBKR | {rows.Count(r=>r.Price.HasValue)}/{rows.Length} prices | {rows.Count(r=>r.ChangePct.HasValue)}/{rows.Length} changes | completed candles";
            etfTodayStart=null;etfNext=now.AddMinutes(5);
            log.Write("INFO",$"MARKET VIEW | Today | {day} | {EtfTodayStatus} | history responses {etfFetched.Count} | failed/empty {etfFailed.Count} | {seconds:0.00}s");
        }else{
            var rows=MarketEtfMath.Instruments.Select(x=>{
                var bars=Bars(x.Symbol,true);var close=MarketEtfMath.Close(bars,prior);
                return new MarketQuote(x.Symbol,x.Name,x.Group,close,MarketEtfMath.Change(close,MarketEtfMath.Close(bars,earlier)));
            }).ToArray();
            double seconds=(now-etfPriorStart!.Value).TotalSeconds;
            EtfPrior=new(day,prior?.ToString("yyyy-MM-dd",CultureInfo.InvariantCulture),now,rows,seconds);
            EtfPriorStatus=$"IBKR | {rows.Count(r=>r.Close.HasValue)}/{rows.Length} closes"+(etfFailed.Any(x=>x.Kind==0)?" | some requests unavailable; cached closes where available":"");
            etfPriorStart=null;
            log.Write("INFO",$"MARKET VIEW | Yesterday | {day} | {EtfPriorStatus} | history responses {etfFetched.Count} | failed/empty {etfFailed.Count} | {seconds:0.00}s");
        }
        EtfRevision++;
    }
}
