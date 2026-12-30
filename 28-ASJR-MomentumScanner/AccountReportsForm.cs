using System.Globalization;
namespace ASJR.Scanner;

// Account reporting is an independent, menu-opened window. The chart never
// reserves space for it or starts account requests just by opening a ticker.
internal sealed class AccountReportsForm : Form
{
    readonly ScannerManager manager;
    readonly Func<bool> contextCurrent;
    readonly Label reportStatus=new(){AutoSize=true,Padding=new Padding(6,5,0,0)};
    readonly Label orderActionStatus=new(){Dock=DockStyle.Bottom,Height=28,AutoEllipsis=true,Padding=new Padding(6,5,0,0)};
    readonly DataGridView positions=Grid("Account","Ticker","Currency","Quantity","Entry / Cost","Basis","Current price","Gain / Loss","Gain / Loss %");
    readonly DataGridView working=Grid("Account","Ticker","Order ID","Client","Side","Type","Quantity","Limit","Stop","Status","P&L at exit","P&L %","Basis");
    readonly DataGridView executions=Grid("Account","Ticker","Execution ID","Side","Qty","Fill","Currency","Broker time (raw)","Received UK","Commission","Reported realised","Fee currency");
    readonly DataGridView history=Grid("Account","Ticker","Execution ID","Broker time (raw)","Reported realised","Commission","Currency");
    readonly DataGridView summary=Grid("Received UK date","Account","Currency","Execution rows","Rows with realised","Reported realised sum","Known fees","Missing fees");
    readonly TabControl reportTabs=new(){Dock=DockStyle.Fill};
    TabPage[] allTabs=[];
    readonly FlowLayoutPanel accountCards=new(){Dock=DockStyle.Top,Height=192,AutoScroll=true,WrapContents=false,Padding=new Padding(10,8,10,8),Visible=false};
    bool portfolioView,followClose;
    string cardSignature="";
    readonly Dictionary<string,(Label Balance,Label Daily,Label Open,Label Status,Label Times)> cardLabels=new();
    readonly DateTimePicker from=new(){Format=DateTimePickerFormat.Short,Width=132,ShowCheckBox=true,Checked=false};
    readonly DateTimePicker to=new(){Format=DateTimePickerFormat.Short,Width=132,ShowCheckBox=true,Checked=false};
    readonly System.Windows.Forms.Timer timer=new(){Interval=500};
    int reportRevision=-1;
    bool stopped;
    public AccountReportsForm(ScannerManager manager,Func<bool> contextCurrent)
    {
        this.manager=manager;this.contextCurrent=contextCurrent;
        AppBrand.Apply(this);
        Text="ASJR Trading | Account Reports";Width=1330;Height=650;MinimumSize=new Size(820,400);
        StartPosition=FormStartPosition.CenterParent;Font=new Font("Segoe UI",9);
        BuildReports();ScannerTheme.Get("Dark").Apply(this);
        Shown+=(_,_)=>{if(!manager.HistoricalMode)manager.RequestWorkspaceReports();Tick();timer.Start();};
        timer.Tick+=(_,_)=>Tick();
        FormClosed+=(_,_)=>{timer.Stop();timer.Dispose();manager.StopOrderBookMarks();manager.StopPortfolioAccounts();if(!stopped)manager.StopWorkspaceReports();};
    }
    void Tick()
    {
        if(stopped||!contextCurrent()||manager.HistoricalMode){
            if(!stopped){stopped=true;manager.StopOrderBookMarks();manager.StopPortfolioAccounts();accountCards.Controls.Clear();manager.StopWorkspaceReports();positions.Rows.Clear();working.Rows.Clear();executions.Rows.Clear();history.Rows.Clear();summary.Rows.Clear();}
            reportStatus.Text="Connection / date changed — reopen Reports in live mode.";return;
        }
        reportStatus.Text=manager.WorkspaceReportStatus;
        if(portfolioView){manager.EnsurePortfolioAccounts();RenderAccountCards();}
        if(manager.WorkspaceReportRevision!=reportRevision){reportRevision=manager.WorkspaceReportRevision;RenderReports();}
        manager.RefreshChartBrokerOrders();manager.EnsureOrderBookMarks();
        UpdatePositionMarks();UpdateWorkingActions();
        if(followClose){orderActionStatus.Text=manager.PaperOrderMessage;followClose=manager.BookCloseInProgress;}
    }
    static ThemeButton Button(string label,Action action){var b=new ThemeButton{Text=label,AutoSize=true,Height=29};b.Click+=(_,_)=>action();return b;}
    static DataGridView Grid(params string[] columns){
        var g=new DataGridView{Dock=DockStyle.Fill,ReadOnly=true,AllowUserToAddRows=false,AllowUserToDeleteRows=false,RowHeadersVisible=false,SelectionMode=DataGridViewSelectionMode.FullRowSelect,AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.DisplayedCells};
        foreach(string c in columns)g.Columns.Add(c,c);
        return g;
    }
    static string Fmt(double? n)=>n.HasValue?n.Value.ToString("0.##",CultureInfo.InvariantCulture):"";
    static string Signed(double? n)=>n.HasValue?n.Value.ToString("+0.00;-0.00;0.00",CultureInfo.InvariantCulture):"—";
    static void PnlCell(DataGridViewCell cell,double? value,string suffix=""){
        cell.Value=value.HasValue?Signed(value)+suffix:"—";
        var theme=ScannerTheme.Get("Dark");cell.Style.ForeColor=value is >0?theme.Positive:value is <0?theme.Negative:theme.Text;
    }
    void UpdatePositionMarks(){
        foreach(DataGridViewRow row in positions.Rows){
            if(row.Tag is not WorkspacePosition p)continue;
            var valuation=manager.BookPositionValuation(p.ConId);double? mark=valuation?.Price;
            var basis=manager.BookPositionBasis(p);
            var pnl=mark.HasValue?ScannerManager.BookPnl(basis.Price,mark.Value,p.Quantity):null;
            row.Cells[4].Value=Fmt(basis.Price);row.Cells[5].Value=basis.Source;
            row.Cells[6].Value=Fmt(mark)+(valuation?.Source is "LAST" or "CLOSE"?" ("+valuation.Source+")":"");
            string markTip=valuation==null?"No observed price available":$"{valuation.Source} · {CachedChartMath.UKTime(valuation.At):dd MMM yyyy HH:mm:ss} UK";
            row.Cells[6].ToolTipText=row.Cells[7].ToolTipText=row.Cells[8].ToolTipText=markTip;
            PnlCell(row.Cells[7],pnl?.Amount);PnlCell(row.Cells[8],pnl?.Percent,"%");
            row.Cells[9].Value="Close";
        }
    }
    void UpdateWorkingActions(){
        foreach(DataGridViewRow row in working.Rows){
            if(row.Tag is not WorkspaceOrder o)continue;
            var pnl=manager.BookExitPnl(o);
            PnlCell(row.Cells[10],pnl?.Amount);PnlCell(row.Cells[11],pnl?.Percent,"%");
            row.Cells[12].Value=pnl?.Source??"—";
            row.Cells[13].Value=manager.BookCanCancel(o)?"Cancel":"—";
        }
    }
    void BuildReports(){
        var toolbar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=36,WrapContents=false};
        positions.Columns.Add(new DataGridViewButtonColumn{Name="ClosePosition",HeaderText="Action",UseColumnTextForButtonValue=false,FlatStyle=FlatStyle.Flat});
        positions.CellContentClick+=(_,e)=>{if(stopped||portfolioView||!contextCurrent()||e.RowIndex<0||e.ColumnIndex!=positions.Columns["ClosePosition"].Index||positions.Rows[e.RowIndex].Tag is not WorkspacePosition position)return;
            bool wasClosing=manager.BookCloseInProgress;orderActionStatus.Text=manager.BookClose(position);followClose=!wasClosing&&manager.BookCloseInProgress;};
        working.Columns.Add(new DataGridViewButtonColumn{Name="CancelOrder",HeaderText="Action",UseColumnTextForButtonValue=false,FlatStyle=FlatStyle.Flat});
        working.CellContentClick+=(_,e)=>{if(stopped||!contextCurrent()||e.RowIndex<0||e.ColumnIndex!=working.Columns["CancelOrder"].Index||working.Rows[e.RowIndex].Tag is not WorkspaceOrder order||!manager.BookCanCancel(order))return;orderActionStatus.Text=manager.BookCancel(order);UpdateWorkingActions();};
        toolbar.Controls.AddRange([Button("Refresh",()=>{if(!stopped&&contextCurrent()&&!manager.HistoricalMode){manager.RequestWorkspaceReports();if(portfolioView){manager.StopPortfolioAccounts();manager.EnsurePortfolioAccounts();}}}),
            new Label{Text="Received UK from",AutoSize=true,Padding=new Padding(2,5,0,0)},from,new Label{Text="to",AutoSize=true,Padding=new Padding(2,5,0,0)},to,Button("Export CSV",Export),reportStatus]);
        foreach(var (name,grid) in new[]{("Positions",positions),("Order Book",working),("Executions",executions),("Trade History (broker P&L)",history),("Daily Summary (observed fills)",summary)}){
            var tab=new TabPage(name);tab.Controls.Add(grid);reportTabs.TabPages.Add(tab);
        }
        allTabs=reportTabs.TabPages.Cast<TabPage>().ToArray();
        Controls.Add(reportTabs);Controls.Add(orderActionStatus);Controls.Add(accountCards);Controls.Add(toolbar);
        from.ValueChanged+=(_,_)=>RenderReports();to.ValueChanged+=(_,_)=>RenderReports();
    }
    public void SetPortfolioView(bool portfolio){
        if(allTabs.Length==0)return;
        portfolioView=portfolio;accountCards.Visible=portfolio;orderActionStatus.Visible=!portfolio;positions.Columns["ClosePosition"].Visible=!portfolio;
        if(portfolio){manager.EnsurePortfolioAccounts();RenderAccountCards();}else{manager.StopPortfolioAccounts();cardSignature="";}
        reportTabs.SuspendLayout();
        try{
            reportTabs.TabPages.Clear();
            reportTabs.TabPages.AddRange(portfolio ? new[]{allTabs[0]} : allTabs);
            allTabs[0].Text=portfolio?"Portfolio — IBKR positions":"Positions";
            Text=portfolio?"ASJR Trading | Portfolio (read-only)":"ASJR Trading | Account Reports";
            from.Visible=to.Visible=!portfolio;
            foreach(var label in Controls.OfType<FlowLayoutPanel>().SelectMany(x=>x.Controls.OfType<Label>()).Where(x=>x!=reportStatus))label.Visible=!portfolio;
            reportTabs.SelectedIndex=0;
        }finally{reportTabs.ResumeLayout();}
    }
    void RenderAccountCards(){
        var accounts=manager.PortfolioAccounts;
        string signature=manager.WorkspaceEnvironment+"|"+string.Join("|",accounts.Select(a=>a.Account));
        var theme=ScannerTheme.Get("Dark");
        if(signature!=cardSignature){
            cardSignature=signature;accountCards.SuspendLayout();
            try{
                foreach(Control child in accountCards.Controls.Cast<Control>().ToArray())child.Dispose();
                accountCards.Controls.Clear();cardLabels.Clear();
                if(accounts.Length==0)accountCards.Controls.Add(new Label{AutoSize=true,Text="Waiting for IBKR account identification…",ForeColor=theme.Text});
                foreach(var account in accounts){
                    var border=new Panel{Width=330,Height=166,Margin=new Padding(0,0,12,0),Padding=new Padding(13),BorderStyle=BorderStyle.FixedSingle,BackColor=theme.Surface};
                    var title=new Label{Text="IBKR  •  "+manager.WorkspaceEnvironment+"  |  "+account.Account,Font=new Font(Font,FontStyle.Bold),Dock=DockStyle.Top,Height=26,ForeColor=theme.Accent};
                    var table=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=4,BackColor=theme.Surface};
                    table.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));table.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));
                    for(int i=0;i<4;i++)table.RowStyles.Add(new RowStyle(SizeType.Percent,25));
                    Label Row(int i,string label){
                        table.Controls.Add(new Label{Text=label,Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleLeft,ForeColor=theme.Text},0,i);
                        var val=new Label{Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleRight,ForeColor=theme.Text,Font=new Font(Font,FontStyle.Bold)};
                        table.Controls.Add(val,1,i);return val;
                    }
                    var balance=Row(0,"Balance (net liq.)");var daily=Row(1,"Daily P&L");var open=Row(2,"Open P&L");var status=Row(3,"Status");
                    var times=new Label{Dock=DockStyle.Bottom,Height=20,ForeColor=theme.Accent,Font=new Font(Font.FontFamily,8)};
                    border.Controls.Add(table);border.Controls.Add(times);border.Controls.Add(title);accountCards.Controls.Add(border);
                    cardLabels[account.Account]=(balance,daily,open,status,times);
                }
            }finally{accountCards.ResumeLayout();}
        }
        Color PnlColor(double? v)=>v is >0?theme.Positive:v is <0?theme.Negative:theme.Text;
        string At(DateTimeOffset? at)=>at.HasValue?CachedChartMath.UKTime(at.Value).ToString("HH:mm:ss"):"—";
        foreach(var account in accounts){
            if(!cardLabels.TryGetValue(account.Account,out var labels))continue;
            labels.Balance.Text=PortfolioAccount.Money(account.Balance,account.Currency);
            labels.Daily.Text=PortfolioAccount.Money(account.Daily,account.Currency,true);labels.Daily.ForeColor=PnlColor(account.Daily);
            labels.Open.Text=PortfolioAccount.Money(account.Open,account.Currency,true);labels.Open.ForeColor=PnlColor(account.Open);
            labels.Status.Text=manager.ApiConnected?"Connected · read-only":"Disconnected";labels.Status.ForeColor=manager.ApiConnected?theme.Positive:theme.Warning;
            labels.Times.Text="Balance "+At(account.BalanceAt)+"  |  P&L "+At(account.PnlAt)+" UK";
        }
    }
    void RenderReports(){
        if(stopped||!contextCurrent()||manager.HistoricalMode)return;
        positions.Rows.Clear();working.Rows.Clear();executions.Rows.Clear();history.Rows.Clear();summary.Rows.Clear();
        foreach(var p in manager.BookPositions){
            int idx=positions.Rows.Add(p.Account,p.Symbol,p.Currency,p.Quantity,"","","","","","Close");positions.Rows[idx].Tag=p;
        }
        foreach(var o in manager.BookOrders){
            int idx=working.Rows.Add(o.Account,o.Symbol,o.Id,o.ClientId,o.Action,o.Type,o.Quantity,Fmt(o.Limit),Fmt(o.Stop),o.Status,"","","","");
            working.Rows[idx].Tag=o;
        }
        UpdatePositionMarks();UpdateWorkingActions();
        var rows=manager.WorkspaceExecutions.Where(x=>{var day=CachedChartMath.UKTime(x.Received).Date;return (!from.Checked||day>=from.Value.Date)&&(!to.Checked||day<=to.Value.Date);}).ToArray();
        foreach(var x in rows){
            executions.Rows.Add(x.Account,x.Symbol,x.ExecId,x.Side,x.Quantity,x.Price,x.Currency,x.BrokerTime,CachedChartMath.UKTime(x.Received).ToString("dd MMM yyyy HH:mm:ss"),Fmt(x.Commission),Fmt(x.Realized),x.CommissionCurrency);
            if(x.Realized.HasValue)history.Rows.Add(x.Account,x.Symbol,x.ExecId,x.BrokerTime,Fmt(x.Realized),Fmt(x.Commission),x.CommissionCurrency);
        }
        foreach(var g in rows.GroupBy(x=>(Day:CachedChartMath.UKTime(x.Received).Date,x.Account,x.CommissionCurrency)).OrderByDescending(g=>g.Key.Day))summary.Rows.Add(g.Key.Day.ToString("yyyy-MM-dd"),g.Key.Account,g.Key.CommissionCurrency??"Unknown",g.Count(),g.Count(x=>x.Realized.HasValue),g.Any(x=>x.Realized.HasValue)?Fmt(g.Sum(x=>x.Realized??0)):"",g.Any(x=>x.Commission.HasValue)?Fmt(g.Sum(x=>x.Commission??0)):"",g.Count(x=>!x.Commission.HasValue));
    }
    void Export(){
        if(reportTabs.SelectedTab?.Controls.OfType<DataGridView>().FirstOrDefault() is not { } grid)return;
        using var dlg=new SaveFileDialog{Filter="CSV (*.csv)|*.csv",FileName="ASJR-"+reportTabs.SelectedTab.Text.Replace(" ","-")+".csv"};
        if(dlg.ShowDialog(this)!=DialogResult.OK)return;
        try{var lines=new List<string>{string.Join(",",grid.Columns.Cast<DataGridViewColumn>().Select(c=>WorkspaceCsv.Cell(c.HeaderText)))};
            foreach(DataGridViewRow row in grid.Rows)lines.Add(string.Join(",",row.Cells.Cast<DataGridViewCell>().Select(c=>WorkspaceCsv.Cell(c.Value))));
            File.WriteAllLines(dlg.FileName,lines);
        }catch(Exception ex){MessageBox.Show(this,ex.Message,"CSV export failed");}
    }
}
