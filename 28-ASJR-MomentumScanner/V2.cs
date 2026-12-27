namespace ASJR.Scanner;

// V2 setup definitions. Broker scans only discover candidates; local completed-bar
// rules decide qualification. No order methods, recommendation or probability score.
internal static class V2
{
    public static readonly string[] Lists=["Gainers","Losers","GapUp","GapDown","MostActive","RTHBreakout","ORB","VWAP","HODLOD","ExtremeReversal","VolumeBreakout"];
    public static string Name(string k)=>k switch {"Gainers"=>"Top Gainers","Losers"=>"Top Losers","GapUp"=>"Gap Up","GapDown"=>"Gap Down","RTHBreakout"=>"RTH Session Breakout","MostActive"=>"Most Active","HODLOD"=>"HOD / LOD","ExtremeReversal"=>"Extreme Reversal","VolumeBreakout"=>"Volume Breakout",_=>k};
    public static bool Gap(string k)=>k is "GapUp" or "GapDown";
    public static bool Advanced(string k)=>k is not ("Gainers" or "Losers" or "MostActive" or "GapUp" or "GapDown");
    public static SortKey[] Defaults(string k)=>k switch {
        "Gainers"=>[new("Gain %",true),new("News Sentiment",true),new("Today Vol",true)],
        "Losers"=>[new("Gain %",false),new("News Sentiment",false),new("Today Vol",true)],
        "GapUp"=>[new("Gap %",true),new("News Sentiment",true),new("RVOL",true)],
        "GapDown"=>[new("Gap %",false),new("News Sentiment",false),new("RVOL",true)],
        "RTHBreakout"=>[new("Strength %",true),new("Volume Spike",true),new("RVOL",true)],
        "MostActive"=>[new("Today Vol",true),new("RVOL",true),new("ATR",true)],
        "VolumeBreakout"=>[new("Volume Spike",true),new("RVOL",true),new("Strength %",true)],
        _=>[new("Strength %",true),new("RVOL",true),new("Volume Spike",true)]
    };
    // Full same-time RVOL history is optional; an enabled filter always requires it.
    public static bool NeedsLegacyVolume(Ini c,IEnumerable<string> lists)=>c.Bool("Volume","LegacyRvolHistory")||lists.Any(k=>c.Num(k,"MinRVOL")>0);
    public static int[] DecisionKinds(bool legacy)=>legacy?[1,0,5]:[1,0];
    public static readonly string[] DecisionOrder=["ORB","RTHBreakout","ExtremeReversal","VolumeBreakout","HODLOD","VWAP","Gainers","Losers","GapUp","GapDown","MostActive"];
    public static SortKey[] FastDefaults(string k)=>k=="MostActive"?[new("Today Vol",true),new("ATR",true),new("Gain %",true)]:Defaults(k).Select(x=>x.Column=="RVOL"?new SortKey("Today Vol",true):x).ToArray();
    // Previous release defaults, used once to migrate untouched presets.
    static SortKey[] PreviousDefaults(string k)=>k switch {
        "Gainers"=>[new("Gap %",true),new("News Sentiment",true),new("Today Vol",true)],
        "Losers"=>[new("Gap %",false),new("News Sentiment",false),new("Today Vol",true)],
        "MostActive"=>[new("Today Vol",true),new("RVOL",true),new("ATR",true)],
        "VolumeBreakout"=>[new("Volume Spike",true),new("RVOL",true),new("ATR",true)],
        _=>[new("Strength %",true),new("RVOL",true),new("Today Vol",true)]
    };
    public static string? BrowserExecutable(string name)=>name.Trim().ToLowerInvariant() switch{
        "" or "system default" or "default"=>null,
        "chrome" or "google chrome"=>"chrome.exe",
        "edge" or "microsoft edge"=>"msedge.exe",
        "firefox" or "mozilla firefox"=>"firefox.exe",
        _=>throw new ArgumentException("UI Browser must be System Default, Chrome, Edge or Firefox.")
    };
    public static string ColumnLabel(string k,string col)=>col switch{
        "News Sentiment"=>"News",
        "Volume Spike"=>"Volume Spike (x)",
        "Strength %"=>k=="RTHBreakout"?"PMH Distance %":k=="VWAP"?"Crossover %":k=="ExtremeReversal"?"Reversal %":"Breakout %",
        "Level"=>k=="RTHBreakout"?"PMH Break Level":k=="ORB"?"Opening Range Level":k=="VWAP"?"VWAP Level":k=="ExtremeReversal"?"Extreme Price":"Breakout Level",
        _=>col
    };
    public static string[] DisplayColumns(string k,IEnumerable<SortKey> keys,IEnumerable<string> columns)
    {
        var all=columns.ToArray();
        var front=new[]{"Cached Chart","Ticker"}.Concat(keys.Select(x=>x.Column));
        if(Advanced(k))front=front.Concat(new[]{"Side","Level","Price","Signal UK"});
        if(k=="RTHBreakout")front=front.Concat(new[]{"PMH","PML","Signal Break %"});
        return front.Concat(all).Where(x=>all.Contains(x)).Distinct().ToArray();
    }
    public static bool Upgrade(Ini c)
    {
        // Add only missing fields. Existing V1 connection, provider and filter settings survive.
        bool changed=false;
        if(!c.Sections.ContainsKey("Gainers")||!c.Sections.ContainsKey("MostActive"))return false;
        foreach(var k in Lists){
            if(!c.Sections.TryGetValue(k,out var s)){
                c.Sections[k]=s=new(StringComparer.OrdinalIgnoreCase){
                    ["ScanCode"]=k switch{"Losers"=>"TOP_PERC_LOSE","GapUp"=>"HIGH_OPEN_GAP","GapDown"=>"LOW_OPEN_GAP","RTHBreakout"=>"TOP_PERC_GAIN",_=>"MOST_ACTIVE"},
                    ["Instrument"]="STK",["LocationCode"]="STK.US.MAJOR",["ResultsPerScan"]=k=="RTHBreakout"?"20":"10",
                    ["MinPrice"]="20",["MaxPrice"]="0",["MinAverageVolume"]="1000000",
                    ["MinTodayVolume"]="0",["MinGainPercent"]=k=="RTHBreakout"?"3":"0",["MinMarketCap"]="0"};
                changed=true;
            }
            foreach(var p in new Dictionary<string,string>{
                ["MinRVOL"]="0",["MinATR"]="0",["MinMovePercent"]=k is "ExtremeReversal" or "Losers"?"3":Gap(k)?"2":"0.1",
                ["OpeningRangeMinutes"]="5",["VolumeSpikeMultiple"]="2",
                ["ReversalPullbackPercent"]="0.5",["Sort"]=BoardSort.Format(Defaults(k))})
                changed=s.TryAdd(p.Key,p.Value)||changed;
        }
        if(!c.Sections.TryGetValue("V2",out var cfg)){
            c.Sections["V2"]=cfg=new(StringComparer.OrdinalIgnoreCase);
            changed=true;
        }
        changed=cfg.TryAdd("AutoScan","True")||changed;
        changed=cfg.TryAdd("RefreshSeconds","300")||changed;
        changed=cfg.TryAdd("BackdateEnabled","False")||changed;
        changed=cfg.TryAdd("Backdate","")||changed;
        if(!cfg.TryGetValue("SortDefaultsVersion",out var migration)||migration!="2"){
            foreach(var k in Lists){
                var section=c.Sections[k];
                string previous=BoardSort.Format(PreviousDefaults(k));
                // Preserve custom saved priorities; change only exact old defaults.
                if(section.TryGetValue("Sort",out var sort)&&sort==previous)
                    section["Sort"]=BoardSort.Format(Defaults(k));
            }
            cfg["SortDefaultsVersion"]="2";changed=true;
        }
        if(!c.Sections.TryGetValue("UI",out var ui)){
            c.Sections["UI"]=ui=new(StringComparer.OrdinalIgnoreCase);changed=true;
        }
        changed=ui.TryAdd("Browser","System Default")||changed;
        return changed;
    }
    public static void Validate(Ini c)
    {
        _ = BrowserExecutable(c.Get("UI","Browser","System Default"));
        if(Backdate.Enabled(c))_ = Backdate.Cutoff(c);
        if(c.Int("V2","RefreshSeconds")!=300)throw new ArgumentException("V2 refresh is fixed at 300 seconds.");
        foreach(var k in Lists){
            foreach(var f in new[]{"MinRVOL","MinATR","MinMovePercent","VolumeSpikeMultiple","ReversalPullbackPercent"})
                if(!double.TryParse(c.Get(k,f),System.Globalization.NumberStyles.Float,System.Globalization.CultureInfo.InvariantCulture,out double v)||!double.IsFinite(v)||v<0)throw new ArgumentException(Name(k)+" "+f+" must be nonnegative.");
            if(c.Int(k,"OpeningRangeMinutes") is not (1 or 5 or 15 or 30))throw new ArgumentException("Opening range must be 1, 5, 15 or 30 minutes.");
        }
    }
    public sealed record Candle(DateTimeOffset At,double Open,double High,double Low,double Close,double Volume);
    public sealed record Signal(string Side,double Strength,double Level,double? VolumeSpike,DateTimeOffset At);
    public static Candle[] Aggregate(IEnumerable<Candle> bars,int minutes)
    {
        if(minutes<1||60%minutes!=0)throw new ArgumentOutOfRangeException(nameof(minutes));
        return bars.OrderBy(b=>b.At).GroupBy(b=>b.At.ToUnixTimeSeconds()/(minutes*60)).Where(g=>g.Count()==minutes && g.Select((b,i)=>b.At==g.First().At.AddMinutes(i)).All(x=>x))
            .Select(g=>new Candle(DateTimeOffset.FromUnixTimeSeconds(g.Key*minutes*60),g.First().Open,g.Max(b=>b.High),g.Min(b=>b.Low),g.Last().Close,g.Sum(b=>b.Volume))).ToArray();
    }
    public static double? Atr(IEnumerable<Candle> daily)
    {
        var a=daily.OrderBy(b=>b.At).TakeLast(15).ToArray();
        if(a.Length<15)return null;
        return a.Skip(1).Select((b,i)=>Math.Max(b.High-b.Low,Math.Max(Math.Abs(b.High-a[i].Close),Math.Abs(b.Low-a[i].Close)))).Average();
    }
    static double Pct(double a,double b)=>100*(a/b-1);
    public static Signal? EvaluateSession(string k,IEnumerable<Candle> input,Ini c,DateTimeOffset cutoff)
    {
        if(k=="RTHBreakout")return ReviewPremarket(input,c,cutoff).Confirmed;
        var bars=SessionMinutes(input,cutoff);
        for(int n=bars.Length;n>=2;n--){
            var signal=EvaluateCore(k,bars[..n],c,bars[n-1].At.AddMinutes(1));if(signal!=null)return signal;
        }
        return null;
    }
    public static Signal? EvaluateLatest(string k,IEnumerable<Candle> input,Ini c,DateTimeOffset now)
    {
        if(k=="RTHBreakout"){var s=ReviewPremarket(input,c,now).Confirmed;return s!=null&&s.At>now.AddMinutes(-5)?s:null;}
        var bars=SessionMinutes(input,now);
        for(int n=bars.Length;n>=2&&bars[n-1].At.AddMinutes(1)>now.AddMinutes(-5);n--){
            var found=EvaluateCore(k,bars[..n],c,bars[n-1].At.AddMinutes(1));
            if(found!=null)return found;
        }
        return null;
    }
    public sealed record RthReview(double? Distance,double? VolumeSpike,DateTimeOffset? AttemptAt,Signal? Confirmed,string Reason,DateTimeOffset? LastCloseAt);
    public static RthReview ReviewPremarket(IEnumerable<Candle> input,Ini c,DateTimeOffset now)
    {
        var date=MarketMath.ET(now).Date;
        var bars=input.Where(b=>b.At.AddMinutes(1)<=now&&MarketMath.ET(b.At).Date==date&&V2History.Valid(b)).OrderBy(b=>b.At).ToArray();
        var pre=bars.Where(b=>MarketMath.ET(b.At).TimeOfDay>=TimeSpan.FromHours(4)&&MarketMath.ET(b.At).TimeOfDay<TimeSpan.FromHours(9.5)).ToArray();
        var rth=bars.Where(b=>MarketMath.ET(b.At).TimeOfDay>=TimeSpan.FromHours(9.5)&&MarketMath.ET(b.At).TimeOfDay<TimeSpan.FromHours(16)).ToArray();
        if(rth.Length==0)return new(null,null,null,null,"No completed RTH candles",null);
        var last=rth[^1];var lastAt=last.At.AddMinutes(1);
        if(pre.Length==0)return new(null,null,null,null,"Premarket candles unavailable",lastAt);
        double high=pre.Max(b=>b.High),distance=Pct(last.Close,high);
        double? Spike(Candle bar){
            var prior=bars.Where(b=>b.At<bar.At).TakeLast(20).ToArray();
            double avg=prior.Length==20?prior.Average(b=>b.Volume):0;
            return avg>0?bar.Volume/avg:null;
        }
        if(pre.Length<20)return new(distance,Spike(last),null,null,$"Premarket bars {pre.Length}/20",lastAt);
        double threshold=c.Num("RTHBreakout","MinMovePercent"), trigger=high*(1+threshold/100);
        double minimumSpike=c.Num("RTHBreakout","VolumeSpikeMultiple");
        Signal? confirmed=null;DateTimeOffset? attemptAt=null;double? attemptSpike=null;
        bool openedAbove=MarketMath.ET(rth[0].At).TimeOfDay==TimeSpan.FromHours(9.5)&&rth[0].Open>trigger;
        string reason=openedAbove?"Opened above trigger; no new cross":"No confirmed PMH cross";
        for(int i=0;i<rth.Length;i++){
            var bar=rth[i];
            // A missing unrelated minute earlier in the session must not veto a
            // later observed adjacent crossing. Never bridge a gap at the cross.
            bool adjacent=i==0?MarketMath.ET(bar.At).TimeOfDay==TimeSpan.FromHours(9.5):bar.At==rth[i-1].At.AddMinutes(1);
            double before=i==0?bar.Open:rth[i-1].Close;
            bool crossesHigh=before<=high&&bar.Close>high;
            bool crossesTrigger=before<=trigger&&bar.Close>=trigger&&bar.Close>high&&(before<trigger||bar.Close>trigger);
            if(!crossesHigh&&!crossesTrigger)continue;
            attemptAt=bar.At.AddMinutes(1);attemptSpike=Spike(bar);
            if(!adjacent){reason="Missing adjacent minute at cross";continue;}
            if(!crossesTrigger){reason="PMH crossed; minimum move not met";continue;}
            if(attemptSpike==null){reason="Crossed PMH; volume baseline unavailable";continue;}
            if(attemptSpike<minimumSpike){reason=$"Crossed PMH; volume {attemptSpike:0.00}x below {minimumSpike:0.##}x";continue;}
            confirmed=new("Long",Pct(bar.Close,high),high,attemptSpike,attemptAt.Value);
            reason="Confirmed PMH breakout";
        }
        if(confirmed==null&&attemptAt==null&&!openedAbove)reason=distance>0?"Above PMH; no observed cross":"At/below PMH; no breakout";
        if(confirmed!=null)reason="Confirmed PMH breakout";
        return new(distance,attemptAt.HasValue?attemptSpike:Spike(last),attemptAt,confirmed,reason,lastAt);
    }
    public static Signal? PremarketBreak(IEnumerable<Candle> input,Ini c,DateTimeOffset now)
    {
        var review=ReviewPremarket(input,c,now);
        return review.Confirmed is { } s&&s.At==review.LastCloseAt&&now-s.At<=TimeSpan.FromMinutes(10)?s:null;
    }
    public static (double? High,double? Low) PremarketRange(IEnumerable<Candle> input,DateTimeOffset now){var a=input.Where(b=>b.At.AddMinutes(1)<=now&&MarketMath.ET(b.At).Date==MarketMath.ET(now).Date&&MarketMath.ET(b.At).TimeOfDay>=TimeSpan.FromHours(4)&&MarketMath.ET(b.At).TimeOfDay<TimeSpan.FromHours(9.5)&&V2History.Valid(b)).ToArray();return a.Length==0?(null,null):(a.Max(b=>b.High),a.Min(b=>b.Low));}
    public static Signal? Evaluate(string k,IEnumerable<Candle> input,Ini c,DateTimeOffset now)
    {
        if(k=="RTHBreakout")return PremarketBreak(input,c,now);
        return EvaluateCore(k,SessionMinutes(input,now),c,now);
    }
    static Candle[] SessionMinutes(IEnumerable<Candle> input,DateTimeOffset now)
    {
        var date=MarketMath.ET(now).Date;
        return input.Where(b=>b.At.AddMinutes(1)<=now && MarketMath.ET(b.At).Date==date
            && MarketMath.ET(b.At).TimeOfDay>=TimeSpan.FromHours(9.5) && MarketMath.ET(b.At).TimeOfDay<TimeSpan.FromHours(16)
            && b.Low>0 && b.High>=b.Low && b.Volume>=0).OrderBy(b=>b.At).ToArray();
    }
    static Signal? EvaluateCore(string k,Candle[] a,Ini c,DateTimeOffset now)
    {
        if(a.Length<2||now-a[^1].At.AddMinutes(1)>TimeSpan.FromMinutes(10)
            ||MarketMath.ET(a[0].At).TimeOfDay!=TimeSpan.FromHours(9.5)
            ||a.Where((b,i)=>b.At!=a[0].At.AddMinutes(i)).Any())return null;
        var last=a[^1];var prev=a[^2];var prior=a[..^1];double threshold=c.Num(k,"MinMovePercent");
        double? spike=null;
        if(prior.Length>=20){double avg=prior.TakeLast(20).Average(b=>b.Volume);if(avg>0)spike=last.Volume/avg;}
        Signal? Cross(double high,double low)
        {
            if(prev.Close<=high && last.Close>high && Pct(last.Close,high)>=threshold)return new("Long",Pct(last.Close,high),high,spike,last.At.AddMinutes(1));
            if(prev.Close>=low && last.Close<low && -Pct(last.Close,low)>=threshold)return new("Short",-Pct(last.Close,low),low,spike,last.At.AddMinutes(1));
            return null;
        }
        switch(k){
            case "ORB":
                int n=c.Int(k,"OpeningRangeMinutes",5);
                return prior.Length>=n?Cross(prior.Take(n).Max(b=>b.High),prior.Take(n).Min(b=>b.Low)):null;
            case "HODLOD":
                return Cross(prior.Max(b=>b.High),prior.Min(b=>b.Low));
            case "VWAP":
                double? Vwap(Candle[] bars){double v=bars.Sum(b=>b.Volume);return v>0?bars.Sum(b=>(b.High+b.Low+b.Close)/3*b.Volume)/v:null;}
                double? old=Vwap(prior),current=Vwap(a);
                if(old is not double o||current is not double v)return null;
                if(prev.Close<=o&&last.Close>v&&Pct(last.Close,v)>=threshold)return new("Long",Pct(last.Close,v),v,spike,last.At.AddMinutes(1));
                if(prev.Close>=o&&last.Close<v&&-Pct(last.Close,v)>=threshold)return new("Short",-Pct(last.Close,v),v,spike,last.At.AddMinutes(1));
                return null;
            case "ExtremeReversal":
                if(prior.Length<30)return null;
                double high=prior.Max(b=>b.High),low=prior.Min(b=>b.Low),open=a[0].Open;
                double retrace=c.Num(k,"ReversalPullbackPercent");
                if(Pct(high,open)>=threshold && -Pct(last.Close,high)>=retrace && last.Close<prev.Low)
                    return new("Short",-Pct(last.Close,high),high,spike,last.At.AddMinutes(1));
                if(-Pct(low,open)>=threshold && Pct(last.Close,low)>=retrace && last.Close>prev.High)
                    return new("Long",Pct(last.Close,low),low,spike,last.At.AddMinutes(1));
                return null;
            case "VolumeBreakout":
                if(spike is not double s||s<c.Num(k,"VolumeSpikeMultiple"))return null;
                var recent=prior.TakeLast(20).ToArray();
                return Cross(recent.Max(b=>b.High),recent.Min(b=>b.Low));
            default:return null;
        }
    }
}

