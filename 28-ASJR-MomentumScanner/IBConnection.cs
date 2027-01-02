using System.Collections.Concurrent;
using System.Reflection;
using System.Net.Sockets;
using System.Runtime.Loader;
namespace ASJR.Scanner;
// SDK is supplied locally from IBKR; reflection keeps the UI build independent of proprietary DLLs.
public class CallbackProxy : DispatchProxy
{
    public Action<string,object?[]>? Handler;
    protected override object? Invoke(MethodInfo? targetMethod,object?[]? args)
    {
        if(targetMethod!=null)Handler?.Invoke(targetMethod.Name,args??[]);
        return targetMethod?.ReturnType is {IsValueType:true} t && t!=typeof(void)?Activator.CreateInstance(t):null;
    }
}
internal sealed class IBConnection : IDisposable
{
    readonly ConcurrentQueue<(string Name,object?[] Args)> events=new();
    readonly CancellationTokenSource stop=new();
    Assembly? sdk; dynamic? client, signal, reader;
    volatile bool disposed;
    // R69 draft: mutation is paper-only until all release safety gates are implemented.
    volatile string? mutationAccount;
    internal static bool LocalGatewayHost(string host)=>host is "localhost" or "127.0.0.1" or "::1";
    internal static string? DraftMutationAccount(string managedAccounts,string expectedPaperAccount){
        string? account=ScannerManager.VerifiedTradingAccount(managedAccounts);
        return account!=null&&account.StartsWith("DU",StringComparison.Ordinal)&&
            (expectedPaperAccount.Length==0||account==expectedPaperAccount)?account:null;
    }
    void RequireDraftMutation(string? account=null){
        string? authorized=mutationAccount;
        if(authorized==null||account!=null&&account!=authorized)
            throw new InvalidOperationException("2.0.69 safety draft: verified paper-account mutation only; live orders are disabled.");
    }
    public bool Ready {get;private set;}
    public bool TryRead(out (string Name,object?[] Args) message)=>events.TryDequeue(out message);
    public IBConnection(Ini c,string basePath,bool connect=true)
    {
        if(!connect)return;
        _=Task.Run(async()=>{
            try {
                if(!LocalGatewayHost(c.Get("Connection","Host")))
                    throw new InvalidOperationException("Gateway host must be localhost, 127.0.0.1 or ::1.");
                // One TCP reachability check per Connect action; closed immediately.
                using(var probe=new TcpClient())
                using(var timeout=CancellationTokenSource.CreateLinkedTokenSource(stop.Token))
                {
                    timeout.CancelAfter(TimeSpan.FromSeconds(4));
                    try{await probe.ConnectAsync(c.Get("Connection","Host"),c.Int("Connection","Port"),timeout.Token);}
                    catch(Exception ex){if(!disposed)events.Enqueue(("portFailed",[ex.GetBaseException().Message]));return;}
                }
                if(disposed)return;
                events.Enqueue(("portOpen",[]));
                string dll=Path.GetFullPath(Path.Combine(basePath,c.Get("Connection","SdkPath")));
                if(!File.Exists(dll))throw new FileNotFoundException("Set SDK path to your official IBKR C# API DLL.",dll);
                string directory=Path.GetDirectoryName(dll)!;
                AssemblyLoadContext.Default.Resolving+=(context,name)=>{
                    var dependency=Path.Combine(directory,name.Name+".dll");
                    return File.Exists(dependency)?context.LoadFromAssemblyPath(dependency):null;
                };
                sdk=AssemblyLoadContext.Default.LoadFromAssemblyPath(dll);
                var proxy=DispatchProxy.Create(Type("EWrapper"),typeof(CallbackProxy));
                ((CallbackProxy)proxy).Handler=(name,args)=>{
                    if(name=="managedAccounts")mutationAccount=DraftMutationAccount(Convert.ToString(args.FirstOrDefault())??"",c.Get("Safety","ExpectedPaperAccount"));
                    if(name=="connectionClosed"||name=="error"&&args.Length>=3&&args[1] is int code&&code is 1100 or 1101 or 1102)mutationAccount=null;
                    events.Enqueue((name,args));
                };
                signal=Activator.CreateInstance(Type("EReaderMonitorSignal"))!;
                client=Activator.CreateInstance(Type("EClientSocket"),proxy,(object)signal)!;
                if(disposed)return;
                client.eConnect(c.Get("Connection","Host"),c.Int("Connection","Port"),c.Int("Connection","ClientId"));
                if(disposed){client.eDisconnect();return;}
                if(!client.IsConnected())throw new InvalidOperationException("Gateway connection failed.");
                events.Enqueue(("socketConnected",[]));
                reader=Activator.CreateInstance(Type("EReader"),(object)client,(object)signal)!;
                reader.Start();
                while(!stop.IsCancellationRequested && client.IsConnected()) {
                    signal.waitForSignal();
                    if(!stop.IsCancellationRequested)reader.processMsgs();
                }
                mutationAccount=null;events.Enqueue(("connectionClosed",[]));
            } catch(Exception ex){if(!disposed)events.Enqueue(("localError",[ex.GetBaseException().Message]));}
        });
    }
    Type Type(string name)=>sdk!.GetType("IBApi."+name,true)!;
    object Tags(IEnumerable<KeyValuePair<string,string>>? filters=null)
    {
        var list=(System.Collections.IList)Activator.CreateInstance(typeof(List<>).MakeGenericType(Type("TagValue")))!;
        if(filters!=null)foreach(var p in filters)list.Add(Activator.CreateInstance(Type("TagValue"),p.Key,p.Value));
        return list;
    }
    public void MarkReady(int dataType){Ready=true;client!.reqMarketDataType(dataType);client.reqScannerParameters();}
    public void LookupEtf(int id,string symbol)
    {
        dynamic c=Activator.CreateInstance(Type("Contract"))!;
        c.Symbol=symbol;c.SecType="STK";c.Exchange="SMART";c.Currency="USD";
        client!.reqContractDetails(id,c);
    }
    public void Scan(int id,string group,string code,Ini c)
    {
        dynamic sub=Activator.CreateInstance(Type("ScannerSubscription"))!;
        sub.Instrument=c.Get(group,"Instrument");sub.LocationCode=c.Get(group,"LocationCode");sub.ScanCode=code;
        sub.NumberOfRows=c.ScanRows(group);
        if(c.Num(group,"MinPrice")>0)sub.AbovePrice=c.Num(group,"MinPrice");
        if(c.Num(group,"MaxPrice")>0)sub.BelowPrice=c.Num(group,"MaxPrice");
        if(c.Num(group,"MinTodayVolume")>0)sub.AboveVolume=(int)c.Num(group,"MinTodayVolume");
        var filters=c.ScannerTags(group);
        client!.reqScannerSubscription(id,sub,(dynamic)Tags(),(dynamic)Tags(filters));
    }
    public void CancelScan(int id){if(Ready)client!.cancelScannerSubscription(id);}
    public void CancelHistory(int id){if(Ready)client!.cancelHistoricalData(id);}
    public void TradeTicks(int id,object contract)=>client!.reqTickByTickData(id,(dynamic)contract,"Last",0,false);
    public void CancelTradeTicks(int id){if(Ready)client!.cancelTickByTickData(id);}
    public void CancelQuote(int id){if(Ready)client!.cancelMktData(id);}
    public void ReadAccountSummary(int id)=>client!.reqAccountSummary(id,"All","NetLiquidation");
    public void StopAccountSummary(int id){if(Ready)client!.cancelAccountSummary(id);}
    public void ReadAccountPnl(int id,string account)=>client!.reqPnL(id,account,"");
    public void StopAccountPnl(int id){if(Ready)client!.cancelPnL(id);}
    public void ReadPositions()=>client!.reqPositions();
    public void StopPositions(){if(Ready)client!.cancelPositions();}
    // Optional children retain broker-side overfill protection when both exits exist.
    // Request outside-RTH on every new order. The broker may ignore unsupported flags
    // for market/stops. Limit orders additionally request the SDK-supported 24h session.
    internal static void ConfigureOrderSession(object order,bool limit){
        var type=order.GetType();
        var outside=type.GetProperty("OutsideRth")??throw new InvalidOperationException("IBKR SDK lacks OutsideRth.");
        outside.SetValue(order,true);
        var early=type.GetProperty("IncludeEarly");var overnight=type.GetProperty("IncludeOvernight");
        if(early is {CanWrite:true}&&early.PropertyType==typeof(bool))early.SetValue(order,limit);
        else if(overnight is {CanWrite:true}&&overnight.PropertyType==typeof(bool))overnight.SetValue(order,limit);
    }
    public object[] BuildPaperBracket(int first,string account,ChartOrderDraft draft,bool sl=true,bool tp=true)
    {
        string side=draft.Buy?"BUY":"SELL";
        var result=new List<object>();
        dynamic entry=Activator.CreateInstance(Type("Order"))!;
        entry.OrderId=first;entry.Account=account;entry.Action=side;entry.OrderType=draft.Market?"MKT":"LMT";
        entry.TotalQuantity=(decimal)draft.Quantity;entry.ParentId=0;entry.Transmit=!sl&&!tp;entry.Tif="DAY";ConfigureOrderSession((object)entry,!draft.Market);
        if(!draft.Market)entry.LmtPrice=draft.Entry;entry.OrderRef="ASJR-PAPER-"+first;
        result.Add((object)entry);
        string group="ASJR-EXIT-"+account+"-"+first;
        if(tp)result.Add(BuildPaperExit(first+1,account,draft.Buy,draft.Quantity,first,false,draft.Target,group,!sl));
        if(sl)result.Add(BuildPaperExit(first+2,account,draft.Buy,draft.Quantity,first,true,draft.Stop,group,true));
        return result.ToArray();
    }
    // Overnight/early routing supports DAY limit orders, not GTC. Native stops retain GTC.
    internal static string ExitTimeInForce(bool stop)=>stop?"GTC":"DAY";
    public object BuildPaperExit(int id,string account,bool longPosition,int qty,int parent,bool stop,double price,string group,bool transmit=true)
    {
        if(qty<=0||price<=0||!double.IsFinite(price))throw new ArgumentException("Invalid exit.");
        dynamic order=Activator.CreateInstance(Type("Order"))!;
        order.OrderId=id;order.Account=account;order.Action=longPosition?"SELL":"BUY";order.OrderType=stop?"STP":"LMT";
        order.TotalQuantity=(decimal)qty;order.ParentId=parent;order.Transmit=transmit;order.Tif=ExitTimeInForce(stop);ConfigureOrderSession((object)order,!stop);
        if(stop)order.AuxPrice=price;else order.LmtPrice=price;
        order.OrderRef="ASJR-EXIT-"+(stop?"SL":"TP");
        if(!string.IsNullOrWhiteSpace(group)){order.OcaGroup=group;order.OcaType=2;}
        // Do not request cancellation of the entry when cancelling a protective child.
        order.AutoCancelParent=false;
        return (object)order;
    }
    public object BuildPaperPositionClose(int id,string account,bool buy,int qty,int parent,string kind,double reference){
        if(qty<=0||kind is not ("MKT" or "LMT")||!double.IsFinite(reference)||reference<=0)throw new ArgumentException("Invalid paper close order.");
        dynamic o=Activator.CreateInstance(Type("Order"))!;
        o.OrderId=id;o.Account=account;o.Action=buy?"BUY":"SELL";o.OrderType=kind;o.TotalQuantity=(decimal)qty;
        o.ParentId=0;o.Transmit=true;o.Tif="DAY";ConfigureOrderSession((object)o,kind=="LMT");if(kind=="LMT")o.LmtPrice=reference;o.OrderRef="ASJR-PAPER-CLOSE-"+parent;
        return (object)o;
    }
    public void PlacePaperOrder(int id,object contract,object order){
        if(!Ready||client==null||!client.IsConnected())throw new InvalidOperationException("IBKR API disconnected.");
        string? orderAccount=Convert.ToString(order.GetType().GetProperty("Account")?.GetValue(order));
        if(string.IsNullOrEmpty(orderAccount))throw new InvalidOperationException("Order account is missing.");
        RequireDraftMutation(orderAccount);
        client.placeOrder(id,(dynamic)contract,(dynamic)order);
    }
    // IBKR returns a display TIF "OVERNIGHT + DAY" in openOrder. It accepts DAY
    // plus the existing overnight/early routing flag on outbound placeOrder, not that label.
    internal static void NormalizeModificationTif(object order){
        var tif=order.GetType().GetProperty("Tif");
        if(tif is {CanWrite:true}&&string.Equals(tif.GetValue(order) as string,"OVERNIGHT + DAY",StringComparison.OrdinalIgnoreCase))
            tif.SetValue(order,"DAY");
    }
    public void ModifyPaperPrice(int id,object contract,object source,int leg,double price){
        var clone=typeof(object).GetMethod("MemberwiseClone",BindingFlags.Instance|BindingFlags.NonPublic)!.Invoke(source,null)!;
        NormalizeModificationTif(clone);
        dynamic o=clone;if(leg==2)o.AuxPrice=price;else o.LmtPrice=price;o.Transmit=true;
        PlacePaperOrder(id,contract,clone);
    }
    public void CancelPaperOrder(int id){
        if(!Ready||client==null||!client.IsConnected())throw new InvalidOperationException("IBKR API disconnected.");
        RequireDraftMutation();
        object socket=client;
        var method=socket.GetType().GetMethods().FirstOrDefault(m=>m.Name=="cancelOrder"&&m.GetParameters().Length==2&&m.GetParameters()[0].ParameterType==typeof(int));
        if(method!=null){
            var t=method.GetParameters()[1].ParameterType;
            object arg=t==typeof(string)?"":Activator.CreateInstance(t)!;
            method.Invoke(socket,[id,arg]);return;
        }
        method=socket.GetType().GetMethod("cancelOrder",[typeof(int)])??throw new InvalidOperationException("Unsupported SDK cancellation signature.");
        method.Invoke(socket,[id]);
    }
    public void ReadOrders()=>client!.reqAllOpenOrders();
    public void ReadExecutions(int id){dynamic filter=Activator.CreateInstance(Type("ExecutionFilter"))!;client!.reqExecutions(id,filter);}
    public void Quote(int id,object contract)=>client!.reqMktData(id,(dynamic)contract,"",false,false,(dynamic)Tags());
    public void History(int id,object contract,Ini c,string duration)=>client!.reqHistoricalData(id,(dynamic)contract,"",duration,c.Get("Volume","HistoryBarSize"),"TRADES",1,2,true,(dynamic)Tags());
    public void SnapshotHistory(int id,object contract,string duration,bool daily)
        =>client!.reqHistoricalData(id,(dynamic)contract,"",duration,daily?"1 day":"1 min","TRADES",daily?1:0,2,false,(dynamic)Tags());
    public void HistoricalSnapshot(int id,object contract,string duration,int kind,DateTimeOffset cutoff)
        =>client!.reqHistoricalData(id,(dynamic)contract,Backdate.End(cutoff),duration,kind==0?"1 day":kind==5?"5 mins":"1 min","TRADES",kind==1?0:1,2,false,(dynamic)Tags());
    public void CancelStock(Stock s){if(!Ready)return; if(s.QuoteId>0)client!.cancelMktData(s.QuoteId);if(s.HistoryId>0)client!.cancelHistoricalData(s.HistoryId);}
    public void Dispose()
    {
        disposed=true;Ready=false;stop.Cancel();
        try{client?.eDisconnect();signal?.issueSignal();}catch{}
    }
}
