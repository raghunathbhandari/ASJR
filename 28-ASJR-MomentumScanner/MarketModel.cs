using System.Globalization;
using System.Text.Json;
namespace ASJR.Scanner;
internal sealed record Bar(DateTimeOffset Start,double Open,double Close,double Volume);
internal sealed class Stock
{
    public int ConId; public string Symbol=""; public object Contract=null!;
    public int QuoteId,HistoryId,DataType;
    public double? Last,PreviousClose,Open;
    public DateTimeOffset LastAt;
    public SortedDictionary<DateTimeOffset,Bar> Bars=new();
    public SortedDictionary<DateTimeOffset,V2.Candle> RawFive=new();
    public DateTimeOffset LegacySaved=DateTimeOffset.MinValue;
    public bool HistoryReady;
}
internal sealed record Row(string Symbol,double? Gain,double? Price,double? Change,double? Gap,double? M5,double? M15,double? M30,double? TodayVol,double? AvgVol,double? Rvol,int Rank,string State);
internal static class MarketMath
{
    static readonly TimeZoneInfo Eastern=TimeZoneInfo.FindSystemTimeZoneById("Eastern Standard Time");
    public static DateTimeOffset ET(DateTimeOffset t)=>TimeZoneInfo.ConvertTime(t,Eastern);
    public static DateTimeOffset DayStart(DateTime date)
    {
        var local=DateTime.SpecifyKind(date.Date,DateTimeKind.Unspecified);
        return new(local,Eastern.GetUtcOffset(local));
    }
    // Preserve the existing common early-close calendar heuristic for RTH
    // strategies. Generic data use every observed minute of the ET date.
    public static int RegularCloseHour(DateTime date)
    {
        date=date.Date;var thanksgiving=new DateTime(date.Year,11,1);
        while(thanksgiving.DayOfWeek!=DayOfWeek.Thursday)thanksgiving=thanksgiving.AddDays(1);
        thanksgiving=thanksgiving.AddDays(21);
        return date==thanksgiving.AddDays(1)||(date.Month==12&&date.Day==24)||(date.Month==7&&date.Day==3)?13:16;
    }
    public static bool IsRth(DateTimeOffset at)
    {
        var t=ET(at);return t.TimeOfDay>=TimeSpan.FromHours(9.5)&&t.TimeOfDay<TimeSpan.FromHours(RegularCloseHour(t.Date));
    }
    public static bool IsPremarket(DateTimeOffset at)
    {
        var t=ET(at).TimeOfDay;return t>=TimeSpan.FromHours(4)&&t<TimeSpan.FromHours(9.5);
    }
    // An EOD backdate uses the last tick of the named ET date, so the minute
    // ending exactly at next midnight belongs to that date, not the next one.
    public static bool Completed(DateTimeOffset at,int minutes,DateTimeOffset cutoff)=>at.AddMinutes(minutes).AddTicks(-1)<=cutoff;
    public static V2.Candle[] DayCandles(IEnumerable<V2.Candle> minute,DateTime day,DateTimeOffset cutoff,bool rthOnly=false)
        =>minute.Where(b=>V2History.Valid(b)&&Completed(b.At,1,cutoff)&&ET(b.At).Date==day.Date&&(!rthOnly||IsRth(b.At)))
            .GroupBy(b=>b.At).Select(g=>g.Last()).OrderBy(b=>b.At).ToArray();
    public static double? Pct(double? now,double? before)=>now is >0 && before is >0 ? (now.Value/before.Value-1)*100 : null;
    public static Row Read(Stock s,int rank,Ini c,DateTimeOffset now)
    {
        var local=ET(now);var today=local.Date;
        var complete=s.Bars.Values.Where(b=>b.Start.AddMinutes(5)<=now && b.Volume>=0).ToArray();
        var sessions=complete.GroupBy(b=>ET(b.Start).Date).ToDictionary(g=>g.Key,g=>g.OrderBy(b=>b.Start).ToArray());
        var bars=sessions.GetValueOrDefault(today)??Array.Empty<Bar>();
        bool active=local.DayOfWeek is not (DayOfWeek.Saturday or DayOfWeek.Sunday) && local.TimeOfDay>=TimeSpan.FromHours(9.5) && local.TimeOfDay<TimeSpan.FromHours(16);
        string state=s.DataType switch {1=>"LIVE",2=>"FROZEN",3=>"DELAYED",4=>"DELAYED FROZEN",_=>"WAIT"};
        bool live=active && s.DataType==1 && now-s.LastAt<=TimeSpan.FromSeconds(c.Int("General","StaleQuoteSeconds",120)) && bars.Length>0 && now-bars[^1].Start.AddMinutes(5)<=TimeSpan.FromMinutes(10);
        if(s.DataType==1 && !live)state="WAIT / STALE";
        var price=(live?s.Last:null)??(bars.Length>0?(double?)bars[^1].Close:null);
        if(!live && bars.Length>0)state="HIST / "+state;
        var open=bars.Length>0 && ET(bars[0].Start).TimeOfDay==TimeSpan.FromHours(9.5)?bars[0].Open:(double?)null;
        // Prior close must be from a complete, contiguous prior regular session (normal or early close).
        bool Contiguous(Bar[] a)=>a.Length>0 && ET(a[0].Start).TimeOfDay==TimeSpan.FromHours(9.5) && a.Zip(a.Skip(1),(x,y)=>y.Start-x.Start==TimeSpan.FromMinutes(5)).All(x=>x);
        var prior=sessions.Where(p=>p.Key<today).OrderByDescending(p=>p.Key).FirstOrDefault().Value;
        double? prev=prior!=null && Contiguous(prior) && (prior.Length==78 || prior.Length==42)?prior[^1].Close:null;
        double mult=c.Num("Volume","HistoricalVolumeMultiplier",1);
        int days=c.Int("Volume","AverageVolumeDays",20);
        var baseline=sessions.Where(p=>p.Key<today && p.Value.Length==78 && Contiguous(p.Value)).OrderByDescending(p=>p.Key).Take(days).Select(p=>p.Value).ToArray();
        double? avg=baseline.Length==days?baseline.Average(a=>a.Sum(b=>b.Volume))*mult:null;
        bool todayComplete=Contiguous(bars);
        double? vol=todayComplete?bars.Sum(b=>b.Volume)*mult:null;
        double? same=baseline.Length==days && todayComplete && bars.Length<=78?baseline.Average(a=>a.Take(bars.Length).Sum(b=>b.Volume))*mult:null;
        double? rvol=vol.HasValue && same is >0?vol.Value/same.Value:null;
        double? Momentum(int min) {
            if(!todayComplete || bars.Length==0)return null;
            var end=bars[^1].Start.AddMinutes(5);
            var reference=bars.FirstOrDefault(b=>b.Start.AddMinutes(5)==end.AddMinutes(-min));
            return Pct(bars[^1].Close,reference?.Close);
        }
        return new(s.Symbol,Pct(price,prev),price,price-open,Pct(open,prev),Momentum(5),Momentum(15),Momentum(30),vol,avg,rvol,rank,state);
    }
    // V2 day rows: all observed completed minutes, not a claim of complete
    // exchange volume. Legacy same-time RTH RVOL is supplied separately.
    public static Row ReadMinute(string symbol,IEnumerable<V2.Candle> minute,IEnumerable<V2.Candle> daily,Ini c,DateTimeOffset cutoff,bool historical)
    {
        var day=ET(cutoff).Date;
        var a=DayCandles(minute,day,cutoff);
        var previous=daily.Where(b=>V2History.Valid(b)&&b.At.UtcDateTime.Date<day).OrderBy(b=>b.At).ToArray();
        int days=c.Int("Volume","AverageVolumeDays",20);
        double? avg=previous.Length>=days?previous.TakeLast(days).Average(b=>b.Volume):null;
        double? price=a.LastOrDefault()?.Close;
        double? open=a.FirstOrDefault()?.Open;
        double? rthOpen=a.FirstOrDefault(b=>ET(b.At).TimeOfDay==TimeSpan.FromHours(9.5))?.Open;
        double? vol=a.Length>0?a.Sum(b=>b.Volume):null;
        double? Momentum(int n)=>a.Length>0?Pct(price,a.FirstOrDefault(b=>b.At==a[^1].At.AddMinutes(-n))?.Close):null;
        double? prev=previous.LastOrDefault()?.Close;
        return new(symbol,Pct(price,prev),price,price-open,Pct(rthOpen,prev),Momentum(5),Momentum(15),Momentum(30),vol,avg,null,0,historical?"BACKDATE / 24h":"HIST / 24h");
    }
    // Score is a count of met checks, not a calibrated probability. Missing inputs remain unknown.
    public sealed record Strength(int Met,int Known,bool Moving);
    public static Strength MomentumStrength(Row r,double? news,double? revenue,Ini c,bool? newsPositive=null)
    {
        var checks=new (double? Value,string Key)[]{(r.Gap,"MinGapPercent"),(r.M5,"Min5mPercent"),(r.M15,"Min15mPercent"),(r.M30,"Min30mPercent"),(r.Rvol,"MinRelativeVolume"),(news,"MinNewsScore"),(revenue,"MinRevenueGrowth")};
        bool Pass((double? Value,string Key) x)=>x.Key=="MinNewsScore" && newsPositive.HasValue?newsPositive.Value:x.Value.HasValue && (x.Key=="MinRevenueGrowth"?x.Value.Value>c.Num("Momentum",x.Key):x.Value.Value>=c.Num("Momentum",x.Key));
        return new(checks.Count(Pass),checks.Count(x=>x.Value.HasValue || (x.Key=="MinNewsScore" && newsPositive.HasValue)),checks.Skip(1).Take(3).Any(Pass));
    }
    public static IEnumerable<Row> Rank(IEnumerable<Row> input,string group,Ini c)
    {
        bool Above(double? x,double floor)=>floor<=0 || x is not null && x>=floor;
        var rows=input.Where(r=>r.Price.HasValue && Above(r.Price,c.Num("Filters","MinPrice")) &&
            (c.Num("Filters","MaxPrice")==0 || r.Price<=c.Num("Filters","MaxPrice")) &&
            Above(r.TodayVol,Math.Max(c.Num("Filters","MinVolume"),c.Num("Volume","MinTodayVolume"))) &&
            Above(r.AvgVol,c.Num("Volume","MinAverageVolume")) && Above(r.Rvol,c.Num("Volume","MinRelativeVolume")));
        var sort=c.Get(group,"Sort");
        double min=c.Num(group,"MinGapPercent"),max=c.Num(group,"MaxGapPercent"),m=c.Num(group,"MinMomentumPercent");
        rows=sort switch {
            "GapDesc"=>rows.Where(r=>r.Gap.HasValue && r.Gap>=min && (max==0 || r.Gap<=max)).OrderByDescending(r=>r.Gap),
            "GapAsc"=>rows.Where(r=>r.Gap.HasValue && r.Gap<=-min && (max==0 || r.Gap>=-max)).OrderBy(r=>r.Gap),
            "MomentumAbs"=>rows.Where(r=>r.M15.HasValue && Math.Abs(r.M15.Value)>=m).OrderByDescending(r=>Math.Abs(r.M15!.Value)),
            "MomentumDesc"=>rows.Where(r=>r.M15.HasValue && r.M15>=m).OrderByDescending(r=>r.M15),
            "MomentumAsc"=>rows.Where(r=>r.M15.HasValue && r.M15<=-m).OrderBy(r=>r.M15),
            _=>rows.OrderBy(r=>r.Rank)
        };
        return rows.Take(c.Int("General","ResultsPerGroup",10));
    }
}
internal sealed record EnrichmentItem(string? Symbol,double? NewsScore,DateTimeOffset? NewsAt,string? NewsSource,double? RevenueGrowth,DateTimeOffset? RevenueAt,string? RevenueSource);
internal sealed class Enrichment
{
    Dictionary<string,EnrichmentItem> entries=new(StringComparer.OrdinalIgnoreCase);
    public void Reload(string path)
    {
        entries=new(StringComparer.OrdinalIgnoreCase);
        if(!File.Exists(path))return;
        foreach(var e in JsonSerializer.Deserialize<EnrichmentItem[]>(File.ReadAllText(path),new JsonSerializerOptions{PropertyNameCaseInsensitive=true})??[])
            if(!string.IsNullOrWhiteSpace(e.Symbol))entries[e.Symbol]=e;
    }
    public EnrichmentItem? Find(string symbol)=>entries.GetValueOrDefault(symbol);
    public static bool Fresh(DateTimeOffset? dt,DateTimeOffset now,TimeSpan age)=>dt.HasValue && dt<=now && now-dt<=age;
}

