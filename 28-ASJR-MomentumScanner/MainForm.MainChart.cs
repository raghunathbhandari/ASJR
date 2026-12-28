namespace ASJR.Scanner;
internal sealed partial class MainForm
{
    MainChartForm? mainChart;
    AccountReportsForm? accountReports;
    void OpenMainChart(string? symbol=null)
    {
        if(mainChart is {IsDisposed:false}){mainChart.Activate();return;}
        if(scanner is not {ApiConnected:true} manager){MessageBox.Show(this,"Connect IBKR first. You can then type a ticker in MainChart.","MainChart");return;}
        if(symbol==null&&v2Tabs.SelectedTab is { } selected){
            var key=V2.Lists.FirstOrDefault(k=>V2.Name(k)==selected.Text);
            if(key!=null&&v2Grids.TryGetValue(key,out var grid)&&grid.CurrentRow?.Tag is V2Item item)symbol=item.Item.Detail.Data.Symbol;
        }
        bool historical=manager.HistoricalMode;var cutoff=manager.EffectiveTime;
        bool SameContext()=>ReferenceEquals(scanner,manager)&&manager.HistoricalMode==historical&&(!historical||manager.EffectiveTime==cutoff);
        try{
            var chart=new MainChartForm(manager,SameContext,home,symbol,config.Int("ORB","OpeningRangeMinutes",5),OpenAccountReports);
            mainChart=chart;chart.FormClosed+=(_,_)=>{if(ReferenceEquals(mainChart,chart))mainChart=null;};chart.Show(this);
        }catch(Exception ex){log.Write("WARN","MainChart: "+ex.GetBaseException().Message);MessageBox.Show(this,ex.GetBaseException().Message,"MainChart");}
    }
    void OpenAccountReports()
    {
        if(accountReports is {IsDisposed:false}){accountReports.Activate();return;}
        if(scanner is not {ApiConnected:true} manager||manager.HistoricalMode){MessageBox.Show(this,"Connect IBKR in current-date mode to view account reports.","Reports");return;}
        bool SameContext()=>ReferenceEquals(scanner,manager)&&!manager.HistoricalMode;
        var window=new AccountReportsForm(manager,SameContext);
        accountReports=window;window.FormClosed+=(_,_)=>{if(ReferenceEquals(accountReports,window))accountReports=null;};
        window.Show(this);window.Activate();
    }
}
