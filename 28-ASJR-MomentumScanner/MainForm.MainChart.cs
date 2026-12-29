namespace ASJR.Scanner;
internal sealed partial class MainForm
{
    MainChartForm? mainChart;
    AccountReportsForm? accountReports;
    void OpenMainChart(string? symbol=null)
    {
        if(mainChart is {IsDisposed:false} existing){
            if(existing.IsCurrentContext){
                if(!string.IsNullOrWhiteSpace(symbol))existing.LoadSymbol(symbol);
                if(existing.WindowState==FormWindowState.Minimized)existing.WindowState=FormWindowState.Maximized;
                existing.Activate();return;
            }
            existing.Close();
        }
        if(scanner==null)scanner=new(config,home,log,scanHistory,false);
        var manager=scanner;
        bool historical=manager.HistoricalMode;var cutoff=manager.EffectiveTime;
        bool SameContext()=>ReferenceEquals(scanner,manager)&&manager.HistoricalMode==historical&&(!historical||manager.EffectiveTime==cutoff);
        try{
            var chart=new MainChartForm(manager,SameContext,home,symbol,config.Int("ORB","OpeningRangeMinutes",5),OpenAccountReports,OpenPortfolio,()=>{mainChart?.Close();Activate();});
            mainChart=chart;chart.FormClosed+=(_,_)=>{if(ReferenceEquals(mainChart,chart))mainChart=null;};chart.Show(this);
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
