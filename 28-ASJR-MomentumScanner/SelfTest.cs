namespace ASJR.Scanner;
internal static class SelfTest
{
    static void Check(bool ok,string reason){if(!ok)throw new InvalidOperationException("Self-test failed: "+reason);}
    public static void Run()
    {
        var c=Ini.Load(Path.Combine(AppContext.BaseDirectory,"ASJR.ini"));c.Validate();
        var source=Ini.Parse(c.ToString());Check(source.Int("General","ResultsPerGroup")==10,"INI round trip");
        Check(Math.Abs(MarketMath.Pct(103,100)!.Value-3)<0.000001,"return calculation");
        Check(MarketMath.Pct(1,0)==null,"invalid previous price");
        Row Make(string sym,double gap,double m)=>new(sym,3,100,2,gap,1,m,2,1000000,2000000,2,1,"HIST");
        Row[] rows=[Make("A",2,1),Make("B",-3,-2),Make("C",5,3),Make("D",0,-4)];
        Check(MarketMath.Rank(rows,"GroupA",c).Select(x=>x.Symbol).SequenceEqual(new[]{"C","A"}),"gap up ranking");
        Check(MarketMath.Rank(rows,"GroupC",c).Single().Symbol=="B","gap down ranking");
        Check(MarketMath.Rank(rows,"GroupB",c).First().Symbol=="D","momentum ranks both directions");
    }
}
