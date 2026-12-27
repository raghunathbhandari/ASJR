using System.Drawing.Drawing2D;
using System.Globalization;

namespace ASJR.Scanner;

// Read-only chart data derived from the scanner's existing OHLCV cache.
internal sealed record CachedChartSnapshot(DateTimeOffset Cutoff,V2.Candle[] Minute,V2.Candle[] Daily);
// Deliberately independent of the green/purple candle palette.
internal static class ChartReferencePalette
{
    // ASJR_OrderFlow_v2/web/chart-core.js: Monk scheme + dark reference palette.
    internal static readonly Color Prior=Color.FromArgb(219,75,81),Premarket=Color.FromArgb(97,155,241),
        Opening=Color.FromArgb(232,198,77),Session=Color.FromArgb(253,230,138),
        Vwap=Color.FromArgb(209,184,121),Signal=Color.FromArgb(242,244,245),Last=Color.FromArgb(200,214,223);
}
internal static class CachedChartMath
{
    internal static readonly TimeZoneInfo UK=TimeZoneInfo.FindSystemTimeZoneById("GMT Standard Time");
    static readonly TimeZoneInfo Eastern=TimeZoneInfo.FindSystemTimeZoneById("Eastern Standard Time");
    public static DateTimeOffset At(DateTime day,int hour,int minute=0){
        var t=DateTime.SpecifyKind(day.Date.AddHours(hour).AddMinutes(minute),DateTimeKind.Unspecified);
        return new(t,Eastern.GetUtcOffset(t));
    }
    public static DateTimeOffset UKTime(DateTimeOffset at)=>TimeZoneInfo.ConvertTime(at,UK);
    public static V2.Candle[] Session(CachedChartSnapshot s,DateTime day,bool rthOnly)
        =>s.Minute.Where(b=>V2History.Valid(b)&&b.At.AddMinutes(1)<=s.Cutoff&&MarketMath.ET(b.At).Date==day.Date
            &&b.At>=At(day,rthOnly?9:4,rthOnly?30:0)&&b.At<At(day,rthOnly?16:20))
            .GroupBy(b=>b.At).Select(g=>g.Last()).OrderBy(b=>b.At).ToArray();
    public static V2.Candle[] Aggregate(V2.Candle[] minute,DateTime day,int tf)
    {
        if(tf==1)return minute;
        if(tf is not (5 or 15 or 30 or 60))throw new ArgumentOutOfRangeException(nameof(tf));
        // Align to the three separate exchange sessions; never straddle the
        // RTH open/close or invent missing/partial buckets.
        var groups=new List<V2.Candle>();
        foreach(var (start,end) in new[]{(At(day,4),At(day,9,30)),(At(day,9,30),At(day,16)),(At(day,16),At(day,20))}){
            foreach(var g in minute.Where(b=>b.At>=start&&b.At<end).GroupBy(b=>(int)((b.At-start).TotalMinutes/tf))){
                var a=g.OrderBy(b=>b.At).ToArray();var expected=start.AddMinutes(g.Key*tf);
                if(a.Length!=tf||expected.AddMinutes(tf)>end||a.Where((b,i)=>b.At!=expected.AddMinutes(i)).Any())continue;
                groups.Add(new(expected,a[0].Open,a.Max(b=>b.High),a.Min(b=>b.Low),a[^1].Close,a.Sum(b=>b.Volume)));
            }
        }
        return groups.OrderBy(b=>b.At).ToArray();
    }
    internal sealed record Level(string Name,double Price,Color Color);
    public static Level[] Levels(CachedChartSnapshot s,DateTime day,int openingMinutes)
    {
        var output=new List<Level>();
        var prior=s.Daily.Where(b=>V2History.Valid(b)&&b.At.UtcDateTime.Date<day.Date&&b.At.UtcDateTime.Date<MarketMath.ET(s.Cutoff).Date).OrderBy(b=>b.At).LastOrDefault();
        var daily=ChartReferencePalette.Prior;var pre=ChartReferencePalette.Premarket;var opening=ChartReferencePalette.Opening;var rth=ChartReferencePalette.Session;
        if(prior!=null){string date=prior.At.ToString("dd MMM",CultureInfo.InvariantCulture);output.Add(new("PDH "+date,prior.High,daily));output.Add(new("PDL "+date,prior.Low,daily));}
        var all=Session(s,day,false);var pm=all.Where(b=>b.At<At(day,9,30)).ToArray();
        if(pm.Length>0){output.Add(new("PMH*",pm.Max(b=>b.High),pre));output.Add(new("PML*",pm.Min(b=>b.Low),pre));}
        var regular=all.Where(b=>b.At>=At(day,9,30)&&b.At<At(day,16)).ToArray();
        if(regular.Length>0){output.Add(new("HOD*",regular.Max(b=>b.High),rth));output.Add(new("LOD*",regular.Min(b=>b.Low),rth));}
        var or=regular.Take(openingMinutes).ToArray();
        if(openingMinutes>0&&or.Length==openingMinutes&&or.Select((b,i)=>b.At==At(day,9,30).AddMinutes(i)).All(x=>x)){
            output.Add(new("ORH "+openingMinutes+"m",or.Max(b=>b.High),opening));output.Add(new("ORL "+openingMinutes+"m",or.Min(b=>b.Low),opening));
        }
        return output.ToArray();
    }
    public static (DateTimeOffset At,double Price)[] Vwap(CachedChartSnapshot s,DateTime day)
    {
        double vol=0,pv=0;
        return Session(s,day,true).Select(b=>{
            vol+=b.Volume;pv+=(b.High+b.Low+b.Close)/3*b.Volume;
            return (b.At,vol>0?pv/vol:double.NaN);
        }).Where(x=>double.IsFinite(x.Item2)).ToArray();
    }
}

internal sealed class CachedCandleChartForm : Form
{
    readonly Func<CachedChartSnapshot?> reload;
    readonly int openingMinutes;
    readonly V2.Signal? signal;
    readonly DateTime signalDate;
    CachedChartSnapshot snapshot;
    readonly CandlePlot plot=new();
    readonly ComboBox date=new(){DropDownStyle=ComboBoxStyle.DropDownList,Width=138};
    readonly CheckBox rth=new(){Text="RTH only",AutoSize=true},levels=new(){Text="Levels",AutoSize=true,Checked=true},labels=new(){Text="Labels",AutoSize=true,Checked=true},vwap=new(){Text="VWAP ~",AutoSize=true,Checked=true};
    readonly Label info=new(){AutoSize=false,Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleLeft};
    readonly Label status=new(){AutoSize=false,Dock=DockStyle.Bottom,Height=34,TextAlign=ContentAlignment.MiddleLeft};
    readonly Dictionary<int,ThemeButton> buttons=new();
    int tf=1;bool updating;
    public CachedCandleChartForm(string symbol,string strategy,CachedChartSnapshot snapshot,Func<CachedChartSnapshot?> reload,int openingMinutes,V2.Signal? signal)
    {
        this.snapshot=snapshot;this.reload=reload;this.openingMinutes=openingMinutes;this.signal=signal;
        signalDate=MarketMath.ET(snapshot.Cutoff).Date;
        Text=$"ASJR Candle Viewer | {symbol} | {strategy}";Width=1360;Height=850;MinimumSize=new Size(850,530);
        Font=new Font("Segoe UI",10);StartPosition=FormStartPosition.CenterParent;
        var toolbar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=75,Padding=new Padding(8,4,8,4),WrapContents=true,AutoScroll=true};
        toolbar.Controls.Add(new Label{Text=symbol+"  |  "+strategy,AutoSize=true,Padding=new Padding(0,8,8,0),Font=new Font(Font,FontStyle.Bold)});
        foreach(int n in new[]{1,5,15,30,60}){
            int frame=n;var button=Button(n==60?"1H":n+"m",()=>{tf=frame;ShowSession();});
            button.MinimumSize=new Size(42,28);buttons[n]=button;toolbar.Controls.Add(button);
        }
        toolbar.Controls.AddRange([date,rth,levels,labels,vwap,Button("Fit",()=>plot.Fit()),Button("Latest",()=>plot.SelectLatest()),Button("‹",()=>plot.Step(-1)),Button("›",()=>plot.Step(1)),Button("Reload cache",Reload)]);
        var readout=new Panel{Dock=DockStyle.Top,Height=40,Padding=new Padding(10,0,10,0)};readout.Controls.Add(info);
        Controls.Add(plot);Controls.Add(status);Controls.Add(readout);Controls.Add(toolbar);
        ScannerTheme.Get("Dark").Apply(this);
        plot.BackColor=CandlePlot.Bg;plot.ForeColor=CandlePlot.TextColor;info.ForeColor=CandlePlot.TextColor;status.ForeColor=CandlePlot.TextColor;
        plot.Selected+=Readout;
        date.SelectedIndexChanged+=(_,_)=>{if(!updating)ShowSession();};
        rth.CheckedChanged+=(_,_)=>ShowSession();
        levels.CheckedChanged+=(_,_)=>ApplyOverlays();labels.CheckedChanged+=(_,_)=>ApplyOverlays();vwap.CheckedChanged+=(_,_)=>ApplyOverlays();
        LoadDates(signalDate);ShowSession();
    }
    ThemeButton Button(string text,Action action){var b=new ThemeButton{Text=text,AutoSize=true,Height=30,Margin=new Padding(3,1,3,1)};b.Click+=(_,_)=>action();return b;}
    DateTime Day=>date.SelectedItem is DateTime d?d:signalDate;
    void LoadDates(DateTime preferred)
    {
        updating=true;date.BeginUpdate();
        try{
            date.Items.Clear();
            foreach(var day in snapshot.Minute.Where(b=>b.At.AddMinutes(1)<=snapshot.Cutoff).Select(b=>MarketMath.ET(b.At).Date).Append(signalDate).Distinct().OrderByDescending(x=>x))date.Items.Add(day);
            date.FormatString="dd MMM yyyy";date.FormattingEnabled=true;date.SelectedItem=preferred;if(date.SelectedIndex<0)date.SelectedItem=signalDate;
        }finally{date.EndUpdate();updating=false;}
    }
    void Reload()
    {
        try{
            if(reload() is not { } next){status.Text="Scanner context changed; reopen this chart to reload.";return;}
            snapshot=next;var day=Day;LoadDates(day);ShowSession();
        }catch(Exception ex){status.Text="Cache reload failed: "+ex.Message;}
    }
    void ShowSession()
    {
        if(updating)return;
        var day=Day;var raw=CachedChartMath.Session(snapshot,day,rth.Checked);
        var bars=CachedChartMath.Aggregate(raw,day,tf);
        foreach(var pair in buttons){pair.Value.BackColor=pair.Key==tf?Color.FromArgb(57,74,66):Color.FromArgb(48,52,58);pair.Value.ForeColor=pair.Key==tf?Color.FromArgb(137,230,177):CandlePlot.TextColor;}
        plot.LoadBars(bars,tf,day,signalDate==day?signal:null);
        ApplyOverlays();Readout(bars.LastOrDefault());
        status.Text=$"Local cache • {day:dd MMM yyyy} ET • {raw.Length:N0} observed 1m / {bars.Length:N0} displayed • cutoff {CachedChartMath.UKTime(snapshot.Cutoff):dd MMM HH:mm} UK • * observed levels; VWAP ~ OHLCV estimate";
        if(bars.Length==0)status.Text+=" • No complete candles for this view";
    }
    void ApplyOverlays()=>plot.Overlays(levels.Checked?CachedChartMath.Levels(snapshot,Day,openingMinutes):[],vwap.Checked?CachedChartMath.Vwap(snapshot,Day):[],labels.Checked);
    void Readout(V2.Candle? b){
        info.Text=b==null?"No cached candle available for this date/timeframe."
            :$"{CachedChartMath.UKTime(b.At):dd MMM HH:mm} UK   |   O {b.Open:N2}   H {b.High:N2}   L {b.Low:N2}   C {b.Close:N2}   |   Change $ {b.Close-b.Open:+0.00;-0.00;0.00}   ({100*(b.Close/b.Open-1):+0.00;-0.00;0.00}%)   |   Volume {b.Volume:N0}";
    }
}

internal sealed class CandlePlot : Control
{
    // DeepChart-inspired green/purple hollow bodies, OrderFlow V2 dark base.
    internal static readonly Color Bg=Color.FromArgb(17,19,21),TextColor=Color.FromArgb(200,208,215);
    static readonly Color Up=Color.FromArgb(56,185,120),Down=Color.FromArgb(169,123,233),Border=Color.FromArgb(52,59,66);
    V2.Candle[] bars=[];CachedChartMath.Level[] refs=[];(DateTimeOffset At,double Price)[] vwap=[];
    V2.Signal? signal;DateTime day;int tf=1,selected=-1;
    bool showLabels=true,dragging;float dragX;double dragStart,first,last,left,right;
    Point? cursor;
    RectangleF priceRect,volumeRect;
    internal event Action<V2.Candle?>? Selected;
    public CandlePlot(){Dock=DockStyle.Fill;DoubleBuffered=true;ResizeRedraw=true;TabStop=true;BackColor=Bg;ForeColor=TextColor;}
    public void LoadBars(V2.Candle[] input,int minutes,DateTime date,V2.Signal? entry)
    {
        bars=input;tf=minutes;day=date;signal=entry;selected=bars.Length-1;cursor=null;
        first=bars.Length==0?0:Minute(bars[0].At);last=bars.Length==0?1:Minute(bars[^1].At)+tf;Fit();
    }
    public void Overlays(CachedChartMath.Level[] levels,(DateTimeOffset At,double Price)[] points,bool labels){refs=levels;vwap=points;showLabels=labels;Invalidate();}
    static double Minute(DateTimeOffset at)=>at.ToUnixTimeSeconds()/60d;
    static DateTimeOffset Stamp(double minute)=>DateTimeOffset.FromUnixTimeSeconds((long)Math.Round(minute*60));
    public void Fit(){left=first;right=Math.Max(first+tf,last);Invalidate();}
    public void SelectLatest(){if(bars.Length==0)return;SelectIndex(bars.Length-1,true);}
    public void Step(int direction){if(bars.Length==0)return;SelectIndex(Math.Clamp(selected+direction,0,bars.Length-1),true);}
    void SelectIndex(int i,bool reveal)
    {
        selected=i;var at=Minute(bars[i].At)+tf*.5;
        if(reveal&&(at<left||at>right)){var span=right-left;left=Math.Clamp(at-span*.5,first,Math.Max(first,last-span));right=left+span;}
        Selected?.Invoke(bars[i]);Invalidate();
    }
    float X(double minute)=>priceRect.Left+(float)((minute-left)/Math.Max(1,right-left)*priceRect.Width);
    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);var g=e.Graphics;g.Clear(Bg);g.SmoothingMode=SmoothingMode.AntiAlias;
        using var text=new SolidBrush(TextColor);using var border=new Pen(Border);using var hollow=new SolidBrush(Bg);
        if(bars.Length==0){g.DrawString("No cached candles for this session or timeframe.",Font,text,20,24);return;}
        float w=ClientSize.Width,h=ClientSize.Height;if(w<250||h<180)return;
        float margin=Math.Max(112,Font.Height*8);
        priceRect=new RectangleF(16,12,w-margin-16,h*.74f-18);
        volumeRect=new RectangleF(priceRect.Left,priceRect.Bottom+12,priceRect.Width,h-priceRect.Bottom-42);
        var visible=bars.Where(b=>Minute(b.At)+tf>left&&Minute(b.At)<right).ToArray();if(visible.Length==0)return;
        double lo=visible.Min(b=>b.Low),hi=visible.Max(b=>b.High);double pad=Math.Max((hi-lo)*.1,Math.Max(.01,Math.Abs(hi)*.0005));lo-=pad;hi+=pad;
        float Y(double p)=>priceRect.Bottom-(float)((p-lo)/(hi-lo)*priceRect.Height);
        double peak=Math.Max(1,visible.Max(b=>b.Volume));
        float body=Math.Clamp(priceRect.Width/(float)(right-left)*tf*.65f,1,26);
        // Premarket and postmarket shading, real elapsed time retained across gaps.
        void Shade(DateTimeOffset a,DateTimeOffset b){
            float x1=Math.Max(priceRect.Left,X(Minute(a))),x2=Math.Min(priceRect.Right,X(Minute(b)));
            if(x2>x1){using var shade=new SolidBrush(Color.FromArgb(24,100,130,160));g.FillRectangle(shade,x1,priceRect.Top,x2-x1,volumeRect.Bottom-priceRect.Top);}
        }
        Shade(CachedChartMath.At(day,4),CachedChartMath.At(day,9,30));Shade(CachedChartMath.At(day,16),CachedChartMath.At(day,20));
        for(int i=0;i<=6;i++){double p=lo+(hi-lo)*i/6;float y=Y(p);g.DrawLine(border,priceRect.Left,y,priceRect.Right,y);g.DrawString(p.ToString("N2"),Font,text,priceRect.Right+6,y-Font.Height/2f);}
        g.DrawLine(border,priceRect.Right,priceRect.Top,priceRect.Right,volumeRect.Bottom);g.DrawLine(border,volumeRect.Left,volumeRect.Top,volumeRect.Right,volumeRect.Top);
        g.DrawString("Volume",Font,text,volumeRect.Left+3,volumeRect.Top+3);
        g.DrawString(peak.ToString("N0"),Font,text,volumeRect.Right+6,volumeRect.Top);
        var state=g.Save();g.SetClip(RectangleF.FromLTRB(priceRect.Left,priceRect.Top,priceRect.Right,volumeRect.Bottom));
        foreach(var c in visible){
            float x=X(Minute(c.At)+tf*.5),o=Y(c.Open),close=Y(c.Close);var color=c.Close>=c.Open?Up:Down;
            using var pen=new Pen(color,1f);using var fill=new SolidBrush(Color.FromArgb(100,color));
            g.DrawLine(pen,x,Y(c.High),x,Y(c.Low));
            float top=Math.Min(o,close),height=Math.Max(1,Math.Abs(o-close));g.FillRectangle(hollow,x-body/2,top,body,height);
            g.DrawRectangle(pen,x-body/2,top,body,height);
            float vh=(float)(c.Volume/peak*Math.Max(1,volumeRect.Height-8));g.FillRectangle(fill,x-body/2,volumeRect.Bottom-vh,body,vh);
        }
        using(var vp=new Pen(ChartReferencePalette.Vwap,2f))
            for(int i=1;i<vwap.Length;i++)if(vwap[i].At-vwap[i-1].At==TimeSpan.FromMinutes(1))
                g.DrawLine(vp,X(Minute(vwap[i-1].At)+.5),Y(vwap[i-1].Price),X(Minute(vwap[i].At)+.5),Y(vwap[i].Price));
        var drawn=new List<(string Name,double Price,Color Color)>();
        void Line(string name,double p,Color color,DashStyle dash,float width=1.7f){
            if(p<lo||p>hi)return;float y=Y(p);using var line=new Pen(color,width){DashStyle=dash};g.DrawLine(line,priceRect.Left,y,priceRect.Right,y);drawn.Add((name,p,color));
        }
        foreach(var r in refs){
            // Same hierarchy as the web chart: major/daily solid, premarket
            // dashed, opening dotted. Intraday extremes use dash-dot.
            var style=r.Color==ChartReferencePalette.Prior?DashStyle.Solid:r.Color==ChartReferencePalette.Opening?DashStyle.Dot:r.Color==ChartReferencePalette.Session?DashStyle.DashDot:DashStyle.Dash;
            Line(r.Name,r.Price,r.Color,style,r.Color==ChartReferencePalette.Prior?2.2f:1.8f);
        }
        if(signal!=null){
            Line("Signal level",signal.Level,ChartReferencePalette.Signal,DashStyle.DashDot,2f);
            float sx=X(Minute(signal.At));if(sx>=priceRect.Left&&sx<=priceRect.Right){using var p=new Pen(ChartReferencePalette.Signal,1.8f){DashStyle=DashStyle.Dot};g.DrawLine(p,sx,priceRect.Top,sx,volumeRect.Bottom);using var gold=new SolidBrush(ChartReferencePalette.Signal);g.DrawString(signal.Side+" "+CachedChartMath.UKTime(signal.At).ToString("HH:mm")+" UK",Font,gold,sx+3,priceRect.Top+2);}
        }
        Line("Last",bars[^1].Close,ChartReferencePalette.Last,DashStyle.Dot,1.3f);
        if(selected>=0&&selected<bars.Length){float x=X(Minute(bars[selected].At)+tf*.5);if(x>=priceRect.Left&&x<=priceRect.Right){using var pen=new Pen(Color.FromArgb(132,168,176),1){DashStyle=DashStyle.Dot};g.DrawLine(pen,x,priceRect.Top,x,volumeRect.Bottom);}}
        if(cursor is Point pt&&priceRect.Contains(pt)){using var p=new Pen(Color.FromArgb(132,168,176)){DashStyle=DashStyle.Dot};g.DrawLine(p,priceRect.Left,pt.Y,priceRect.Right,pt.Y);}
        g.Restore(state);
        if(showLabels){
            var ordered=drawn.OrderBy(r=>Y(r.Price)).ToArray();
            using var labelFont=new Font(Font,FontStyle.Bold);
            float labelHeight=labelFont.Height+4;
            var positions=new float[ordered.Length];
            for(int i=0;i<ordered.Length;i++){
                float wanted=Math.Clamp(Y(ordered[i].Price)-labelHeight/2,priceRect.Top,Math.Max(priceRect.Top,priceRect.Bottom-labelHeight));
                positions[i]=i==0?wanted:Math.Max(wanted,positions[i-1]+labelHeight);
            }
            // Backward pass keeps close levels at the bottom readable too.
            if(positions.Length>0&&positions[^1]+labelHeight>priceRect.Bottom){
                positions[^1]=priceRect.Bottom-labelHeight;
                for(int i=positions.Length-2;i>=0;i--)positions[i]=Math.Min(positions[i],positions[i+1]-labelHeight);
            }
            using var background=new SolidBrush(Color.FromArgb(240,Bg));
            for(int i=0;i<ordered.Length;i++){
                var r=ordered[i];float y=positions[i];
                if(y<priceRect.Top||y+labelHeight>priceRect.Bottom+.1f)continue;
                string label=r.Name+" "+r.Price.ToString("N2");
                var size=g.MeasureString(label,labelFont);float x=priceRect.Left+13;
                using var brush=new SolidBrush(r.Color);using var leader=new Pen(r.Color,1.2f);
                g.DrawLine(leader,priceRect.Left,Y(r.Price),x,y+labelHeight/2);
                g.FillRectangle(background,x,y,size.Width+8,labelHeight);
                g.FillRectangle(brush,x,y,3,labelHeight);
                g.DrawString(label,labelFont,brush,x+6,y+1);
            }
        }
        for(int i=0;i<=6;i++){double t=left+(right-left)*i/6;string stamp=CachedChartMath.UKTime(Stamp(t)).ToString("HH:mm");float x=X(t);var size=g.MeasureString(stamp,Font);g.DrawString(stamp,Font,text,Math.Clamp(x-size.Width/2,priceRect.Left,priceRect.Right-size.Width),volumeRect.Bottom+7);}
        g.DrawString("UK",Font,text,volumeRect.Right+6,volumeRect.Bottom+7);
    }
    protected override void OnMouseWheel(MouseEventArgs e)
    {
        base.OnMouseWheel(e);if(bars.Length<2||priceRect.Width<=0)return;
        double ratio=Math.Clamp((e.X-priceRect.Left)/priceRect.Width,0,1),span=right-left;
        double next=Math.Clamp(span*(e.Delta>0?.76:1.32),Math.Min(last-first,tf*12),last-first);
        double anchor=left+span*ratio;left=Math.Clamp(anchor-next*ratio,first,Math.Max(first,last-next));right=left+next;Invalidate();
    }
    protected override void OnMouseDown(MouseEventArgs e){base.OnMouseDown(e);if(e.Button==MouseButtons.Left&&bars.Length>0&&priceRect.Width>0){Focus();dragging=true;Capture=true;dragX=e.X;dragStart=left;}}
    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);if(bars.Length==0||priceRect.Width<=0)return;cursor=e.Location;
        if(dragging){double span=right-left;left=Math.Clamp(dragStart-(e.X-dragX)/priceRect.Width*span,first,Math.Max(first,last-span));right=left+span;}
        else if(e.X>=priceRect.Left&&e.X<=priceRect.Right){double t=left+(e.X-priceRect.Left)/priceRect.Width*(right-left);int low=0,high=bars.Length;while(low<high){int mid=(low+high)/2;if(Minute(bars[mid].At)<=t)low=mid+1;else high=mid;}int i=low-1;if(i>=0&&i<bars.Length&&t<Minute(bars[i].At)+tf&&i!=selected)SelectIndex(i,false);}
        Invalidate();
    }
    protected override void OnMouseUp(MouseEventArgs e){base.OnMouseUp(e);dragging=false;Capture=false;}
    protected override void OnMouseCaptureChanged(EventArgs e){base.OnMouseCaptureChanged(e);if(!Capture)dragging=false;}
    protected override void OnMouseLeave(EventArgs e){base.OnMouseLeave(e);cursor=null;Invalidate();}
}
