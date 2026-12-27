using System.Globalization;
namespace ASJR.Scanner;
internal sealed partial class MainForm
{
    MarketViewWorker marketView=null!;
    readonly DataGridView marketIndices=NewGrid(),marketSectors=NewGrid(),marketCalendar=NewGrid();
    readonly Button marketRefresh=new(){Text="Refresh Market View",AutoSize=true,Height=38};
    readonly Label marketStatus=new(){AutoSize=true,Padding=new Padding(10,9,0,0)};
    readonly Label marketDate=new(){Dock=DockStyle.Top,Height=34,TextAlign=ContentAlignment.MiddleLeft};
    int marketRevision=-1;
    TabPage BuildMarketPage()
    {
        var page=new TabPage("Market View"){Padding=new Padding(12)};
        foreach(var grid in new[]{marketIndices,marketSectors,marketCalendar}){
            grid.RowTemplate.Height=36;
            grid.CellDoubleClick+=(_,e)=>{if(e.RowIndex>=0&&e.ColumnIndex==0&&grid.Rows[e.RowIndex].Cells[0].Value is string s)OpenChart(s);};
        }
        foreach(var grid in new[]{marketIndices,marketSectors}){
            AddColumns(grid,[("Ticker",75),("Market",160),("Close",95),("Change %",95)]);
            AddCopyMenu(grid,false,true);
        }
        AddColumns(marketCalendar,[("Ticker",70),("Period",90),("Calendar",155),("Up %",75),("Down %",75),("Flat %",68),("Mean %",75),("Samples",70),("History Bias",105)]);
        AddCopyMenu(marketCalendar,false,true);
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
        var content=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=2};
        content.RowStyles.Add(new RowStyle(SizeType.Percent,55));content.RowStyles.Add(new RowStyle(SizeType.Percent,45));
        content.Controls.Add(previous,0,0);content.Controls.Add(calendarPanel,0,1);
        var bar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=48,WrapContents=false};
        marketRefresh.Click+=(_,_)=>{marketView.Pump(config,true);PaintMarketView();};
        bar.Controls.AddRange([marketRefresh,marketStatus]);
        marketDate.Font=new Font(Font,FontStyle.Bold);
        page.Controls.Add(content);page.Controls.Add(marketDate);page.Controls.Add(bar);
        return page;
    }
    void PumpMarketView()
    {
        marketView.Pump(config);
        if(marketRevision!=marketView.Revision){marketRevision=marketView.Revision;PaintMarketView();}
    }
    void RefreshMarketTheme()
    {
        foreach(var grid in new[]{marketIndices,marketSectors,marketCalendar}){
            grid.Font=Font;grid.RowTemplate.Height=Math.Max(36,Font.Height+10);
        }
        marketDate.ForeColor=theme.Accent;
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
