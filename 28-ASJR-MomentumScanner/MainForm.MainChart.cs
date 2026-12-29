namespace ASJR.Scanner;
internal sealed partial class MainForm
{
    MainChartForm? mainChart;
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
    void ShowScannerWindow()
    {
        if(WindowState==FormWindowState.Minimized)WindowState=FormWindowState.Normal;
        Activate();
    }
    void OpenMainChart(string? symbol=null)
    {
        if(mainChart is {IsDisposed:false} existing){
            if(existing.IsCurrentContext){
                if(!string.IsNullOrWhiteSpace(symbol))existing.LoadSymbol(symbol);
                if(existing.WindowState==FormWindowState.Minimized)existing.WindowState=FormWindowState.Normal;
                existing.Activate();return;
            }
            existing.Close();
        }
        if(scanner==null)scanner=new(config,home,log,scanHistory,false);
        var manager=scanner;
        bool historical=manager.HistoricalMode;var cutoff=manager.EffectiveTime;
        bool SameContext()=>ReferenceEquals(scanner,manager)&&manager.HistoricalMode==historical&&(!historical||manager.EffectiveTime==cutoff);
        try{
            var chart=new MainChartForm(manager,SameContext,home,symbol,config.Int("ORB","OpeningRangeMinutes",5),OpenAccountReports,OpenPortfolio,ShowScannerWindow,ReadChartTickerSummary,url=>OpenWeb(url,"MainChart news/fundamentals"));
            var bounds=SplitDesktop(Screen.FromControl(this).WorkingArea).Chart;
            PlaceDesktopWindow(chart,bounds);
            chart.Load+=(_,_)=>PlaceDesktopWindow(chart,bounds);
            mainChart=chart;chart.FormClosed+=(_,_)=>{if(ReferenceEquals(mainChart,chart))mainChart=null;};chart.Show();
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
