namespace ASJR.Scanner;
internal sealed class SetupForm : Form
{
    private readonly Dictionary<string,DataGridView> grids=new();
    public Ini? Result {get;private set;}
    public SetupForm(Ini config)
    {
        Text="ASJR Setup"; Width=670; Height=570; StartPosition=FormStartPosition.CenterParent;
        var tabs=new TabControl {Dock=DockStyle.Fill};
        foreach(var section in config.Sections.Where(s=>!Ini.Groups.Contains(s.Key)))
        {
            var page=new TabPage(section.Key);
            var grid=new DataGridView {Dock=DockStyle.Fill,AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill,AllowUserToAddRows=true,AllowUserToDeleteRows=true,RowHeadersVisible=false};
            grid.Columns.Add("Key","Setting"); grid.Columns.Add("Value","Value");
            foreach(var pair in section.Value.Where(p=>section.Key!="General" || p.Key is not ("ResultsPerGroup" or "CandidatesPerGroup"))) grid.Rows.Add(pair.Key,pair.Value);
            grids.Add(section.Key,grid); page.Controls.Add(grid);tabs.TabPages.Add(page);
        }
        var save=new Button{Text="Save && apply",AutoSize=true}; var cancel=new Button{Text="Cancel",AutoSize=true,DialogResult=DialogResult.Cancel};
        var buttons=new FlowLayoutPanel{Dock=DockStyle.Bottom,Height=46,FlowDirection=FlowDirection.RightToLeft,Padding=new Padding(8)};
        buttons.Controls.Add(save);buttons.Controls.Add(cancel);Controls.Add(tabs);Controls.Add(buttons);CancelButton=cancel;
        save.Click+=(_,_)=> {
            try {
                var next=new Ini();
                foreach(var pair in grids) {
                    pair.Value.EndEdit(); var values=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
                    foreach(DataGridViewRow row in pair.Value.Rows) {
                        if(row.IsNewRow)continue;
                        var key=Convert.ToString(row.Cells[0].Value)?.Trim();
                        if(!string.IsNullOrEmpty(key)) values.Add(key,Convert.ToString(row.Cells[1].Value)?.Trim()??"");
                    }
                    next.Sections.Add(pair.Key,values);
                }
                next.Validate(); Result=next;DialogResult=DialogResult.OK;Close();
            } catch(Exception ex) { MessageBox.Show(this,ex.Message,"Invalid setup"); }
        };
    }
}
