using System.Globalization;
namespace ASJR.Scanner;
internal sealed partial class MainForm
{
    MarketViewWorker marketView=null!;
    readonly DataGridView marketIndices=NewGrid(),marketSectors=NewGrid(),marketCalendar=NewGrid(),marketStreak=NewGrid(),marketTodayIndices=NewGrid(),marketTodaySectors=NewGrid();
    readonly ThemeButton todayRefresh=new(){Text="Refresh Today",AutoSize=true,Height=38},yesterdayRefresh=new(){Text="Refresh Yesterday",AutoSize=true,Height=38};
    readonly Label todayTiming=new(){AutoSize=true,Padding=new Padding(8,9,0,0)},yesterdayTiming=new(){AutoSize=true,Padding=new Padding(8,9,0,0)};
    readonly Label marketStreakSummary=new(){Dock=DockStyle.Top,Height=64,TextAlign=ContentAlignment.MiddleLeft};
    readonly ThemeButton marketRefresh=new(){Text="Refresh Market View",AutoSize=true,Height=38};
    readonly Label marketStatus=new(){AutoSize=true,Padding=new Padding(10,9,0,0)};
    readonly Label marketDate=new(){Dock=DockStyle.Top,Height=34,TextAlign=ContentAlignment.MiddleLeft};
    readonly Dictionary<DataGridView,SortOrder> marketChangeSort=new();
    int marketRevision=-1,marketEtfRevision=-1;
    ScannerManager? marketScanner;
    string? marketConnectionState;
    TabPage BuildMarketPage()
    {
        var page=new TabPage("Market View"){Padding=new Padding(12)};
        foreach(var grid in new[]{marketIndices,marketSectors,marketCalendar,marketStreak,marketTodayIndices,marketTodaySectors}){
            grid.RowTemplate.Height=36;
            grid.CellDoubleClick+=(_,e)=>{if(e.RowIndex>=0&&e.ColumnIndex==0&&grid.Rows[e.RowIndex].Cells[0].Value is string s)OpenChart(s);};
        }
        foreach(var grid in new[]{marketIndices,marketSectors}){
            ConfigureEtfGrid(grid,[("Ticker",65),("Market",110),("Change %",90),("Close",82)],grid==marketSectors);
            AddCopyMenu(grid,false,true);
        }
        foreach(var grid in new[]{marketTodayIndices,marketTodaySectors}){
            ConfigureEtfGrid(grid,[("Ticker",65),("Market",110),("Change %",90),("Price",82),("Last UK",80),("Data",80)],grid==marketTodaySectors);
            AddCopyMenu(grid,false,true);
        }
        AddColumns(marketCalendar,[("Ticker",70),("Period",90),("Calendar",155),("Up %",75),("Down %",75),("Flat %",68),("Mean %",75),("Samples",70),("History Bias",105)]);
        // Move display order only. Ticker stays at internal index 0 for
        // chart double-click, copy ticker and all ticker-based context links.
        marketCalendar.Columns["History Bias"]!.DisplayIndex=0;
        AddCopyMenu(marketCalendar,false,true);
        AddColumns(marketStreak,[("Ticker",75),("Streak",100),("Strength",80),("Strong Cutoff %",105),("Next Up %",85),("Next Down %",90),("Base Up %",82),("Base Down %",88),("Mean %",75),("Samples",70),("Historical Watch",175)]);
        marketStreak.Columns["Historical Watch"]!.DisplayIndex=0;
        AddCopyMenu(marketStreak,false,true);
        Panel Section(string title,DataGridView grid)
        {
            var panel=new Panel{Dock=DockStyle.Fill,Padding=new Padding(6)};
            var heading=new Label{Text=title,Dock=DockStyle.Top,Height=34,Font=new Font(Font,FontStyle.Bold),TextAlign=ContentAlignment.MiddleLeft};
            panel.Controls.Add(grid);panel.Controls.Add(heading);return panel;
        }
        var previous=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=1};
        previous.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,40));previous.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,60));
        previous.Controls.Add(Section("Index ETFs — Previous US session",marketIndices),0,0);
        previous.Controls.Add(Section("Sector performance / industry ETFs",marketSectors),1,0);
        var daily=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=1};
        daily.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,40));daily.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,60));
        daily.Controls.Add(Section("Index ETFs — Today",marketTodayIndices),0,0);
        daily.Controls.Add(Section("Sector performance / industry ETFs — Today",marketTodaySectors),1,0);
        TabPage QuoteTab(string title,Control table,ThemeButton refresh,Label timing)
        {
            var tab=new TabPage(title);
            var toolbar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=46,WrapContents=false,AutoScroll=true};
            toolbar.Controls.AddRange([refresh,timing]);
            tab.Controls.Add(table);tab.Controls.Add(toolbar);return tab;
        }
        var quoteTabs=new TabControl{Dock=DockStyle.Fill};
        quoteTabs.TabPages.Add(QuoteTab("Today",daily,todayRefresh,todayTiming));
        quoteTabs.TabPages.Add(QuoteTab("Yesterday (previous US session)",previous,yesterdayRefresh,yesterdayTiming));
        todayRefresh.Click+=(_,_)=>{scanner?.ScheduleEtfs(MarketAuto(),today:true);PaintMarketView();};
        yesterdayRefresh.Click+=(_,_)=>{scanner?.ScheduleEtfs(MarketAuto(),prior:true);PaintMarketView();};
        var calendarPanel=Section("Calendar seasonality — approximately 10 years of completed periods",marketCalendar);
        var explanation=new Label{Dock=DockStyle.Bottom,Height=45,TextAlign=ContentAlignment.MiddleLeft,Text="Source: Yahoo daily adjusted closes. This Month = month of year; This Week = week number within the Monday's month; Today = weekday.\nUp/Down percentages are historical frequencies, not forecasts or trading signals. Weekends: weekday sample may be unavailable."};
        calendarPanel.Controls.Add(explanation);
        var streakPanel=Section("Next-session streak outlook — approximately 10 years",marketStreak);
        var streakNote=new Label{Dock=DockStyle.Bottom,Height=58,TextAlign=ContentAlignment.MiddleLeft,
            Text="Strong = top quartile of absolute compounded moves for the same side and streak length. 6+ uses the last six sessions. Current matches appear first.\nWatch = next up/down frequency ≥ 5 percentage points above its all-session baseline, with ≥ 30 observations. Descriptive research heuristic, not statistical significance or a trading instruction."};
        streakPanel.Controls.Add(streakNote);
        var marketDetails=new TabControl{Dock=DockStyle.Fill};
        var calendarTab=new TabPage("Calendar Seasonality");calendarTab.Controls.Add(calendarPanel);
        var streakTab=new TabPage("Streak Outlook");streakTab.Controls.Add(streakPanel);
        marketDetails.TabPages.Add(calendarTab);marketDetails.TabPages.Add(streakTab);
        var content=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=2};
        content.RowStyles.Add(new RowStyle(SizeType.Percent,55));content.RowStyles.Add(new RowStyle(SizeType.Percent,45));
        content.Controls.Add(quoteTabs,0,0);content.Controls.Add(marketDetails,0,1);
        var bar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=48,WrapContents=false};
        marketRefresh.Click+=(_,_)=>{RefreshBothMarketViews();};
        var historyFolder=new ThemeButton{Text="Open History Folder",AutoSize=true,Height=38};
        historyFolder.Click+=(_,_)=>{try{Directory.CreateDirectory(marketView.HistoryDirectory);System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(marketView.HistoryDirectory){UseShellExecute=true});}
            catch(Exception ex){log.Write("WARN","Market history folder: "+ex.Message);MessageBox.Show(this,ex.Message,"Market history folder");}};
        bar.Controls.AddRange([marketRefresh,historyFolder,marketStatus]);
        marketDate.Font=new Font(Font,FontStyle.Bold);
        marketStreakSummary.Font=new Font(Font,FontStyle.Bold);
        page.Controls.Add(content);page.Controls.Add(marketStreakSummary);page.Controls.Add(marketDate);page.Controls.Add(bar);
        return page;
    }
    bool MarketAuto()=>!Backdate.Enabled(config)&&(scanner?.AutoScan??config.Bool("V2","AutoScan",true));
    void RefreshBothMarketViews()
    {
        marketView.Pump(config,true);scanner?.ScheduleEtfs(MarketAuto(),today:true,prior:true);PaintMarketView();
    }
    void PumpMarketView()
    {
        marketView.Pump(config);scanner?.ScheduleEtfs(MarketAuto());
        int etfRevision=scanner?.EtfRevision??-1;
        if(marketRevision!=marketView.Revision||marketEtfRevision!=etfRevision||marketScanner!=scanner||marketConnectionState!=scanner?.ConnectionState){
            marketRevision=marketView.Revision;marketEtfRevision=etfRevision;marketScanner=scanner;marketConnectionState=scanner?.ConnectionState;PaintMarketView();
        }
    }
    void RefreshMarketTheme()
    {
        foreach(var grid in new[]{marketIndices,marketSectors,marketCalendar,marketStreak,marketTodayIndices,marketTodaySectors}){
            grid.Font=Font;grid.RowTemplate.Height=Math.Max(36,Font.Height+10);
        }
        marketDate.ForeColor=theme.Accent;marketStreakSummary.ForeColor=theme.Accent;
        PaintMarketView();
    }
    void ConfigureEtfGrid(DataGridView grid,(string Name,int Weight)[] columns,bool sector){
        grid.AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.None;
        grid.AllowUserToResizeColumns=true;
        grid.ColumnHeadersDefaultCellStyle.WrapMode=DataGridViewTriState.False;
        AddColumns(grid,columns);
        foreach(var spec in columns){
            var col=grid.Columns[spec.Name]!;
            col.MinimumWidth=45;col.Width=spec.Weight;col.Resizable=DataGridViewTriState.True;
        }
        var change=grid.Columns["Change %"]!;
        change.HeaderText="% Change";change.SortMode=DataGridViewColumnSortMode.Programmatic;
        marketChangeSort[grid]=sector?SortOrder.Descending:SortOrder.None;
        change.HeaderCell.SortGlyphDirection=marketChangeSort[grid];
        grid.ColumnHeaderMouseClick+=(_,e)=>{
            if(e.ColumnIndex!=change.Index||e.Button!=MouseButtons.Left)return;
            marketChangeSort[grid]=marketChangeSort[grid]==SortOrder.Descending?SortOrder.Ascending:SortOrder.Descending;
            change.HeaderCell.SortGlyphDirection=marketChangeSort[grid];PaintMarketView();
        };
    }
    internal static IEnumerable<T> SortMarketChange<T>(IEnumerable<T> rows,Func<T,double?> change,SortOrder direction)=>
        direction==SortOrder.None?rows:direction==SortOrder.Ascending?
        rows.OrderByDescending(r=>change(r).HasValue).ThenBy(change):
        rows.OrderByDescending(r=>change(r).HasValue).ThenByDescending(change);
    internal static IEnumerable<T> RankSectorEtfs<T>(IEnumerable<T> rows,Func<T,string> group,Func<T,double?> change)=>
        SortMarketChange(rows.Where(r=>group(r)!="Index ETF"),change,SortOrder.Descending);
    void PaintMarketView()
    {
        if(marketView==null)return;
        bool connected=scanner?.ApiConnected==true;
        marketRefresh.Enabled=!marketView.Busy&&scanner?.EtfTodayBusy!=true&&scanner?.EtfPriorBusy!=true;
        yesterdayRefresh.Enabled=connected&&scanner?.EtfPriorBusy!=true;
        todayRefresh.Enabled=connected&&scanner?.EtfTodayBusy!=true;
        string UK(DateTimeOffset? at,string format)=>at.HasValue?TimeZoneInfo.ConvertTime(at.Value,TimeZoneInfo.FindSystemTimeZoneById("GMT Standard Time")).ToString(format):"N/A";
        string Timing(DateTimeOffset? at,double? secs)=>$"Last scan: {UK(at,"dd MMM yyyy HH:mm:ss")} UK | Total: {Number(secs,"0.00")} s";
        string today=Backdate.Day(config);
        var data=marketView.Snapshot?.AsOf==today?marketView.Snapshot:null;
        var prior=scanner?.EtfPrior?.AsOf==today?scanner.EtfPrior:null;
        var intraday=scanner?.EtfToday?.AsOf==today?scanner.EtfToday:null;
        string ibStatus(string? status)=>connected?status??"Waiting for IBKR":"IBKR disconnected — connect to refresh";
        yesterdayTiming.Text=Timing(prior?.FetchedAt,prior?.ScanSeconds)+" | "+ibStatus(scanner?.EtfPriorStatus);
        todayTiming.Text=Timing(intraday?.FetchedAt,intraday?.ScanSeconds)+" | "+ibStatus(scanner?.EtfTodayStatus);
        marketStatus.Text="ETF prices: IBKR | Seasonality: Yahoo — "+marketView.Status;
        marketDate.Text=$"Previous US session (IBKR): {prior?.Session??intraday?.Session??"Unavailable"} | Calendar date (US): {today}";
        void PaintQuotes(DataGridView grid,IEnumerable<MarketQuote> values)
        {
            string? selected=grid.CurrentRow?.Cells[0].Value as string;
            int scroll=grid.FirstDisplayedScrollingRowIndex;
            grid.SuspendLayout();
            try{
                grid.Rows.Clear();
                foreach(var q in SortMarketChange(values,r=>r.ChangePct,marketChangeSort.GetValueOrDefault(grid))){
                    int i=grid.Rows.Add(q.Symbol,q.Name,q.ChangePct.HasValue?Number(q.ChangePct,Signed)+"%":"N/A",Number(q.Close,"0.00"));
                    var row=grid.Rows[i];row.Height=grid.RowTemplate.Height;
                    row.Cells["Change %"].Style.ForeColor=q.ChangePct>0?theme.Positive:q.ChangePct<0?theme.Negative:theme.Text;
                    if(q.Symbol==selected)grid.CurrentCell=row.Cells[0];
                }
                if(scroll>=0&&scroll<grid.Rows.Count)grid.FirstDisplayedScrollingRowIndex=scroll;
            }finally{grid.ResumeLayout();}
        }
        PaintQuotes(marketIndices,prior?.Rows.Where(r=>r.Group=="Index ETF")??[]);
        PaintQuotes(marketSectors,prior==null?Enumerable.Empty<MarketQuote>():RankSectorEtfs(prior.Rows,r=>r.Group,r=>r.ChangePct));
        if(prior!=null)yesterdayTiming.Text+=$" | US session: {prior.Session??"N/A"}";
        if(intraday!=null)todayTiming.Text+=$" | US date: {intraday.AsOf} | Prior close: {intraday.Session??"N/A"}";
        void PaintToday(DataGridView grid,IEnumerable<MarketTodayQuote> values)
        {
            string? selected=grid.CurrentRow?.Cells[0].Value as string;
            int scroll=grid.FirstDisplayedScrollingRowIndex;
            grid.SuspendLayout();
            try{
                grid.Rows.Clear();
                foreach(var q in SortMarketChange(values,r=>r.ChangePct,marketChangeSort.GetValueOrDefault(grid))){
                    int i=grid.Rows.Add(q.Symbol,q.Name,q.ChangePct.HasValue?Number(q.ChangePct,Signed)+"%":"N/A",Number(q.Price,"0.00"),UK(q.At,"HH:mm"),q.State);
                    var row=grid.Rows[i];row.Height=grid.RowTemplate.Height;
                    row.Cells["Change %"].Style.ForeColor=q.ChangePct>0?theme.Positive:q.ChangePct<0?theme.Negative:theme.Text;
                    if(q.Symbol==selected)grid.CurrentCell=row.Cells[0];
                }
                if(scroll>=0&&scroll<grid.Rows.Count)grid.FirstDisplayedScrollingRowIndex=scroll;
            }finally{grid.ResumeLayout();}
        }
        PaintToday(marketTodayIndices,intraday?.Rows.Where(r=>r.Group=="Index ETF")??[]);
        PaintToday(marketTodaySectors,intraday==null?Enumerable.Empty<MarketTodayQuote>():RankSectorEtfs(intraday.Rows,r=>r.Group,r=>r.ChangePct));
        string Summary(MarketCurrentStreak s)
        {
            if(s.Side==null)return s.Symbol+": no valid current completed-session streak";
            string measure=s.Days>=6?"last 6 sessions":"streak";
            return $"{s.Symbol}: {s.Days} {s.Side.ToLowerInvariant()} sessions ({measure} {Number(s.MovePct,Signed)}%)"+(s.Strong?" • Strong":"")+
                $" | Next up {Number(s.UpPct,"0.0")}% / down {Number(s.DownPct,"0.0")}% | n={s.Samples} | {s.Watch}";
        }
        var current=data?.CurrentStreaks??[];
        marketStreakSummary.Text=current.Length==0?"Next-session streak outlook: waiting for historical data":
            (data?.AsOf!=today?"STALE — ":"")+"Next-session historical outlook\n"+string.Join("\n",current.Select(Summary));
        bool sellWatch=current.Any(s=>s.Watch is "Sell-off watch" or "Downtrend continuation watch");
        marketStreakSummary.ForeColor=data?.AsOf!=today?theme.Warning:sellWatch?theme.Warning:theme.Accent;
        marketStreak.Rows.Clear();
        foreach(var s in (data?.Streaks??[]).OrderByDescending(x=>x.Current).ThenBy(x=>x.Symbol).ThenByDescending(x=>x.Side).ThenBy(x=>x.Length).ThenBy(x=>x.Strength)){
            int i=marketStreak.Rows.Add(s.Symbol,(s.Current?"★ ":"")+s.Length+" "+s.Side,s.Strength,Number(s.ThresholdPct,"0.00"),Number(s.UpPct,"0.0"),Number(s.DownPct,"0.0"),Number(s.BaselineUpPct,"0.0"),Number(s.BaselineDownPct,"0.0"),Number(s.Average,Signed),s.Samples,s.Watch);
            var row=marketStreak.Rows[i];row.Height=marketStreak.RowTemplate.Height;
            row.Cells["Next Up %"].Style.ForeColor=theme.Positive;row.Cells["Next Down %"].Style.ForeColor=theme.Negative;
            row.Cells["Historical Watch"].Style.ForeColor=s.Watch.Contains("Sell-off")||s.Watch.Contains("Downtrend")?theme.Warning:s.Watch.Contains("Rebound")||s.Watch.Contains("Uptrend")?theme.Positive:theme.Text;
            if(s.Current)row.Cells["Streak"].Style.ForeColor=theme.Accent;
        }
        marketCalendar.Rows.Clear();
        foreach(var s in data?.Calendar??[]){
            int index=marketCalendar.Rows.Add(s.Symbol,s.Period,s.Bucket,Number(s.UpPct,"0.0"),Number(s.DownPct,"0.0"),Number(s.FlatPct,"0.0"),Number(s.Average,Signed),s.Samples,s.Bias);
            var row=marketCalendar.Rows[index];row.Height=marketCalendar.RowTemplate.Height;
            row.Cells["Up %"].Style.ForeColor=theme.Positive;row.Cells["Down %"].Style.ForeColor=theme.Negative;
            row.Cells["History Bias"].Style.ForeColor=s.Bias=="More up"?theme.Positive:s.Bias=="More down"?theme.Negative:theme.Text;
            row.Cells["Mean %"].Style.ForeColor=s.Average>0?theme.Positive:s.Average<0?theme.Negative:theme.Text;
        }
    }
}
