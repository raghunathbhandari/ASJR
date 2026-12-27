namespace ASJR.Scanner;

// Estimated volume-at-price from completed 1m OHLCV only, never actual trade prints.
// The grid is shared by the two fixed session ranges and independent of chart zoom/timeframe.
internal static class CachedVolumeProfile
{
    internal sealed record Bin(double Low,double High,double Volume)
    {
        public double Mid=>(Low+High)/2;
    }
    internal sealed record Profile(DateTime Date,int ObservedMinutes,Bin[] Bins,int PocIndex,int ValIndex,int VahIndex)
    {
        public double TotalVolume=>Bins.Sum(b=>b.Volume);
        public double Poc=>Bins[PocIndex].Mid;
        public double Val=>Bins[ValIndex].Low;
        public double Vah=>Bins[VahIndex].High;
    }
    internal sealed record Pair(DateTime CurrentDate,DateTime? PreviousDate,Profile? Previous,Profile? Current);
    // Build from actual known session dates (daily or minute); if the preceding
    // known session lacks minutes, do not substitute an older profile.
    internal sealed class Book
    {
        readonly Dictionary<DateTime,V2.Candle[]> minutes;
        readonly DateTime[] knownDates;
        readonly Dictionary<DateTime,Pair> pairs=new();
        public Book(CachedChartSnapshot snapshot,bool rthOnly)
        {
            var groups=snapshot.Minute.Where(b=>V2History.Valid(b)&&b.At.AddMinutes(1)<=snapshot.Cutoff)
                .GroupBy(b=>MarketMath.ET(b.At).Date).ToArray();
            minutes=groups.ToDictionary(g=>g.Key,g=>CachedChartMath.Session(snapshot with {Minute=g.ToArray()},g.Key,rthOnly));
            knownDates=groups.Where(g=>CachedChartMath.Session(snapshot with {Minute=g.ToArray()},g.Key,false).Length>0).Select(g=>g.Key)
                .Concat(snapshot.Daily.Where(b=>V2History.Valid(b)&&b.At.UtcDateTime.Date<MarketMath.ET(snapshot.Cutoff).Date).Select(b=>b.At.UtcDateTime.Date))
                .Distinct().OrderBy(d=>d).ToArray();
        }
        public Pair ForDay(DateTime date)
        {
            date=date.Date;
            if(pairs.TryGetValue(date,out var cached))return cached;
            var prior=knownDates.Where(d=>d<date).Select(d=>(DateTime?)d).LastOrDefault();
            V2.Candle[] a=prior.HasValue&&minutes.TryGetValue(prior.Value,out var p)?p:[],b=minutes.GetValueOrDefault(date)??[];
            var positive=a.Concat(b).Where(c=>c.Volume>0).ToArray();
            Profile? previous=null,current=null;
            if(positive.Length>0){
                double min=positive.Min(c=>c.Low),max=positive.Max(c=>c.High);
                // Stock price grid: at least one cent; choose a wider grid for wide ranges.
                double step=Math.Max(.01,Math.Ceiling((max-min)/48/.01)*.01);
                double origin=Math.Floor(min/step)*step;
                int count=Math.Clamp((int)Math.Floor((max-origin)/step)+1,1,64);
                if(prior.HasValue)previous=Estimate(prior.Value,a,origin,step,count);
                current=Estimate(date,b,origin,step,count);
            }
            return pairs[date]=new(date,prior,previous,current);
        }
    }
    // Uniformly distribute each minute's volume across its observed high-low
    // interval, proportional to overlap. A zero-range minute goes in one bin.
    internal static Profile? Estimate(DateTime date,V2.Candle[] bars,double origin,double step,int count)
    {
        if(count<1||step<=0||!double.IsFinite(step)||!double.IsFinite(origin))throw new ArgumentOutOfRangeException(nameof(step));
        var values=new double[count];
        int Index(double price)=>Math.Clamp((int)Math.Floor((price-origin)/step),0,count-1);
        foreach(var bar in bars){
            if(!V2History.Valid(bar)||bar.Volume<=0)continue;
            int first=Index(bar.Low),last=Index(bar.High);
            if(first==last||bar.High==bar.Low){values[first]+=bar.Volume;continue;}
            // Normalize overlap weights instead of relying on floating-point
            // boundary arithmetic to sum to exactly one.
            double weight=0;
            for(int i=first;i<=last;i++)weight+=Math.Max(0,Math.Min(bar.High,origin+(i+1)*step)-Math.Max(bar.Low,origin+i*step));
            if(weight<=0){values[Index(bar.Close)]+=bar.Volume;continue;}
            for(int i=first;i<=last;i++){
                double overlap=Math.Max(0,Math.Min(bar.High,origin+(i+1)*step)-Math.Max(bar.Low,origin+i*step));
                values[i]+=bar.Volume*(overlap/weight);
            }
        }
        double total=values.Sum();if(total<=0||!double.IsFinite(total))return null;
        int poc=0;for(int i=1;i<count;i++)if(values[i]>values[poc])poc=i;
        int low=poc,high=poc;double included=values[poc];
        // Contiguous 70% value area around the POC, taking the larger adjacent
        // bin first (lower price wins ties); no interpolation of traded prices.
        while(included<total*.70&&(low>0||high<count-1)){
            if(low>0&&(high==count-1||values[low-1]>=values[high+1]))included+=values[--low];
            else included+=values[++high];
        }
        var bins=Enumerable.Range(0,count).Select(i=>new Bin(origin+i*step,origin+(i+1)*step,values[i])).ToArray();
        return new(date,bars.Length,bins,poc,low,high);
    }
}
