using System.Globalization;
using System.Text;
namespace ASJR.Scanner;
internal sealed class Ini
{
    public Dictionary<string, Dictionary<string,string>> Sections { get; } = new(StringComparer.OrdinalIgnoreCase);
    public static Ini Parse(string text)
    {
        var ini = new Ini(); Dictionary<string,string>? section = null;
        foreach (var raw in text.Split('\n'))
        {
            var line = raw.Trim();
            if (line.Length == 0 || line.StartsWith(';') || line.StartsWith('#')) continue;
            if (line.StartsWith('[') && line.EndsWith(']'))
            {
                var name = line[1..^1].Trim();
                if (!ini.Sections.TryGetValue(name, out section)) ini.Sections[name] = section = new(StringComparer.OrdinalIgnoreCase);
                continue;
            }
            var i = line.IndexOf('=');
            if (section == null || i <= 0) throw new FormatException("Invalid INI line: " + line);
            section[line[..i].Trim()] = line[(i+1)..].Trim();
        }
        return ini;
    }
    public static Ini Load(string path) => Parse(File.ReadAllText(path));
    public string Get(string section,string key,string fallback="") => Sections.TryGetValue(section,out var map) && map.TryGetValue(key,out var val) ? val : fallback;
    public int Int(string s,string k,int fallback=0) => int.TryParse(Get(s,k),NumberStyles.Integer,CultureInfo.InvariantCulture,out var v) ? v : fallback;
    public double Num(string s,string k,double fallback=0) => double.TryParse(Get(s,k),NumberStyles.Float,CultureInfo.InvariantCulture,out var v) && double.IsFinite(v) ? v : fallback;
    public bool Bool(string s,string k,bool fallback=false) => bool.TryParse(Get(s,k),out var v) ? v : fallback;
    public string[] Codes(string s) => Get(s,"ScanCodes").Split(',',StringSplitOptions.TrimEntries|StringSplitOptions.RemoveEmptyEntries).Distinct().ToArray();
    // Legacy groups remain available to the V1 arithmetic tests; discovery uses two independent scans.
    public static readonly string[] Groups = ["GroupA","GroupB","GroupC"];
    public static readonly string[] DiscoveryLists=["Gainers","MostActive"];
    public string DiscoveryCode(string list)=>Get(list,"ScanCode");
    public int ScanRows(string list)=>Int(list,"ResultsPerScan",20);
    public int MaxScanRows=>V2.Lists.Max(ScanRows);
    public bool UpgradeMomentumPreset()
    {
        if(Sections.ContainsKey("Gainers") && Sections.ContainsKey("MostActive") && Sections.ContainsKey("Momentum") && Sections.ContainsKey("Discovery"))return false;
        UpgradeDiscovery();
        var cycle=Sections["Discovery"];
        foreach(var list in DiscoveryLists){
            var values=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase){
                ["ScanCode"]=Get("Discovery",list+"ScanCode",list=="Gainers"?"TOP_PERC_GAIN":"MOST_ACTIVE"),
                ["Instrument"]=Get("Discovery","Instrument","STK"),["LocationCode"]=Get("Discovery","LocationCode","STK.US.MAJOR"),
                ["ResultsPerScan"]="20",["MinPrice"]="20",["MaxPrice"]="0",["MinAverageVolume"]="1000000",["MinTodayVolume"]="0",["MinGainPercent"]=list=="Gainers"?"3":"0",["MinMarketCap"]="0"
            };
            foreach(var p in cycle.Where(p=>p.Key.StartsWith("Filter.",StringComparison.OrdinalIgnoreCase)))
                if(!ManagedFilterTags.Contains(p.Key[7..]))values[p.Key]=p.Value;
            Sections.TryAdd(list,values);
        }
        foreach(var key in new[]{"GainersScanCode","MostActiveScanCode","Instrument","LocationCode","ResultsPerScan"})cycle.Remove(key);
        foreach(var key in cycle.Keys.Where(k=>k.StartsWith("Filter.",StringComparison.OrdinalIgnoreCase)).ToArray())cycle.Remove(key);
        Sections.Remove("Filters");
        if(Sections.TryGetValue("Volume",out var vol))foreach(var key in new[]{"MinAverageVolume","MinTodayVolume","MinRelativeVolume"})vol.Remove(key);
        Sections.TryAdd("Momentum",new(StringComparer.OrdinalIgnoreCase){["TopCount"]="10",["MinGapPercent"]="2",["Min5mPercent"]="0.3",["Min15mPercent"]="0.5",["Min30mPercent"]="1",["MinRelativeVolume"]="2",["MinNewsScore"]="7",["MinRevenueGrowth"]="0"});
        return true;
    }
    public bool UpgradeYahoo()
    {
        if(!Sections.TryGetValue("Enrichment",out var section))Sections["Enrichment"]=section=new(StringComparer.OrdinalIgnoreCase);
        bool changed=false;
        foreach(var (key,value) in new[]{("YahooEnabled","True"),("PythonExecutable","python"),("YahooWorkers","10"),("NewsRefreshMinutes","5"),("EarningsRefreshMinutes","60"),("FinancialRefreshMinutes","1440"),("YahooTimeoutSeconds","180"),("FallbackTickers","")})changed=section.TryAdd(key,value)||changed;
        return changed;
    }
    public bool UpgradeBulk()
    {
        if(!Sections.TryGetValue("General",out var general))return false;
        bool changed=general.TryAdd("HistoryBatchSize","5");
        changed=general.TryAdd("MaxInitialHistoryInFlight","5")||changed;
        // Migrate only the old default values; retain custom settings.
        if(general.GetValueOrDefault("HistoryPacingVersion")!="208"){
            if(general.GetValueOrDefault("RequestIntervalMs") is "1500" or "1000")general["RequestIntervalMs"]="500";
            if(general.GetValueOrDefault("MaxInitialHistoryInFlight")=="10"&&Int("General","HistoryBatchSize",5)<=5)general["MaxInitialHistoryInFlight"]="5";
            general["HistoryPacingVersion"]="208";changed=true;
        }
        if(Sections.TryGetValue("Volume",out var volume))changed=volume.TryAdd("LegacyRvolHistory","False")||changed;
        return changed;
    }
    static readonly HashSet<string> ManagedFilterTags=new(new[]{"priceAbove","priceBelow","volumeAbove","avgVolumeAbove","changePercAbove","usdMarketCapAbove"},StringComparer.OrdinalIgnoreCase);
    public List<KeyValuePair<string,string>> ScannerTags(string list)
    {
        var tags=Sections[list].Where(p=>p.Key.StartsWith("Filter.",StringComparison.OrdinalIgnoreCase)&&!ManagedFilterTags.Contains(p.Key[7..])).Select(p=>new KeyValuePair<string,string>(p.Key[7..],p.Value)).ToList();
        foreach(var (key,tag) in new[]{("MinAverageVolume","avgVolumeAbove"),("MinGainPercent","changePercAbove"),("MinMarketCap","usdMarketCapAbove")})
            if(Num(list,key)>0)tags.Add(new(tag,Num(list,key).ToString(CultureInfo.InvariantCulture)));
        return tags;
    }
    public bool UpgradeDiscovery()
    {
        if(Sections.ContainsKey("Discovery"))return false;
        Sections["Discovery"]=new(StringComparer.OrdinalIgnoreCase){
            ["GainersScanCode"]="TOP_PERC_GAIN",["MostActiveScanCode"]="MOST_ACTIVE",
            ["Instrument"]=Get("GroupA","Instrument","STK"),["LocationCode"]=Get("GroupA","LocationCode","STK.US.MAJOR"),
            ["ResultsPerScan"]=Math.Clamp(Int("General","ResultsPerGroup",10),1,50).ToString(CultureInfo.InvariantCulture),
            ["Sort"]="ScannerRank",["AutoRescan"]="True",["RescanIntervalSeconds"]="60",["ScanTimeoutSeconds"]="30",["HistoryTimeoutSeconds"]="60"
        };
        return true;
    }
    public override string ToString()
    {
        var b = new StringBuilder();
        foreach(var s in Sections) { b.AppendLine("["+s.Key+"]"); foreach(var p in s.Value) b.AppendLine(p.Key+"="+p.Value); b.AppendLine(); }
        return b.ToString();
    }
    public void Save(string path) { File.WriteAllText(path+".tmp",ToString()); File.Move(path+".tmp",path,true); }
    public void Validate()
    {
        if (Int("Connection","Port") is <1 or >65535 || Int("Connection","ClientId",-1)<0 || Get("Connection","Host").Length==0) throw new ArgumentException("Invalid connection.");
        if (Int("Connection","MarketDataType",1) is not (1 or 2 or 3 or 4)) throw new ArgumentException("MarketDataType must be 1, 2, 3 or 4.");
        UpgradeMomentumPreset();UpgradeBulk();UpgradeYahoo();V2.Upgrade(this);V2.Validate(this);LocationScanner.Validate(this);
        if( Int("General","MaxDataSubscriptions") is <1 or >49 || Int("General","RefreshInterval")<1 || Int("General","RequestIntervalMs")<500 || Int("General","StaleQuoteSeconds")<5) throw new ArgumentException("Invalid scanner limits.");
        int batch=Int("General","HistoryBatchSize"),inFlight=Int("General","MaxInitialHistoryInFlight");
        if(batch is <1 or >10 || inFlight is <1 or >20 || batch>inFlight)throw new ArgumentException("History batch size must be 1–10 and no greater than the initial history concurrency limit (1–20).");
        foreach(var list in V2.Lists){
            if(string.IsNullOrWhiteSpace(DiscoveryCode(list)) || Get(list,"Instrument").Length==0 || Get(list,"LocationCode").Length==0 || ScanRows(list) is <1 or >50)throw new ArgumentException("Invalid "+list+" scanner settings.");
            foreach(var k in new[]{"MinPrice","MaxPrice","MinAverageVolume","MinTodayVolume","MinGainPercent","MinMarketCap"})
                if(!double.TryParse(Get(list,k),NumberStyles.Float,CultureInfo.InvariantCulture,out var v)||!double.IsFinite(v)||v<0)throw new ArgumentException(list+" "+k+" must be a nonnegative number.");
            if(Num(list,"MaxPrice")>0 && Num(list,"MaxPrice")<Num(list,"MinPrice"))throw new ArgumentException(list+" maximum price below minimum.");
            if(Num(list,"MinTodayVolume")>int.MaxValue || Num(list,"MinTodayVolume")%1!=0)throw new ArgumentException(list+" minimum today volume must be a whole number up to "+int.MaxValue);
        }
        if(Get("Discovery","Sort") is not ("ScannerRank" or "GainDesc" or "MomentumAbs" or "VolumeDesc"))throw new ArgumentException("Invalid discovery sort.");
        if(Int("Momentum","TopCount") is <1 or >50)throw new ArgumentException("Momentum TopCount must be 1–50.");
        foreach(var k in new[]{"MinGapPercent","Min5mPercent","Min15mPercent","Min30mPercent","MinRelativeVolume","MinNewsScore","MinRevenueGrowth"})
            if(!double.TryParse(Get("Momentum",k),NumberStyles.Float,CultureInfo.InvariantCulture,out var v)||!double.IsFinite(v)||v<0)throw new ArgumentException("Momentum "+k+" must be a nonnegative number.");
        if(Int("Enrichment","YahooWorkers") is <1 or >10 || Int("Enrichment","NewsRefreshMinutes")<1 || Int("Enrichment","EarningsRefreshMinutes")<5 || Int("Enrichment","FinancialRefreshMinutes")<60 || Int("Enrichment","YahooTimeoutSeconds")<30 || Int("Enrichment","MaxNewsAgeHours")<1 || string.IsNullOrWhiteSpace(Get("Enrichment","PythonExecutable")))throw new ArgumentException("Invalid Yahoo enrichment settings.");
        if(Num("Momentum","MinNewsScore")>10)throw new ArgumentException("News score must be 0–10.");
        if(Int("Discovery","RescanIntervalSeconds",60)<10 || Int("Discovery","ScanTimeoutSeconds",30)<5 || Int("Discovery","HistoryTimeoutSeconds",60)<10)throw new ArgumentException("Invalid discovery timing (scan interval ≥10s, scan timeout ≥5s, history timeout ≥10s).");
        if(!bool.TryParse(Get("Volume","LegacyRvolHistory"),out _))throw new ArgumentException("LegacyRvolHistory must be True or False.");
        if(Int("Volume","AverageVolumeDays") is <1 or >60 || Num("Volume","HistoricalVolumeMultiplier")<=0 || Get("Volume","HistoryBarSize")!="5 mins") throw new ArgumentException("V1 requires 5-minute history, positive volume multiplier and 1–60 baseline days.");

    }
}

