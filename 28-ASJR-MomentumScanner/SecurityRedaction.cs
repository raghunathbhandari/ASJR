using System.Text.RegularExpressions;
namespace ASJR.Scanner;

// Only applied at logging/export boundaries. Never use redacted values for
// broker identity, order routing, internal journals or account reconciliation.
internal static class SecurityRedaction
{
    static readonly Regex AccountPattern=new(@"(?<![A-Za-z0-9])(?:DU|U)[0-9]+(?![A-Za-z0-9])",
        RegexOptions.CultureInvariant);
    public static string Accounts(string text)=>AccountPattern.Replace(text,m=>m.Value.StartsWith("DU",StringComparison.Ordinal)?"DU[REDACTED]":"U[REDACTED]");
}
