using System.Globalization;
namespace ASJR.Scanner;
internal sealed partial class MainForm
{
    MarketViewWorker marketView=null!;
    readonly DataGridView marketIndices=NewGrid(),marketSectors=NewGrid(),marketCalendar=NewGrid(),marketStreak=NewGrid();
    readonly Label marketStreakSummary=new(){Dock=DockStyle.Top,Height=64,TextAlign=ContentAlignment.MiddleLeft};
    readonly ThemeButton marketRefresh=new(){Text="Refresh Market View",AutoSize=true,Height=38};
    readonly Label marketStatus=new(){AutoSize=true,Padding=new Padding(10,9,0,0)};
    readonly Label marketDate=new(){Dock=DockStyle.Top,Height=34,TextAlign=ContentAlignment.MiddleLeft};
    int marketRevision=-1;
    TabPage BuildMarketPage()
    {
        var page=new TabPage("Market View"){Padding=new Padding(12)};
        foreach(var grid in new[]{marketIndices,marketSectors,marketCalendar,marketStreak}){
            grid.RowTemplate.Height=36;
            grid.CellDoubleClick+=(_,e)=>{if(e.RowIndex>=0&&e.ColumnIndex==0&&grid.Rows[e.RowIndex].Cells[0].Value is string s)OpenChart(s);};
        }
        foreach(var grid in new[]{marketIndices,marketSectors}){
            AddColumns(grid,[("Ticker",75),("Market",160),("Close",95),("Change %",95)]);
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
        content.Controls.Add(previous,0,0);content.Controls.Add(marketDetails,0,1);
        var bar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=48,WrapContents=false};
        marketRefresh.Click+=(_,_)=>{marketView.Pump(config,true);PaintMarketView();};
        var historyFolder=new ThemeButton{Text="Open History Folder",AutoSize=true,Height=38};
        historyFolder.Click+=(_,_)=>{try{Directory.CreateDirectory(marketView.HistoryDirectory);System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(marketView.HistoryDirectory){UseShellExecute=true});}
            catch(Exception ex){log.Write("WARN","Market history folder: "+ex.Message);MessageBox.Show(this,ex.Message,"Market history folder");}};
        bar.Controls.AddRange([marketRefresh,historyFolder,marketStatus]);
        marketDate.Font=new Font(Font,FontStyle.Bold);
        marketStreakSummary.Font=new Font(Font,FontStyle.Bold);
        page.Controls.Add(content);page.Controls.Add(marketStreakSummary);page.Controls.Add(marketDate);page.Controls.Add(bar);
        return page;
    }
    void PumpMarketView()
    {
        marketView.Pump(config);
        if(marketRevision!=marketView.Revision){marketRevision=marketView.Revision;PaintMarketView();}
    }
    void RefreshMarketTheme()
    {
        foreach(var grid in new[]{marketIndices,marketSectors,marketCalendar,marketStreak}){
            grid.Font=Font;grid.RowTemplate.Height=Math.Max(36,Font.Height+10);
        }
        marketDate.ForeColor=theme.Accent;marketStreakSummary.ForeColor=theme.Accent;
        PaintMarketView();
    }
    void PaintMarketView()
    {
        if(marketView==null)return;
        marketRefresh.Enabled=!marketView.Busy;
        marketStatus.Text=marketView.Status;
        var data=marketView.Snapshot;
        string today=MarketMath.ET(DateTimeOffset.UtcNow).ToString("yyyy-MM-dd",CultureInfo.InvariantCulture);
        marketDate.Text=data==null?"Previous US session: unavailable • no market data yet":
            $"Previous US session: {data.Session??"Unavailable"} | Calendar date (US): {data.AsOf} | {data.Source}"+
            (data.AsOf!=today?" | STALE CACHE":"");
        void PaintQuotes(DataGridView grid,IEnumerable<MarketQuote> values)
        {
            string? selected=grid.CurrentRow?.Cells[0].Value as string;
            int scroll=grid.FirstDisplayedScrollingRowIndex;
            grid.SuspendLayout();
            try{
                grid.Rows.Clear();
                foreach(var q in values){
                    int i=grid.Rows.Add(q.Symbol,q.Name,Number(q.Close,"0.00"),Number(q.ChangePct,Signed));
                    var row=grid.Rows[i];row.Height=grid.RowTemplate.Height;
                    row.Cells["Change %"].Style.ForeColor=q.ChangePct>0?theme.Positive:q.ChangePct<0?theme.Negative:theme.Text;
                    if(q.Symbol==selected)grid.CurrentCell=row.Cells[0];
                }
                if(scroll>=0&&scroll<grid.Rows.Count)grid.FirstDisplayedScrollingRowIndex=scroll;
            }finally{grid.ResumeLayout();}
        }
        PaintQuotes(marketIndices,data?.Rows.Where(r=>r.Group=="Index ETF")??[]);
        PaintQuotes(marketSectors,data==null?Enumerable.Empty<MarketQuote>():data.Rows.Where(r=>r.Group!="Index ETF").OrderBy(r=>r.Group=="Sector"?0:1).ThenByDescending(r=>r.ChangePct.HasValue).ThenByDescending(r=>r.ChangePct));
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
