namespace ASJR.Scanner;
internal static class SelfTest
{
    static void Check(bool ok,string reason){if(!ok)throw new InvalidOperationException("Self-test failed: "+reason);}
    public static void Run()
    {
        var c=Ini.Load(Path.Combine(AppContext.BaseDirectory,"ASJR.ini"));c.Validate();
        var source=Ini.Parse(c.ToString());Check(source.ScanRows("Gainers")==20 && source.ScanRows("MostActive")==20,"INI round trip");
        Check(source.DiscoveryCode("Gainers")=="TOP_PERC_GAIN" && source.DiscoveryCode("MostActive")=="MOST_ACTIVE","discovery codes");
        Check(source.Int("Discovery","RescanIntervalSeconds")==60,"rescan default");
        Check(source.ScannerTags("Gainers").Any(t=>t.Key=="changePercAbove"&&t.Value=="3")&&!source.ScannerTags("MostActive").Any(t=>t.Key=="changePercAbove"),"independent gain filters");
        Check(source.ScannerTags("MostActive").Any(t=>t.Key=="avgVolumeAbove"&&t.Value=="1000000")&&!source.ScannerTags("Gainers").Any(t=>t.Key=="usdMarketCapAbove"),"broker filters; disabled cap default");
        source.Sections["Gainers"]["MinMarketCap"]="1000000000";Check(source.ScannerTags("Gainers").Any(t=>t.Key=="usdMarketCapAbove"&&t.Value=="1000000000"),"optional cap tag");
        Check(source.Int("General","HistoryBatchSize")==5&&source.Int("General","MaxInitialHistoryInFlight")==10,"bulk defaults");
        source.Sections["General"].Remove("HistoryBatchSize");Check(source.UpgradeBulk()&&!source.UpgradeBulk(),"bulk migration");
        Check(!source.UpgradeMomentumPreset(),"preset not reapplied");
        var old=Ini.Parse("[General]\nResultsPerGroup=10\n[GroupA]\nInstrument=STK\nLocationCode=STK.US.MAJOR");
        Check(old.UpgradeDiscovery() && old.Int("Discovery","ResultsPerScan")==10 && !old.UpgradeDiscovery(),"legacy migration");
        Check(old.UpgradeMomentumPreset() && old.ScanRows("Gainers")==20 && !old.UpgradeMomentumPreset(),"preset migration");
        var row=new Row("TEST",3,20,1,2,0.3,0.5,1,1000,1000000,2,0,"LIVE");
        var strength=MarketMath.MomentumStrength(row,null,null,source);
        Check(strength.Met==5 && strength.Known==5 && strength.Moving,"strength missing enrichment");
        Check(Math.Abs(MarketMath.Pct(103,100)!.Value-3)<0.000001,"return calculation");
        Check(MarketMath.Pct(1,0)==null,"invalid previous price");
    }
}
