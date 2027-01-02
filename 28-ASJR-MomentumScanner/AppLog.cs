namespace ASJR.Scanner;
internal sealed class AppLog
{
    readonly Queue<string> recent=new();
    readonly string directory;
    static readonly TimeZoneInfo London=TimeZoneInfo.FindSystemTimeZoneById("GMT Standard Time");
    public AppLog(string home){directory=Path.Combine(home,"Logs");Directory.CreateDirectory(directory);}
    public string DirectoryPath=>directory;
    public string CurrentFile=>Path.Combine(directory,TimeZoneInfo.ConvertTime(DateTimeOffset.UtcNow,London).ToString("yyyy-MM-dd")+".log");
    public int Revision{get;private set;}
    public void Write(string level,string message)
    {
        var now=TimeZoneInfo.ConvertTime(DateTimeOffset.UtcNow,London);
        var line=SecurityRedaction.Accounts($"{now:yyyy-MM-dd HH:mm:ss zzz} [{level}] {message.Replace("\r"," ").Replace("\n"," ")}");
        Append(line);
        try{File.AppendAllText(CurrentFile,line+Environment.NewLine);}
        catch(Exception ex){Append("Log file write failed: "+ex.Message);}
    }
    void Append(string line){recent.Enqueue(SecurityRedaction.Accounts(line));while(recent.Count>2500)recent.Dequeue();Revision++;}
    public string Snapshot()=>string.Join(Environment.NewLine,recent);
}
internal sealed class LogForm:Form
{
    readonly AppLog log;
    readonly TextBox output=new(){Dock=DockStyle.Fill,ReadOnly=true,Multiline=true,ScrollBars=ScrollBars.Vertical,WordWrap=true,Font=new Font("Consolas",10.5f)};
    readonly System.Windows.Forms.Timer timer=new(){Interval=500};
    int revision=-1;
    readonly CheckBox follow=new(){Text="Follow latest",Checked=true,AutoSize=true,Padding=new Padding(8,6,0,0)};
    public LogForm(AppLog log,ScannerTheme theme)
    {
        this.log=log;Text="ASJR — Connection & Scanner Logs (UK time)";Width=1100;Height=620;StartPosition=FormStartPosition.CenterParent;Font=new Font("Segoe UI",10);
        var bar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=48,Padding=new Padding(8)};
        var copy=new ThemeButton{Text="Copy logs",AutoSize=true};copy.Click+=(_,_)=>{if(output.TextLength>0)Clipboard.SetText(output.Text);};
        var open=new ThemeButton{Text="Open log folder",AutoSize=true};open.Click+=(_,_)=>System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(log.DirectoryPath){UseShellExecute=true});
        bar.Controls.Add(copy);bar.Controls.Add(open);bar.Controls.Add(follow);follow.CheckedChanged+=(_,_)=>{if(follow.Checked){revision=-1;RefreshLog();}};
        Controls.Add(output);Controls.Add(bar);theme.Apply(this);
        timer.Tick+=(_,_)=>RefreshLog();Shown+=(_,_)=>{RefreshLog();timer.Start();};FormClosed+=(_,_)=>timer.Dispose();
    }
    void RefreshLog(){if(!follow.Checked||output.SelectionLength>0||revision==log.Revision)return;revision=log.Revision;output.Text=log.Snapshot();output.SelectionStart=output.TextLength;output.ScrollToCaret();}
}
