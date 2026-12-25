using System.Globalization;
namespace ASJR.Scanner;
internal sealed class MainForm : Form
{
    ScannerTheme theme=ScannerTheme.Get("Monk");
    readonly AppLog log;
    LogForm? logForm;
    readonly Dictionary<string,ToolStripMenuItem> themeChoices=new();
    readonly string home=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ASJR","MomentumScanner");
    string ConfigPath=>Path.Combine(home,"ASJR.ini");
    Ini config=null!;
    ScannerManager? scanner;
    readonly Enrichment enrichment=new();
    readonly DataGridView rawGrid=NewGrid(),dataGrid=NewGrid();
    readonly Label rawHeading=new(){Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleLeft,AutoEllipsis=true};
    readonly Label detailHeading=new(){Dock=DockStyle.Top,Height=30,TextAlign=ContentAlignment.MiddleLeft,AutoEllipsis=true};
    readonly Button rescanButton=new(){Text="Rescan now",Dock=DockStyle.Right,Width=116,Enabled=false};
    readonly StatusStrip footer=new(){Dock=DockStyle.Bottom,SizingGrip=false,ShowItemToolTips=true};
    readonly ToolStripStatusLabel status=new(){Spring=true,TextAlign=ContentAlignment.MiddleLeft};
    readonly ToolStripStatusLabel logsLink=new(){Text="View Logs",IsLink=true};
    readonly ToolStripMenuItem ibIndicator=new(){Alignment=ToolStripItemAlignment.Right,ToolTipText="Click to view IBKR connection logs"};
    readonly System.Windows.Forms.Timer timer=new(){Interval=500};
    DateTimeOffset nextRender=DateTimeOffset.MinValue;
    int renderedRevision=-1;
    string rawSignature="";
    readonly MenuStrip menu=new(){ShowItemToolTips=true};
    public MainForm()
    {
        Text="ASJR Trading — Momentum Scanner V1";Width=1450;Height=980;MinimumSize=new Size(900,640);
        WindowState=FormWindowState.Maximized;Font=new Font("Segoe UI",9);
        Directory.CreateDirectory(home);log=new AppLog(home);log.Write("INFO","ASJR Momentum Scanner started");
        if(!File.Exists(ConfigPath))File.Copy(Path.Combine(AppContext.BaseDirectory,"ASJR.ini"),ConfigPath);
        try{
            config=Ini.Load(ConfigPath);
            if(config.UpgradeDiscovery()){var backup=ConfigPath+".legacy";if(!File.Exists(backup))File.Copy(ConfigPath,backup);config.Validate();config.Save(ConfigPath);log.Write("INFO","Added Discovery configuration; previous INI backed up.");}
            config.Validate();
        }catch(Exception ex){config=Ini.Load(Path.Combine(AppContext.BaseDirectory,"ASJR.ini"));config.Validate();log.Write("ERROR","Saved settings invalid: "+ex.Message);}
        EnsureThemeSetting();theme=ScannerTheme.Get(config.Get("UI","Theme","Monk"));
        var file=new ToolStripMenuItem("File");file.DropDownItems.Add("Open settings folder",null,(_,_)=>System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(home){UseShellExecute=true}));file.DropDownItems.Add("Exit",null,(_,_)=>Close());
        var connection=new ToolStripMenuItem("Connection");connection.DropDownItems.Add("Start / Check Connection",null,(_,_)=>Connect());connection.DropDownItems.Add("Disconnect",null,(_,_)=>Disconnect());
        var settings=new ToolStripMenuItem("Setup",null,(_,_)=>Setup());
        var help=new ToolStripMenuItem("Help");help.DropDownItems.Add("About",null,(_,_)=>MessageBox.Show(this,"ASJR Momentum Scanner V1\nWatchlist discovery only. No orders.\nN/A = unavailable or insufficient current-session data.\nConfig: "+ConfigPath));
        connection.DropDownItems.Add("View Connection Logs",null,(_,_)=>ShowLogs());
        var logs=new ToolStripMenuItem("Logs",null,(_,_)=>ShowLogs());
        var themes=new ToolStripMenuItem("Theme");
        foreach(var name in ScannerTheme.Names){var item=new ToolStripMenuItem(name);item.Click+=(_,_)=>ChangeTheme(name);themeChoices[name]=item;themes.DropDownItems.Add(item);}
        ibIndicator.Click+=(_,_)=>ShowLogs();
        menu.Items.AddRange([file,connection,settings,logs,themes,help,ibIndicator]);MainMenuStrip=menu;
        logsLink.Click+=(_,_)=>ShowLogs();footer.Items.AddRange([status,logsLink]);
        var body=new TableLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(8),ColumnCount=1,RowCount=2};
        body.RowStyles.Add(new RowStyle(SizeType.Percent,38));body.RowStyles.Add(new RowStyle(SizeType.Percent,62));
        var rawPanel=new Panel{Dock=DockStyle.Fill,Padding=new Padding(5)};
        var rawHeader=new Panel{Dock=DockStyle.Top,Height=36};
        rawHeading.Font=new Font(Font,FontStyle.Bold);
        rawHeader.Controls.Add(rawHeading);rawHeader.Controls.Add(rescanButton);
        AddColumns(rawGrid,[("Rank",35),("Top Gainers",150),("Most Active",150)]);
        rawGrid.CellDoubleClick+=(_,ev)=>{if(ev.RowIndex>=0 && ev.ColumnIndex is 1 or 2 && rawGrid.Rows[ev.RowIndex].Cells[ev.ColumnIndex].Value is string symbol && symbol.Length>0)Clipboard.SetText(symbol);};
        rawPanel.Controls.Add(rawGrid);rawPanel.Controls.Add(rawHeader);
        var detailPanel=new Panel{Dock=DockStyle.Fill,Padding=new Padding(5)};
        detailHeading.Font=new Font(Font,FontStyle.Bold);
        AddColumns(dataGrid,[("Ticker",76),("Source",100),("Gain %",65),("Price",72),("Today Δ $",75),("Gap %",65),("5m %",62),("15m %",62),("30m %",62),("Today Vol",82),("Avg Vol",82),("RVOL",62),("News /10",60),("Rev YoY %",70),("Data / Progress",145)]);
        dataGrid.CellDoubleClick+=(_,ev)=>{if(ev.RowIndex>=0 && dataGrid.Rows[ev.RowIndex].Cells[0].Value is string symbol && symbol.Length>0)Clipboard.SetText(symbol);};
        detailPanel.Controls.Add(dataGrid);detailPanel.Controls.Add(detailHeading);
        body.Controls.Add(rawPanel,0,0);body.Controls.Add(detailPanel,0,1);
        rescanButton.Click+=(_,_)=>{if(scanner?.Rescan()==true){Render();RefreshStatus();}};
        Controls.Add(body);Controls.Add(footer);Controls.Add(menu);ApplyTheme();RefreshStatus();
        timer.Tick+=(_,_)=>{
            scanner?.Pump();
            if(DateTimeOffset.UtcNow>=nextRender || (scanner?.Revision??-1)!=renderedRevision){Render();nextRender=DateTimeOffset.UtcNow.AddSeconds(config.Int("General","RefreshInterval",30));}
            RefreshStatus();
        };
        Shown+=(_,_)=>{Render();timer.Start();if(config.Bool("Connection","AutoConnect"))Connect();else log.Write("INFO","AutoConnect disabled; use Connection menu.");};
        FormClosed+=(_,_)=>{timer.Dispose();scanner?.Dispose();log.Write("INFO","Application closed.");};
    }
    static DataGridView NewGrid()=>new(){Dock=DockStyle.Fill,BorderStyle=BorderStyle.None,ReadOnly=true,AllowUserToAddRows=false,AllowUserToDeleteRows=false,AllowUserToResizeRows=false,RowHeadersVisible=false,SelectionMode=DataGridViewSelectionMode.FullRowSelect,MultiSelect=false,AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill,EnableHeadersVisualStyles=false,RowTemplate={Height=23}};
    static void AddColumns(DataGridView grid,(string Name,int Weight)[] columns){foreach(var column in columns){int ci=grid.Columns.Add(column.Name,column.Name);grid.Columns[ci].FillWeight=column.Weight;grid.Columns[ci].SortMode=DataGridViewColumnSortMode.NotSortable;}}
    void EnsureThemeSetting(){if(!config.Sections.TryGetValue("UI",out var section))config.Sections["UI"]=section=new(StringComparer.OrdinalIgnoreCase);if(!section.ContainsKey("Theme"))section["Theme"]="Monk";}
    void ChangeTheme(string name)
    {
        EnsureThemeSetting();config.Sections["UI"]["Theme"]=name;theme=ScannerTheme.Get(name);
        try{config.Save(ConfigPath);log.Write("INFO","Theme changed to "+theme.Name);}catch(Exception ex){log.Write("ERROR","Theme save failed: "+ex.Message);}
        ApplyTheme();Render();
    }
    void ApplyTheme(){theme.Apply(this);rawHeading.ForeColor=theme.Accent;detailHeading.ForeColor=theme.Accent;foreach(var choice in themeChoices)choice.Value.Checked=choice.Key==theme.Name;logsLink.LinkColor=theme.Accent;logsLink.ActiveLinkColor=theme.Accent;logsLink.VisitedLinkColor=theme.Accent;if(logForm is {IsDisposed:false})theme.Apply(logForm);RefreshStatus();}
    void ShowLogs(){if(logForm is {IsDisposed:false}){logForm.Activate();return;}logForm=new LogForm(log,theme);logForm.Show(this);}
    void RefreshStatus()
    {
        string state=scanner?.ConnectionState??"DISCONNECTED";
        string display=state=="FAILED" && scanner?.PortReachable==true?"PORT OPEN / API FAILED":state;
        ibIndicator.Text=$"● IBKR :{config.Int("Connection","Port")}  {display}";
        ibIndicator.ForeColor=state=="CONNECTED"?theme.Positive:(state is "CONNECTING" or "PORT OPEN" or "HANDSHAKE" or "DEGRADED" || display=="PORT OPEN / API FAILED")?theme.Warning:theme.Negative;
        ibIndicator.ToolTipText=$"{config.Get("Connection","Host")}:{config.Int("Connection","Port")} — click to view logs";
        status.Text=(scanner?.Status??"Disconnected — use Connection → Start / Check Connection")+(string.IsNullOrWhiteSpace(scanner?.LastError)?"":" | "+scanner!.LastError);
        rescanButton.Enabled=scanner?.ApiConnected==true && !scanner.Cycling;
        var cycle=scanner?.CycleProgress??"Disconnected";
        var data=scanner?.DataProgress??"Waiting for connection";
        string candle=data.Contains("No current-session candles found")?" • No current-session candles found":"";
        rawHeading.Text=$"Scanner results  |  Gainers: {scanner?.ScanProgress("Gainers")??"Waiting"}  |  Most Active: {scanner?.ScanProgress("MostActive")??"Waiting"}  |  {cycle}"+candle;
        detailHeading.Text="Ticker details  |  "+data;
        rawHeading.ForeColor=state=="CONNECTED"?(scanner?.Cycling==true?theme.Warning:theme.Positive):theme.Accent;
        detailHeading.ForeColor=data.Contains("No current-session")?theme.Warning:theme.Accent;
    }
    void Connect(){scanner?.Dispose();scanner=new(config,home,log);nextRender=DateTimeOffset.MinValue;Render();RefreshStatus();}
    void Disconnect(){scanner?.Dispose();scanner=null;log.Write("INFO","Disconnected by user.");Render();RefreshStatus();}
    void Setup(){using var form=new SetupForm(config);theme.Apply(form);if(form.ShowDialog(this)==DialogResult.OK && form.Result!=null){
        try{form.Result.Save(ConfigPath);config=form.Result;EnsureThemeSetting();theme=ScannerTheme.Get(config.Get("UI","Theme","Monk"));ApplyTheme();log.Write("INFO","Setup saved.");bool reconnect=scanner!=null || config.Bool("Connection","AutoConnect");Disconnect();if(reconnect)Connect();else Render();}
        catch(Exception ex){MessageBox.Show(this,ex.Message,"Save failed");}
    }}
    static string Number(double? n,string fmt)=>n?.ToString(fmt,CultureInfo.InvariantCulture)??"N/A";
    static string Vol(double? v)=>v is null?"N/A":v>=1e6?Number(v/1e6,"0.00")+"M":v>=1e3?Number(v/1e3,"0.0")+"K":Number(v,"0");
    static readonly string Signed="+0.00;-0.00;0.00";
    void Render()
    {
        renderedRevision=scanner?.Revision??-1;
        var gainers=scanner?.Raw("Gainers")??[];var active=scanner?.Raw("MostActive")??[];
        string signature=string.Join(",",gainers)+"|"+string.Join(",",active);
        if(rawSignature!=signature){
            rawSignature=signature;rawGrid.Rows.Clear();
            for(int i=0;i<Math.Max(gainers.Length,active.Length);i++)rawGrid.Rows.Add(i+1,i<gainers.Length?gainers[i]:"",i<active.Length?active[i]:"");
        }
        rawGrid.Columns[1].HeaderText="Top Gainers — "+config.DiscoveryCode("Gainers");
        rawGrid.Columns[2].HeaderText="Most Active — "+config.DiscoveryCode("MostActive");
        var now=DateTimeOffset.UtcNow;
        try{enrichment.Reload(Path.GetFullPath(Path.Combine(home,config.Get("Enrichment","File","enrichment.json"))));}catch{}
        string? selected=dataGrid.CurrentRow?.Cells[0].Value as string;
        int scroll=dataGrid.FirstDisplayedScrollingRowIndex;
        dataGrid.Columns["RVOL"]!.Visible=config.Bool("Volume","ShowRelativeVolume",true);
        dataGrid.Rows.Clear();
        foreach(var detail in scanner?.Details()??[]){
            var r=detail.Data;var e=enrichment.Find(r.Symbol);
            var news=e?.NewsScore is >=0 and <=10 && !string.IsNullOrWhiteSpace(e.NewsSource) && Enrichment.Fresh(e.NewsAt,now,TimeSpan.FromHours(config.Int("Enrichment","MaxNewsAgeHours",24)))?e.NewsScore:null;
            var rev=e?.RevenueGrowth!=null && !string.IsNullOrWhiteSpace(e.RevenueSource) && Enrichment.Fresh(e.RevenueAt,now,TimeSpan.FromDays(config.Int("Enrichment","MaxRevenueAgeDays",180)))?e.RevenueGrowth:null;
            int i=dataGrid.Rows.Add(r.Symbol,detail.Source,Number(r.Gain,Signed),Number(r.Price,"0.00"),Number(r.Change,Signed),Number(r.Gap,Signed),Number(r.M5,Signed),Number(r.M15,Signed),Number(r.M30,Signed),Vol(r.TodayVol),Vol(r.AvgVol),Number(r.Rvol,"0.00"),Number(news,"0.0"),Number(rev,Signed),detail.Progress);
            var row=dataGrid.Rows[i];
            foreach(var col in new[]{2,4,5,6,7,8,13})if(double.TryParse(Convert.ToString(row.Cells[col].Value),NumberStyles.Float,CultureInfo.InvariantCulture,out var v))row.Cells[col].Style.ForeColor=v>0?theme.Positive:v<0?theme.Negative:theme.Text;
            if(news.HasValue)row.Cells[12].ToolTipText=e!.NewsSource+" | "+e.NewsAt?.ToString("u");
            if(rev.HasValue)row.Cells[13].ToolTipText=e!.RevenueSource+" | "+e.RevenueAt?.ToString("u");
            if(r.Symbol==selected)dataGrid.CurrentCell=row.Cells[0];
        }
        if(scroll>=0 && scroll<dataGrid.Rows.Count)dataGrid.FirstDisplayedScrollingRowIndex=scroll;
    }
}
