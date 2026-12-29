using System.Globalization;
namespace ASJR.Scanner;

internal sealed partial class ScannerManager
{
    // These observations come from this connection's execDetails callbacks only, never from the local journal.
    sealed record BrokerFillObservation(string Id,int Revision,DateTime? Time,double SignedQuantity,double Price);
    readonly Dictionary<(string Account,int ConId,string Family),BrokerFillObservation> observedGrossExecutions=new();
    static (string Family,int Revision) ExecutionFamily(string id){
        int dot=id.LastIndexOf('.');
        return dot>0&&int.TryParse(id[(dot+1)..],out int revision)?(id[..dot],revision):(id,0);
    }
    void ObserveGrossExecution(WorkspaceExecution row){
        if(row.Side is not ("BOT" or "SLD")||row.Quantity<=0||row.Price<=0||!double.IsFinite(row.Quantity)||!double.IsFinite(row.Price))return;
        var family=ExecutionFamily(row.ExecId);
        var key=(row.Account,row.ConId,family.Family);
        if(observedGrossExecutions.TryGetValue(key,out var old)){
            if(old.Revision>=family.Revision)return;
            // An exchange correction invalidates any running ledger derived from the original execution.
            grossBasis.Remove((row.Account,row.ConId));grossVerified.Remove((row.Account,row.ConId));
        }
        var parts=row.BrokerTime.Split(' ',StringSplitOptions.RemoveEmptyEntries);
        DateTime? time=parts.Length>=2&&DateTime.TryParseExact(parts[0]+" "+parts[1],"yyyyMMdd HH:mm:ss",CultureInfo.InvariantCulture,DateTimeStyles.None,out var parsed)?parsed:null;
        observedGrossExecutions[key]=new(row.ExecId,family.Revision,time,row.Side=="BOT"?row.Quantity:-row.Quantity,row.Price);
    }
    internal static double? CorroboratedGrossBasis(double signedPosition,double brokerCost,IEnumerable<(DateTime? Time,double SignedQty,double Price,double? Fee)> executions){
        if(signedPosition==0||!double.IsFinite(signedPosition)||brokerCost<=0||!double.IsFinite(brokerCost))return null;
        var fills=executions.ToArray();
        if(fills.Any(f=>!f.Time.HasValue))return null;
        double remaining=Math.Abs(signedPosition),value=0,fees=0;
        // A complete same-direction suffix is required; never infer an older lot or a partial exit.
        // Executions sharing a timestamp have no reliable cross-order sequencing, so take a whole group or none.
        foreach(var group in fills.GroupBy(f=>f.Time!.Value).OrderByDescending(g=>g.Key)){
            if(group.Any(f=>!double.IsFinite(f.SignedQty)||Math.Sign(f.SignedQty)!=Math.Sign(signedPosition)||!double.IsFinite(f.Price)||f.Price<=0||!f.Fee.HasValue||!double.IsFinite(f.Fee.Value)))return null;
            double total=group.Sum(f=>Math.Abs(f.SignedQty));
            if(total<=0||total>remaining+.000001)return null;
            value+=group.Sum(f=>Math.Abs(f.SignedQty)*f.Price);
            fees+=group.Sum(f=>f.Fee!.Value);remaining-=total;
            if(Math.Abs(remaining)<.000001){
                double average=value/Math.Abs(signedPosition);
                double adjusted=average+fees/signedPosition;
                // Broker cost must independently corroborate the executions plus their actual reported fees.
                return Math.Abs(adjusted-brokerCost)<=.005001?average:null;
            }
        }
        return null;
    }
    double? ReconcileBrokerExecutionBasis(string account,int conId,double quantity){
        if(!chartBrokerPositions.TryGetValue((account,conId),out var position)||position.Quantity!=quantity||position.Currency!="USD")return null;
        var fills=observedGrossExecutions.Where(x=>x.Key.Account==account&&x.Key.ConId==conId).Select(x=>{
            var f=x.Value;
            double? fee=pendingCommissions.TryGetValue(f.Id,out var commission)&&commission.Currency==position.Currency?commission.Fee:null;
            return (f.Time,f.SignedQuantity,f.Price,fee);
        });
        double? price=CorroboratedGrossBasis(quantity,position.Average,fills);
        if(price is >0){
            grossBasis[(account,conId)]=new(quantity,price.Value);grossVerified.Add((account,conId));
        }
        return price;
    }
}
