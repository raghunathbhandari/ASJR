namespace ASJR.Scanner;
internal sealed class SetupForm : Form
{
    private readonly Dictionary<string,DataGridView> grids=new();
    public Ini? Result {get;private set;}
    public SetupForm(Ini config,string? only=null)
    {
        Text="ASJR Setup"; Width=960; Height=650; StartPosition=FormStartPosition.CenterParent;Font=new Font("Segoe UI",(float)Math.Clamp(config.Num("UI","FontSize",10),9,13));
        var tabs=new TabControl {Dock=DockStyle.Fill};
        string[] order=["Watchlist","LocationScanner",..V2.Lists,"V2","Discovery","Momentum","Connection","General","Volume","Enrichment","UI"];
        foreach(var section in config.Sections.Where(s=>!Ini.Groups.Contains(s.Key)&&(only==null||s.Key==only)).OrderBy(s=>Array.IndexOf(order,s.Key)>=0?Array.IndexOf(order,s.Key):99))
        {
            var page=new TabPage(V2.Lists.Contains(section.Key)?V2.Name(section.Key):section.Key=="Discovery"?"Legacy Scan Cycle":section.Key);
            var grid=new DataGridView {Dock=DockStyle.Fill,AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill,AllowUserToAddRows=true,AllowUserToDeleteRows=true,RowHeadersVisible=false};
            grid.Columns.Add("Key","Setting"); grid.Columns.Add("Value","Value");grid.Columns[0].FillWeight=38;grid.Columns[1].FillWeight=62;
            foreach(var pair in section.Value.Where(p=>section.Key!="General" || p.Key is not ("ResultsPerGroup" or "CandidatesPerGroup"))) grid.Rows.Add(pair.Key,pair.Value);
            grids.Add(section.Key,grid); page.Controls.Add(grid);tabs.TabPages.Add(page);
        }
        var save=new ThemeButton{Text="Save && apply",AutoSize=true}; var cancel=new ThemeButton{Text="Cancel",AutoSize=true,DialogResult=DialogResult.Cancel};
        var buttons=new FlowLayoutPanel{Dock=DockStyle.Bottom,Height=54,FlowDirection=FlowDirection.RightToLeft,Padding=new Padding(8)};
        buttons.Controls.Add(save);buttons.Controls.Add(cancel);Controls.Add(tabs);Controls.Add(buttons);CancelButton=cancel;
        save.Click+=(_,_)=> {
            try {
                var next=Ini.Parse(config.ToString());
                foreach(var pair in grids) {
                    pair.Value.EndEdit(); var values=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
                    foreach(DataGridViewRow row in pair.Value.Rows) {
                        if(row.IsNewRow)continue;
                        var key=Convert.ToString(row.Cells[0].Value)?.Trim();
                        if(!string.IsNullOrEmpty(key)) values.Add(key,Convert.ToString(row.Cells[1].Value)?.Trim()??"");
                    }
                    next.Sections[pair.Key]=values;
                }
                next.Validate(); Result=next;DialogResult=DialogResult.OK;Close();
            } catch(Exception ex) { MessageBox.Show(this,ex.Message,"Invalid setup"); }
        };
    }
}
