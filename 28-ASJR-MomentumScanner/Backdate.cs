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
        if(date>today||date.DayOfWeek is DayOfWeek.Saturday or DayOfWeek.Sunday)throw new ArgumentException("Choose a US trading weekday, not a future date.");
        // Standard NYSE scheduled early closes; other exceptional closures are not fabricated.
        var thanksgiving=new DateTime(date.Year,11,1);
        while(thanksgiving.DayOfWeek!=DayOfWeek.Thursday)thanksgiving=thanksgiving.AddDays(1);
        thanksgiving=thanksgiving.AddDays(21);
        bool early=date==thanksgiving.AddDays(1)||(date.Month==12&&date.Day==24)||(date.Month==7&&date.Day==3);
        var local=DateTime.SpecifyKind(date.AddHours(early?13:16),DateTimeKind.Unspecified);
        var cutoff=new DateTimeOffset(local,TimeZoneInfo.FindSystemTimeZoneById("Eastern Standard Time").GetUtcOffset(local));
        return cutoff>now?now:cutoff;
    }
    public static DateTimeOffset Now(Ini c)=>Enabled(c)?Cutoff(c):DateTimeOffset.UtcNow;
    public static string Day(Ini c)=>MarketMath.ET(Now(c)).ToString("yyyy-MM-dd",CultureInfo.InvariantCulture);
    public static string End(DateTimeOffset cutoff)=>cutoff.UtcDateTime.ToString("yyyyMMdd-HH:mm:ss",CultureInfo.InvariantCulture);
}
