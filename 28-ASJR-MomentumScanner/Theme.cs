namespace ASJR.Scanner;
internal sealed record ScannerTheme(string Name,Color Background,Color Surface,Color Header,Color Text,Color Accent,Color Border,Color Positive,Color Negative,Color Warning)
{
    public static readonly string[] Names=["Monk","Dark","Bright","Blue/Purple"];
    static Color C(int hex)=>Color.FromArgb((hex>>16)&255,(hex>>8)&255,hex&255);
    public static ScannerTheme Get(string name)=>name.ToLowerInvariant() switch {
        "dark"=>new("Dark",C(0x15171a),C(0x202328),C(0x30343a),C(0xe8eaed),C(0xc6cbd1),C(0x3f444a),C(0x74dba2),C(0xff9296),C(0xffc46b)),
        "bright"=>new("Bright",C(0xf0f2f5),C(0xffffff),C(0xe1e7ef),C(0x222a35),C(0x263c58),C(0xc9d1dc),C(0x087744),C(0xb22337),C(0x935500)),
        "blue/purple"=>new("Blue/Purple",C(0x171827),C(0x22243a),C(0x37305d),C(0xe8e8ff),C(0xbfc3ff),C(0x46486b),C(0x75e0b3),C(0xff9ea8),C(0xffd17a)),
        _=>new("Monk",C(0x18181a),C(0x222226),C(0x672332),C(0xf5f5f5),C(0xc5a15a),C(0x51413e),C(0x8de3a8),C(0xff9a96),C(0xffcf7a))
    };
    internal static Color Mix(Color a,Color b,double amount)=>Color.FromArgb((int)Math.Round(a.R+(b.R-a.R)*amount),(int)Math.Round(a.G+(b.G-a.G)*amount),(int)Math.Round(a.B+(b.B-a.B)*amount));
    internal Color DisabledButtonText=>Mix(Text,Header,.18);
    public void Apply(Control root)
    {
        root.BackColor=root is Form or TableLayoutPanel?Background:Surface;
        root.ForeColor=Text;
        if(root is DataGridView grid){
            grid.BackgroundColor=Surface;grid.GridColor=Mix(Surface,Border,.62);grid.EnableHeadersVisualStyles=false;
            grid.BorderStyle=BorderStyle.None;grid.CellBorderStyle=DataGridViewCellBorderStyle.SingleHorizontal;
            grid.ColumnHeadersBorderStyle=DataGridViewHeaderBorderStyle.None;
            grid.DefaultCellStyle.BackColor=Surface;grid.DefaultCellStyle.ForeColor=Text;
            grid.AlternatingRowsDefaultCellStyle.BackColor=Mix(Surface,Header,.13);
            var selected=Mix(Surface,Header,.8);
            grid.DefaultCellStyle.SelectionBackColor=selected;grid.DefaultCellStyle.SelectionForeColor=Text;
            grid.AlternatingRowsDefaultCellStyle.SelectionBackColor=selected;grid.AlternatingRowsDefaultCellStyle.SelectionForeColor=Text;
            grid.DefaultCellStyle.Padding=new Padding(6,0,6,0);
            grid.DefaultCellStyle.Alignment=DataGridViewContentAlignment.MiddleLeft;
            grid.ColumnHeadersDefaultCellStyle.Padding=new Padding(6,3,6,3);
            grid.ColumnHeadersDefaultCellStyle.Alignment=DataGridViewContentAlignment.MiddleLeft;
            grid.ColumnHeadersDefaultCellStyle.BackColor=Header;grid.ColumnHeadersDefaultCellStyle.ForeColor=Accent;
            grid.ColumnHeadersDefaultCellStyle.SelectionBackColor=Header;grid.ColumnHeadersDefaultCellStyle.SelectionForeColor=Accent;
            grid.ColumnHeadersDefaultCellStyle.Font=new Font(grid.Font,FontStyle.Bold);
            grid.ColumnHeadersHeightSizeMode=DataGridViewColumnHeadersHeightSizeMode.DisableResizing;
            grid.ColumnHeadersHeight=Math.Max(32,grid.Font.Height+15);
            grid.RowTemplate.Height=Math.Max(27,grid.Font.Height+10);
            foreach(DataGridViewRow row in grid.Rows)row.Height=grid.RowTemplate.Height;
            if(grid.ContextMenuStrip!=null)Apply(grid.ContextMenuStrip);
        }
        if(root is Button button){
            button.FlatStyle=FlatStyle.Flat;button.FlatAppearance.BorderSize=1;button.FlatAppearance.BorderColor=Border;
            button.FlatAppearance.MouseOverBackColor=Mix(Header,Accent,.12);
            button.FlatAppearance.MouseDownBackColor=Mix(Header,Accent,.21);
            button.UseVisualStyleBackColor=false;button.BackColor=Header;button.ForeColor=Text;button.Cursor=Cursors.Hand;
            if(button is ThemeButton themed){themed.DisabledTextColor=DisabledButtonText;themed.Invalidate();}
        }
        if(root is ContextMenuStrip context){
            context.BackColor=Header;context.ForeColor=Accent;context.Renderer=new ThemeRenderer(this);foreach(ToolStripItem item in context.Items)ApplyItem(item);
        }
        if(root is MenuStrip menu){menu.BackColor=Header;menu.ForeColor=Accent;menu.Renderer=new ThemeRenderer(this);foreach(ToolStripItem item in menu.Items)ApplyItem(item);}
        if(root is StatusStrip strip){strip.BackColor=Header;strip.ForeColor=Text;strip.Renderer=new ThemeRenderer(this);foreach(ToolStripItem item in strip.Items){item.BackColor=Header;item.ForeColor=Text;}}
        foreach(Control child in root.Controls)Apply(child);
    }
    void ApplyItem(ToolStripItem item)
    {
        item.BackColor=Header;item.ForeColor=Accent;
        if(item is ToolStripDropDownItem dropdown){dropdown.DropDown.BackColor=Header;dropdown.DropDown.ForeColor=Accent;dropdown.DropDown.Renderer=new ThemeRenderer(this);foreach(ToolStripItem child in dropdown.DropDownItems)ApplyItem(child);}
    }
    sealed class ThemeRenderer(ScannerTheme t):ToolStripProfessionalRenderer(new ThemeColors(t)){}
    sealed class ThemeColors(ScannerTheme t):ProfessionalColorTable
    {
        public override Color ToolStripDropDownBackground=>t.Header;
        public override Color MenuStripGradientBegin=>t.Header;
        public override Color MenuStripGradientEnd=>t.Header;
        public override Color ImageMarginGradientBegin=>t.Header;
        public override Color ImageMarginGradientMiddle=>t.Header;
        public override Color ImageMarginGradientEnd=>t.Header;
        public override Color MenuItemSelected=>t.Border;
        public override Color MenuItemSelectedGradientBegin=>t.Border;
        public override Color MenuItemSelectedGradientEnd=>t.Border;
        public override Color MenuItemPressedGradientBegin=>t.Border;
        public override Color MenuItemPressedGradientEnd=>t.Border;
        public override Color MenuItemBorder=>t.Accent;
        public override Color MenuBorder=>t.Border;
        public override Color StatusStripGradientBegin=>t.Header;
        public override Color StatusStripGradientEnd=>t.Header;
    }
}

// WinForms flat/native disabled text can ignore ForeColor, producing dark
// text on dark themes. Preserve standard enabled behavior and accessibility;
// only paint the disabled appearance ourselves.
internal sealed class ThemeButton : Button
{
    internal Color DisabledTextColor {get;set;}=SystemColors.GrayText;
    protected override void OnPaint(PaintEventArgs e)
    {
        if(Enabled){base.OnPaint(e);return;}
        using var fill=new SolidBrush(BackColor);
        e.Graphics.FillRectangle(fill,ClientRectangle);
        using var border=new Pen(FlatAppearance.BorderColor);
        if(ClientSize.Width>1&&ClientSize.Height>1)
            e.Graphics.DrawRectangle(border,0,0,ClientSize.Width-1,ClientSize.Height-1);
        var bounds=Rectangle.Inflate(ClientRectangle,-4,-2);
        if(bounds.Width>0&&bounds.Height>0)
            TextRenderer.DrawText(e.Graphics,Text,Font,bounds,DisabledTextColor,
                TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.SingleLine|TextFormatFlags.EndEllipsis|TextFormatFlags.HidePrefix);
    }
    protected override void OnEnabledChanged(EventArgs e)
    {
        base.OnEnabledChanged(e);Invalidate();
    }
}
