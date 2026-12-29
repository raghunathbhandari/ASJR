using System.Globalization;
namespace ASJR.Scanner;

internal sealed class MainChartForm : Form
{
    readonly ScannerManager manager;
    readonly Func<bool> contextCurrent;
    readonly string settingsPath;
    readonly bool historical;
    readonly DateTimeOffset cutoff;
    readonly int openingMinutes;
    readonly ComboBox tickers=new(){DropDownStyle=ComboBoxStyle.DropDown,Width=130};
    readonly Label connection=new(){AutoSize=true,Padding=new Padding(7,7,0,0)};
    readonly Label ladderStatus=new(){Dock=DockStyle.Top,Height=56};
    readonly Label risk=new(){AutoSize=true,MaximumSize=new Size(239,0)};
    readonly RichTextBox activityBox=new(){Width=232,Height=160,ReadOnly=true,WordWrap=true,ScrollBars=RichTextBoxScrollBars.Vertical,Font=new Font("Segoe UI",8.5f),DetectUrls=false};
    int activityRevision=-1;string? activityAccount;
    readonly HashSet<string> clearedActivity=new(StringComparer.Ordinal);
    bool includeSL,includeTP;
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
    readonly Panel trading=new(){Dock=DockStyle.Right,Width=260};
    readonly Panel ladder=new(){Dock=DockStyle.Right,Width=182};
    readonly DataGridView dom=Grid("Bid","Price","Ask");
    readonly System.Windows.Forms.Timer timer=new(){Interval=500};
    WorkspaceContract? selected;
    CachedCandleChartForm[] charts=[];
    WebChartWorkspace? webChart;
    bool webUnavailable;
    ChartOrderDraft? draft;
    bool? direction;
    bool updating,closed,started,subscribed,contextLost,confirming;
    int lookupRevision=-1,historyRevision=-1;
    bool chartHasCandles;
    string? pendingTicker,waitingForConnection;
    DateTimeOffset nextCache=DateTimeOffset.MinValue;
    DateTimeOffset? lastMinute;int lastCount=-1,lastDailyCount=-1;
    double lastClose,lastVolume,lastOpen,lastHigh,lastLow;
    string domSignature="",paperLineSignature="";
    public MainChartForm(ScannerManager manager,Func<bool> contextCurrent,string home,string? initialSymbol,int openingMinutes,Action openReports,Action openPortfolio,Action openScanner)
    {
        this.manager=manager;this.contextCurrent=contextCurrent;this.openingMinutes=openingMinutes;
        historical=manager.HistoricalMode;cutoff=manager.EffectiveTime;settingsPath=Path.Combine(home,"MainChart.preferences.json");
        Text="ASJR Trading | MainChart | "+typeof(MainChartForm).Assembly.GetName().Version!.ToString(3);WindowState=FormWindowState.Maximized;MinimumSize=new Size(1150,710);
        Width=1600;Height=920;Font=new Font("Segoe UI",9);StartPosition=FormStartPosition.CenterParent;
        LoadPreferences();
        initialSymbol??=ReadLastTicker();
        var toolbar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=33,WrapContents=false,Padding=new Padding(3,2,3,2)};
        var reportsMenu=new MenuStrip{Dock=DockStyle.None,AutoSize=true,Margin=new Padding(1),Padding=Padding.Empty};reportsMenu.Items.Add(new ToolStripMenuItem("Scanner",null,(_,_)=>openScanner()));reportsMenu.Items.Add(new ToolStripMenuItem("Portfolio",null,(_,_)=>openPortfolio()));reportsMenu.Items.Add(new ToolStripMenuItem("Reports",null,(_,_)=>openReports()));
        toolbar.Controls.AddRange([new Label{Text="ASJR MainChart",AutoSize=true,Padding=new Padding(0,7,4,0)},tickers,
            Button("Load",LoadTypedTicker),Button("Tickers",()=>ReloadSymbols(tickers.Text)),Button("Candles",()=>{RefreshCharts(true);manager.RefreshWorkspaceHistory();}),
            Button("Trade",()=>trading.Visible=!trading.Visible),
            Button("DOM",()=>ladder.Visible=!ladder.Visible),reportsMenu,connection]);
        Controls.Add(chartArea);Controls.Add(ladder);Controls.Add(trading);Controls.Add(toolbar);
        BuildTrading();BuildLadder();
        ScannerTheme.Get("Dark").Apply(this);CompactDom();
        foreach(var b in new[]{buyMarket,buyLimit}){b.BackColor=Color.FromArgb(32,105,72);b.ForeColor=Color.White;}
        foreach(var b in new[]{sellMarket,sellLimit}){b.BackColor=Color.FromArgb(102,52,125);b.ForeColor=Color.White;}
        addTP.BackColor=Color.FromArgb(32,105,72);addSL.BackColor=Color.FromArgb(138,54,65);addTP.ForeColor=addSL.ForeColor=Color.White;
        okButton.Enabled=false;okButton.Text="OK (paper)";
        notice.Text="Select direction and order type. Paper Gateway 4002 only; live orders blocked.";
        ReloadSymbols(initialSymbol);
        chartArea.Controls.Add(new Label{Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleCenter,ForeColor=Color.Silver,Text="Type a US stock or ETF ticker above, then press Enter or Load."});
        tickers.SelectionChangeCommitted+=(_,_)=>{if(!updating&&started)LoadTypedTicker();};
        tickers.KeyDown+=(_,e)=>{if(e.KeyCode==Keys.Enter){LoadTypedTicker();e.Handled=true;e.SuppressKeyPress=true;}};
        Shown+=(_,_)=>{started=true;if(!string.IsNullOrWhiteSpace(initialSymbol))LoadTypedTicker();timer.Start();};
        timer.Tick+=(_,_)=>RefreshWorkspace();
        FormClosed+=(_,_)=>{closed=true;timer.Stop();timer.Dispose();manager.StopWorkspaceQuote();manager.CancelWorkspaceLookup();manager.StopWorkspaceHistory();SavePreferences();};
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
        activityBox.Text="Waiting for verified paper account…";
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
        string? account=manager.PaperAccount;
        if(activityRevision==manager.PaperActivityRevision&&activityAccount==account)return;
        bool atEnd=activityBox.SelectionStart>=Math.Max(0,activityBox.TextLength-2);int selection=activityBox.SelectionStart;
        if(activityAccount!=account)clearedActivity.Clear();
        var rows=manager.PaperActivityRows().Where(x=>!clearedActivity.Contains(x.Display())).ToArray();activityRevision=manager.PaperActivityRevision;activityAccount=account;
        activityBox.Text=rows.Length==0?"No recorded paper order activity.":""+string.Join(Environment.NewLine+Environment.NewLine,rows.Select(x=>x.Display()));
        activityBox.SelectionStart=atEnd?activityBox.TextLength:Math.Min(selection,activityBox.TextLength);activityBox.ScrollToCaret();
    }
    void CancelChartOrder(string name,int orderId){
        int leg=name switch{"Entry"=>0,"TP"=>1,"SL"=>2,_=>-1};
        if(!contextCurrent()||selected is not { } c)return;
        if(orderId==0){if(draft!=null&&!editBroker){if(leg==2){includeSL=false;DisplayDraft();}else if(leg==1){includeTP=false;DisplayDraft();}else ClearDraft();}return;}
        if(manager.PaperAccount is not { } account)return;
        bool recovered=leg==0&&manager.PaperCanCloseRecovered(c.ConId,orderId);
        if(recovered||leg==0&&manager.PaperCanClosePosition(c.ConId,orderId)){
            string? kind=ScannerManager.PaperCloseKind(DateTimeOffset.UtcNow);
            if(kind==null){notice.Text="US stock close unavailable outside 04:00–20:00 New York time.";return;}
            string method=kind=="MKT"?"market order":"extended-hours limit order at the current bid (long) or ask (short)";
            string closeWarning=kind=="LMT"?"\nLimit execution is not guaranteed. If not confirmed filled within 30 seconds, the app will request cancellation of the remaining exit.":"";
            string position=recovered?"entire recovered net position":"filled position";
            if(MessageBox.Show(this,$"PAPER {c.Symbol}: close {position} using a {method}?\nAttached exits will be cancelled first and remaining quantity verified. If closure fails, verify IBKR immediately; protection may be removed."+closeWarning,"Confirm paper position close",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
            if(contextCurrent()&&selected?.ConId==c.ConId)notice.Text=recovered?manager.BeginRecoveredClose(c,account,orderId,kind):manager.BeginPaperClose(c,account,orderId,kind);
            return;
        }
        if(manager.PaperCanCancelRecovered(c.ConId,orderId)){
            if(MessageBox.Show(this,$"PAPER {c.Symbol}: cancel recovered working order #{orderId}? IBKR may cancel linked exits; ASJR will try to restore the other exit only if broker state is verified. There may be a protection gap. Verify remaining orders.","Confirm recovered order cancellation",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
            if(contextCurrent()&&selected?.ConId==c.ConId)notice.Text=manager.CancelRecoveredPaperOrder(c,account,orderId);
            return;
        }
        if(!manager.PaperCanCancelLeg(c.ConId,leg,orderId))return;
        string warning=leg==0?"Cancel this unfilled entry? A fill can race cancellation; verify attached exits.":"Cancel this working or held protective order? The linked sibling may also cancel. The position can remain open without protection. Verify both exits in Gateway/TWS.";
        if(MessageBox.Show(this,$"PAPER {c.Symbol} {name} #{orderId}\n"+warning,"Confirm paper cancellation",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
        if(!contextCurrent()||selected?.ConId!=c.ConId||manager.PaperAccount!=account)return;
        notice.Text=manager.CancelPaperLeg(c,account,leg,orderId);RefreshActivity();
    }
    // One editable price confirmation for either a local bracket leg or a recovered broker order.
    double? ConfirmWorkingPrice(WorkspaceContract c,string name,int orderId,double price){
        using var dialog=new Form{Text=name.StartsWith("Add ",StringComparison.Ordinal)?$"{c.Symbol} {name}":$"Modify {c.Symbol} {name} #{orderId}",Width=380,Height=190,FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,MinimizeBox=false,StartPosition=FormStartPosition.CenterParent};
        var layout=new FlowLayoutPanel{Dock=DockStyle.Fill,FlowDirection=FlowDirection.TopDown,WrapContents=false,Padding=new Padding(12)};
        var field=new TextBox{Width=330,Text=ChartOrderDraft.Round(price).ToString("0.00",CultureInfo.InvariantCulture)};
        var info=new Label{Text=name.StartsWith("Add ",StringComparison.Ordinal)?"Enter the price for the new paper exit. Broker verification is required.":"Enter the new price. The same broker order ID is retained; execution is not guaranteed.",AutoSize=true,MaximumSize=new Size(330,0)};
        var buttons=new FlowLayoutPanel{Width=330,Height=35,WrapContents=false};
        var ok=new ThemeButton{Text="OK (paper)",Width=145,DialogResult=DialogResult.OK};var cancel=new ThemeButton{Text="Cancel",Width=145,DialogResult=DialogResult.Cancel};
        buttons.Controls.AddRange([ok,cancel]);layout.Controls.AddRange([info,field,buttons]);dialog.Controls.Add(layout);dialog.AcceptButton=ok;dialog.CancelButton=cancel;ScannerTheme.Get("Dark").Apply(dialog);
        field.SelectAll();
        if(dialog.ShowDialog(this)!=DialogResult.OK)return null;
        return double.TryParse(field.Text,NumberStyles.Float,CultureInfo.InvariantCulture,out double result)&&double.IsFinite(result)&&result>0?ChartOrderDraft.Round(result):null;
    }
    void MoveChartOrder(string name,double price,int orderId){
        if(!contextCurrent()||selected is not { } c||!double.IsFinite(price)||price<=0)return;
        int leg=name switch{"Entry"=>0,"TP"=>1,"SL"=>2,_=>-1};
        if(leg<0)return;
        if(orderId==0){if(draft!=null&&!editBroker){draft=draft.Move(name,price);DisplayDraft();}return;}
        if(manager.PaperAccount is not { } account)return;
        var original=manager.PaperDisplay(c.ConId).FirstOrDefault(x=>x.Name==name&&x.OrderId==orderId&&x.Movable);
        if(original==null)return;
        bool recovered=manager.PaperCanMoveRecovered(c.ConId,orderId);
        var tracked=recovered?null:manager.PaperEditable(c.ConId,orderId-leg);
        if(!recovered&&(tracked==null||!manager.PaperCanMoveLeg(c.ConId,leg,orderId)))return;
        double chosen=ChartOrderDraft.Round(price);
        if(leg==0){if(ConfirmWorkingPrice(c,name,orderId,price) is not double confirmed)return;chosen=confirmed;}
        if(!contextCurrent()||selected?.ConId!=c.ConId||manager.PaperAccount!=account)return;
        var current=manager.PaperDisplay(c.ConId).FirstOrDefault(x=>x.Name==name&&x.OrderId==orderId&&x.Movable);
        if(current==null||current.Price!=original.Price){notice.Text="Broker order changed during confirmation; drag again.";return;}
        if(Math.Abs(chosen-current.Price)<.005)return;
        if(recovered)notice.Text=manager.MoveRecoveredPaperOrder(c,account,orderId,chosen);
        else if(tracked!=null&&manager.PaperEditable(c.ConId,orderId-leg)==tracked)notice.Text=manager.ModifyPaper(c,tracked.Move(name,chosen),account,orderId-leg);
        else notice.Text="Broker bracket changed during confirmation; review again.";
        RefreshActivity();
    }
    void AddExit(bool isStop){
        if(!contextCurrent()||selected is not {} c||historical)return;
        if(draft!=null&&!editBroker){
            if(isStop)includeSL=true;else includeTP=true;
            DisplayDraft();return;
        }
        if(manager.PaperAccount is not {} account)return;
        var lines=manager.PaperDisplay(c.ConId).Where(x=>x.Name=="Entry"&&x.OrderId!=0).ToArray();
        if(lines.Length!=1){notice.Text="Wait for one verified pending entry or filled position on this ticker.";return;}
        var reference=lines[0];bool buy=reference.Side>0;
        double pct=(double)(isStop?slPercent.Value:tpPercent.Value)/100;
        double initial=reference.Price*(1+(isStop?(buy?-1:1):(buy?1:-1))*pct);
        if(ConfirmWorkingPrice(c,isStop?"Add SL":"Add TP",reference.OrderId,initial) is not double price)return;
        if(contextCurrent()&&selected?.ConId==c.ConId&&manager.PaperAccount==account)notice.Text=manager.AddIndependentExit(c,account,isStop,price);
        RefreshActivity();
    }
    void ConfirmPaper()
    {
        if(!ReadDraftInputs()||selected==null||!contextCurrent()||historical)return;
        var d=draft!;var contract=selected;bool modifying=editBroker;int first=editFirst;
        if(manager.PaperAccount is not { } account){notice.Text="Paper Gateway 4002 and one verified DU account required. Live submission blocked.";return;}
        if(!modifying&&manager.ValidatePaper(contract,d,account,includeSL,includeTP) is { } reason){notice.Text=reason;return;}
        if(!modifying&&manager.PaperStartBlock(contract.ConId,d.Buy,account) is { } block){notice.Text=block;return;}
        string? session=ScannerManager.PaperCloseKind(DateTimeOffset.UtcNow);
        if(!modifying&&session==null){notice.Text="New orders require US pre-market, regular or after-hours.";return;}
        var effective=modifying?d:ScannerManager.EffectiveEntryDraft(d,session!);
        string entryKind=effective.Market?"MARKET":d.Market?"MARKETABLE LIMIT (Outside RTH)":"LIMIT (Outside RTH eligible)";
        string details=$"{(modifying?"MODIFY #"+first:"SUBMIT")} PAPER | {account}\n{contract.Symbol} {(d.Buy?"BUY":"SELL")} {d.Quantity} {entryKind}\nEntry {d.Entry:0.00} {(effective.Market?"(reference only)":"")}\nSL {(includeSL?d.Stop.ToString("0.00",CultureInfo.InvariantCulture):"None")} | TP {(includeTP?d.Target.ToString("0.00",CultureInfo.InvariantCulture):"None")}\nDAY entry, GTC exits. Limit TP eligible outside RTH; plain SL regular hours only. Execution not guaranteed.";
        confirming=true;DialogResult decision;
        try{decision=MessageBox.Show(this,details,"Confirm IBKR paper order",MessageBoxButtons.OKCancel,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2);}finally{confirming=false;}
        if(decision!=DialogResult.OK)return;
        if(!contextCurrent()||selected?.ConId!=contract.ConId||manager.PaperAccount!=account||draft!=d||editBroker!=modifying||editFirst!=first){notice.Text="Order context or price changed — review and confirm again.";return;}
        string message=modifying?manager.ModifyPaper(contract,d,account,first):manager.SubmitPaper(contract,d,account,session!,includeSL,includeTP);
        ClearDraft();notice.Text=message;brokerNotice.Text=manager.PaperOrderMessage;
    }
    void StartEntry(bool buy,bool market){ClearDraft();direction=buy;CreateDraft(market);}
    void CreateDraft(bool market)
    {
        editBroker=false;editFirst=-1;
        if(selected==null||!direction.HasValue||webChart is {Rendered:false}){notice.Text="Wait for chart candles, then select BUY or SELL.";return;}
        var q=manager.ChartQuote;bool live=!historical&&subscribed&&q.Fresh(DateTimeOffset.UtcNow);
        double price=live?(direction.Value?q.Ask!.Value:q.Bid!.Value):manager.ReadWorkspaceChart(selected,historical?cutoff:DateTimeOffset.UtcNow).Minute.LastOrDefault()?.Close??0;
        if(price<=0||!double.IsFinite(price)){notice.Text="No price available for preview.";return;}
        includeSL=includeTP=false;
        draft=ChartOrderDraft.Create(direction.Value,market,(int)quantity.Value,price,(double)slPercent.Value,(double)tpPercent.Value);
        notice.Text=live?"Live L1 reference. Drag or edit lines; OK confirms a paper order.":"Cached price reference only. No live trade transmission.";
        DisplayDraft();
    }
    void ResetPercent(){if(draft!=null){draft=ChartOrderDraft.Create(draft.Buy,draft.Market,draft.Quantity,draft.Entry,(double)slPercent.Value,(double)tpPercent.Value);DisplayDraft();}}
    void ClearDraft(){
        editBroker=false;editFirst=-1;paperLineSignature="!";quantity.Enabled=slPercent.Enabled=tpPercent.Enabled=true;draft=null;includeSL=includeTP=false;entry.ReadOnly=stop.ReadOnly=target.ReadOnly=false;entry.Clear();stop.Clear();target.Clear();risk.Text="Risk —\nReward —\nR:R —";okButton.Enabled=false;
        SendTradeLines(selected==null?[]:manager.PaperDisplay(selected.ConId));
        notice.Text="No pending preview; no broker orders changed.";
    }
    void DisplayDraft(){
        if(draft==null)return;updating=true;
        try{
            entry.Text=draft.Entry.ToString("0.00",CultureInfo.InvariantCulture);stop.Text=includeSL?draft.Stop.ToString("0.00",CultureInfo.InvariantCulture):"";target.Text=includeTP?draft.Target.ToString("0.00",CultureInfo.InvariantCulture):"";
            entry.ReadOnly=draft.Market||(editBroker&&selected!=null&&!manager.PaperCanMoveLeg(selected.ConId,0,editFirst));stop.ReadOnly=editBroker&&selected!=null&&!manager.PaperCanMoveLeg(selected.ConId,2,editFirst+2);target.ReadOnly=editBroker&&selected!=null&&!manager.PaperCanMoveLeg(selected.ConId,1,editFirst+1);quantity.Enabled=!editBroker;slPercent.Enabled=tpPercent.Enabled=!editBroker;
            risk.Text=!includeSL||!includeTP?$"Risk {(includeSL?$"${draft.Risk:N2}":"—")}\nReward {(includeTP?$"${draft.Reward:N2}":"—")}\nR:R —":editBroker?"Working order prices — fill price may differ.":$"Risk  ${draft.Risk:N2}\nReward  ${draft.Reward:N2}\nR:R  {(draft.Risk>0?$"1:{draft.Reward/draft.Risk:0.00}":"—")}"+((editBroker?manager.PaperDraftValid(draft,true):ScannerManager.OptionalDraftValid(draft,includeSL,includeTP))?"":"\nInvalid bracket direction / prices");
            okButton.Enabled=(editBroker?manager.PaperDraftValid(draft,true):ScannerManager.OptionalDraftValid(draft,includeSL,includeTP))&&manager.PaperAccount!=null&&!historical;
            SendTradeLines(selected==null?[]:manager.PaperDisplay(selected.ConId));
        }finally{updating=false;}
    }
    void SendTradeLines(ChartTradeLine[] working){
        // A local preview never disables unrelated verified broker actions.
        var lines=draft==null?working:working.Concat(draft.Lines(true).Where(x=>x.Name=="Entry"||x.Name=="SL"&&includeSL||x.Name=="TP"&&includeTP).Select(x=>x with{CanCancel=true,Side=draft.Buy?1:-1,Quantity=draft.Quantity,EntryReference=draft.Entry,OrderType=draft.Market?(ScannerManager.PaperCloseKind(DateTimeOffset.UtcNow)=="LMT"?"LMT":"MKT"):"LMT"})).ToArray();
        for(int i=0;i<charts.Length;i++)charts[i].SetTradeLines(i==2?lines:[]);webChart?.SetDraft(lines);
    }
    bool ReadDraftInputs(){
        if(updating||draft==null)return false;
        double? Val(TextBox b)=>double.TryParse(b.Text,NumberStyles.Float,CultureInfo.InvariantCulture,out var v)&&double.IsFinite(v)&&v>0?v:null;
        if(Val(entry) is not { } e||includeSL&&Val(stop)==null||includeTP&&Val(target)==null){notice.Text="Enter valid positive prices.";okButton.Enabled=false;return false;}
        draft=draft.Move("Entry",e);if(includeSL)draft=draft.Move("SL",Val(stop)!.Value);if(includeTP)draft=draft.Move("TP",Val(target)!.Value);DisplayDraft();return (editBroker?manager.PaperDraftValid(draft,true):ScannerManager.OptionalDraftValid(draft,includeSL,includeTP));
    }
    string LastTickerPath=>Path.Combine(Path.GetDirectoryName(settingsPath)!,"MainChart.lastTicker.txt");
    string? ReadLastTicker(){try{return ScannerManager.NormalizeWorkspaceSymbol(File.ReadAllText(LastTickerPath));}catch{return null;}}
    void SaveLastTicker(string symbol){try{File.WriteAllText(LastTickerPath+".tmp",symbol);File.Move(LastTickerPath+".tmp",LastTickerPath,true);}catch{}}
    void LoadPreferences(){
        try{if(File.Exists(settingsPath)){
            var vals=System.Text.Json.JsonSerializer.Deserialize<decimal[]>(File.ReadAllText(settingsPath));
            if(vals?.Length==2){slPercent.Value=Math.Clamp(vals[0],slPercent.Minimum,slPercent.Maximum);tpPercent.Value=Math.Clamp(vals[1],tpPercent.Minimum,tpPercent.Maximum);}
        }}catch{}
    }
    void SavePreferences(){try{File.WriteAllText(settingsPath+".tmp",System.Text.Json.JsonSerializer.Serialize(new[]{slPercent.Value,tpPercent.Value}));File.Move(settingsPath+".tmp",settingsPath,true);}catch{}}
    void ReloadSymbols(string? symbol)
    {
        var items=manager.WorkspaceContracts();
        if(selected!=null&&!items.Any(x=>x.ConId==selected.ConId))items=items.Append(selected).OrderBy(x=>x.Symbol).ToArray();
        updating=true;try{
            tickers.Items.Clear();tickers.Items.AddRange(items.Cast<object>().ToArray());
            int idx=Array.FindIndex(items,x=>string.Equals(x.Symbol,symbol,StringComparison.OrdinalIgnoreCase));
            if(idx>=0)tickers.SelectedIndex=idx;else tickers.Text=symbol??"";
        }finally{updating=false;}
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
        if(selected?.Symbol==symbol&&(webChart!=null||charts.Length==3)){pendingTicker=null;manager.CancelWorkspaceLookup();manager.RefreshWorkspaceHistory();manager.RefreshChartBrokerOrders(true);return;}
        pendingTicker=symbol;manager.CancelWorkspaceLookup();
        var known=manager.WorkspaceContracts().SingleOrDefault(x=>string.Equals(x.Symbol,symbol,StringComparison.OrdinalIgnoreCase));
        if(known!=null){pendingTicker=null;ChangeTicker(known);return;}
        connection.Text="Resolving "+symbol+" through IBKR";
        manager.ResolveWorkspaceSymbol(symbol);
    }
    void ChangeTicker(WorkspaceContract next)
    {
        if(!contextCurrent())return;
        if(selected?.ConId==next.ConId&&(webChart!=null||charts.Length==3))return;
        ClearDraft();direction=null;manager.StopWorkspaceQuote();manager.StopWorkspaceHistory();subscribed=false;selected=next;ReloadSymbols(next.Symbol);SaveLastTicker(next.Symbol);
        var data=manager.ReadWorkspaceChart(next,historical?cutoff:DateTimeOffset.UtcNow);
        if(!webUnavailable){
            if(webChart==null){
                foreach(Control control in chartArea.Controls.Cast<Control>().ToArray())control.Dispose();
                webChart=new WebChartWorkspace(Path.GetDirectoryName(settingsPath)!){Dock=DockStyle.Fill};
                webChart.OrderCancelRequested+=CancelChartOrder;
                webChart.DraftMoved+=MoveChartOrder;
                webChart.Failed+=reason=>{
                    if(closed)return;
                    webUnavailable=true;var old=webChart;webChart=null;
                    // Defer disposal until the WebView event has returned.
                    BeginInvoke(new Action(()=>{old?.Dispose();if(!closed&&selected!=null){BuildNativeCharts(selected,manager.ReadWorkspaceChart(selected,historical?cutoff:DateTimeOffset.UtcNow));notice.Text="Web renderer unavailable; native fallback: "+reason;DisplayDraft();}}));
                };
                chartArea.Controls.Add(webChart);webChart.Start();
            }
            webChart?.NewTicker();webChart?.SetSnapshot(next.Symbol,data,openingMinutes);
        }else BuildNativeCharts(next,data);
        lastCount=-1;nextCache=DateTimeOffset.UtcNow.AddSeconds(2);Text="ASJR Trading | MainChart | "+next.Symbol+" | "+typeof(MainChartForm).Assembly.GetName().Version!.ToString(3);
        chartHasCandles=data.Minute.Length>0;
        manager.BeginWorkspaceHistory(next,historical?cutoff:DateTimeOffset.UtcNow,historical);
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
        charts[2].TradeCancelRequested+=CancelChartOrder;
        charts[2].TradeDragged+=MoveChartOrder;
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
        if(!contextCurrent()){if(!contextLost){contextLost=true;if(subscribed){manager.StopWorkspaceQuote();subscribed=false;}manager.CancelWorkspaceLookup();manager.StopWorkspaceHistory();connection.Text="Connection/date changed — reopen MainChart";okButton.Enabled=false;}return;}
        if(manager.ApiConnected&&waitingForConnection!=null){tickers.Text=waitingForConnection;waitingForConnection=null;LoadTypedTicker();}
        if(!manager.ApiConnected&&subscribed){manager.StopWorkspaceQuote();subscribed=false;}
        if(manager.WorkspaceLookupRevision!=lookupRevision){
            lookupRevision=manager.WorkspaceLookupRevision;
            if(pendingTicker!=null&&manager.WorkspaceResolved is { } resolved&&string.Equals(resolved.Symbol,pendingTicker,StringComparison.OrdinalIgnoreCase)){
                pendingTicker=null;ChangeTicker(resolved);
            }
        }
        if(manager.WorkspaceHistoryRevision!=historyRevision){historyRevision=manager.WorkspaceHistoryRevision;RefreshCharts(true);}
        if(!historical&&manager.ApiConnected&&!subscribed&&selected!=null){manager.BeginWorkspaceQuote(selected);subscribed=true;}
        if(webChart!=null&&subscribed&&!historical&&selected!=null)manager.EnsureWorkspaceTrades(selected);
        if(selected!=null&&!historical)manager.RefreshChartBrokerOrders();
        var q=manager.ChartQuote;
        connection.Text=$"{(historical?"BACKDATE":manager.WorkspaceEnvironment)} | {manager.ConnectionState} | {manager.WorkspaceAccounts} | {selected?.Symbol??"—"} | L1 {Fmt(q.Last)} | "+(pendingTicker!=null?manager.WorkspaceLookupStatus:manager.WorkspaceHistoryStatus)+manager.ChartBrokerOrderStatus;
        if(DateTimeOffset.UtcNow>=nextCache){nextCache=DateTimeOffset.UtcNow.AddSeconds(10);RefreshCharts(false);}
        brokerNotice.Text=manager.PaperOrderMessage;RefreshActivity();
        if(selected!=null&&(webChart!=null||charts.Length==3)){
            var lines=manager.PaperDisplay(selected.ConId);
            string signature=string.Join("|",lines.Select(x=>x.Name+":"+x.Price.ToString(CultureInfo.InvariantCulture)+":"+x.CanCancel+":"+x.OrderId+":"+x.Confirmed+":"+x.Caption+":"+x.Movable+":"+x.ClosePosition+":"+x.Side+":"+x.Quantity+":"+x.EntryReference+":"+x.OrderType));
            if(signature!=paperLineSignature){paperLineSignature=signature;SendTradeLines(lines);}
        }
        if(!confirming&&draft?.Market==true&&!editBroker&&!stop.Focused&&!target.Focused&&q.Fresh(DateTimeOffset.UtcNow)&&!historical){
            double mark=draft.Buy?q.Ask!.Value:q.Bid!.Value;
            if(ChartOrderDraft.Round(mark)!=draft.Entry){draft=draft with{Entry=ChartOrderDraft.Round(mark)};DisplayDraft();}
        }
        UpdateDom(q);
        double? livePrice=!historical&&q.DataType==1&&q.LastAt.HasValue&&DateTimeOffset.UtcNow-q.LastAt.Value<TimeSpan.FromSeconds(15)?q.Last:null;
        foreach(var chart in charts)chart.SetLivePrice(livePrice);webChart?.SetQuote(livePrice);webChart?.SetLiveMinutes(manager.WorkspaceLiveRevision,manager.WorkspaceLiveMinutes,manager.WorkspaceTradeStatus);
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
