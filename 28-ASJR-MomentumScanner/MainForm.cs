using System.Globalization;
namespace ASJR.Scanner;
internal sealed class MainForm : Form
{
    static readonly Color Gold=Color.FromArgb(197,161,90),Maroon=Color.FromArgb(103,35,50),Dark=Color.FromArgb(24,24,26),Panel=Color.FromArgb(34,34,38);
    readonly string home=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ASJR","MomentumScanner");
    string ConfigPath=>Path.Combine(home,"ASJR.ini");
    Ini config=null!;
    ScannerManager? scanner;
    readonly Enrichment enrichment=new();
    readonly Dictionary<string,DataGridView> grids=new();
    readonly Dictionary<string,Label> headings=new();
    readonly Label status=new(){AutoEllipsis=true,Dock=DockStyle.Bottom,Height=28,TextAlign=ContentAlignment.MiddleLeft,ForeColor=Gold};
    readonly System.Windows.Forms.Timer timer=new(){Interval=500};
    DateTimeOffset nextRender=DateTimeOffset.MinValue;
    readonly MenuStrip menu=new(){BackColor=Maroon,ForeColor=Gold};
    public MainForm()
    {
        Text="ASJR Trading — Momentum Scanner V1";Width=1450;Height=980;MinimumSize=new Size(900,640);
        BackColor=Dark;ForeColor=Color.WhiteSmoke;Font=new Font("Segoe UI",9);
        Directory.CreateDirectory(home);
        if(!File.Exists(ConfigPath))File.Copy(Path.Combine(AppContext.BaseDirectory,"ASJR.ini"),ConfigPath);
        try{config=Ini.Load(ConfigPath);config.Validate();}catch(Exception ex){config=Ini.Load(Path.Combine(AppContext.BaseDirectory,"ASJR.ini"));status.Text="Saved settings invalid: "+ex.Message;}
        var file=new ToolStripMenuItem("File");file.DropDownItems.Add("Open settings folder",null,(_,_)=>System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(home){UseShellExecute=true}));file.DropDownItems.Add("Exit",null,(_,_)=>Close());
        var connection=new ToolStripMenuItem("Connection");connection.DropDownItems.Add("Connect / reconnect",null,(_,_)=>Connect());connection.DropDownItems.Add("Disconnect",null,(_,_)=>Disconnect());
        var settings=new ToolStripMenuItem("Setup",null,(_,_)=>Setup());
        var help=new ToolStripMenuItem("Help");help.DropDownItems.Add("About",null,(_,_)=>MessageBox.Show(this,"ASJR Momentum Scanner V1\nWatchlist discovery only. No orders.\nN/A = unavailable or insufficient data.\nHistory uses completed RTH 5-minute bars.\nConfig: "+ConfigPath));
        menu.Items.AddRange([file,connection,settings,help]);MainMenuStrip=menu;
        var body=new TableLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(8),ColumnCount=1,RowCount=3};
        foreach(var g in Ini.Groups){
            body.RowStyles.Add(new RowStyle(SizeType.Percent,100f/3));
            var panel=new System.Windows.Forms.Panel{Dock=DockStyle.Fill,Padding=new Padding(5),BackColor=Panel};
            var label=new Label{Dock=DockStyle.Top,Height=28,ForeColor=Gold,Font=new Font(Font,FontStyle.Bold)};
            headings[g]=label;
            var grid=new DataGridView{Dock=DockStyle.Fill,BackgroundColor=Panel,BorderStyle=BorderStyle.None,ReadOnly=true,AllowUserToAddRows=false,AllowUserToDeleteRows=false,AllowUserToResizeRows=false,RowHeadersVisible=false,SelectionMode=DataGridViewSelectionMode.FullRowSelect,MultiSelect=false,AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill,EnableHeadersVisualStyles=false};
            grid.DefaultCellStyle=new DataGridViewCellStyle{BackColor=Panel,ForeColor=Color.WhiteSmoke,SelectionBackColor=Maroon,SelectionForeColor=Color.White};
            grid.ColumnHeadersDefaultCellStyle=new DataGridViewCellStyle{BackColor=Maroon,ForeColor=Gold};
            grid.GridColor=Color.FromArgb(51,51,55);grid.RowTemplate.Height=24;
            foreach(var column in new[]{("Ticker",74),("Gain %",70),("Price",70),("Today Δ $",75),("Gap %",65),("5m %",62),("15m %",62),("30m %",62),("Today Vol",87),("Avg Vol",87),("RVOL",65),("News /10",66),("Rev YoY %",78),("Data",105)}){
                int ci=grid.Columns.Add(column.Item1,column.Item1);grid.Columns[ci].FillWeight=column.Item2;grid.Columns[ci].SortMode=DataGridViewColumnSortMode.NotSortable;
            }
            grid.CellDoubleClick+=(_,ev)=>{if(ev.RowIndex>=0 && grid.Rows[ev.RowIndex].Cells[0].Value is string symbol && symbol.Length>0)Clipboard.SetText(symbol);};
            grids[g]=grid;panel.Controls.Add(grid);panel.Controls.Add(label);body.Controls.Add(panel,0,Array.IndexOf(Ini.Groups,g));
        }
        Controls.Add(body);Controls.Add(status);Controls.Add(menu);
        timer.Tick+=(_,_)=>{scanner?.Pump();if(DateTimeOffset.UtcNow>=nextRender){Render();nextRender=DateTimeOffset.UtcNow.AddSeconds(config.Int("General","RefreshInterval",30));} if(scanner!=null)status.Text=scanner.Status+" | "+scanner.LastError;};
        Shown+=(_,_)=>{Render();timer.Start();if(config.Bool("Connection","AutoConnect"))Connect();};
        FormClosed+=(_,_)=>{timer.Stop();scanner?.Dispose();};
    }
    void Connect(){scanner?.Dispose();scanner=new(config,home);nextRender=DateTimeOffset.MinValue;Render();status.Text=scanner.Status;}
    void Disconnect(){scanner?.Dispose();scanner=null;Render();status.Text="Disconnected";}
    void Setup(){using var form=new SetupForm(config);if(form.ShowDialog(this)==DialogResult.OK && form.Result!=null){
        try{form.Result.Save(ConfigPath);config=form.Result;bool reconnect=scanner!=null || config.Bool("Connection","AutoConnect");Disconnect();if(reconnect)Connect();else Render();}
        catch(Exception ex){MessageBox.Show(this,ex.Message,"Save failed");}
    }}
    static string Number(double? n,string fmt)=>n?.ToString(fmt,CultureInfo.InvariantCulture)??"N/A";
    static string Vol(double? v)=>v is null?"N/A":v>=1e6?Number(v/1e6,"0.00")+"M":v>=1e3?Number(v/1e3,"0.0")+"K":Number(v,"0");
    static readonly string Signed="+0.00;-0.00;0.00";
    void Render()
    {
        var now=DateTimeOffset.UtcNow;
        try{enrichment.Reload(Path.GetFullPath(Path.Combine(home,config.Get("Enrichment","File","enrichment.json"))));}catch{ /* invalid file leaves enrichment empty */ }
        foreach(var g in Ini.Groups){
            var grid=grids[g];var rows=scanner?.Rows(g)??[];
            string? selected=grid.CurrentRow?.Cells[0].Value as string;
            headings[g].Text=config.Get(g,"Name",g)+"   •   "+rows.Length+"/"+config.Int("General","ResultsPerGroup",10)+(config.Bool(g,"Enabled")?"":"  (disabled)");
            grid.Columns["RVOL"]!.Visible=config.Bool("Volume","ShowRelativeVolume",true);
            grid.Rows.Clear();
            foreach(var r in rows){
                var e=enrichment.Find(r.Symbol);
                var news=e?.NewsScore is >=0 and <=10 && !string.IsNullOrWhiteSpace(e.NewsSource) && Enrichment.Fresh(e.NewsAt,now,TimeSpan.FromHours(config.Int("Enrichment","MaxNewsAgeHours",24)))?e.NewsScore:null;
                var rev=e?.RevenueGrowth!=null && !string.IsNullOrWhiteSpace(e.RevenueSource) && Enrichment.Fresh(e.RevenueAt,now,TimeSpan.FromDays(config.Int("Enrichment","MaxRevenueAgeDays",180)))?e.RevenueGrowth:null;
                int i=grid.Rows.Add(r.Symbol,Number(r.Gain,Signed),Number(r.Price,"0.00"),Number(r.Change,Signed),Number(r.Gap,Signed),Number(r.M5,Signed),Number(r.M15,Signed),Number(r.M30,Signed),Vol(r.TodayVol),Vol(r.AvgVol),Number(r.Rvol,"0.00"),Number(news,"0.0"),Number(rev,Signed),r.State);
                var row=grid.Rows[i];
                foreach(var col in new[]{1,3,4,5,6,7,12})if(double.TryParse(Convert.ToString(row.Cells[col].Value),NumberStyles.Float,CultureInfo.InvariantCulture,out var v))row.Cells[col].Style.ForeColor=v>0?Color.LightGreen:v<0?Color.LightCoral:Color.WhiteSmoke;
                if(news.HasValue)row.Cells[11].ToolTipText=e!.NewsSource+" | "+e.NewsAt?.ToString("u");
                if(rev.HasValue)row.Cells[12].ToolTipText=e!.RevenueSource+" | "+e.RevenueAt?.ToString("u");
                if(r.Symbol==selected)grid.CurrentCell=row.Cells[0];
            }
        }
    }
}
