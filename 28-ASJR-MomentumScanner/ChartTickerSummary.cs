using System.Globalization;
namespace ASJR.Scanner;

internal sealed record ChartSummaryLine(string Text,string? Url=null,string? Tip=null);
internal sealed record ChartTickerSummary(ChartSummaryLine Fundamentals,ChartSummaryLine News1,ChartSummaryLine News2)
{
    public static ChartTickerSummary Message(string text)=>new(new(text),new(""),new(""));
    internal static string OneLine(string? value)=>string.Join(" ",(value??"").Split((char[]?)null,StringSplitOptions.RemoveEmptyEntries));
    internal static string? HttpsUrl(string? value)=>Uri.TryCreate(value,UriKind.Absolute,out var uri)&&uri.Scheme==Uri.UriSchemeHttps?uri.AbsoluteUri:null;
    internal static YahooHeadline[] RecentHeadlines(IEnumerable<YahooHeadline>? rows,DateTimeOffset now,TimeSpan maxAge)=>
        (rows??[]).Where(x=>!string.IsNullOrWhiteSpace(x.Title)&&x.Published.HasValue&&x.Published.Value<=now&&now-x.Published.Value<=maxAge)
        .OrderByDescending(x=>x.Published).DistinctBy(x=>OneLine(x.Title),StringComparer.OrdinalIgnoreCase).Take(2).ToArray();
    internal static ChartSummaryLine Headline(YahooHeadline row,bool cached)
    {
        var stamp=CachedChartMath.UKTime(row.Published!.Value).ToString("dd MMM HH:mm",CultureInfo.InvariantCulture);
        string source=OneLine(row.Source);
        string title=OneLine(row.Title);
        string text=$"{(cached?"Cached news":"News")} | {stamp} UK | {(source.Length>0?source+" | ":"")}{title}";
        return new(text,HttpsUrl(row.Url),text);
    }
    internal static string? QuarterlyRevenueText(double? amount,string? period,string? currency,DateTimeOffset? checkedAt,DateTimeOffset now,TimeSpan refreshAge,TimeSpan periodAge)
    {
        if(amount is not double value||!double.IsFinite(value)||value<0||!Enrichment.Fresh(checkedAt,now,refreshAge)||
           !DateTimeOffset.TryParse(period,CultureInfo.InvariantCulture,DateTimeStyles.AssumeUniversal,out var quarter)||!Enrichment.Fresh(quarter,now,periodAge))return null;
        string units=Math.Abs(value)>=1e12?(value/1e12).ToString("0.##",CultureInfo.InvariantCulture)+"T":
                     Math.Abs(value)>=1e9?(value/1e9).ToString("0.##",CultureInfo.InvariantCulture)+"B":
                     Math.Abs(value)>=1e6?(value/1e6).ToString("0.##",CultureInfo.InvariantCulture)+"M":
                     Math.Abs(value)>=1e3?(value/1e3).ToString("0.##",CultureInfo.InvariantCulture)+"K":value.ToString("0.##",CultureInfo.InvariantCulture);
        string c=OneLine(currency).ToUpperInvariant();
        if(c.Length!=3||!c.All(char.IsAsciiLetter))c="currency N/A";
        return $"Qtr revenue {units} {c} ({quarter:dd MMM yy})";
    }
}
