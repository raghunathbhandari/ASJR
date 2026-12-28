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
    string? attemptedDate;
    Stopwatch? priorClock;
    public DateTimeOffset? PriorLastScan{get;private set;}
    public double? PriorSeconds{get;private set;}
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
            log.Write("INFO",$"MARKET VIEW | Yahoo seasonality | {attemptedDate} | {Status} | {PriorSeconds:0.00}s");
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
        Status="Loading Yahoo seasonality and streak history…";Revision++;
        priorClock=Stopwatch.StartNew();
        running=Task.Run(()=>Fetch(python,date,seconds,stop.Token));
    }
    async Task<MarketSnapshot> Fetch(string python,string date,int seconds,CancellationToken token)
    {
        var clock=Stopwatch.StartNew();
        string raw=await RunPython(python,date,seconds,token,["--seasonality-only"]);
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
