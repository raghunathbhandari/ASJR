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
    public static readonly string[] Groups = ["GroupA","GroupB","GroupC"];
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
        int rows=Int("General","ResultsPerGroup"), candidates=Int("General","CandidatesPerGroup");
        if(rows<1 || rows>50 || candidates<rows || candidates>50 || Int("General","MaxDataSubscriptions") is <1 or >49 || Int("General","RefreshInterval")<1 || Int("General","RequestIntervalMs")<1000 || Int("General","StaleQuoteSeconds")<5) throw new ArgumentException("Invalid scanner limits.");
        if (Groups.Where(g=>Bool(g,"Enabled")).Sum(g=>Codes(g).Length)>10) throw new ArgumentException("IBKR permits up to 10 active scanner subscriptions.");
        foreach(var g in Groups.Where(g=>Bool(g,"Enabled")))
        {
            if(Codes(g).Length==0 || Get(g,"Instrument").Length==0 || Get(g,"LocationCode").Length==0 || Get(g,"Sort") is not ("GapDesc" or "GapAsc" or "MomentumAbs" or "MomentumDesc" or "MomentumAsc" or "ScannerRank")) throw new ArgumentException("Invalid "+g+" scanner settings.");
            if(Num(g,"MinGapPercent")<0 || Num(g,"MaxGapPercent")<0 || Num(g,"MinMomentumPercent")<0 || (Num(g,"MaxGapPercent")>0 && Num(g,"MaxGapPercent")<Num(g,"MinGapPercent"))) throw new ArgumentException("Use nonnegative threshold magnitudes.");
        }
        if(Int("Volume","AverageVolumeDays") is <1 or >60 || Num("Volume","HistoricalVolumeMultiplier")<=0 || Get("Volume","HistoryBarSize")!="5 mins") throw new ArgumentException("V1 requires 5-minute history, positive volume multiplier and 1–60 baseline days.");
        foreach(var k in new[]{"MinPrice","MaxPrice","MinVolume","MinMarketCap"}) if(Num("Filters",k)<0) throw new ArgumentException(k+" cannot be negative.");
        foreach(var k in new[]{"MinAverageVolume","MinTodayVolume","MinRelativeVolume"}) if(Num("Volume",k)<0) throw new ArgumentException(k+" cannot be negative.");
    }
}
