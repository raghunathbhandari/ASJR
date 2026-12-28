using System.Globalization;
namespace ASJR.Scanner;

// Preview only: the workspace must never interpret an editable line as a
// broker order. Price rounding here is for visual US-share preview, not a
// contract market-rule validation for execution.
internal sealed record ChartOrderDraft(bool Buy,bool Market,int Quantity,double Entry,double Stop,double Target)
{
    public static double Round(double price)=>Math.Round(price,2,MidpointRounding.AwayFromZero);
    public static ChartOrderDraft Create(bool buy,bool market,int quantity,double entry,double stopPercent,double targetPercent)
       =>new(buy,market,quantity,Round(entry),Round(entry*(1+(buy?-1:1)*stopPercent/100)),Round(entry*(1+(buy?1:-1)*targetPercent/100)));
    public bool Valid=>Quantity>0&&double.IsFinite(Entry)&&double.IsFinite(Stop)&&double.IsFinite(Target)&&Entry>0&&Stop>0&&Target>0&&
        (Buy?Stop<Entry&&Target>Entry:Stop>Entry&&Target<Entry);
    public double Risk=>Quantity*Math.Abs(Entry-Stop);
    public double Reward=>Quantity*Math.Abs(Target-Entry);
    public ChartOrderDraft Move(string name,double value)=>name switch{
        "Entry" when !Market=>this with{Entry=Round(value)},
        "SL"=>this with{Stop=Round(value)},
        "TP"=>this with{Target=Round(value)},_=>this};
    public ChartTradeLine[] Lines(bool movable)=>[new("Entry",Entry,Color.White,movable&&!Market),new("SL",Stop,Color.IndianRed,movable),new("TP",Target,Color.MediumSeaGreen,movable)];
}
internal sealed record WorkspaceContract(int ConId,string Symbol,object Contract)
{
    public override string ToString()=>Symbol;
}
internal sealed record WorkspaceQuote(double? Bid,double? Ask,double? Last,double? BidSize,double? AskSize,int DataType,DateTimeOffset? BidAt,DateTimeOffset? AskAt,DateTimeOffset? LastAt)
{
    public static WorkspaceQuote Empty=>new(null,null,null,null,null,0,null,null,null);
    public bool Fresh(DateTimeOffset now)=>DataType==1&&Bid is >0&&Ask is >0&&Ask>=Bid&&BidAt.HasValue&&AskAt.HasValue&&
       now-BidAt.Value<=TimeSpan.FromSeconds(15)&&now-AskAt.Value<=TimeSpan.FromSeconds(15);
}
internal sealed record WorkspacePosition(string Account,int ConId,string Symbol,string Currency,double Quantity,double Average);
internal sealed record WorkspaceOrder(string Account,int ClientId,int Id,int PermId,int ConId,string Symbol,string Action,string Type,double Quantity,double? Limit,double? Stop,string Status);
internal sealed record WorkspaceExecution(string Account,string ExecId,int ConId,string Symbol,string Side,double Quantity,double Price,string Currency,string BrokerTime,DateTimeOffset Received,double? Commission=null,double? Realized=null,string? CommissionCurrency=null);
internal static class WorkspaceCsv
{
    public static string Cell(object? value)
    {
        string s=Convert.ToString(value,CultureInfo.InvariantCulture)??"";
        // Prevent account/order identifiers from becoming spreadsheet formulas.
        if(value is string && s.TrimStart().StartsWithAny("=","+","-","@"))s="'"+s;
        return "\""+s.Replace("\"","\"\"")+"\"";
    }
    static bool StartsWithAny(this string s,params string[] prefixes)=>prefixes.Any(p=>s.StartsWith(p,StringComparison.Ordinal));
}
