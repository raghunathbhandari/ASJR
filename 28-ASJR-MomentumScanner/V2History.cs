using System.Globalization;
using System.Text.Json;
namespace ASJR.Scanner;

// One disk cache per contract, shared by all scanner tabs. Broker snapshots,
// not subscriptions. Incomplete bars never persist. File IO is per snapshot.
internal sealed class V2History : IDisposable
{
    readonly string folder;
    readonly object writeGate=new();
    Task writes=Task.CompletedTask;
    readonly System.Collections.Concurrent.ConcurrentQueue<string> writeErrors=new();
    public bool TryError(out string? error)=>writeErrors.TryDequeue(out error);
    readonly Dictionary<(int Id,bool Daily),SortedDictionary<DateTimeOffset,V2.Candle>> data=new();
    readonly Dictionary<(int Id,bool Daily),DateTimeOffset> checkedAt=new();
    public V2History(string home){folder=Path.Combine(home,"CandleCacheV2");Directory.CreateDirectory(folder);}
    string PathFor(int id,bool daily)=>Path.Combine(folder,id+(daily?"-daily.json":"-minute.json"));
    public SortedDictionary<DateTimeOffset,V2.Candle> Get(int id,bool daily)
    {
        var key=(id,daily);
        if(data.TryGetValue(key,out var bars))return bars;
        data[key]=bars=new();
        try{
            string path=PathFor(id,daily);
            if(File.Exists(path)){
                foreach(var b in JsonSerializer.Deserialize<V2.Candle[]>(File.ReadAllText(path))??[])bars[b.At]=b;
                checkedAt[key]=File.GetLastWriteTimeUtc(path);
            }
        }catch(IOException){}catch(JsonException){}catch(UnauthorizedAccessException){}
        return bars;
    }
    public bool Needs(int id,bool daily,DateTimeOffset now)
    {
        Get(id,daily);
        if(!checkedAt.TryGetValue((id,daily),out var stamp))return true;
        // Daily bars refreshed after Eastern calendar date changes; minute snapshots
        // refreshed no more often than once per minute, with a short overlap.
        return daily?MarketMath.ET(stamp).Date!=MarketMath.ET(now).Date:now-stamp>=TimeSpan.FromMinutes(1);
    }
    public string Duration(int id,bool daily,DateTimeOffset now)
    {
        var bars=Get(id,daily);
        if(daily)return "45 D"; // retain 30 completed sessions
        if(bars.Count==0||now-bars.Last().Key>TimeSpan.FromDays(4))return "5 D";
        var seconds=(int)Math.Clamp((now-bars.Last().Key).TotalSeconds+120,180,432000);
        return seconds<=86400?seconds.ToString(CultureInfo.InvariantCulture)+" S":((int)Math.Ceiling(seconds/86400d)).ToString(CultureInfo.InvariantCulture)+" D";
    }
    public void Complete(int id,bool daily,IEnumerable<V2.Candle> received,DateTimeOffset now)
    {
        var bars=Get(id,daily);
        foreach(var b in received){
            if(b.Open<=0||b.Low<=0||b.High<b.Low||b.Close<=0||b.Volume<0)continue;
            if(daily?b.At.UtcDateTime.Date>=MarketMath.ET(now).Date:b.At.AddMinutes(1)>now)continue;
            bars[b.At]=b;
        }
        if(daily){while(bars.Count>30)bars.Remove(bars.First().Key);}
        else{
            var days=bars.Values.Select(b=>MarketMath.ET(b.At).Date).Distinct().OrderByDescending(d=>d).Take(5).ToHashSet();
            foreach(var stamp in bars.Keys.Where(t=>!days.Contains(MarketMath.ET(t).Date)).ToArray())bars.Remove(stamp);
        }
        // An empty successful response is not evidence of a current session.
        checkedAt[(id,daily)]=now;
        string path=PathFor(id,daily);var copy=bars.Values.ToArray();
        // Snapshot immutable arrays on the pump thread; serialize and save on
        // a single ordered worker so an older write cannot replace a newer one.
        lock(writeGate)writes=writes.ContinueWith(_=>{
            string tmp=path+".tmp";
            try{File.WriteAllText(tmp,JsonSerializer.Serialize(copy));File.Move(tmp,path,true);}
            catch(Exception ex){writeErrors.Enqueue("V2 cache write: "+ex.Message);}
        },CancellationToken.None,TaskContinuationOptions.None,TaskScheduler.Default);
    }
    public void Dispose()
    {
        Task pending;lock(writeGate)pending=writes;
        try{pending.Wait(TimeSpan.FromSeconds(2));}catch(AggregateException){}
    }
    public static V2.Candle? Parse(object raw,bool daily,double multiplier)
    {
        dynamic b=raw;
        string stamp=Convert.ToString(b.Time,CultureInfo.InvariantCulture)??"";
        DateTimeOffset time;
        if(daily){
            if(!DateTime.TryParseExact(stamp,"yyyyMMdd",CultureInfo.InvariantCulture,DateTimeStyles.None,out var date))return null;
            time=new DateTimeOffset(date,TimeSpan.Zero);
        }else{
            if(!long.TryParse(stamp,NumberStyles.Integer,CultureInfo.InvariantCulture,out long epoch))return null;
            time=DateTimeOffset.FromUnixTimeSeconds(epoch);
        }
        return new V2.Candle(time,Convert.ToDouble((object)b.Open),Convert.ToDouble((object)b.High),Convert.ToDouble((object)b.Low),Convert.ToDouble((object)b.Close),Convert.ToDouble((object)b.Volume,CultureInfo.InvariantCulture)*multiplier);
    }
}
