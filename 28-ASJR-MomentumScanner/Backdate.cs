using System.Globalization;
namespace ASJR.Scanner;
internal static class Backdate
{
    public static bool Enabled(Ini c)=>c.Bool("V2","BackdateEnabled",false);
    public static DateTimeOffset Cutoff(Ini c)=>Cutoff(DateTime.ParseExact(c.Get("V2","Backdate"),"yyyy-MM-dd",CultureInfo.InvariantCulture));
    public static DateTimeOffset Cutoff(DateTime date)
    {
        date=date.Date;
        var now=DateTimeOffset.UtcNow;var today=MarketMath.ET(now).Date;
        if(date>today)throw new ArgumentException("Choose a US calendar date, not a future date.");
        // Full selected ET date, never future data. RTH strategies apply their
        // own open/close bounds independently of this data cutoff.
        var cutoff=MarketMath.DayStart(date.AddDays(1)).AddTicks(-1);
        return cutoff>now?now:cutoff;
    }
    public static DateTimeOffset Now(Ini c)=>Enabled(c)?Cutoff(c):DateTimeOffset.UtcNow;
    public static string Day(Ini c)=>MarketMath.ET(Now(c)).ToString("yyyy-MM-dd",CultureInfo.InvariantCulture);
    public static string End(DateTimeOffset cutoff)
    {
        var local=MarketMath.ET(cutoff);
        // IBKR endDateTime is whole seconds; request through next midnight
        // for full dates, then filter/deduplicate using the exact local cutoff.
        if(local.TimeOfDay==TimeSpan.FromDays(1)-TimeSpan.FromTicks(1))cutoff=cutoff.AddTicks(1);
        return cutoff.UtcDateTime.ToString("yyyyMMdd-HH:mm:ss",CultureInfo.InvariantCulture);
    }
}

