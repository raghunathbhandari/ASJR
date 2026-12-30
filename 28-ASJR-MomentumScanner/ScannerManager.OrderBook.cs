namespace ASJR.Scanner;

internal sealed partial class ScannerManager
{
    readonly Dictionary<int,object> reportPositionContracts=new();
    sealed record ReportMark(int RequestId,WorkspaceQuote Quote);
    readonly Dictionary<int,ReportMark> reportMarks=new();
    readonly Dictionary<int,int> reportMarkIds=new();
    public WorkspacePosition[] BookPositions=>chartBrokerPositions.Values.Where(p=>p.Quantity!=0&&ManagedAccountIds().Contains(p.Account,StringComparer.Ordinal)).ToArray();
    public WorkspaceOrder[] BookOrders=>chartBrokerOrders.Values.Where(o=>!IsTerminal(o.Status)&&ManagedAccountIds().Contains(o.Account,StringComparer.Ordinal)).ToArray();
    public void EnsureOrderBookMarks(){
        if(!ApiConnected||HistoricalMode||!ib.Ready)return;
        // Prefer the existing chart quote; only subscribe for the remaining open positions.
        var wanted=BookPositions.Select(p=>p.ConId).Where(id=>!HasWorkspaceQuote(id)&&reportPositionContracts.ContainsKey(id)).Distinct().Take(24).ToHashSet();
        foreach(int cid in reportMarks.Keys.Where(cid=>!wanted.Contains(cid)&&cid!=ActiveBookActionConId()).ToArray())StopReportMark(cid);
        foreach(int cid in wanted){
            if(reportMarks.ContainsKey(cid))continue;
            int id=Id();reportMarks[cid]=new(id,WorkspaceQuote.Empty);reportMarkIds[id]=cid;
            try{
                object contract=reportPositionContracts[cid];
                if(Str(contract,"SecType")=="STK"&&Str(contract,"Exchange")!="SMART"){
                    var clone=typeof(object).GetMethod("MemberwiseClone",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic)!.Invoke(contract,null)!;
                    clone.GetType().GetProperty("Exchange")?.SetValue(clone,"SMART");contract=clone;
                }
                ib.Quote(id,contract);
            }catch(Exception ex){log.Write("WARN","Order book market data: "+ex.GetBaseException().Message);}
        }
    }
    void StopReportMark(int cid){
        if(!reportMarks.Remove(cid,out var q))return;
        reportMarkIds.Remove(q.RequestId);ExpectCancel(q.RequestId);try{ib.CancelQuote(q.RequestId);}catch{}
    }
    int ActiveBookActionConId()=>recoveredClose?.Contract.ConId??(paperClose is {Done:false,Failed:false} close?close.Bracket.Contract.ConId:exitRestore?.Contract.ConId??exitPairRebuild?.Contract.ConId??exitPairSubmission?.Contract.ConId??0);
    public void StopOrderBookMarks(){foreach(int cid in reportMarks.Keys.Where(cid=>cid!=ActiveBookActionConId()).ToArray())StopReportMark(cid);}
    void ReleaseBookMarksWhenHidden(){if(!workspaceReportsVisible&&reportMarks.Count>0)StopOrderBookMarks();}
    bool HandleOrderBookMark(string name,object?[] a){
        if(name is not ("marketDataType" or "tickPrice" or "tickSize")||a.Length<2||!reportMarkIds.TryGetValue(Convert.ToInt32(a[0]),out var cid))return false;
        var mark=reportMarks[cid];var q=mark.Quote;int field=Convert.ToInt32(a[1]);var now=DateTimeOffset.UtcNow;
        if(name=="marketDataType")reportMarks[cid]=mark with{Quote=WorkspaceQuote.Empty with{DataType=field}};
        else if(name=="tickPrice"&&a.Length>=3){
            double? price=BrokerNumber(a[2]) is double n&&n>0?n:null;
            q=field switch{1 or 66=>q with{Bid=price,BidAt=now},2 or 67=>q with{Ask=price,AskAt=now},4 or 68=>q with{Last=price,LastAt=now},_=>q};
            reportMarks[cid]=mark with{Quote=q};
        }
        return true;
    }
    // Shared display-only marks, isolated by broker contract ID. Never feed TradingQuote or order routing.
    readonly Dictionary<int,ChartPnlMark> valuationMarks=new();
    readonly Dictionary<int,DateTimeOffset> valuationCacheAt=new();
    public ChartPnlMark? BookPositionValuation(int cid){
        if(HistoricalMode||cid<=0)return null;
        if(!ApiConnected)return valuationMarks.GetValueOrDefault(cid);
        var now=DateTimeOffset.UtcNow;
        ChartPnlMark? QuoteMark(WorkspaceQuote q)=>q.DataType==1?ChartPnlMark.Create(q.Last,"LAST",q.LastAt):null;
        var chart=QuoteMark(ChartQuoteFor(cid));
        var report=reportMarks.TryGetValue(cid,out var r)?QuoteMark(r.Quote):null;
        var latest=new[]{chart,report}.Where(x=>x!=null).OrderByDescending(x=>x!.At).FirstOrDefault();
        var live=latest!=null&&now-latest.At<=TimeSpan.FromSeconds(15)?latest with{Source="LIVE"}:null;
        var previous=valuationMarks.GetValueOrDefault(cid);
        var last=new[]{latest,previous}.Where(x=>x!=null).OrderByDescending(x=>x!.At).FirstOrDefault();
        var tick=workspaceFeeds.TryGetValue(cid,out var chartFeed)?chartFeed.Minutes.Values.LastOrDefault():null;
        var tickMark=tick==null?null:ChartPnlMark.Create(tick.Close,"LAST",DateTimeOffset.FromUnixTimeSeconds(tick.LastTime));
        ChartPnlMark? close=null;
        if(live==null&&(!valuationCacheAt.TryGetValue(cid,out var checkedAt)||now-checkedAt>=TimeSpan.FromSeconds(5))){
            valuationCacheAt[cid]=now;
            try{
                var bar=candles.Get(cid,false).Values.LastOrDefault(b=>MarketMath.Completed(b.At,1,now));
                if(bar!=null)close=ChartPnlMark.Create(bar.Close,"CLOSE",bar.At);
            }catch(Exception ex){log.Write("WARN","P&L cache mark: "+ex.GetBaseException().Message);}
        }
        var result=ChartPnlMark.Select(live,last,tickMark,close);
        if(result!=null)valuationMarks[cid]=result.Source=="LIVE"?result with{Source="LAST"}:result;
        return result;
    }
    public double? BookPositionMark(int cid){
        if(!ApiConnected||HistoricalMode)return null;
        var now=DateTimeOffset.UtcNow;
        var chartQuote=ChartQuoteFor(cid);
        if(chartQuote.DataType==1&&chartQuote.LastAt.HasValue&&now-chartQuote.LastAt.Value<=TimeSpan.FromSeconds(15)&&chartQuote.Last is >0)return chartQuote.Last;
        return reportMarks.TryGetValue(cid,out var mark)&&mark.Quote.DataType==1&&mark.Quote.LastAt.HasValue&&now-mark.Quote.LastAt.Value<=TimeSpan.FromSeconds(15)&&mark.Quote.Last is >0?mark.Quote.Last:null;
    }
    // A close from either surface uses only the contract's matching real-time bid and ask.
    WorkspaceQuote TradingQuote(int conId,DateTimeOffset now){
        if(!ApiConnected||HistoricalMode)return WorkspaceQuote.Empty;
        var chartQuote=ChartQuoteFor(conId);if(chartQuote.Fresh(now))return chartQuote;
        return reportMarks.TryGetValue(conId,out var mark)&&mark.Quote.Fresh(now)?mark.Quote:WorkspaceQuote.Empty;
    }
    public bool BookCloseInProgress=>recoveredClose!=null||paperClose is {Done:false,Failed:false};
    object? BookCloseContract(WorkspacePosition position){
        if(!reportPositionContracts.TryGetValue(position.ConId,out var raw)||Int(raw,"ConId")!=position.ConId||Str(raw,"SecType")!="STK"||Str(raw,"Currency")!="USD")return null;
        try{var clone=typeof(object).GetMethod("MemberwiseClone",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic)!.Invoke(raw,null);
            if(clone==null)return null;
            clone.GetType().GetProperty("Exchange")?.SetValue(clone,"SMART");
            return Str(clone,"Exchange")=="SMART"?clone:null;
        }catch(Exception ex){log.Write("WARN","Position close contract: "+ex.GetBaseException().Message);return null;}
    }
    public string BookClose(WorkspacePosition position){
        if(TradingAccount!=position.Account||!ApiConnected||!ib.Ready||HistoricalMode)return "One verified connected IBKR account is required.";
        if(PaperCloseBusy&&!PairXRecoveryAvailable)return "Another broker order action is being reconciled; wait for its result.";
        if(!chartBrokerPositions.TryGetValue((position.Account,position.ConId),out var current)||current.Quantity!=position.Quantity||current.Quantity==0)return "Position changed; refresh the position row.";
        var now=DateTimeOffset.UtcNow;
        if(now-chartPositionsAt>TimeSpan.FromSeconds(30)||now-chartOrdersAt>TimeSpan.FromSeconds(30))return "Wait for fresh IBKR position and order snapshots.";
        if(PaperCloseKind(now) is not {} kind)return "Close is RTH-only (09:30 to regular close, New York time).";
        if(!CloseQuoteReady(position.ConId,kind,now))return "Fresh real-time bid/ask unavailable for this ticker; wait for its quote.";
        if(BookCloseContract(current) is not {} raw)return "Only resolved USD stock/ETF positions are supported for direct close.";
        var c=new WorkspaceContract(current.ConId,current.Symbol,raw);
        var tracked=ActivePapers(current.ConId,current.Account).ToArray();
        if(tracked.Length==0)return BeginRecoveredClose(c,current.Account,RecoveredPositionActionId,kind);
        if(tracked.Length==1&&Math.Abs(RemainingPaper(tracked[0])-Math.Abs(current.Quantity))<.000001&&tracked[0].Draft.Buy==(current.Quantity>0))
            return BeginPaperClose(c,current.Account,tracked[0].First,kind);
        return "Position contains multiple unresolved brackets; use the exact chart position action.";
    }
    public (double Price,string Source) BookPositionBasis(WorkspacePosition p){
        double? fill=GrossFillReference(p.Account,p.ConId,p.Quantity);
        return fill.HasValue?(fill.Value,"Fill"):(p.Average,"Cost");
    }
    internal static (double Amount,double Percent)? BookPnl(double basis,double mark,double signedQty){
        if(!double.IsFinite(basis)||!double.IsFinite(mark)||!double.IsFinite(signedQty)||basis<=0||mark<=0||signedQty==0)return null;
        double delta=(mark-basis)*Math.Sign(signedQty);
        return (delta*Math.Abs(signedQty),delta/basis*100);
    }
    public (double Amount,double Percent,string Source)? BookExitPnl(WorkspaceOrder o){
        if(!ApiConnected||!IsNamedExit(o)||o.Type is not ("STP" or "LMT"))return null;
        double? price=o.Type=="STP"?o.Stop:o.Limit;
        if(price is not >0)return null;
        int side=o.Action=="SELL"?1:o.Action=="BUY"?-1:0;
        double quantity=Math.Max(0,o.Quantity-ObservedFilled(o));
        if(side==0||quantity<=0)return null;
        int parent=Int(ExitSource(o),"ParentId");
        double reference;string source;
        var entry=chartBrokerOrders.Values.FirstOrDefault(x=>x.Id==parent&&x.ClientId==o.ClientId&&x.Account==o.Account&&x.ConId==o.ConId&&x.Action!=o.Action&&!IsTerminal(x.Status)&&ObservedFilled(x)==0);
        if(parent>0&&entry is {Type:"LMT",Limit:>0}){reference=entry.Limit.Value;source="Limit preview";}
        else if(chartBrokerPositions.TryGetValue((o.Account,o.ConId),out var pos)&&pos.Quantity*side>0&&quantity<=Math.Abs(pos.Quantity)){
            (reference,source)=BookPositionBasis(pos);
        }else return null;
        var result=BookPnl(reference,price.Value,side*quantity);
        return result.HasValue?(result.Value.Amount,result.Value.Percent,source):null;
    }
    public bool BookCanCancel(WorkspaceOrder order){
        if(PaperAccount!=order.Account||order.ClientId!=config.Int("Connection","ClientId")||order.Id<=0||!ApiConnected||HistoricalMode)return false;
        if(!chartBrokerOrders.TryGetValue(OrderKey(order.ClientId,order.Id,order.PermId),out var current)||current.ConId!=order.ConId||current.Account!=order.Account||!CanCancelBrokerState(current.Status))return false;
        if(FindPaper(order.Id) is {} p)return PaperCanCancelLeg(order.ConId,order.Id-p.First,order.Id);
        return PaperCanCancelRecovered(order.ConId,order.Id)&&ExitSource(current)!=null;
    }
    public string BookCancel(WorkspaceOrder order){
        if(!BookCanCancel(order))return "Order is no longer verified as cancellable; refresh IBKR.";
        if(FindPaper(order.Id) is {} p)return CancelPaperLeg(p.Contract,p.Account,order.Id-p.First,order.Id);
        if(!chartRecoveredOrderObjects.TryGetValue(OrderKey(order.ClientId,order.Id,order.PermId),out var source))return "Broker contract is unavailable; refresh orders.";
        return CancelRecoveredPaperOrder(new WorkspaceContract(order.ConId,order.Symbol,source.Contract),order.Account,order.Id);
    }
}
