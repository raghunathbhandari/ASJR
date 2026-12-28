using System.Globalization;
namespace ASJR.Scanner;
internal sealed partial class MainForm
{
    readonly TabControl v2Tabs=new(){Dock=DockStyle.Fill,Padding=new Point(16,9),SizeMode=TabSizeMode.Normal,DrawMode=TabDrawMode.OwnerDrawFixed};
    readonly Dictionary<string,DataGridView> v2Grids=new(),v2RawGrids=new();
    readonly Dictionary<string,Label> v2RawHeadings=new(),v2DetailHeadings=new();
    readonly Dictionary<string,string[]> v2RawSymbols=new();
    readonly Dictionary<string,Label> v2Headers=new(),v2Status=new();
    readonly Dictionary<string,Button> v2Refresh=new();
    readonly Dictionary<string,SortKey[]> v2Sort=new();
    readonly Dictionary<string,V2Item[]> v2Rows=new();
    readonly Dictionary<string,string> v2ScanInfo=new();
    readonly ThemeButton autoStart=new(){Text="Start Auto Scan",AutoSize=true,Height=38},autoStop=new(){Text="Stop Auto Scan",AutoSize=true,Height=38};
    readonly Label autoState=new(){AutoSize=true,Padding=new Padding(8,10,0,0)};
    Control? legacyBody,v2Body;
    Guid v2Completed;
    int v2YahooRevision=-1;
    sealed record V2Item(BoardItem Item,double? Atr,V2.Signal? Signal,string Qualification,double? PMH=null,double? PML=null,V2.RthReview? Rth=null);
    static IComparable? V2Value(V2Item x,string col)=>col switch {
        "PMH"=>x.PMH,"PML"=>x.PML,"Signal Break %"=>x.Signal?.Strength,"Qualification"=>x.Qualification,"ATR"=>x.Atr,"Strength %"=>x.Rth?.Distance??x.Signal?.Strength,"Level"=>x.PMH??x.Signal?.Level,"Side"=>x.Signal?.Side,"Volume Spike"=>x.Signal?.VolumeSpike??x.Rth?.VolumeSpike,"Signal UK"=>x.Signal?.At.UtcDateTime,
        _=>BoardValue(x.Item,col)
    };
    void BuildV2(Control legacy)
    {
        legacyBody=legacy;legacy.Visible=false;Controls.Add(legacy);
        var body=new Panel{Dock=DockStyle.Fill,Padding=new Padding(12,8,12,8)};v2Body=body;
        var toolbar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=54,WrapContents=false,Padding=new Padding(0,4,0,4)};
        toolbar.Controls.AddRange([autoStart,autoStop,autoState]);
        autoStart.Click+=(_,_)=>SetAuto(true);autoStop.Click+=(_,_)=>{if(Backdate.Enabled(config)){scanner?.SetAutoScan(false);RefreshV2Status();}else SetAuto(false);};
        v2Tabs.DrawItem+=(_,e)=>{
            string name=v2Tabs.TabPages[e.Index].Text;
            using var fill=new SolidBrush(e.Index==v2Tabs.SelectedIndex?theme.Header:theme.Surface);
            e.Graphics.FillRectangle(fill,e.Bounds);
            TextRenderer.DrawText(e.Graphics,name,Font,e.Bounds,e.Index==v2Tabs.SelectedIndex?theme.Accent:theme.Text,TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter);
        };
        v2Tabs.TabPages.Add(BuildMarketPage());
        foreach(string key in V2.Lists){
            string k=key;
            var page=new TabPage(V2.Name(k)){Padding=new Padding(12)};
            var grid=NewGrid();v2Grids[k]=grid;
            grid.RowTemplate.Height=38;
            typeof(DataGridView).GetProperty("DoubleBuffered",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic)?.SetValue(grid,true);
            AddColumns(grid,[("Ticker",82),("News Sentiment",112),("Rev YoY %",90),("Earnings",155),("Gain %",84),("Price",85),("Gap %",82),("Today Vol",90),("Avg Vol",90),("RVOL",72),("ATR",72),("5m %",76),("15m %",76),("30m %",76),("Data / Progress",155)]);
            AddColumns(grid,[("Qualification",160)]);
            grid.Columns["Gap %"]!.Visible=V2.Gap(k);
            grid.Columns["Price"]!.HeaderCell.ToolTipText="Latest completed 1m close from the full US calendar date, including any extended/overnight prints.";
            grid.Columns["Today Vol"]!.HeaderCell.ToolTipText="Sum of observed completed 1m volume across 00:00–24:00 ET; missing minutes are not filled.";
            grid.Columns["Gain %"]!.HeaderCell.ToolTipText="Latest full-day 1m close versus prior regular daily close.";
            grid.Columns["Gap %"]!.HeaderCell.ToolTipText="Actual 09:30 ET regular opening gap; unavailable before the open.";
            grid.Columns["RVOL"]!.HeaderCell.ToolTipText="Optional legacy regular-session same-time relative volume only; not derived from full-day volume.";
            if(V2.Advanced(k))AddColumns(grid,[("Side",80),("Strength %",120),("Level",100),("Volume Spike",100),("Signal UK",100)]);
            if(k=="RTHBreakout"){
                AddColumns(grid,[("PMH",90),("PML",90),("Signal Break %",110)]);
                grid.Columns["Strength %"]!.HeaderCell.ToolTipText="Latest completed RTH minute close versus observed premarket high; positive does not mean a confirmed signal.";
                grid.Columns["Volume Spike"]!.HeaderCell.ToolTipText="Confirmed signal volume / prior 20 observed minutes, else latest attempted cross or latest completed minute.";
                grid.Columns["Level"]!.HeaderCell.ToolTipText="Observed premarket high, regardless of qualification.";
            }
            // Keep Ticker/News/Financial/Earnings internal indices identical to V1;
            // only display order changes when sorting.
            grid.CellDoubleClick+=(_,e)=>OpenDataLink(grid,e);AddCopyMenu(grid,false);
            AddCachedChartLink(grid,k);
            var header=new Label{Dock=DockStyle.Top,Height=90,Padding=new Padding(4,6,4,6),TextAlign=ContentAlignment.MiddleLeft};v2Headers[k]=header;
            var actions=new FlowLayoutPanel{Dock=DockStyle.Top,Height=48,WrapContents=false};
            var refresh=new ThemeButton{Text="Refresh",AutoSize=true,Height=38};v2Refresh[k]=refresh;
            var settings=new ThemeButton{Text=V2.Name(k)+" Settings",AutoSize=true,Height=38};
            refresh.Click+=(_,_)=>{if(scanner?.Rescan(k)==true){log.Write("INFO","Manual scanner: "+V2.Name(k));RefreshV2Status();}};
            settings.Click+=(_,_)=>EditV2Settings(k);
            var info=new Label{AutoSize=true,Padding=new Padding(8,10,0,0)};v2Status[k]=info;
            actions.Controls.AddRange([refresh,settings,info]);
            var raw=NewGrid();v2RawGrids[k]=raw;raw.RowTemplate.Height=32;
            AddColumns(raw,[("Ticker",150),("Rank",70)]);
            raw.Columns["Rank"]!.AutoSizeMode=DataGridViewAutoSizeColumnMode.None;raw.Columns["Rank"]!.Width=90;
            raw.Columns["Rank"]!.DefaultCellStyle.Alignment=DataGridViewContentAlignment.MiddleCenter;
            raw.CellDoubleClick+=(_,e)=>{if(e.RowIndex>=0&&e.ColumnIndex==0&&raw.Rows[e.RowIndex].Cells[0].Value is string symbol)OpenChart(symbol);};
            AddCopyMenu(raw,false,true);
            var rawTitle=new Label{Dock=DockStyle.Top,Height=34,TextAlign=ContentAlignment.MiddleLeft,Font=new Font(Font,FontStyle.Bold)};v2RawHeadings[k]=rawTitle;
            var detailTitle=new Label{Dock=DockStyle.Top,Height=34,TextAlign=ContentAlignment.MiddleLeft,Font=new Font(Font,FontStyle.Bold)};v2DetailHeadings[k]=detailTitle;
            var rawPanel=new Panel{Dock=DockStyle.Fill};rawPanel.Controls.Add(raw);rawPanel.Controls.Add(rawTitle);
            var detailPanel=new Panel{Dock=DockStyle.Fill};detailPanel.Controls.Add(grid);detailPanel.Controls.Add(detailTitle);
            var tables=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=2};
            tables.RowStyles.Add(new RowStyle(SizeType.Percent,30));tables.RowStyles.Add(new RowStyle(SizeType.Percent,70));
            tables.Controls.Add(rawPanel,0,0);tables.Controls.Add(detailPanel,0,1);
            page.Controls.Add(tables);page.Controls.Add(header);page.Controls.Add(actions);v2Tabs.TabPages.Add(page);
            v2RawSymbols[k]=[];rawTitle.Text="IBKR raw discovery • waiting";detailTitle.Text="Ticker details • waiting";
            v2Rows[k]=[];v2ScanInfo[k]="Not scanned";
            ConfigureV2Sort(k);
        }
        LoadV2Sorts();
        body.Controls.Add(v2Tabs);body.Controls.Add(toolbar);Controls.Add(body);
        var view=new ToolStripMenuItem("View");
        view.DropDownItems.Add("V2 scanner tabs",null,(_,_)=>{legacy.Visible=false;body.Visible=true;body.BringToFront();});
        view.DropDownItems.Add("V1 discovery / momentum boards",null,(_,_)=>{body.Visible=false;legacy.Visible=true;legacy.BringToFront();});
        menu.Items.Insert(3,view);
        RefreshV2Status();
    }
    void SetAuto(bool enabled)
    {
        if(Backdate.Enabled(config))return;
        config.Sections["V2"]["AutoScan"]=enabled.ToString();
        try{config.Save(ConfigPath);}catch(Exception ex){log.Write("WARN","Auto setting save: "+ex.Message);}
        scanner?.SetAutoScan(enabled);
        RefreshV2Status();
    }
    void EditV2Settings(string k)
    {
        if(scanner?.Cycling==true){MessageBox.Show(this,"Wait for the running scan or stop auto scan before changing settings.");return;}
        using var dialog=new SetupForm(config,k);theme.Apply(dialog);
        if(dialog.ShowDialog(this)!=DialogResult.OK||dialog.Result==null)return;
        try{
            // Mutate the shared INI instance only after a successful validated save.
            dialog.Result.Save(ConfigPath);config.Sections[k]=dialog.Result.Sections[k];
            LoadV2Sorts();RefreshV2Status();log.Write("INFO",V2.Name(k)+" settings saved; refresh to apply filters.");
        }catch(Exception ex){MessageBox.Show(this,ex.Message,"Save failed");}
    }
    SortKey[] V2Defaults(string k)=>V2.NeedsLegacyVolume(config,[k])?V2.Defaults(k):V2.FastDefaults(k);
    static bool V2Sortable(string field)=>field is not ("Ticker" or "Cached Chart")&&Sortable(field);
    static bool V2Descending(string k,string field)=>V2.Defaults(k).FirstOrDefault(x=>x.Column==field)?.Descending??DefaultDescending(field);
    void LoadV2Sorts()
    {
        foreach(var (k,grid) in v2Grids){
            string saved=config.Get(k,"Sort");
            if(!V2.NeedsLegacyVolume(config,[k])&&saved==BoardSort.Format(V2.Defaults(k)))saved=BoardSort.Format(V2.FastDefaults(k));
            v2Sort[k]=BoardSort.Parse(saved,V2Defaults(k),grid.Columns.Cast<DataGridViewColumn>().Where(c=>c.Visible&&V2Sortable(c.Name)).Select(c=>c.Name));
            V2Headers(k);PaintV2Rows(k);
        }
    }
    void ConfigureV2Sort(string k)
    {
        var grid=v2Grids[k];
        foreach(DataGridViewColumn col in grid.Columns){
            if(!col.Visible||!V2Sortable(col.Name))continue;
            string field=col.Name;
            var context=new ContextMenuStrip();
            for(int i=0;i<3;i++){int priority=i;context.Items.Add("Set sort priority "+(i+1),null,(_,_)=>SaveV2Sort(k,BoardSort.Assign(v2Sort[k],new(field,V2Descending(k,field)),priority)));}
            context.Items.Add("Reverse sort direction",null,(_,_)=>{int index=Array.FindIndex(v2Sort[k],x=>x.Column==field);if(index>=0)SaveV2Sort(k,BoardSort.Reverse(v2Sort[k],index));});
            context.Items.Add("Restore defaults",null,(_,_)=>SaveV2Sort(k,V2Defaults(k)));
            col.HeaderCell.ContextMenuStrip=context;
        }
        grid.ColumnHeaderMouseClick+=(_,e)=>{
            if(e.Button!=MouseButtons.Left||e.ColumnIndex<0)return;
            var name=grid.Columns[e.ColumnIndex].Name;if(!grid.Columns[e.ColumnIndex].Visible||!V2Sortable(name))return;
            var keys=v2Sort[k];int index=Array.FindIndex(keys,s=>s.Column==name);
            SaveV2Sort(k,(ModifierKeys&Keys.Shift)==Keys.Shift
                ?index>=0?BoardSort.Reverse(keys,index):BoardSort.Assign(keys,new(name,V2Descending(k,name)),2)
                :index==0?BoardSort.Reverse(keys,0):BoardSort.Promote(keys,new(name,V2Descending(k,name))));
        };
    }
    void SaveV2Sort(string k,SortKey[] keys)
    {
        v2Sort[k]=keys;config.Sections[k]["Sort"]=BoardSort.Format(keys);
        try{config.Save(ConfigPath);log.Write("INFO",V2.Name(k)+" sort: "+BoardSort.Format(keys));}catch(Exception ex){log.Write("WARN","Sort save: "+ex.Message);}
        V2Headers(k);PaintV2Rows(k);
    }
    void V2Headers(string k)
    {
        var grid=v2Grids[k];var keys=v2Sort[k];
        var order=V2.DisplayColumns(k,keys,grid.Columns.Cast<DataGridViewColumn>().Select(c=>c.Name));
        for(int index=0;index<order.Length;index++)grid.Columns[order[index]]!.DisplayIndex=index;
        grid.ColumnHeadersHeight=Math.Max(66,grid.Font.Height*3+12);
        grid.ColumnHeadersDefaultCellStyle.WrapMode=DataGridViewTriState.True;
        foreach(DataGridViewColumn column in grid.Columns){
            int index=Array.FindIndex(keys,x=>x.Column==column.Name);
            if(column.Name=="Cached Chart"){column.HeaderText="View";continue;}
            string label=V2.ColumnLabel(k,column.Name);
            column.HeaderText=(index<0?"":(index+1)+(keys[index].Descending?"↓ ":"↑ ")+"\n")+label;
            // Fit the actual header text at the chosen Segoe UI size and DPI,
            // rather than clipping its second line in the priority columns.
            using var headerFont=new Font(grid.Font,FontStyle.Bold);
            int labelWidth=TextRenderer.MeasureText(label,headerFont).Width+18;
            column.MinimumWidth=Math.Max(column.MinimumWidth,labelWidth);
            if(column.HeaderCell.ContextMenuStrip!=null)theme.Apply(column.HeaderCell.ContextMenuStrip);
        }
    }
    void RefreshV2Theme()
    {
        v2Tabs.Invalidate();
        foreach(string k in v2Grids.Keys){
            var grid=v2Grids[k];grid.RowTemplate.Height=Math.Max(38,grid.Font.Height+14);
            v2RawGrids[k].RowTemplate.Height=Math.Max(32,grid.Font.Height+12);
            v2RawHeadings[k].ForeColor=theme.Accent;v2DetailHeadings[k].ForeColor=theme.Accent;
            V2Headers(k);PaintV2Rows(k);
        }
    }
    void RefreshV2Status()
    {
        bool historical=Backdate.Enabled(config);bool running=!historical&&(scanner?.AutoScan??config.Bool("V2","AutoScan",true));
        autoStart.Enabled=!historical&&!running;autoStop.Enabled=historical?scanner?.Cycling==true:running;
        autoState.Text=historical?"Backdate • "+Backdate.Day(config)+" • manual scans only":running?"Automatic • every 5 minutes":"Manual mode • automatic scans stopped";
        foreach(string k in v2Grids.Keys){
            var h=v2Headers[k];
            string max=config.Num(k,"MaxPrice")>0?"$"+config.Get(k,"MaxPrice"):"Any";
            string strategy=k switch {
                 "GapUp" or "GapDown"=>"Minimum opening gap "+config.Get(k,"MinMovePercent")+"%",
                "RTHBreakout"=>"Premarket high break ≥ "+config.Get(k,"MinMovePercent")+"% / volume spike "+config.Get(k,"VolumeSpikeMultiple")+"x",
                "ORB"=>"Opening range "+config.Get(k,"OpeningRangeMinutes")+"m",
                "ExtremeReversal"=>"Expansion "+config.Get(k,"MinMovePercent")+"% / pullback "+config.Get(k,"ReversalPullbackPercent")+"%",
                "VolumeBreakout"=>"Volume spike "+config.Get(k,"VolumeSpikeMultiple")+"x",
                "VWAP" or "HODLOD"=>"Minimum break "+config.Get(k,"MinMovePercent")+"%",
                "Losers"=>"Minimum decline "+config.Get(k,"MinMovePercent")+"%",
                _=>"Minimum gain "+config.Get(k,"MinGainPercent")+"%"
            };
            string summary=$"{V2.Name(k)}  |  Price ${config.Get(k,"MinPrice")} – {max}  |  {strategy}  |  Candidates {config.ScanRows(k)}\n"+
                $"Average volume {Vol(config.Num(k,"MinAverageVolume"))}  |  Today volume {Vol(config.Num(k,"MinTodayVolume"))}  |  RVOL ≥ {config.Get(k,"MinRVOL")}x  |  ATR ≥ ${config.Get(k,"MinATR")}\n"+
                $"{config.DiscoveryCode(k)}  |  {(V2.NeedsLegacyVolume(config,[k])?"1m (24h) / 5m / daily + RTH RVOL":"1m (24h) / daily • RVOL optional")}  |  {(historical?"Backdate "+Backdate.Day(config)+" | Yahoo: latest available":"Auto 5m")+(k is "ORB" or "RTHBreakout"?" | RTH signals":" | 24h data")}";
            if(h.Text!=summary)h.Text=summary;
            v2Refresh[k].Enabled=scanner?.ApiConnected==true&&!scanner.Cycling;
            string info=scanner?.Cycling==true&&scanner.CycleLists.Contains(k)?scanner.ScanProgress(k)+" • "+scanner.CycleProgress:v2ScanInfo[k];
            if(v2Status[k].Text!=info)v2Status[k].Text=info;
        }
    }
    string Qualification(string k,ScannerManager manager,BoardItem item,double? atr,V2.Signal? signal,bool completed)
    {
        var r=item.Detail.Data;
        if(item.Detail.Progress=="Subscription limit")return "Unavailable: limit";
        if(!completed&&!manager.IsAnalyzed(r.Symbol))return "Loading";
        if(config.Num(k,"MinRVOL")>0){
            if(r.Rvol==null)return "RVOL unavailable";
            if(r.Rvol<config.Num(k,"MinRVOL"))return "RVOL below filter";
        }
        if(config.Num(k,"MinATR")>0){
            if(atr==null)return "ATR unavailable";
            if(atr<config.Num(k,"MinATR"))return "ATR below filter";
        }
        if(r.Price==null)return "Current-date price unavailable";
        if(manager.HistoricalMode){
            if(r.Price<config.Num(k,"MinPrice")||(config.Num(k,"MaxPrice")>0&&r.Price>config.Num(k,"MaxPrice")))return "Price outside filter";
            if(config.Num(k,"MinTodayVolume")>0&&(r.TodayVol==null||r.TodayVol<config.Num(k,"MinTodayVolume")))return "Historical volume below/unavailable";
            if(config.Num(k,"MinAverageVolume")>0&&(r.AvgVol==null||r.AvgVol<config.Num(k,"MinAverageVolume")))return "Historical avg vol below/unavailable";
        }
        if(V2.Gap(k)){if(r.Gap==null)return "Opening gap unavailable";return (k=="GapUp"?r.Gap>=config.Num(k,"MinMovePercent"):r.Gap<=-config.Num(k,"MinMovePercent"))?"Candidate":"Gap below filter";}
        if(k=="RTHBreakout"){
            var review=manager.RthReview(r.Symbol);
            if(review?.LastCloseAt==null)return review?.Reason??"No completed RTH candles";
            if(review.RthGain==null||review.RthGain<config.Num(k,"MinGainPercent"))return "RTH gain below/unavailable";
            if(signal!=null)return "Matched";
            return review.Confirmed!=null?"Earlier confirmed breakout (not recent)":review.Reason;
        }
        if(V2.Advanced(k))return signal!=null?"Matched":"No confirmed match";
        if(k=="Losers"||k=="Gainers"){
            if(!r.Gain.HasValue)return "Gain unavailable";
            if(k=="Losers"&&r.Gain>-config.Num(k,"MinMovePercent"))return "Decline below filter";
            if(k=="Gainers"&&r.Gain<config.Num(k,"MinGainPercent"))return "Gain below filter";
        }
        return "Candidate";
    }
    void PaintV2Raw(string k,string[] symbols)
    {
        if(v2RawSymbols[k].SequenceEqual(symbols,StringComparer.OrdinalIgnoreCase))return;
        var grid=v2RawGrids[k];string? selected=grid.CurrentRow?.Cells[0].Value as string;
        int scroll=grid.FirstDisplayedScrollingRowIndex;
        v2RawSymbols[k]=symbols;
        grid.SuspendLayout();
        try{
            grid.Rows.Clear();
            for(int i=0;i<symbols.Length;i++){
                int ri=grid.Rows.Add(symbols[i],i+1);
                if(symbols[i]==selected)grid.CurrentCell=grid.Rows[ri].Cells[0];
            }
            if(scroll>=0&&scroll<grid.Rows.Count)grid.FirstDisplayedScrollingRowIndex=scroll;
        }finally{grid.ResumeLayout();}
    }
    void RenderV2(List<BoardItem> items,DateTimeOffset now)
    {
        if(v2YahooRevision!=yahoo.Revision){
            v2YahooRevision=yahoo.Revision;
            foreach(string key in v2Grids.Keys){
                var updated=v2Rows[key].Select(x=>x with {Item=x.Item with {Yahoo=Display(x.Item.Detail.Data.Symbol,now)}}).ToArray();
                if(!v2Rows[key].SequenceEqual(updated)){v2Rows[key]=updated;PaintV2Rows(key);}
            }
        }
        var manager=scanner;
        if(manager==null||!manager.ApiConnected)return;
        bool completed=!manager.Cycling&&manager.CompletedCycleId!=Guid.Empty&&manager.CompletedCycleId==manager.CycleId&&manager.CompletedCycleId!=v2Completed;
        if(!manager.Cycling&&!completed)return;
        if(completed)v2Completed=manager.CompletedCycleId;
        foreach(string k in manager.CycleLists){
            if(!manager.HasCurrentRaw(k)){
                v2RawHeadings[k].Text="IBKR raw discovery • waiting for scan response (previous list retained)";
                continue;
            }
            var symbols=manager.Raw(k);
            PaintV2Raw(k,symbols);
            v2RawHeadings[k].Text=$"IBKR {(manager.HistoricalMode?"current discovery (not historical)":"raw discovery")} • {symbols.Length} returned • {config.DiscoveryCode(k)}";
            var raw=symbols.ToHashSet(StringComparer.OrdinalIgnoreCase);
            var rows=new List<V2Item>();
            foreach(var item in items.Where(i=>raw.Contains(i.Detail.Data.Symbol))){
                var r=item.Detail.Data;var atr=manager.Atr(r.Symbol);
                V2.Signal? signal=V2.Advanced(k)?manager.Signal(k,r.Symbol,now):null;
                var range=k=="RTHBreakout"?manager.Range(r.Symbol):(null,null);
                rows.Add(new(item,atr,signal,Qualification(k,manager,item,atr,signal,completed),range.Item1,range.Item2,k=="RTHBreakout"?manager.RthReview(r.Symbol):null));
            }
            var updated=rows.ToArray();
            if(!v2Rows[k].SequenceEqual(updated)){v2Rows[k]=updated;PaintV2Rows(k);}
            int matched=rows.Count(r=>r.Qualification is "Matched" or "Candidate");
            int loading=rows.Count(r=>r.Qualification=="Loading");
            v2DetailHeadings[k].Text=$"Ticker details • {rows.Count}/{symbols.Length} shown • {loading} loading • {matched} {(V2.Advanced(k)?"matched":"candidates")}";
            if(!completed){
                v2ScanInfo[k]=$"Partial results • {rows.Count}/{raw.Count} • {manager.ScanProgress(k)}";
                continue;
            }
            string stamp=TimeZoneInfo.ConvertTime(now,TimeZoneInfo.FindSystemTimeZoneById("GMT Standard Time")).ToString("HH:mm:ss");
            v2ScanInfo[k]=$"{matched} {(V2.Advanced(k)?"qualified":"candidates")} / {raw.Count} discovered • {stamp} UK • {manager.ScanProgress(k)}";
            try{scanHistory.Write("V2ScannerCompleted",new{CycleId=v2Completed,HistoricalCutoff=manager.HistoricalMode?(DateTimeOffset?)manager.EffectiveTime:null,EnrichmentBasis="Latest available (not backdated)",Scanner=k,Raw=raw,Settings=config.Sections[k],Status=manager.ScanProgress(k),Rows=rows.Where(r=>r.Qualification is "Matched" or "Candidate").Select(r=>new {r.Item.Detail.Data,r.Item.Detail.Progress,r.Atr,r.Signal,News=r.Item.Yahoo.NewsText,Revenue=r.Item.Yahoo.Revenue,Earnings=r.Item.Yahoo.EarningsText}).ToArray(),CandidateDetails=rows.Select(r=>new {r.Item.Detail.Data,r.Item.Detail.Progress,r.Atr,r.Signal,r.Qualification,r.Rth}).ToArray()},now,backdate:manager.HistoricalMode);}
            catch(Exception ex){log.Write("WARN","V2 archive: "+ex.Message);}
        }
    }
    void AddCachedChartLink(DataGridView grid,string k)
    {
        // Append internally, then move visually before Ticker. Existing cell
        // indices, hyperlinks, clipboard columns and sort definitions survive.
        var eye=new DataGridViewTextBoxColumn{Name="Cached Chart",HeaderText="View",Width=58,MinimumWidth=58,
            AutoSizeMode=DataGridViewAutoSizeColumnMode.None,SortMode=DataGridViewColumnSortMode.NotSortable,ReadOnly=true};
        eye.DefaultCellStyle.Alignment=DataGridViewContentAlignment.MiddleCenter;
        grid.Columns.Add(eye);eye.DisplayIndex=0;
        eye.HeaderCell.ToolTipText="View locally cached OHLCV candles";
        grid.CellPainting+=(_,e)=>{
            if(e.RowIndex<0||e.ColumnIndex!=eye.Index||e.Graphics==null)return;
            e.PaintBackground(e.ClipBounds,true);
            var g=e.Graphics;var saved=g.Save();g.SmoothingMode=System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
            float x=e.CellBounds.Left+e.CellBounds.Width/2f,y=e.CellBounds.Top+e.CellBounds.Height/2f;
            using var pen=new Pen(theme.Accent,1.7f);
            using var path=new System.Drawing.Drawing2D.GraphicsPath();
            path.AddBezier(x-10,y,x-4,y-8,x+4,y-8,x+10,y);path.AddBezier(x+10,y,x+4,y+8,x-4,y+8,x-10,y);
            g.DrawPath(pen,path);g.DrawEllipse(pen,x-3,y-3,6,6);g.Restore(saved);
            e.Handled=true;
        };
        grid.CellMouseEnter+=(_,e)=>{if(e.RowIndex>=0&&e.ColumnIndex==eye.Index)grid.Cursor=Cursors.Hand;};
        // Mouse click once; double-click must not create two windows.
        grid.CellMouseClick+=(_,e)=>{if(e.Button==MouseButtons.Left&&e.RowIndex>=0&&e.ColumnIndex==eye.Index)OpenCachedChart(k,grid.Rows[e.RowIndex]);};
        grid.KeyDown+=(_,e)=>{if(grid.CurrentCell?.ColumnIndex==eye.Index&&(e.KeyCode is Keys.Enter or Keys.Space)&&grid.CurrentRow!=null){OpenCachedChart(k,grid.CurrentRow);e.Handled=true;e.SuppressKeyPress=true;}};
        grid.ContextMenuStrip?.Items.Add("Open MainChart",null,(_,_)=>{if(grid.CurrentRow?.Tag is V2Item item)OpenMainChart(item.Item.Detail.Data.Symbol);});
        grid.ContextMenuStrip?.Items.Add("View cached candle chart",null,(_,_)=>{if(grid.CurrentRow!=null)OpenCachedChart(k,grid.CurrentRow);});
    }
    readonly Dictionary<(string Tab,string Symbol,DateTime Date,bool Historical),CachedCandleChartForm> openCandleCharts=new();
    void OpenCachedChart(string k,DataGridViewRow row)
    {
        if(row.Tag is not V2Item item||scanner is not { } manager)return;
        string symbol=item.Item.Detail.Data.Symbol;bool historical=manager.HistoricalMode;
        var cutoff=manager.EffectiveTime;var key=(k,symbol,MarketMath.ET(cutoff).Date,historical);
        if(openCandleCharts.TryGetValue(key,out var existing)&&!existing.IsDisposed){existing.Activate();return;}
        try{
            if(manager.ReadCachedChart(k,symbol,cutoff) is not { } data){MessageBox.Show(this,"No unambiguous cached contract for this ticker.","Cached candle viewer");return;}
            var frame=new CachedCandleChartForm(symbol,V2.Name(k),data,
                ()=>ReferenceEquals(scanner,manager)&&manager.HistoricalMode==historical&&(!historical||manager.EffectiveTime==cutoff)
                    ?manager.ReadCachedChart(k,symbol,historical?cutoff:DateTimeOffset.UtcNow):null,
                config.Int("ORB","OpeningRangeMinutes",5),item.Signal);
            openCandleCharts[key]=frame;
            frame.FormClosed+=(_,_)=>openCandleCharts.Remove(key);
            frame.Show(this);
        }catch(Exception ex){log.Write("WARN","Cached chart "+symbol+": "+ex.Message);MessageBox.Show(this,ex.Message,"Cached candle viewer");}
    }
    void PaintV2Rows(string k)
    {
        var grid=v2Grids[k];if(!v2Rows.TryGetValue(k,out var records)||!v2Sort.TryGetValue(k,out var keys))return;
        var selected=grid.CurrentRow?.Cells[0].Value as string;int scroll=grid.FirstDisplayedScrollingRowIndex;
        grid.SuspendLayout();
        try{
            grid.Rows.Clear();
            foreach(var item in BoardSort.Apply(records,keys,V2Value)){
                var r=item.Item.Detail.Data;var y=item.Item.Yahoo;var sig=item.Signal;
                int index=grid.Rows.Add(r.Symbol,y.NewsText,y.RevenueText,y.EarningsText,Number(r.Gain,Signed),Number(r.Price,"0.00"),Number(r.Gap,Signed),Vol(r.TodayVol),Vol(r.AvgVol),Number(r.Rvol,"0.00"),Number(item.Atr,"0.00"),Number(r.M5,Signed),Number(r.M15,Signed),Number(r.M30,Signed),item.Item.Detail.Progress);
                var row=grid.Rows[index];row.Height=grid.RowTemplate.Height;row.Tag=item;StyleYahoo(row,y);
                row.Cells["Cached Chart"].ToolTipText="Open cached candle chart (no additional IBKR requests)";
                row.Cells["Qualification"].Value=item.Qualification;
                row.Cells["Qualification"].Style.ForeColor=item.Qualification is "Matched" or "Candidate"?theme.Positive:item.Qualification=="Loading"?theme.Warning:theme.Text;
                if(grid.Columns.Contains("PMH")){row.Cells["PMH"].Value=Number(item.PMH,"0.00");row.Cells["PML"].Value=Number(item.PML,"0.00");}
                if(grid.Columns.Contains("Side")){row.Cells["Side"].Value=sig?.Side;row.Cells["Strength %"].Value=Number(item.Rth?.Distance??sig?.Strength,item.Rth==null?"0.00":Signed);row.Cells["Level"].Value=Number(item.PMH??sig?.Level,"0.00");row.Cells["Volume Spike"].Value=Number(sig?.VolumeSpike??item.Rth?.VolumeSpike,"0.00");row.Cells["Signal UK"].Value=sig==null?"N/A":TimeZoneInfo.ConvertTime(sig.At,TimeZoneInfo.FindSystemTimeZoneById("GMT Standard Time")).ToString("HH:mm");row.Cells["Side"].Style.ForeColor=sig==null?theme.Text:sig.Side=="Long"?theme.Positive:theme.Negative;}
                if(grid.Columns.Contains("Signal Break %")){row.Cells["Signal Break %"].Value=Number(sig?.Strength,"0.00");row.Cells["Strength %"].Style.ForeColor=item.Rth?.Distance>0?theme.Positive:item.Rth?.Distance<0?theme.Negative:theme.Text;row.Cells["Volume Spike"].ToolTipText=sig!=null?"Confirmed signal volume":item.Rth?.AttemptAt!=null?"Latest attempted crossing volume":"Latest completed minute volume";row.Cells["Qualification"].ToolTipText=item.Rth?.Reason??"";}
                foreach(string col in new[]{"Gain %","Gap %","5m %","15m %","30m %"})if(double.TryParse(Convert.ToString(row.Cells[col].Value),NumberStyles.Float,CultureInfo.InvariantCulture,out var d))row.Cells[col].Style.ForeColor=d>0?theme.Positive:d<0?theme.Negative:theme.Text;
                if(r.Symbol==selected)grid.CurrentCell=row.Cells[0];
            }
            if(scroll>=0&&scroll<grid.Rows.Count)grid.FirstDisplayedScrollingRowIndex=scroll;
        }finally{grid.ResumeLayout();}
    }
}

