using System.Globalization;
namespace ASJR.Scanner;
internal sealed partial class MainForm : Form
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
    readonly YahooWorker yahoo;
    readonly ScanHistory scanHistory;
    Guid lastArchivedCycle;
    Guid lastYahooCompletedCycle;
    DateTimeOffset nextArchiveRetry=DateTimeOffset.MinValue;
    string[] lastWatchlist=[];
    string[] yahooSymbols=[];
    int renderedYahooRevision=-1;
    string WatchlistPath=>Path.Combine(home,"last-watchlist.txt");
    readonly DataGridView rawGrid=NewGrid(),dataGrid=NewGrid(),momentumGrid=NewGrid();
    static readonly SortKey[] DefaultDetailSort=[new("Gap %",true),new("News Sentiment",true),new("Today Vol",true)];
    static readonly SortKey[] DefaultMomentumSort=[new("Score",true),new("15m %",true),new("RVOL",true)];
    SortKey[] detailSort=(SortKey[])DefaultDetailSort.Clone(),momentumSort=(SortKey[])DefaultMomentumSort.Clone();
    readonly Label rawHeading=new(){Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleLeft,AutoEllipsis=true};
    readonly Label detailHeading=new(){Dock=DockStyle.Top,Height=38,TextAlign=ContentAlignment.MiddleLeft,AutoEllipsis=true};
    readonly Label momentumHeading=new(){Dock=DockStyle.Top,Height=38,TextAlign=ContentAlignment.MiddleLeft,AutoEllipsis=true};
    readonly ThemeButton rescanButton=new(){Text="Rescan now",Dock=DockStyle.Top,Height=36,Enabled=false};
    readonly Panel rawHeader=new(){Dock=DockStyle.Top,Height=86};
    readonly ToolTip headerHints=new(){AutoPopDelay=15000,InitialDelay=500,ReshowDelay=100};
    readonly StatusStrip footer=new(){Dock=DockStyle.Bottom,SizingGrip=false,ShowItemToolTips=true};
    readonly ToolStripStatusLabel status=new(){Spring=true,TextAlign=ContentAlignment.MiddleLeft};
    readonly ToolStripStatusLabel logsLink=new(){Text="View Logs",IsLink=true};
    readonly ToolStripMenuItem backdateIndicator=new(){Alignment=ToolStripItemAlignment.Right};
    readonly ToolStripMenuItem ibIndicator=new(){Alignment=ToolStripItemAlignment.Right,ToolTipText="Click to view IBKR connection logs"};
    readonly System.Windows.Forms.Timer timer=new(){Interval=100};
    DateTimeOffset nextRender=DateTimeOffset.MinValue;
    int renderedRevision=-1;
    string rawSignature="";
    readonly MenuStrip menu=new(){ShowItemToolTips=true};
    public MainForm()
    {
        AppBrand.Apply(this);
        Text=$"ASJR Trading — Momentum Scanner V2 | Release {typeof(MainForm).Assembly.GetName().Version!.ToString(3)}";Width=1450;Height=980;MinimumSize=new Size(900,640);
        WindowState=FormWindowState.Normal;StartPosition=FormStartPosition.Manual;ShowInTaskbar=true;Font=new Font("Segoe UI",10);AutoScaleMode=AutoScaleMode.Dpi;
        // Put the initial handle on the launch monitor before WinForms applies its DPI scaling.
        PlaceDesktopWindow(this,SplitDesktop(Screen.FromPoint(Cursor.Position).WorkingArea).Scanner);
        Directory.CreateDirectory(home);log=new AppLog(home);log.Write("INFO","ASJR Momentum Scanner started");
        if(!File.Exists(ConfigPath))File.Copy(Path.Combine(AppContext.BaseDirectory,"ASJR.ini"),ConfigPath);
        try{
            config=Ini.Load(ConfigPath);
            bool preset=config.UpgradeMomentumPreset(),bulk=config.UpgradeBulk(),yf=config.UpgradeYahoo(),v2=V2.Upgrade(config),location=LocationScanner.Upgrade(config);
            if(v2){string backup=ConfigPath+".pre-v2."+DateTime.UtcNow.ToString("yyyyMMddHHmmssfff",CultureInfo.InvariantCulture);File.Copy(ConfigPath,backup);log.Write("INFO","V2 INI backup: "+backup);}
            if(preset){var backup=ConfigPath+".pre-momentum-preset."+DateTime.UtcNow.ToString("yyyyMMddHHmmssfff",CultureInfo.InvariantCulture);File.Copy(ConfigPath,backup);log.Write("INFO","Applied separate scanner preset; previous INI backed up: "+backup);}
            config.Validate();
            if(preset||bulk||yf||v2||location){config.Save(ConfigPath);if(bulk)log.Write("INFO","Added configurable history batch and initial concurrency settings.");}
        }catch(Exception ex){config=Ini.Load(Path.Combine(AppContext.BaseDirectory,"ASJR.ini"));config.Validate();log.Write("ERROR","Saved settings invalid: "+ex.Message);}
        scanHistory=new ScanHistory(home);
        yahoo=new YahooWorker(home,log,scanHistory);
        marketView=new MarketViewWorker(home,log);
        try{if(File.Exists(WatchlistPath))lastWatchlist=File.ReadAllLines(WatchlistPath).Where(s=>!string.IsNullOrWhiteSpace(s)).Distinct(StringComparer.OrdinalIgnoreCase).ToArray();}catch(Exception ex){log.Write("WARN","Watchlist cache: "+ex.Message);}
        EnsureThemeSetting();theme=ScannerTheme.Get(config.Get("UI","Theme","Monk"));
        var file=new ToolStripMenuItem("File");file.DropDownItems.Add("Open settings folder",null,(_,_)=>System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(home){UseShellExecute=true}));file.DropDownItems.Add("Open scan history folder",null,(_,_)=>OpenScanHistory());file.DropDownItems.Add("Exit",null,(_,_)=>ExitApplication());
        var connection=new ToolStripMenuItem("Connection");connection.DropDownItems.Add("Start / Check Connection",null,(_,_)=>Connect());connection.DropDownItems.Add("Disconnect",null,(_,_)=>Disconnect());
        var settings=new ToolStripMenuItem("Setup",null,(_,_)=>Setup());
        var heatmap=new ToolStripMenuItem("Heatmap",null,(_,_)=>OpenWeb("https://www.tradingview.com/heatmap/stock/","TradingView heatmap")){ToolTipText="Open stock heatmap in browser"};
        var sectors=new ToolStripMenuItem("Sector Gainers",null,(_,_)=>OpenWeb("https://www.tradingview.com/markets/stocks-usa/sectorandindustry-sector/","TradingView US sector performance")){ToolTipText="Open US sector performance; sort by Change %"};
        var help=new ToolStripMenuItem("Help");help.DropDownItems.Add("About",null,(_,_)=>MessageBox.Show(this,"ASJR Momentum Scanner V2\nWatchlist discovery and MainChart (paper bracket orders only).\nN/A = unavailable or insufficient current-date data.\nConfig: "+ConfigPath));
        connection.DropDownItems.Add("View Connection Logs",null,(_,_)=>ShowLogs());
        var logs=new ToolStripMenuItem("Logs",null,(_,_)=>ShowLogs());
        var themes=new ToolStripMenuItem("Theme");
        foreach(var name in ScannerTheme.Names){var item=new ToolStripMenuItem(name);item.Click+=(_,_)=>ChangeTheme(name);themeChoices[name]=item;themes.DropDownItems.Add(item);}
        ibIndicator.Click+=(_,_)=>ShowLogs();
        var dateMenu=new ToolStripMenuItem("Date",null,(_,_)=>EditBackdate());
        menu.Items.AddRange([file,connection,settings,dateMenu,new ToolStripMenuItem("MainChart",null,(_,_)=>OpenMainChart()),new ToolStripMenuItem("+ MainChart",null,(_,_)=>OpenAdditionalMainChart()),new ToolStripMenuItem("Portfolio",null,(_,_)=>OpenPortfolio()),new ToolStripMenuItem("Reports",null,(_,_)=>OpenAccountReports()),logs,themes,heatmap,sectors,help,ibIndicator,backdateIndicator]);MainMenuStrip=menu;
        logsLink.Click+=(_,_)=>ShowLogs();footer.Items.AddRange([status,logsLink]);
        var body=new TableLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(12,8,12,8),ColumnCount=1,RowCount=3};
        body.RowStyles.Add(new RowStyle(SizeType.Percent,34));body.RowStyles.Add(new RowStyle(SizeType.Percent,40));body.RowStyles.Add(new RowStyle(SizeType.Percent,26));
        var rawPanel=new Panel{Dock=DockStyle.Fill,Padding=new Padding(12,4,12,8),Margin=new Padding(0,5,0,5)};
        rawHeading.Font=new Font(Font,FontStyle.Bold);rawHeading.AutoEllipsis=true;
        var actionPanel=new Panel{Dock=DockStyle.Right,Width=144,Padding=new Padding(8,8,0,0)};
        actionPanel.Controls.Add(rescanButton);rawHeader.Controls.Add(rawHeading);rawHeader.Controls.Add(actionPanel);
        AddColumns(rawGrid,[("Rank",35),("Top Gainers",150),("Most Active",150)]);
        rawGrid.Columns[0].AutoSizeMode=DataGridViewAutoSizeColumnMode.None;rawGrid.Columns[0].MinimumWidth=70;rawGrid.Columns[0].Width=78;
        rawGrid.Columns[0].DefaultCellStyle.Alignment=DataGridViewContentAlignment.MiddleCenter;
        rawGrid.CellDoubleClick+=(_,ev)=>{if(ev.RowIndex>=0 && ev.ColumnIndex is 1 or 2 && rawGrid.Rows[ev.RowIndex].Cells[ev.ColumnIndex].Value is string symbol && symbol.Length>0)OpenChart(symbol);};
        rawPanel.Controls.Add(rawGrid);rawPanel.Controls.Add(rawHeader);
        var detailPanel=new Panel{Dock=DockStyle.Fill,Padding=new Padding(12,4,12,8),Margin=new Padding(0,5,0,5)};
        detailHeading.Font=new Font(Font,FontStyle.Bold);
        AddColumns(dataGrid,[("Ticker",76),("News Sentiment",100),("Rev YoY %",75),("Earnings",160),("Source",85),("Gain %",65),("Price",72),("Today Δ $",75),("Gap %",65),("5m %",62),("15m %",62),("30m %",62),("Today Vol",82),("Avg Vol",82),("RVOL",62),("Data / Progress",145)]);
        // Move the three default momentum sort columns next to Ticker.
        // DisplayIndex preserves the internal cell indices used by links, colours and rendering.
        dataGrid.Columns["Gap %"]!.DisplayIndex=1;
        dataGrid.Columns["News Sentiment"]!.DisplayIndex=2;
        dataGrid.Columns["Today Vol"]!.DisplayIndex=3;
        dataGrid.CellDoubleClick+=(_,ev)=>OpenDataLink(dataGrid,ev);
        detailPanel.Controls.Add(dataGrid);detailPanel.Controls.Add(detailHeading);
        var momentumPanel=new Panel{Dock=DockStyle.Fill,Padding=new Padding(12,4,12,8),Margin=new Padding(0,5,0,5)};
        momentumHeading.Font=new Font(Font,FontStyle.Bold);
        AddColumns(momentumGrid,[("Ticker",76),("News Sentiment",100),("Rev YoY %",75),("Earnings",160),("Source",85),("Score",64),("Known",60),("Gain %",65),("Price",72),("Gap %",65),("5m %",62),("15m %",62),("30m %",62),("RVOL",62),("Data",130)]);
        momentumPanel.Controls.Add(momentumGrid);momentumPanel.Controls.Add(momentumHeading);
        AddCopyMenu(rawGrid,true);AddCopyMenu(dataGrid,false);AddCopyMenu(momentumGrid,false);
        LoadBoardSorts();ConfigureBoardSorting(dataGrid);ConfigureBoardSorting(momentumGrid);
        momentumGrid.CellDoubleClick+=(_,ev)=>OpenDataLink(momentumGrid,ev);
        body.Controls.Add(rawPanel,0,0);body.Controls.Add(detailPanel,0,1);body.Controls.Add(momentumPanel,0,2);
        rescanButton.Click+=(_,_)=>{if(scanner?.Rescan()==true){Render();RefreshStatus();}};
        BuildV2(body);Controls.Add(footer);Controls.Add(menu);ApplyTheme();RefreshStatus();
        timer.Tick+=(_,_)=>{
            PumpMarketView();scanner?.Pump();
            if(DateTimeOffset.UtcNow>=nextRender || (scanner?.Revision??-1)!=renderedRevision || yahoo.Revision!=renderedYahooRevision){Render();nextRender=DateTimeOffset.UtcNow.AddSeconds(config.Int("General","RefreshInterval",30));}
            // Enrichment always uses real current time, never the candle cutoff.
            // Queue once after every manual scan too (including fast cache hits).
            var completed=scanner?.CompletedCycleId??Guid.Empty;
            bool finalYahoo=completed!=Guid.Empty&&completed!=lastYahooCompletedCycle;
            bool idleYahoo=!yahoo.Busy;
            bool scanYahoo=(scanner?.AutoScan??config.Bool("V2","AutoScan",true))||scanner?.Cycling==true||finalYahoo||yahoo.Busy;
            var chartTickers=OpenCharts.Select(c=>c.SummarySymbol).OfType<string>().Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
            if(scanYahoo||chartTickers.Length>0){
                IEnumerable<string> symbols=scanYahoo?yahooSymbols:Array.Empty<string>();
                symbols=chartTickers.Concat(symbols);
                yahoo.Pump(config,symbols);
                if(finalYahoo&&idleYahoo)lastYahooCompletedCycle=completed;
            }
            RefreshStatus();RefreshV2Status();
        };
        Shown+=(_,_)=>{PlaceDesktopWindow(this,SplitDesktop(Screen.FromControl(this).WorkingArea).Scanner);Render();timer.Start();if(config.Bool("Connection","AutoConnect"))Connect();else {log.Write("INFO","AutoConnect disabled; use Connection menu.");scanner=new(config,home,log,scanHistory,false);} OpenMainChart();};
        FormClosing+=(_,e)=>HandleScannerClosing(e);
        FormClosed+=(_,_)=>{timer.Stop();CloseMainCharts();accountReports?.Close();headerHints.Dispose();timer.Dispose();marketView.Dispose();yahoo.Dispose();scanner?.Dispose();log.Write("INFO","Application closed.");};
    }
    static string? SelectedTicker(DataGridView grid,bool raw)
    {
        if(grid.CurrentRow==null)return null;
        int col=raw?(grid.CurrentCell?.ColumnIndex??1):0;
        if(raw && col==0)col=string.IsNullOrWhiteSpace(Convert.ToString(grid.CurrentRow.Cells[1].Value))?2:1;
        var ticker=Convert.ToString(grid.CurrentRow.Cells[col].Value);
        return string.IsNullOrWhiteSpace(ticker)?null:ticker;
    }
    static void CopyTicker(DataGridView grid,bool raw){var ticker=SelectedTicker(grid,raw);if(ticker!=null)Clipboard.SetText(ticker);}
    // Launch an actual browser executable instead of handing the URL to the Windows
    // shell, which may route TradingView links to the installed desktop application.
    static string? RegisteredBrowser(string executable)
    {
        foreach(var root in new[]{"HKEY_CURRENT_USER","HKEY_LOCAL_MACHINE"})
        foreach(var location in new[]{@"\Software\Microsoft\Windows\CurrentVersion\App Paths\",@"\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\"}){
            var value=Microsoft.Win32.Registry.GetValue(root+location+executable,null,null) as string;
            if(!string.IsNullOrWhiteSpace(value)){
                var path=Environment.ExpandEnvironmentVariables(value.Trim().Trim('"'));
                if(File.Exists(path))return path;
            }
        }
        return null;
    }
    static string FindBrowser(string preference)
    {
        var browserPaths=new (string Exe,string Relative)[]{
            ("msedge.exe",@"Microsoft\Edge\Application\msedge.exe"),
            ("chrome.exe",@"Google\Chrome\Application\chrome.exe"),
            ("firefox.exe",@"Mozilla Firefox\firefox.exe"),
            ("brave.exe",@"BraveSoftware\Brave-Browser\Application\brave.exe"),
            ("vivaldi.exe",@"Vivaldi\Application\vivaldi.exe"),
            ("opera.exe",@"Programs\Opera\opera.exe")
        };
        string progId=Convert.ToString(Microsoft.Win32.Registry.GetValue(
            @"HKEY_CURRENT_USER\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice","ProgId",""))??"";
        string? explicitBrowser=V2.BrowserExecutable(preference);
        string preferred=explicitBrowser??(progId.ToLowerInvariant() switch {
            var p when p.StartsWith("chrome")=>"chrome.exe",
            var p when p.StartsWith("msedge")=>"msedge.exe",
            var p when p.StartsWith("firefox")=>"firefox.exe",
            var p when p.StartsWith("brave")=>"brave.exe",
            var p when p.StartsWith("vivaldi")=>"vivaldi.exe",
            var p when p.StartsWith("opera")=>"opera.exe",
            _=>""
        });
        foreach(var browser in browserPaths.Where(b=>explicitBrowser==null||b.Exe==explicitBrowser).OrderByDescending(b=>b.Exe==preferred)){
            var registered=RegisteredBrowser(browser.Exe);
            if(registered!=null)return registered;
            foreach(var folder in new[]{Environment.SpecialFolder.ProgramFiles,Environment.SpecialFolder.ProgramFilesX86,Environment.SpecialFolder.LocalApplicationData}){
                var directory=Environment.GetFolderPath(folder);
                if(string.IsNullOrWhiteSpace(directory))continue;
                var path=Path.Combine(directory,browser.Relative);
                if(File.Exists(path))return path;
            }
        }
        if(explicitBrowser!=null)throw new InvalidOperationException("Selected browser not found: "+preference+". Choose an installed browser in Setup → UI → Browser.");
        throw new InvalidOperationException("No supported web browser was found. Install Edge, Chrome, Firefox, Brave, Vivaldi or Opera.");
    }
    void OpenWeb(string url,string description)
    {
        try{
            if(!Uri.TryCreate(url,UriKind.Absolute,out var uri)||uri.Scheme!=Uri.UriSchemeHttps)throw new ArgumentException("Only HTTPS links can be opened.");
            var browser=FindBrowser(config.Get("UI","Browser","System Default"));
            var start=new System.Diagnostics.ProcessStartInfo(browser){UseShellExecute=false};
            start.ArgumentList.Add(uri.AbsoluteUri);
            System.Diagnostics.Process.Start(start);
            log.Write("INFO","Opened web browser ("+Path.GetFileName(browser)+"): "+description);
        }
        catch(Exception ex){log.Write("WARN","Browser link failed: "+ex.Message);MessageBox.Show(this,ex.Message,"Open link failed");}
    }
    void OpenChart(string symbol){var full=scanner?.ChartSymbol(symbol)??symbol.Trim().Replace(' ','.');OpenWeb("https://www.tradingview.com/chart/?symbol="+Uri.EscapeDataString(full),"TradingView chart "+full);}
    static string YahooSymbol(string symbol)=>Uri.EscapeDataString(symbol.Trim().Replace(' ','-').Replace('.','-'));
    void OpenYahooNews(string symbol)=>OpenWeb("https://finance.yahoo.com/quote/"+YahooSymbol(symbol)+"/news/","Yahoo news "+symbol);
    void OpenYahooFinancials(string symbol)=>OpenWeb("https://finance.yahoo.com/quote/"+YahooSymbol(symbol)+"/financials/","Yahoo financials "+symbol);
    void OpenYahooEarnings(string symbol)=>OpenWeb("https://finance.yahoo.com/quote/"+YahooSymbol(symbol)+"/analysis/","Yahoo earnings and estimates "+symbol);
    void OpenDataLink(DataGridView grid,DataGridViewCellEventArgs ev)
    {
        if(ev.RowIndex<0 || ev.ColumnIndex<0)return;
        string? symbol=Convert.ToString(grid.Rows[ev.RowIndex].Cells[0].Value);
        if(string.IsNullOrWhiteSpace(symbol))return;
        if(grid.Columns[ev.ColumnIndex].Name=="Cached Chart")return;
        if(ev.ColumnIndex==0)OpenChart(symbol);
        else if(ev.ColumnIndex==1)OpenYahooNews(symbol);
        else if(ev.ColumnIndex==2)OpenYahooFinancials(symbol);
        else if(ev.ColumnIndex==3)OpenYahooEarnings(symbol);
        else CopyTicker(grid,false);
    }
    void AddCopyMenu(DataGridView grid,bool raw,bool tickerOnly=false)
    {
        var menu=new ContextMenuStrip();
        void CopyRow(){if(grid.CurrentRow!=null)Clipboard.SetText(string.Join("\t",grid.CurrentRow.Cells.Cast<DataGridViewCell>().Where(c=>c.OwningColumn.Visible&&c.OwningColumn.Name!="Cached Chart").OrderBy(c=>c.OwningColumn.DisplayIndex).Select(c=>Convert.ToString(c.Value)??"")));}
        menu.Items.Add("Copy ticker",null,(_,_)=>CopyTicker(grid,raw));menu.Items.Add("Copy row",null,(_,_)=>CopyRow());
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Open TradingView chart",null,(_,_)=>{if(SelectedTicker(grid,raw) is string ticker)OpenChart(ticker);});
        menu.Items.Add("Open Yahoo news",null,(_,_)=>{if(SelectedTicker(grid,raw) is string ticker)OpenYahooNews(ticker);});
        menu.Items.Add("Open Yahoo financials",null,(_,_)=>{if(SelectedTicker(grid,raw) is string ticker)OpenYahooFinancials(ticker);});
        menu.Items.Add("Open Yahoo earnings estimates",null,(_,_)=>{if(SelectedTicker(grid,raw) is string ticker)OpenYahooEarnings(ticker);});
        if(!raw&&!tickerOnly)menu.Items.Add("View scored headlines",null,(_,_)=>{if(grid.CurrentRow!=null)ShowNews(grid,grid.CurrentRow.Index);});
        if(raw){grid.Columns[1].HeaderCell.ToolTipText="Double-click a ticker to open TradingView";grid.Columns[2].HeaderCell.ToolTipText="Double-click a ticker to open TradingView";}
        else if(tickerOnly)grid.Columns[0].HeaderCell.ToolTipText="Double-click ticker to open TradingView web chart";
        else{
            grid.Columns[0].HeaderCell.ToolTipText="Double-click ticker to open TradingView web chart";
            grid.Columns[1].HeaderCell.ToolTipText="Double-click to open Yahoo Finance news";
            grid.Columns[2].HeaderCell.ToolTipText="Double-click to open Yahoo Finance income statement and fundamentals";
            grid.Columns[3].HeaderCell.ToolTipText="Double-click to open Yahoo Finance earnings and analyst estimates";
        }
        grid.CellMouseEnter+=(_,ev)=>grid.Cursor=ev.RowIndex>=0&&(raw?ev.ColumnIndex is 1 or 2:tickerOnly?ev.ColumnIndex==0:ev.ColumnIndex is >=0 and <=3)?Cursors.Hand:Cursors.Default;
        grid.CellMouseLeave+=(_,_)=>grid.Cursor=Cursors.Default;
        grid.ContextMenuStrip=menu;
        grid.CellMouseDown+=(_,e)=>{if(e.Button==MouseButtons.Right && e.RowIndex>=0 && e.ColumnIndex>=0)grid.CurrentCell=grid.Rows[e.RowIndex].Cells[e.ColumnIndex];};
        grid.KeyDown+=(_,e)=>{if(e.Control && e.KeyCode==Keys.C){if(e.Shift)CopyTicker(grid,raw);else CopyRow();e.Handled=true;e.SuppressKeyPress=true;}};
    }
    static DataGridView NewGrid()
    {
        var grid=new DataGridView(){Dock=DockStyle.Fill,BorderStyle=BorderStyle.None,ReadOnly=true,AllowUserToAddRows=false,AllowUserToDeleteRows=false,AllowUserToResizeRows=false,RowHeadersVisible=false,SelectionMode=DataGridViewSelectionMode.FullRowSelect,MultiSelect=false,AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill,EnableHeadersVisualStyles=false,RowTemplate={Height=28},ColumnHeadersHeightSizeMode=DataGridViewColumnHeadersHeightSizeMode.DisableResizing,ColumnHeadersHeight=34,CellBorderStyle=DataGridViewCellBorderStyle.SingleHorizontal,ColumnHeadersBorderStyle=DataGridViewHeaderBorderStyle.None}; 
        // Tint the inherited alternating background lightly with the theme accent;
        // preserve each cell's semantic foreground colour and keyboard focus.
        grid.CellPainting+=(_,e)=>{
            if(e.RowIndex<0||e.ColumnIndex<0||e.CellStyle==null||(e.State&DataGridViewElementStates.Selected)==0)return;
            e.CellStyle.SelectionBackColor=ScannerTheme.Mix(e.CellStyle.BackColor,grid.ColumnHeadersDefaultCellStyle.ForeColor,.12);
            e.CellStyle.SelectionForeColor=e.CellStyle.ForeColor;
            e.Paint(e.ClipBounds,e.PaintParts);
            e.Handled=true;
        };
        return grid;
    }
    static void AddColumns(DataGridView grid,(string Name,int Weight)[] columns){foreach(var column in columns){int ci=grid.Columns.Add(column.Name,column.Name);grid.Columns[ci].FillWeight=column.Weight;grid.Columns[ci].MinimumWidth=Math.Clamp(column.Weight,68,190);grid.Columns[ci].SortMode=DataGridViewColumnSortMode.NotSortable;}}
    void EnsureThemeSetting(){if(!config.Sections.TryGetValue("UI",out var section))config.Sections["UI"]=section=new(StringComparer.OrdinalIgnoreCase);if(!section.ContainsKey("Theme"))section["Theme"]="Monk";if(!section.ContainsKey("FontSize"))section["FontSize"]="10";
        section.TryAdd("DetailSort",BoardSort.Format(DefaultDetailSort));section.TryAdd("MomentumSort",BoardSort.Format(DefaultMomentumSort));
    }
    static bool Sortable(string column)=>column is not ("Data" or "Data / Progress");
    SortKey[] SortKeys(DataGridView grid)=>grid==dataGrid?detailSort:momentumSort;
    void LoadBoardSorts()
    {
        detailSort=BoardSort.Parse(config.Get("UI","DetailSort"),DefaultDetailSort,dataGrid.Columns.Cast<DataGridViewColumn>().Where(c=>Sortable(c.Name)).Select(c=>c.Name));
        momentumSort=BoardSort.Parse(config.Get("UI","MomentumSort"),DefaultMomentumSort,momentumGrid.Columns.Cast<DataGridViewColumn>().Where(c=>Sortable(c.Name)).Select(c=>c.Name));
    }
    static bool DefaultDescending(string column)=>column is not ("Ticker" or "Source");
    void ChangeBoardSort(DataGridView grid,SortKey[] keys)
    {
        string setting=grid==dataGrid?"DetailSort":"MomentumSort";
        if(grid==dataGrid)detailSort=keys;else momentumSort=keys;
        EnsureThemeSetting();config.Sections["UI"][setting]=BoardSort.Format(keys);
        try{config.Save(ConfigPath);log.Write("INFO",setting+": "+BoardSort.Format(keys));}
        catch(Exception ex){log.Write("WARN","Sort settings could not be saved: "+ex.Message);}
        RefreshSortHeaders(grid);Render();
    }
    void ConfigureBoardSorting(DataGridView grid)
    {
        foreach(DataGridViewColumn column in grid.Columns){
            if(!Sortable(column.Name))continue;
            string name=column.Name;
            var context=new ContextMenuStrip();
            for(int i=0;i<3;i++){
                int priority=i;
                var item=new ToolStripMenuItem("Set sort priority "+(i+1));
                item.Click+=(_,_)=>ChangeBoardSort(grid,BoardSort.Assign(SortKeys(grid),new(name,DefaultDescending(name)),priority));
                context.Items.Add(item);
            }
            var reverse=new ToolStripMenuItem("Reverse sort direction");
            reverse.Click+=(_,_)=>{
                var keys=SortKeys(grid);int index=Array.FindIndex(keys,k=>k.Column==name);
                if(index>=0)ChangeBoardSort(grid,BoardSort.Reverse(keys,index));
            };
            context.Items.Add(reverse);context.Items.Add(new ToolStripSeparator());
            context.Items.Add("Restore default three sorts",null,(_,_)=>ChangeBoardSort(grid,(SortKey[])(grid==dataGrid?DefaultDetailSort:DefaultMomentumSort).Clone()));
            context.Opening+=(_,_)=>{
                int index=Array.FindIndex(SortKeys(grid),k=>k.Column==name);
                for(int i=0;i<3;i++)((ToolStripMenuItem)context.Items[i]).Checked=index==i;
                reverse.Enabled=index>=0;
            };
            column.HeaderCell.ContextMenuStrip=context;
        }
        grid.ColumnHeaderMouseClick+=(_,e)=>{
            if(e.Button!=MouseButtons.Left||e.ColumnIndex<0)return;
            string name=grid.Columns[e.ColumnIndex].Name;
            if(!Sortable(name))return;
            var keys=SortKeys(grid);int index=Array.FindIndex(keys,k=>k.Column==name);
            if((ModifierKeys&Keys.Shift)==Keys.Shift){
                ChangeBoardSort(grid,index>=0?BoardSort.Reverse(keys,index):BoardSort.Assign(keys,new(name,DefaultDescending(name)),2));
            }else{
                ChangeBoardSort(grid,index==0?BoardSort.Reverse(keys,0):BoardSort.Promote(keys,new(name,DefaultDescending(name))));
            }
        };
    }
    void RefreshSortHeaders(DataGridView grid)
    {
        var keys=SortKeys(grid);
        grid.ColumnHeadersDefaultCellStyle.WrapMode=DataGridViewTriState.True;
        grid.ColumnHeadersHeight=Math.Max(52,grid.Font.Height*2+12);
        foreach(DataGridViewColumn column in grid.Columns){
            string name=column.Name;
            int index=Array.FindIndex(keys,k=>k.Column==name);
            string label=name=="News Sentiment"?"News":name;
            column.HeaderText=index>=0?(index+1)+(keys[index].Descending?"↓ ":"↑ ")+label:label;
            if(!Sortable(name))continue;
            string extra=name switch{
                "Ticker"=>" Double-click data for TradingView web chart.",
                "News Sentiment"=>" Sorts by signed Yahoo sentiment; legacy /10 scores are not comparable. Double-click data for news.",
                "Rev YoY %"=>" Double-click data for financial statements.",
                "Earnings"=>" Sorts by last reported EPS surprise %, not the estimate. Double-click data for earnings.",
                _=>""
            };
            column.HeaderCell.ToolTipText=name+(index>=0?$" — priority {index+1}, {(keys[index].Descending?"descending":"ascending")}.":".")+" Click: primary sort; Shift-click: change direction or replace third; right-click: choose priority 1/2/3."+extra;
            if(column.HeaderCell.ContextMenuStrip!=null)theme.Apply(column.HeaderCell.ContextMenuStrip);
        }
    }
    void ChangeTheme(string name)
    {
        EnsureThemeSetting();config.Sections["UI"]["Theme"]=name;theme=ScannerTheme.Get(name);
        try{config.Save(ConfigPath);log.Write("INFO","Theme changed to "+theme.Name);}catch(Exception ex){log.Write("ERROR","Theme save failed: "+ex.Message);}
        ApplyTheme();Render();
    }
    void ApplyTypography()
    {
        float size=(float)Math.Clamp(config.Num("UI","FontSize",10),9,13);
        if(Math.Abs(Font.SizeInPoints-size)>.01f)Font=new Font("Segoe UI",size);
        menu.Font=Font;footer.Font=Font;menu.Padding=new Padding(8,4,8,4);footer.Padding=new Padding(10,3,10,3);
        foreach(var grid in new[]{rawGrid,dataGrid,momentumGrid}.Concat(v2Grids.Values).Concat(v2RawGrids.Values))grid.Font=Font;
        foreach(var h in new[]{rawHeading,detailHeading,momentumHeading})if(Math.Abs(h.Font.SizeInPoints-size)>.01f||!h.Font.Bold)h.Font=new Font(Font,FontStyle.Bold);
        rawHeader.Height=Math.Max(82,rawHeading.Font.Height*3+22);
        detailHeading.Height=momentumHeading.Height=Math.Max(34,Font.Height+17);
    }
    void ApplyTheme(){ApplyTypography();theme.Apply(this);RefreshSortHeaders(dataGrid);RefreshSortHeaders(momentumGrid);rawHeading.ForeColor=theme.Accent;detailHeading.ForeColor=theme.Accent;momentumHeading.ForeColor=theme.Accent;foreach(var choice in themeChoices)choice.Value.Checked=choice.Key==theme.Name;logsLink.LinkColor=theme.Accent;logsLink.ActiveLinkColor=theme.Accent;logsLink.VisitedLinkColor=theme.Accent;if(logForm is {IsDisposed:false})theme.Apply(logForm);RefreshV2Theme();RefreshMarketTheme();RefreshStatus();}
    void ShowLogs(){if(logForm is {IsDisposed:false}){logForm.Activate();return;}logForm=new LogForm(log,theme);logForm.Show(this);}
    string Applied(string list,string name)
    {
        string Floor(string key,string format)=>config.Num(list,key)==0?"off":config.Num(list,key).ToString(format,CultureInfo.InvariantCulture);
        string Compact(string key){double v=config.Num(list,key);return v==0?"off":v>=1e9?Number(v/1e9,"0.##")+"B":Vol(v);}
        string price=config.Num(list,"MinPrice")==0?"Any":"$"+Floor("MinPrice","0.##");
        string cap=config.Num(list,"MinMarketCap")==0?"off":"$"+Compact("MinMarketCap");
        return $"{name}: {config.DiscoveryCode(list)} | Rows {config.ScanRows(list)} | Price {price}–{(config.Num(list,"MaxPrice")==0?"Any":"$"+Floor("MaxPrice","0.##"))} | Avg vol {Compact("MinAverageVolume")} | Today vol {Compact("MinTodayVolume")} | Gain {Floor("MinGainPercent","0.##")}{(config.Num(list,"MinGainPercent")>0?"%":"")} | Cap {cap} | {config.Int("Discovery","RescanIntervalSeconds")}s wait";
    }
    void RefreshStatus()
    {
        backdateIndicator.Text=Backdate.Enabled(config)?"BACKDATE ENABLED | "+Backdate.Day(config)+" "+MarketMath.ET(Backdate.Cutoff(config)).ToString("HH:mm")+" ET":"Default Date";backdateIndicator.ForeColor=Backdate.Enabled(config)?theme.Warning:theme.Text;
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
        rawHeading.Text=$"Scanner results  |  Gainers: {scanner?.ScanProgress("Gainers")??"Waiting"}  |  Most Active: {scanner?.ScanProgress("MostActive")??"Waiting"}  |  {cycle}"+candle+"\n"+Applied("Gainers","Gainers")+"\n"+Applied("MostActive","Most Active");
        detailHeading.Text="Ticker details  |  "+yahoo.Status+"  |  "+data;
        if(headerHints.GetToolTip(rawHeading)!=rawHeading.Text)headerHints.SetToolTip(rawHeading,rawHeading.Text);
        if(headerHints.GetToolTip(detailHeading)!=detailHeading.Text)headerHints.SetToolTip(detailHeading,detailHeading.Text);
        rawHeading.ForeColor=state=="CONNECTED"?(scanner?.Cycling==true?theme.Warning:theme.Positive):theme.Accent;
        detailHeading.ForeColor=data.Contains("No current-session")?theme.Warning:theme.Accent;
    }
    void OpenScanHistory()
    {
        try{Directory.CreateDirectory(scanHistory.DirectoryPath);System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(scanHistory.DirectoryPath){UseShellExecute=true});}
        catch(Exception ex){log.Write("ERROR","Open scan history failed: "+ex.Message);MessageBox.Show(this,ex.Message,"Scan history");}
    }
    void EditBackdate()
    {
        using var dialog=new Form{Text="Date Setup",Width=440,Height=230,StartPosition=FormStartPosition.CenterParent,FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,MinimizeBox=false};
        var enabled=new CheckBox{Text="Enable Backdate",Checked=Backdate.Enabled(config),AutoSize=true};
        var picker=new DateTimePicker{Format=DateTimePickerFormat.Short,Width=230,MaxDate=MarketMath.ET(DateTimeOffset.UtcNow).Date.AddDays(-1)};
        if(DateTime.TryParse(config.Get("V2","Backdate"),out var saved)&&saved<=picker.MaxDate&&saved>=picker.MinDate)picker.Value=saved;else{var d=picker.MaxDate;while(d.DayOfWeek is DayOfWeek.Saturday or DayOfWeek.Sunday)d=d.AddDays(-1);picker.Value=d;}
        picker.Enabled=enabled.Checked;enabled.CheckedChanged+=(_,_)=>picker.Enabled=enabled.Checked;
        var note=new Label{Text="US calendar date • 24h observed data • past dates end at midnight ET",AutoSize=true,MaximumSize=new Size(380,0)};
        var apply=new ThemeButton{Text="Apply",AutoSize=true};var cancel=new ThemeButton{Text="Cancel",AutoSize=true,DialogResult=DialogResult.Cancel};
        var flow=new FlowLayoutPanel{Dock=DockStyle.Fill,FlowDirection=FlowDirection.TopDown,WrapContents=false,Padding=new Padding(14)};
        var buttons=new FlowLayoutPanel{AutoSize=true};buttons.Controls.AddRange([apply,cancel]);flow.Controls.AddRange([enabled,picker,note,buttons]);dialog.Controls.Add(flow);dialog.CancelButton=cancel;theme.Apply(dialog);
        apply.Click+=(_,_)=>{try{if(enabled.Checked)_=Backdate.Cutoff(picker.Value);dialog.DialogResult=DialogResult.OK;dialog.Close();}catch(Exception ex){MessageBox.Show(dialog,ex.Message);}};
        if(dialog.ShowDialog(this)!=DialogResult.OK)return;
        string day=picker.Value.ToString("yyyy-MM-dd",CultureInfo.InvariantCulture);if(enabled.Checked==Backdate.Enabled(config)&&(!enabled.Checked||day==config.Get("V2","Backdate")))return;
        void Change(){config.Sections["V2"]["BackdateEnabled"]=enabled.Checked.ToString();config.Sections["V2"]["Backdate"]=enabled.Checked?day:"";}
        if(scanner!=null)scanner.ChangeDate(Change);else Change();
        try{config.Save(ConfigPath);}catch(Exception ex){log.Write("WARN","Date setting save: "+ex.Message);}
        foreach(var k in v2Grids.Keys){v2Rows[k]=[];v2ScanInfo[k]="Date changed — waiting for calculation";PaintV2Rows(k);v2DetailHeadings[k].Text="Ticker details • waiting for selected date";}
        RefreshBothMarketViews();Render();RefreshStatus();RefreshV2Status();
    }
    void Connect(){accountReports?.Close();CloseMainCharts();scanner?.Dispose();scanner=new(config,home,log,scanHistory);nextRender=DateTimeOffset.MinValue;Render();RefreshStatus();}
    void Disconnect(){accountReports?.Close();CloseMainCharts();scanner?.Dispose();scanner=null;log.Write("INFO","Disconnected by user.");Render();RefreshStatus();}
    void Setup(){using var form=new SetupForm(config);theme.Apply(form);if(form.ShowDialog(this)==DialogResult.OK && form.Result!=null){
        try{
            var next=form.Result;
            var oldOther=Ini.Parse(config.ToString());var newOther=Ini.Parse(next.ToString());
            foreach(var k in new[]{"Watchlist","LocationScanner"}){oldOther.Sections.Remove(k);newOther.Sections.Remove(k);}
            if(oldOther.ToString()==newOther.ToString()){
                next.Save(ConfigPath);foreach(var k in new[]{"Watchlist","LocationScanner"})config.Sections[k]=next.Sections[k];
                chartFavourites?.SetFixed(LocationScanner.Fixed(config));LoadLocationSort();log.Write("INFO","Global watchlist / location setup saved without reconnect.");Render();return;
            }
            next.Save(ConfigPath);config=next;chartFavourites?.SetFixed(LocationScanner.Fixed(config));LoadLocationSort();EnsureThemeSetting();LoadBoardSorts();LoadV2Sorts();theme=ScannerTheme.Get(config.Get("UI","Theme","Monk"));ApplyTheme();log.Write("INFO","Setup saved.");bool reconnect=scanner is {ConnectionState:not "DISCONNECTED"} || config.Bool("Connection","AutoConnect");Disconnect();if(reconnect)Connect();else Render();}
        catch(Exception ex){MessageBox.Show(this,ex.Message,"Save failed");}
    }}
    static string Number(double? n,string fmt)=>n?.ToString(fmt,CultureInfo.InvariantCulture)??"N/A";
    static string Vol(double? v)=>v is null?"N/A":v>=1e6?Number(v/1e6,"0.00")+"M":v>=1e3?Number(v/1e3,"0.0")+"K":Number(v,"0");
    static readonly string Signed="+0.00;-0.00;0.00";
    void ShowNews(DataGridView grid,int index)
    {
        var ticker=Convert.ToString(grid.Rows[index].Cells[0].Value)??"";
        var result=yahoo.Find(ticker);
        using var form=new Form{Text=ticker+" — Yahoo Finance news",Width=850,Height=550,StartPosition=FormStartPosition.CenterParent};
        var content=new RichTextBox{Dock=DockStyle.Fill,ReadOnly=true,DetectUrls=true,Font=new Font("Segoe UI",10.5f)};
        content.Text=result?.Headlines is {Length:>0}?string.Join("\n\n",result.Headlines.Select(h=>$"{h.Published:u} | {h.Source} | score {h.Sentiment:0.000}\n{h.Title}\n{h.Url}")):"No recent Yahoo headlines available.";
        content.LinkClicked+=(_,ev)=>{if(Uri.TryCreate(ev.LinkText,UriKind.Absolute,out var uri)&&uri.Scheme==Uri.UriSchemeHttps)System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(uri.AbsoluteUri){UseShellExecute=true});};
        form.Controls.Add(content);theme.Apply(form);form.ShowDialog(this);
    }
    sealed record DisplayEnrichment(string NewsText,string RevenueText,string EarningsText,double? Revenue,double? LegacyNews,bool? Positive,string NewsTip,string RevenueTip,string EarningsTip,string? Label,double? Sentiment,double? EpsSurprise,YahooResult? YahooSource);
    sealed record BoardItem(ScannerManager.Detailed Detail,MarketMath.Strength Strength,DisplayEnrichment Yahoo);
    static IComparable? BoardValue(BoardItem item,string column)
    {
        var r=item.Detail.Data;var y=item.Yahoo;
        return column switch {
            "Ticker"=>r.Symbol,"Source"=>item.Detail.Source,"News Sentiment"=>y.Sentiment,"Rev YoY %"=>y.Revenue,"Earnings"=>y.EpsSurprise,
            "Gain %"=>r.Gain,"Price"=>r.Price,"Today Δ $"=>r.Change,"Gap %"=>r.Gap,"5m %"=>r.M5,"15m %"=>r.M15,"30m %"=>r.M30,
            "Today Vol"=>r.TodayVol,"Avg Vol"=>r.AvgVol,"RVOL"=>r.Rvol,"Score"=>(double)item.Strength.Met,"Known"=>(double)item.Strength.Known,_=>null
        };
    }
    static string Outcome(string? state,DateTimeOffset? checkedAt,bool fresh,string empty,bool expiredValue=false)
    {
        if(state=="Fetching")return "Fetching";
        if(state=="Failed")return "Failed";
        if(state=="NotApplicable")return "Not Applicable";
        if(checkedAt.HasValue)return fresh && !expiredValue?empty:"Stale";
        return "N/A";
    }
    DisplayEnrichment Display(string symbol,DateTimeOffset now)
    {
        var y=yahoo.Find(symbol);var e=enrichment.Find(symbol);
        bool freshNews=y?.Sentiment.HasValue==true && Enrichment.Fresh(y.NewsAt,now,TimeSpan.FromHours(config.Int("Enrichment","MaxNewsAgeHours",24))) && y.Label is "+" or "-" or "N";
        var legacy=e?.NewsScore is >=0 and <=10 && !string.IsNullOrWhiteSpace(e.NewsSource) && Enrichment.Fresh(e.NewsAt,now,TimeSpan.FromHours(config.Int("Enrichment","MaxNewsAgeHours",24)))?e.NewsScore:null;
        bool fundChecked=Enrichment.Fresh(y?.FinancialChecked,now,TimeSpan.FromMinutes(config.Int("Enrichment","FinancialRefreshMinutes",1440)*2.0));
        bool freshFund=y?.RevenueGrowth.HasValue==true && fundChecked;
        if(freshFund && DateTimeOffset.TryParse(y!.RevenuePeriod,CultureInfo.InvariantCulture,DateTimeStyles.AssumeUniversal,out var period))freshFund=Enrichment.Fresh(period,now,TimeSpan.FromDays(config.Int("Enrichment","MaxRevenueAgeDays",180)));
        var rev=freshFund?y!.RevenueGrowth:e?.RevenueGrowth!=null && !string.IsNullOrWhiteSpace(e.RevenueSource) && Enrichment.Fresh(e.RevenueAt,now,TimeSpan.FromDays(config.Int("Enrichment","MaxRevenueAgeDays",180)))?e.RevenueGrowth:null;
        bool freshEarn=y!=null && Enrichment.Fresh(y.EarningsChecked,now,TimeSpan.FromMinutes(config.Int("Enrichment","EarningsRefreshMinutes",60)*2.0));
        var parts=new List<string>();
        if(freshEarn && y!.EarningsAvg.HasValue)parts.Add("Est "+Number(y.EarningsAvg,"0.00"));
        if(freshEarn && DateTime.TryParse(y!.EarningsDate,CultureInfo.InvariantCulture,DateTimeStyles.None,out var date) && date.Date>=now.UtcDateTime.Date)parts.Add(date.ToString("dd MMM",CultureInfo.InvariantCulture));
        if(freshEarn && y!.EpsActual.HasValue && !y.EpsSurprise.HasValue)parts.Add("Actual "+Number(y.EpsActual,"0.00"));
        if(freshEarn && y!.EpsSurprise.HasValue)parts.Add((y.EpsSurprise>0?"Beat ":y.EpsSurprise<0?"Miss ":"Meet ")+Number(y.EpsSurprise,Signed)+"%");
        bool newsChecked=Enrichment.Fresh(y?.NewsChecked,now,TimeSpan.FromMinutes(config.Int("Enrichment","NewsRefreshMinutes",5)*2.0));
        string newsOutcome=Outcome(y?.NewsStatus,y?.NewsChecked,newsChecked,"No News",y?.Sentiment.HasValue==true);
        string revOutcome=Outcome(y?.FinancialStatus,y?.FinancialChecked,fundChecked,"No Revenue",y?.RevenueGrowth.HasValue==true);
        string earnOutcome=Outcome(y?.EarningsStatus,y?.EarningsChecked,freshEarn,"No Earnings");
        string newsText=freshNews?$"{Number(y!.Sentiment,"+0.000;-0.000;0.000")} ({y.Label})":legacy.HasValue?Number(legacy,"0.0")+"/10":newsOutcome;
        string newsTip=freshNews?string.Join("\n",y!.Headlines?.Select(h=>$"{h.Published:u} | {h.Source} | {h.Title}")??[]):legacy.HasValue?$"{e!.NewsSource} | {e.NewsAt:u}":$"{newsOutcome} | Last checked: {y?.NewsChecked:u} | {y?.Error}";
        string revTip=freshFund?$"{y!.RevenueSource} | period {y.RevenuePeriod??"not confirmed"} | sector {y.Sector??"N/A"} {y.SectorETF??""} | net income {y.NetIncome}":rev.HasValue?$"{e!.RevenueSource} | {e.RevenueAt:u}":$"{revOutcome} | Last checked: {y?.FinancialChecked:u} | {y?.Error}";
        string earnTip=freshEarn?$"Next EPS estimate {y!.EarningsAvg}; date {y.EarningsDate}; latest reported quarter {y.EpsQuarter}; actual {y.EpsActual}; estimate {y.EpsEstimate}; surprise {y.EpsSurprise:0.00}%":$"{earnOutcome} | Last checked: {y?.EarningsChecked:u} | {y?.Error}";
        return new(newsText,rev.HasValue?Number(rev,Signed):revOutcome,parts.Count>0?string.Join(" | ",parts):earnOutcome,rev,legacy,freshNews?y!.Label=="+":null,newsTip,revTip,earnTip,freshNews?y!.Label:null,freshNews?y!.Sentiment:null,freshEarn?y!.EpsSurprise:null,y);
    }
    ChartTickerSummary ReadChartTickerSummary(string symbol)
    {
        if(!config.Bool("Enrichment","YahooEnabled",true))return ChartTickerSummary.Message(symbol+" | Yahoo enrichment disabled");
        var now=DateTimeOffset.UtcNow;
        var display=Display(symbol,now);var y=display.YahooSource;
        string financialUrl="https://finance.yahoo.com/quote/"+YahooSymbol(symbol)+"/financials/";
        string newsUrl="https://finance.yahoo.com/quote/"+YahooSymbol(symbol)+"/news/";
        string? quarterly=ChartTickerSummary.QuarterlyRevenueText(y?.QuarterlyRevenue,y?.QuarterlyRevenuePeriod,y?.FinancialCurrency,y?.FinancialChecked,now,
            TimeSpan.FromMinutes(config.Int("Enrichment","FinancialRefreshMinutes",1440)*2.0),TimeSpan.FromDays(config.Int("Enrichment","MaxRevenueAgeDays",180)));
        string revenue=display.Revenue.HasValue?$"Rev YoY {display.RevenueText}%":$"Rev YoY {(quarterly!=null?"N/A":display.RevenueText)}";
        if(display.Revenue.HasValue&&y?.RevenueGrowth==display.Revenue&&y?.RevenuePeriod==null)revenue+=" (period unverified)";
        var fields=new List<string>{symbol};if(quarterly!=null)fields.Add(quarterly);
        fields.Add(revenue);fields.Add("Earnings: "+display.EarningsText);
        if(display.Label!=null)fields.Add("News sentiment "+display.NewsText);
        var fundamentals=new ChartSummaryLine(string.Join("  |  ",fields),financialUrl,display.RevenueTip+"\n"+display.EarningsTip);
        var headlines=ChartTickerSummary.RecentHeadlines(y?.Headlines,now,TimeSpan.FromHours(config.Int("Enrichment","MaxNewsAgeHours",24)));
        bool cached=!Enrichment.Fresh(y?.NewsChecked,now,TimeSpan.FromMinutes(config.Int("Enrichment","NewsRefreshMinutes",5)*2.0));
        ChartSummaryLine first=headlines.Length>0?ChartTickerSummary.Headline(headlines[0],cached):
            new(y==null?"News: waiting for Yahoo data":"News: "+display.NewsText+" — no recent headline available",newsUrl,display.NewsTip);
        ChartSummaryLine second=headlines.Length>1?ChartTickerSummary.Headline(headlines[1],cached):new("");
        return new(fundamentals,first,second);
    }
    void StyleYahoo(DataGridViewRow row,DisplayEnrichment y)
    {
        row.Cells[1].ToolTipText=y.NewsTip;row.Cells[2].ToolTipText=y.RevenueTip;row.Cells[3].ToolTipText=y.EarningsTip;
        row.Cells[1].Style.ForeColor=y.Label=="+"?theme.Positive:y.Label=="-"?theme.Negative:theme.Text;
        if(y.Revenue.HasValue)row.Cells[2].Style.ForeColor=y.Revenue>0?theme.Positive:y.Revenue<0?theme.Negative:theme.Text;
        for(int i=1;i<=3;i++){
            string? value=Convert.ToString(row.Cells[i].Value);
            if(value=="Failed")row.Cells[i].Style.ForeColor=theme.Negative;
            else if(value is "Fetching" or "Stale")row.Cells[i].Style.ForeColor=theme.Warning;
        }
    }
    void ArchiveCompletedScan(DateTimeOffset now,List<BoardItem> items,int brokerDetailCount,BoardItem[] top,string[] gainers,string[] active)
    {
        var manager=scanner;
        if(Backdate.Enabled(config))return; // separate V2 backdate archive, no live snapshot
        if(manager==null||!manager.ApiConnected||manager.Cycling||manager.CompletedCycleId==Guid.Empty||manager.CompletedCycleId==lastArchivedCycle||now<nextArchiveRetry)return;
        var id=manager.CompletedCycleId;
        try{
            // Only true scanner members, never cached/manual fallback rows masquerading as fresh results.
            var actual=brokerDetailCount>0?items: new List<BoardItem>();
            var details=actual.Select(item=>{
                var y=item.Yahoo.YahooSource;
                return new {item.Detail.Data,item.Detail.Source,item.Detail.Progress,item.Detail.Fresh,
                    Strength=item.Strength,NewsSentiment=item.Yahoo.Sentiment,NewsLabel=item.Yahoo.Label,LegacyNewsScore=item.Yahoo.LegacyNews,
                    RevenueYoY=item.Yahoo.Revenue,EpsSurprise=item.Yahoo.EpsSurprise,NewsDisplay=item.Yahoo.NewsText,
                    RevenueDisplay=item.Yahoo.RevenueText,EarningsDisplay=item.Yahoo.EarningsText,
                    YahooChecked=new {NewsAt=y?.NewsAt,NewsChecked=y?.NewsChecked,FinancialChecked=y?.FinancialChecked,EarningsChecked=y?.EarningsChecked,
                        RevenuePeriod=y?.RevenuePeriod,RevenueSource=y?.RevenueSource,EarningsDate=y?.EarningsDate,EpsEstimate=y?.EarningsAvg}};
            }).ToArray();
            scanHistory.Write("ScanCompleted",new{CycleId=id,StartedAt=manager.CycleStartedAt,CompletedAt=manager.CompletedCycleAt,
                MarketDataType=config.Int("Connection","MarketDataType",1),GainersStatus=manager.ScanProgress("Gainers"),MostActiveStatus=manager.ScanProgress("MostActive"),
                Gainers=gainers,MostActive=active,Details=details,Momentum=top.Select((x,i)=>new{Rank=i+1,Symbol=x.Detail.Data.Symbol,x.Strength}).ToArray(),
                DetailSort=BoardSort.Format(detailSort),MomentumSort=BoardSort.Format(momentumSort)},now);
            lastArchivedCycle=id;nextArchiveRetry=DateTimeOffset.MinValue;
            log.Write("INFO",$"Scan history saved: {id} | {gainers.Length} gainers | {active.Length} most active | {details.Length} details | {top.Length} shortlist");
        }catch(Exception ex){nextArchiveRetry=now.AddSeconds(10);log.Write("ERROR","Scan history snapshot failed: "+ex.Message);}
    }
    void Render()
    {
        renderedRevision=scanner?.Revision??-1;renderedYahooRevision=yahoo.Revision;
        var gainers=scanner?.Raw("Gainers")??[];var active=scanner?.Raw("MostActive")??[];
        var union=V2.DecisionOrder.SelectMany(k=>scanner?.Raw(k)??[]).Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
        if(union.Length>0 && !lastWatchlist.SequenceEqual(union,StringComparer.OrdinalIgnoreCase)){
            lastWatchlist=union;try{File.WriteAllLines(WatchlistPath,lastWatchlist);log.Write("INFO",$"Saved {lastWatchlist.Length} discovered tickers for offline Yahoo enrichment.");}catch(Exception ex){log.Write("WARN","Watchlist cache: "+ex.Message);}
        }
        var manual=config.Get("Enrichment","FallbackTickers").Split(new[]{',',' ',';'},StringSplitOptions.RemoveEmptyEntries|StringSplitOptions.TrimEntries);
        yahooSymbols=union.Length>0?union:lastWatchlist.Concat(manual).Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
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
        var items=new List<BoardItem>();
        var details=scanner?.Details()??[];int brokerDetailCount=details.Length;
        if(details.Length==0 && yahooSymbols.Length>0)details=yahooSymbols.Select((s,i)=>new ScannerManager.Detailed(new Row(s,null,null,null,null,null,null,null,null,null,null,i,"N/A"),lastWatchlist.Contains(s,StringComparer.OrdinalIgnoreCase)?"Cached list":"Manual list","IBKR data unavailable",false)).ToArray();
        foreach(var detail in details){
            var r=detail.Data;var y=Display(r.Symbol,now);
            var strength=MarketMath.MomentumStrength(r,y.LegacyNews,y.Revenue,config,y.Positive);
            items.Add(new(detail,strength,y));
        }
        foreach(var item in BoardSort.Apply(items,detailSort,BoardValue)){
            var detail=item.Detail;var r=detail.Data;var y=item.Yahoo;
            int i=dataGrid.Rows.Add(r.Symbol,y.NewsText,y.RevenueText,y.EarningsText,detail.Source,Number(r.Gain,Signed),Number(r.Price,"0.00"),Number(r.Change,Signed),Number(r.Gap,Signed),Number(r.M5,Signed),Number(r.M15,Signed),Number(r.M30,Signed),Vol(r.TodayVol),Vol(r.AvgVol),Number(r.Rvol,"0.00"),detail.Progress);
            var row=dataGrid.Rows[i];StyleYahoo(row,y);
            foreach(var col in new[]{5,7,8,9,10,11})if(double.TryParse(Convert.ToString(row.Cells[col].Value),NumberStyles.Float,CultureInfo.InvariantCulture,out var v))row.Cells[col].Style.ForeColor=v>0?theme.Positive:v<0?theme.Negative:theme.Text;
            if(r.Symbol==selected)dataGrid.CurrentCell=row.Cells[0];
        }
        if(scroll>=0 && scroll<dataGrid.Rows.Count)dataGrid.FirstDisplayedScrollingRowIndex=scroll;
        string? selectedMomentum=momentumGrid.CurrentRow?.Cells[0].Value as string;
        momentumGrid.Rows.Clear();
        var top=items.Where(x=>x.Detail.Fresh && x.Detail.Data.Price.HasValue && x.Strength.Moving).OrderByDescending(x=>x.Strength.Met).ThenByDescending(x=>x.Detail.Data.M15??double.MinValue).ThenByDescending(x=>x.Detail.Data.Rvol??double.MinValue).Take(config.Int("Momentum","TopCount",10)).ToArray();
        ArchiveCompletedScan(now,items,brokerDetailCount,top,gainers,active);
        foreach(var item in BoardSort.Apply(top,momentumSort,BoardValue)){
            var r=item.Detail.Data;var y=item.Yahoo;int i=momentumGrid.Rows.Add(r.Symbol,y.NewsText,y.RevenueText,y.EarningsText,item.Detail.Source,item.Strength.Met+"/7",item.Strength.Known+"/7",Number(r.Gain,Signed),Number(r.Price,"0.00"),Number(r.Gap,Signed),Number(r.M5,Signed),Number(r.M15,Signed),Number(r.M30,Signed),Number(r.Rvol,"0.00"),item.Detail.Progress);StyleYahoo(momentumGrid.Rows[i],y);
            if(r.Symbol==selectedMomentum)momentumGrid.CurrentCell=momentumGrid.Rows[i].Cells[0];
        }
        RenderV2(items,now);RenderLocation();
        momentumHeading.Text=$"Momentum shortlist | {top.Length}/{config.Int("Momentum","TopCount",10)} | Score = checks met / 7; Known = inputs available | "+(top.Length==0?"Waiting for qualifying fresh candles":"Selected by strength; display sorted by numbered headers");
        if(scanner?.DataProgress.Contains("No current-session candles found")==true)momentumHeading.Text+=" • No current-session candles found";
    }
}

