using System.Globalization;
namespace ASJR.Scanner;

internal sealed record PortfolioAccount(string Account,string Currency="",double? Balance=null,double? Daily=null,double? Open=null,
    DateTimeOffset? BalanceAt=null,DateTimeOffset? PnlAt=null)
{
    internal static string Money(double? value,string currency,bool signed=false)=>
        value.HasValue?value.Value.ToString(signed?"+#,##0.00;-#,##0.00;0.00":"#,##0.00;-#,##0.00;0.00",CultureInfo.InvariantCulture)+(string.IsNullOrWhiteSpace(currency)?" (base)":" "+currency):"—";
}
internal sealed partial class ScannerManager
{
    int portfolioSummaryId;
    readonly Dictionary<int,string> portfolioPnlIds=new();
    readonly Dictionary<string,PortfolioAccount> portfolioRows=new(StringComparer.Ordinal);
    bool portfolioStarted;
    string[] ManagedAccountIds()=>WorkspaceAccounts.Split(',',StringSplitOptions.RemoveEmptyEntries|StringSplitOptions.TrimEntries).Distinct(StringComparer.Ordinal).ToArray();
    public PortfolioAccount[] PortfolioAccounts=>ManagedAccountIds().Select(a=>portfolioRows.GetValueOrDefault(a)??new(a)).ToArray();

    public void EnsurePortfolioAccounts(){
        if(portfolioStarted||!ApiConnected||HistoricalMode||!ib.Ready)return;
        var accounts=ManagedAccountIds();if(accounts.Length==0)return;
        portfolioStarted=true;portfolioSummaryId=Id();
        try{ib.ReadAccountSummary(portfolioSummaryId);}catch(Exception ex){log.Write("WARN","IBKR account summary: "+ex.GetBaseException().Message);}
        foreach(string account in accounts){
            int id=Id();portfolioPnlIds[id]=account;
            try{ib.ReadAccountPnl(id,account);}catch(Exception ex){log.Write("WARN","IBKR account P&L: "+ex.GetBaseException().Message);}
        }
    }
    public void StopPortfolioAccounts(){
        int id=portfolioSummaryId;portfolioSummaryId=0;portfolioStarted=false;
        if(id>0)try{ib.StopAccountSummary(id);}catch{}
        foreach(int pnl in portfolioPnlIds.Keys)try{ib.StopAccountPnl(pnl);}catch{}
        portfolioPnlIds.Clear();portfolioRows.Clear();
    }
    bool HandlePortfolioEvent(string name,object?[] a){
        if(name=="accountSummary"&&a.Length>=5){
            if(portfolioSummaryId<=0||Convert.ToInt32(a[0])!=portfolioSummaryId)return true;
            string account=Convert.ToString(a[1])??"";
            if(!ManagedAccountIds().Contains(account,StringComparer.Ordinal)||Convert.ToString(a[2])!="NetLiquidation")return true;
            var row=portfolioRows.GetValueOrDefault(account)??new(account);
            portfolioRows[account]=row with{Currency=Convert.ToString(a[4])??"",Balance=BrokerNumber(a[3]),BalanceAt=DateTimeOffset.UtcNow};
            return true;
        }
        if(name=="accountSummaryEnd")return true;
        if(name=="pnl"&&a.Length>=4){
            if(!portfolioPnlIds.TryGetValue(Convert.ToInt32(a[0]),out var account))return true;
            var row=portfolioRows.GetValueOrDefault(account)??new(account);
            portfolioRows[account]=row with{Daily=BrokerNumber(a[1]),Open=BrokerNumber(a[2]),PnlAt=DateTimeOffset.UtcNow};
            return true;
        }
        return false;
    }
    void PortfolioRequestError(int id){
        if(id==portfolioSummaryId&&id>0){
            foreach(var key in portfolioRows.Keys.ToArray())portfolioRows[key]=portfolioRows[key] with{Balance=null,BalanceAt=null};
        }else if(portfolioPnlIds.TryGetValue(id,out var account)&&portfolioRows.TryGetValue(account,out var row)){
            portfolioRows[account]=row with{Daily=null,Open=null,PnlAt=null};
        }
    }
}
