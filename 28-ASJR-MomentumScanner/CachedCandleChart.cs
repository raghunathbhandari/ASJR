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
        =>MarketMath.DayCandles(s.Minute,day,s.Cutoff,rthOnly);
    public static V2.Candle[] Aggregate(V2.Candle[] minute,DateTime day,int tf,bool observedOnly=false)
    {
        if(tf==1)return minute;
        if(tf==1440){
            var a=minute.OrderBy(b=>b.At).ToArray();
            return a.Length==0?[]:[new(At(day,0),a[0].Open,a.Max(b=>b.High),a.Min(b=>b.Low),a[^1].Close,a.Sum(b=>b.Volume))];
        }
        if(tf is not (5 or 15 or 30 or 60 or 240))throw new ArgumentOutOfRangeException(nameof(tf));
        // Fixed ET session boundaries. The standalone viewer keeps strict
        // complete groups; compact MainChart draws observed groups (including
        // sparse/partial periods) without synthesising missing minute prices.
        var groups=new List<V2.Candle>();
        var close=At(day,MarketMath.RegularCloseHour(day));
        foreach(var (start,end) in new[]{(At(day,0),At(day,4)),(At(day,4),At(day,9,30)),(At(day,9,30),close),(close,At(day,20)),(At(day,20),At(day.AddDays(1),0))}){
            foreach(var g in minute.Where(b=>b.At>=start&&b.At<end).GroupBy(b=>(int)((b.At-start).TotalMinutes/tf))){
                var a=g.OrderBy(b=>b.At).ToArray();var expected=start.AddMinutes(g.Key*tf);
                if(!observedOnly&&(a.Length!=tf||expected.AddMinutes(tf)>end||a.Where((b,i)=>b.At!=expected.AddMinutes(i)).Any()))continue;
                groups.Add(new(expected,a[0].Open,a.Max(b=>b.High),a.Min(b=>b.Low),a[^1].Close,a.Sum(b=>b.Volume)));
            }
        }
        return groups.OrderBy(b=>b.At).ToArray();
    }
    internal static readonly int[] Timeframes=[1,5,15,30,60,240,1440];
    internal static string FrameName(int tf)=>tf switch{60=>"1H",240=>"4H",1440=>"1D",_=>tf+"m"};
    internal sealed record ChartDay(DateTime Day,V2.Candle[] Bars,Level[] Levels,(DateTimeOffset At,double Price)[] Vwap,double Start,double End)
    {
        public double Position(DateTimeOffset at)=>Start+(at-Bars[0].At).TotalMinutes;
        public DateTimeOffset Time(double position)=>Bars[0].At.AddMinutes(position-Start);
    }
    public static ChartDay[] Timeline(CachedChartSnapshot snapshot,bool rthOnly,int tf,int openingMinutes,bool observedOnly=false)
    {
        var days=new List<ChartDay>();double start=0;
        if(tf==1440){
            var cutoffDay=MarketMath.ET(snapshot.Cutoff).Date;
            var dates=snapshot.Minute.Where(b=>V2History.Valid(b)&&MarketMath.Completed(b.At,1,snapshot.Cutoff)).Select(b=>MarketMath.ET(b.At).Date).Distinct().ToHashSet();
            var daily=snapshot.Daily.Where(b=>V2History.Valid(b)&&b.At.UtcDateTime.Date<cutoffDay).GroupBy(b=>b.At.UtcDateTime.Date).ToDictionary(g=>g.Key,g=>g.Last());
            // The daily cache is RTH only; never use it as extended-hours OHLCV.
            if(rthOnly)dates.UnionWith(daily.Keys);
            foreach(var day in dates.OrderBy(d=>d)){
                var bars=rthOnly&&daily.TryGetValue(day,out var cached)?new[]{cached with{At=At(day,0)}}:Aggregate(Session(snapshot,day,rthOnly),day,tf,true);
                if(bars.Length==0)continue;
                days.Add(new(day,bars,Levels(snapshot,day,openingMinutes),Vwap(snapshot,day),start,start+tf));start+=tf;
            }
            return days.ToArray();
        }
        foreach(var group in snapshot.Minute.Where(b=>V2History.Valid(b)&&MarketMath.Completed(b.At,1,snapshot.Cutoff))
            .GroupBy(b=>MarketMath.ET(b.At).Date).OrderBy(g=>g.Key)){
            var local=snapshot with {Minute=group.ToArray()};
            var bars=Aggregate(Session(local,group.Key,rthOnly),group.Key,tf,observedOnly);
            if(bars.Length==0)continue;
            double end=start+(bars[^1].At-bars[0].At).TotalMinutes+tf;
            days.Add(new(group.Key,bars,Levels(local,group.Key,openingMinutes),Vwap(local,group.Key),start,end));
            start=end; // no blank nights, holidays or uncached days; intraday gaps remain.
        }
        return days.ToArray();
    }
    public static (double Left,double Right) ClampWindow(double total,double start,double span)
    {
        if(total<=0)return (0,1);
        span=Math.Clamp(span,Math.Min(1,total),total);
        start=Math.Clamp(start,0,total-span);
        return (start,start+span);
    }
    internal static (RectangleF Price,RectangleF Volume) CompactBounds(float width,float height,int fontHeight,bool profiles)
    {
        float margin=Math.Min(72,Math.Max(53,fontHeight*5));
        float top=profiles?(width<580?fontHeight*2+5:fontHeight+7):7;
        float plotHeight=Math.Max(30,(height-top-25)*.80f);
        var price=new RectangleF(6,top,Math.Max(20,width-margin-6),plotHeight);
        return (price,new RectangleF(price.Left,price.Bottom+4,price.Width,Math.Max(8,height-price.Bottom-25)));
    }
    internal sealed record Level(string Name,double Price,Color Color);
    public static Level[] Levels(CachedChartSnapshot s,DateTime day,int openingMinutes)
    {
        var output=new List<Level>();
        var prior=s.Daily.Where(b=>V2History.Valid(b)&&b.At.UtcDateTime.Date<day.Date&&b.At.UtcDateTime.Date<MarketMath.ET(s.Cutoff).Date).OrderBy(b=>b.At).LastOrDefault();
        var daily=ChartReferencePalette.Prior;var pre=ChartReferencePalette.Premarket;var opening=ChartReferencePalette.Opening;var rth=ChartReferencePalette.Session;
        if(prior!=null){string date=prior.At.ToString("dd MMM",CultureInfo.InvariantCulture);output.Add(new("PDH "+date,prior.High,daily));output.Add(new("PDL "+date,prior.Low,daily));}
        var all=Session(s,day,false);var pm=all.Where(b=>MarketMath.IsPremarket(b.At)).ToArray();
        if(pm.Length>0){output.Add(new("PMH*",pm.Max(b=>b.High),pre));output.Add(new("PML*",pm.Min(b=>b.Low),pre));}
        var regular=all.Where(b=>MarketMath.IsRth(b.At)).ToArray();
        if(all.Length>0){output.Add(new("HOD*",all.Max(b=>b.High),rth));output.Add(new("LOD*",all.Min(b=>b.Low),rth));}
        var or=regular.Take(openingMinutes).ToArray();
        if(openingMinutes>0&&or.Length==openingMinutes&&or.Select((b,i)=>b.At==At(day,9,30).AddMinutes(i)).All(x=>x)){
            output.Add(new("ORH "+openingMinutes+"m",or.Max(b=>b.High),opening));output.Add(new("ORL "+openingMinutes+"m",or.Min(b=>b.Low),opening));
        }
        return output.ToArray();
    }
    public static (DateTimeOffset At,double Price)[] Vwap(CachedChartSnapshot s,DateTime day)
    {
        double vol=0,pv=0;
        return Session(s,day,false).Select(b=>{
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
    readonly HScrollBar scroll=new(){Dock=DockStyle.Bottom,Height=20};
    readonly CheckBox rth=new(){Text="RTH only",AutoSize=true},levels=new(){Text="Levels",AutoSize=true,Checked=true},labels=new(){Text="Labels",AutoSize=true,Checked=true},vwap=new(){Text="VWAP ~",AutoSize=true,Checked=true},profiles=new(){Text="Profiles ~",AutoSize=true,Checked=true};
    readonly Label info=new(){AutoSize=false,Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleLeft};
    readonly Label status=new(){AutoSize=false,Dock=DockStyle.Bottom,Height=34,TextAlign=ContentAlignment.MiddleLeft};
    readonly Dictionary<int,ThemeButton> buttons=new();
    int tf=1;bool syncingScroll;
    readonly bool compact;
    readonly ToolTip chartHints=new();
    public CachedCandleChartForm(string symbol,string strategy,CachedChartSnapshot snapshot,Func<CachedChartSnapshot?> reload,int openingMinutes,V2.Signal? signal,int initialFrame=1,bool compact=false)
    {
        this.snapshot=snapshot;this.reload=reload;this.openingMinutes=openingMinutes;this.signal=signal;tf=initialFrame;this.compact=compact;plot.Compact=compact;
        signalDate=MarketMath.ET(snapshot.Cutoff).Date;
        Text=$"ASJR Candle Viewer | {symbol} | {strategy}";Width=1360;Height=850;MinimumSize=new Size(850,530);
        if(compact){MinimumSize=Size.Empty;Font=new Font("Segoe UI",8);}else Font=new Font("Segoe UI",10);StartPosition=FormStartPosition.CenterParent;
        bool main=strategy=="Main";
        var toolbar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=compact?28:75,Padding=compact?new Padding(3,1,3,1):new Padding(8,4,8,4),WrapContents=!compact,AutoScroll=!compact};
        if(compact){
            var frames=new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList,Width=55,Margin=new Padding(1,1,2,1),IntegralHeight=true};
            int[] available=CachedChartMath.Timeframes;string[] frameNames=available.Select(CachedChartMath.FrameName).ToArray();
            frames.Items.AddRange(frameNames);frames.SelectedIndex=Array.IndexOf(available,tf);
            frames.SelectedIndexChanged+=(_,_)=>{if(frames.SelectedIndex>=0){tf=available[frames.SelectedIndex];ShowHistory();}};
            // Context charts prioritise the candles; all reference overlays are
            // available independently in this chart's small settings menu.
            if(!main){levels.Checked=false;labels.Checked=false;profiles.Checked=false;}
            var settings=new ContextMenuStrip();
            foreach(var check in new[]{rth,levels,labels,vwap,profiles}){
                var item=new ToolStripMenuItem(check.Text){Checked=check.Checked,CheckOnClick=true};
                item.CheckedChanged+=(_,_)=>check.Checked=item.Checked;settings.Items.Add(item);
            }
            settings.Items.Add(new ToolStripSeparator());
            settings.Items.Add("Fit all",null,(_,_)=>plot.Fit());settings.Items.Add("Latest",null,(_,_)=>plot.SelectLatest());
            settings.Items.Add("Previous candle",null,(_,_)=>plot.Step(-1));settings.Items.Add("Next candle",null,(_,_)=>plot.Step(1));settings.Items.Add("Reload cache",null,(_,_)=>Reload());
            var settingsButton=MiniButton("⋯",32,()=>{});settingsButton.Click+=(_,_)=>settings.Show(settingsButton,new Point(0,settingsButton.Height));
            toolbar.Controls.AddRange([frames,settingsButton]);
            if(main)toolbar.Controls.AddRange([MiniButton("Fit",37,()=>plot.Fit()),MiniButton("Latest",47,()=>plot.SelectLatest()),MiniButton("‹",25,()=>plot.Step(-1)),MiniButton("›",25,()=>plot.Step(1))]);
            toolbar.Controls.Add(new Label{Text=symbol,AutoSize=true,Padding=new Padding(3,4,0,0),Font=new Font(Font,FontStyle.Bold)});
            chartHints.SetToolTip(settingsButton,"Chart settings, levels, VWAP, profiles, navigation and reload");
            ScannerTheme.Get("Dark").Apply(settings);
            Disposed+=(_,_)=>{settings.Dispose();foreach(var check in new[]{rth,levels,labels,vwap,profiles})check.Dispose();};
            status.Height=17;status.AutoEllipsis=true;info.AutoEllipsis=true;
        }else{
            toolbar.Controls.Add(new Label{Text=symbol+"  |  "+strategy,AutoSize=true,Padding=new Padding(0,8,8,0),Font=new Font(Font,FontStyle.Bold)});
            foreach(int n in CachedChartMath.Timeframes){
                int frame=n;var button=Button(CachedChartMath.FrameName(n),()=>{tf=frame;ShowHistory();});
                button.MinimumSize=new Size(42,28);buttons[n]=button;toolbar.Controls.Add(button);
            }
            toolbar.Controls.AddRange([rth,levels,labels,vwap,profiles,Button("Fit all",()=>plot.Fit()),Button("Latest",()=>plot.SelectLatest()),Button("‹",()=>plot.Step(-1)),Button("›",()=>plot.Step(1)),Button("Reload cache",Reload)]);
        }
        var readout=new Panel{Dock=DockStyle.Top,Height=compact?20:40,Padding=compact?new Padding(4,0,4,0):new Padding(10,0,10,0)};readout.Controls.Add(info);
        Controls.Add(plot);if(!compact)Controls.Add(scroll);Controls.Add(status);Controls.Add(readout);Controls.Add(toolbar);
        if(compact)Disposed+=(_,_)=>scroll.Dispose();
        Disposed+=(_,_)=>chartHints.Dispose();
        ScannerTheme.Get("Dark").Apply(this);
        plot.BackColor=CandlePlot.Bg;plot.ForeColor=CandlePlot.TextColor;info.ForeColor=CandlePlot.TextColor;status.ForeColor=CandlePlot.TextColor;
        plot.Selected+=Readout;
        plot.ViewChanged+=UpdateScroll;
        scroll.ValueChanged+=(_,_)=>{if(!syncingScroll)plot.ScrollTo(scroll.Value>=scroll.Maximum-scroll.LargeChange+1?plot.Total-plot.Span:scroll.Value);};
        rth.CheckedChanged+=(_,_)=>ShowHistory();
        levels.CheckedChanged+=(_,_)=>ApplyOverlays();labels.CheckedChanged+=(_,_)=>ApplyOverlays();vwap.CheckedChanged+=(_,_)=>ApplyOverlays();profiles.CheckedChanged+=(_,_)=>ApplyOverlays();
        ShowHistory();
    }
    ThemeButton MiniButton(string text,int width,Action action){var b=new ThemeButton{Text=text,Width=width,Height=23,Margin=new Padding(1,0,1,0),Padding=Padding.Empty};b.Click+=(_,_)=>action();return b;}
    ThemeButton Button(string text,Action action){var b=new ThemeButton{Text=text,AutoSize=true,Height=30,Margin=new Padding(3,1,3,1)};b.Click+=(_,_)=>action();return b;}
    internal void RefreshSnapshot(CachedChartSnapshot next){snapshot=next;ShowHistory();}
    internal void SetTradeLines(ChartTradeLine[] lines)=>plot.SetTradeLines(lines);
    internal void SetLivePrice(double? price)=>plot.SetLivePrice(price);
    internal void SetPnlMark(ChartPnlMark? mark)=>plot.SetPnlMark(mark);
    internal event Action<string,double,int>? TradeDragged {add=>plot.TradeDragged+=value;remove=>plot.TradeDragged-=value;}
    internal event Action<string,int>? TradeCancelRequested {add=>plot.TradeCancelRequested+=value;remove=>plot.TradeCancelRequested-=value;}
    internal event Action<string,double,int,int>? ExitHandleDragged {add=>plot.ExitHandleDragged+=value;remove=>plot.ExitHandleDragged-=value;}
    void Reload()
    {
        try{
            if(reload() is not { } next){status.Text="Scanner context changed; reopen this chart to reload.";return;}
            snapshot=next;ShowHistory();
        }catch(Exception ex){status.Text="Cache reload failed: "+ex.Message;}
    }
    void ShowHistory()
    {
        var days=CachedChartMath.Timeline(snapshot,rth.Checked,tf,openingMinutes,compact);
        foreach(var pair in buttons){pair.Value.BackColor=pair.Key==tf?Color.FromArgb(57,74,66):Color.FromArgb(48,52,58);pair.Value.ForeColor=pair.Key==tf?Color.FromArgb(137,230,177):CandlePlot.TextColor;}
        plot.SetProfiles(CachedVolumeProfile.ForCutoff(snapshot));
        plot.LoadBars(days,tf,signalDate,signal);
        ApplyOverlays();
        status.Text=$"Local cache • {days.Length} sessions • cutoff {CachedChartMath.UKTime(snapshot.Cutoff):dd MMM HH:mm} UK • drag / mouse wheel to navigate • nights and uncached days compressed • * observed levels; VWAP / profiles ~ OHLCV estimates; Yesterday / Today 24h ET";
        if(compact){chartHints.SetToolTip(status,status.Text+" • Higher frames aggregate observed 1m candles; incomplete buckets may appear.");status.Text=$"{days.Length} sessions | {CachedChartMath.UKTime(snapshot.Cutoff):dd MMM HH:mm} UK | observed 1m ~";}
        if(days.Length==0)status.Text+=" • No complete candles for this view";
        else if(days[^1].Day!=MarketMath.ET(snapshot.Cutoff).Date)status.Text+=$" • Latest cached session {days[^1].Day:dd MMM yyyy} ET";
    }
    void UpdateScroll()
    {
        syncingScroll=true;
        try{
            int total=(int)Math.Ceiling(plot.Total),span=Math.Max(1,(int)Math.Floor(plot.Span));
            scroll.Enabled=total>span;scroll.Minimum=0;scroll.Maximum=Math.Max(0,total-1);
            scroll.LargeChange=Math.Min(Math.Max(1,total),span);scroll.SmallChange=Math.Max(1,tf);
            scroll.Value=Math.Clamp((int)Math.Round(plot.LeftEdge),0,Math.Max(0,scroll.Maximum-scroll.LargeChange+1));
        }finally{syncingScroll=false;}
    }
    void ApplyOverlays()=>plot.Overlays(levels.Checked,vwap.Checked,labels.Checked,profiles.Checked);
    void Readout(V2.Candle? b){
        if(b==null){info.Text="No cached candle available for this timeframe.";return;}
        string detail=$"{CachedChartMath.UKTime(b.At):dd MMM HH:mm} UK   |   O {b.Open:N2}   H {b.High:N2}   L {b.Low:N2}   C {b.Close:N2}   |   Change $ {b.Close-b.Open:+0.00;-0.00;0.00}   ({100*(b.Close/b.Open-1):+0.00;-0.00;0.00}%)   |   Volume {b.Volume:N0}";
        info.Text=compact?$"{CachedChartMath.UKTime(b.At):HH:mm} UK  O:{b.Open:0.00} H:{b.High:0.00} L:{b.Low:0.00} C:{b.Close:0.00}  Vol:{b.Volume:N0}":detail;
        chartHints.SetToolTip(info,detail);
    }
}

internal sealed record ChartTradeLine(string Name,double Price,Color Color,bool Movable,bool Confirmed=false,bool CanCancel=false,int OrderId=0,string? Caption=null,bool ClosePosition=false,int Side=0,double Quantity=0,double? EntryReference=null,string? OrderType=null,bool CanDragTP=false,bool CanDragSL=false,int ExitHandleVersion=0,bool OcaLinked=false,bool ReferenceIsCost=false)
{
    internal string DisplayText(double price,double? mark=null,string? markSource=null)
    {
        if(Name=="Entry"&&Side!=0&&Quantity>0){
            string label=$"{(Side>0?"BUY":"SELL")} | {Quantity:0.####} | ";
            if(!ClosePosition)return label+(OrderType??"LMT");
            bool cost=EntryReference is not >0;double basis=EntryReference is >0?EntryReference.Value:Price;
            if(mark is not >0||!double.IsFinite(mark.Value)||basis<=0||!double.IsFinite(basis))return label+(cost?"COST":"POS")+" | P&L —";
            double delta=Side*(mark.Value-basis),amount=delta*Quantity,pct=delta/basis*100;
            return label+(cost?"COST | ":"")+$"{(amount<0?"−":"+")}${Math.Abs(amount):0.00} | {(pct<0?"−":"+")}{Math.Abs(pct):0.00}%"+(markSource is "LAST" or "CLOSE"?" | "+markSource:"");
        }
        if(Name is ("TP" or "SL")&&Side!=0&&Quantity>0&&EntryReference is >0){
            double delta=Side*(price-EntryReference.Value),amount=delta*Quantity,pct=delta/EntryReference.Value*100;
            return $"{Name}{(OcaLinked?" ⛓︎":"")} | {(ReferenceIsCost?"COST | ":"")}{(amount<0?"−":"+")}${Math.Abs(amount):0.00} | {(pct<0?"−":"+")}{Math.Abs(pct):0.00}%";
        }
        if(Name is ("TP" or "SL"))return Name+(OcaLinked?" ⛓︎":"")+" | —";
        if(Name=="Entry"&&Side!=0)return $"{(Side>0?"BUY":"SELL")} | {(ClosePosition?"POS":OrderType??"ORDER")}";
        return Name;
    }
}

internal sealed class CandlePlot : Control
{
    // DeepChart-inspired green/purple hollow bodies, OrderFlow V2 dark base.
    internal static readonly Color Bg=Color.FromArgb(17,19,21),TextColor=Color.FromArgb(200,208,215);
    static readonly Color Up=Color.FromArgb(56,185,120),Down=Color.FromArgb(169,123,233),Border=Color.FromArgb(52,59,66);
    V2.Candle[] bars=[];double[] positions=[];CachedChartMath.ChartDay[] days=[];
    V2.Signal? signal;DateTime signalDate;int tf=1,selected=-1;
    CachedVolumeProfile.Pair? fixedProfiles;
    internal bool Compact {get;set;}
    bool showLabels=true,showLevels=true,showVwap=true,showProfiles=true,dragging;float dragX;double dragStart,left,right=1;
    Point? cursor;
    double? livePrice;
    ChartPnlMark? pnlMark;
    internal void SetLivePrice(double? value){if(livePrice!=value){livePrice=value;Invalidate();}}
    internal void SetPnlMark(ChartPnlMark? value){if(pnlMark!=value){pnlMark=value;Invalidate();}}
    ChartTradeLine[] tradeLines=[];string? draggedTrade;int draggedOrderId;float draggedStartY;double draggedStartPrice,draggedPrice;double axisLow,axisHigh,dragLow,dragHigh;
    internal event Action<string,double,int>? TradeDragged;
    internal event Action<string,int>? TradeCancelRequested;
    internal event Action<string,double,int,int>? ExitHandleDragged;
    string? draggedExit;int exitVersion;bool exitMoved;
    readonly List<(RectangleF Bounds,ChartTradeLine Entry,string Name)> exitHits=[];
    readonly List<(RectangleF Bounds,ChartTradeLine Order)> cancelHits=[],moveHits=[];
    internal void SetTradeLines(ChartTradeLine[] lines){tradeLines=lines;Invalidate();}
    RectangleF priceRect,volumeRect;
    internal event Action<V2.Candle?>? Selected;
    internal event Action? ViewChanged;
    internal double Total=>days.Length==0?0:days[^1].End;
    internal double Span=>right-left;
    internal double LeftEdge=>left;
    public CandlePlot(){Dock=DockStyle.Fill;DoubleBuffered=true;ResizeRedraw=true;TabStop=true;BackColor=Bg;ForeColor=TextColor;}
    public void LoadBars(CachedChartMath.ChartDay[] input,int minutes,DateTime date,V2.Signal? entry)
    {
        // Preserve a scrolled-back time anchor when refreshing or changing timeframe.
        bool hadBars=bars.Length>0;int previousFrame=tf;
        bool follow=!hadBars||right>=Total-.01;
        int oldIndex=Array.BinarySearch(positions,right);
        if(oldIndex<0)oldIndex=~oldIndex-1;
        var anchor=bars.Length==0?default(DateTimeOffset):bars[Math.Clamp(oldIndex,0,bars.Length-1)].At;
        double span=Span;
        days=input;bars=days.SelectMany(d=>d.Bars).ToArray();positions=days.SelectMany(d=>d.Bars.Select(b=>d.Position(b.At))).ToArray();
        tf=minutes;signalDate=date;signal=entry;cursor=null;selected=-1;
        if(bars.Length==0){SetWindow(0,1);Selected?.Invoke(null);return;}
        if(follow){if(Compact&&hadBars&&previousFrame==minutes){SetWindow(Total-span,span);SelectIndex(bars.Length-1,false);}else SelectLatest();return;}
        int idx=Array.FindLastIndex(bars,b=>b.At<=anchor);if(idx<0)idx=0;
        SetWindow(positions[idx]+tf-span,span);SelectIndex(idx,false);
    }
    public void SetProfiles(CachedVolumeProfile.Pair pair)=>fixedProfiles=pair;
    public void Overlays(bool levels,bool vwap,bool labels,bool profiles){showLevels=levels;showVwap=vwap;showLabels=labels;showProfiles=profiles;Invalidate();}
    void SetWindow(double start,double span){
        (left,right)=CachedChartMath.ClampWindow(Total,start,span);
        if(bars.Length>0&&(selected<0||positions[selected]+tf<=left||positions[selected]>=right)){
            int i=Array.BinarySearch(positions,right);
            if(i<0)i=~i; i--;
            if(i>=0&&positions[i]+tf>left)SelectIndex(i,false);
            else {selected=-1;Selected?.Invoke(null);}
        }
        ViewChanged?.Invoke();Invalidate();
    }
    public void Fit()=>SetWindow(0,Total);
    public void ScrollTo(double start)=>SetWindow(start,Span);
    public void SelectLatest(){
        if(bars.Length==0)return;
        if(Compact){double span=Math.Min(Total,Math.Max(tf*12,Math.Min(tf*150,Total-days[^1].Start)));SetWindow(Total-span,span);}
        else SetWindow(days[^1].Start,days[^1].End-days[^1].Start);
        SelectIndex(bars.Length-1,false);
    }
    public void Step(int direction){if(bars.Length==0)return;SelectIndex(Math.Clamp(selected+direction,0,bars.Length-1),true);}
    void SelectIndex(int i,bool reveal)
    {
        selected=i;var at=positions[i]+tf*.5;
        if(reveal&&(at<left||at>right))SetWindow(at-Span*.5,Span);
        Selected?.Invoke(bars[i]);Invalidate();
    }
    float X(double minute)=>priceRect.Left+(float)((minute-left)/Math.Max(1,right-left)*priceRect.Width);
    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);var g=e.Graphics;g.Clear(Bg);g.SmoothingMode=SmoothingMode.AntiAlias;
        using var text=new SolidBrush(TextColor);using var border=new Pen(Border);using var hollow=new SolidBrush(Bg);
        if(bars.Length==0){g.DrawString("No cached candles for this session or timeframe.",Font,text,20,24);return;}
        float w=ClientSize.Width,h=ClientSize.Height;
        if(w<(Compact?135:250)||h<(Compact?110:180))return;
        float margin=Compact?Math.Min(72,Math.Max(53,Font.Height*5)):Math.Max(112,Font.Height*8);
        bool profilesVisible=showProfiles&&fixedProfiles!=null&&w>=(Compact?260:650)&&h>=(Compact?140:300);
        float lane=profilesVisible?(Compact?Math.Min(200,Math.Max(30,(w-margin)*.18f)):Math.Max(0,Math.Min(Math.Clamp(w*.15f,125,190),(w-margin-220)/2))):0;
        if(!Compact&&lane<105){lane=0;profilesVisible=false;}
        float reserved=Compact?0:lane;
        float chartTop=profilesVisible?(Compact?(w<580?Font.Height*2+5:Font.Height+7):Font.Height*5+12):(Compact?7:12);
        if(Compact){
            // No dedicated histogram lanes; use the same x-scale underneath candles.
            (priceRect,volumeRect)=CachedChartMath.CompactBounds(w,h,Font.Height,profilesVisible);
        }else{
            priceRect=new RectangleF(16+lane,chartTop,w-margin-16-2*lane,Math.Max(40,h*.74f-chartTop-6));
            volumeRect=new RectangleF(priceRect.Left,priceRect.Bottom+12,priceRect.Width,h-priceRect.Bottom-42);
        }
        int firstIndex=Array.BinarySearch(positions,left-tf);
        firstIndex=firstIndex<0?~firstIndex:firstIndex+1;
        int endIndex=Array.BinarySearch(positions,right);
        if(endIndex<0)endIndex=~endIndex;
        var indices=Enumerable.Range(firstIndex,Math.Max(0,endIndex-firstIndex)).ToArray();
        if(indices.Length==0){g.DrawString("No cached candles in this interval. Scroll to continue.",Font,text,20,24);return;}
        var visible=indices.Select(i=>bars[i]).ToArray();
        var visibleDays=days.Where(d=>d.End>left&&d.Start<right).ToArray();
        var pair=profilesVisible?fixedProfiles:null;
        double lo=visible.Min(b=>b.Low),hi=visible.Max(b=>b.High);
        // Keep both full fixed ranges visible on the same price axis, including
        // yesterday's price range on a gap day. Disable profiles for tight candle zoom.
        if(pair!=null&&!Compact){
            foreach(var profile in new[]{pair.Previous,pair.Current}){
                if(profile==null)continue;
                var occupied=profile.Bins.Where(b=>b.Volume>0).ToArray();
                if(occupied.Length>0){lo=Math.Min(lo,occupied[0].Low);hi=Math.Max(hi,occupied[^1].High);}
            }
        }
        foreach(var order in tradeLines.Where(x=>double.IsFinite(x.Price)&&x.Price>0)){lo=Math.Min(lo,order.Price);hi=Math.Max(hi,order.Price);}
        double pad=Math.Max((hi-lo)*.1,Math.Max(.01,Math.Abs(hi)*.0005));lo-=pad;hi+=pad;
        if(draggedTrade!=null||draggedExit!=null){lo=dragLow;hi=dragHigh;}axisLow=lo;axisHigh=hi;
        float Y(double p)=>priceRect.Bottom-(float)((p-lo)/(hi-lo)*priceRect.Height);
        double peak=Math.Max(1,visible.Max(b=>b.Volume));
        float body=Math.Clamp(priceRect.Width/(float)(right-left)*tf*.70f,Compact?2:1,26);
        // Premarket and postmarket shading, real elapsed time retained across gaps.
        void Shade(CachedChartMath.ChartDay day,DateTimeOffset a,DateTimeOffset b){
            float x1=Math.Max(priceRect.Left,X(Math.Max(day.Start,day.Position(a)))),x2=Math.Min(priceRect.Right,X(Math.Min(day.End,day.Position(b))));
            if(x2>x1){using var shade=new SolidBrush(Color.FromArgb(24,100,130,160));g.FillRectangle(shade,x1,priceRect.Top,x2-x1,volumeRect.Bottom-priceRect.Top);}
        }
        foreach(var d in visibleDays){
            Shade(d,CachedChartMath.At(d.Day,0),CachedChartMath.At(d.Day,9,30));Shade(d,CachedChartMath.At(d.Day,MarketMath.RegularCloseHour(d.Day)),CachedChartMath.At(d.Day.AddDays(1),0));
            if(d.Start>left){using var boundary=new Pen(Color.FromArgb(130,140,155),1.3f){DashStyle=DashStyle.Dash};float x=X(d.Start);g.DrawLine(boundary,x,priceRect.Top,x,volumeRect.Bottom);}
        }
        for(int i=0;i<=6;i++){double p=lo+(hi-lo)*i/6;float y=Y(p);g.DrawLine(border,priceRect.Left,y,priceRect.Right,y);g.DrawString(p.ToString("N2"),Font,text,priceRect.Right+reserved+3,y-Font.Height/2f);}
        g.DrawLine(border,priceRect.Right,priceRect.Top,priceRect.Right,volumeRect.Bottom);g.DrawLine(border,volumeRect.Left,volumeRect.Top,volumeRect.Right,volumeRect.Top);
        g.DrawString("Volume",Font,text,volumeRect.Left+3,volumeRect.Top+3);
        g.DrawString(peak.ToString("N0"),Font,text,volumeRect.Right+reserved+3,volumeRect.Top);
        if(pair!=null){
            if(!Compact){
                g.DrawString("Fixed full-session profiles ~  |  70% VA",Font,text,new RectangleF(priceRect.Left+5,4,priceRect.Width-10,Font.Height*2+4));
                g.DrawString("00:00–24:00 ET  |  shared scale",Font,text,new RectangleF(priceRect.Left+5,4+Font.Height*2+4,priceRect.Width-10,Font.Height*2));
            }
            double maxBin=Math.Max(pair.Previous?.Bins.Max(b=>b.Volume)??0,pair.Current?.Bins.Max(b=>b.Volume)??0);
            if(maxBin>0)maxBin=Math.Max(1,maxBin);
            DrawProfile(pair.Previous,pair.PreviousDate,"Yesterday",ChartReferencePalette.Opening,true);
            DrawProfile(pair.Current,pair.CurrentDate,"Today",ChartReferencePalette.Premarket,false);
            void DrawProfile(CachedVolumeProfile.Profile? profile,DateTime? date,string title,Color color,bool isLeft){
                float x=Compact?(isLeft?priceRect.Left:priceRect.Right-lane):(isLeft?priceRect.Left-lane:priceRect.Right);
                var panel=new RectangleF(x,priceRect.Top,lane,priceRect.Height);
                using var shade=new SolidBrush(Color.FromArgb(15,color));
                using var accent=new SolidBrush(color);using var heading=new Font(Font,FontStyle.Bold);
                if(Compact){
                    string caption=(isLeft?"Y":"T")+" "+(date.HasValue?date.Value.ToString("dd MMM"):"—")+" ~ "+(profile==null?"—":$"POC {profile.Poc:N2} VAH {profile.Vah:N2} VAL {profile.Val:N2}");
                    bool stacked=w<580;float labelX=stacked?priceRect.Left:(isLeft?priceRect.Left:priceRect.Left+priceRect.Width/2);
                    float labelY=stacked&&!isLeft?Font.Height+2:2;
                    var labelBounds=new Rectangle((int)labelX,(int)labelY,(int)(stacked?priceRect.Width:priceRect.Width/2),Font.Height+1);
                    TextRenderer.DrawText(g,caption,Font,labelBounds,color,TextFormatFlags.SingleLine|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPadding);
                    if(profile==null)return;
                }else{
                    g.FillRectangle(shade,panel);g.DrawRectangle(border,panel.X,panel.Y,panel.Width,panel.Height);
                    g.DrawString(title+" "+(date.HasValue?date.Value.ToString("dd MMM"):"—")+" ~",heading,accent,x+3,4);
                    if(profile==null){g.DrawString("No cached volume",Font,text,x+3,4+Font.Height);return;}
                    g.DrawString($"{profile.ObservedMinutes:N0} observed 1m",Font,text,x+3,4+Font.Height);
                    g.DrawString($"POC {profile.Poc:N2}",heading,accent,x+3,4+Font.Height*2);
                    g.DrawString($"VAH {profile.Vah:N2}",Font,text,x+3,4+Font.Height*3);
                    g.DrawString($"VAL {profile.Val:N2}",Font,text,x+3,4+Font.Height*4);
                }
                var clip=g.Save();g.SetClip(panel);
                for(int i=0;i<profile.Bins.Length;i++){
                    var b=profile.Bins[i];if(b.Volume<=0||b.High<lo||b.Low>hi)continue;
                    float width=(float)(b.Volume/maxBin*Math.Max(1,lane-5)),top=Y(Math.Min(hi,b.High)),bottom=Y(Math.Max(lo,b.Low));
                    int alpha=Compact?(i==profile.PocIndex?105:i>=profile.ValIndex&&i<=profile.VahIndex?68:32):(i==profile.PocIndex?210:i>=profile.ValIndex&&i<=profile.VahIndex?125:55);
                    using var fill=new SolidBrush(Color.FromArgb(alpha,color));
                    g.FillRectangle(fill,isLeft?x+1:x+lane-width-1,top,width,Math.Max(1,bottom-top-.5f));
                }
                g.Restore(clip);
                void Reference(double p,bool poc){
                    if(p<lo||p>hi)return;
                    float y=Y(p);
                    using var line=new Pen(color,poc?2f:1.2f){DashStyle=poc?DashStyle.Solid:DashStyle.Dash};
                    if(!Compact)g.DrawLine(line,panel.Left,y,panel.Right,y);
                    if(showLevels){
                        using var weak=new Pen(Color.FromArgb(Compact?(poc?95:48):(poc?150:75),color),poc?1.3f:1f){DashStyle=poc?DashStyle.Dash:DashStyle.Dot};
                        g.DrawLine(weak,priceRect.Left,y,priceRect.Right,y);
                    }
                }
                Reference(profile.Poc,true);Reference(profile.Vah,false);Reference(profile.Val,false);
            }
        }
                var state=g.Save();g.SetClip(RectangleF.FromLTRB(priceRect.Left,priceRect.Top,priceRect.Right,volumeRect.Bottom));
        foreach(int i in indices){
            var c=bars[i];float x=X(positions[i]+tf*.5),o=Y(c.Open),close=Y(c.Close);var color=c.Close>=c.Open?Up:Down;
            using var pen=new Pen(color,Compact?1.25f:1f);using var fill=new SolidBrush(Color.FromArgb(100,color));
            g.DrawLine(pen,x,Y(c.High),x,Y(c.Low));
            float top=Math.Min(o,close),height=Math.Max(1,Math.Abs(o-close));g.FillRectangle(hollow,x-body/2,top,body,height);if(Compact){using var candleFill=new SolidBrush(Color.FromArgb(45,color));g.FillRectangle(candleFill,x-body/2,top,body,height);}
            g.DrawRectangle(pen,x-body/2,top,body,height);
            float vh=(float)(c.Volume/peak*Math.Max(1,volumeRect.Height-8));g.FillRectangle(fill,x-body/2,volumeRect.Bottom-vh,body,vh);
        }
        var drawn=new List<(string Name,double Price,Color Color)>();
        foreach(var d in visibleDays){
            float x1=Math.Max(priceRect.Left,X(d.Start)),x2=Math.Min(priceRect.Right,X(d.End));
            bool labelDay=d==visibleDays[^1]; // label the rightmost visible session; never carry levels across dates.
            void Line(string name,double p,Color color,DashStyle dash,float width=1.7f){
                if(p<lo||p>hi)return;float y=Y(p);using var line=new Pen(color,width){DashStyle=dash};g.DrawLine(line,x1,y,x2,y);if(labelDay)drawn.Add((name,p,color));
            }
            var localState=g.Save();g.SetClip(RectangleF.FromLTRB(x1,priceRect.Top,x2,volumeRect.Bottom),CombineMode.Intersect);
            if(showVwap){
                using var vp=new Pen(ChartReferencePalette.Vwap,2f);
                for(int i=1;i<d.Vwap.Length;i++){
                    var a=d.Vwap[i-1];var b=d.Vwap[i];if(b.At-a.At!=TimeSpan.FromMinutes(1))continue;
                    double xa=d.Position(a.At)+.5,xb=d.Position(b.At)+.5;
                    if(xb>=left&&xa<=right)g.DrawLine(vp,X(xa),Y(a.Price),X(xb),Y(b.Price));
                }
            }
            if(showLevels)foreach(var r in d.Levels){
                var style=r.Color==ChartReferencePalette.Prior?DashStyle.Solid:r.Color==ChartReferencePalette.Opening?DashStyle.Dot:r.Color==ChartReferencePalette.Session?DashStyle.DashDot:DashStyle.Dash;
                Line(r.Name,r.Price,r.Color,style,Compact?1f:r.Color==ChartReferencePalette.Prior?2.2f:1.8f);
            }
            if(signal!=null&&d.Day==signalDate){
                Line("Signal level",signal.Level,ChartReferencePalette.Signal,DashStyle.DashDot,2f);
                float sx=X(d.Position(signal.At));if(sx>=x1&&sx<=x2){using var p=new Pen(ChartReferencePalette.Signal,1.8f){DashStyle=DashStyle.Dot};g.DrawLine(p,sx,priceRect.Top,sx,volumeRect.Bottom);using var gold=new SolidBrush(ChartReferencePalette.Signal);g.DrawString(signal.Side+" "+CachedChartMath.UKTime(signal.At).ToString("HH:mm")+" UK",Font,gold,sx+3,priceRect.Top+2);}
            }
            Line("Last",d.Bars[^1].Close,ChartReferencePalette.Last,DashStyle.Dot,1.3f);
            g.Restore(localState);
        }
        if(selected>=0&&selected<bars.Length){float x=X(positions[selected]+tf*.5);if(x>=priceRect.Left&&x<=priceRect.Right){using var pen=new Pen(Color.FromArgb(132,168,176),1){DashStyle=DashStyle.Dot};g.DrawLine(pen,x,priceRect.Top,x,volumeRect.Bottom);}}
        if(cursor is Point pt&&priceRect.Contains(pt)){using var p=new Pen(Color.FromArgb(132,168,176)){DashStyle=DashStyle.Dot};g.DrawLine(p,priceRect.Left,pt.Y,priceRect.Right,pt.Y);}
        g.Restore(state);
        if(showLabels){
            var ordered=drawn.OrderBy(r=>Y(r.Price)).ToArray();
            using var labelFont=Compact?new Font(Font.FontFamily,Math.Max(7,Font.Size-1),FontStyle.Regular):new Font(Font,FontStyle.Bold);
            float labelHeight=labelFont.Height+(Compact?2:4);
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
                var size=g.MeasureString(label,labelFont);float origin=Math.Max(priceRect.Left,X(visibleDays[^1].Start));float x=origin+13;
                if(x+size.Width+8>priceRect.Right)continue;
                using var brush=new SolidBrush(r.Color);using var leader=new Pen(r.Color,1.2f);
                g.DrawLine(leader,origin,Y(r.Price),x,y+labelHeight/2);
                g.FillRectangle(background,x,y,size.Width+8,labelHeight);
                g.FillRectangle(brush,x,y,3,labelHeight);
                g.DrawString(label,labelFont,brush,x+6,y+1);
            }
        }
        cancelHits.Clear();moveHits.Clear();exitHits.Clear();
        if(livePrice is double mark&&double.IsFinite(mark)&&mark>=lo&&mark<=hi){
            float my=Y(mark);using var markPen=new Pen(ChartReferencePalette.Last,1){DashStyle=DashStyle.Dot};
            g.DrawLine(markPen,priceRect.Left,my,priceRect.Right,my);
            g.DrawString(mark.ToString("0.00"),Font,Brushes.White,priceRect.Right+3,my-Font.Height/2f);
        }
        using var orderFont=new Font(Font.FontFamily,Font.Size+1);
        using var priceFont=new Font(orderFont,FontStyle.Bold);
        float rowH=Math.Max(24,orderFont.Height+4),buttonW=23,gap=3,exitW=28;
        var visibleOrders=tradeLines.Select(o=>(Order:o,Price:draggedTrade==o.Name&&draggedOrderId==o.OrderId?draggedPrice:o.Price))
            .Where(x=>double.IsFinite(x.Price)&&x.Price>=lo&&x.Price<=hi).OrderByDescending(x=>x.Price).ToArray();
        float priceW=visibleOrders.Length==0?0:visibleOrders.Max(x=>g.MeasureString(x.Price.ToString("0.00"),priceFont).Width)+8;
        float desiredLabelW=visibleOrders.Length==0?0:visibleOrders.Max(x=>g.MeasureString(x.Order.DisplayText(x.Price,pnlMark?.Price??livePrice,pnlMark?.Source),orderFont).Width)+10;
        float edge=priceRect.Right-4,priceX=edge-priceW,plotStart=priceRect.Left+4;
        float plotWidth=Math.Max(0,edge-plotStart),controlsW=visibleOrders.Any(x=>x.Order.Name=="Entry")?buttonW+2*exitW+3*gap:buttonW+gap,desiredGroupW=desiredLabelW+controlsW;
        float orderX=plotStart+Math.Max(0,Math.Min(plotWidth*.62f,Math.Min(plotWidth*.80f-desiredGroupW,plotWidth-priceW-desiredGroupW-12)));
        float groupW=Math.Min(desiredGroupW,Math.Max(0,priceX-orderX-12));
        float labelW=Math.Max(0,groupW-controlsW);
        var centers=visibleOrders.Select(x=>Math.Clamp(Y(x.Price),priceRect.Top+rowH/2,Math.Max(priceRect.Top+rowH/2,priceRect.Bottom-rowH/2))).ToArray();
        float spacing=Math.Min(rowH+3,Math.Max(1,(priceRect.Height-rowH)/Math.Max(1,centers.Length-1)));
        for(int i=1;i<centers.Length;i++)centers[i]=Math.Max(centers[i],centers[i-1]+spacing);
        if(centers.Length>0&&centers[^1]>priceRect.Bottom-rowH/2){centers[^1]=priceRect.Bottom-rowH/2;for(int i=centers.Length-2;i>=0;i--)centers[i]=Math.Min(centers[i],centers[i+1]-spacing);}
        using var labelFormat=new StringFormat{Trimming=StringTrimming.EllipsisCharacter,LineAlignment=StringAlignment.Center,FormatFlags=StringFormatFlags.NoWrap};
        using var centerFormat=new StringFormat{Alignment=StringAlignment.Center,LineAlignment=StringAlignment.Center};
        for(int i=0;i<visibleOrders.Length;i++){
            var (order,price)=visibleOrders[i];float y=Y(price),cy=centers[i];
            Color color=order.Name=="TP"||order.Side>0&&order.Name=="Entry"?Color.FromArgb(40,117,78):order.Name=="SL"||order.Side<0?Color.FromArgb(154,59,72):order.Color;
            using var pen=new Pen(color,2);using var fill=new SolidBrush(color);
            g.DrawLine(pen,orderX,y,Math.Max(orderX,priceX-3),y);
            if(Math.Abs(cy-y)>1){g.DrawLine(pen,orderX,y,orderX,cy);g.DrawLine(pen,priceX-3,y,priceX-3,cy);}
            var label=new RectangleF(orderX,cy-rowH/2,labelW,rowH);var first=new RectangleF(label.Right+gap,label.Y,buttonW,rowH);
            var priceBox=new RectangleF(priceX,label.Y,priceW,rowH);
            g.FillRectangle(fill,label);
            g.DrawString(order.DisplayText(price,pnlMark?.Price??livePrice,pnlMark?.Source),orderFont,Brushes.White,new RectangleF(label.X+6,label.Y,Math.Max(0,label.Width-10),label.Height),labelFormat);
            g.DrawString(price.ToString("0.00"),priceFont,Brushes.White,priceBox,centerFormat);
            using(var buttonFill=new SolidBrush(order.CanCancel?color:Color.FromArgb(80,color))){
                g.FillRectangle(buttonFill,first);g.DrawString("×",orderFont,Brushes.White,first,centerFormat);
                if(order.CanCancel&&order.OrderId>=0)cancelHits.Add((first,order));
            }
            if(order.Name=="Entry"){
                var tp=new RectangleF(first.Right+gap,label.Y,exitW,rowH);
                var sl=new RectangleF(tp.Right+gap,label.Y,exitW,rowH);
                foreach(var (box,name,enabled,tint) in new[]{(tp,"TP",order.CanDragTP,Color.FromArgb(40,117,78)),(sl,"SL",order.CanDragSL,Color.FromArgb(154,59,72))}){
                    using var brush=new SolidBrush(enabled?tint:Color.FromArgb(80,tint));
                    g.FillRectangle(brush,box);g.DrawString(name,orderFont,Brushes.White,box,centerFormat);
                    if(enabled)exitHits.Add((box,order,name));
                }
            }
            if(order.Movable){moveHits.Add((label,order));moveHits.Add((priceBox,order));}
        }
        if(draggedExit!=null&&exitMoved){
            float y=Y(draggedPrice);using var p=new Pen(draggedExit=="TP"?Color.MediumSeaGreen:Color.IndianRed,1);
            g.DrawLine(p,orderX,y,priceX,y);g.DrawString(draggedExit+" "+draggedPrice.ToString("0.00"),priceFont,Brushes.White,orderX,y-rowH);
        }
        int ticks=Math.Max(1,Math.Min(6,(int)(priceRect.Width/(Compact?100:155))));
        for(int i=0;i<=ticks;i++){
            double t=left+Span*i/ticks;var d=visibleDays.LastOrDefault(day=>day.Start<=t)??visibleDays[0];
            string stamp=CachedChartMath.UKTime(d.Time(t)).ToString(Compact?"HH:mm":"dd MMM HH:mm");
            float x=X(t);var size=g.MeasureString(stamp,Font);g.DrawString(stamp,Font,text,Math.Clamp(x-size.Width/2,priceRect.Left,Math.Max(priceRect.Left,priceRect.Right-size.Width)),volumeRect.Bottom+7);
        }
        g.DrawString("UK",Font,text,volumeRect.Right+reserved+3,volumeRect.Bottom+7);
    }
    protected override void OnMouseWheel(MouseEventArgs e)
    {
        base.OnMouseWheel(e);if(bars.Length<2||priceRect.Width<=0)return;
        double ratio=Math.Clamp((e.X-priceRect.Left)/priceRect.Width,0,1),span=right-left;
        if((ModifierKeys&Keys.Shift)!=0){ScrollTo(left+(e.Delta>0?-1:1)*span*.18);return;}
        double next=Math.Clamp(span*(e.Delta>0?.76:1.32),Math.Min(Total,tf*12),Total);
        double anchor=left+span*ratio;SetWindow(anchor-next*ratio,next);
    }
    protected override void OnMouseDown(MouseEventArgs e){base.OnMouseDown(e);if(e.Button==MouseButtons.Left&&bars.Length>0&&priceRect.Width>0){Focus();
        foreach(var hit in cancelHits.AsEnumerable().Reverse().ToArray())if(hit.Bounds.Contains(e.Location)){TradeCancelRequested?.Invoke(hit.Order.Name,hit.Order.OrderId);return;}
        foreach(var hit in exitHits.AsEnumerable().Reverse().ToArray())if(hit.Bounds.Contains(e.Location)&&axisHigh>axisLow){
            draggedExit=hit.Name;exitVersion=hit.Entry.ExitHandleVersion;draggedOrderId=hit.Entry.OrderId;dragLow=axisLow;dragHigh=axisHigh;draggedStartY=e.Y;draggedStartPrice=draggedPrice=hit.Entry.Price;exitMoved=false;Capture=true;return;
        }
        var line=moveHits.AsEnumerable().Reverse().FirstOrDefault(x=>x.Bounds.Contains(e.Location)).Order;
        if(line!=null&&axisHigh>axisLow){draggedTrade=line.Name;draggedOrderId=line.OrderId;dragLow=axisLow;dragHigh=axisHigh;draggedStartY=e.Y;draggedStartPrice=draggedPrice=line.Price;Capture=true;return;}
        dragging=true;Capture=true;dragX=e.X;dragStart=left;}}
    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);if(bars.Length==0||priceRect.Width<=0)return;cursor=e.Location;
        if(draggedExit!=null){exitMoved|=Math.Abs(e.Y-draggedStartY)>=3;draggedPrice=Math.Clamp(dragHigh-(e.Y-priceRect.Top)/priceRect.Height*(dragHigh-dragLow),dragLow,dragHigh);Invalidate();return;}
        if(draggedTrade!=null){draggedPrice=Math.Clamp(draggedStartPrice-(e.Y-draggedStartY)/priceRect.Height*(dragHigh-dragLow),dragLow,dragHigh);Invalidate();return;}
        if(dragging){ScrollTo(dragStart-(e.X-dragX)/priceRect.Width*Span);}
        else if(e.X>=priceRect.Left&&e.X<=priceRect.Right){double t=left+(e.X-priceRect.Left)/priceRect.Width*(right-left);int i=Array.BinarySearch(positions,t);if(i<0)i=~i-1;if(i>=0&&i<bars.Length&&t<positions[i]+tf&&i!=selected)SelectIndex(i,false);}
        Invalidate();
    }
    protected override void OnMouseUp(MouseEventArgs e){base.OnMouseUp(e);
        if(draggedExit is {} exit){int entryId=draggedOrderId,version=exitVersion;double exitPrice=draggedPrice;bool commit=e.Button==MouseButtons.Left&&exitMoved&&priceRect.Contains(e.Location);draggedExit=null;exitMoved=false;Capture=false;Invalidate();if(commit)ExitHandleDragged?.Invoke(exit,exitPrice,entryId,version);return;}
        string? name=draggedTrade;int id=draggedOrderId;double price=draggedPrice;bool changed=e.Button==MouseButtons.Left&&Math.Abs(e.Y-draggedStartY)>=3&&Math.Abs(price-draggedStartPrice)>=.005;dragging=false;draggedTrade=null;Capture=false;Invalidate();if(name!=null&&changed)TradeDragged?.Invoke(name,price,id);}
    protected override void OnMouseCaptureChanged(EventArgs e){base.OnMouseCaptureChanged(e);if(!Capture){dragging=false;draggedTrade=null;draggedExit=null;exitMoved=false;Invalidate();}}
    protected override void OnMouseLeave(EventArgs e){base.OnMouseLeave(e);cursor=null;Invalidate();}
}
