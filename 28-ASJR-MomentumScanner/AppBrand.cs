using System.Drawing;
using System.Windows.Forms;

namespace ASJR.Scanner;

// One application-owned icon shared by the top-level ASJR windows.
internal static class AppBrand
{
    static readonly Icon WindowIcon=LoadIcon();
    static Icon LoadIcon()
    {
        using var stream=typeof(AppBrand).Assembly.GetManifestResourceStream("ASJR.Scanner.ASJR.ico")
            ?? throw new InvalidOperationException("ASJR icon resource missing.");
        using var icon=new Icon(stream);
        return (Icon)icon.Clone();
    }
    public static void Apply(Form form)
    {
        form.Icon=WindowIcon;
        form.ShowIcon=true;
    }
}
