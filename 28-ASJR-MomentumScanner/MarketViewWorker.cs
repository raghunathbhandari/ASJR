using System.Diagnostics;
using System.Globalization;
using System.Text.Json;
namespace ASJR.Scanner;
internal sealed record MarketQuote(string Symbol,string Name,string Group,double? Close,double? ChangePct);
internal sealed record MarketCalendar(string Symbol,string Period,string Bucket,int Samples,double? UpPct,double? DownPct,double? FlatPct,double? Average,string Bias);
internal sealed record MarketStreak(string Symbol,string Side,string Length,string Strength,double? ThresholdPct,int Samples,double? UpPct,double? DownPct,double? FlatPct,double? Average,double? BaselineUpPct,double? BaselineDownPct,string Watch,bool Current);
internal sealed record MarketCurrentStreak(string Symbol,string? Session,string? Side,int Days,double? MovePct,bool Strong,double? ThresholdPct,int Samples,double? UpPct,double? DownPct,double? Average,double? BaselineUpPct,double? BaselineDownPct,string Watch);
internal sealed record MarketSnapshot(string AsOf,string? Session,DateTimeOffset FetchedAt,string Source,MarketQuote[] Rows,MarketCalendar[] Calendar,string[] Errors,MarketStreak[]? Streaks=null,MarketCurrentStreak[]? CurrentStreaks=null,double? ScanSeconds=null);
internal sealed record MarketTodayQuote(string Symbol,string Name,string Group,double? Price,double? ChangePct,DateTimeOffset? At,string State);
internal sealed record MarketTodaySnapshot(string AsOf,string? Session,DateTimeOffset FetchedAt,string Source,MarketTodayQuote[] Rows,string[] Errors,double? ScanSeconds=null);

// Independent, read-only Yahoo worker; never touches IBKR or scanner scheduling.
internal sealed class MarketViewWorker : IDisposable
{
    readonly string cachePath,home;
    readonly AppLog log;
    readonly CancellationTokenSource stop=new();
    Task<MarketSnapshot>? running;
    string? attemptedDate,todayAttempted;
    Task<MarketTodaySnapshot>? todayRunning;
    bool todayPending;
    DateTimeOffset todayNext;
    Stopwatch? priorClock,todayClock;
    public MarketTodaySnapshot? TodaySnapshot{get;private set;}
    public string TodayStatus{get;private set;}="Waiting";
    public bool TodayBusy=>todayRunning!=null||todayPending;
    public DateTimeOffset? PriorLastScan{get;private set;}
    public double? PriorSeconds{get;private set;}
    public DateTimeOffset? TodayLastScan{get;private set;}
    public double? TodaySeconds{get;private set;}
    public string HistoryDirectory=>Path.GetFullPath(Environment.GetEnvironmentVariable("ASJR_MARKET_HISTORY_DIR") is {Length:>0} custom?custom:Path.Combine(home,"MarketHistory","Daily"));
    public MarketSnapshot? Snapshot{get;private set;}
    public string Status{get;private set;}="Waiting";
    public bool Busy=>running!=null;
    public int Revision{get;private set;}
    static readonly JsonSerializerOptions Json=new(){PropertyNameCaseInsensitive=true};
    public MarketViewWorker(string home,AppLog log)
    {
        this.home=home;this.log=log;cachePath=Path.Combine(home,"market-view-cache.json");
        try{if(File.Exists(cachePath))Snapshot=JsonSerializer.Deserialize<MarketSnapshot>(File.ReadAllText(cachePath),Json);}
        catch(Exception ex){log.Write("WARN","Market view cache: "+ex.Message);}
        PriorLastScan=Snapshot?.FetchedAt;PriorSeconds=Snapshot?.ScanSeconds;
    }
    public void Pump(Ini config,bool force=false)
    {
        if(stop.IsCancellationRequested)return;
        if(running is {IsCompleted:true} task){
            running=null;
            PriorLastScan=DateTimeOffset.UtcNow;PriorSeconds=priorClock?.Elapsed.TotalSeconds;
            if(task.IsCompletedSuccessfully){
                var result=task.Result;PriorLastScan=result.FetchedAt;PriorSeconds=result.ScanSeconds;
                // Do not silently replace a good cached session with a total provider failure.
                if(result.Session!=null||Snapshot==null)Snapshot=result;
                Status=result.Session!=null?(result.Errors.Length==0?"Updated":"Updated — some data unavailable"):"Provider returned no previous-session data";
                foreach(string error in result.Errors)log.Write("WARN","Market view: "+error);
            }else{
                Status="Market data unavailable — see Logs";
                log.Write("WARN","Market view: "+(task.Exception?.GetBaseException().Message??"Cancelled"));
            }
            log.Write("INFO",$"MARKET VIEW | Yesterday | {attemptedDate} | {Status} | {PriorSeconds:0.00}s");
            Revision++;
        }
        if(running!=null)return;
        if(!config.Bool("Enrichment","YahooEnabled",true)){
            if(Status!="Yahoo disabled"){Status="Yahoo disabled";Revision++;}
            return;
        }
        string date=Backdate.Day(config);
        if(Snapshot!=null&&Snapshot.AsOf!=date){Snapshot=null;PriorLastScan=null;PriorSeconds=null;Revision++;}
        if(!force&&attemptedDate==date)return;
        if(attemptedDate!=date&&Snapshot?.AsOf!=date){PriorLastScan=null;PriorSeconds=null;}
        attemptedDate=date;
        if(!force&&Snapshot?.AsOf==date&&Snapshot.Session!=null&&Snapshot.Streaks!=null&&Snapshot.CurrentStreaks!=null){Status="Cached for selected US date";Revision++;return;}
        string python=config.Get("Enrichment","PythonExecutable","python");
        int seconds=Math.Max(180,config.Int("Enrichment","YahooTimeoutSeconds",180));
        Status="Loading market calendar and prior session…";Revision++;
        priorClock=Stopwatch.StartNew();
        running=Task.Run(()=>Fetch(python,date,seconds,stop.Token));
    }
    async Task<MarketSnapshot> Fetch(string python,string date,int seconds,CancellationToken token)
    {
        var clock=Stopwatch.StartNew();
        string raw=await RunPython(python,date,seconds,token,[]);
        var snapshot=JsonSerializer.Deserialize<MarketSnapshot>(raw,Json)??throw new InvalidOperationException("Market response empty");
        if(snapshot.AsOf!=date||snapshot.Rows==null||snapshot.Calendar==null||snapshot.Errors==null||snapshot.Streaks==null||snapshot.CurrentStreaks==null)
            throw new InvalidOperationException("Market response missing required fields");
        snapshot=snapshot with{ScanSeconds=clock.Elapsed.TotalSeconds};
        if(snapshot.Session!=null&&date==MarketMath.ET(DateTimeOffset.UtcNow).ToString("yyyy-MM-dd",CultureInfo.InvariantCulture)){
            string tmp=cachePath+".tmp";
            File.WriteAllText(tmp,JsonSerializer.Serialize(snapshot));File.Move(tmp,cachePath,true);
        }
        return snapshot;
    }
    public void PumpToday(Ini config,bool auto,bool force=false)
    {
        if(stop.IsCancellationRequested)return;
        string date=Backdate.Day(config);
        if(todayRunning is {IsCompleted:true} task){
            todayRunning=null;
            TodayLastScan=DateTimeOffset.UtcNow;TodaySeconds=todayClock?.Elapsed.TotalSeconds;
            if(task.IsCompletedSuccessfully){
                var result=task.Result;
                TodaySnapshot=result;TodayLastScan=result.FetchedAt;TodaySeconds=result.ScanSeconds;
                TodayStatus=result.Rows.Any(r=>r.Price.HasValue)?(result.Errors.Length==0?"Updated — Yahoo may be delayed":"Updated — partial availability"):"No candles for selected date";
                foreach(string error in result.Errors)log.Write("WARN","Market view Today: "+error);
            }else{
                TodayStatus="Refresh failed — see Logs; retained data may be stale";
                log.Write("WARN","Market view Today: "+(task.Exception?.GetBaseException().Message??"Cancelled"));
            }
            log.Write("INFO",$"MARKET VIEW | Today | {todayAttempted} | {TodayStatus} | {TodaySeconds:0.00}s");
            todayNext=DateTimeOffset.UtcNow.AddMinutes(5);Revision++;
        }
        if(todayRunning!=null)return;
        if(TodaySnapshot!=null&&TodaySnapshot.AsOf!=date){TodaySnapshot=null;TodayLastScan=null;TodaySeconds=null;Revision++;}
        if(!config.Bool("Enrichment","YahooEnabled",true)){
            todayPending=false;
            if(TodayStatus!="Yahoo disabled"){TodayStatus="Yahoo disabled";Revision++;}
            return;
        }
        if(force||todayAttempted!=date||auto&&!Backdate.Enabled(config)&&DateTimeOffset.UtcNow>=todayNext)todayPending=true;
        if(!todayPending)return;
        // Prior daily worker supplies the common reference closes. Avoid competing Yahoo jobs.
        if(Busy){if(TodayStatus!="Waiting for previous-session data"){TodayStatus="Waiting for previous-session data";Revision++;}return;}
        todayPending=false;
        if(todayAttempted!=date){TodayLastScan=null;TodaySeconds=null;}
        todayAttempted=date;
        var start=MarketMath.DayStart(DateTime.ParseExact(date,"yyyy-MM-dd",CultureInfo.InvariantCulture));
        var cutoff=Backdate.Now(config);
        if(cutoff==MarketMath.DayStart(start.Date.AddDays(1)).AddTicks(-1))cutoff=cutoff.AddTicks(1);
        var args=new[]{"--today","--day-start",start.ToUniversalTime().ToString("O"),"--cutoff",cutoff.ToUniversalTime().ToString("O")};
        string python=config.Get("Enrichment","PythonExecutable","python");
        int seconds=Math.Max(180,config.Int("Enrichment","YahooTimeoutSeconds",180));
        TodayStatus="Loading available 1-minute candles…";Revision++;
        todayClock=Stopwatch.StartNew();
        todayRunning=Task.Run(async()=>{
            var clock=Stopwatch.StartNew();
            var raw=await RunPython(python,date,seconds,stop.Token,args);
            var result=JsonSerializer.Deserialize<MarketTodaySnapshot>(raw,Json)??throw new InvalidOperationException("Today response empty");
            if(result.AsOf!=date||result.Rows==null||result.Errors==null)throw new InvalidOperationException("Today response missing required fields");
            return result with{ScanSeconds=clock.Elapsed.TotalSeconds};
        });
    }
    async Task<string> RunPython(string python,string date,int seconds,CancellationToken token,string[] args)
    {
        var info=new ProcessStartInfo{FileName=python,UseShellExecute=false,CreateNoWindow=true,
            RedirectStandardOutput=true,RedirectStandardError=true,WorkingDirectory=home};
        info.ArgumentList.Add(Path.Combine(AppContext.BaseDirectory,"market_overview.py"));
        info.ArgumentList.Add("--as-of");info.ArgumentList.Add(date);
        info.ArgumentList.Add("--history-dir");info.ArgumentList.Add(HistoryDirectory);
        foreach(var arg in args)info.ArgumentList.Add(arg);
        using var timeout=CancellationTokenSource.CreateLinkedTokenSource(token);
        timeout.CancelAfter(TimeSpan.FromSeconds(seconds));
        using var process=new Process{StartInfo=info};
        timeout.Token.ThrowIfCancellationRequested();
        process.Start();
        try{
            var output=process.StandardOutput.ReadToEndAsync(timeout.Token);
            var errors=process.StandardError.ReadToEndAsync(timeout.Token);
            await process.WaitForExitAsync(timeout.Token);
            string raw=await output;string err=await errors;
            if(process.ExitCode!=0)throw new InvalidOperationException($"Python exit {process.ExitCode}: {err.Trim()}");
            return raw;
        }finally{try{if(!process.HasExited)process.Kill(true);}catch{}}
    }
    public void Dispose(){stop.Cancel();}
}
