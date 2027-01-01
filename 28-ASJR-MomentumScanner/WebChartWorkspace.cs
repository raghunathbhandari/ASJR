using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace ASJR.Scanner;

// Desktop-only adapter. The original V2.0.61 JS renderer owns chart interaction;
// C# owns all market data, preview validation and connection lifecycle.
internal sealed class WebChartWorkspace : UserControl
{
    const string Origin="https://asjr-mainchart.local/index.html";
    readonly WebView2 view=new(){Dock=DockStyle.Fill};
    readonly Label loading=new(){Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleCenter,Text="Loading Web V2 charts…"};
    readonly string profilePath;
    readonly System.Windows.Forms.Timer startup=new(){Interval=15000};
    string? pending,pendingDraft;
    bool ready,failed,subchartsVisible=true;
    int token;
    double? lastQuote;
    ChartPnlMark? lastPnlMark;
    int liveRevision=-1,tradeGeneration=-1;
    long tradeSequence;
    public Func<string,int,bool,object?>? ReadBenchmark {get;set;}
    public bool Rendered {get;private set;}
    public event Action<string>? Failed;
    public event Action<string,double,int>? DraftMoved;
    public event Action<string,int>? OrderCancelRequested;
    public event Action<string,double,int,int>? ExitHandleDragged;
    public event Action<string,double,string>? ExitHandleRejected;
    public WebChartWorkspace(string home)
    {
        profilePath=Path.Combine(home,"WebView2");
        Controls.Add(view);Controls.Add(loading);loading.BringToFront();
        startup.Tick+=(_,_)=>Fail("Web chart startup timed out");
    }
    public async void Start()
    {
        try{
            startup.Start();
            string assets=Path.Combine(AppContext.BaseDirectory,"MainChartWeb");
            if(!File.Exists(Path.Combine(assets,"lightweight-charts.standalone.production.js")))throw new FileNotFoundException("Web chart assets missing");
            var environment=await CoreWebView2Environment.CreateAsync(null,profilePath);
            if(IsDisposed||failed)return;
            await view.EnsureCoreWebView2Async(environment);
            if(IsDisposed||failed)return;
            var core=view.CoreWebView2;
            core.Settings.AreHostObjectsAllowed=false;core.Settings.AreDevToolsEnabled=false;core.Settings.AreDefaultContextMenusEnabled=false;
            core.SetVirtualHostNameToFolderMapping("asjr-mainchart.local",assets,CoreWebView2HostResourceAccessKind.DenyCors);
            core.NavigationStarting+=(_,e)=>{if(e.Uri!=Origin)e.Cancel=true;};
            core.NewWindowRequested+=(_,e)=>{e.Handled=true;if(e.IsUserInitiated&&e.Uri=="https://www.tradingview.com/")try{System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(e.Uri){UseShellExecute=true});}catch{}};
            core.NavigationCompleted+=(_,e)=>{if(!e.IsSuccess)Fail("Web chart navigation failed: "+e.WebErrorStatus);};
            core.ProcessFailed+=(_,e)=>Fail("Web chart process failed: "+e.ProcessFailedKind);
            core.WebMessageReceived+=Receive;
            core.Navigate(Origin);
        }catch(Exception e){Fail(e.Message);}
    }
    void Fail(string reason){if(IsDisposed||failed)return;failed=true;ready=false;Rendered=false;startup.Stop();Failed?.Invoke(reason);}
    void Receive(object? sender,CoreWebView2WebMessageReceivedEventArgs e)
    {
        if(IsDisposed||failed||e.Source!=Origin)return;
        try{
            using var doc=JsonDocument.Parse(e.WebMessageAsJson);var m=doc.RootElement;
            string? type=m.GetProperty("type").GetString();
            if(type=="ready"){ready=true;startup.Stop();loading.Visible=false;SetSubchartsVisible(subchartsVisible);if(pending!=null)Post(pending);if(pendingDraft!=null)Post(pendingDraft);return;}
            if(type=="error"){Fail(m.GetProperty("message").GetString()??"Web chart error");return;}
            if(!m.TryGetProperty("token",out var t)||!t.TryGetInt32(out int value)||value!=token)return;
            if(type=="benchmarkRequest"&&m.TryGetProperty("symbol",out var bs)&&bs.GetString() is ("SPY" or "QQQ")&&m.TryGetProperty("frame",out var bf)&&bf.TryGetInt32(out int frame)&&CachedChartMath.Timeframes.Contains(frame)&&m.TryGetProperty("rth",out var br)&&br.ValueKind is (JsonValueKind.True or JsonValueKind.False)){
                string symbol=bs.GetString()!;bool rth=br.GetBoolean();
                object bars=ReadBenchmark?.Invoke(symbol,frame,rth)??Array.Empty<object>();
                Post(JsonSerializer.Serialize(new{type="benchmarkData",token,symbol,frame,rth,bars}));return;
            }
            if(type=="rendered"){Rendered=true;return;}
            if(type=="draftMove"&&m.TryGetProperty("name",out var n)&&m.TryGetProperty("price",out var p)&&p.TryGetDouble(out double price)&&double.IsFinite(price)&&price>0&&n.GetString() is "Entry" or "SL" or "TP")
                DraftMoved?.Invoke(n.GetString()!,price,m.TryGetProperty("orderId",out var moveId)&&moveId.TryGetInt32(out int moving)?moving:0);
            if(type=="exitDrag"&&m.TryGetProperty("name",out var en)&&en.GetString() is ("TP" or "SL")&&m.TryGetProperty("price",out var ep)&&ep.TryGetDouble(out double exitPrice)&&double.IsFinite(exitPrice)&&exitPrice>0&&m.TryGetProperty("orderId",out var ei)&&ei.TryGetInt32(out int entryId)&&entryId>=0&&m.TryGetProperty("version",out var ev)&&ev.TryGetInt32(out int version))ExitHandleDragged?.Invoke(en.GetString()!,exitPrice,entryId,version);
            if(type=="exitDragRejected"&&m.TryGetProperty("name",out var rn)&&rn.GetString() is ("TP" or "SL")&&m.TryGetProperty("price",out var rp)&&rp.TryGetDouble(out double rejectedPrice)&&m.TryGetProperty("reason",out var rr)&&rr.GetString() is {} reason)ExitHandleRejected?.Invoke(rn.GetString()!,rejectedPrice,reason);
            if(type=="orderCancel"&&m.TryGetProperty("name",out var cn)&&cn.GetString() is ("Entry" or "SL" or "TP")&&m.TryGetProperty("orderId",out var cid)&&cid.TryGetInt32(out int id)&&id>=0)OrderCancelRequested?.Invoke(cn.GetString()!,id);
        }catch(JsonException){}catch(InvalidOperationException){}catch(KeyNotFoundException){}
    }
    void Post(string json){if(ready&&!failed&&!IsDisposed)view.CoreWebView2.PostWebMessageAsJson(json);}
    public void SetSubchartsVisible(bool visible){subchartsVisible=visible;Post(JsonSerializer.Serialize(new{type="subcharts",visible}));}
    public void NewTicker(){token++;Rendered=false;lastQuote=null;lastPnlMark=null;liveRevision=-1;tradeGeneration=-1;tradeSequence=0;pending=pendingDraft=null;}
    public void SetSnapshot(string symbol,CachedChartSnapshot data,int openingMinutes)
    {
        if(failed||IsDisposed)return;
        pending=BuildSnapshot(symbol,data,openingMinutes,token);Post(pending);
    }
    public void SetQuote(double? price,ChartPnlMark? pnl)
    {
        if(!ready||price==lastQuote&&pnl==lastPnlMark)return;lastQuote=price;lastPnlMark=pnl;
        Post(JsonSerializer.Serialize(new{type="quote",token,price,pnlPrice=pnl?.Price,pnlSource=pnl?.Source,pnlAt=pnl?.At.ToUnixTimeSeconds()}));
    }
    public void SetLiveMinutes(int revision,WorkspaceLiveMinute[] minutes,string status,int generation,IEnumerable<WorkspaceTradePrint> prints)
    {
        if(!ready||liveRevision==revision&&tradeGeneration==generation)return;
        liveRevision=revision;
        var rows=minutes.Select(m=>{
            var at=DateTimeOffset.FromUnixTimeSeconds(m.Time);var day=MarketMath.ET(at).Date;
            var close=CachedChartMath.At(day,MarketMath.RegularCloseHour(day));
            var starts=new[]{CachedChartMath.At(day,0),CachedChartMath.At(day,4),CachedChartMath.At(day,9,30),close,CachedChartMath.At(day,20)};
            var start=starts.Where(x=>x<=at).Max();
            var buckets=CachedChartMath.Timeframes.ToDictionary(tf=>tf.ToString(),tf=>(tf==1440?CachedChartMath.At(day,0):start.AddMinutes(Math.Floor((at-start).TotalMinutes/tf)*tf)).ToUnixTimeSeconds());
            return new{time=m.Time,open=m.Open,high=m.High,low=m.Low,close=m.Close,volume=m.Volume,buy=m.Buy,sell=m.Sell,unknown=m.Unknown,last=m.LastTime,period_day=day.ToString("yyyy-MM-dd"),rth=MarketMath.IsRth(at),buckets};
        });
        if(tradeGeneration!=generation){tradeGeneration=generation;tradeSequence=0;}
        var newPrints=prints.Where(p=>p.Sequence>tradeSequence).Select(p=>new{seq=p.Sequence,time=p.Time,price=p.Price,size=p.Size,side=p.Side}).ToArray();
        if(newPrints.Length>0)tradeSequence=newPrints[^1].seq;
        Post(JsonSerializer.Serialize(new{type="liveMinutes",token,rows,status,generation,prints=newPrints}));
    }
    public void SetDraft(ChartTradeLine[] lines)
    {
        pendingDraft=JsonSerializer.Serialize(new{type="draft",token,lines=lines.Select(x=>new{name=x.Name,price=x.Price,color=ColorTranslator.ToHtml(x.Color),movable=x.Movable,canCancel=x.CanCancel,orderId=x.OrderId,confirmed=x.Confirmed,caption=x.Caption,closePosition=x.ClosePosition,side=x.Side,quantity=x.Quantity,entryReference=x.EntryReference,referenceIsCost=x.ReferenceIsCost,orderType=x.OrderType,canDragTP=x.CanDragTP,canDragSL=x.CanDragSL,exitHandleVersion=x.ExitHandleVersion,ocaLinked=x.OcaLinked})});Post(pendingDraft);
    }
    internal static string BuildSnapshot(string symbol,CachedChartSnapshot data,int openingMinutes,int token)
    {
        var frames=new Dictionary<string,object>();
        foreach(int tf in CachedChartMath.Timeframes)foreach(bool rth in new[]{false,true}){
            var days=CachedChartMath.Timeline(data,rth,tf,openingMinutes,true);
            var bars=days.SelectMany(d=>d.Bars.Select(b=>new{time=b.At.ToUnixTimeSeconds(),open=b.Open,high=b.High,low=b.Low,close=b.Close,volume=b.Volume,period_day=d.Day.ToString("yyyy-MM-dd"),source=tf==1440&&rth&&data.Daily.Any(x=>x.At.UtcDateTime.Date==d.Day&&V2History.Valid(x)&&d.Day<MarketMath.ET(data.Cutoff).Date)?"daily-cache":"historical",period_key=tf==1440?d.Day.ToString("yyyy-MM-dd"):null})).ToArray();
            // Align the VWAP point with the displayed aggregated candle time,
            // using only observed completed minutes in that bucket.
            var points=days.SelectMany(d=>{
                var v=d.Vwap;int i=0;
                return d.Bars.Select((b,j)=>{
                    DateTimeOffset end=b.At.AddMinutes(tf);
                    if(j+1<d.Bars.Length&&d.Bars[j+1].At<end)end=d.Bars[j+1].At;
                    while(i+1<v.Length&&v[i+1].At<end)i++;
                    return new{time=b.At.ToUnixTimeSeconds(),vwap=v.Length>0&&v[i].At<end?(double?)v[i].Price:null};
                });
            }).Where(x=>x.vwap.HasValue).ToArray();
            frames[tf+(rth?"r":"a")]=new{timeframe=tf,bars,vwap_points=points};
        }
        var daysAll=CachedChartMath.Timeline(data,false,1,openingMinutes,true);
        var levels=daysAll.ToDictionary(d=>d.Day.ToString("yyyy-MM-dd"),d=>new{scanner_levels=d.Levels.Select(l=>new{name=l.Name,price=l.Price,color=ColorTranslator.ToHtml(l.Color),lineWidth=1,lineStyle=2}),opening_range_minutes=openingMinutes});
        var pair=CachedVolumeProfile.ForCutoff(data);
        object? Prior(CachedVolumeProfile.Profile? p)=>p==null?null:new{bottom=p.Bins[0].Low,step=p.Bins[0].High-p.Bins[0].Low,rows=p.Bins.Select(b=>b.Volume)};
        object? Current(CachedVolumeProfile.Profile? p)=>p==null?null:new{bottom=p.Bins[0].Low,step=p.Bins[0].High-p.Bins[0].Low,rows=p.Bins.Select(b=>new{price=b.Mid,volume=b.Volume})};
        string Describe(string name,CachedVolumeProfile.Profile? p)=>p==null?name+" VP unavailable":$"{name} {p.Date:dd MMM}: POC {p.Poc:F2} VAH {p.Vah:F2} VAL {p.Val:F2} ({p.ObservedMinutes}m)";
        return JsonSerializer.Serialize(new{type="snapshot",token,symbol,cutoff=data.Cutoff.ToUnixTimeSeconds(),pivotDays=data.Daily.Where(b=>V2History.Valid(b)&&b.At.UtcDateTime.Date<MarketMath.ET(data.Cutoff).Date).Select(b=>new{day=b.At.UtcDateTime.Date.ToString("yyyy-MM-dd"),high=b.High,low=b.Low,close=b.Close}),day=pair.CurrentDate.ToString("yyyy-MM-dd"),frames,levels,previous=Prior(pair.Previous),current=Current(pair.Current),summary=$"Cached OHLCV | {Describe("Yesterday",pair.Previous)} | {Describe("Today",pair.Current)} | Estimated 70% VA / VWAP"});
    }
    protected override void Dispose(bool disposing){if(disposing){startup.Stop();startup.Dispose();}base.Dispose(disposing);}
}
