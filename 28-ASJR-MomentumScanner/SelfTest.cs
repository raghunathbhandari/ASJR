namespace ASJR.Scanner;
internal static class SelfTest
{
    static void Check(bool ok,string reason){if(!ok)throw new InvalidOperationException("Self-test failed: "+reason);}
    sealed class EarlyOrderFlags {public bool OutsideRth{get;set;} public bool IncludeEarly{get;set;} public bool IncludeOvernight{get;set;}}
    sealed class LegacyOrderFlags {public bool OutsideRth{get;set;} public bool IncludeOvernight{get;set;}}
    sealed class BasicOrderFlags {public bool OutsideRth{get;set;}}
    sealed class ModificationFlags {public string Tif{get;set;}="OVERNIGHT + DAY";public bool OutsideRth{get;set;}=true;public bool IncludeOvernight{get;set;}=true;public string OcaGroup{get;set;}="pair";public int TotalQuantity{get;set;}=1;public string Action{get;set;}="BUY";}
    public static void Run()
    {
        var locationConfig=Ini.Parse("[Watchlist]\nFixedWatchlist= ant,COHR,ANT , NVDA");
        LocationScanner.Validate(locationConfig);
        Check(LocationScanner.Fixed(locationConfig).SequenceEqual(new[]{"ANT","COHR","NVDA"}),"global fixed ticker normalization");
        Check(LocationScanner.Merge(new[]{"COHR","ALAB"},LocationScanner.Fixed(locationConfig)).SequenceEqual(new[]{"ANT","COHR","NVDA","ALAB"}),"one merged candidate per symbol");
        var zones=LocationScanner.Evaluate(100,DateTimeOffset.UtcNow,new[]{new LocationScanner.Level("PDL",99.95),new LocationScanner.Level("VAL",100.05),new LocationScanner.Level("PMH",102.50),new LocationScanner.Level("PML",97)},locationConfig);
        Check(zones.Nearest?.Count==2&&zones.Distance==0&&Math.Abs(zones.Up.GetValueOrDefault()-2.5)<1e-8&&Math.Abs(zones.Down.GetValueOrDefault()-3)<1e-8,"confluence exclusion and actual next-level room");
        var noUp=LocationScanner.Evaluate(100,null,new[]{new LocationScanner.Level("PDL",100),new LocationScanner.Level("PML",99)},locationConfig);
        Check(noUp.Up==null&&Math.Abs(noUp.Down.GetValueOrDefault()-1)<1e-8&&noUp.Status.Contains("room not confirmed"),"no invented upside target");
        Check(LocationScanner.Evaluate(null,null,[],locationConfig).Price==null,"missing candle remains missing");
        using(var brand=typeof(SelfTest).Assembly.GetManifestResourceStream("ASJR.Scanner.ASJR.ico"))
        {
            Check(brand!=null,"ASJR brand icon embedded in assembly");
            using var icon=new System.Drawing.Icon(brand!);
            Check(icon.Width>0&&icon.Height>0,"ASJR brand icon decodes on Windows");
        }
        Check(MainForm.ShouldHideScanner(CloseReason.UserClosing,false,1)&&MainForm.ShouldHideScanner(CloseReason.UserClosing,false,2),"scanner X hides independently with either chart open");
        Check(!MainForm.ShouldHideScanner(CloseReason.UserClosing,true,2)&&!MainForm.ShouldHideScanner(CloseReason.ApplicationExitCall,false,2)&&!MainForm.ShouldHideScanner(CloseReason.UserClosing,false,0),"explicit exit, system exit or last window closes application");
        Check(!MainForm.ShouldExitAfterChartClose(false,false,1)&&!MainForm.ShouldExitAfterChartClose(true,false,0)&&MainForm.ShouldExitAfterChartClose(false,false,0)&&!MainForm.ShouldExitAfterChartClose(false,true,0),"last visible workspace owns application lifetime");

        Check(ScannerManager.CloseProcessingNotice(2109,"Attribute 'Outside Regular Trading Hours' is ignored based on the order type and destination. PlaceOrder is now being processed.")&&!ScannerManager.CloseProcessingNotice(10052,"Invalid time in force:OVERNIGHT + DAY"),"2109 processing notice must not falsely fail a market close");
        var overnightEdit=new ModificationFlags();IBConnection.NormalizeModificationTif(overnightEdit);
        Check(overnightEdit.Tif=="DAY"&&overnightEdit.IncludeOvernight&&overnightEdit.OutsideRth&&overnightEdit.OcaGroup=="pair"&&overnightEdit.TotalQuantity==1&&overnightEdit.Action=="BUY","overnight TP modification uses outbound DAY and retains broker order attributes");
        overnightEdit.Tif="GTC";IBConnection.NormalizeModificationTif(overnightEdit);Check(overnightEdit.Tif=="GTC","regular GTC stop/limit modification retains TIF");

        // Market View's sector/industry table uses one numeric percentage ranking, not group order or formatted text.
        var sectorQuotes=new MarketQuote[]{new("XLK","Technology","Sector",100,0.1),new("SMH","Semiconductors","Industry",99,10.2),new("XLF","Financials","Sector",90,-0.2),new("XLI","Industrials","Sector",90,-2.0),new("XLV","Health","Sector",null,null),new("SPY","S&P","Index ETF",100,20)};
        var sectorOrder=new[]{"SMH","XLK","XLF","XLI","XLV"};
        Check(MainForm.SortMarketChange(sectorQuotes,q=>q.ChangePct,SortOrder.Ascending).Select(q=>q.Symbol).SequenceEqual(new[]{"XLI","XLF","XLK","SMH","SPY","XLV"}),"ascending percent sort numeric and missing last");
        Check(MainForm.SortMarketChange(sectorQuotes,q=>q.ChangePct,SortOrder.Descending).Select(q=>q.Symbol).SequenceEqual(new[]{"SPY","SMH","XLK","XLF","XLI","XLV"}),"descending percent sort numeric and missing last");
        Check(MainForm.SortMarketChange(sectorQuotes,q=>q.ChangePct,SortOrder.None).SequenceEqual(sectorQuotes),"unsorted index list retains original order");
        Check(MainForm.RankSectorEtfs(sectorQuotes,q=>q.Group,q=>q.ChangePct).Select(q=>q.Symbol).SequenceEqual(sectorOrder),"previous session sector ETF percentage gain order");
        Check(MainForm.RankSectorEtfs(sectorQuotes.Select(q=>new MarketTodayQuote(q.Symbol,q.Name,q.Group,q.Close,q.ChangePct,null,"Test")),q=>q.Group,q=>q.ChangePct).Select(q=>q.Symbol).SequenceEqual(sectorOrder),"today sector ETF percentage gain order");

        Check(!ScannerManager.ConfirmedEditPrice("PendingSubmit",141.17,141.17)&&!ScannerManager.ConfirmedEditPrice("Submitted",null,141.17)&&!ScannerManager.ConfirmedEditPrice("Submitted",141.18,141.17)&&!ScannerManager.ConfirmedEditPrice("Filled",141.17,141.17),"edit remains pending until exact broker price and working status agree");
        Check(ScannerManager.ConfirmedEditPrice("Submitted",141.17,141.17)&&ScannerManager.ConfirmedEditPrice("PreSubmitted",141.17,141.17)&&ScannerManager.ConfirmedEditPrice("Submitted",141.19,141.19),"working acknowledgement releases repeated limit drags");
        // Two MainChart windows: contract and request routing never use the last active window.
        var feedA=new ScannerManager.WorkspaceChartFeed(new WorkspaceContract(101,"COHR",new object()),1){QuoteId=1001,TradeId=1002,Quote=WorkspaceQuote.Empty with{Last=253.26}};
        var feedB=new ScannerManager.WorkspaceChartFeed(new WorkspaceContract(202,"NVDA",new object()),2){QuoteId=2001,TradeId=2002,Quote=WorkspaceQuote.Empty with{Last=141.17}};
        var feeds=new Dictionary<int,ScannerManager.WorkspaceChartFeed>{{101,feedA},{202,feedB}};
        var owners=new Dictionary<int,int>{{1,101},{2,202}};
        Check(ScannerManager.FeedForSlot(1,owners,feeds)?.Quote.Last==253.26&&ScannerManager.FeedForSlot(2,owners,feeds)?.Quote.Last==141.17,"two chart slots retain their exact contract quote");
        Check(ScannerManager.FeedForRequest(feeds.Values,1001,false)==feedA&&ScannerManager.FeedForRequest(feeds.Values,2002,true)==feedB&&ScannerManager.FeedForRequest(feeds.Values,2002,false)==null&&ScannerManager.FeedForRequest(feeds.Values,0,false)==null,"IBKR L1/trade callbacks route by exact typed request ID");
        feedA.Minutes[60]=WorkspaceLiveMinute.First(60,253.26,500,1);
        Check(feedB.Minutes.Count==0&&feedB.Prints.Count==0,"live tick state does not cross contracts");
        owners[2]=101;Check(ReferenceEquals(ScannerManager.FeedForSlot(1,owners,feeds),ScannerManager.FeedForSlot(2,owners,feeds)),"same ticker shares the feed");
        owners.Remove(1);Check(ScannerManager.FeedForSlot(1,owners,feeds)==null&&ScannerManager.FeedForSlot(2,owners,feeds)==feedA,"detach one chart preserves peer's feed");
        var tiles=MainForm.SplitChartArea(new Rectangle(1280,0,3841,1400));
        Check(tiles.First==new Rectangle(1280,0,1920,1400)&&tiles.Second==new Rectangle(3200,0,1921,1400),"chart area splits side by side without overlap");
        string favHome=Path.Combine(Path.GetTempPath(),"asjr-favourites-test-"+Guid.NewGuid().ToString("N"));
        try{
            var day=new DateOnly(2026,12,30);var fav=new DailyFavourites(favHome);
            Check(fav.EnsureDay(day)&&fav.Symbols.Count==0,"new daily watchlist empty");
            Check(fav.Set(" cohr ",true)&&fav.Set("NVDA",true)&&!fav.Set("COHR",true),"manual / scanned favourite normalization and no duplicate");
            Check(DailyFavourites.Dropdown(fav.Symbols,new[]{"ANT","COHR","AKAM"},false).SequenceEqual(new[]{"COHR","NVDA","AKAM","ANT"}),"favourites first, remaining scanner tickers sorted, no duplicates");
            Check(DailyFavourites.Dropdown(fav.Symbols,new[]{"ANT"},true).SequenceEqual(new[]{"COHR","NVDA"}),"favourites-only includes manual symbols not in scanner");
            var reloaded=new DailyFavourites(favHome);reloaded.EnsureDay(day);
            Check(reloaded.Symbols.SequenceEqual(new[]{"COHR","NVDA"})&&reloaded.Set("COHR",false),"daily watchlist persists across restart and supports removal");
            Check(reloaded.EnsureDay(day.AddDays(1))&&reloaded.Symbols.Count==0,"next UK date starts fresh, no carry");
            Check(reloaded.EnsureDay(day)&&reloaded.Symbols.SequenceEqual(new[]{"NVDA"}),"previous watchlist retained on disk");
            Check(DailyFavourites.UkDay(new DateTimeOffset(2027,7,1,23,30,0,TimeSpan.Zero))==new DateOnly(2027,7,2),"UK daylight saving date rollover");
            string bad=Path.Combine(favHome,"Watchlists","2026-12-31.json");File.WriteAllText(bad,"not json");
            reloaded.EnsureDay(day.AddDays(1));bool blocked=false;try{reloaded.Set("ANT",true);}catch(IOException){blocked=true;}
            Check(blocked&&File.ReadAllText(bad)=="not json","corrupted watchlist not silently overwritten");
        }finally{if(Directory.Exists(favHome))Directory.Delete(favHome,true);}
        Check(MainChartForm.SummaryWidths(1200,[400,300,200]).SequenceEqual(new[]{400,300,200}),"single-line summary has no unnecessary internal gaps on wide displays");
        Check(MainChartForm.SummaryWidths(450,[400,300,200]).SequenceEqual(new[]{200,150,100}),"single-line summary shrinks all labels on narrower displays");
        Check(MainChartForm.SummaryWidths(100,[400,0,0]).SequenceEqual(new[]{100,0,0}),"empty news labels consume no width");
        Check(MainChartForm.SummaryWidths(0,[0,0,0]).SequenceEqual(new[]{0,0,0}),"empty summary width safe");
        var pnlAt=new DateTimeOffset(2026,12,30,13,24,0,TimeSpan.Zero);
        var livePnl=ChartPnlMark.Create(251.29,"LIVE",pnlAt);
        var lastPnl=ChartPnlMark.Create(251.29,"LAST",pnlAt);
        var cachePnl=ChartPnlMark.Create(251.20,"CLOSE",pnlAt.AddMinutes(-1));
        Check(ChartPnlMark.Select(livePnl,lastPnl,null,cachePnl)==livePnl&&ChartPnlMark.Select(null,lastPnl,null,cachePnl)==lastPnl,"expired live mark retains last known labelled price");
        Check(ChartPnlMark.Select(null,lastPnl,null,ChartPnlMark.Create(251.40,"CLOSE",pnlAt.AddMinutes(1)))?.Price==251.40,"newer cached close supersedes an older mark");
        Check(ChartPnlMark.Select(livePnl,ChartPnlMark.Create(251.50,"LAST",pnlAt.AddSeconds(1)),null,null)?.Price==251.50,"older quote cannot overwrite newer retained valuation");
        Check(ChartPnlMark.Select(null,null,null,cachePnl)==cachePnl&&ChartPnlMark.Select(null,null,null,null)==null,"cache-only and no-price valuation");
        var recoveredTp=ScannerManager.RecoveredExitReference(-1,30,253.26,null);
        Check(recoveredTp.Price==253.26&&recoveredTp.IsCost,"recovered COHR TP uses same reported cost as position");
        Check(ScannerManager.RecoveredExitReference(-1,30,253.26,253.23)==(253.23,false),"verified fill takes precedence over cost");
        Check(ScannerManager.RecoveredExitReference(1,30,253.26,null).Price==null&&ScannerManager.RecoveredExitReference(-1,0,253.26,null).Price==null,"no exit basis for unrelated side or flat position");
        var cohrTp=new ChartTradeLine("TP",255.35,Color.Green,true,Side:1,Quantity:30,EntryReference:253.26,ReferenceIsCost:true);
        Check(cohrTp.DisplayText(255.35).Contains("COST | +$62.70 | +0.83%"),"COHR recovered TP amount and percentage");
        var cohrPos=new ChartTradeLine("Entry",253.26,Color.Green,false,ClosePosition:true,Side:1,Quantity:30);
        Check(cohrPos.DisplayText(253.26,251.29,"LAST").Contains("−$59.10 | −0.78% | LAST"),"COHR P&L stays visible when quote becomes stale");
        var summaryNow=new DateTimeOffset(2026,12,29,22,0,0,TimeSpan.Zero);
        var latestHeadline=new YahooHeadline("Latest headline","https://example.com/latest","Wire",summaryNow.AddMinutes(-5),1);
        var newsRows=ChartTickerSummary.RecentHeadlines(new[]{new YahooHeadline("Old news",null,null,summaryNow.AddDays(-2),0),latestHeadline,new YahooHeadline("Earlier news","http://example.com",null,summaryNow.AddHours(-1),0),latestHeadline with{Title=" latest  HEADLINE "},latestHeadline with{Title="Future news",Published=summaryNow.AddMinutes(5)}},summaryNow,TimeSpan.FromHours(24));
        Check(newsRows.Length==2&&newsRows[0]==latestHeadline&&newsRows[1].Title=="Earlier news","news strip shows two latest unique recent headlines, no future or stale headlines");
        Check(ChartTickerSummary.Headline(latestHeadline,false).Url=="https://example.com/latest"&&ChartTickerSummary.Headline(newsRows[1],true).Url==null,"exact HTTPS article links only");
        Check(ChartTickerSummary.QuarterlyRevenueText(1234000000,"2026-09-30","USD",summaryNow,summaryNow,TimeSpan.FromDays(2),TimeSpan.FromDays(180))=="Qtr revenue 1.23B USD (30 Sep 26)","quarterly revenue amount with currency and period");
        Check(ChartTickerSummary.QuarterlyRevenueText(1234000000,"2026-09-30","USD",summaryNow.AddDays(-3),summaryNow,TimeSpan.FromDays(2),TimeSpan.FromDays(180))==null&&ChartTickerSummary.QuarterlyRevenueText(1234000000,"2025-09-30","USD",summaryNow,summaryNow,TimeSpan.FromDays(2),TimeSpan.FromDays(180))==null,"stale financial checks and old revenue periods not displayed");
        var tone=OrderTing.BuildWave();
        Check(tone.Length==44+OrderTing.SampleCount*2&&System.Text.Encoding.ASCII.GetString(tone,0,4)=="RIFF"&&System.Text.Encoding.ASCII.GetString(tone,8,4)=="WAVE"&&BitConverter.ToInt32(tone,24)==OrderTing.SampleRate&&BitConverter.ToInt16(tone,34)==16,"custom order ting PCM wave header");
        int tonePeak=0;for(int i=44;i<tone.Length;i+=2)tonePeak=Math.Max(tonePeak,Math.Abs((int)BitConverter.ToInt16(tone,i)));
        Check(tonePeak>29000&&tonePeak<32000&&BitConverter.ToInt16(tone,44)==0&&BitConverter.ToInt16(tone,tone.Length-2)==0,"custom order ting loud normalized peak with smooth edges");
        var version=typeof(MainForm).Assembly.GetName().Version;
        Check(version is {Major:2,Build:>=1},"numbered V2 assembly version");
        var wide=MainForm.SplitDesktop(new Rectangle(0,0,5120,1400));
        Check(wide.Scanner==new Rectangle(0,0,1280,1400)&&wide.Chart==new Rectangle(1280,0,3840,1400),"25/75 full work-area split");
        var secondary=MainForm.SplitDesktop(new Rectangle(-2560,20,2561,1400));
        Check(secondary.Scanner.Left==-2560&&secondary.Scanner.Width==640&&secondary.Chart.Left==secondary.Scanner.Right&&secondary.Chart.Right==1&&secondary.Chart.Bottom==1420,"negative monitor origin and odd work-area width");
        var narrow=MainForm.SplitDesktop(new Rectangle(0,0,1920,1040));
        Check(narrow.Scanner.Width==480&&narrow.Chart.Width==1440,"narrow monitor quarter/three-quarter split");
        Check(ScannerManager.NormalizeWorkspaceSymbol(" ant ")=="ANT"&&ScannerManager.NormalizeWorkspaceSymbol("COHR")=="COHR","MainChart manual ticker normalization");
        Check(ScannerManager.NormalizeWorkspaceSymbol("BRK B")=="BRK B"&&ScannerManager.NormalizeWorkspaceSymbol("")==null&&ScannerManager.NormalizeWorkspaceSymbol("ANT<script>")==null,"MainChart typed ticker validation");
        // Broker callback regression: NVDA 1096 filled 141.45, IBKR cost 142.45.
        DateTime observedAt=new(2026,12,29,7,39,25);
        var priorClose=(Time:(DateTime?)observedAt.AddMinutes(-4),SignedQty:-1d,Price:141.35,Fee:(double?)1);
        var entryFill=(Time:(DateTime?)observedAt,SignedQty:1d,Price:141.45,Fee:(double?)1);
        var entryFill2=(Time:(DateTime?)observedAt.AddMinutes(5),SignedQty:1d,Price:141.66,Fee:(double?)1);
        Check(ScannerManager.CorroboratedGrossBasis(1,142.45,new[]{priorClose,entryFill}) is double one&&Math.Abs(one-141.45)<.000001,"NVDA actual fill corroborated by fresh broker cost and fee");
        Check(ScannerManager.CorroboratedGrossBasis(2,142.555,new[]{priorClose,entryFill,entryFill2}) is double two&&Math.Abs(two-141.555)<.000001,"NVDA two same-side fills weighted by broker quantity");
        Check(ScannerManager.CorroboratedGrossBasis(-1,140.18,new[]{(Time:(DateTime?)observedAt,SignedQty:-1d,Price:141.18,Fee:(double?)1)}) is double sell&&Math.Abs(sell-141.18)<.000001,"short commission applied with signed quantity");
        Check(ScannerManager.CorroboratedGrossBasis(1,142.45,new[]{(Time:(DateTime?)observedAt,SignedQty:1d,Price:141.45,Fee:(double?)null)})==null,"missing broker commission cannot reconstruct cost basis");
        Check(ScannerManager.CorroboratedGrossBasis(1,142.55,new[]{entryFill})==null,"unreconciled cost mismatch does not invent fill");
        Check(ScannerManager.CorroboratedGrossBasis(1,142.45,new[]{entryFill,(Time:(DateTime?)observedAt,SignedQty:-1d,Price:141.4,Fee:(double?)1)})==null,"ambiguous same-time opposite fills rejected");
        Check(ScannerManager.VerifiedTradingAccount("DU123456")=="DU123456"&&ScannerManager.VerifiedTradingAccount("U123456")=="U123456","same verified-account policy on either broker connection");
        Check(ScannerManager.VerifiedTradingAccount("DU123456,U123456")==null&&ScannerManager.VerifiedTradingAccount("U123X")==null&&ScannerManager.VerifiedTradingAccount("")==null,"ambiguous or malformed trading accounts rejected");
        Check(ScannerManager.BrokerRefreshDue(TimeSpan.FromMilliseconds(500),true,false)&&!ScannerManager.BrokerRefreshDue(TimeSpan.FromMilliseconds(100),true,false)&&!ScannerManager.BrokerRefreshDue(TimeSpan.FromSeconds(1),false,false)&&ScannerManager.BrokerRefreshDue(TimeSpan.FromSeconds(15),false,false),"fill-driven broker refresh with short coalescing and normal polling fallback");
        var costPnl=ScannerManager.BookPnl(140.18,140.39,-1);
        Check(costPnl.HasValue&&Math.Abs(costPnl.Value.Amount+.21)<.000001,"recovered short cost-based gain/loss");
        var longPnl=ScannerManager.BookPnl(141.46,141.87,2);
        Check(longPnl.HasValue&&Math.Abs(longPnl.Value.Amount-.82)<.000001,"gain/loss uses actual signed position quantity");
        Check(ScannerManager.BookPnl(140.18,0,-1)==null,"invalid quote does not manufacture P&L");
        var costLine=new ChartTradeLine("Entry",140.18,System.Drawing.Color.IndianRed,false,true,ClosePosition:true,Side:-1,Quantity:1,OrderType:"POS");
        Check(costLine.DisplayText(140.18,140.39).Contains("COST | −$0.21")&&costLine.DisplayText(140.18).Contains("P&L —"),"recovered line shows cost-based gain/loss only with mark");
        var shortFill=ScannerManager.ApplyGrossFill(0,0,-1,141.18);
        Check(shortFill.Quantity==-1&&Math.Abs(shortFill.Average-141.18)<.000001,"short position uses actual execution price, not commission cost");
        var addedFill=ScannerManager.ApplyGrossFill(-1,141.18,-1,141.20);
        Check(addedFill.Quantity==-2&&Math.Abs(addedFill.Average-141.19)<.000001,"weighted multiple same-side fills");
        var reducedFill=ScannerManager.ApplyGrossFill(-2,141.19,1,141.10);
        Check(reducedFill.Quantity==-1&&Math.Abs(reducedFill.Average-141.19)<.000001,"partial exit does not shift gross entry reference");
        Check(ScannerManager.ApplyGrossFill(-1,141.18,1,141.10)==(0d,0d),"flat position clears gross entry reference");
        var longDraft=ChartOrderDraft.Create(true,false,10,150,1,2);
        Check(longDraft.Valid&&longDraft.Stop==148.5&&longDraft.Target==153&&longDraft.Risk==15&&longDraft.Reward==30,"MainChart long bracket preview");
        var shortDraft=ChartOrderDraft.Create(false,false,10,150,1,2);
        Check(ScannerManager.OptionalDraftValid(longDraft with{Stop=0,Target=0},false,false),"entry-only valid");
        Check(ScannerManager.OptionalDraftValid(longDraft with{Stop=0},false,true)&&!ScannerManager.OptionalDraftValid(longDraft with{Stop=0},true,true),"optional stop validation");
        Check(ScannerManager.OptionalDraftValid(shortDraft with{Target=0},true,false)&&!ScannerManager.OptionalDraftValid(shortDraft with{Target=0},true,true),"optional target validation");
        Check(shortDraft.Valid&&shortDraft.Stop==151.5&&shortDraft.Target==147,"MainChart short bracket preview");
        Check(!longDraft.Move("SL",151).Valid,"MainChart invalid stop side blocks OK");
        Check(longDraft.Move("Entry",151).Entry==151&&longDraft.Entry==150,"drag creates local draft only");
        Check(ChartOrderDraft.Create(true,true,10,150,1,2).Move("Entry",151).Entry==150,"market preview entry not draggable");
        var quoteNow=DateTimeOffset.UtcNow;
        Check(ScannerManager.PairXAllowed(false,false,true,true)&&!ScannerManager.PairXAllowed(true,false,true,true)&&!ScannerManager.PairXAllowed(false,true,true,true)&&!ScannerManager.PairXAllowed(false,false,true,false)&&!ScannerManager.PairXAllowed(false,false,false,true),"OCA recovery enables only the safe X path");
        Check(ScannerManager.PairCloseTerminalMatches(5,5,"Cancelled",0)&&ScannerManager.PairCloseTerminalMatches(0,5,"Filled",1)&&!ScannerManager.PairCloseTerminalMatches(5,6,"Cancelled",0)&&!ScannerManager.PairCloseTerminalMatches(5,5,"Submitted",0)&&!ScannerManager.PairCloseTerminalMatches(5,5,"Cancelled",null)&&!ScannerManager.PairCloseTerminalMatches(5,5,"Filled",0),"pair close requires matching terminal acknowledgement and explicit fill quantity");
        var overnightTime=new DateTimeOffset(2026,12,29,3,0,0,TimeSpan.Zero);
        var regularTime=new DateTimeOffset(2026,12,29,15,0,0,TimeSpan.Zero);
        var weekendTime=new DateTimeOffset(2026,12,27,15,0,0,TimeSpan.Zero);
        Check(ScannerManager.EntrySubmissionKind(false,overnightTime)=="LMT"&&ScannerManager.EntrySubmissionKind(false,regularTime)=="LMT"&&ScannerManager.EntrySubmissionKind(false,weekendTime)=="LMT"&&ScannerManager.EntrySubmissionKind(true,overnightTime)==null&&ScannerManager.EntrySubmissionKind(true,weekendTime)==null&&ScannerManager.EntrySubmissionKind(true,regularTime)=="MKT","limit submission anytime; market entry RTH only");
        Check(!ScannerManager.RequiresFreshEntryQuote(false,overnightTime)&&!ScannerManager.RequiresFreshEntryQuote(false,regularTime)&&ScannerManager.RequiresFreshEntryQuote(true,overnightTime)&&ScannerManager.RequiresFreshEntryQuote(true,regularTime),"explicit limit draft may use reviewed price, market requires fresh quote");
        Check(ScannerManager.StopSubmissionAllowed(true,30,WorkspaceQuote.Empty,true,true,overnightTime)&&!ScannerManager.StopSubmissionAllowed(true,30,WorkspaceQuote.Empty,true,false,overnightTime)&&!ScannerManager.StopSubmissionAllowed(true,30,WorkspaceQuote.Empty,false,true,overnightTime)&&!ScannerManager.StopSubmissionAllowed(true,30,WorkspaceQuote.Empty,true,true,regularTime),"explicit off-session stop allowed without live quote, no stale automatic or mismatched-ticker stop");
        var earlyFlags=new EarlyOrderFlags();IBConnection.ConfigureOrderSession(earlyFlags,true);
        Check(earlyFlags.OutsideRth&&earlyFlags.IncludeEarly&&!earlyFlags.IncludeOvernight,"LMT requests outside RTH and preferred early flag");
        IBConnection.ConfigureOrderSession(earlyFlags,false);Check(earlyFlags.OutsideRth&&!earlyFlags.IncludeEarly&&!earlyFlags.IncludeOvernight,"MKT/STP request outside RTH but no unsupported early order routing");
        var legacyFlags=new LegacyOrderFlags();IBConnection.ConfigureOrderSession(legacyFlags,true);Check(legacyFlags.OutsideRth&&legacyFlags.IncludeOvernight,"legacy SDK limit requests overnight flag");
        var basicFlags=new BasicOrderFlags();IBConnection.ConfigureOrderSession(basicFlags,true);Check(basicFlags.OutsideRth,"older SDK preserves extended-hours flag");
        Check(!ScannerManager.CloseFailureNeedsBrokerProof(0)&&!ScannerManager.CloseFailureNeedsBrokerProof(-1)&&ScannerManager.CloseFailureNeedsBrokerProof(4175),"pre-submit close failure never creates permanent ticker lock; sent exit must reconcile");
        Check(ScannerManager.CloseTerminalProof(55,"Filled",20,20)&&ScannerManager.CloseTerminalProof(55,"Cancelled",0,20)&&ScannerManager.CloseTerminalProof(55,"ApiCancelled",5,20),"exact terminal close evidence accepts filled or cancellation");
        Check(!ScannerManager.CloseTerminalProof(0,"Filled",20,20)&&!ScannerManager.CloseTerminalProof(55,"Filled",19,20)&&!ScannerManager.CloseTerminalProof(55,"Submitted",0,20)&&!ScannerManager.CloseTerminalProof(55,"Cancelled",null,20),"unknown, working or inconsistent close remains uncertain");
        Check(ScannerManager.CanClearUncertainClose(true,true,false)&&!ScannerManager.CanClearUncertainClose(false,true,false)&&!ScannerManager.CanClearUncertainClose(true,false,false)&&!ScannerManager.CanClearUncertainClose(true,true,true),"prior close lock clears only on terminal proof plus new snapshot without prior working order");
        Check(ScannerManager.PaperCloseKind(new DateTimeOffset(2026,12,29,10,55,0,TimeSpan.Zero))=="LMT","UK winter premarket uses limit close");
        Check(ScannerManager.PaperCloseKind(new DateTimeOffset(2026,12,29,15,0,0,TimeSpan.Zero))=="MKT","regular session market close");
        Check(ScannerManager.PaperCloseKind(new DateTimeOffset(2026,12,29,21,30,0,TimeSpan.Zero))=="LMT","after-hours close uses limit");
        Check(ScannerManager.PaperCloseKind(new DateTimeOffset(2026,12,29,3,0,0,TimeSpan.Zero))=="LMT"&&ScannerManager.PaperCloseKind(new DateTimeOffset(2026,12,27,15,0,0,TimeSpan.Zero))=="LMT","outside RTH selects limit close; actual submission requires fresh quote and broker acceptance");
        Check(ScannerManager.PaperCloseKind(new DateTimeOffset(2025,12,24,18,30,0,TimeSpan.Zero))=="LMT","scheduled early close selects limit close");
        var entryMarket=ChartOrderDraft.Create(true,true,10,150,1,2);
        Check(ScannerManager.EffectiveEntryDraft(entryMarket,"MKT").Market&&ScannerManager.EffectiveEntryDraft(entryMarket,"MKT").Entry==150,"RTH market entry retains market type and reference");
        Check(ScannerManager.IsScheduledOrderWarning(399,"Warning: Your order will not be placed at the exchange until 09:30")&&!ScannerManager.IsScheduledOrderWarning(399,"Other warning")&&!ScannerManager.IsScheduledOrderWarning(201,"Your order will not be placed at the exchange until"),"only known scheduled-order message is nonfatal");
        Check(ScannerManager.CanCancelBrokerState("PreSubmitted")&&ScannerManager.CanCancelBrokerState("PendingSubmit")&&ScannerManager.CanModifyBrokerState("PreSubmitted")&&!ScannerManager.CanModifyBrokerState("Inactive")&&!ScannerManager.CanCancelBrokerState("Filled"),"held order action state guards");
        Check(ScannerManager.CanRebuildStandaloneExit(0,"",0)&&ScannerManager.CanRebuildStandaloneExit(0,"",3)&&!ScannerManager.CanRebuildStandaloneExit(100,"",0)&&!ScannerManager.CanRebuildStandaloneExit(0,"some-group",2),"only standalone unattached exit is eligible for cancellation and OCA rebuild");
        Check(ScannerManager.ExitGroupVerified("group","group",2)&&!ScannerManager.ExitGroupVerified("group","",0)&&!ScannerManager.ExitGroupVerified("group","group",3)&&!ScannerManager.ExitGroupVerified("group","other",2),"link requires same nonempty overfill-protected group echo");
        Check(ScannerManager.FirstExitGroup(0,"reserved")=="reserved"&&ScannerManager.FirstExitGroup(101,"reserved")=="reserved","first exit reserves its OCA group on a filled or pending entry");
        Check(ScannerManager.CanJoinExitGroup(123,0,0,"group",2,true,false)&&ScannerManager.CanJoinExitGroup(123,10,10,"group",2,true,false)&&!ScannerManager.CanJoinExitGroup(0,0,0,"group",2,true,false)&&!ScannerManager.CanJoinExitGroup(123,0,0,"",2,true,false)&&!ScannerManager.CanJoinExitGroup(123,0,0,"group",3,true,false)&&!ScannerManager.CanJoinExitGroup(123,0,0,"group",2,false,false)&&!ScannerManager.CanJoinExitGroup(123,0,10,"group",2,true,false)&&!ScannerManager.CanJoinExitGroup(123,0,0,"group",2,true,true),"join only unchanged transmitted broker-confirmed OCA type 2 sibling with matching parent");
        var handleEntry=new ChartTradeLine("Entry",32.10,System.Drawing.Color.Green,false,true,true,123,"position",true,1,1,32.10,"POS");
        var handleTp=new ChartTradeLine("TP",32.20,System.Drawing.Color.Green,true,true,true,124,"target",false,1,1,32.10,"LMT");
        var handleKey=MainChartForm.BrokerExitHandleKey(99,"test",true,[handleEntry,handleTp]);
        Check(handleKey==MainChartForm.BrokerExitHandleKey(99,"test",true,[handleTp with{Caption="refresh"},handleEntry with{Caption="updated"}])&&handleKey!=MainChartForm.BrokerExitHandleKey(99,"test",true,[handleEntry with{Quantity=2},handleTp])&&handleKey!=MainChartForm.BrokerExitHandleKey(99,"test",true,[handleEntry])&&handleKey!=MainChartForm.BrokerExitHandleKey(100,"test",true,[handleEntry,handleTp])&&handleKey==MainChartForm.BrokerExitHandleKey(99,"test",true,[handleEntry with{CanCancel=false},handleTp]),"exit drag independent of cancel permission; position, exit set or ticker changes invalidate handle");
        var interactive=MainChartForm.InteractiveBrokerLine(handleEntry with{CanCancel=false,CanDragTP=false,CanDragSL=false},7,false,false);
        var exitInteractive=MainChartForm.InteractiveBrokerLine(handleTp with{CanCancel=false},7,false,false);
        Check(interactive.CanCancel&&interactive.CanDragTP&&interactive.CanDragSL&&exitInteractive.CanCancel&&!exitInteractive.CanDragTP&&!exitInteractive.CanDragSL&&interactive.ExitHandleVersion==7,"live displayed X TP SL remain clickable even when broker action is blocked");
        Check(MainChartForm.ExitHandleIntent(handleEntry with{CanCancel=false})&&MainChartForm.ExitHandleIntent(handleEntry with{ClosePosition=false,OrderType="LMT",CanCancel=false})&&!MainChartForm.ExitHandleIntent(handleEntry with{Quantity=0})&&!MainChartForm.ExitHandleIntent(handleTp),"position and pending limit exit intent independent of X permission");
        Check(!ScannerManager.PositionActionsBlocked(false,false,false)&&ScannerManager.PositionActionsBlocked(true,false,false)&&ScannerManager.PositionActionsBlocked(false,true,false)&&ScannerManager.PositionActionsBlocked(false,false,true),"unrelated pending order never blocks this position; active reconciliation and same-position requests still verified on click");
        Check(IBConnection.DraftMutationAccount("DU123","")=="DU123"&&IBConnection.DraftMutationAccount("DU123","DU123")=="DU123"&&IBConnection.DraftMutationAccount("U123","")==null&&IBConnection.DraftMutationAccount("DU123","DU456")==null&&IBConnection.DraftMutationAccount("DU123,U123","")==null,"safety draft permits only verified configured paper account");
        Check(IBConnection.LocalGatewayHost("localhost")&&IBConnection.LocalGatewayHost("127.0.0.1")&&IBConnection.LocalGatewayHost("::1")&&!IBConnection.LocalGatewayHost("192.168.0.1")&&!IBConnection.LocalGatewayHost("example.com"),"Gateway connection limited to loopback");
        var standaloneExit=new WorkspaceOrder("DU123",20,3150,44321,111,"TEST","SELL","LMT",30,254.62,null,"Submitted");
        Check(ScannerManager.PairOrderMatches(standaloneExit,standaloneExit,30,30,0,true,0),"unchanged verified exit is eligible for pair rebuild");
        Check(!ScannerManager.PairOrderMatches(standaloneExit,standaloneExit,29,30,0,true,0)&&!ScannerManager.PairOrderMatches(standaloneExit,standaloneExit,30,30,1,true,0)&&!ScannerManager.PairOrderMatches(standaloneExit,standaloneExit,30,30,0,false,0)&&!ScannerManager.PairOrderMatches(standaloneExit,standaloneExit with{Limit=255},30,30,0,true,0)&&!ScannerManager.PairOrderMatches(standaloneExit,standaloneExit with{PermId=0},30,30,0,true,0),"pair blocks position, fill, ownership, price and permanent-ID changes");
        Check(ScannerManager.PairCancelVerified(standaloneExit,3150,20,44321,"Cancelled",0)&&!ScannerManager.PairCancelVerified(standaloneExit,3150,20,44321,"PendingCancel",0)&&!ScannerManager.PairCancelVerified(standaloneExit,3150,20,44321,"Cancelled",1)&&!ScannerManager.PairCancelVerified(standaloneExit,3150,20,44321,"Cancelled",null)&&!ScannerManager.PairCancelVerified(standaloneExit,3150,20,44322,"Cancelled",0),"exact terminal zero-fill cancellation required");
        Check(ScannerManager.PairRebuildSnapshotValid(30,30,253.23,253.23,0,false,0)&&!ScannerManager.PairRebuildSnapshotValid(29,30,253.23,253.23,0,false,0)&&!ScannerManager.PairRebuildSnapshotValid(30,30,253.24,253.23,0,false,0)&&!ScannerManager.PairRebuildSnapshotValid(30,30,253.23,253.23,1,false,0)&&!ScannerManager.PairRebuildSnapshotValid(30,30,253.23,253.23,0,true,0)&&!ScannerManager.PairRebuildSnapshotValid(30,30,253.23,253.23,0,false,1),"rebuild aborts on position, cost, working order or execution changes");
        Check(ScannerManager.PairPricesValid(true,149,151)&&ScannerManager.PairPricesValid(false,151,149)&&!ScannerManager.PairPricesValid(true,151,149)&&!ScannerManager.PairPricesValid(false,149,151),"paired prices preserve long/short direction");
        Check(IBConnection.ExitTimeInForce(false)=="DAY"&&IBConnection.ExitTimeInForce(true)=="GTC","overnight TP uses DAY, native SL retains GTC");
        Check(ScannerManager.DefinitiveSubmissionReject(10052,"Invalid time in force:GTC")&&ScannerManager.DefinitiveSubmissionReject(201,"Order rejected"),"definite submission rejections resolve the exact pending request");
        Check(!ScannerManager.DefinitiveSubmissionReject(2109,"Outside RTH ignored")&&!ScannerManager.DefinitiveSubmissionReject(399,"scheduled")&&!ScannerManager.DefinitiveSubmissionReject(202,"Order canceled")&&!ScannerManager.DefinitiveSubmissionReject(10052,"unrelated")&&!ScannerManager.DefinitiveSubmissionReject(1100,"connection lost"),"warnings, cancel and uncertain errors never clear pending submissions");
        Check(ScannerManager.FullEntryExecutionMatches("BUY","BOT",1,1,1,86.25,12345),"instant full buy execution confirms pending entry");
        Check(ScannerManager.FullEntryExecutionMatches("SELL","SLD",10,3,10,86.25,12345),"final partial execution confirms cumulative full entry");
        Check(ScannerManager.FullEntryExecutionMatches("BUY","BOT",1,1,null,86.25,12345),"older SDK single full execution");
        Check(!ScannerManager.FullEntryExecutionMatches("BUY","BOT",10,3,3,86.25,12345)&&!ScannerManager.FullEntryExecutionMatches("BUY","SLD",1,1,1,86.25,12345)&&!ScannerManager.FullEntryExecutionMatches("BUY","BOT",1,1,2,86.25,12345)&&!ScannerManager.FullEntryExecutionMatches("BUY","BOT",1,1,1,0,12345)&&!ScannerManager.FullEntryExecutionMatches("BUY","BOT",1,1,1,86.25,0),"partial, wrong side, excess quantity, invalid price and missing permanent ID cannot release pending entry");
        Check(ScannerManager.PairStopSafe(true,148,new WorkspaceQuote(149,150,149.5,1,2,1,quoteNow,quoteNow,quoteNow),quoteNow)&&!ScannerManager.PairStopSafe(true,149,new WorkspaceQuote(149,150,149.5,1,2,1,quoteNow,quoteNow,quoteNow),quoteNow)&&!ScannerManager.PairStopSafe(false,151,WorkspaceQuote.Empty,quoteNow),"stop must be valid against fresh spread before and after cancellation");
        var linkedSL=standaloneExit with{Id=3151,PermId=44322,Type="STP",Limit=null,Stop=250,Status="PreSubmitted"};
        Check(ScannerManager.VerifiedExitLink(standaloneExit,linkedSL,"brokerGroup","brokerGroup",2,2,true,true,0,0)&&!ScannerManager.VerifiedExitLink(standaloneExit,linkedSL,"group","other",2,2,true,true,0,0)&&!ScannerManager.VerifiedExitLink(standaloneExit,linkedSL,"group","group",2,3,true,true,0,0)&&!ScannerManager.VerifiedExitLink(standaloneExit,linkedSL,"group","group",2,2,true,false,0,0)&&!ScannerManager.VerifiedExitLink(standaloneExit,linkedSL,"group","group",2,2,true,true,0,1),"broker-confirmed OCA link only for transmitted same-group opposite-role exits");
        var marker=new ChartTradeLine("TP",255,System.Drawing.Color.Green,true,OcaLinked:true);
        Check(marker.DisplayText(255).Contains("⛓")&&!(marker with{OcaLinked=false}).DisplayText(255).Contains("⛓"),"linked exit text marker only when broker-verified");
        var apiDetails=ScannerManager.OrderApiDetails(new{PermId=3150,Transmit=true,ParentId=0,OcaGroup="",OcaType=0,Tif="GTC",OutsideRth=true,OrderRef="ASJR-EXIT-TP"});
        Check(apiDetails.Contains("PermId=3150")&&apiDetails.Contains("Transmit=True")&&apiDetails.Contains("OcaType=0")&&apiDetails.Contains("ParentId=0")&&apiDetails.Contains("OutsideRth=True"),"IBKR order diagnostics preserve raw fields");
        var closeQuote=new WorkspaceQuote(149,150,149.5,1,2,1,quoteNow,quoteNow,quoteNow);
        var workingClose=new WorkspaceOrder("test",20,123,456,789,"TEST","SELL","LMT",10,149,null,"Submitted");
        Check(ScannerManager.VerifiedWorkingCloseLimit(workingClose,"test",789,20,123,"SELL",10,149,0,10)&&ScannerManager.VerifiedWorkingCloseLimit(workingClose,"test",789,20,123,"SELL",10,149,3,7),"unfilled and partially filled limit exits become ordinary working orders after broker verification");
        Check(!ScannerManager.VerifiedWorkingCloseLimit(workingClose,"test",789,20,124,"SELL",10,149,0,10)&&!ScannerManager.VerifiedWorkingCloseLimit(workingClose,"test",789,20,123,"SELL",10,149,3,10)&&!ScannerManager.VerifiedWorkingCloseLimit(workingClose with{Status="Filled"},"test",789,20,123,"SELL",10,149,0,10),"wrong ID, unmatched position and terminal order cannot release the close verification");
        Check(ScannerManager.CloseLimitPrice(closeQuote,false,quoteNow)==149&&ScannerManager.CloseLimitPrice(closeQuote,true,quoteNow)==150&&ScannerManager.CloseLimitPrice(WorkspaceQuote.Empty,true,quoteNow)==null,"long exit uses bid, short exit uses ask, stale quote blocked");
        var bracketRegistry=new Dictionary<int,string>{{101,"A"},{201,"B"},{204,"C"}};
        Check(ScannerManager.FindBracket(bracketRegistry,101)=="A"&&ScannerManager.FindBracket(bracketRegistry,203)=="B"&&ScannerManager.FindBracket(bracketRegistry,204)=="C"&&ScannerManager.FindBracket(bracketRegistry,206)=="C"&&ScannerManager.FindBracket(bracketRegistry,150)==null,"exact parent and child IDs route to independent brackets");
        var audit=new PaperActivity(quoteNow,"DU123","TEST",101,"Entry","IBKR EXECUTION",150,"MKT ref",150.12,2,"broker time","exec123");
        Check(audit.Display().Contains("MKT ref 150")&&audit.Display().Contains("Fill 150.12")&&audit.Display().Contains("IBKR time: broker time"),"paper order audit preserves requested versus actual execution");
        Check(new PaperActivity(quoteNow,"DU123","TEST",101,"Entry","IBKR execution",Executed:150.12,ExecutionId:"x").Display().Contains("Req N/A"),"old execution cannot fabricate requested price");

        Check(new WorkspaceQuote(149,150,149.5,1,2,1,quoteNow,quoteNow,quoteNow).Fresh(quoteNow),"fresh L1 bid ask");
        Check(!new WorkspaceQuote(149,150,149.5,1,2,3,quoteNow,quoteNow,quoteNow).Fresh(quoteNow)&&!WorkspaceQuote.Empty.Fresh(quoteNow),"delayed / unknown quote not live");
        Check(!new WorkspaceQuote(149,150,149.5,1,2,1,quoteNow.AddSeconds(-16),quoteNow,quoteNow).Fresh(quoteNow),"stale side not fresh");
        var liveMinute=WorkspaceLiveMinute.First(120,100,10,1).Add(121,102,5,-1).Add(122,99,7,0);
        Check(liveMinute.Open==100&&liveMinute.High==102&&liveMinute.Low==99&&liveMinute.Close==99&&liveMinute.Volume==22&&liveMinute.Buy-liveMinute.Sell==5&&liveMinute.Unknown==7,"live trade OHLC/size and unknown delta");
        Check(WorkspaceLiveMinute.Side(WorkspaceQuote.Empty,quoteNow,100)==0,"no quote no inferred aggressor");
        Check(PortfolioAccount.Money(0,"USD",true)=="0.00 USD"&&PortfolioAccount.Money(null,"USD")=="—"&&PortfolioAccount.Money(-1.25,"GBP",true)=="-1.25 GBP","account card zero differs from unavailable; broker currency preserved");
        var externalOrder=new WorkspaceOrder("DU123",7,0,9876,101,"TEST","SELL","STP LMT",1,149.5,150,"Submitted");
        var brokerLines=ScannerManager.BrokerOrderLines(externalOrder);
        Check(brokerLines.Length==2&&brokerLines.Any(x=>x.Price==150)&&brokerLines.Any(x=>x.Price==149.5)&&brokerLines.All(x=>!x.CanCancel&&!x.Movable&&x.Caption!.Contains("9876")),"external stop-limit lines use actual prices and permanent order ID, not editable");
        Check(ScannerManager.BrokerOrderLines(externalOrder with{Status="Filled"}).Length==0&&ScannerManager.BrokerOrderLines(externalOrder with{Type="MKT"}).Length==0,"terminal or price-less orders do not invent price lines");
        Check(ScannerManager.BrokerNumber(double.MaxValue)==null&&ScannerManager.BrokerNumber("0")==0,"SDK unset sentinel distinct from zero");
        Check(WorkspaceCsv.Cell("=1+1")=="\"'=1+1\""&&WorkspaceCsv.Cell("x,y")=="\"x,y\"","CSV escape and formula guard");
        // Market overview shares raw IBKR bars, never substitutes a different
        // date or uses an unfinished minute or today's provisional daily close.
        Check(MarketEtfMath.Instruments.Length==17&&MarketEtfMath.Instruments.Select(x=>x.Symbol).Distinct().Count()==17,"ETF universe");
        var etfDay=new DateTime(2026,12,28);
        var etfStart=MarketMath.DayStart(etfDay);
        var etfFirst=etfStart.AddHours(4);
        V2.Candle EtfBar(DateTimeOffset at,double close)=>new(at,close,close,close,close,100);
        var etfDaily=new[]{EtfBar(new DateTimeOffset(2026,12,23,0,0,0,TimeSpan.Zero),100),EtfBar(new DateTimeOffset(2026,12,24,0,0,0,TimeSpan.Zero),104),EtfBar(new DateTimeOffset(2026,12,28,0,0,0,TimeSpan.Zero),999)};
        var completedEtfDaily=MarketEtfMath.Daily(etfDaily,etfDay);
        Check(completedEtfDaily.Length==2&&completedEtfDaily[^1].Close==104,"ETF prior session excludes selected date");
        Check(MarketEtfMath.Close(completedEtfDaily,new DateTime(2026,12,25))==null,"ETF missing exact prior session");
        Check(Math.Abs(MarketEtfMath.Change(104,100)!.Value-4)<1e-8&&MarketEtfMath.Change(104,null)==null,"ETF signed prior-close change");
        var etfMinute=new[]{EtfBar(etfFirst.AddDays(-1),99),EtfBar(etfFirst,105),EtfBar(etfFirst.AddMinutes(1),106)};
        Check(MarketEtfMath.Last(etfMinute,etfFirst.AddMinutes(1))?.Close==105,"ETF excludes unfinished minute");
        Check(MarketEtfMath.Last(etfMinute,etfStart.AddHours(3))==null,"ETF no stale prior date substitution");
        static double Luminance(Color color){
            static double Linear(byte b){double f=b/255d;return f<=.04045?f/12.92:Math.Pow((f+.055)/1.055,2.4);}
            return .2126*Linear(color.R)+.7152*Linear(color.G)+.0722*Linear(color.B);
        }
        static double Contrast(Color a,Color b){
            double x=Luminance(a),y=Luminance(b);return (Math.Max(x,y)+.05)/(Math.Min(x,y)+.05);
        }
        foreach(string name in ScannerTheme.Names){
            var palette=ScannerTheme.Get(name);
            Check(Contrast(palette.Text,palette.Header)>=4.5&&Contrast(palette.DisabledButtonText,palette.Header)>=4.5,name+" button contrast");
        }
        var c=Ini.Load(Path.Combine(AppContext.BaseDirectory,"ASJR.ini"));c.Validate();
        var source=Ini.Parse(c.ToString());Check(source.ScanRows("Gainers")==20 && source.ScanRows("MostActive")==20,"INI round trip");
        Check(source.DiscoveryCode("Gainers")=="TOP_PERC_GAIN" && source.DiscoveryCode("MostActive")=="MOST_ACTIVE","discovery codes");
        Check(source.Int("Discovery","RescanIntervalSeconds")==60,"rescan default");
        Check(source.ScannerTags("Gainers").Any(t=>t.Key=="changePercAbove"&&t.Value=="3")&&!source.ScannerTags("MostActive").Any(t=>t.Key=="changePercAbove"),"independent gain filters");
        Check(source.ScannerTags("MostActive").Any(t=>t.Key=="avgVolumeAbove"&&t.Value=="1000000")&&!source.ScannerTags("Gainers").Any(t=>t.Key=="usdMarketCapAbove"),"broker filters; disabled cap default");
        source.Sections["Gainers"]["MinMarketCap"]="1000000000";Check(source.ScannerTags("Gainers").Any(t=>t.Key=="usdMarketCapAbove"&&t.Value=="1000000000"),"optional cap tag");
        Check(source.Int("General","HistoryBatchSize")==5&&source.Int("General","MaxInitialHistoryInFlight")==5,"bulk defaults");
        source.Sections["General"].Remove("HistoryBatchSize");Check(source.UpgradeBulk()&&!source.UpgradeBulk(),"bulk migration");
        Check(source.Int("General","RequestIntervalMs")==500,"new pacing default");
        var oldPacing=Ini.Parse(source.ToString());oldPacing.Sections["General"].Remove("HistoryPacingVersion");oldPacing.Sections["General"]["RequestIntervalMs"]="1500";
        Check(oldPacing.UpgradeBulk()&&oldPacing.Int("General","RequestIntervalMs")==500,"migrate previous default pacing");
        oldPacing.Sections["General"]["RequestIntervalMs"]="2500";Check(!oldPacing.UpgradeBulk()&&oldPacing.Int("General","RequestIntervalMs")==2500,"keep custom pacing");
        Check(!source.UpgradeMomentumPreset(),"preset not reapplied");
        var old=Ini.Parse("[General]\nResultsPerGroup=10\n[GroupA]\nInstrument=STK\nLocationCode=STK.US.MAJOR");
        Check(old.UpgradeDiscovery() && old.Int("Discovery","ResultsPerScan")==10 && !old.UpgradeDiscovery(),"legacy migration");
        Check(old.UpgradeMomentumPreset() && old.ScanRows("Gainers")==20 && !old.UpgradeMomentumPreset(),"preset migration");
        var row=new Row("TEST",3,20,1,2,0.3,0.5,1,1000,1000000,2,0,"LIVE");
        var strength=MarketMath.MomentumStrength(row,null,null,source);
        Check(strength.Met==5 && strength.Known==5 && strength.Moving,"strength missing enrichment");
        Check(Math.Abs(MarketMath.Pct(103,100)!.Value-3)<0.000001,"return calculation");
        Check(MarketMath.Pct(1,0)==null,"invalid previous price");
        SortKey[] keys=[new("Gap",true),new("News",true),new("Vol",true)];
        var rows=new (string Symbol,double? Gap,double? News,double? Vol)[]{
            ("MISSING",null,10,9000000),("C",3,0.2,900000),("B",3,0.3,900000),
            ("A",3,0.3,2000000),("TOP",4,-0.5,100),("NO_NEWS",3,null,5000000),
            ("NEG",3,-0.3,9000000),("NO_VOL",3,0.3,null)};
        IComparable? Value((string Symbol,double? Gap,double? News,double? Vol) x,string col)=>col switch{"Gap"=>x.Gap,"News"=>x.News,"Vol"=>x.Vol,_=>null};
        Check(BoardSort.Apply(rows,keys,Value).Select(x=>x.Symbol).SequenceEqual(new[]{"TOP","A","B","NO_VOL","C","NEG","NO_NEWS","MISSING"}),"three-level numeric sorting, missing values last");
        Check(BoardSort.Apply(rows,BoardSort.Reverse(keys,0),Value).Last().Symbol=="MISSING","ascending keeps unknown last");
        Check(BoardSort.Compare(double.NaN,1D,true)>0 && BoardSort.Compare(null,-1D,false)>0,"invalid values last");
        Check(BoardSort.Assign(keys,new("Vol",true),0).Select(k=>k.Column).SequenceEqual(new[]{"Vol","News","Gap"}),"priority swap");
        Check(BoardSort.Promote(keys,new("Revenue",true)).Select(k=>k.Column).SequenceEqual(new[]{"Revenue","Gap","News"}),"promote retains three priorities");
        Check(BoardSort.Parse(BoardSort.Format(keys),keys,new[]{"Gap","News","Vol"}).SequenceEqual(keys),"sort setting round trip");
        Check(BoardSort.Parse("Gap:desc,Gap:asc,Vol:desc",keys,new[]{"Gap","News","Vol"}).SequenceEqual(keys),"invalid duplicate resets to default");
        Check(V2.Lists.Length==11&&V2.Lists.Distinct().Count()==11,"V2 scanner names");
        Check(source.Int("V2","RefreshSeconds")==300&&!V2.Upgrade(source),"V2 migration and 5 minute timer");
        var previousSort=Ini.Parse(source.ToString());
        previousSort.Sections["V2"].Remove("SortDefaultsVersion");
        previousSort.Sections["Gainers"]["Sort"]="Gap %:desc,News Sentiment:desc,Today Vol:desc";
        previousSort.Sections["Losers"]["Sort"]="Gap %:asc,News Sentiment:asc,Today Vol:desc";
        previousSort.Sections["VolumeBreakout"]["Sort"]="Volume Spike:desc,RVOL:desc,ATR:desc";
        previousSort.Sections["ORB"]["Sort"]="Strength %:desc,RVOL:desc,Today Vol:desc";
        previousSort.Sections["VWAP"]["Sort"]="RVOL:desc,News Sentiment:asc,ATR:desc";
        Check(V2.Upgrade(previousSort)&&!V2.Upgrade(previousSort),"one-time sort default migration");
        Check(previousSort.Get("Gainers","Sort")=="Gain %:desc,News Sentiment:desc,Today Vol:desc"&&
              previousSort.Get("Losers","Sort")=="Gain %:asc,News Sentiment:asc,Today Vol:desc","gainer/loser priority uses gain not gap");
        Check(previousSort.Get("VolumeBreakout","Sort")=="Volume Spike:desc,RVOL:desc,Strength %:desc"&&
              previousSort.Get("ORB","Sort")=="Strength %:desc,RVOL:desc,Volume Spike:desc","technical defaults migrated");
        Check(previousSort.Get("VWAP","Sort")=="RVOL:desc,News Sentiment:asc,ATR:desc","custom priorities preserved");
        string[] layoutFields=["Ticker","News Sentiment","Rev YoY %","Earnings","Gain %","Gap %","Price","Today Vol","RVOL","ATR","Strength %","Level","Volume Spike","Side","Signal UK"];
        foreach(string k in V2.Lists){
            var defaults=V2.Defaults(k);
            var layout=V2.DisplayColumns(k,defaults,layoutFields);
            Check(layout.Length==layoutFields.Length&&layout.Distinct().Count()==layoutFields.Length&&layout[0]=="Ticker"&&
                layout.Skip(1).Take(3).SequenceEqual(defaults.Select(x=>x.Column)),k+" unique leading sort columns");
            if(V2.Advanced(k))Check(layout.Skip(4).Take(4).SequenceEqual(new[]{"Side","Level","Price","Signal UK"}),k+" leading direction and signal fields");
        }
        Check(V2.BrowserExecutable("Google Chrome")=="chrome.exe"&&V2.BrowserExecutable("System Default")==null&&V2.BrowserExecutable("Firefox")=="firefox.exe","browser preferences");
        var session=new DateTimeOffset(2026,7,1,13,30,0,TimeSpan.Zero);
        var bars=Enumerable.Range(0,5).Select(i=>new V2.Candle(session.AddMinutes(i),100,101,99,100,1000)).Append(new V2.Candle(session.AddMinutes(5),100,103,100,102,3000)).ToArray();
        Check(V2.Evaluate("ORB",bars,source,session.AddMinutes(6))?.Side=="Long","completed five minute ORB");
        Check(V2.EvaluateLatest("ORB",bars,source,session.AddMinutes(9))?.At==session.AddMinutes(6),"five-minute refresh retains recent breakout");
        Check(V2.EvaluateLatest("ORB",bars,source,session.AddMinutes(12))==null,"expired breakout is not resurfaced");
        Check(V2.Evaluate("ORB",bars,source,session.AddMinutes(5))==null,"ORB excludes incomplete candle");
        Check(V2.Evaluate("ORB",bars.Where((b,i)=>i!=2),source,session.AddMinutes(6))==null,"gap in bars rejects signal");
        Check(V2.Evaluate("HODLOD",bars,source,session.AddMinutes(6))?.Side=="Long","HOD breakout");
        Check(V2.Evaluate("VWAP",bars,source,session.AddMinutes(6))?.Side=="Long","VWAP reclaim");
        Check(V2.EvaluateSession("ORB",bars,source,session.AddHours(5))?.At==session.AddMinutes(6),"backdate session finds earlier signal");
        var pre=Enumerable.Range(0,20).Select(i=>new V2.Candle(session.AddMinutes(-20+i),100,101,99,100,1000)).Append(new V2.Candle(session,100,103,100,102,3000)).ToArray();
        Check(V2.Evaluate("RTHBreakout",pre,source,session.AddMinutes(1))?.Side=="Long","premarket high cross with volume");
        Check(V2.Evaluate("RTHBreakout",pre,source,session)==null,"incomplete RTH minute excluded");
        Check(V2.Evaluate("RTHBreakout",pre.TakeLast(1),source,session.AddMinutes(1))==null,"missing premarket not fabricated");
        var weak=pre.Take(20).Append(new V2.Candle(session,100,103,100,102,1000)).ToArray();
        var weakReview=V2.ReviewPremarket(weak,source,session.AddMinutes(1));
        Check(weakReview.Confirmed==null&&weakReview.Distance>0&&weakReview.VolumeSpike==1&&weakReview.Reason.Contains("volume"),"unqualified cross still shows price distance and volume");
        var thresholdCross=pre.Take(20).Append(new V2.Candle(session,100,101.07,100,101.05,1000)).Append(new V2.Candle(session.AddMinutes(1),101.05,102,101,101.5,3000)).ToArray();
        Check(V2.EvaluateSession("RTHBreakout",thresholdCross,source,session.AddMinutes(2))?.At==session.AddMinutes(2),"minimum breakout distance can be reached on following adjacent candle");
        var missingBefore=pre.Take(20).Append(new V2.Candle(session,100,101,99,100,1000)).Append(new V2.Candle(session.AddMinutes(2),100,103,100,102,3000)).ToArray();
        Check(V2.ReviewPremarket(missingBefore,source,session.AddMinutes(3)).Confirmed==null,"cannot infer cross through missing adjacent minute");
        var later=missingBefore.Take(21).Append(new V2.Candle(session.AddMinutes(2),100,101,99,100,1000)).Append(new V2.Candle(session.AddMinutes(3),100,103,100,102,3000)).ToArray();
        Check(V2.EvaluateSession("RTHBreakout",later,source,session.AddMinutes(4))?.At==session.AddMinutes(4),"unrelated earlier gap does not veto adjacent confirmed cross");
        var opened=pre.Take(20).Append(new V2.Candle(session,102,104,102,103,3000)).ToArray();
        Check(V2.ReviewPremarket(opened,source,session.AddMinutes(1)).Confirmed==null&&V2.ReviewPremarket(opened,source,session.AddMinutes(1)).Distance>0,"opening already above trigger is not a post-open crossing");
        Check(V2.EvaluateLatest("RTHBreakout",pre,source,session.AddMinutes(7))==null&&V2.EvaluateSession("RTHBreakout",pre,source,session.AddMinutes(7))!=null,"live recent signal versus full historical session");
        Check(Backdate.End(Backdate.Cutoff(new DateTime(2025,12,24)))=="20251225-05:00:00"&&MarketMath.RegularCloseHour(new DateTime(2025,12,24))==13,"Christmas Eve full date, early RTH close remains separate");
        Check(Backdate.End(Backdate.Cutoff(new DateTime(2025,12,23)))=="20251224-05:00:00"&&MarketMath.ET(Backdate.Cutoff(new DateTime(2025,12,23))).Date==new DateTime(2025,12,23),"selected date includes end of calendar day");
        Check(!Backdate.Enabled(source)&&source.DiscoveryCode("GapUp")=="HIGH_OPEN_GAP"&&source.DiscoveryCode("GapDown")=="LOW_OPEN_GAP"&&source.DiscoveryCode("RTHBreakout")=="TOP_PERC_GAIN","gap and RTH discovery defaults");
        var lowBreak=bars.Take(5).Append(new V2.Candle(session.AddMinutes(5),100,100,97,98,3000)).ToArray();
        Check(V2.Evaluate("ORB",lowBreak,source,session.AddMinutes(6))?.Side=="Short","short ORB");
        var volume=Enumerable.Range(0,20).Select(i=>new V2.Candle(session.AddMinutes(i),100,101,99,100,1000)).Append(new V2.Candle(session.AddMinutes(20),100,103,100,102,3000)).ToArray();
        Check(V2.Evaluate("VolumeBreakout",volume,source,session.AddMinutes(21))?.VolumeSpike==3,"volume breakout multiple");
        var reversal=Enumerable.Range(0,29).Select(i=>new V2.Candle(session.AddMinutes(i),100,105,99,104,1000)).Append(new V2.Candle(session.AddMinutes(29),104,105,103,104,1000)).Append(new V2.Candle(session.AddMinutes(30),104,104,101,102,2000)).ToArray();
        Check(V2.Evaluate("ExtremeReversal",reversal,source,session.AddMinutes(31))?.Side=="Short","extreme reversal after expansion");
        Check(V2.Aggregate(bars,5).Length==1&&V2.Aggregate(bars,5)[0].Volume==5000,"complete local aggregation");
        var daily=Enumerable.Range(0,15).Select(i=>new V2.Candle(session.AddDays(i),100,102,99,101,1000));
        Check(V2.Atr(daily)==3&&V2.Atr(daily.Take(14))==null,"ATR requires 15 daily candles");
        Check(V2.DecisionOrder.Take(3).SequenceEqual(new[]{"ORB","RTHBreakout","ExtremeReversal"})&&V2.DecisionOrder.Order().SequenceEqual(V2.Lists.Order()),"breakout and reversal priority; all tabs retained");
        Check(!V2.NeedsLegacyVolume(source,V2.Lists)&&V2.DecisionKinds(false).SequenceEqual(new[]{1,0}),"fast scan requires only minute and daily");
        var withRvol=Ini.Parse(source.ToString());withRvol.Sections["ORB"]["MinRVOL"]="2";
        Check(V2.NeedsLegacyVolume(withRvol,["ORB"])&&V2.DecisionKinds(true).Contains(5),"configured RVOL filter restores legacy history");
        var minuteRow=MarketMath.ReadMinute("TEST",bars,daily.Select(b=>b with {At=b.At.AddDays(-30)}),source,session.AddMinutes(6),true);
        Check(minuteRow.Price==bars[^1].Close&&minuteRow.TodayVol==bars.Sum(b=>b.Volume)&&minuteRow.Rvol==null&&minuteRow.M5.HasValue,"fast minute row and honest missing RVOL");
        var gapped=MarketMath.ReadMinute("TEST",bars.Where((b,i)=>i!=2),[],source,session.AddMinutes(6),true);
        Check(gapped.TodayVol==bars.Where((b,i)=>i!=2).Sum(b=>b.Volume)&&gapped.M5.HasValue&&gapped.Gain==null,"observed volume excludes unavailable minute; missing daily baseline not fabricated");
        // 24h rows and live signals: same inputs during overnight/premarket/postmarket.
        var overnight=bars.Select(b=>b with {At=b.At.AddHours(-8)}).ToArray();
        var overnightEnd=overnight[^1].At.AddMinutes(1);
        var overnightRow=MarketMath.ReadMinute("TEST",overnight,daily.Select(b=>b with {At=b.At.AddDays(-30)}),source,overnightEnd,false);
        Check(overnightRow.Price==102&&overnightRow.Gain.HasValue&&overnightRow.TodayVol==8000&&overnightRow.M5.HasValue&&overnightRow.Gap==null,"pre-04:00 metrics populated; true regular opening gap unavailable");
        Check(V2.EvaluateLatest("HODLOD",overnight,source,overnightEnd)?.Side=="Long"&&V2.EvaluateLatest("VWAP",overnight,source,overnightEnd)?.Side=="Long","overnight HOD and VWAP signals");
        Check(V2.Evaluate("ORB",overnight,source,overnightEnd)==null&&V2.Evaluate("RTHBreakout",overnight,source,overnightEnd)==null,"ORB and RTH breakout reject overnight");
        var after=volume.Select(b=>b with {At=b.At.AddHours(8)}).ToArray();
        Check(V2.Evaluate("VolumeBreakout",after,source,after[^1].At.AddMinutes(1))?.VolumeSpike==3,"after-hours volume breakout");
        Check(V2.Evaluate("HODLOD",overnight.Where((b,i)=>i!=4),source,overnightEnd)==null,"24h signals never bridge missing adjacent candle");
        Check(V2.Evaluate("HODLOD",overnight.Where((b,i)=>i!=2),source,overnightEnd)?.Side=="Long","unrelated earlier gap permits observed adjacent live breakout");
        var endDate=new DateTime(2025,12,23);var end=Backdate.Cutoff(endDate);
        var finalBar=new V2.Candle(MarketMath.DayStart(endDate.AddDays(1)).AddMinutes(-1),100,102,99,101,200);
        Check(MarketMath.DayCandles([finalBar,finalBar with {At=finalBar.At.AddMinutes(1)}],endDate,end).Length==1,"23:59 ET completed bar included, next date excluded");
        // Cache viewer uses the same cutoff, only observed minutes, and complete
        // session-aligned aggregates. No broker dependency.
        var chartDay=MarketMath.ET(session).Date;
        var chartSnapshot=new CachedChartSnapshot(session.AddMinutes(6),bars.Append(new V2.Candle(session.AddMinutes(6),102,104,101,103,1000)).ToArray(),
            new[]{new V2.Candle(session.AddDays(-1),98,104,97,100,1000),new V2.Candle(session,100,999,1,102,1000)});
        var chartMinutes=CachedChartMath.Session(chartSnapshot,chartDay,true);
        Check(chartMinutes.Length==6&&chartMinutes[^1].At==session.AddMinutes(5),"chart cutoff excludes incomplete minute");
        var wholeSnapshot=chartSnapshot with {Minute=chartSnapshot.Minute.Concat(overnight).ToArray()};
        Check(CachedChartMath.Session(wholeSnapshot,chartDay,false).Length==12&&CachedChartMath.Session(wholeSnapshot,chartDay,true).Length==6,"chart includes overnight unless RTH only");
        Check(CachedChartMath.Vwap(wholeSnapshot,chartDay).Length==12&&CachedVolumeProfile.ForCutoff(wholeSnapshot).Current?.ObservedMinutes==12,"24h chart VWAP and profile use same raw minutes");
        using(var packet=System.Text.Json.JsonDocument.Parse(WebChartWorkspace.BuildSnapshot("TEST",wholeSnapshot,5,7))){
            var webRoot=packet.RootElement;var frames=webRoot.GetProperty("frames");
            Check(webRoot.GetProperty("token").GetInt32()==7&&frames.GetProperty("1a").GetProperty("bars").GetArrayLength()==12&&frames.GetProperty("1r").GetProperty("bars").GetArrayLength()==6,"Web chart common full-session cache and RTH toggle");
            Check(frames.GetProperty("240a").GetProperty("bars").GetArrayLength()>0&&frames.GetProperty("1440a").GetProperty("bars").GetArrayLength()==1&&frames.GetProperty("1440r").GetProperty("bars").GetArrayLength()==2,"4H and 1D snapshots, prior RTH daily cache included only in RTH");
            Check(!webRoot.TryGetProperty("scanner_mark",out _),"Web chart snapshot does not fabricate tick prices");
            Check(File.Exists(Path.Combine(AppContext.BaseDirectory,"MainChartWeb","lightweight-charts.standalone.production.js")),"Bundled exact chart engine asset");
        }

        var chartFive=CachedChartMath.Aggregate(chartMinutes,chartDay,5);
        Check(chartFive.Length==1&&chartFive[0].Volume==5000&&chartFive[0].At==session,"chart 5m aligned to opening; incomplete group excluded");
        Check(CachedChartMath.Aggregate(chartMinutes.Where((b,i)=>i!=2).ToArray(),chartDay,5).Length==0,"chart never fills missing minutes");
        var sparseChart=chartMinutes.Where((b,i)=>i!=2).ToArray();
        var observedChart=CachedChartMath.Aggregate(sparseChart,chartDay,5,true);
        Check(observedChart.Length==2&&observedChart.Sum(x=>x.Volume)==sparseChart.Sum(x=>x.Volume)&&observedChart[0].At==session,"compact chart renders sparse/partial observed higher-frame candles without inventing volume");
        var geomProfiles=CachedChartMath.CompactBounds(1000,600,13,true);
        var geomPlain=CachedChartMath.CompactBounds(1000,600,13,false);
        Check(geomProfiles.Price.Width==geomPlain.Price.Width&&geomProfiles.Price.Width>900&&geomProfiles.Price.Left==geomPlain.Price.Left,"overlay profiles reserve no candle width");
        var geomSmall=CachedChartMath.CompactBounds(230,260,13,false);
        Check(geomSmall.Price.Width>140&&geomSmall.Price.Height>150&&geomSmall.Volume.Height>0,"small chart retains drawable price and volume area");
        var chartLevels=CachedChartMath.Levels(chartSnapshot,chartDay,5);
        Check(chartLevels.Single(l=>l.Name.StartsWith("PDH")).Price==104&&chartLevels.Single(l=>l.Name.StartsWith("ORH")).Price==101,"chart levels use prior daily and completed opening range");
        Check(!CachedChartMath.Levels(chartSnapshot with {Minute=chartMinutes.Skip(1).ToArray()},chartDay,5).Any(l=>l.Name.StartsWith("ORH")),"missing first minute makes OR unavailable");
        Check(CachedChartMath.Vwap(chartSnapshot,chartDay).Length==6,"VWAP estimate from completed observed minutes");
        // Multi-session navigation: compress overnight/uncached date gaps only;
        // preserve missing intraday minutes and never include a future candle.
        var earlier=chartMinutes.Where((b,i)=>i!=2).Select(b=>b with {At=b.At.AddDays(-5)}).ToArray();
        var multi=chartSnapshot with {Minute=earlier.Concat(chartSnapshot.Minute).Append(chartMinutes[0] with {At=session.AddDays(1)}).ToArray()};
        var timeline=CachedChartMath.Timeline(multi,true,1,5);
        Check(timeline.Length==2&&timeline[0].Bars.Length==5&&timeline[1].Bars.Length==6,"timeline includes all cached sessions, excludes incomplete and future minutes");
        Check(timeline[0].End==6&&timeline[1].Start==6&&timeline[1].End==12,"timeline compresses interday gap, retains intraday gap");
        Check(timeline[0].Position(earlier[2].At)==3&&timeline[1].Time(6)==session,"timeline maps actual candle times across sessions");
        Check(timeline[0].Vwap.Length==5&&timeline[1].Vwap.Length==6&&timeline[1].Vwap[0].Price==CachedChartMath.Vwap(chartSnapshot,chartDay)[0].Price,"VWAP restarts by session");
        var grouped=CachedChartMath.Timeline(multi,true,5,5);
        Check(grouped.Length==1&&grouped[0].Day==chartDay&&grouped[0].Bars.Length==1,"timeline higher timeframe rejects incomplete buckets within each day");
        Check(CachedChartMath.ClampWindow(12,-5,6)==(0d,6d)&&CachedChartMath.ClampWindow(12,99,6)==(6d,12d)&&CachedChartMath.ClampWindow(12,9,100)==(0d,12d),"scroll bounded by oldest and newest cached bars");
        Check(CachedChartMath.Timeline(multi with {Minute=[]},true,1,5).Length==0,"empty timeline safe");
        // Fixed volume profiles are deliberately approximate from raw minute OHLCV.
        var vpMinute=new V2.Candle(session,100,102,100,101,100);
        var vp=CachedVolumeProfile.Estimate(chartDay,[vpMinute,new V2.Candle(session.AddMinutes(1),101.5,101.5,101.5,101.5,100)],100,1,3);
        Check(vp!=null&&Math.Abs(vp.TotalVolume-200)<1e-8&&vp.Bins[0].Volume==50&&vp.Bins[1].Volume==150&&vp.Bins[2].Volume==0,"profile allocates volume by range overlap and point candle; conserves volume");
        Check(vp!=null&&vp.Poc==101.5&&vp.Val==101&&vp.Vah==102,"profile POC and contiguous 70% VA from bin boundaries");
        var vpTie=CachedVolumeProfile.Estimate(chartDay,[vpMinute],100,1,3);
        Check(vpTie!=null&&vpTie.PocIndex==0&&vpTie.Val==100&&vpTie.Vah==102,"profile deterministic lower tie and VA expansion");
        Check(CachedVolumeProfile.Estimate(chartDay,[vpMinute with {Volume=0}],100,1,3)==null,"zero volume profile unavailable");
        var missingYesterday=CachedVolumeProfile.ForCutoff(multi);
        Check(missingYesterday.PreviousDate==chartDay.AddDays(-1)&&missingYesterday.Previous==null&&missingYesterday.Current?.ObservedMinutes==6,"exact yesterday missing: never substitute previous cached session");
        var yesterday=earlier.Select(b=>b with {At=b.At.AddDays(4)}).ToArray();
        var twoDays=multi with {Minute=multi.Minute.Concat(yesterday).ToArray()};
        var pair=CachedVolumeProfile.ForCutoff(twoDays);
        Check(pair.PreviousDate==chartDay.AddDays(-1)&&pair.CurrentDate==chartDay&&pair.Previous?.ObservedMinutes==5&&pair.Current?.ObservedMinutes==6,"fixed yesterday and today from scanner cutoff");
        Check(pair.Previous!=null&&pair.Current!=null&&Math.Abs(pair.Previous.TotalVolume-yesterday.Sum(b=>b.Volume))<1e-6&&Math.Abs(pair.Current.TotalVolume-chartMinutes.Sum(b=>b.Volume))<1e-6&&pair.Previous.Bins.Select(b=>b.Low).SequenceEqual(pair.Current.Bins.Select(b=>b.Low)),"shared bin grid and volume conservation across exact dates");
        var withPm=twoDays with {Minute=twoDays.Minute
            .Append(new V2.Candle(session.AddMinutes(-1),99,100,99,100,500))
            .Append(new V2.Candle(session.AddDays(-1).AddHours(7),100,101,100,101,600))
            .Append(new V2.Candle(session.AddHours(7),100,101,100,101,600)).ToArray()};
        var full=CachedVolumeProfile.ForCutoff(withPm);
        Check(full.Current?.ObservedMinutes==7&&full.Previous?.ObservedMinutes==6,"full 24h profiles include premarket and prior after-hours, exclude candles after cutoff");
        var weekend=CachedVolumeProfile.ForCutoff(twoDays with {Cutoff=CachedChartMath.At(chartDay.AddDays(4),20)});
        Check(weekend.PreviousDate==chartDay.AddDays(3)&&weekend.CurrentDate==chartDay.AddDays(4)&&weekend.Previous==null&&weekend.Current==null,"weekends or uncached exact dates do not roll back to an earlier session");
        var refPalette=new[]{ChartReferencePalette.Prior,ChartReferencePalette.Premarket,ChartReferencePalette.Opening,ChartReferencePalette.Session,ChartReferencePalette.Vwap,ChartReferencePalette.Signal,ChartReferencePalette.Last};
        Check(refPalette.Distinct().Count()==refPalette.Length&&refPalette.All(color=>Contrast(color,CandlePlot.Bg)>=4.5),"reference lines and labels use distinct high-contrast colors");
        Check(chartLevels.Single(l=>l.Name.StartsWith("PDH")).Color==ChartReferencePalette.Prior&&chartLevels.Single(l=>l.Name.StartsWith("ORH")).Color==ChartReferencePalette.Opening,"reference groups use their assigned colors");
        var chartLayout=V2.DisplayColumns("ORB",V2.FastDefaults("ORB"),layoutFields.Append("Cached Chart"));
        Check(chartLayout.Take(2).SequenceEqual(new[]{"Cached Chart","Ticker"})&&chartLayout.Skip(2).Take(3).SequenceEqual(V2.FastDefaults("ORB").Select(x=>x.Column)),"eye precedes ticker; priority fields retained");
        Check(V2.ColumnLabel("VolumeBreakout","Volume Spike")=="Volume Spike (x)"&&V2.ColumnLabel("VolumeBreakout","Strength %")=="Breakout %","readable volume header labels");
        // Archive uses independent daily UK-labelled files and appends across instances.
        string root=Path.Combine(Path.GetTempPath(),"ASJR-history-test-"+Guid.NewGuid().ToString("N"));
        try{
            var stamp=new DateTimeOffset(2026,7,1,23,30,0,TimeSpan.Zero);
            var archive=new ScanHistory(root);
            using(var cache=new V2History(root))cache.Complete(123,false,bars,session.AddMinutes(6));
            using(var reopened=new V2History(root))Check(reopened.Get(123,false).Count==6,"persistent minute snapshot");
            using(var cache=new V2History(root))cache.Complete(123,true,daily,session.AddDays(16));
            using(var reopened=new V2History(root))Check(reopened.Get(123,true).Count==15,"persistent daily snapshot");
            // Cache planner uses observed completed timestamps, not just file age.
            var at=session.AddMinutes(10);
            var five=new[]{new V2.Candle(session,100,102,99,101,5000),new V2.Candle(session.AddMinutes(5),101,103,100,102,6000)};
            Check(V2History.MissingRth(five.Select(b=>b.At),at,5)==null,"5m complete cache needs no backfill");
            Check(V2History.MissingRth(five.Take(1).Select(b=>b.At),at,5)==session.AddMinutes(5),"5m missing tail detected");
            Check(V2History.MissingRth(bars.Where((b,i)=>i!=2).Select(b=>b.At),session.AddMinutes(6),1)==session.AddMinutes(2),"1m interior gap detected");
            Check(V2History.TailDuration(session.AddMinutes(5),at,5,"2 M")=="600 S","small legacy gap request");
            using(var cache=new V2History(root)){
                Check(cache.LegacyDuration(456,source,at)==source.Get("Volume","HistoryDuration"),"cold legacy full history");
                Check(cache.Duration(456,false,at,true)=="1 D"&&cache.Duration(456,false,at)=="5 D","fast cold minute window; legacy preserved");
                cache.SaveLegacy(456,five.Append(new V2.Candle(at,102,103,101,102,100)),at);
                Check(cache.LegacyDuration(456,source,at)==null,"warm complete legacy cache skips request");
                Check(cache.LegacyDuration(456,source,at.AddMinutes(5))=="600 S","warm legacy incremental request");
                cache.Complete(457,false,overnight,overnightEnd);
                Check(!cache.Needs(457,false,overnightEnd)&&cache.Needs(457,false,overnightEnd.AddMinutes(5)),"overnight cache refresh after stale tail");
                cache.Complete(456,false,bars,session.AddMinutes(6));
                Check(!cache.Needs(456,false,session.AddMinutes(6)),"warm minute skip");
                Check(cache.Needs(456,false,session.AddMinutes(8))&&cache.Duration(456,false,session.AddMinutes(8))=="300 S","warm minute tail");
                var prior=Enumerable.Range(0,30).Select(i=>new V2.Candle(new DateTimeOffset(2026,5,20,0,0,0,TimeSpan.Zero).AddDays(i),100,102,99,101,1000)).ToArray();
                cache.Complete(456,true,prior,new DateTimeOffset(2026,6,19,14,0,0,TimeSpan.Zero));
                Check(!cache.Needs(456,true,new DateTimeOffset(2026,6,19,15,0,0,TimeSpan.Zero)),"daily cache has prior weekday");
                Check(cache.Duration(456,true,new DateTimeOffset(2026,6,22,15,0,0,TimeSpan.Zero))=="6 D","daily tail not 45 days");
            }
            using(var cache=new V2History(root)){
                Check(cache.GetLegacy(456).Count==2,"legacy cache survives restart and excludes incomplete bar");
                Check(cache.Get(456,false).Count==6&&cache.Get(456,true).Count==30,"all IBKR timeframes survive restart");
                cache.SaveLegacy(456,new[]{five[1] with {Volume=6100}},at);
                Check(cache.GetLegacy(456).Count==2&&cache.GetLegacy(456)[five[1].At].Volume==6100,"overlap merges by timestamp");
            }
            using(var cache=new V2History(root)){
                cache.CompleteHistorical(987,session.AddMinutes(6),1,bars.Append(new V2.Candle(session.AddMinutes(6),102,104,101,103,1000)),true);
                Check(cache.Historical(987,session.AddMinutes(6),1).Length==6&&cache.Get(987,false).Count==6,"historical candles share live cache without future bars");
                cache.Complete(987,false,new[]{new V2.Candle(session.AddDays(20),102,104,101,103,1000)},session.AddDays(20).AddMinutes(1));
                Check(cache.Historical(987,session.AddMinutes(6),1).Length==6&&cache.Get(987,false).Count==7,"later live candles excluded by selected cutoff, old candles retained");
            }
            using(var cache=new V2History(root)){
                Check(cache.Historical(987,session.AddMinutes(6),1).Length==6&&cache.Get(987,false).Count==7,"shared cache survives restart");
                Check(!cache.HistoricalNeeds(987,session.AddMinutes(6),1,source),"completed historical coverage reused");
            }
            var oldPath=Path.Combine(root,"CandleCacheV2","back-20260701-988-1.json");
            File.WriteAllText(oldPath,System.Text.Json.JsonSerializer.Serialize(bars));
            using(var cache=new V2History(root))Check(cache.Get(988,false).Count==6,"migrate old dated candles into shared cache");
            Check(!File.Exists(oldPath)&&File.Exists(Path.Combine(root,"CandleCacheV2","988-minute.json")),"old duplicate retired after shared write");
            archive.Write("ScanStarted",new{CycleId="historical-test"},stamp,backdate:true);
            Check(File.Exists(Path.Combine(archive.DirectoryPath,"2026-07-02.backdate.jsonl"))&&!File.Exists(archive.FilePath(stamp)),"historical archive separate from live");
            archive.Write("ScanStarted",new{CycleId="cycle-test"},stamp);
            new ScanHistory(root).Write("ScanCompleted",new{CycleId="cycle-test",Gap=(double?)null},stamp);
            archive.Write("YahooResponse",new{Symbol="TEST"},stamp,true);
            Check(Path.GetFileName(archive.FilePath(stamp))=="2026-07-02.scans.jsonl","history UK date rollover");
            var lines=File.ReadAllLines(archive.FilePath(stamp));
            Check(lines.Length==2&&File.ReadAllLines(archive.FilePath(stamp,true)).Length==1,"archive appends and separates Yahoo");
            using(var doc=System.Text.Json.JsonDocument.Parse(lines[1])){
                Check(doc.RootElement.GetProperty("Kind").GetString()=="ScanCompleted"&&doc.RootElement.GetProperty("Data").GetProperty("Gap").ValueKind==System.Text.Json.JsonValueKind.Null,"archive preserves unknown value");
            }
            File.AppendAllText(archive.FilePath(stamp),"partial-tail");
            archive.Write("ScanStarted",new{CycleId="second"},stamp);
            lines=File.ReadAllLines(archive.FilePath(stamp));
            using(var doc=System.Text.Json.JsonDocument.Parse(lines[^1]))Check(lines.Length==4&&lines[2]=="partial-tail"&&doc.RootElement.GetProperty("Kind").GetString()=="ScanStarted","isolates interrupted tail");
        }finally{if(Directory.Exists(root))Directory.Delete(root,true);}
    }
}

