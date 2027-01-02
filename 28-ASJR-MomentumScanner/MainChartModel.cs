using System.Globalization;
namespace ASJR.Scanner;

// Editable draft only. Explicit paper confirmation is required before broker submission.
// Cent rounding is for US shares; IBKR still validates the contract market rule.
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
    public ChartTradeLine[] Lines(bool movable)=>[new("Entry",Entry,Buy?Color.MediumSeaGreen:Color.IndianRed,movable&&!Market,Caption:Buy?"BUY entry":"SELL entry"),new("SL",Stop,Color.IndianRed,movable),new("TP",Target,Color.MediumSeaGreen,movable)];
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
// Live-only capture; no tick backfill or durable cache writes. Unknown-side trades
// count toward observed volume, but never towards signed delta.
internal sealed record WorkspaceLiveMinute(long Time,double Open,double High,double Low,double Close,double Volume,double Buy,double Sell,double Unknown,long LastTime)
{
    public static WorkspaceLiveMinute First(long at,double price,double size,int side)
        =>new(at/60*60,price,price,price,price,size,side>0?size:0,side<0?size:0,side==0?size:0,at);
    public WorkspaceLiveMinute Add(long at,double price,double size,int side)
        =>this with{High=Math.Max(High,price),Low=Math.Min(Low,price),Close=at>=LastTime?price:Close,LastTime=Math.Max(at,LastTime),Volume=Volume+size,Buy=Buy+(side>0?size:0),Sell=Sell+(side<0?size:0),Unknown=Unknown+(side==0?size:0)};
    public static int Side(WorkspaceQuote quote,DateTimeOffset now,double price)
        =>!quote.Fresh(now)||quote.Bid>=quote.Ask?0:price>=quote.Ask!.Value?1:price<=quote.Bid!.Value?-1:0;
}
internal sealed record WorkspacePosition(string Account,int ConId,string Symbol,string Currency,double Quantity,double Average);
internal sealed record WorkspaceOrder(string Account,int ClientId,int Id,int PermId,int ConId,string Symbol,string Action,string Type,double Quantity,double? Limit,double? Stop,string Status);
internal sealed record WorkspaceExecution(string Account,string ExecId,int ConId,string Symbol,string Side,double Quantity,double Price,string Currency,string BrokerTime,DateTimeOffset Received,double? Commission=null,double? Realized=null,string? CommissionCurrency=null);
internal static class WorkspaceCsv
{
    public static string Cell(object? value)
    {
        string s=SecurityRedaction.Accounts(Convert.ToString(value,CultureInfo.InvariantCulture)??"");
        // Prevent account/order identifiers from becoming spreadsheet formulas.
        if(value is string && s.TrimStart().StartsWithAny("=","+","-","@"))s="'"+s;
        return "\""+s.Replace("\"","\"\"")+"\"";
    }
    static bool StartsWithAny(this string s,params string[] prefixes)=>prefixes.Any(p=>s.StartsWith(p,StringComparison.Ordinal));
}

// Read-only valuation reference. Never used to submit or modify broker orders.
internal sealed record ChartPnlMark(double Price,string Source,DateTimeOffset At)
{
    internal static ChartPnlMark? Create(double? price,string source,DateTimeOffset? at)=>
        price is >0&&double.IsFinite(price.Value)&&at.HasValue?new(price.Value,source,at.Value):null;
    internal static ChartPnlMark? Select(ChartPnlMark? live,ChartPnlMark? last,ChartPnlMark? tick,ChartPnlMark? close)=>
        new[]{live,tick,close,last}.Where(x=>x!=null).OrderByDescending(x=>x!.At).FirstOrDefault();
}
