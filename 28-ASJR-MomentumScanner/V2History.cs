using System.Globalization;
using System.Text.Json;
namespace ASJR.Scanner;

// One disk cache per contract and timeframe, shared by all scanner tabs.
// Minute/daily snapshots and legacy RTH five-minute bars persist completed data.
internal sealed class V2History : IDisposable
{
    readonly string folder;
    readonly object writeGate=new();
    Task writes=Task.CompletedTask;
    readonly System.Collections.Concurrent.ConcurrentQueue<string> writeErrors=new();
    public bool TryError(out string? error)=>writeErrors.TryDequeue(out error);
    readonly Dictionary<(int Id,bool Daily),SortedDictionary<DateTimeOffset,V2.Candle>> data=new();
    readonly Dictionary<(int Id,bool Daily),DateTimeOffset> checkedAt=new();
    readonly Dictionary<int,SortedDictionary<DateTimeOffset,V2.Candle>> legacy=new();
    readonly Dictionary<int,DateTimeOffset> legacyChecked=new();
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
                foreach(var b in JsonSerializer.Deserialize<V2.Candle[]>(File.ReadAllText(path))??[])if(Valid(b))bars[b.At]=b;
                checkedAt[key]=File.GetLastWriteTimeUtc(path);
            }
        }catch(IOException){}catch(JsonException){}catch(UnauthorizedAccessException){}
        MergeOldSnapshots(id,daily?0:1,bars,PathFor(id,daily));
        return bars;
    }
    // RTH is the part required for signals/legacy metrics. Weekdays are a
    // conservative approximation; holidays, early closes and no-print minutes
    // may be absent and must never be fabricated.
    static readonly TimeZoneInfo Eastern=TimeZoneInfo.FindSystemTimeZoneById("Eastern Standard Time");
    static DateTimeOffset RthStart(DateTime date)
    {
        var local=DateTime.SpecifyKind(date.AddHours(9.5),DateTimeKind.Unspecified);
        return new DateTimeOffset(local,Eastern.GetUtcOffset(local));
    }
    static DateTime PreviousWeekday(DateTime day)
    {
        do{day=day.AddDays(-1);}while(day.DayOfWeek is DayOfWeek.Saturday or DayOfWeek.Sunday);
        return day;
    }
    static bool Weekday(DateTime day)=>day.DayOfWeek is not (DayOfWeek.Saturday or DayOfWeek.Sunday);
    internal static DateTimeOffset LatestRthBar(DateTimeOffset now,int minutes)
    {
        var et=MarketMath.ET(now);var day=et.Date;var start=RthStart(day);
        if(!Weekday(day)||now<start.AddMinutes(minutes)){
            start=RthStart(PreviousWeekday(day));
            return start.AddMinutes((MarketMath.RegularCloseHour(MarketMath.ET(start).Date)*60-570)-minutes);
        }
        int elapsed=Math.Min(MarketMath.RegularCloseHour(day)*60-570,(int)(now-start).TotalMinutes);
        return start.AddMinutes((elapsed/minutes-1)*minutes);
    }
    // Repair holes in the latest required regular session, including its
    // opening prefix. Prior observed sessions are retained, not re-downloaded
    // simply because today's timestamp changed.
    internal static DateTimeOffset? MissingRth(IEnumerable<DateTimeOffset> keys,DateTimeOffset now,int minutes)
    {
        var last=LatestRthBar(now,minutes);var start=RthStart(MarketMath.ET(last).Date);
        var have=keys.ToHashSet();
        for(var t=start;t<=last;t=t.AddMinutes(minutes))
            if(!have.Contains(t))return t;
        return null;
    }
    internal static string TailDuration(DateTimeOffset start,DateTimeOffset now,int overlapMinutes,string cold)
    {
        double seconds=Math.Max(180,(now-start).TotalSeconds+overlapMinutes*60);
        // Do not request more than the original configured window.
        var bits=cold.Split(' ',StringSplitOptions.RemoveEmptyEntries);
        if(bits.Length==2&&double.TryParse(bits[0],NumberStyles.Float,CultureInfo.InvariantCulture,out var n)){
            double limit=n*(bits[1] switch{"S"=>1d,"D"=>86400d,"W"=>604800d,"M"=>2592000d,"Y"=>31536000d,_=>double.PositiveInfinity});
            if(seconds>=limit)return cold;
        }
        return seconds<=86400?Math.Ceiling(seconds).ToString(CultureInfo.InvariantCulture)+" S":
            Math.Ceiling(seconds/86400).ToString(CultureInfo.InvariantCulture)+" D";
    }
    public bool Needs(int id,bool daily,DateTimeOffset now)
    {
        var bars=Get(id,daily);
        if(bars.Count==0)return true;
        checkedAt.TryGetValue((id,daily),out var stamp);
        if(daily){
            var target=PreviousWeekday(MarketMath.ET(now).Date);
            if(bars.Count>=15&&bars.Last().Key.UtcDateTime.Date>=target)return false;
            return MarketMath.ET(stamp).Date!=MarketMath.ET(now).Date;
        }
        if(now-stamp<TimeSpan.FromMinutes(1))return false;
        // Refresh irrespective of hours: the broker determines whether
        // trades actually printed. A no-print minute is not a synthetic bar.
        var missing=CurrentRthGap(bars.Keys,now);
        return missing.HasValue||bars.Last().Key.AddMinutes(2)<=now;
    }
    static DateTimeOffset? CurrentRthGap(IEnumerable<DateTimeOffset> keys,DateTimeOffset now)
    {
        var et=MarketMath.ET(now);
        return Weekday(et.Date)&&et.TimeOfDay>=TimeSpan.FromHours(9.5).Add(TimeSpan.FromMinutes(1))?MissingRth(keys,now,1):null;
    }
    public string Duration(int id,bool daily,DateTimeOffset now,bool fast=false)
    {
        var bars=Get(id,daily);
        if(bars.Count==0)return daily?"45 D":fast?"1 D":"5 D";
        if(daily){
            if(bars.Count<15)return "45 D";
            int days=Math.Max(2,(MarketMath.ET(now).Date-bars.Last().Key.UtcDateTime.Date).Days+2);
            return Math.Min(45,days).ToString(CultureInfo.InvariantCulture)+" D";
        }
        var from=bars.Last().Key;
        if(CurrentRthGap(bars.Keys,now) is { } gap&&gap<from)from=gap;
        return TailDuration(from,now,2,fast?"1 D":"5 D");
    }
    string LegacyPath(int id)=>Path.Combine(folder,id+"-5minute-rth.json");
    public SortedDictionary<DateTimeOffset,V2.Candle> GetLegacy(int id)
    {
        if(legacy.TryGetValue(id,out var bars))return bars;
        legacy[id]=bars=new();
        try{
            string path=LegacyPath(id);
            if(File.Exists(path)){
                foreach(var b in JsonSerializer.Deserialize<V2.Candle[]>(File.ReadAllText(path))??[])
                    if(Valid(b))bars[b.At]=b;
                legacyChecked[id]=File.GetLastWriteTimeUtc(path);
            }
        }catch(Exception ex) when(ex is IOException or JsonException or UnauthorizedAccessException){writeErrors.Enqueue("5m cache read: "+ex.Message);}
        MergeOldSnapshots(id,5,bars,LegacyPath(id));
        return bars;
    }
    public string? LegacyDuration(int id,Ini config,DateTimeOffset now)
    {
        var bars=new SortedDictionary<DateTimeOffset,V2.Candle>(GetLegacy(id).Where(p=>p.Key>=now.AddDays(-75)).ToDictionary(p=>p.Key,p=>p.Value));
        string cold=config.Get("Volume","HistoryDuration");
        if(bars.Count==0)return cold;
        legacyChecked.TryGetValue(id,out var stamp);
        int baselineDays=config.Int("Volume","AverageVolumeDays",20);
        var today=MarketMath.ET(now).Date;
        // If the initial response didn't cover enough full sessions, retry
        // the configured history at most once per Eastern date.
        int full=bars.Values.Where(b=>MarketMath.ET(b.At).Date<today).GroupBy(b=>MarketMath.ET(b.At).Date)
            .Count(g=>g.Count()==78&&g.First().At==RthStart(g.Key)&&g.Last().At==RthStart(g.Key).AddMinutes(385));
        if(full<baselineDays&&MarketMath.ET(stamp).Date!=today)return cold;
        var missing=MissingRth(bars.Keys,now,5);
        if(missing==null)return null;
        var et=MarketMath.ET(now);
        bool active=Weekday(today)&&et.TimeOfDay>=TimeSpan.FromHours(9.5)&&et.TimeOfDay<TimeSpan.FromHours(16);
        if(!active&&MarketMath.ET(stamp).Date==today)return null;
        if(now-stamp<TimeSpan.FromMinutes(1))return null;
        var afterLast=bars.Last().Key.AddMinutes(5);
        var from=afterLast<missing.Value?afterLast:missing.Value;
        return TailDuration(from,now,5,cold);
    }
    public void SaveLegacy(int id,IEnumerable<V2.Candle> received,DateTimeOffset now)
    {
        var bars=GetLegacy(id);
        foreach(var b in received)if(Valid(b)&&b.At.AddMinutes(5)<=now)bars[b.At]=b;
        if(bars.Count==0)return;
        legacyChecked[id]=now;
        Save(LegacyPath(id),bars.Values.ToArray());
    }
    internal static bool Valid(V2.Candle b)=>double.IsFinite(b.Open)&&double.IsFinite(b.High)&&double.IsFinite(b.Low)&&double.IsFinite(b.Close)&&double.IsFinite(b.Volume)
        &&b.Open>0&&b.Low>0&&b.High>=b.Low&&b.Close>0&&b.Volume>=0;
    public void Complete(int id,bool daily,IEnumerable<V2.Candle> received,DateTimeOffset now,bool responseComplete=true)
    {
        var bars=Get(id,daily);
        bool observed=false;
        foreach(var b in received){
            if(!Valid(b))continue;
            if(daily?b.At.UtcDateTime.Date>=MarketMath.ET(now).Date:!MarketMath.Completed(b.At,1,now))continue;
            bars[b.At]=b;observed=true;
        }
        // An empty successful response is not evidence of a current session.
        if(!observed)return;
        if(responseComplete)checkedAt[(id,daily)]=now;
        Save(PathFor(id,daily),bars.Values.ToArray());
    }
    // Date is a calculation cutoff, never a candle identity. Persist every
    // observed completed bar once by contract, timeframe and timestamp.
    readonly Dictionary<int,HashSet<DateTimeOffset>> minuteCoverage=new();
    HashSet<DateTimeOffset> Coverage(int id)
    {
        if(minuteCoverage.TryGetValue(id,out var values))return values;
        values=new();minuteCoverage[id]=values;
        try{string path=PathFor(id,false)+".coverage";if(File.Exists(path))values.UnionWith(JsonSerializer.Deserialize<DateTimeOffset[]>(File.ReadAllText(path))??[]);}
        catch(Exception ex) when(ex is IOException or JsonException or UnauthorizedAccessException){writeErrors.Enqueue("Coverage read: "+ex.Message);}
        return values;
    }
    void MergeOldSnapshots(int id,int kind,SortedDictionary<DateTimeOffset,V2.Candle> bars,string path)
    {
        // Migrate 2.0.3 date-specific files without dropping any candle. A
        // source is removed only after the merged shared file is saved.
        var retired=new List<string>();
        foreach(string old in Directory.EnumerateFiles(folder,$"back-*-{id}-{kind}.json")){
            try{
                var values=JsonSerializer.Deserialize<V2.Candle[]>(File.ReadAllText(old));
                if(values==null||values.Any(b=>!Valid(b)))continue;
                foreach(var b in values)bars.TryAdd(b.At,b);
                retired.Add(old);
            }catch(Exception ex) when(ex is IOException or JsonException or UnauthorizedAccessException){writeErrors.Enqueue("Old candle cache migration: "+ex.Message);}
        }
        if(retired.Count>0)Save(path,bars.Values.ToArray(),File.Exists(path)?File.GetLastWriteTimeUtc(path):DateTime.UnixEpoch,retired.ToArray());
    }
    public V2.Candle[] LiveWindow(int id,bool daily)
    {
        var bars=Get(id,daily).Values.ToArray();
        if(daily)return bars.TakeLast(30).ToArray();
        var days=bars.Select(b=>MarketMath.ET(b.At).Date).Distinct().TakeLast(5).ToHashSet();
        return bars.Where(b=>days.Contains(MarketMath.ET(b.At).Date)).ToArray();
    }
    public V2.Candle[] Historical(int id,DateTimeOffset cutoff,int kind)
        =>HistoricalFilter(kind==5?GetLegacy(id).Values:Get(id,kind==0).Values,cutoff,kind)
            .Where(b=>kind==1?MarketMath.ET(b.At).Date==MarketMath.ET(cutoff).Date:kind==0?b.At.UtcDateTime.Date>=MarketMath.ET(cutoff).Date.AddDays(-45):b.At>=cutoff.AddDays(-75)).ToArray();
    static V2.Candle[] HistoricalFilter(IEnumerable<V2.Candle> bars,DateTimeOffset cutoff,int kind)
        =>bars.Where(b=>Valid(b)&&(kind==0?b.At.UtcDateTime.Date<MarketMath.ET(cutoff).Date:MarketMath.Completed(b.At,kind,cutoff))).OrderBy(b=>b.At).ToArray();
    public bool HistoricalNeeds(int id,DateTimeOffset cutoff,int kind,Ini config)
    {
        var bars=Historical(id,cutoff,kind);var day=MarketMath.ET(cutoff).Date;
        if(kind==0)return bars.Length<Math.Max(15,config.Int("Volume","AverageVolumeDays",20))||bars[^1].At.UtcDateTime.Date<PreviousWeekday(day).AddDays(-3);
        var current=bars.Where(b=>MarketMath.ET(b.At).Date==day).ToArray();
        if(current.Length==0)return true;
        if(kind==1){
            // An explicit successful snapshot is reusable, including sparse premarket.
            if(Coverage(id).Any(at=>MarketMath.ET(at).Date==day&&at>=cutoff))return false;
            // A prior RTH-only backdate does not establish full-day coverage.
            return true;
        }
        int full=bars.Where(b=>MarketMath.ET(b.At).Date<day).GroupBy(b=>MarketMath.ET(b.At).Date).Count(g=>g.Count()==78);
        var close=MarketMath.DayStart(day).AddHours(MarketMath.RegularCloseHour(day));
        var rthEnd=cutoff<close?cutoff:close;
        return full<config.Int("Volume","AverageVolumeDays",20)||current[^1].At.AddMinutes(5)<rthEnd.AddMinutes(-5);
    }
    public void CompleteHistorical(int id,DateTimeOffset cutoff,int kind,IEnumerable<V2.Candle> received,bool success)
    {
        var bars=kind==5?GetLegacy(id):Get(id,kind==0);
        string path=kind==5?LegacyPath(id):PathFor(id,kind==0);
        var incoming=HistoricalFilter(received,cutoff,kind);
        foreach(var b in incoming)bars[b.At]=b;
        DateTimeOffset[]? coverage=null;
        if(kind==1&&success&&bars.Values.Any(b=>MarketMath.ET(b.At).Date==MarketMath.ET(cutoff).Date&&MarketMath.Completed(b.At,1,cutoff))){
            Coverage(id).Add(cutoff);coverage=Coverage(id).OrderBy(x=>x).ToArray();
        }
        // Historical writes must not advertise a fresh LIVE history request.
        // The arrays retain the existing on-disk format and existing live mtime.
        if(incoming.Length>0||coverage!=null){
            DateTime liveStamp=kind==5?legacyChecked.GetValueOrDefault(id).UtcDateTime:checkedAt.GetValueOrDefault((id,kind==0)).UtcDateTime;
            if(liveStamp.Year<1970)liveStamp=DateTime.UnixEpoch;
            Save(path,bars.Values.ToArray(),liveStamp,coverage:coverage);
        }
    }
    void Save(string path,V2.Candle[] copy,DateTime? liveStamp=null,string[]? retire=null,DateTimeOffset[]? coverage=null)
    {
        // Snapshot immutable arrays on the pump thread; serialize and save on
        // a single ordered worker so an older write cannot replace a newer one.
        lock(writeGate)writes=writes.ContinueWith(_=>{
            string tmp=path+".tmp";
            try{
                File.WriteAllText(tmp,JsonSerializer.Serialize(copy));
                if(liveStamp.HasValue)File.SetLastWriteTimeUtc(tmp,liveStamp.Value);
                File.Move(tmp,path,true);
                if(coverage!=null){
                    string meta=path+".coverage";File.WriteAllText(meta+".tmp",JsonSerializer.Serialize(coverage));File.Move(meta+".tmp",meta,true);
                }
                if(retire!=null)foreach(string old in retire)File.Delete(old);
            }catch(Exception ex){writeErrors.Enqueue("V2 cache write: "+ex.Message);}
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

