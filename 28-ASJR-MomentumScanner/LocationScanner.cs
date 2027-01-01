using System.Globalization;
namespace ASJR.Scanner;

// Pure, read-only location calculation. Never places orders or requests data.
internal static class LocationScanner
{
    internal static readonly string[] Sources=["Gainers","Losers","GapUp","GapDown","MostActive"];
    internal sealed record Level(string Name,double Price);
    internal sealed record Zone(string Names,double Low,double High,int Count);
    internal sealed record Result(double? Price,DateTimeOffset? AsOf,Zone? Nearest,double? Distance,
        Zone? Above,Zone? Below,double? Up,double? Down,string Status)
    {
        public double? Room=>Up.HasValue&&Down.HasValue?Math.Max(Up.Value,Down.Value):Up??Down;
    }
    internal static bool Upgrade(Ini c)
    {
        bool changed=false;
        if(!c.Sections.TryGetValue("Watchlist",out var w)){c.Sections["Watchlist"]=w=new(StringComparer.OrdinalIgnoreCase);changed=true;}
        changed=w.TryAdd("FixedWatchlist","")||changed;
        if(!c.Sections.TryGetValue("LocationScanner",out var s)){c.Sections["LocationScanner"]=s=new(StringComparer.OrdinalIgnoreCase);changed=true;}
        foreach(var (key,value) in new[]{("ApproachingPercent","0.50"),("NearPercent","0.30"),("AtPercent","0.15"),("ConfluencePercent","0.15"),("MinRoomPercent","2.00"),("Sort","")})
            changed=s.TryAdd(key,value)||changed;
        return changed;
    }
    internal static string[] Fixed(Ini c)=>DailyFavourites.Normalize(c.Get("Watchlist","FixedWatchlist").Split(',',StringSplitOptions.TrimEntries|StringSplitOptions.RemoveEmptyEntries));
    internal static void Validate(Ini c)
    {
        Upgrade(c);
        var parts=c.Get("Watchlist","FixedWatchlist").Split(',',StringSplitOptions.TrimEntries|StringSplitOptions.RemoveEmptyEntries);
        if(parts.Any(p=>ScannerManager.NormalizeWorkspaceSymbol(p)==null))throw new ArgumentException("FixedWatchlist must contain valid comma-separated US stock/ETF tickers.");
        foreach(string name in new[]{"ApproachingPercent","NearPercent","AtPercent","ConfluencePercent","MinRoomPercent"})
            if(!double.TryParse(c.Get("LocationScanner",name),NumberStyles.Float,CultureInfo.InvariantCulture,out double n) || !double.IsFinite(n)||n<0||n>100)
                throw new ArgumentException("LocationScanner "+name+" must be a percentage between 0 and 100.");
        if(c.Num("LocationScanner","AtPercent")>c.Num("LocationScanner","NearPercent")||c.Num("LocationScanner","NearPercent")>c.Num("LocationScanner","ApproachingPercent"))
            throw new ArgumentException("Location distance thresholds must satisfy At <= Near <= Approaching.");
        c.Sections["Watchlist"]["FixedWatchlist"]=string.Join(",",Fixed(c));
    }
    internal static string[] Merge(IEnumerable<string> discovered,IEnumerable<string> fixedTickers)=>DailyFavourites.Normalize(fixedTickers.Concat(discovered));
    internal static Zone[] Zones(IEnumerable<Level> input,double confluence)
    {
        var levels=input.Where(x=>x.Price>0&&double.IsFinite(x.Price)).OrderBy(x=>x.Price).ThenBy(x=>x.Name).ToArray();
        var zones=new List<Zone>();
        for(int i=0;i<levels.Length;){
            int j=i+1;
            while(j<levels.Length&&(levels[j].Price-levels[i].Price)/levels[i].Price*100<=confluence)j++;
            zones.Add(new(string.Join(" / ",levels[i..j].Select(x=>x.Name)),levels[i].Price,levels[j-1].Price,j-i));i=j;
        }
        return zones.ToArray();
    }
    internal static Result Evaluate(double? price,DateTimeOffset? asOf,IEnumerable<Level> levels,Ini c)
    {
        if(!price.HasValue||price.Value<=0||!double.IsFinite(price.Value))return new(null,asOf,null,null,null,null,null,null,"No current candle");
        double p=price.Value;
        var zones=Zones(levels,c.Num("LocationScanner","ConfluencePercent",.15));
        double Distance(Zone z)=>Math.Max(0,Math.Max(z.Low-p,p-z.High))/p*100;
        var nearest=zones.OrderBy(Distance).ThenByDescending(z=>z.Count).FirstOrDefault();
        if(nearest==null)return new(p,asOf,null,null,null,null,null,null,"No verified levels");
        // Exclude the location zone itself from both targets. Other distinct
        // zones are genuine obstacles even if only a few ticks away.
        bool atLocation=Distance(nearest)<=c.Num("LocationScanner","ApproachingPercent",.50);
        var above=zones.Where(z=>(!atLocation||z!=nearest)&&z.Low>p).OrderBy(z=>z.Low).FirstOrDefault();
        var below=zones.Where(z=>(!atLocation||z!=nearest)&&z.High<p).OrderByDescending(z=>z.High).FirstOrDefault();
        double? up=above==null?null:(above.Low-p)/p*100;
        double? down=below==null?null:(p-below.High)/p*100;
        double distance=Distance(nearest);
        string status=distance<=c.Num("LocationScanner","AtPercent",.15)?"At level":distance<=c.Num("LocationScanner","NearPercent",.30)?"Near":distance<=c.Num("LocationScanner","ApproachingPercent",.50)?"Approaching":"Away";
        if(status!="Away"&&!(up>=c.Num("LocationScanner","MinRoomPercent",2)||down>=c.Num("LocationScanner","MinRoomPercent",2)))status+=" / room not confirmed";
        return new(p,asOf,nearest,distance,above,below,up,down,status);
    }
    internal static Result Read(V2.Candle[] minute,V2.Candle[] daily,DateTimeOffset cutoff,Ini c)
    {
        var today=MarketMath.ET(cutoff).Date;
        var bars=MarketMath.DayCandles(minute,today,cutoff);
        var last=bars.LastOrDefault();
        var levels=new List<Level>();
        var previous=daily.Where(b=>V2History.Valid(b)&&b.At.UtcDateTime.Date<today).OrderBy(b=>b.At).LastOrDefault();
        if(previous!=null){
            levels.Add(new("PDH",previous.High));levels.Add(new("PDL",previous.Low));
            var day=previous.At.UtcDateTime.Date;
            var prior=MarketMath.DayCandles(minute,day,cutoff,true);
            int expected=(int)((MarketMath.RegularCloseHour(day)-9.5)*60);
            // Do not estimate a complete prior value area from a partial session.
            if(prior.Length==expected&&prior.Length>0&&MarketMath.ET(prior[0].At).TimeOfDay==TimeSpan.FromHours(9.5)&&prior.Zip(prior.Skip(1),(a,b)=>b.At-a.At==TimeSpan.FromMinutes(1)).All(v=>v)){
                double low=prior.Min(b=>b.Low),high=prior.Max(b=>b.High);
                double step=Math.Max(.01,Math.Ceiling((high-low)/48/.01)*.01);
                double origin=Math.Floor(low/step)*step;
                int count=Math.Clamp((int)Math.Floor((high-origin)/step)+1,1,64);
                var profile=CachedVolumeProfile.Estimate(day,prior,origin,step,count);
                if(profile!=null){levels.Add(new("VAH",profile.Vah));levels.Add(new("VAL",profile.Val));}
            }
        }
        var pm=bars.Where(b=>MarketMath.IsPremarket(b.At)).ToArray();
        if(pm.Length>0){levels.Add(new("PMH",pm.Max(b=>b.High)));levels.Add(new("PML",pm.Min(b=>b.Low)));}
        var result=Evaluate(last?.Close,last?.At.AddMinutes(1),levels,c);
        if(levels.Count<6&&result.Nearest!=null)result=result with{Status="Partial levels / "+result.Status};
        if(last!=null&&cutoff-last.At.AddMinutes(1)>TimeSpan.FromMinutes(10))result=result with{Status="Stale candle / "+result.Status};
        if(pm.Length>0&&MarketMath.ET(cutoff).TimeOfDay<TimeSpan.FromHours(9.5))result=result with{Status="Developing premarket / "+result.Status};
        return result;
    }
}
