namespace ASJR.Scanner;

internal sealed partial class ScannerManager
{
    readonly Dictionary<int,object> reportPositionContracts=new();
    sealed record ReportMark(int RequestId,int DataType=0,double? Last=null,DateTimeOffset? At=null);
    readonly Dictionary<int,ReportMark> reportMarks=new();
    readonly Dictionary<int,int> reportMarkIds=new();
    public WorkspacePosition[] BookPositions=>chartBrokerPositions.Values.Where(p=>p.Quantity!=0&&ManagedAccountIds().Contains(p.Account,StringComparer.Ordinal)).ToArray();
    public WorkspaceOrder[] BookOrders=>chartBrokerOrders.Values.Where(o=>!IsTerminal(o.Status)&&ManagedAccountIds().Contains(o.Account,StringComparer.Ordinal)).ToArray();
    public void EnsureOrderBookMarks(){
        if(!ApiConnected||HistoricalMode||!ib.Ready)return;
        // Prefer the existing chart quote; only subscribe for the remaining open positions.
        var wanted=BookPositions.Select(p=>p.ConId).Where(id=>id!=WorkspaceQuoteConId&&reportPositionContracts.ContainsKey(id)).Distinct().Take(24).ToHashSet();
        foreach(int cid in reportMarks.Keys.Where(cid=>!wanted.Contains(cid)).ToArray())StopReportMark(cid);
        foreach(int cid in wanted){
            if(reportMarks.ContainsKey(cid))continue;
            int id=Id();reportMarks[cid]=new(id);reportMarkIds[id]=cid;
            try{
                object contract=reportPositionContracts[cid];
                if(Str(contract,"SecType")=="STK"&&string.IsNullOrWhiteSpace(Str(contract,"Exchange"))){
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
    public void StopOrderBookMarks(){foreach(int cid in reportMarks.Keys.ToArray())StopReportMark(cid);}
    bool HandleOrderBookMark(string name,object?[] a){
        if(name is not ("marketDataType" or "tickPrice" or "tickSize")||a.Length<2||!reportMarkIds.TryGetValue(Convert.ToInt32(a[0]),out var cid))return false;
        var q=reportMarks[cid];int field=Convert.ToInt32(a[1]);
        if(name=="marketDataType")reportMarks[cid]=q with{DataType=field,Last=null,At=null};
        else if(name=="tickPrice"&&a.Length>=3&&field==4&&BrokerNumber(a[2]) is double price&&price>0)
            reportMarks[cid]=q with{Last=price,At=DateTimeOffset.UtcNow};
        return true;
    }
    public double? BookPositionMark(int cid){
        if(!ApiConnected||HistoricalMode)return null;
        var now=DateTimeOffset.UtcNow;
        if(WorkspaceQuoteConId==cid&&ChartQuote.DataType==1&&ChartQuote.LastAt.HasValue&&now-ChartQuote.LastAt.Value<=TimeSpan.FromSeconds(15)&&ChartQuote.Last is >0)return ChartQuote.Last;
        return reportMarks.TryGetValue(cid,out var q)&&q.DataType==1&&q.At.HasValue&&now-q.At.Value<=TimeSpan.FromSeconds(15)&&q.Last is >0?q.Last:null;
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
