using System.Globalization;
namespace ASJR.Scanner;

internal sealed class MainChartForm : Form
{
    readonly ScannerManager manager;
    readonly Func<bool> contextCurrent;
    readonly string settingsPath;
    readonly bool historical;
    readonly DateTimeOffset cutoff;
    readonly int openingMinutes;
    readonly ComboBox tickers=new(){DropDownStyle=ComboBoxStyle.DropDown,Width=130};
    readonly Label connection=new(){AutoSize=true,Padding=new Padding(7,7,0,0)};
    readonly Label reportStatus=new(){AutoSize=true,Padding=new Padding(6,5,0,0)};
    readonly Label ladderStatus=new(){Dock=DockStyle.Top,Height=56};
    readonly Label risk=new(){AutoSize=true,MaximumSize=new Size(239,0)};
    readonly Label notice=new(){AutoSize=true,MaximumSize=new Size(239,0)};
    readonly NumericUpDown quantity=new(){Minimum=1,Maximum=100000,Value=1,Width=120};
    readonly NumericUpDown slPercent=new(){DecimalPlaces=2,Minimum=.01m,Maximum=99m,Value=1,Width=120};
    readonly NumericUpDown tpPercent=new(){DecimalPlaces=2,Minimum=.01m,Maximum=99m,Value=1,Width=120};
    readonly TextBox entry=new(){Width=120},stop=new(){Width=120},target=new(){Width=120};
    readonly ThemeButton buyButton=new(){Text="BUY",Width=109},sellButton=new(){Text="SELL",Width=109};
    readonly ThemeButton limitButton=new(){Text="LIMIT",Width=109},marketButton=new(){Text="MARKET",Width=109};
    readonly ThemeButton okButton=new(){Text="OK",Width=109},cancelButton=new(){Text="Cancel",Width=109};
    readonly Panel chartArea=new(){Dock=DockStyle.Fill};
    readonly Panel trading=new(){Dock=DockStyle.Right,Width=260};
    readonly Panel ladder=new(){Dock=DockStyle.Right,Width=175};
    readonly Panel reports=new(){Dock=DockStyle.Bottom,Height=240};
    readonly DataGridView dom=Grid("Bid","Price","Ask");
    readonly DataGridView positions=Grid("Account","Ticker","Currency","Quantity","Avg entry","L1 mark","Unrealised estimate");
    readonly DataGridView working=Grid("Account","Ticker","Order ID","Client","Side","Type","Quantity","Limit","Stop","Status");
    readonly DataGridView executions=Grid("Account","Ticker","Execution ID","Side","Qty","Fill","Currency","Broker time (raw)","Received UK","Commission","Reported realised","Fee currency");
    readonly DataGridView history=Grid("Account","Ticker","Execution ID","Broker time (raw)","Reported realised","Commission","Currency");
    readonly DataGridView summary=Grid("Received UK date","Account","Currency","Execution rows","Rows with realised","Reported realised sum","Known fees","Missing fees");
    readonly TabControl reportTabs=new(){Dock=DockStyle.Fill};
    readonly DateTimePicker from=new(){Format=DateTimePickerFormat.Short,Width=105,ShowCheckBox=true,Checked=false};
    readonly DateTimePicker to=new(){Format=DateTimePickerFormat.Short,Width=105,ShowCheckBox=true,Checked=false};
    readonly System.Windows.Forms.Timer timer=new(){Interval=500};
    WorkspaceContract? selected;
    CachedCandleChartForm[] charts=[];
    ChartOrderDraft? draft;
    bool? direction;
    bool updating,closed,started,subscribed,contextLost;
    int reportRevision=-1,lookupRevision=-1,historyRevision=-1;
    bool chartHasCandles;
    string? pendingTicker;
    DateTimeOffset nextCache=DateTimeOffset.MinValue;
    DateTimeOffset? lastMinute;int lastCount=-1,lastDailyCount=-1;
    double lastClose,lastVolume;
    string domSignature="";
    public MainChartForm(ScannerManager manager,Func<bool> contextCurrent,string home,string? initialSymbol,int openingMinutes)
    {
        this.manager=manager;this.contextCurrent=contextCurrent;this.openingMinutes=openingMinutes;
        historical=manager.HistoricalMode;cutoff=manager.EffectiveTime;settingsPath=Path.Combine(home,"MainChart.preferences.json");
        Text="ASJR Trading | MainChart";WindowState=FormWindowState.Maximized;MinimumSize=new Size(1150,710);
        Width=1600;Height=920;Font=new Font("Segoe UI",9);StartPosition=FormStartPosition.CenterParent;
        LoadPreferences();
        var toolbar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=40,WrapContents=false,Padding=new Padding(4)};
        toolbar.Controls.AddRange([new Label{Text="ASJR MainChart",AutoSize=true,Padding=new Padding(0,7,4,0)},tickers,
            Button("Load ticker",LoadTypedTicker),Button("Refresh tickers",()=>ReloadSymbols(tickers.Text)),Button("Refresh candles",()=>{RefreshCharts(true);manager.RefreshWorkspaceHistory();}),
            Button("Show / Hide Trade",()=>trading.Visible=!trading.Visible),
            Button("Show / Hide DOM",()=>ladder.Visible=!ladder.Visible),
            Button("Show / Hide Reports",()=>reports.Visible=!reports.Visible),connection]);
        Controls.Add(chartArea);Controls.Add(ladder);Controls.Add(trading);Controls.Add(reports);Controls.Add(toolbar);
        BuildTrading();BuildLadder();BuildReports();
        ScannerTheme.Get("Dark").Apply(this);buyButton.ForeColor=Color.MediumSeaGreen;sellButton.ForeColor=Color.LightCoral;
        okButton.Enabled=false;okButton.Text="OK (preview)";
        notice.Text="Select direction and order type. Preview only — broker transmission disabled in this build.";
        ReloadSymbols(initialSymbol);
        chartArea.Controls.Add(new Label{Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleCenter,ForeColor=Color.Silver,Text="Type a US stock or ETF ticker above, then press Enter or Load ticker."});
        tickers.SelectionChangeCommitted+=(_,_)=>{if(!updating&&started)LoadTypedTicker();};
        tickers.KeyDown+=(_,e)=>{if(e.KeyCode==Keys.Enter){LoadTypedTicker();e.Handled=true;e.SuppressKeyPress=true;}};
        Shown+=(_,_)=>{started=true;if(!string.IsNullOrWhiteSpace(initialSymbol))LoadTypedTicker();if(!historical)manager.RequestWorkspaceReports();timer.Start();};
        timer.Tick+=(_,_)=>RefreshWorkspace();
        FormClosed+=(_,_)=>{closed=true;timer.Stop();timer.Dispose();manager.StopWorkspaceQuote();manager.CancelWorkspaceLookup();manager.StopWorkspaceHistory();manager.StopWorkspaceReports();SavePreferences();};
    }
    static ThemeButton Button(string label,Action action){var b=new ThemeButton{Text=label,AutoSize=true,Height=29};b.Click+=(_,_)=>action();return b;}
    static DataGridView Grid(params string[] columns){
        var g=new DataGridView{Dock=DockStyle.Fill,ReadOnly=true,AllowUserToAddRows=false,AllowUserToDeleteRows=false,RowHeadersVisible=false,SelectionMode=DataGridViewSelectionMode.FullRowSelect,AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.DisplayedCells};
        foreach(string c in columns)g.Columns.Add(c,c);
        return g;
    }
    void BuildTrading()
    {
        var panel=new FlowLayoutPanel{Dock=DockStyle.Fill,FlowDirection=FlowDirection.TopDown,WrapContents=false,AutoScroll=true,Padding=new Padding(7)};
        trading.Controls.Add(panel);
        void Heading(string title)=>panel.Controls.Add(new Label{Text=title,AutoSize=true,Font=new Font(Font,FontStyle.Bold),Padding=new Padding(0,8,0,2)});
        void Pair(Control a,Control b){var row=new FlowLayoutPanel{Width=232,Height=37,WrapContents=false,Margin=Padding.Empty};a.Height=b.Height=29;row.Controls.AddRange([a,b]);panel.Controls.Add(row);}
        void Field(string name,Control value){var row=new FlowLayoutPanel{Width=232,Height=32,WrapContents=false,Margin=Padding.Empty};row.Controls.Add(new Label{Text=name,Width=92,Padding=new Padding(0,6,0,0)});row.Controls.Add(value);panel.Controls.Add(row);}
        Heading("Order");Heading("Direction");Pair(buyButton,sellButton);Heading("Order type & quantity");Field("Qty",quantity);Pair(limitButton,marketButton);
        Heading("Default percentages");Field("SL %",slPercent);Field("TP %",tpPercent);Heading("Visual order");
        Field("Entry",entry);Field("SL",stop);Field("TP",target);panel.Controls.Add(risk);
        Heading("Confirmation");Pair(okButton,cancelButton);panel.Controls.Add(notice);
        buyButton.Click+=(_,_)=>SetDirection(true);sellButton.Click+=(_,_)=>SetDirection(false);
        limitButton.Click+=(_,_)=>CreateDraft(false);marketButton.Click+=(_,_)=>CreateDraft(true);
        quantity.ValueChanged+=(_,_)=>{if(draft!=null){draft=draft with{Quantity=(int)quantity.Value};DisplayDraft();}};
        slPercent.ValueChanged+=(_,_)=>ResetPercent();tpPercent.ValueChanged+=(_,_)=>ResetPercent();
        entry.Validated+=(_,_)=>ReadDraftInputs();stop.Validated+=(_,_)=>ReadDraftInputs();target.Validated+=(_,_)=>ReadDraftInputs();
        foreach(var box in new[]{entry,stop,target})box.KeyDown+=(_,e)=>{if(e.KeyCode==Keys.Enter){ReadDraftInputs();e.SuppressKeyPress=true;}};
        cancelButton.Click+=(_,_)=>ClearDraft();
        okButton.Click+=(_,_)=>{
            ReadDraftInputs();
            if(draft?.Valid==true)notice.Text="Preview verified locally. No order has been submitted to IBKR. Broker execution is not enabled in this build.";
        };
    }
    void SetDirection(bool buy){ClearDraft();direction=buy;buyButton.BackColor=buy?Color.DarkGreen:Color.FromArgb(48,52,58);sellButton.BackColor=buy?Color.FromArgb(48,52,58):Color.Maroon;notice.Text="Select LIMIT or MARKET to create preview lines.";}
    void CreateDraft(bool market)
    {
        if(selected==null||!direction.HasValue){notice.Text="Select ticker and BUY or SELL first.";return;}
        var q=manager.ChartQuote;bool live=!historical&&subscribed&&q.Fresh(DateTimeOffset.UtcNow);
        double price=live?(direction.Value?q.Ask!.Value:q.Bid!.Value):manager.ReadWorkspaceChart(selected,historical?cutoff:DateTimeOffset.UtcNow).Minute.LastOrDefault()?.Close??0;
        if(price<=0||!double.IsFinite(price)){notice.Text="No price available for preview.";return;}
        draft=ChartOrderDraft.Create(direction.Value,market,(int)quantity.Value,price,(double)slPercent.Value,(double)tpPercent.Value);
        notice.Text=live?"Live L1 reference. Drag or edit lines; OK validates preview only.":"Cached price reference only. No live trade transmission.";
        DisplayDraft();
    }
    void ResetPercent(){if(draft!=null){draft=ChartOrderDraft.Create(draft.Buy,draft.Market,draft.Quantity,draft.Entry,(double)slPercent.Value,(double)tpPercent.Value);DisplayDraft();}}
    void ClearDraft(){
        draft=null;entry.Clear();stop.Clear();target.Clear();risk.Text="Risk —\nReward —\nR:R —";okButton.Enabled=false;
        foreach(var chart in charts)chart.SetTradeLines([]);
        notice.Text="No pending preview; no broker orders changed.";
    }
    void DisplayDraft(){
        if(draft==null)return;updating=true;
        try{
            entry.Text=draft.Entry.ToString("0.00",CultureInfo.InvariantCulture);stop.Text=draft.Stop.ToString("0.00",CultureInfo.InvariantCulture);target.Text=draft.Target.ToString("0.00",CultureInfo.InvariantCulture);
            entry.ReadOnly=draft.Market;
            risk.Text=$"Risk  ${draft.Risk:N2}\nReward  ${draft.Reward:N2}\nR:R  {(draft.Risk>0?$"1:{draft.Reward/draft.Risk:0.00}":"—")}"+(draft.Valid?"":"\nInvalid bracket direction / prices");
            okButton.Enabled=draft.Valid;
            for(int i=0;i<charts.Length;i++)charts[i].SetTradeLines(draft.Lines(i==2));
        }finally{updating=false;}
    }
    void ReadDraftInputs(){
        if(updating||draft==null)return;
        double? Val(TextBox b)=>double.TryParse(b.Text,NumberStyles.Float,CultureInfo.InvariantCulture,out var v)&&double.IsFinite(v)&&v>0?v:null;
        if(Val(entry) is not { } e||Val(stop) is not { } s||Val(target) is not { } t){notice.Text="Enter valid positive prices.";okButton.Enabled=false;return;}
        draft=draft.Move("Entry",e).Move("SL",s).Move("TP",t);DisplayDraft();
    }
    void LoadPreferences(){
        try{if(File.Exists(settingsPath)){
            var vals=System.Text.Json.JsonSerializer.Deserialize<decimal[]>(File.ReadAllText(settingsPath));
            if(vals?.Length==2){slPercent.Value=Math.Clamp(vals[0],slPercent.Minimum,slPercent.Maximum);tpPercent.Value=Math.Clamp(vals[1],tpPercent.Minimum,tpPercent.Maximum);}
        }}catch{}
    }
    void SavePreferences(){try{File.WriteAllText(settingsPath+".tmp",System.Text.Json.JsonSerializer.Serialize(new[]{slPercent.Value,tpPercent.Value}));File.Move(settingsPath+".tmp",settingsPath,true);}catch{}}
    void ReloadSymbols(string? symbol)
    {
        var items=manager.WorkspaceContracts();
        if(selected!=null&&!items.Any(x=>x.ConId==selected.ConId))items=items.Append(selected).OrderBy(x=>x.Symbol).ToArray();
        updating=true;try{
            tickers.Items.Clear();tickers.Items.AddRange(items.Cast<object>().ToArray());
            int idx=Array.FindIndex(items,x=>string.Equals(x.Symbol,symbol,StringComparison.OrdinalIgnoreCase));
            if(idx>=0)tickers.SelectedIndex=idx;else tickers.Text=symbol??"";
        }finally{updating=false;}
    }
    void LoadTypedTicker()
    {
        if(!contextCurrent()){connection.Text="Scanner context changed — reopen MainChart";return;}
        string? symbol=ScannerManager.NormalizeWorkspaceSymbol(tickers.Text);
        if(symbol==null){connection.Text="Enter a US stock or ETF ticker, e.g. ANT";return;}
        // Only the user's explicit Enter/Load or dropdown selection changes ticker.
        if(draft!=null&&selected?.Symbol!=symbol&&MessageBox.Show(this,"Discard the local order preview and change ticker?","MainChart",MessageBoxButtons.YesNo)!=DialogResult.Yes){
            ReloadSymbols(selected?.Symbol);return;
        }
        if(selected?.Symbol==symbol&&charts.Length==3){pendingTicker=null;manager.CancelWorkspaceLookup();manager.RefreshWorkspaceHistory();return;}
        pendingTicker=symbol;manager.CancelWorkspaceLookup();
        var known=manager.WorkspaceContracts().SingleOrDefault(x=>string.Equals(x.Symbol,symbol,StringComparison.OrdinalIgnoreCase));
        if(known!=null){pendingTicker=null;ChangeTicker(known);return;}
        connection.Text="Resolving "+symbol+" through IBKR";
        manager.ResolveWorkspaceSymbol(symbol);
    }
    void ChangeTicker(WorkspaceContract next)
    {
        if(!contextCurrent())return;
        if(selected?.ConId==next.ConId&&charts.Length==3)return;
        ClearDraft();direction=null;manager.StopWorkspaceQuote();manager.StopWorkspaceHistory();subscribed=false;selected=next;ReloadSymbols(next.Symbol);
        foreach(var chart in charts)chart.Dispose();foreach(Control control in chartArea.Controls.Cast<Control>().ToArray())control.Dispose();
        var data=manager.ReadWorkspaceChart(next,historical?cutoff:DateTimeOffset.UtcNow);
        CachedChartSnapshot? Reload()=>contextCurrent()?manager.ReadWorkspaceChart(next,historical?cutoff:DateTimeOffset.UtcNow):null;
        var layout=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=1};
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,27));layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,73));
        var small=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=2};small.RowStyles.Add(new RowStyle(SizeType.Percent,50));small.RowStyles.Add(new RowStyle(SizeType.Percent,50));
        charts=new[]{60,15,1}.Select(n=>new CachedCandleChartForm(next.Symbol,n==1?"Main":"Context",data,Reload,openingMinutes,null,n,true){TopLevel=false,FormBorderStyle=FormBorderStyle.None,Dock=DockStyle.Fill}).ToArray();
        small.Controls.Add(charts[0],0,0);small.Controls.Add(charts[1],0,1);layout.Controls.Add(small,0,0);layout.Controls.Add(charts[2],1,0);chartArea.Controls.Add(layout);
        foreach(var chart in charts)chart.Show();
        charts[2].TradeDragged+=(name,price)=>{if(draft!=null){draft=draft.Move(name,price);DisplayDraft();}};
        lastCount=-1;nextCache=DateTimeOffset.UtcNow.AddSeconds(2);Text="ASJR Trading | MainChart | "+next.Symbol;
        chartHasCandles=data.Minute.Length>0;
        manager.BeginWorkspaceHistory(next,historical?cutoff:DateTimeOffset.UtcNow,historical);
        // Cold chart: wait until actual completed 1m data arrives. Warm chart: the
        // child charts are already displayed, so the shared L1 request may start.
        if(chartHasCandles&&!historical&&manager.ApiConnected){manager.BeginWorkspaceQuote(next);subscribed=true;}
    }
    void RefreshCharts(bool force){
        if(selected==null||!contextCurrent())return;
        var data=manager.ReadWorkspaceChart(selected,historical?cutoff:DateTimeOffset.UtcNow);var last=data.Minute.LastOrDefault();chartHasCandles=data.Minute.Length>0;
        if(!force&&lastMinute==last?.At&&lastCount==data.Minute.Length&&lastDailyCount==data.Daily.Length&&lastClose==last?.Close&&lastVolume==last?.Volume)return;
        lastMinute=last?.At;lastCount=data.Minute.Length;lastDailyCount=data.Daily.Length;lastClose=last?.Close??0;lastVolume=last?.Volume??0;
        foreach(var chart in charts)chart.RefreshSnapshot(data);
    }
    void RefreshWorkspace(){
        if(closed)return;
        if(!contextCurrent()){if(!contextLost){contextLost=true;if(subscribed){manager.StopWorkspaceQuote();subscribed=false;}manager.StopWorkspaceReports();manager.CancelWorkspaceLookup();manager.StopWorkspaceHistory();connection.Text="Connection/date changed — reopen MainChart";okButton.Enabled=false;}return;}
        if(!manager.ApiConnected&&subscribed){manager.StopWorkspaceQuote();subscribed=false;}
        if(manager.WorkspaceLookupRevision!=lookupRevision){
            lookupRevision=manager.WorkspaceLookupRevision;
            if(pendingTicker!=null&&manager.WorkspaceResolved is { } resolved&&string.Equals(resolved.Symbol,pendingTicker,StringComparison.OrdinalIgnoreCase)){
                pendingTicker=null;ChangeTicker(resolved);
            }
        }
        if(manager.WorkspaceHistoryRevision!=historyRevision){historyRevision=manager.WorkspaceHistoryRevision;RefreshCharts(true);}
        if(chartHasCandles&&!historical&&manager.ApiConnected&&!subscribed&&selected!=null){manager.BeginWorkspaceQuote(selected);subscribed=true;}
        var q=manager.ChartQuote;
        connection.Text=$"{(historical?"BACKDATE":manager.WorkspaceEnvironment)} | {manager.ConnectionState} | {manager.WorkspaceAccounts} | {selected?.Symbol??"—"} | L1 {Fmt(q.Last)} | "+(pendingTicker!=null?manager.WorkspaceLookupStatus:manager.WorkspaceHistoryStatus);
        if(DateTimeOffset.UtcNow>=nextCache){nextCache=DateTimeOffset.UtcNow.AddSeconds(10);RefreshCharts(false);}
        if(draft?.Market==true&&q.Fresh(DateTimeOffset.UtcNow)&&!historical){
            double mark=draft.Buy?q.Ask!.Value:q.Bid!.Value;
            if(ChartOrderDraft.Round(mark)!=draft.Entry){draft=draft with{Entry=ChartOrderDraft.Round(mark)};DisplayDraft();}
        }
        UpdateDom(q);reportStatus.Text=historical?"Backdate — live account reporting disabled":manager.WorkspaceReportStatus;
        if(manager.WorkspaceReportRevision!=reportRevision){reportRevision=manager.WorkspaceReportRevision;RenderReports();}
        UpdatePositionMarks(q);
        foreach(var chart in charts)chart.SetLivePrice(!historical&&q.DataType==1&&q.LastAt.HasValue&&DateTimeOffset.UtcNow-q.LastAt.Value<TimeSpan.FromSeconds(15)?q.Last:null);
    }
    void UpdatePositionMarks(WorkspaceQuote q){
        foreach(DataGridViewRow row in positions.Rows){
            if(row.Tag is not WorkspacePosition p)continue;
            double? mark=selected?.ConId==p.ConId&&q.Fresh(DateTimeOffset.UtcNow)&&q.LastAt.HasValue&&DateTimeOffset.UtcNow-q.LastAt.Value<=TimeSpan.FromSeconds(15)?q.Last:null;
            row.Cells[5].Value=Fmt(mark);row.Cells[6].Value=Fmt(mark.HasValue?(mark-p.Average)*p.Quantity:null);
        }
    }
    void BuildLadder(){
        ladder.Controls.Add(dom);ladder.Controls.Add(ladderStatus);
        dom.AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill;dom.SelectionMode=DataGridViewSelectionMode.CellSelect;
        ladderStatus.Text="DOM • L1\nBest bid/ask only. Blank = unknown.";
    }
    static string Fmt(double? n)=>n.HasValue?n.Value.ToString("0.##",CultureInfo.InvariantCulture):"";
    void UpdateDom(WorkspaceQuote q){
        bool fresh=q.Fresh(DateTimeOffset.UtcNow)&&!historical;
        ladderStatus.Text=$"DOM • L1 | {(fresh?"LIVE":historical?"BACKDATE":q.DataType==3||q.DataType==4?"DELAYED":"STALE / waiting")}\nBest bid/ask only. Blank = unknown.";
        string key=$"{q.Bid}|{q.Ask}|{q.Last}|{q.BidSize}|{q.AskSize}|{fresh}";
        if(key==domSignature)return;domSignature=key;dom.Rows.Clear();
        double? mid=q.Bid.HasValue&&q.Ask.HasValue?(q.Bid+q.Ask)/2:q.Last;
        if(!mid.HasValue||mid<=0)return;
        var levels=Enumerable.Range(-10,21).Select(i=>Math.Round(mid.Value,2)+i*.01).Where(x=>x>0).Concat(new[]{q.Bid,q.Ask}.Where(x=>x is >0).Select(x=>x!.Value)).Select(x=>Math.Round(x,4)).Distinct().OrderByDescending(x=>x);
        foreach(var n in levels){
            bool b=q.Bid.HasValue&&Math.Abs(n-q.Bid.Value)<.00005,a=q.Ask.HasValue&&Math.Abs(n-q.Ask.Value)<.00005;
            int i=dom.Rows.Add(b?Fmt(q.BidSize):"",n.ToString("0.00##"),a?Fmt(q.AskSize):"");
            if(b)dom.Rows[i].Cells[0].Style.ForeColor=Color.MediumSeaGreen;if(a)dom.Rows[i].Cells[2].Style.ForeColor=Color.LightCoral;
        }
        dom.ClearSelection();
    }
    void BuildReports(){
        var toolbar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=36,WrapContents=false};
        toolbar.Controls.AddRange([Button("Refresh",()=>{if(contextCurrent()&&!historical)manager.RequestWorkspaceReports();}),
            new Label{Text="Received UK from",AutoSize=true,Padding=new Padding(2,5,0,0)},from,new Label{Text="to",AutoSize=true,Padding=new Padding(2,5,0,0)},to,Button("Export CSV",Export),reportStatus]);
        foreach(var (name,grid) in new[]{("Positions",positions),("Working Orders",working),("Executions",executions),("Trade History (broker P&L)",history),("Daily Summary (observed fills)",summary)}){
            var tab=new TabPage(name);tab.Controls.Add(grid);reportTabs.TabPages.Add(tab);
        }
        reports.Controls.Add(reportTabs);reports.Controls.Add(toolbar);
        from.ValueChanged+=(_,_)=>RenderReports();to.ValueChanged+=(_,_)=>RenderReports();
    }
    void RenderReports(){
        if(historical)return;
        positions.Rows.Clear();working.Rows.Clear();executions.Rows.Clear();history.Rows.Clear();summary.Rows.Clear();
        var q=manager.ChartQuote;
        foreach(var p in manager.WorkspacePositions){
            double? mark=selected?.ConId==p.ConId&&q.Fresh(DateTimeOffset.UtcNow)?q.Last:null;
            int idx=positions.Rows.Add(p.Account,p.Symbol,p.Currency,p.Quantity,p.Average,Fmt(mark),Fmt(mark.HasValue?(mark-p.Average)*p.Quantity:null));positions.Rows[idx].Tag=p;
        }
        foreach(var o in manager.WorkspaceOrders.Where(x=>x.Status is not ("Filled" or "Cancelled" or "ApiCancelled")))working.Rows.Add(o.Account,o.Symbol,o.Id,o.ClientId,o.Action,o.Type,o.Quantity,Fmt(o.Limit),Fmt(o.Stop),o.Status);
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
