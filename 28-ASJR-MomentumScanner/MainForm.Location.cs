namespace ASJR.Scanner;
internal sealed partial class MainForm
{
    readonly DataGridView locationGrid=NewGridForLocation();
    readonly ThemeButton locationScan=new(){Text="Scan Now",AutoSize=true,Height=38};
    readonly Label locationInfo=new(){AutoSize=true,Padding=new Padding(8,10,0,0)};
    static readonly SortKey[] locationDefaults=[new("Distance %",false),new("Room %",true),new("Confluence",true)];
    SortKey[] locationSort=locationDefaults.ToArray();
    ScannerManager.LocationRow[] locationRows=[];
    static DataGridView NewGridForLocation()=>new(){Dock=DockStyle.Fill,ReadOnly=true,AllowUserToAddRows=false,AllowUserToDeleteRows=false,AllowUserToResizeRows=false,RowHeadersVisible=false,SelectionMode=DataGridViewSelectionMode.FullRowSelect,MultiSelect=false,AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.None};
    TabPage BuildLocationPage()
    {
        var page=new TabPage("Location Scanner"){Padding=new Padding(10)};
        var actions=new FlowLayoutPanel{Dock=DockStyle.Top,Height=48,WrapContents=false};
        var settings=new ThemeButton{Text="Location Settings",AutoSize=true,Height=38};
        settings.Click+=(_,_)=>{using var d=new SetupForm(config,"LocationScanner");theme.Apply(d);if(d.ShowDialog(this)==DialogResult.OK&&d.Result!=null){try{d.Result.Save(ConfigPath);config.Sections["LocationScanner"]=d.Result.Sections["LocationScanner"];LoadLocationSort();RenderLocation();}catch(Exception ex){MessageBox.Show(this,ex.Message,"Setup");}}};
        locationScan.Click+=(_,_)=>{if(scanner?.Rescan()==true)RefreshLocationStatus();};
        actions.Controls.AddRange([locationScan,settings,locationInfo]);
        AddColumns(locationGrid,[("Ticker",95),("Fixed",55),("Price",78),("Location",155),("Distance %",90),("Up %",82),("Down %",82),("Room %",82),("Confluence",82),("Next Above",155),("Next Below",155),("As Of UK",115),("Status",235)]);
        locationGrid.RowTemplate.Height=34;
        AddMainChartLink(locationGrid);
        locationGrid.CellDoubleClick+=(_,e)=>{if(e.RowIndex>=0&&locationGrid.Rows[e.RowIndex].Tag is ScannerManager.LocationRow row)OpenMainChart(row.Symbol);};
        foreach(var name in new[]{"Distance %","Up %","Down %","Room %","Confluence","Price"}){
            var col=locationGrid.Columns[name]!;
            var menu=new ContextMenuStrip();
            for(int i=0;i<3;i++){int priority=i;menu.Items.Add("Set sort priority "+(i+1),null,(_,_)=>SaveLocationSort(BoardSort.Assign(locationSort,new(name,name!="Distance %"),priority)));}
            menu.Items.Add("Restore default sorts",null,(_,_)=>SaveLocationSort(locationDefaults.ToArray()));
            col.HeaderCell.ContextMenuStrip=menu;
        }
        locationGrid.ColumnHeaderMouseClick+=(_,e)=>{
            if(e.Button!=MouseButtons.Left||e.ColumnIndex<0)return;
            string col=locationGrid.Columns[e.ColumnIndex].Name;
            if(locationGrid.Columns[e.ColumnIndex].HeaderCell.ContextMenuStrip==null)return;
            int index=Array.FindIndex(locationSort,k=>k.Column==col);
            SaveLocationSort((ModifierKeys&Keys.Shift)==Keys.Shift?index>=0?BoardSort.Reverse(locationSort,index):BoardSort.Assign(locationSort,new(col,col!="Distance %"),2):index==0?BoardSort.Reverse(locationSort,0):BoardSort.Promote(locationSort,new(col,col!="Distance %")));
        };
        LoadLocationSort();page.Controls.Add(locationGrid);page.Controls.Add(actions);return page;
    }
    void LoadLocationSort()
    {
        locationSort=BoardSort.Parse(config.Get("LocationScanner","Sort"),locationDefaults,new[]{"Distance %","Up %","Down %","Room %","Confluence","Price"});
        foreach(DataGridViewColumn col in locationGrid.Columns){int i=Array.FindIndex(locationSort,s=>s.Column==col.Name);col.HeaderText=col.Name=="Cached Chart"?"View":(i<0?"":(i+1)+(locationSort[i].Descending?"↓ ":"↑ "))+col.Name;}
    }
    void SaveLocationSort(SortKey[] keys){config.Sections["LocationScanner"]["Sort"]=BoardSort.Format(keys);try{config.Save(ConfigPath);}catch(Exception e){log.Write("WARN","Location sort save: "+e.Message);}LoadLocationSort();PaintLocations();}
    static IComparable? LocationValue(ScannerManager.LocationRow r,string key)=>key switch{
        "Distance %"=>r.Result?.Distance,"Up %"=>r.Result?.Up,"Down %"=>r.Result?.Down,"Room %"=>r.Result?.Room,"Confluence"=>r.Result?.Nearest?.Count,"Price"=>r.Result?.Price,_=>null};
    static string LocationNumber(double? n)=>n.HasValue?n.Value.ToString("0.00",System.Globalization.CultureInfo.InvariantCulture):"N/A";
    static string TargetText(LocationScanner.Zone? z)=>z==null?"N/A":z.Names+" "+LocationNumber(z.Low)+(z.Low==z.High?"":"–"+LocationNumber(z.High));
    void PaintLocations()
    {
        var selected=(locationGrid.CurrentRow?.Tag as ScannerManager.LocationRow)?.Symbol;
        int scroll=locationGrid.FirstDisplayedScrollingRowIndex;
        locationGrid.SuspendLayout();try{
            locationGrid.Rows.Clear();
            foreach(var r in BoardSort.Apply(locationRows,locationSort,LocationValue)){
                var v=r.Result;
                int i=locationGrid.Rows.Add(r.Symbol,r.Fixed?"★":"",LocationNumber(v?.Price),TargetText(v?.Nearest),LocationNumber(v?.Distance),LocationNumber(v?.Up),LocationNumber(v?.Down),LocationNumber(v?.Room),v?.Nearest?.Count.ToString()??"N/A",TargetText(v?.Above),TargetText(v?.Below),v?.AsOf is DateTimeOffset t?CachedChartMath.UKTime(t).ToString("dd MMM HH:mm"):"N/A",r.Status);
                var row=locationGrid.Rows[i];row.Tag=r;
                if(r.Fixed)row.Cells["Fixed"].Style.ForeColor=Color.Goldenrod;
                if(v?.Up>=config.Num("LocationScanner","MinRoomPercent",2))row.Cells["Up %"].Style.ForeColor=theme.Positive;
                if(v?.Down>=config.Num("LocationScanner","MinRoomPercent",2))row.Cells["Down %"].Style.ForeColor=theme.Negative;
                if(r.Symbol==selected)locationGrid.CurrentCell=row.Cells["Ticker"];
            }
            if(scroll>=0&&scroll<locationGrid.Rows.Count)locationGrid.FirstDisplayedScrollingRowIndex=scroll;
        }finally{locationGrid.ResumeLayout();}
    }
    void RenderLocation()
    {
        var rows=scanner?.LocationRows()??LocationScanner.Fixed(config).Select(s=>new ScannerManager.LocationRow(s,true,null,"Disconnected")).ToArray();
        if(!locationRows.SequenceEqual(rows)){locationRows=rows;PaintLocations();}
        RefreshLocationStatus();
    }
    void RefreshLocationStatus()
    {
        locationScan.Enabled=scanner?.ApiConnected==true&&!scanner.Cycling;
        locationInfo.Text=$"{locationRows.Length} tickers • {locationRows.Count(r=>r.Result?.Price!=null)} with price • {scanner?.CycleProgress??"Disconnected"}";
    }
}
