using System.Collections.Concurrent;
using System.Diagnostics;
using System.Globalization;
using System.Text.Json;
namespace ASJR.Scanner;

internal sealed record YahooHeadline(string? Title,string? Url,string? Source,DateTimeOffset? Published,double? Sentiment);
internal sealed record YahooResult(string Symbol,double? Sentiment,string? Label,DateTimeOffset? NewsAt,DateTimeOffset? NewsChecked,YahooHeadline[]? Headlines,
    double? RevenueGrowth,string? RevenuePeriod,string? RevenueSource,DateTimeOffset? FinancialChecked,
    double? EarningsAvg,string? EarningsDate,double? EpsActual,double? EpsEstimate,double? EpsSurprise,string? EpsQuarter,
    DateTimeOffset? EarningsChecked,string? Sector,string? SectorETF,double? NetIncome,string? Error,string? NewsStatus,string? FinancialStatus,string? EarningsStatus,string? QuoteType,
    double? QuarterlyRevenue=null,string? QuarterlyRevenuePeriod=null,string? FinancialCurrency=null);

internal sealed class YahooWorker : IDisposable
{
    readonly string home;
    readonly AppLog log;
    readonly ScanHistory history;
    readonly CancellationTokenSource stop=new();
    readonly ConcurrentDictionary<string,YahooResult> results=new(StringComparer.OrdinalIgnoreCase);
    readonly ConcurrentQueue<(string Level,string Message)> messages=new();
    readonly Dictionary<string,DateTimeOffset> attempted=new(StringComparer.OrdinalIgnoreCase);
    readonly object processLock=new();
    readonly JsonSerializerOptions json=new(){PropertyNameCaseInsensitive=true};
    Process? child;
    Task? running;
    int revision;
    volatile bool lastFailed;
    public bool Busy=>running is {IsCompleted:false};
    public int Revision=>Volatile.Read(ref revision);
    public string Status {get;private set;}="Yahoo waiting";
    string CachePath=>Path.Combine(home,"yahoo-enrichment-cache.json");
    string KeywordsPath=>Path.Combine(home,"sentiment-config.json");
    public YahooWorker(string home,AppLog log,ScanHistory history)
    {
        this.home=home;this.log=log;this.history=history;
        try{
            if(!File.Exists(KeywordsPath))File.Copy(Path.Combine(AppContext.BaseDirectory,"sentiment-config.json"),KeywordsPath);
            if(File.Exists(CachePath))
                foreach(var pair in JsonSerializer.Deserialize<Dictionary<string,YahooResult>>(File.ReadAllText(CachePath),json)??new())results[pair.Key]=pair.Value;
        }catch(Exception ex){log.Write("WARN","Yahoo cache/config: "+ex.Message);}
    }
    public YahooResult? Find(string ticker)=>results.TryGetValue(ticker,out var result)?result:null;
    public void Pump(Ini config,IEnumerable<string> symbols)
    {
        while(messages.TryDequeue(out var msg))log.Write(msg.Level,msg.Message);
        if(stop.IsCancellationRequested)return;
        if(!config.Bool("Enrichment","YahooEnabled",true)){Status="Yahoo disabled";return;}
        var list=symbols.Where(s=>!string.IsNullOrWhiteSpace(s)).Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
        var now=DateTimeOffset.UtcNow;
        int minutes=config.Int("Enrichment","NewsRefreshMinutes",5);
        if(running is {IsCompleted:false}){Status=$"Yahoo fetching | {list.Count(s=>Find(s)?.NewsChecked!=null)} cached news";return;}
        if(list.Length==0){Status="Yahoo waiting for tickers";return;}
        var due=list.Where(s=>!attempted.TryGetValue(s,out var last)||now-last>=TimeSpan.FromMinutes(minutes)).ToArray();
        if(due.Length==0){Status=lastFailed?"Yahoo worker failed / timed out — see Logs":$"Yahoo {list.Count(s=>Find(s)?.NewsChecked!=null)}/{list.Length} checked news";return;}
        foreach(var s in due)attempted[s]=now;
        lastFailed=false;Status=$"Yahoo fetching {due.Length} tickers";
        // Config is immutable while this task runs: Setup replaces the Ini instance.
        running=Task.Run(()=>Run(due,config,stop.Token));
    }
    async Task Run(string[] symbols,Ini c,CancellationToken token)
    {
        int count=0,archived=0;bool archiveFailed=false;
        try{
            var info=new ProcessStartInfo{
                FileName=c.Get("Enrichment","PythonExecutable","python"),UseShellExecute=false,CreateNoWindow=true,
                RedirectStandardOutput=true,RedirectStandardError=true,WorkingDirectory=home
            };
            info.ArgumentList.Add(Path.Combine(AppContext.BaseDirectory,"yahoo_enrichment.py"));
            void Arg(string key,string val){info.ArgumentList.Add(key);info.ArgumentList.Add(val);}
            Arg("--symbols",JsonSerializer.Serialize(symbols));Arg("--cache",CachePath);Arg("--config",KeywordsPath);
            Arg("--workers",c.Int("Enrichment","YahooWorkers",10).ToString(CultureInfo.InvariantCulture));
            Arg("--news-minutes",c.Int("Enrichment","NewsRefreshMinutes",5).ToString(CultureInfo.InvariantCulture));
            Arg("--earnings-minutes",c.Int("Enrichment","EarningsRefreshMinutes",60).ToString(CultureInfo.InvariantCulture));
            Arg("--financial-minutes",c.Int("Enrichment","FinancialRefreshMinutes",1440).ToString(CultureInfo.InvariantCulture));
            Arg("--news-age",c.Int("Enrichment","MaxNewsAgeHours",24).ToString(CultureInfo.InvariantCulture));
            using var timeout=CancellationTokenSource.CreateLinkedTokenSource(token);
            timeout.CancelAfter(TimeSpan.FromSeconds(c.Int("Enrichment","YahooTimeoutSeconds",180)));
            using var process=new Process{StartInfo=info};
            lock(processLock){token.ThrowIfCancellationRequested();process.Start();child=process;}
            messages.Enqueue(("INFO",$"Yahoo started: {symbols.Length} tickers | workers {c.Int("Enrichment","YahooWorkers",10)}"));
            var stderr=process.StandardError.ReadToEndAsync(timeout.Token);
            try{
                while(await process.StandardOutput.ReadLineAsync(timeout.Token) is string line){
                    try{
                        using var doc=JsonDocument.Parse(line);
                        if(doc.RootElement.TryGetProperty("Event",out var ev)){
                            string symbol=doc.RootElement.TryGetProperty("Symbol",out var sym)?sym.GetString()??"":" ";
                            messages.Enqueue(("INFO",$"Yahoo {symbol}: {ev.GetString()}"));continue;
                        }
                        var data=JsonSerializer.Deserialize<YahooResult>(line,json);
                        if(data==null||!symbols.Contains(data.Symbol,StringComparer.OrdinalIgnoreCase))continue;
                        results[data.Symbol]=data;Interlocked.Increment(ref revision);
                        bool isPartial=doc.RootElement.TryGetProperty("Partial",out var partial)&&partial.ValueKind==JsonValueKind.True;
                        try{history.Write("YahooResponse",new{Partial=isPartial,Result=data},DateTimeOffset.UtcNow,true);archived++;}
                        catch(Exception ex){if(!archiveFailed)messages.Enqueue(("ERROR","Yahoo history write failed: "+ex.Message));archiveFailed=true;}
                        if(isPartial)continue;
                        count++;
                        messages.Enqueue(("INFO",$"Yahoo {data.Symbol}: result {count}/{symbols.Length} | News {data.Sentiment} ({data.Label}) | EPS estimate {data.EarningsAvg} | Revenue YoY {data.RevenueGrowth}"));
                        if(!string.IsNullOrWhiteSpace(data.Error))messages.Enqueue(("WARN",$"Yahoo {data.Symbol}: {data.Error}"));
                    }catch(JsonException){messages.Enqueue(("WARN","Yahoo worker returned invalid JSON."));}
                }
                await process.WaitForExitAsync(timeout.Token);
                var error=await stderr;
                if(process.ExitCode!=0)throw new InvalidOperationException($"Python exit {process.ExitCode}: {error.Trim()}");
                messages.Enqueue(("INFO",$"Yahoo completed: {count}/{symbols.Length} ticker responses"));
            }finally{
                lock(processLock){try{if(!process.HasExited)process.Kill(true);}catch{}child=null;}
            }
        }catch(OperationCanceledException){lastFailed=true;if(!token.IsCancellationRequested)messages.Enqueue(("WARN",$"Yahoo timed out; {count}/{symbols.Length} received."));}
        catch(Exception ex){lastFailed=true;messages.Enqueue(("WARN","Yahoo unavailable — install yfinance or check PythonExecutable: "+ex.Message));}
        finally{
            if(lastFailed)foreach(var symbol in symbols)if(results.TryGetValue(symbol,out var data))results[symbol]=data with {NewsStatus=data.NewsStatus=="Fetching"?"Failed":data.NewsStatus,FinancialStatus=data.FinancialStatus=="Fetching"?"Failed":data.FinancialStatus,EarningsStatus=data.EarningsStatus=="Fetching"?"Failed":data.EarningsStatus};
            messages.Enqueue((archiveFailed?"WARN":"INFO",$"Yahoo history saved: {archived} timestamped responses"+(archiveFailed?" (some writes failed)":"")));
            Interlocked.Increment(ref revision);
        }
    }
    public void Dispose()
    {
        stop.Cancel();lock(processLock){try{if(child is {HasExited:false})child.Kill(true);}catch{}}
    }
}
