using System.Globalization;
namespace ASJR.Scanner;

internal sealed partial class ScannerManager
{
    int nextBrokerOrderId=-1;
    sealed class PaperBracket(WorkspaceContract contract,string account,ChartOrderDraft draft,int first)
    {
        public WorkspaceContract Contract=contract;
        public string Account=account;
        public ChartOrderDraft Draft=draft;
        public int First=first;
        public object?[] Orders=new object?[3];
        public string[] States=["Waiting","Waiting","Waiting"];
        public double[] Filled=[0,0,0];
        public bool[] Seen=new bool[3];
        public bool Confirmed,Failed,CancelPending,ClosedAtMarket;
        public int EditLeg=-1,CancelLeg=-1;
        public double?[] AvgFill=new double?[3];
        public double EditPrice;
        public DateTimeOffset Sent=DateTimeOffset.UtcNow;
    }
    PaperBracket? paper;
    string paperMessage="";
    public string PaperOrderMessage{
        get{
            if(paper is {Failed:false} p&&(!p.Confirmed||p.EditLeg>=0||p.CancelPending)&&DateTimeOffset.UtcNow-p.Sent>TimeSpan.FromSeconds(30)){
                p.Failed=true;paperMessage="Broker acknowledgement incomplete. Check Gateway/TWS; do not resend.";
                log.Write("WARN",paperMessage+" | "+p.First);Audit(p,-1,"ACK TIMEOUT",paperMessage);
            }
            return paperMessage;
        }
    }
    public bool PaperCanStart=>!PaperCloseBusy&&(paper==null||paper is {Confirmed:true,Failed:false,EditLeg:<0,CancelPending:false} p&&
        ((p.States[0] is ("Cancelled" or "ApiCancelled")&&p.Filled[0]==0&&p.States.Skip(1).All(IsTerminal))||
        (p.States[0]=="Filled"&&p.States.Skip(1).All(IsTerminal)&&(p.ClosedAtMarket||p.States.Skip(1).Count(x=>x=="Filled")==1))));
    static bool IsTerminal(string s)=>s is "Filled" or "Cancelled" or "ApiCancelled";
    public ChartTradeLine[] PaperDisplay(int conId){
        if(paper is not { } p||p.Contract.ConId!=conId){
            // Existing/externally managed position is informational only; no ownership adoption.
            if(PaperAccount is { } account&&workspacePositions.TryGetValue((account,conId),out var position)&&position.Quantity!=0&&position.Average>0)
                return [new("Entry",position.Average,Color.White,false,true,Caption:"Position avg (snapshot)")];
            return [];
        }
        bool openPosition=!p.ClosedAtMarket&&p.Filled[0]>p.Filled[1]+p.Filled[2];
        return p.Draft.Lines(false).Where(x=>!IsTerminal(p.States[LineLeg(x.Name)])||(x.Name=="Entry"&&openPosition))
            .Select(x=>{
                int leg=LineLeg(x.Name);bool filledEntry=leg==0&&p.Filled[0]>0;
                return x with{Price=filledEntry?p.AvgFill[0]??double.NaN:x.Price,Caption=leg==0?(p.Draft.Buy?"BUY":"SELL")+(filledEntry?" filled":" entry"):x.Name,Confirmed=p.Confirmed,Movable=PaperCanMoveLeg(conId,leg),CanCancel=PaperCanCancelLeg(conId,leg)||(leg==0&&PaperCanClosePosition(conId,p.First)),OrderId=p.First+leg,ClosePosition=leg==0&&filledEntry};
            }).Where(x=>double.IsFinite(x.Price)).ToArray();
    }
    static int LineLeg(string name)=>name switch{"Entry"=>0,"TP"=>1,"SL"=>2,_=>-1};
    public bool PaperDraftValid(ChartOrderDraft d,bool editing)=>editing?d.Quantity>0&&double.IsFinite(d.Entry)&&double.IsFinite(d.Stop)&&double.IsFinite(d.Target)&&d.Entry>0&&d.Stop>0&&d.Target>0&&(d.Buy?d.Stop<d.Target:d.Stop>d.Target):d.Valid;
    public bool PaperCanCancelLeg(int conId,int leg)=>!PaperCloseBusy&&leg>=0&&leg<=2&&ApiConnected&&ib.Ready&&!HistoricalMode&&PaperAccount!=null&&paper is {Confirmed:true,Failed:false,EditLeg:<0,CancelPending:false} p&&p.Contract.ConId==conId&&p.Account==PaperAccount&&p.Filled[leg]==0&&p.States[leg] is ("Submitted" or "PreSubmitted")&&(leg==0?p.Filled[0]==0:p.States[0]=="Filled");
    public bool PaperCanCancelEntry(int conId)=>PaperCanCancelLeg(conId,0);
    public string CancelPaperEntry(WorkspaceContract c,string account)=>CancelPaperLeg(c,account,0,paper?.First??-1);
    public string CancelPaperLeg(WorkspaceContract c,string account,int leg,int orderId){
        if(!PaperCanCancelLeg(c.ConId,leg)||paper is not { } p||p.First+leg!=orderId||PaperAccount!=account||account!=p.Account)return "No verified matching unfilled working paper order to cancel.";
        p.CancelPending=true;p.CancelLeg=leg;p.Sent=DateTimeOffset.UtcNow;
        paperMessage=$"Cancellation requested for {LegName(leg)} #{orderId}; awaiting broker. Check attached exits.";
        Audit(p,leg,"CANCEL REQUEST",paperMessage);
        try{ib.CancelPaperOrder(orderId);log.Write("INFO",paperMessage);}catch(Exception e){p.Failed=true;paperMessage="Cancellation uncertain — check Gateway/TWS: "+e.GetBaseException().Message;Audit(p,leg,"CANCEL UNCERTAIN",paperMessage);log.Write("WARN",paperMessage);}
        return paperMessage;
    }
    public bool PaperCanMoveLeg(int conId,int leg)=>!PaperCloseBusy&&leg>=0&&leg<=2&&ApiConnected&&ib.Ready&&!HistoricalMode&&paper is {Confirmed:true,Failed:false,EditLeg:<0,CancelPending:false} p&&p.Contract.ConId==conId&&p.Account==PaperAccount&&p.Orders[leg]!=null&&p.Filled[leg]==0&&p.States[leg] is ("Submitted" or "PreSubmitted")&&(leg!=0||!p.Draft.Market);
    public ChartOrderDraft? PaperEditable(int conId)=>!PaperCloseBusy&&paper is {Confirmed:true,Failed:false,EditLeg:<0,CancelPending:false} p&&p.Contract.ConId==conId&&Enumerable.Range(0,3).Any(i=>p.States[i] is ("Submitted" or "PreSubmitted")&&p.Filled[i]==0)?p.Draft:null;
    public string? PaperAccount=>config.Int("Connection","Port")==4002&&WorkspaceAccounts.Split(',',StringSplitOptions.TrimEntries|StringSplitOptions.RemoveEmptyEntries) is {Length:1} a&&a[0].StartsWith("DU",StringComparison.Ordinal)&&a[0].Length>2&&a[0][2..].All(char.IsDigit)?a[0]:null;
    void ObserveOrderId(int id){if(id>=0&&id<int.MaxValue-8){nextBrokerOrderId=Math.Max(nextBrokerOrderId,id+1);requestId=Math.Max(requestId,id);}}
    public string? ValidatePaper(WorkspaceContract c,ChartOrderDraft draft,string account)
    {
        if(!ApiConnected||!ib.Ready||HistoricalMode||PaperAccount!=account||nextBrokerOrderId<0)return "Paper Gateway 4002, one verified DU account, live date and ready API required.";
        if(c.ConId<=0||Str(c.Contract,"SecType")!="STK"||Str(c.Contract,"Currency")!="USD"||Str(c.Contract,"Exchange")!="SMART"||WorkspaceQuoteConId!=c.ConId)return "Resolved USD stock/ETF and matching quote required.";
        if(!draft.Valid||!ChartQuote.Fresh(DateTimeOffset.UtcNow))return "Valid bracket and fresh real-time bid/ask required.";
        var q=ChartQuote;double mark=draft.Buy?q.Ask!.Value:q.Bid!.Value;
        if(draft.Market&&ChartOrderDraft.Round(mark)!=draft.Entry)return "Market reference changed. Review the updated draft and confirm again.";
        if(draft.Buy?(draft.Stop>=q.Bid!.Value||draft.Target<=q.Ask!.Value):(draft.Stop<=q.Ask!.Value||draft.Target>=q.Bid!.Value))return "SL/TP must remain on the correct side of the live spread.";
        return null;
    }
    public string SubmitPaper(WorkspaceContract c,ChartOrderDraft draft,string account)
    {
        if(!PaperCanStart)return "Existing bracket active or unresolved. Manage it in Reports/Gateway before another order.";
        if(ValidatePaper(c,draft,account) is { } error)return error;
        if(requestId>int.MaxValue-8||nextBrokerOrderId>int.MaxValue-8)return "Order ID limit reached.";
        int first=Math.Max(nextBrokerOrderId,requestId+1);
        requestId=first+2;nextBrokerOrderId=first+3;
        // Build all legs before sending any; only the final child transmits.
        object[] orders;
        try{orders=ib.BuildPaperBracket(first,account,draft);}
        catch(Exception ex){return "SDK order construction failed: "+ex.GetBaseException().Message;}
        LoadWorkspaceJournal();
        paperClose=null;paper=new(c,account,draft,first);
        paperMessage=$"Paper bracket {first}/{first+1}/{first+2}: awaiting IBKR acknowledgement.";
        try{
            for(int i=0;i<3;i++){Audit(paper,i,"SUBMIT REQUEST",i==0?(draft.Buy?"BUY":"SELL"):(draft.Buy?"SELL":"BUY"),qty:draft.Quantity);ib.PlacePaperOrder(first+i,c.Contract,orders[i]);}
            log.Write("INFO",$"PAPER BRACKET SENT | {account} | {c.Symbol} | {first}/{first+1}/{first+2} | {draft}");
        }catch(Exception ex){paper.Failed=true;paperMessage="Submission uncertain — inspect Gateway/TWS before retrying: "+ex.GetBaseException().Message;log.Write("ERROR",paperMessage+" | "+first);Audit(paper,-1,"SUBMIT UNCERTAIN",paperMessage);}
        return paperMessage;
    }
    public string ModifyPaper(WorkspaceContract c,ChartOrderDraft change,string account)
    {
        if(PaperCloseBusy||paper is not {Confirmed:true,Failed:false,EditLeg:<0,CancelPending:false} p||p.Contract.ConId!=c.ConId||p.Account!=account)return "No acknowledged matching paper bracket.";
        int[] changed=Enumerable.Range(0,3).Where(i=>Price(p.Draft,i)!=Price(change,i)).ToArray();
        if(changed.Length!=1||change.Buy!=p.Draft.Buy||change.Market!=p.Draft.Market||change.Quantity!=p.Draft.Quantity)return "Modify one price at a time; quantity and direction cannot change.";
        int leg=changed[0];if(leg==0&&(p.Draft.Market||p.Filled[0]>0||!change.Valid))return "Only an unfilled limit entry can be modified.";
        if(p.Orders[leg]==null||p.States[leg] is not ("Submitted" or "PreSubmitted")||p.Filled[leg]>0)return "Leg is not confirmed working/unfilled. Check broker reports.";
        // Market parent reference is historical after entry; validate the edited exits against the live spread, not a moving entry reference.
        if(!ApiConnected||!ib.Ready||HistoricalMode||PaperAccount!=account||!ChartQuote.Fresh(DateTimeOffset.UtcNow)||WorkspaceQuoteConId!=c.ConId)return "Verified paper session and fresh quote required.";
        var q=ChartQuote;if(!PaperDraftValid(change,true)||(leg==2&&(change.Buy?change.Stop>=q.Bid!.Value:change.Stop<=q.Ask!.Value))||(leg==1&&(change.Buy?change.Target<=q.Ask!.Value:change.Target>=q.Bid!.Value))||(leg==0&&(change.Buy?(change.Stop>=q.Bid!.Value||change.Target<=q.Ask!.Value):(change.Stop<=q.Ask!.Value||change.Target>=q.Bid!.Value))))return "Invalid modified bracket or live quote crossed SL/TP.";
        if(p.States[0]!="Filled"&&!change.Valid)return "Before entry fills, SL/TP must bracket entry.";
        double price=Price(change,leg);
        p.EditLeg=leg;p.EditPrice=price;p.Sent=DateTimeOffset.UtcNow;
        paperMessage=$"Modifying paper order {p.First+leg}; awaiting IBKR acknowledgement.";
        Audit(p,leg,"MODIFY REQUEST",requested:price,qty:change.Quantity);
        try{ib.ModifyPaperPrice(p.First+leg,c.Contract,p.Orders[leg]!,leg,price);log.Write("INFO",paperMessage+" | "+price.ToString(CultureInfo.InvariantCulture));}
        catch(Exception ex){p.Failed=true;paperMessage="Modification uncertain — inspect Gateway/TWS: "+ex.GetBaseException().Message;log.Write("ERROR",paperMessage);Audit(p,leg,"MODIFY UNCERTAIN",paperMessage);}
        return paperMessage;
    }
    static double Price(ChartOrderDraft d,int leg)=>leg==0?d.Entry:leg==1?d.Target:d.Stop;
    void PaperError(int id,int code,string message)
    {
        if(CloseError(id,code,message))return;
        if(paper is not { } p||id<p.First||id>p.First+2)return;
        Audit(p,id-p.First,"IBKR RESPONSE "+code,message);
        if(code==202){paperMessage="Broker cancellation reported: "+message;return;}
        // Any order-specific error/warning is conservatively treated as requiring reconciliation.
        p.Failed=true;paperMessage="IBKR order response — inspect Gateway/TWS: "+message;log.Write("WARN",paperMessage);
    }
    void PaperEvent(string name,object?[] a)
    {
        if(name is not ("openOrder" or "orderStatus")||a.Length<2)return;
        int id=Convert.ToInt32(a[0]);ObserveOrderId(id);
        if(CloseEvent(name,a,id))return;
        if(paper is not { } p||id<p.First||id>p.First+2)return;
        int leg=id-p.First;string priorState=p.States[leg];double priorFilled=p.Filled[leg];double? priorAvg=p.AvgFill[leg];
        if(name=="openOrder"&&a.Length>=4){
            object? order=a[2];if(order==null||Int(order,"ClientId")!=config.Int("Connection","ClientId")||Str(order,"Account")!=p.Account||Int(a[1],"ConId")!=p.Contract.ConId)return;
            if(Int(order,"ParentId")!=(leg==0?0:p.First)||Str(order,"Action")!=(leg==0?(p.Draft.Buy?"BUY":"SELL"):(p.Draft.Buy?"SELL":"BUY"))){p.Failed=true;paperMessage="IBKR bracket identity mismatch — check Gateway/TWS.";log.Write("WARN",paperMessage);Audit(p,leg,"IDENTITY MISMATCH",paperMessage);return;}
            p.Orders[leg]=order;p.Seen[leg]=true;var observed=Str(a[3],"Status");if(!IsTerminal(p.States[leg]))p.States[leg]=observed;
            if(p.EditLeg==leg&&p.States[leg] is ("Submitted" or "PreSubmitted")&&Num(order,leg==2?"AuxPrice":"LmtPrice") is double actual&&Math.Abs(actual-p.EditPrice)<.000001){
                p.Draft=p.Draft.Move(leg==0?"Entry":leg==1?"TP":"SL",actual);p.EditLeg=-1;
                paperMessage=$"IBKR confirmed modification {id} | {actual:0.00}";Audit(p,leg,"MODIFY CONFIRMED",requested:actual);log.Write("INFO",paperMessage);try{System.Media.SystemSounds.Beep.Play();}catch{}
            }
        }else if(name=="orderStatus"&&a.Length>=9&&Convert.ToInt32(a[8])==config.Int("Connection","ClientId")){
            p.States[leg]=Convert.ToString(a[1])??"";p.Filled[leg]=Math.Max(p.Filled[leg],BrokerNumber(a[2])??0);
            if(a.Length>4&&BrokerNumber(a[4]) is double avg&&avg>0)p.AvgFill[leg]=avg;
        }else return;
        if(priorState!=p.States[leg]||priorFilled!=p.Filled[leg]||priorAvg!=p.AvgFill[leg])
            Audit(p,leg,"IBKR "+p.States[leg],p.AvgFill[leg].HasValue?"Status average fill; exact execution time/price comes from execDetails.":null,
                executed:p.AvgFill[leg],qty:p.Filled[leg]>0?p.Filled[leg]:null);
        if(p.Failed)return;
        if(p.CancelPending&&p.CancelLeg==leg&&IsTerminal(p.States[leg])){
            p.CancelPending=false;p.CancelLeg=-1;Audit(p,leg,p.States[leg]=="Filled"?"CANCEL RACED FILL":"CANCEL CONFIRMED","Verify attached orders at broker.");
        }
        if(!p.Confirmed&&p.Seen.All(x=>x)&&p.States.All(x=>x is "Submitted" or "PreSubmitted" or "Filled")){
            p.Confirmed=true;paperMessage=$"IBKR confirmed paper bracket {p.First} | "+string.Join(" / ",p.States);log.Write("INFO",paperMessage);Audit(p,-1,"BRACKET ACKNOWLEDGED",paperMessage);try{System.Media.SystemSounds.Beep.Play();}catch{}
        }else if(p.Confirmed&&p.EditLeg<0&&!PaperCloseBusy)paperMessage=$"Paper bracket {p.First} | Entry {p.States[0]} | TP {p.States[1]} | SL {p.States[2]}";
    }
}
