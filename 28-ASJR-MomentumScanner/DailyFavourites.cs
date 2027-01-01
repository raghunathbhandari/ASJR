using System.Text.Json;
namespace ASJR.Scanner;

// Local, calendar-day watchlist only. Never submits orders or resolves contracts.
internal sealed class DailyFavourites
{
    readonly string home;
    string[] symbols=[],fixedSymbols=[];
    public DateOnly Day{get;private set;}
    public int Revision{get;private set;}
    public string? Error{get;private set;}
    public IReadOnlyList<string> Symbols=>Normalize(fixedSymbols.Concat(symbols));
    public bool IsFixed(string? symbol)=>symbol!=null&&fixedSymbols.Contains(symbol,StringComparer.OrdinalIgnoreCase);
    public void SetFixed(IEnumerable<string> values){var next=Normalize(values);if(!fixedSymbols.SequenceEqual(next,StringComparer.OrdinalIgnoreCase)){fixedSymbols=next;Revision++;}}
    public DailyFavourites(string home)=>this.home=home;
    public static DateOnly UkDay(DateTimeOffset now)=>DateOnly.FromDateTime(CachedChartMath.UKTime(now).Date);
    string FilePath=>Path.Combine(home,"Watchlists",Day.ToString("yyyy-MM-dd",System.Globalization.CultureInfo.InvariantCulture)+".json");
    internal static string[] Normalize(IEnumerable<string> values)=>values.Select(ScannerManager.NormalizeWorkspaceSymbol).OfType<string>().Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
    internal static string[] Dropdown(IEnumerable<string> favourites,IEnumerable<string> scanned,bool onlyFavourites)=>Normalize(onlyFavourites?favourites:favourites.Concat(scanned.OrderBy(x=>x,StringComparer.OrdinalIgnoreCase)));
    public bool EnsureDay(DateOnly day)
    {
        if(Day==day)return false;
        Day=day;symbols=[];Error=null;Revision++;
        try{
            symbols=Normalize(JsonSerializer.Deserialize<string[]>(File.ReadAllText(FilePath))??throw new InvalidDataException("Watchlist is not a ticker list."));
        }catch(FileNotFoundException){}catch(DirectoryNotFoundException){}catch(Exception ex){Error=ex.GetBaseException().Message;}
        return true;
    }
    public bool Contains(string? symbol)=>IsFixed(symbol)||symbol!=null&&symbols.Contains(symbol,StringComparer.OrdinalIgnoreCase);
    public bool Set(string raw,bool add)
    {
        string symbol=ScannerManager.NormalizeWorkspaceSymbol(raw)??throw new ArgumentException("Enter a valid US stock or ETF ticker.");
        if(Day==default)throw new InvalidOperationException("Watchlist date not initialized.");
        if(Error!=null)throw new IOException("Watchlist could not be read; existing file was not overwritten. "+Error);
        if(symbols.Contains(symbol,StringComparer.OrdinalIgnoreCase)==add)return false;
        string[] next=add?symbols.Append(symbol).ToArray():symbols.Where(x=>!x.Equals(symbol,StringComparison.OrdinalIgnoreCase)).ToArray();
        string path=FilePath,tmp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
        try{
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            File.WriteAllText(tmp,JsonSerializer.Serialize(next));
            File.Move(tmp,path,true);
            symbols=next;Revision++;
            return true;
        }finally{try{if(File.Exists(tmp))File.Delete(tmp);}catch{}}
    }
}
