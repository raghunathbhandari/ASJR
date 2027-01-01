using System.Globalization;
namespace ASJR.Scanner;

internal sealed class MainChartForm : Form
{
    readonly ScannerManager manager;
    internal int ChartSlot {get;}
    ScannerManager.WorkspaceChartHistory History=>manager.ChartHistory(ChartSlot);
    WorkspaceQuote CurrentChartQuote=>manager.ChartQuoteFor(selected?.ConId??0);
    int favouriteRevision=-1;
    readonly Func<bool> contextCurrent;
    readonly string settingsPath;
    readonly Func<string,ChartTickerSummary> readTickerSummary;
    readonly Action<string> openSummaryLink;
    readonly TableLayoutPanel summaryStrip=new(){Dock=DockStyle.Top,Height=22,RowCount=1,ColumnCount=3,Padding=new Padding(5,1,5,1),Margin=Padding.Empty};
    readonly Label[] summaryRows=Enumerable.Range(0,3).Select(_=>new Label{Dock=DockStyle.Fill,AutoEllipsis=true,TextAlign=ContentAlignment.MiddleLeft,Font=new Font("Segoe UI",9f),Margin=Padding.Empty,Padding=new Padding(0,0,8,0)}).ToArray();
    readonly ToolTip summaryTips=new(){AutoPopDelay=15000,InitialDelay=400,ReshowDelay=100};
    ChartTickerSummary? lastSummary;
    DateTimeOffset nextSummary=DateTimeOffset.MinValue;
    readonly bool historical;
    readonly DateTimeOffset cutoff;
    readonly int openingMinutes;
    readonly ComboBox tickers=new(){DropDownStyle=ComboBoxStyle.DropDown,Width=130,DrawMode=DrawMode.OwnerDrawFixed};
    readonly ThemeButton favouriteStar=new(){Text="☆",Width=28,Height=25,Margin=new Padding(2,0,0,0)};
    readonly ThemeButton favouriteList=new(){Text="Fav 0",AutoSize=true,Height=25,Margin=new Padding(2,0,0,0)};
    readonly ThemeButton favouriteAdd=new(){Text="+",Width=25,Height=25,Margin=new Padding(2,0,2,0)};
    readonly DailyFavourites favourites;
    bool favouriteOnly;
    readonly Label connection=new(){AutoSize=true,Padding=new Padding(7,7,0,0)};
    readonly Label ladderStatus=new(){Dock=DockStyle.Top,Height=56};
    readonly Label risk=new(){AutoSize=true,MaximumSize=new Size(239,0)};
    readonly RichTextBox activityBox=new(){Width=232,Height=160,ReadOnly=true,WordWrap=true,ScrollBars=RichTextBoxScrollBars.Vertical,Font=new Font("Segoe UI",8.5f),DetectUrls=false};
    int activityRevision=-1;string? activityAccount;
    readonly HashSet<string> clearedActivity=new(StringComparer.Ordinal);
    bool includeSL,includeTP;
    int draftHandleVersion,brokerHandleVersion;
    string brokerExitHandleKey="";
    readonly ThemeButton addSL=new(){Text="+ Add SL",Width=109},addTP=new(){Text="+ Add TP",Width=109};
    readonly Label brokerNotice=new(){AutoSize=true,MaximumSize=new Size(239,0)};
    bool editBroker;
    int editFirst=-1;
    readonly Label notice=new(){AutoSize=true,MaximumSize=new Size(239,0)};
    readonly NumericUpDown quantity=new(){Minimum=1,Maximum=100000,Value=1,Width=120};
    readonly NumericUpDown slPercent=new(){DecimalPlaces=2,Minimum=.01m,Maximum=99m,Value=1,Width=120};
    readonly NumericUpDown tpPercent=new(){DecimalPlaces=2,Minimum=.01m,Maximum=99m,Value=1,Width=120};
    readonly TextBox entry=new(){Width=120},stop=new(){Width=120},target=new(){Width=120};
    readonly ThemeButton buyMarket=new(){Text="MKT",Width=109},sellMarket=new(){Text="MKT",Width=109};
    readonly ThemeButton buyLimit=new(){Text="LIMIT",Width=109},sellLimit=new(){Text="LIMIT",Width=109};
    readonly ThemeButton okButton=new(){Text="OK",Width=109},cancelButton=new(){Text="Cancel",Width=109};
    readonly Panel chartArea=new(){Dock=DockStyle.Fill};
    readonly ThemeButton subchartsButton=new(){Text="Hide Subcharts",AutoSize=true,Height=25,Margin=new Padding(2,0,2,0)};
    bool subchartsVisible=true;
    readonly Panel trading=new(){Dock=DockStyle.Right,Width=260,Visible=false};
    readonly Panel ladder=new(){Dock=DockStyle.Right,Width=182,Visible=false};
    readonly DataGridView dom=Grid("Bid","Price","Ask");
    readonly System.Windows.Forms.Timer timer=new(){Interval=500};
    WorkspaceContract? selected;
    CachedCandleChartForm[] charts=[];
    WebChartWorkspace? webChart;
    bool webUnavailable;
    ChartOrderDraft? draft;
    bool? direction;
    bool updating,closed,started,subscribed,contextLost,tickerListOpen;
    bool TickerPopupActive=>tickerListOpen||tickers.DroppedDown;
    int lookupRevision=-1,historyRevision=-1;
    bool chartHasCandles;
    string? pendingTicker,waitingForConnection;
    DateTimeOffset nextCache=DateTimeOffset.MinValue;
    DateTimeOffset? lastMinute;int lastCount=-1,lastDailyCount=-1;
    double lastClose,lastVolume,lastOpen,lastHigh,lastLow;
    string domSignature="",paperLineSignature="";
    public MainChartForm(ScannerManager manager,Func<bool> contextCurrent,string home,string? initialSymbol,int openingMinutes,Action openReports,Action openPortfolio,Action openScanner,Func<string,ChartTickerSummary> readTickerSummary,Action<string> openSummaryLink,int slot,DailyFavourites sharedFavourites,Action openNewChart)
    {
        this.manager=manager;this.contextCurrent=contextCurrent;this.openingMinutes=openingMinutes;this.readTickerSummary=readTickerSummary;this.openSummaryLink=openSummaryLink;
        ChartSlot=slot;historical=manager.HistoricalMode;cutoff=manager.EffectiveTime;settingsPath=Path.Combine(home,slot==1?"MainChart.preferences.json":"MainChart.2.preferences.json");
        favourites=sharedFavourites;favourites.EnsureDay(DailyFavourites.UkDay(DateTimeOffset.UtcNow));
        AppBrand.Apply(this);
        Text=$"ASJR Trading | MainChart {ChartSlot} | "+typeof(MainChartForm).Assembly.GetName().Version!.ToString(3);WindowState=FormWindowState.Normal;MinimumSize=new Size(1150,710);ShowInTaskbar=true;
        Width=1600;Height=920;Font=new Font("Segoe UI",9);StartPosition=FormStartPosition.Manual;
        LoadPreferences();
        initialSymbol??=ReadLastTicker();
        var toolbar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=33,WrapContents=false,Padding=new Padding(3,2,3,2)};
        var reportsMenu=new MenuStrip{Dock=DockStyle.None,AutoSize=true,Margin=new Padding(1),Padding=Padding.Empty};reportsMenu.Items.Add(new ToolStripMenuItem("Scanner",null,(_,_)=>openScanner()));reportsMenu.Items.Add(new ToolStripMenuItem("Portfolio",null,(_,_)=>openPortfolio()));reportsMenu.Items.Add(new ToolStripMenuItem("Reports",null,(_,_)=>openReports()));
        toolbar.Controls.AddRange([new Label{Text=$"ASJR MainChart {ChartSlot}",AutoSize=true,Padding=new Padding(0,7,4,0)},tickers,favouriteStar,favouriteList,favouriteAdd,
            Button("Load",LoadTypedTicker),Button("Tickers",()=>ReloadSymbols(tickers.Text)),subchartsButton,
            Button("Trade",()=>trading.Visible=!trading.Visible),
            Button("DOM",()=>ladder.Visible=!ladder.Visible),Button("+ Chart",openNewChart),reportsMenu,connection]);
        subchartsButton.Click+=(_,_)=>SetSubchartsVisible(!subchartsVisible);
        Controls.Add(chartArea);Controls.Add(ladder);Controls.Add(trading);Controls.Add(summaryStrip);Controls.Add(toolbar);
        BuildSummaryStrip();
        BuildTrading();BuildLadder();
        ScannerTheme.Get("Dark").Apply(this);CompactDom();RefreshSummary(true);
        foreach(var b in new[]{buyMarket,buyLimit}){b.BackColor=Color.FromArgb(32,105,72);b.ForeColor=Color.White;}
        foreach(var b in new[]{sellMarket,sellLimit}){b.BackColor=Color.FromArgb(102,52,125);b.ForeColor=Color.White;}
        addTP.BackColor=Color.FromArgb(32,105,72);addSL.BackColor=Color.FromArgb(138,54,65);addTP.ForeColor=addSL.ForeColor=Color.White;
        okButton.Enabled=false;okButton.Text="OK";
        notice.Text="Select direction and order type. Verify the connected IBKR account and port.";
        BuildFavourites();ReloadSymbols(initialSymbol);
        chartArea.Controls.Add(new Label{Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleCenter,ForeColor=Color.Silver,Text="Type a US stock or ETF ticker above, then press Enter or Load."});
        tickers.SelectionChangeCommitted+=(_,_)=>{if(!updating&&started){tickers.DroppedDown=false;tickerListOpen=false;LoadTypedTicker();}};
        tickers.KeyDown+=(_,e)=>{if(e.KeyCode==Keys.Enter){tickers.DroppedDown=false;tickerListOpen=false;LoadTypedTicker();e.Handled=true;e.SuppressKeyPress=true;}};
        Shown+=(_,_)=>{started=true;if(!string.IsNullOrWhiteSpace(initialSymbol))LoadTypedTicker();timer.Start();};
        timer.Tick+=(_,_)=>RefreshWorkspace();
        FormClosed+=(_,_)=>{closed=true;timer.Stop();timer.Dispose();summaryTips.Dispose();manager.StopWorkspaceQuote(ChartSlot);manager.CancelWorkspaceLookup(ChartSlot);manager.StopWorkspaceHistory(ChartSlot);SavePreferences();};
    }
    void BuildSummaryStrip(){
        summaryStrip.RowStyles.Add(new RowStyle(SizeType.Percent,100));
        for(int i=0;i<summaryRows.Length;i++){
            summaryStrip.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,0));
            var row=summaryRows[i];summaryStrip.Controls.Add(row,i,0);
            row.Click+=(_,_)=>{if(contextCurrent()&&row.Tag is string url&&ChartTickerSummary.HttpsUrl(url) is string link)openSummaryLink(link);};
        }
        summaryStrip.SizeChanged+=(_,_)=>LayoutSummaryColumns();
    }
    internal static int[] SummaryWidths(int available,int[] preferred){
        int total=preferred.Sum();
        if(total<=Math.Max(0,available))return preferred.ToArray();
        return preferred.Select(w=>(int)((long)w*Math.Max(0,available)/total)).ToArray();
    }
    void LayoutSummaryColumns(){
        int available=summaryStrip.ClientSize.Width-summaryStrip.Padding.Horizontal;
        int[] preferred=summaryRows.Select(row=>string.IsNullOrWhiteSpace(row.Text)?0:
            TextRenderer.MeasureText(row.Text,row.Font,Size.Empty,TextFormatFlags.SingleLine).Width+row.Padding.Horizontal).ToArray();
        int[] widths=SummaryWidths(available,preferred);
        summaryStrip.SuspendLayout();
        try{for(int i=0;i<widths.Length;i++)summaryStrip.ColumnStyles[i].Width=widths[i];}
        finally{summaryStrip.ResumeLayout();}
    }
    internal string? SummarySymbol=>IsCurrentContext&&!historical?selected?.Symbol:null;
    void RefreshSummary(bool force=false){
        var now=DateTimeOffset.UtcNow;
        if(!force&&now<nextSummary)return;nextSummary=now.AddSeconds(2);
        var summary=historical?ChartTickerSummary.Message("Historical chart — current news/fundamentals hidden"):
            selected is {} c?readTickerSummary(c.Symbol):ChartTickerSummary.Message("Select a ticker for revenue and recent news");
        if(summary==lastSummary)return;lastSummary=summary;
        ChartSummaryLine[] lines=[summary.Fundamentals,summary.News1,summary.News2];
        for(int i=0;i<lines.Length;i++){
            var row=summaryRows[i];var line=lines[i];row.Text=ChartTickerSummary.OneLine(line.Text);row.Tag=line.Url;
            row.Cursor=line.Url==null?Cursors.Default:Cursors.Hand;
            row.ForeColor=i==0?Color.FromArgb(220,225,231):line.Url!=null?Color.FromArgb(167,199,230):Color.Silver;
            summaryTips.SetToolTip(row,ChartTickerSummary.OneLine(line.Text)+(string.IsNullOrWhiteSpace(line.Tip)||line.Tip==line.Text?"":"\n"+line.Tip)+(line.Url==null?"":"\nClick to open"));
        }
        LayoutSummaryColumns();
    }
    static ThemeButton Button(string label,Action action){var b=new ThemeButton{Text=label,AutoSize=true,Height=25,Margin=new Padding(2,0,2,0)};b.Click+=(_,_)=>action();return b;}
    static DataGridView Grid(params string[] columns){
        var g=new DataGridView{Dock=DockStyle.Fill,ReadOnly=true,AllowUserToAddRows=false,AllowUserToDeleteRows=false,RowHeadersVisible=false,SelectionMode=DataGridViewSelectionMode.FullRowSelect,AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.DisplayedCells};
        foreach(string c in columns)g.Columns.Add(c,c);
        return g;
    }
    void BuildTrading()
    {
        var panel=new FlowLayoutPanel{Dock=DockStyle.Fill,FlowDirection=FlowDirection.TopDown,WrapContents=false,AutoScroll=true,Padding=new Padding(7)};
        trading.Controls.Add(panel);
        void Heading(string title)=>panel.Controls.Add(new Label{Text=title,AutoSize=true,Font=new Font(Font,FontStyle.Bold),Padding=new Padding(0,8,0,2)});
        void Pair(Control a,Control b){var row=new FlowLayoutPanel{Width=232,Height=37,WrapContents=false,Margin=Padding.Empty};a.Height=b.Height=29;row.Controls.AddRange([a,b]);panel.Controls.Add(row);}
        void Field(string name,Control value){var row=new FlowLayoutPanel{Width=232,Height=32,WrapContents=false,Margin=Padding.Empty};row.Controls.Add(new Label{Text=name,Width=92,Padding=new Padding(0,6,0,0)});row.Controls.Add(value);panel.Controls.Add(row);}
        Heading("Order");Field("Qty",quantity);
        Pair(new Label{Text="BUY",Width=109,TextAlign=ContentAlignment.MiddleCenter},new Label{Text="SELL",Width=109,TextAlign=ContentAlignment.MiddleCenter});
        Pair(buyMarket,sellMarket);Pair(buyLimit,sellLimit);
        Heading("Default percentages");Field("SL %",slPercent);Field("TP %",tpPercent);Heading("Visual order");
        Field("Entry",entry);Field("SL",stop);Field("TP",target);Pair(addTP,addSL);panel.Controls.Add(risk);
        Heading("Confirmation");Pair(okButton,cancelButton);panel.Controls.Add(notice);
        panel.Controls.Add(new Label{Text="Drag a working chart label to modify its exact order; X cancels or closes.",AutoSize=true,MaximumSize=new Size(232,0)});
        panel.Controls.Add(brokerNotice);
        Heading("IBKR order activity (UK)");panel.Controls.Add(activityBox);
        Pair(Button("Copy",()=>{if(activityBox.TextLength>0)Clipboard.SetText(activityBox.Text);}),Button("Clear",()=>{foreach(var row in manager.PaperActivityRows())clearedActivity.Add(row.Display());activityBox.Clear();}));
        void FitActivity(){int used=panel.Controls.Cast<Control>().Where(c=>c!=activityBox).Sum(c=>c.Height+c.Margin.Vertical);int h=Math.Max(120,panel.ClientSize.Height-used-panel.Padding.Vertical-activityBox.Margin.Vertical-4);if(activityBox.Height!=h)activityBox.Height=h;}
        panel.Resize+=(_,_)=>FitActivity();panel.Layout+=(_,_)=>FitActivity();
        activityBox.Text="Waiting for verified IBKR account…";
        buyMarket.Click+=(_,_)=>StartEntry(true,true);sellMarket.Click+=(_,_)=>StartEntry(false,true);
        buyLimit.Click+=(_,_)=>StartEntry(true,false);sellLimit.Click+=(_,_)=>StartEntry(false,false);
        quantity.ValueChanged+=(_,_)=>{if(draft!=null){draft=draft with{Quantity=(int)quantity.Value};DisplayDraft();}};
        slPercent.ValueChanged+=(_,_)=>ResetPercent();tpPercent.ValueChanged+=(_,_)=>ResetPercent();
        entry.Validated+=(_,_)=>ReadDraftInputs();stop.Validated+=(_,_)=>ReadDraftInputs();target.Validated+=(_,_)=>ReadDraftInputs();
        foreach(var box in new[]{entry,stop,target})box.KeyDown+=(_,e)=>{if(e.KeyCode==Keys.Enter){ReadDraftInputs();e.SuppressKeyPress=true;}};
        addSL.Click+=(_,_)=>AddExit(true);addTP.Click+=(_,_)=>AddExit(false);
        cancelButton.Click+=(_,_)=>ClearDraft();
        okButton.Click+=(_,_)=>ConfirmPaper();
    }
    void RefreshActivity(){
        string? account=manager.TradingAccount;
        if(activityRevision==manager.PaperActivityRevision&&activityAccount==account)return;
        bool atEnd=activityBox.SelectionStart>=Math.Max(0,activityBox.TextLength-2);int selection=activityBox.SelectionStart;
        if(activityAccount!=account)clearedActivity.Clear();
        var rows=manager.PaperActivityRows().Where(x=>!clearedActivity.Contains(x.Display())).ToArray();activityRevision=manager.PaperActivityRevision;activityAccount=account;
        activityBox.Text=rows.Length==0?"No recorded order activity.":""+string.Join(Environment.NewLine+Environment.NewLine,rows.Select(x=>x.Display()));
        activityBox.SelectionStart=atEnd?activityBox.TextLength:Math.Min(selection,activityBox.TextLength);activityBox.ScrollToCaret();
    }
    void CancelChartOrder(string name,int orderId){
        int leg=name switch{"Entry"=>0,"TP"=>1,"SL"=>2,_=>-1};
        if(!contextCurrent()||selected is not { } c)return;
        if(orderId==0){if(draft!=null&&!editBroker){if(leg==2){includeSL=false;DisplayDraft();}else if(leg==1){includeTP=false;DisplayDraft();}else ClearDraft();}else notice.Text="No bound broker order ID; no order sent.";return;}
        if(manager.TradingAccount is not { } account){notice.Text="Verified IBKR account required; no order sent.";return;}
        var positionLines=manager.PaperDisplay(c.ConId).Where(x=>x.OrderId==orderId).ToArray();
        if(positionLines.Length!=1||positionLines[0].Name!=name){notice.Text=manager.LogChartCancelRejected(c,account,name,orderId,"Order is no longer visible or broker identity is ambiguous; no order sent.");RefreshActivity();return;}
        bool positionIntent=leg==0&&positionLines[0].ClosePosition;
        bool recovered=leg==0&&manager.PaperCanCloseRecovered(c.ConId,orderId);
        if(recovered||leg==0&&manager.PaperCanClosePosition(c.ConId,orderId)){
            string kind=ScannerManager.PaperCloseKind(DateTimeOffset.UtcNow);
            if(contextCurrent()&&selected?.ConId==c.ConId)notice.Text=recovered?manager.BeginRecoveredClose(c,account,orderId,kind):manager.BeginPaperClose(c,account,orderId,kind);
            return;
        }
        if(positionIntent){notice.Text=manager.LogPositionCloseBlocked(c,account);RefreshActivity();return;}
        if(manager.PaperCanCancelRecovered(c.ConId,orderId)){
            if(contextCurrent()&&selected?.ConId==c.ConId)notice.Text=manager.CancelRecoveredPaperOrder(c,account,orderId);
            return;
        }
        if(!manager.PaperCanCancelLeg(c.ConId,leg,orderId)){notice.Text=manager.LogChartCancelRejected(c,account,name,orderId);RefreshActivity();return;}
        if(!contextCurrent()||selected?.ConId!=c.ConId||manager.TradingAccount!=account)return;
        notice.Text=manager.CancelPaperLeg(c,account,leg,orderId);RefreshActivity();
    }
    void MoveChartOrder(string name,double price,int orderId){
        if(!contextCurrent()||selected is not { } c||!double.IsFinite(price)||price<=0)return;
        int leg=name switch{"Entry"=>0,"TP"=>1,"SL"=>2,_=>-1};
        if(leg<0)return;
        if(orderId==0){if(draft!=null&&!editBroker){draft=draft.Move(name,price);DisplayDraft();}return;}
        if(manager.TradingAccount is not { } account)return;
        var original=manager.PaperDisplay(c.ConId).FirstOrDefault(x=>x.Name==name&&x.OrderId==orderId&&x.Movable);
        if(original==null)return;
        bool recovered=manager.PaperCanMoveRecovered(c.ConId,orderId);
        var tracked=recovered?null:manager.PaperEditable(c.ConId,orderId-leg);
        if(!recovered&&(tracked==null||!manager.PaperCanMoveLeg(c.ConId,leg,orderId)))return;
        double chosen=ChartOrderDraft.Round(price);
        if(!contextCurrent()||selected?.ConId!=c.ConId||manager.TradingAccount!=account)return;
        var current=manager.PaperDisplay(c.ConId).FirstOrDefault(x=>x.Name==name&&x.OrderId==orderId&&x.Movable);
        if(current==null||current.Price!=original.Price){notice.Text="Broker order changed; drag again.";return;}
        if(Math.Abs(chosen-current.Price)<.005)return;
        if(recovered)notice.Text=manager.MoveRecoveredPaperOrder(c,account,orderId,chosen);
        else if(tracked!=null&&manager.PaperEditable(c.ConId,orderId-leg)==tracked)notice.Text=manager.ModifyPaper(c,tracked.Move(name,chosen),account,orderId-leg);
        else notice.Text="Broker bracket changed; review again.";
        RefreshActivity();
    }
    void RejectExitHandle(string name,double price,string reason){
        if(!contextCurrent()||historical||selected is not {} c||manager.TradingAccount is not {} account)return;
        notice.Text=manager.LogExitRejection(c,account,name=="SL",price,reason);RefreshActivity();
    }
    void DragExitHandle(string name,double price,int entryId,int version){
        if(name is not ("TP" or "SL")||!contextCurrent()||selected is not {} c||historical||!double.IsFinite(price)||price<=0)return;
        price=ChartOrderDraft.Round(price);if(price<=0)return;
        bool stopExit=name=="SL";
        if(entryId==0){
            if(draft==null||editBroker||version!=draftHandleVersion)return;
            // A drag only stages the chosen leg; OK is the sole entry submission action.
            draft=draft.Move(name,price);if(stopExit)includeSL=true;else includeTP=true;
            DisplayDraft();return;
        }
        // Broker-side additions retain the existing direct Add Exit workflow. Never
        // reinterpret a stale entry handle, an ambiguous net position or a local preview.
        if(draft!=null||version!=brokerHandleVersion||manager.TradingAccount is not {} account){RejectExitHandle(name,price,"Exit handle context changed during drag; retry on the current position.");return;}
        var lines=manager.PaperDisplay(c.ConId);
        var entries=lines.Where(x=>x.Name=="Entry"&&x.OrderId!=0).ToArray();
        if(entries.Length!=1||entries[0].OrderId!=entryId||!ExitHandleIntent(entries[0])){RejectExitHandle(name,price,"Select one current broker position or pending limit entry; no order sent.");return;}
        var existing=lines.Where(x=>x.Name==name).ToArray();
        if(existing.Length>0){
            if(existing.Length!=1||existing[0].OrderId<=0||lines.Count(x=>x.OrderId==existing[0].OrderId)!=1||!existing[0].Movable){RejectExitHandle(name,price,"Existing exit cannot be uniquely verified for modification; no duplicate sent.");return;}
            MoveChartOrder(name,price,existing[0].OrderId);return;
        }
        notice.Text=manager.AddIndependentExit(c,account,stopExit,price,explicitPrice:true);RefreshActivity();
    }
    void AddExit(bool isStop){
        if(!contextCurrent()||selected is not {} c||historical)return;
        if(draft!=null&&!editBroker){
            if(isStop)includeSL=true;else includeTP=true;
            DisplayDraft();return;
        }
        if(manager.TradingAccount is not {} account)return;
        var lines=manager.PaperDisplay(c.ConId).Where(x=>x.Name=="Entry"&&x.OrderId!=0).ToArray();
        if(lines.Length!=1){notice.Text="Wait for one verified pending entry or filled position on this ticker.";return;}
        var reference=lines[0];bool buy=reference.Side>0;
        double pct=(double)(isStop?slPercent.Value:tpPercent.Value)/100;
        double initial=reference.Price*(1+(isStop?(buy?-1:1):(buy?1:-1))*pct);
        var field=isStop?stop:target;
        double price=ChartOrderDraft.Round(initial);
        if(!string.IsNullOrWhiteSpace(field.Text)){
            if(!double.TryParse(field.Text,NumberStyles.Float,CultureInfo.InvariantCulture,out price)||!double.IsFinite(price)||price<=0){notice.Text="Enter a valid exit price.";return;}
            price=ChartOrderDraft.Round(price);
        }else if(isStop&&reference.ClosePosition&&CurrentChartQuote.Fresh(DateTimeOffset.UtcNow)){
            var q=CurrentChartQuote;price=ChartOrderDraft.Round(buy?Math.Min(initial,q.Bid!.Value*(1-pct)):Math.Max(initial,q.Ask!.Value*(1+pct)));
        }
        if(contextCurrent()&&selected?.ConId==c.ConId&&manager.TradingAccount==account)notice.Text=manager.AddIndependentExit(c,account,isStop,price,explicitPrice:!string.IsNullOrWhiteSpace(field.Text));
        RefreshActivity();
    }
    void ConfirmPaper()
    {
        if(!ReadDraftInputs()||selected==null||!contextCurrent()||historical)return;
        var d=draft!;var contract=selected;bool modifying=editBroker;int first=editFirst;
        if(manager.TradingAccount is not { } account){notice.Text="One verified IBKR account and ready connection required.";return;}
        if(!modifying&&manager.ValidatePaper(contract,d,account,includeSL,includeTP) is { } reason){notice.Text=manager.LogEntryBlocked(contract,d,account,reason);RefreshActivity();return;}
        if(!modifying&&manager.PaperStartBlock(contract.ConId,d.Buy,account,includeSL||includeTP) is { } block){notice.Text=manager.LogEntryBlocked(contract,d,account,block);RefreshActivity();return;}
        string? session=ScannerManager.EntrySubmissionKind(d.Market,DateTimeOffset.UtcNow);
        if(!modifying&&session==null){notice.Text="Market orders require RTH. Use LIMIT outside RTH.";return;}
        if(!contextCurrent()||selected?.ConId!=contract.ConId||manager.TradingAccount!=account||draft!=d||editBroker!=modifying||editFirst!=first){notice.Text="Order context or price changed — review and submit again.";return;}
        string message=modifying?manager.ModifyPaper(contract,d,account,first):manager.SubmitPaper(contract,d,account,session!,includeSL,includeTP);
        ClearDraft();notice.Text=message;brokerNotice.Text=manager.PaperOrderMessage;
    }
    void StartEntry(bool buy,bool market){if(ScannerManager.EntrySubmissionKind(market,DateTimeOffset.UtcNow)==null){notice.Text="Market orders require RTH. Use LIMIT outside RTH.";return;}ClearDraft();direction=buy;CreateDraft(market);}
    void CreateDraft(bool market)
    {
        editBroker=false;editFirst=-1;
        if(selected==null||!direction.HasValue||webChart is {Rendered:false}){notice.Text="Wait for chart candles, then select BUY or SELL.";return;}
        var q=CurrentChartQuote;bool live=!historical&&subscribed&&q.Fresh(DateTimeOffset.UtcNow);
        double price=live?(direction.Value?q.Ask!.Value:q.Bid!.Value):manager.ReadWorkspaceChart(selected,historical?cutoff:DateTimeOffset.UtcNow).Minute.LastOrDefault()?.Close??0;
        if(price<=0||!double.IsFinite(price)){notice.Text="No price available for preview.";return;}
        includeSL=includeTP=false;
        draft=ChartOrderDraft.Create(direction.Value,market,(int)quantity.Value,price,(double)slPercent.Value,(double)tpPercent.Value);
        notice.Text=live?"Live L1 reference. Drag or edit lines; OK submits the order to the connected IBKR account.":market?"Cached price reference only. A fresh quote is required for market orders.":"Cached price reference; verify limit price before OK. Limit orders may execute outside RTH.";
        DisplayDraft();
    }
    void ResetPercent(){if(draft!=null){draft=ChartOrderDraft.Create(draft.Buy,draft.Market,draft.Quantity,draft.Entry,(double)slPercent.Value,(double)tpPercent.Value);DisplayDraft();}}
    void ClearDraft(){
        draftHandleVersion++;editBroker=false;editFirst=-1;paperLineSignature="!";quantity.Enabled=slPercent.Enabled=tpPercent.Enabled=true;draft=null;includeSL=includeTP=false;entry.ReadOnly=stop.ReadOnly=target.ReadOnly=false;entry.Clear();stop.Clear();target.Clear();risk.Text="Risk —\nReward —\nR:R —";okButton.Enabled=false;
        SendTradeLines(selected==null?[]:manager.PaperDisplay(selected.ConId));
        notice.Text="No pending preview; no broker orders changed.";
    }
    void DisplayDraft(){
        if(draft==null)return;updating=true;
        try{
            entry.Text=draft.Entry.ToString("0.00",CultureInfo.InvariantCulture);stop.Text=includeSL?draft.Stop.ToString("0.00",CultureInfo.InvariantCulture):"";target.Text=includeTP?draft.Target.ToString("0.00",CultureInfo.InvariantCulture):"";
            entry.ReadOnly=draft.Market||(editBroker&&selected!=null&&!manager.PaperCanMoveLeg(selected.ConId,0,editFirst));stop.ReadOnly=editBroker&&selected!=null&&!manager.PaperCanMoveLeg(selected.ConId,2,editFirst+2);target.ReadOnly=editBroker&&selected!=null&&!manager.PaperCanMoveLeg(selected.ConId,1,editFirst+1);quantity.Enabled=!editBroker;slPercent.Enabled=tpPercent.Enabled=!editBroker;
            risk.Text=!includeSL||!includeTP?$"Risk {(includeSL?$"${draft.Risk:N2}":"—")}\nReward {(includeTP?$"${draft.Reward:N2}":"—")}\nR:R —":editBroker?"Working order prices — fill price may differ.":$"Risk  ${draft.Risk:N2}\nReward  ${draft.Reward:N2}\nR:R  {(draft.Risk>0?$"1:{draft.Reward/draft.Risk:0.00}":"—")}"+((editBroker?manager.PaperDraftValid(draft,true):ScannerManager.OptionalDraftValid(draft,includeSL,includeTP))?"":"\nInvalid bracket direction / prices");
            okButton.Enabled=(editBroker?manager.PaperDraftValid(draft,true):ScannerManager.OptionalDraftValid(draft,includeSL,includeTP))&&manager.TradingAccount!=null&&!historical;
            SendTradeLines(selected==null?[]:manager.PaperDisplay(selected.ConId));
        }finally{updating=false;}
    }
    internal static bool ExitHandleIntent(ChartTradeLine x)=>x.Name=="Entry"&&x.OrderId!=0&&x.Side!=0&&x.Quantity>0&&(x.ClosePosition||x.OrderType=="LMT");
    internal static string BrokerExitHandleKey(int conId,string? account,bool single,ChartTradeLine[] working)=>
        $"{conId}|{account}|{single}|"+string.Join("|",working.OrderBy(x=>x.Name).ThenBy(x=>x.OrderId).Select(x=>FormattableString.Invariant($"{x.Name}:{x.OrderId}:{x.Side}:{x.Quantity}:{x.Price}:{x.ClosePosition}:{ExitHandleIntent(x)}")));
    internal static ChartTradeLine InteractiveBrokerLine(ChartTradeLine x,int version,bool historical,bool hasDraft)=>x with{
        CanCancel=!historical&&(x.OrderId!=0||!hasDraft),CanDragTP=!historical&&x.Name=="Entry"&&x.OrderId!=0,
        CanDragSL=!historical&&x.Name=="Entry"&&x.OrderId!=0,ExitHandleVersion=version};
    void SendTradeLines(ChartTradeLine[] working){
        // A local preview never disables unrelated verified broker actions. Ignore cosmetic
        // refreshes for exit handles; revalidate the actual position and exit set on drop.
        bool single=draft==null&&!historical&&manager.TradingAccount!=null&&working.Count(x=>x.Name=="Entry"&&x.OrderId!=0)==1;
        string key=BrokerExitHandleKey(selected?.ConId??0,manager.TradingAccount,single,working);
        if(key!=brokerExitHandleKey){brokerExitHandleKey=key;brokerHandleVersion++;}
        // Displayed broker controls are intents, never permission lamps. Exact identity, duplicate
        // and session checks occur only when the user clicks/drops. No synthetic broker orders.
        var brokerLines=working.Select(x=>InteractiveBrokerLine(x,brokerHandleVersion,historical,draft!=null)).ToArray();
        var lines=draft==null?brokerLines:brokerLines.Concat(draft.Lines(true).Where(x=>x.Name=="Entry"||x.Name=="SL"&&includeSL||x.Name=="TP"&&includeTP).Select(x=>x with{CanCancel=true,Side=draft.Buy?1:-1,Quantity=draft.Quantity,EntryReference=draft.Entry,OrderType=draft.Market?"MKT":"LMT",CanDragTP=x.Name=="Entry"&&!editBroker&&!historical,CanDragSL=x.Name=="Entry"&&!editBroker&&!historical,ExitHandleVersion=draftHandleVersion})).ToArray();
        for(int i=0;i<charts.Length;i++)charts[i].SetTradeLines(i==2?lines:[]);webChart?.SetDraft(lines);
    }
    bool ReadDraftInputs(){
        if(updating||draft==null)return false;
        double? Val(TextBox b)=>double.TryParse(b.Text,NumberStyles.Float,CultureInfo.InvariantCulture,out var v)&&double.IsFinite(v)&&v>0?v:null;
        if(Val(entry) is not { } e||includeSL&&Val(stop)==null||includeTP&&Val(target)==null){notice.Text="Enter valid positive prices.";okButton.Enabled=false;return false;}
        draft=draft.Move("Entry",e);if(includeSL)draft=draft.Move("SL",Val(stop)!.Value);if(includeTP)draft=draft.Move("TP",Val(target)!.Value);DisplayDraft();return (editBroker?manager.PaperDraftValid(draft,true):ScannerManager.OptionalDraftValid(draft,includeSL,includeTP));
    }
    string LastTickerPath=>Path.Combine(Path.GetDirectoryName(settingsPath)!,ChartSlot==1?"MainChart.lastTicker.txt":"MainChart.2.lastTicker.txt");
    string? ReadLastTicker(){try{return ScannerManager.NormalizeWorkspaceSymbol(File.ReadAllText(LastTickerPath));}catch{return null;}}
    void SaveLastTicker(string symbol){try{File.WriteAllText(LastTickerPath+".tmp",symbol);File.Move(LastTickerPath+".tmp",LastTickerPath,true);}catch{}}
    void LoadPreferences(){
        try{if(File.Exists(settingsPath)){
            var vals=System.Text.Json.JsonSerializer.Deserialize<decimal[]>(File.ReadAllText(settingsPath));
            if(vals?.Length==2){slPercent.Value=Math.Clamp(vals[0],slPercent.Minimum,slPercent.Maximum);tpPercent.Value=Math.Clamp(vals[1],tpPercent.Minimum,tpPercent.Maximum);}
        }}catch{}
    }
    void SavePreferences(){try{File.WriteAllText(settingsPath+".tmp",System.Text.Json.JsonSerializer.Serialize(new[]{slPercent.Value,tpPercent.Value}));File.Move(settingsPath+".tmp",settingsPath,true);}catch{}}
    internal bool IsCurrentContext=>!closed&&contextCurrent();
    internal void LoadSymbol(string symbol)
    {
        if(!IsCurrentContext)return;
        tickers.DroppedDown=false;tickerListOpen=false;
        ReloadSymbols(symbol);
        if(started)LoadTypedTicker();
    }
    void BuildFavourites(){
        tickers.DrawItem+=(_,e)=>{
            e.DrawBackground();
            if(e.Index<0||e.Index>=tickers.Items.Count)return;
            string symbol=tickers.Items[e.Index]?.ToString()??"";
            bool starred=favourites.Contains(symbol),editing=(e.State&DrawItemState.ComboBoxEdit)!=0;
            var textBounds=e.Bounds;
            if(!editing){
                var iconBounds=new Rectangle(e.Bounds.Left+2,e.Bounds.Top,16,e.Bounds.Height);
                if(starred)TextRenderer.DrawText(e.Graphics,"★",e.Font??tickers.Font,iconBounds,Color.Gold,TextFormatFlags.VerticalCenter|TextFormatFlags.HorizontalCenter|TextFormatFlags.NoPadding);
                textBounds.X+=20;textBounds.Width=Math.Max(0,textBounds.Width-20);
            }
            TextRenderer.DrawText(e.Graphics,symbol,e.Font??tickers.Font,textBounds,e.ForeColor,TextFormatFlags.VerticalCenter|TextFormatFlags.Left|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPrefix);
            e.DrawFocusRectangle();
        };
        tickers.ItemHeight=Math.Max(16,tickers.Font.Height+2);
        tickers.TextChanged+=(_,_)=>{if(!updating&&!TickerPopupActive)UpdateFavouriteControls();};
        // Native ComboBox raises DropDown during opening; DroppedDown alone is not a reliable guard then.
        tickers.DropDown+=(_,_)=>{tickerListOpen=true;};
        tickers.DropDownClosed+=(_,_)=>{tickerListOpen=false;};
        favouriteStar.Click+=(_,_)=>{
            if(!IsCurrentContext)return;
            RefreshFavouriteDay();
            string? symbol=ScannerManager.NormalizeWorkspaceSymbol(tickers.Text);
            if(symbol==null){MessageBox.Show(this,"Select or type a valid ticker first.","Today's favourites");return;}
            if(favourites.IsFixed(symbol)){MessageBox.Show(this,"Permanent favourite: edit Setup → Watchlist to remove it.","Fixed Watchlist");return;}
            SaveFavourite(symbol,!favourites.Contains(symbol));
        };
        favouriteList.Click+=(_,_)=>{if(!IsCurrentContext)return;RefreshFavouriteDay();favouriteOnly=!favouriteOnly;ReloadSymbols(tickers.Text);tickers.Focus();tickers.DroppedDown=true;};
        favouriteAdd.Click+=(_,_)=>AddFavouriteDialog();
        summaryTips.SetToolTip(favouriteAdd,"Add a new ticker to today's watchlist without opening its chart");
        UpdateFavouriteControls();
    }
    void RefreshFavouriteDay(){
        favourites.EnsureDay(DailyFavourites.UkDay(DateTimeOffset.UtcNow));if(favouriteRevision!=favourites.Revision&&!TickerPopupActive)ReloadSymbols(tickers.Text);
    }
    void UpdateFavouriteControls(){
        var symbol=ScannerManager.NormalizeWorkspaceSymbol(tickers.Text);
        bool starred=favourites.Contains(symbol);
        favouriteStar.Text=starred?"★":"☆";
        favouriteStar.ForeColor=starred?Color.Gold:ScannerTheme.Get("Dark").Text;
        favouriteList.Text=favourites.Error!=null?"Fav !":$"Fav {favourites.Symbols.Count}";
        favouriteList.ForeColor=favouriteOnly?Color.Gold:ScannerTheme.Get("Dark").Text;
        summaryTips.SetToolTip(favouriteStar,favourites.IsFixed(symbol)?"Permanent favourite — edit Setup → Watchlist":starred?"Remove "+symbol+" from today's watchlist":"Bookmark selected or typed ticker for today");
        summaryTips.SetToolTip(favouriteList,favourites.Error??(favouriteOnly?"Show all tickers (favourites first)":"Show fixed and daily favourites only")+" · "+favourites.Day.ToString("dd MMM yyyy"));
    }
    void SaveFavourite(string symbol,bool add){
        try{favourites.Set(symbol,add);ReloadSymbols(tickers.Text);}
        catch(Exception ex){MessageBox.Show(this,ex.GetBaseException().Message,"Today's favourites");}
    }
    void AddFavouriteDialog(){
        if(!IsCurrentContext)return;
        RefreshFavouriteDay();
        using var dialog=new Form{Text="Add to today's watchlist",StartPosition=FormStartPosition.CenterParent,FormBorderStyle=FormBorderStyle.FixedDialog,MinimizeBox=false,MaximizeBox=false,ShowInTaskbar=false,ClientSize=new Size(295,118),Font=Font};
        var input=new TextBox{Location=new Point(12,30),Width=270,CharacterCasing=CharacterCasing.Upper};
        var error=new Label{Location=new Point(12,55),Width=270,Height=17};
        var add=new ThemeButton{Text="Add",Location=new Point(110,82),Width=80,Height=26};
        var cancel=new ThemeButton{Text="Cancel",Location=new Point(202,82),Width=80,Height=26,DialogResult=DialogResult.Cancel};
        dialog.Controls.AddRange([new Label{Text="Ticker",Location=new Point(12,9),AutoSize=true},input,error,add,cancel]);
        dialog.AcceptButton=add;dialog.CancelButton=cancel;
        add.Click+=(_,_)=>{if(ScannerManager.NormalizeWorkspaceSymbol(input.Text)==null){error.Text="Enter a valid US stock or ETF ticker.";return;}dialog.DialogResult=DialogResult.OK;};
        ScannerTheme.Get("Dark").Apply(dialog);
        if(dialog.ShowDialog(this)==DialogResult.OK){RefreshFavouriteDay();SaveFavourite(input.Text,true);}
    }
    void ReloadSymbols(string? symbol)
    {
        if(TickerPopupActive)return;
        var items=manager.WorkspaceContracts().Select(x=>x.Symbol);
        if(selected!=null)items=items.Append(selected.Symbol);
        var names=DailyFavourites.Dropdown(favourites.Symbols,items,favouriteOnly);
        updating=true;try{
            tickers.BeginUpdate();
            try{
                tickers.Items.Clear();tickers.Items.AddRange(names.Cast<object>().ToArray());
                int idx=Array.FindIndex(names,x=>string.Equals(x,symbol,StringComparison.OrdinalIgnoreCase));
                if(idx>=0)tickers.SelectedIndex=idx;else tickers.Text=symbol??"";
            }finally{tickers.EndUpdate();}
        }finally{updating=false;}
        favouriteRevision=favourites.Revision;UpdateFavouriteControls();
    }
    void LoadTypedTicker()
    {
        if(!contextCurrent()){connection.Text="Scanner context changed — reopen MainChart";return;}
        string? symbol=ScannerManager.NormalizeWorkspaceSymbol(tickers.Text);
        if(symbol==null){connection.Text="Enter a US stock or ETF ticker, e.g. ANT";return;}
        if(!manager.ApiConnected){waitingForConnection=symbol;connection.Text="Waiting for IBKR — "+symbol;return;}
        waitingForConnection=null;
        // Only the user's explicit Enter/Load or dropdown selection changes ticker.
        if(draft!=null&&selected?.Symbol!=symbol&&MessageBox.Show(this,"Discard the local order preview and change ticker?","MainChart",MessageBoxButtons.YesNo)!=DialogResult.Yes){
            ReloadSymbols(selected?.Symbol);return;
        }
        if(selected?.Symbol==symbol&&(webChart!=null||charts.Length==3)){pendingTicker=null;manager.CancelWorkspaceLookup(ChartSlot);RefreshCharts(true);manager.RefreshWorkspaceHistory(ChartSlot);manager.RefreshChartBrokerOrders(true);return;}
        pendingTicker=symbol;manager.CancelWorkspaceLookup(ChartSlot);
        var known=manager.WorkspaceContracts().SingleOrDefault(x=>string.Equals(x.Symbol,symbol,StringComparison.OrdinalIgnoreCase));
        if(known!=null){pendingTicker=null;ChangeTicker(known);return;}
        connection.Text="Resolving "+symbol+" through IBKR";
        manager.ResolveWorkspaceSymbol(ChartSlot,symbol);
    }
    void ChangeTicker(WorkspaceContract next)
    {
        if(!contextCurrent())return;
        if(selected?.ConId==next.ConId&&(webChart!=null||charts.Length==3))return;
        ClearDraft();direction=null;manager.StopWorkspaceQuote(ChartSlot);manager.StopWorkspaceHistory(ChartSlot);subscribed=false;selected=next;ReloadSymbols(next.Symbol);SaveLastTicker(next.Symbol);RefreshSummary(true);
        var data=manager.ReadWorkspaceChart(next,historical?cutoff:DateTimeOffset.UtcNow);
        if(!webUnavailable){
            if(webChart==null){
                foreach(Control control in chartArea.Controls.Cast<Control>().ToArray())control.Dispose();
                webChart=new WebChartWorkspace(ChartSlot==1?Path.GetDirectoryName(settingsPath)!:Path.Combine(Path.GetDirectoryName(settingsPath)!,"MainChart2")){Dock=DockStyle.Fill};
                webChart.ReadBenchmark=(symbol,frame,rth)=>{
                    var contract=manager.WorkspaceContracts().FirstOrDefault(x=>string.Equals(x.Symbol,symbol,StringComparison.OrdinalIgnoreCase));
                    if(contract==null||!contextCurrent())return Array.Empty<object>();
                    var cache=manager.ReadWorkspaceChart(contract,historical?cutoff:DateTimeOffset.UtcNow);
                    return CachedChartMath.Timeline(cache,rth,frame,openingMinutes,true).SelectMany(d=>d.Bars.Select(b=>new{time=b.At.ToUnixTimeSeconds(),close=b.Close})).ToArray();
                };
                webChart.OrderCancelRequested+=CancelChartOrder;
                webChart.DraftMoved+=MoveChartOrder;
                webChart.ExitHandleDragged+=DragExitHandle;
                webChart.ExitHandleRejected+=RejectExitHandle;
                webChart.Failed+=reason=>{
                    if(closed)return;
                    webUnavailable=true;var old=webChart;webChart=null;
                    // Defer disposal until the WebView event has returned.
                    BeginInvoke(new Action(()=>{old?.Dispose();if(!closed&&selected!=null){BuildNativeCharts(selected,manager.ReadWorkspaceChart(selected,historical?cutoff:DateTimeOffset.UtcNow));notice.Text="Web renderer unavailable; native fallback: "+reason;DisplayDraft();}}));
                };
                chartArea.Controls.Add(webChart);webChart.SetSubchartsVisible(subchartsVisible);webChart.Start();
            }
            webChart?.NewTicker();webChart?.SetSnapshot(next.Symbol,data,openingMinutes);
        }else BuildNativeCharts(next,data);
        lastCount=-1;nextCache=DateTimeOffset.UtcNow.AddSeconds(2);Text=$"ASJR Trading | MainChart {ChartSlot} | "+next.Symbol+" | "+typeof(MainChartForm).Assembly.GetName().Version!.ToString(3);
        chartHasCandles=data.Minute.Length>0;
        manager.BeginWorkspaceHistory(ChartSlot,next,historical?cutoff:DateTimeOffset.UtcNow,historical);
        manager.RefreshChartBrokerOrders(true);
    }
    void BuildNativeCharts(WorkspaceContract next,CachedChartSnapshot data)
    {
        foreach(var chart in charts)chart.Dispose();foreach(Control control in chartArea.Controls.Cast<Control>().ToArray())control.Dispose();
        CachedChartSnapshot? Reload()=>contextCurrent()?manager.ReadWorkspaceChart(next,historical?cutoff:DateTimeOffset.UtcNow):null;
        var layout=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=1};
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,27));layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,73));
        var small=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=2};small.RowStyles.Add(new RowStyle(SizeType.Percent,50));small.RowStyles.Add(new RowStyle(SizeType.Percent,50));
        charts=new[]{60,15,1}.Select(n=>new CachedCandleChartForm(next.Symbol,n==1?"Main (native fallback)":"Context (native fallback)",data,Reload,openingMinutes,null,n,true){TopLevel=false,FormBorderStyle=FormBorderStyle.None,Dock=DockStyle.Fill}).ToArray();
        small.Controls.Add(charts[0],0,0);small.Controls.Add(charts[1],0,1);layout.Controls.Add(small,0,0);layout.Controls.Add(charts[2],1,0);chartArea.Controls.Add(layout);
        foreach(var chart in charts)chart.Show();
        ApplyNativeSubchartVisibility();
        charts[2].TradeCancelRequested+=CancelChartOrder;
        charts[2].TradeDragged+=MoveChartOrder;
        charts[2].ExitHandleDragged+=DragExitHandle;
    }
    void SetSubchartsVisible(bool visible){
        subchartsVisible=visible;subchartsButton.Text=visible?"Hide Subcharts":"Show Subcharts";
        webChart?.SetSubchartsVisible(visible);ApplyNativeSubchartVisibility();
    }
    void ApplyNativeSubchartVisibility(){
        if(charts.Length!=3||chartArea.Controls.OfType<TableLayoutPanel>().FirstOrDefault() is not {} layout||layout.GetControlFromPosition(0,0) is not {} small)return;
        layout.SuspendLayout();
        try{
            small.Visible=subchartsVisible;
            layout.ColumnStyles[0].SizeType=subchartsVisible?SizeType.Percent:SizeType.Absolute;
            layout.ColumnStyles[0].Width=subchartsVisible?27:0;
            layout.ColumnStyles[1].Width=subchartsVisible?73:100;
        }finally{layout.ResumeLayout(true);}
    }
    void RefreshCharts(bool force){
        if(selected==null||!contextCurrent())return;
        var data=manager.ReadWorkspaceChart(selected,historical?cutoff:DateTimeOffset.UtcNow);var last=data.Minute.LastOrDefault();chartHasCandles=data.Minute.Length>0;
        if(!force&&lastMinute==last?.At&&lastCount==data.Minute.Length&&lastDailyCount==data.Daily.Length&&lastClose==last?.Close&&lastVolume==last?.Volume&&lastOpen==last?.Open&&lastHigh==last?.High&&lastLow==last?.Low)return;
        lastMinute=last?.At;lastCount=data.Minute.Length;lastDailyCount=data.Daily.Length;lastClose=last?.Close??0;lastVolume=last?.Volume??0;lastOpen=last?.Open??0;lastHigh=last?.High??0;lastLow=last?.Low??0;
        foreach(var chart in charts)chart.RefreshSnapshot(data);webChart?.SetSnapshot(selected.Symbol,data,openingMinutes);
    }
    void RefreshWorkspace(){
        if(closed)return;
        // Defer UI repaint/layout and selection changes during the native popup. Scanner/IBKR callbacks
        // run on the separate manager pump; keep broker snapshots refreshed even while browsing tickers.
        if(TickerPopupActive){if(contextCurrent()&&selected!=null&&!historical)manager.RefreshChartBrokerOrders();return;}
        RefreshFavouriteDay();
        if(!contextCurrent()){if(!contextLost){contextLost=true;if(subscribed){manager.StopWorkspaceQuote(ChartSlot);subscribed=false;}manager.CancelWorkspaceLookup(ChartSlot);manager.StopWorkspaceHistory(ChartSlot);connection.Text="Connection/date changed — reopen MainChart";okButton.Enabled=false;}return;}
        if(manager.ApiConnected&&waitingForConnection!=null){tickers.Text=waitingForConnection;waitingForConnection=null;LoadTypedTicker();}
        if(!manager.ApiConnected&&subscribed){manager.StopWorkspaceQuote(ChartSlot);subscribed=false;}
        if(History.LookupRevision!=lookupRevision){
            lookupRevision=History.LookupRevision;
            if(pendingTicker!=null&&History.Resolved is { } resolved&&string.Equals(resolved.Symbol,pendingTicker,StringComparison.OrdinalIgnoreCase)){
                pendingTicker=null;ChangeTicker(resolved);
            }
        }
        RefreshSummary();
        if(History.HistoryRevision!=historyRevision){historyRevision=History.HistoryRevision;RefreshCharts(true);}
        if(!historical&&manager.ApiConnected&&!subscribed&&selected!=null){manager.BeginWorkspaceQuote(ChartSlot,selected);subscribed=true;}
        if(webChart!=null&&subscribed&&!historical&&selected!=null)manager.EnsureWorkspaceTrades(ChartSlot,selected);
        if(selected!=null&&!historical)manager.RefreshChartBrokerOrders();
        var q=CurrentChartQuote;
        connection.Text=$"{(historical?"BACKDATE":manager.WorkspaceEnvironment)} | {manager.ConnectionState} | {manager.WorkspaceAccounts} | {selected?.Symbol??"—"} | L1 {Fmt(q.Last)} | "+(pendingTicker!=null?History.LookupStatus:History.HistoryStatus)+manager.ChartBrokerOrderStatus;
        if(DateTimeOffset.UtcNow>=nextCache){nextCache=DateTimeOffset.UtcNow.AddSeconds(10);RefreshCharts(false);}
        brokerNotice.Text=manager.PaperOrderMessage;RefreshActivity();
        if(selected!=null&&(webChart!=null||charts.Length==3)){
            var lines=manager.PaperDisplay(selected.ConId);
            string signature=string.Join("|",lines.Select(x=>x.Name+":"+x.Price.ToString(CultureInfo.InvariantCulture)+":"+x.CanCancel+":"+x.OrderId+":"+x.Confirmed+":"+x.Caption+":"+x.Movable+":"+x.ClosePosition+":"+x.Side+":"+x.Quantity+":"+x.EntryReference+":"+x.OrderType+":"+x.OcaLinked+":"+x.ReferenceIsCost));
            if(signature!=paperLineSignature){paperLineSignature=signature;SendTradeLines(lines);}
        }
        if(draft?.Market==true&&!editBroker&&!stop.Focused&&!target.Focused&&q.Fresh(DateTimeOffset.UtcNow)&&!historical){
            double mark=draft.Buy?q.Ask!.Value:q.Bid!.Value;
            if(ChartOrderDraft.Round(mark)!=draft.Entry){draft=draft with{Entry=ChartOrderDraft.Round(mark)};DisplayDraft();}
        }
        UpdateDom(q);
        var now=DateTimeOffset.UtcNow;
        double? livePrice=!historical&&q.DataType==1&&q.LastAt.HasValue&&now-q.LastAt.Value<TimeSpan.FromSeconds(15)?q.Last:null;
        var pnl=!historical&&selected!=null?manager.BookPositionValuation(selected.ConId):null;
        foreach(var chart in charts){chart.SetLivePrice(livePrice);chart.SetPnlMark(pnl);}webChart?.SetQuote(livePrice,pnl);
        var feed=manager.WorkspaceFeed(ChartSlot);
        if(webChart!=null){if(feed!=null&&feed.Contract.ConId==selected?.ConId)webChart.SetLiveMinutes(feed.LiveRevision,feed.Minutes.Values.ToArray(),feed.TradeStatus,feed.Generation,feed.Prints);else webChart.SetLiveMinutes(-1,[],"Trade ticks not subscribed",-1,[]);}
    }
    void CompactDom(){
        dom.Font=new Font("Segoe UI",8);dom.RowTemplate.Height=21;dom.ColumnHeadersHeight=25;
        dom.DefaultCellStyle.Padding=new Padding(2,0,2,0);dom.AlternatingRowsDefaultCellStyle.Padding=new Padding(2,0,2,0);dom.ColumnHeadersDefaultCellStyle.Padding=new Padding(2,0,2,0);
        dom.AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill;dom.Columns[0].FillWeight=29;dom.Columns[1].FillWeight=42;dom.Columns[2].FillWeight=29;
        dom.DefaultCellStyle.Alignment=DataGridViewContentAlignment.MiddleRight;
    }
    void BuildLadder(){
        ladder.Controls.Add(dom);ladder.Controls.Add(ladderStatus);
        dom.AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill;dom.SelectionMode=DataGridViewSelectionMode.CellSelect;
        ladderStatus.Text="DOM • L1\nBest bid/ask only. Blank = unknown.";
    }
    static string Fmt(double? n)=>n.HasValue?n.Value.ToString("0.##",CultureInfo.InvariantCulture):"";
    void UpdateDom(WorkspaceQuote q){
        bool fresh=q.Fresh(DateTimeOffset.UtcNow)&&!historical;
        ladderStatus.Text=$"DOM • L1 | {(fresh?"LIVE":historical?"BACKDATE":q.DataType==3||q.DataType==4?"DELAYED":"STALE / waiting")}\nBest bid/ask only. Blank = unknown.";
        string key=$"{q.Bid}|{q.Ask}|{q.Last}|{q.BidSize}|{q.AskSize}|{fresh}";
        if(key==domSignature)return;domSignature=key;dom.Rows.Clear();
        double? mid=q.Bid.HasValue&&q.Ask.HasValue?(q.Bid+q.Ask)/2:q.Last;
        if(!mid.HasValue||mid<=0)return;
        var levels=Enumerable.Range(-10,21).Select(i=>Math.Round(mid.Value,2)+i*.01).Where(x=>x>0).Concat(new[]{q.Bid,q.Ask}.Where(x=>x is >0).Select(x=>x!.Value)).Select(x=>Math.Round(x,4)).Distinct().OrderByDescending(x=>x);
        foreach(var n in levels){
            bool b=q.Bid.HasValue&&Math.Abs(n-q.Bid.Value)<.00005,a=q.Ask.HasValue&&Math.Abs(n-q.Ask.Value)<.00005;
            int i=dom.Rows.Add(b?Fmt(q.BidSize):"",n.ToString("0.00##"),a?Fmt(q.AskSize):"");
            if(b)dom.Rows[i].Cells[0].Style.ForeColor=Color.MediumSeaGreen;if(a)dom.Rows[i].Cells[2].Style.ForeColor=Color.LightCoral;
        }
        dom.ClearSelection();
    }
}
