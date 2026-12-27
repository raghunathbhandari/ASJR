using System.Globalization;
namespace ASJR.Scanner;
internal sealed partial class MainForm
{
    readonly TabControl v2Tabs=new(){Dock=DockStyle.Fill,Padding=new Point(16,9),SizeMode=TabSizeMode.Normal,DrawMode=TabDrawMode.OwnerDrawFixed};
    readonly Dictionary<string,DataGridView> v2Grids=new();
    readonly Dictionary<string,Label> v2Headers=new(),v2Status=new();
    readonly Dictionary<string,Button> v2Refresh=new();
    readonly Dictionary<string,SortKey[]> v2Sort=new();
    readonly Dictionary<string,V2Item[]> v2Rows=new();
    readonly Dictionary<string,string> v2ScanInfo=new();
    readonly Button autoStart=new(){Text="Start Auto Scan",AutoSize=true,Height=38},autoStop=new(){Text="Stop Auto Scan",AutoSize=true,Height=38};
    readonly Label autoState=new(){AutoSize=true,Padding=new Padding(8,10,0,0)};
    Control? legacyBody,v2Body;
    Guid v2Completed;
    int v2YahooRevision=-1;
    sealed record V2Item(BoardItem Item,double? Atr,V2.Signal? Signal);
    static IComparable? V2Value(V2Item x,string col)=>col switch {
        "ATR"=>x.Atr,"Strength %"=>x.Signal?.Strength,"Level"=>x.Signal?.Level,"Side"=>x.Signal?.Side,"Volume Spike"=>x.Signal?.VolumeSpike,"Signal UK"=>x.Signal?.At.UtcDateTime,
        _=>BoardValue(x.Item,col)
    };
    void BuildV2(Control legacy)
    {
        legacyBody=legacy;legacy.Visible=false;Controls.Add(legacy);
        var body=new Panel{Dock=DockStyle.Fill,Padding=new Padding(12,8,12,8)};v2Body=body;
        var toolbar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=54,WrapContents=false,Padding=new Padding(0,4,0,4)};
        toolbar.Controls.AddRange([autoStart,autoStop,autoState]);
        autoStart.Click+=(_,_)=>SetAuto(true);autoStop.Click+=(_,_)=>SetAuto(false);
        v2Tabs.DrawItem+=(_,e)=>{
            string name=v2Tabs.TabPages[e.Index].Text;
            using var fill=new SolidBrush(e.Index==v2Tabs.SelectedIndex?theme.Header:theme.Surface);
            e.Graphics.FillRectangle(fill,e.Bounds);
            TextRenderer.DrawText(e.Graphics,name,Font,e.Bounds,e.Index==v2Tabs.SelectedIndex?theme.Accent:theme.Text,TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter);
        };
        foreach(string key in V2.Lists){
            string k=key;
            var page=new TabPage(V2.Name(k)){Padding=new Padding(12)};
            var grid=NewGrid();v2Grids[k]=grid;
            grid.RowTemplate.Height=38;
            typeof(DataGridView).GetProperty("DoubleBuffered",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic)?.SetValue(grid,true);
            AddColumns(grid,[("Ticker",82),("News Sentiment",112),("Rev YoY %",90),("Earnings",155),("Gain %",84),("Price",85),("Gap %",82),("Today Vol",90),("Avg Vol",90),("RVOL",72),("ATR",72),("5m %",76),("15m %",76),("30m %",76),("Data / Progress",155)]);
            if(V2.Advanced(k))AddColumns(grid,[("Side",80),("Strength %",100),("Level",85),("Volume Spike",100),("Signal UK",100)]);
            // Keep Ticker/News/Financial/Earnings internal indices identical to V1;
            // only display order changes when sorting.
            grid.CellDoubleClick+=(_,e)=>OpenDataLink(grid,e);AddCopyMenu(grid,false);
            var header=new Label{Dock=DockStyle.Top,Height=90,Padding=new Padding(4,6,4,6),TextAlign=ContentAlignment.MiddleLeft};v2Headers[k]=header;
            var actions=new FlowLayoutPanel{Dock=DockStyle.Top,Height=48,WrapContents=false};
            var refresh=new Button{Text="Refresh",AutoSize=true,Height=38};v2Refresh[k]=refresh;
            var settings=new Button{Text=V2.Name(k)+" Settings",AutoSize=true,Height=38};
            refresh.Click+=(_,_)=>{if(scanner?.Rescan(k)==true){log.Write("INFO","Manual scanner: "+V2.Name(k));RefreshV2Status();}};
            settings.Click+=(_,_)=>EditV2Settings(k);
            var info=new Label{AutoSize=true,Padding=new Padding(8,10,0,0)};v2Status[k]=info;
            actions.Controls.AddRange([refresh,settings,info]);
            page.Controls.Add(grid);page.Controls.Add(header);page.Controls.Add(actions);v2Tabs.TabPages.Add(page);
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
    SortKey[] V2Defaults(string k)=>V2.Defaults(k);
    void LoadV2Sorts()
    {
        foreach(var (k,grid) in v2Grids){
            v2Sort[k]=BoardSort.Parse(config.Get(k,"Sort"),V2Defaults(k),grid.Columns.Cast<DataGridViewColumn>().Where(c=>Sortable(c.Name)).Select(c=>c.Name));
            V2Headers(k);PaintV2Rows(k);
        }
    }
    void ConfigureV2Sort(string k)
    {
        var grid=v2Grids[k];
        foreach(DataGridViewColumn col in grid.Columns){
            if(!Sortable(col.Name))continue;
            string field=col.Name;
            var context=new ContextMenuStrip();
            for(int i=0;i<3;i++){int priority=i;context.Items.Add("Set sort priority "+(i+1),null,(_,_)=>SaveV2Sort(k,BoardSort.Assign(v2Sort[k],new(field,DefaultDescending(field)),priority)));}
            context.Items.Add("Reverse sort direction",null,(_,_)=>{int index=Array.FindIndex(v2Sort[k],x=>x.Column==field);if(index>=0)SaveV2Sort(k,BoardSort.Reverse(v2Sort[k],index));});
            context.Items.Add("Restore defaults",null,(_,_)=>SaveV2Sort(k,V2Defaults(k)));
            col.HeaderCell.ContextMenuStrip=context;
        }
        grid.ColumnHeaderMouseClick+=(_,e)=>{
            if(e.Button!=MouseButtons.Left||e.ColumnIndex<0)return;
            var name=grid.Columns[e.ColumnIndex].Name;if(!Sortable(name))return;
            var keys=v2Sort[k];int index=Array.FindIndex(keys,s=>s.Column==name);
            SaveV2Sort(k,(ModifierKeys&Keys.Shift)==Keys.Shift
                ?index>=0?BoardSort.Reverse(keys,index):BoardSort.Assign(keys,new(name,DefaultDescending(name)),2)
                :index==0?BoardSort.Reverse(keys,0):BoardSort.Promote(keys,new(name,DefaultDescending(name))));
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
        grid.Columns["Ticker"]!.DisplayIndex=0;
        int next=1;
        foreach(var key in keys.Where(x=>x.Column!="Ticker"))grid.Columns[key.Column]!.DisplayIndex=next++;
        grid.ColumnHeadersHeight=Math.Max(54,grid.Font.Height*2+12);
        grid.ColumnHeadersDefaultCellStyle.WrapMode=DataGridViewTriState.True;
        foreach(DataGridViewColumn column in grid.Columns){
            int index=Array.FindIndex(keys,x=>x.Column==column.Name);
            column.HeaderText=(index<0?"":(index+1)+(keys[index].Descending?"↓ ":"↑ "))+(column.Name=="News Sentiment"?"News":column.Name);
            if(column.HeaderCell.ContextMenuStrip!=null)theme.Apply(column.HeaderCell.ContextMenuStrip);
        }
    }
    void RefreshV2Theme()
    {
        v2Tabs.Invalidate();
        foreach(string k in v2Grids.Keys){
            var grid=v2Grids[k];grid.RowTemplate.Height=Math.Max(38,grid.Font.Height+14);
            V2Headers(k);PaintV2Rows(k);
        }
    }
    void RefreshV2Status()
    {
        bool running=scanner?.AutoScan??config.Bool("V2","AutoScan",true);
        autoStart.Enabled=!running;autoStop.Enabled=running;
        autoState.Text=running?"Automatic • every 5 minutes":"Manual mode • automatic scans stopped";
        foreach(string k in v2Grids.Keys){
            var h=v2Headers[k];
            string max=config.Num(k,"MaxPrice")>0?"$"+config.Get(k,"MaxPrice"):"Any";
            string strategy=k switch {
                "ORB"=>"Opening range "+config.Get(k,"OpeningRangeMinutes")+"m",
                "ExtremeReversal"=>"Expansion "+config.Get(k,"MinMovePercent")+"% / pullback "+config.Get(k,"ReversalPullbackPercent")+"%",
                "VolumeBreakout"=>"Volume spike "+config.Get(k,"VolumeSpikeMultiple")+"x",
                "VWAP" or "HODLOD"=>"Minimum break "+config.Get(k,"MinMovePercent")+"%",
                "Losers"=>"Minimum decline "+config.Get(k,"MinMovePercent")+"%",
                _=>"Minimum gain "+config.Get(k,"MinGainPercent")+"%"
            };
            string summary=$"{V2.Name(k)}  |  Price ${config.Get(k,"MinPrice")} – {max}  |  {strategy}  |  Candidates {config.ScanRows(k)}\n"+
                $"Average volume {Vol(config.Num(k,"MinAverageVolume"))}  |  Today volume {Vol(config.Num(k,"MinTodayVolume"))}  |  RVOL ≥ {config.Get(k,"MinRVOL")}x  |  ATR ≥ ${config.Get(k,"MinATR")}\n"+
                $"{config.DiscoveryCode(k)}  |  1m / 5m / daily  |  5 sessions + 30 daily  |  Auto 5m";
            if(h.Text!=summary)h.Text=summary;
            v2Refresh[k].Enabled=scanner?.ApiConnected==true&&!scanner.Cycling;
            string info=scanner?.Cycling==true&&scanner.CycleLists.Contains(k)?scanner.ScanProgress(k)+" • "+scanner.CycleProgress:v2ScanInfo[k];
            if(v2Status[k].Text!=info)v2Status[k].Text=info;
        }
    }
    void RenderV2(List<BoardItem> items,DateTimeOffset now)
    {
        if(v2YahooRevision!=yahoo.Revision){
            v2YahooRevision=yahoo.Revision;
            foreach(string key in v2Grids.Keys){v2Rows[key]=v2Rows[key].Select(x=>x with {Item=x.Item with {Yahoo=Display(x.Item.Detail.Data.Symbol,now)}}).ToArray();PaintV2Rows(key);}
        }
        var manager=scanner;
        if(manager==null||!manager.ApiConnected||manager.Cycling||manager.CompletedCycleId==Guid.Empty||manager.CompletedCycleId==v2Completed)return;
        v2Completed=manager.CompletedCycleId;
        foreach(string k in manager.CycleLists){
            var raw=manager.Raw(k).ToHashSet(StringComparer.OrdinalIgnoreCase);
            var rows=new List<V2Item>();
            foreach(var item in items.Where(i=>raw.Contains(i.Detail.Data.Symbol))){
                var d=item.Detail;var r=d.Data;var atr=manager.Atr(r.Symbol);
                if(config.Num(k,"MinRVOL")>0&&(r.Rvol==null||r.Rvol<config.Num(k,"MinRVOL")))continue;
                if(config.Num(k,"MinATR")>0&&(atr==null||atr<config.Num(k,"MinATR")))continue;
                V2.Signal? signal=V2.Advanced(k)?manager.Signal(k,r.Symbol,now):null;
                if(V2.Advanced(k)&&signal==null)continue;
                if(k=="Losers"&&r.Gain.HasValue&&r.Gain>-config.Num(k,"MinMovePercent"))continue;
                if(k=="Gainers"&&r.Gain.HasValue&&r.Gain<config.Num(k,"MinGainPercent"))continue;
                rows.Add(new(item,atr,signal));
            }
            v2Rows[k]=rows.ToArray();PaintV2Rows(k);
            string stamp=TimeZoneInfo.ConvertTime(now,TimeZoneInfo.FindSystemTimeZoneById("GMT Standard Time")).ToString("HH:mm:ss");
            v2ScanInfo[k]=$"{rows.Count} {(V2.Advanced(k)?"qualified":"candidates")} / {raw.Count} discovered • {stamp} UK • {manager.ScanProgress(k)}";
            try{scanHistory.Write("V2ScannerCompleted",new{CycleId=v2Completed,Scanner=k,Raw=raw,Settings=config.Sections[k],Status=manager.ScanProgress(k),Rows=rows.Select(r=>new {r.Item.Detail.Data,r.Item.Detail.Progress,r.Atr,r.Signal,News=r.Item.Yahoo.NewsText,Revenue=r.Item.Yahoo.Revenue,Earnings=r.Item.Yahoo.EarningsText}).ToArray()},now);}
            catch(Exception ex){log.Write("WARN","V2 archive: "+ex.Message);}
        }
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
                var row=grid.Rows[index];row.Height=grid.RowTemplate.Height;StyleYahoo(row,y);
                if(grid.Columns.Contains("Side")){row.Cells["Side"].Value=sig?.Side;row.Cells["Strength %"].Value=Number(sig?.Strength,"0.00");row.Cells["Level"].Value=Number(sig?.Level,"0.00");row.Cells["Volume Spike"].Value=Number(sig?.VolumeSpike,"0.00");row.Cells["Signal UK"].Value=sig==null?"N/A":TimeZoneInfo.ConvertTime(sig.At,TimeZoneInfo.FindSystemTimeZoneById("GMT Standard Time")).ToString("HH:mm");row.Cells["Side"].Style.ForeColor=sig?.Side=="Long"?theme.Positive:theme.Negative;}
                foreach(string col in new[]{"Gain %","Gap %","5m %","15m %","30m %"})if(double.TryParse(Convert.ToString(row.Cells[col].Value),NumberStyles.Float,CultureInfo.InvariantCulture,out var d))row.Cells[col].Style.ForeColor=d>0?theme.Positive:d<0?theme.Negative:theme.Text;
                if(r.Symbol==selected)grid.CurrentCell=row.Cells[0];
            }
            if(scroll>=0&&scroll<grid.Rows.Count)grid.FirstDisplayedScrollingRowIndex=scroll;
        }finally{grid.ResumeLayout();}
    }
}
