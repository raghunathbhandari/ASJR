namespace ASJR.Scanner;
internal static class SelfTest
{
    static void Check(bool ok,string reason){if(!ok)throw new InvalidOperationException("Self-test failed: "+reason);}
    public static void Run()
    {
        var c=Ini.Load(Path.Combine(AppContext.BaseDirectory,"ASJR.ini"));c.Validate();
        var source=Ini.Parse(c.ToString());Check(source.Int("Discovery","ResultsPerScan")==10,"INI round trip");
        Check(source.DiscoveryCode("Gainers")=="TOP_PERC_GAIN" && source.DiscoveryCode("MostActive")=="MOST_ACTIVE","discovery codes");
        Check(source.Int("Discovery","RescanIntervalSeconds")==60,"rescan default");
        var old=Ini.Parse("[General]\nResultsPerGroup=10\n[GroupA]\nInstrument=STK\nLocationCode=STK.US.MAJOR");
        Check(old.UpgradeDiscovery() && old.Int("Discovery","ResultsPerScan")==10 && !old.UpgradeDiscovery(),"legacy migration");
        Check(Math.Abs(MarketMath.Pct(103,100)!.Value-3)<0.000001,"return calculation");
        Check(MarketMath.Pct(1,0)==null,"invalid previous price");
    }
}
