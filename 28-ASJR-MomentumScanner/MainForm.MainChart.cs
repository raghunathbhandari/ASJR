namespace ASJR.Scanner;
internal sealed partial class MainForm
{
    MainChartForm? mainChart,secondChart,activeChart;
    bool applicationExitRequested;
    DailyFavourites? chartFavourites;
    MainChartForm[] OpenCharts=>new[]{mainChart,secondChart}.OfType<MainChartForm>().Where(c=>!c.IsDisposed).ToArray();
    AccountReportsForm? accountReports;
    // Work-area coordinates (including negative monitor origins) exclude the taskbar.
    internal static (Rectangle Scanner,Rectangle Chart) SplitDesktop(Rectangle area)
    {
        int scannerWidth=area.Width/4;
        return (new Rectangle(area.Left,area.Top,scannerWidth,area.Height),
                new Rectangle(area.Left+scannerWidth,area.Top,area.Width-scannerWidth,area.Height));
    }
    static void PlaceDesktopWindow(Form window,Rectangle bounds)
    {
        window.StartPosition=FormStartPosition.Manual;
        window.WindowState=FormWindowState.Normal;
        // On narrower monitors, let the existing grid scroll instead of imposing an overlap.
        window.MinimumSize=new Size(Math.Min(window.MinimumSize.Width,bounds.Width),Math.Min(window.MinimumSize.Height,bounds.Height));
        window.Bounds=bounds;
    }
    internal static bool ShouldHideScanner(CloseReason reason,bool exitRequested,int openCharts)=>reason==CloseReason.UserClosing&&!exitRequested&&openCharts>0;
    internal static bool ShouldExitAfterChartClose(bool scannerVisible,bool exitRequested,int openCharts)=>!scannerVisible&&!exitRequested&&openCharts==0;
    void ExitApplication(){applicationExitRequested=true;Close();}
    void HandleScannerClosing(FormClosingEventArgs e){
        if(ShouldHideScanner(e.CloseReason,applicationExitRequested,OpenCharts.Length)){
            e.Cancel=true;Hide();log.Write("INFO","Scanner window hidden; MainChart and IBKR engine remain active.");return;
        }
        applicationExitRequested=true;
    }
    void ShowScannerWindow()
    {
        if(!Visible){Show();log.Write("INFO","Scanner window shown");}
        if(WindowState==FormWindowState.Minimized)WindowState=FormWindowState.Normal;
        Activate();
    }
    internal static (Rectangle First,Rectangle Second) SplitChartArea(Rectangle area){
        int left=area.Width/2;return (new Rectangle(area.Left,area.Top,left,area.Height),new Rectangle(area.Left+left,area.Top,area.Width-left,area.Height));
    }
    void CloseMainCharts(){foreach(var chart in OpenCharts)chart.Close();activeChart=null;}
    void OpenMainChart(string? symbol=null){
        var existing=activeChart is {IsDisposed:false}&&activeChart.IsCurrentContext?activeChart:OpenCharts.FirstOrDefault(x=>x.IsCurrentContext);
        if(existing!=null){
            if(!string.IsNullOrWhiteSpace(symbol))existing.LoadSymbol(symbol);
            if(existing.WindowState==FormWindowState.Minimized)existing.WindowState=FormWindowState.Normal;
            existing.Activate();return;
        }
        foreach(var old in OpenCharts)old.Close();
        CreateMainChart(1,symbol);
    }
    void OpenAdditionalMainChart(){
        foreach(var old in OpenCharts.Where(x=>!x.IsCurrentContext).ToArray())old.Close();
        if(OpenCharts.Length>=2){
            var other=OpenCharts.FirstOrDefault(x=>!ReferenceEquals(x,activeChart))??OpenCharts[0];
            if(other.WindowState==FormWindowState.Minimized)other.WindowState=FormWindowState.Normal;
            other.Activate();return;
        }
        CreateMainChart(mainChart is {IsDisposed:false}?2:1,null);
    }
    void CreateMainChart(int slot,string? symbol){
        if(scanner==null)scanner=new(config,home,log,scanHistory,false);
        var manager=scanner;
        bool historical=manager.HistoricalMode;var cutoff=manager.EffectiveTime;
        bool SameContext()=>ReferenceEquals(scanner,manager)&&manager.HistoricalMode==historical&&(!historical||manager.EffectiveTime==cutoff);
        try{
            chartFavourites??=new(home);chartFavourites.SetFixed(LocationScanner.Fixed(config));
            var chart=new MainChartForm(manager,SameContext,home,symbol,config.Int("ORB","OpeningRangeMinutes",5),OpenAccountReports,OpenPortfolio,ShowScannerWindow,ReadChartTickerSummary,url=>OpenWeb(url,"MainChart news/fundamentals"),slot,chartFavourites,OpenAdditionalMainChart);
            if(slot==1)mainChart=chart;else secondChart=chart;
            chart.Activated+=(_,_)=>activeChart=chart;
            chart.FormClosed+=(_,_)=>{
                if(ReferenceEquals(mainChart,chart))mainChart=null;
                if(ReferenceEquals(secondChart,chart))secondChart=null;
                if(ReferenceEquals(activeChart,chart))activeChart=OpenCharts.FirstOrDefault();
                log.Write("INFO",$"MainChart {slot} closed");
                // MainForm owns the message loop. Keep it alive only while a workspace is open.
                // Defer the test so a chart being replaced can finish opening first.
                if(ShouldExitAfterChartClose(Visible,applicationExitRequested,OpenCharts.Length)&&!IsDisposed&&!Disposing)
                    BeginInvoke((Action)(()=>{if(!IsDisposed&&!Disposing&&ShouldExitAfterChartClose(Visible,applicationExitRequested,OpenCharts.Length))ExitApplication();}));
            };
            var full=Screen.FromControl(this).WorkingArea;
            var bounds=!Visible||WindowState==FormWindowState.Minimized?full:SplitDesktop(full).Chart;
            if(OpenCharts.Length==2){
                var split=SplitChartArea(bounds);
                foreach(var item in OpenCharts)PlaceDesktopWindow(item,item.ChartSlot==1?split.First:split.Second);
                bounds=slot==1?split.First:split.Second;
            }else PlaceDesktopWindow(chart,bounds);
            var initialBounds=bounds;chart.Load+=(_,_)=>PlaceDesktopWindow(chart,initialBounds);
            activeChart=chart;chart.Show();log.Write("INFO",$"MainChart {slot} opened");
        }catch(Exception ex){log.Write("WARN","MainChart: "+ex.GetBaseException().Message);MessageBox.Show(this,ex.GetBaseException().Message,"MainChart");}
    }
    void OpenAccountReports()=>OpenReportsView(false);
    void OpenPortfolio()=>OpenReportsView(true);
    void OpenReportsView(bool portfolio)
    {
        if(accountReports is {IsDisposed:false}){accountReports.SetPortfolioView(portfolio);accountReports.Activate();return;}
        if(scanner is not {ApiConnected:true} manager||manager.HistoricalMode){MessageBox.Show(this,"Connect IBKR in current-date mode to view account reports.","Reports");return;}
        bool SameContext()=>ReferenceEquals(scanner,manager)&&!manager.HistoricalMode;
        var window=new AccountReportsForm(manager,SameContext);
        window.SetPortfolioView(portfolio);accountReports=window;window.FormClosed+=(_,_)=>{if(ReferenceEquals(accountReports,window))accountReports=null;};
        window.Show(this);window.Activate();
    }
}
