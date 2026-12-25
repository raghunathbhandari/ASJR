namespace ASJR.Scanner;

internal sealed record SortKey(string Column,bool Descending);

// Exactly three independent priorities; unknown data always follows known data,
// including for ascending sorts. Sort on raw numeric values, not display strings.
internal static class BoardSort
{
    public static string Format(IEnumerable<SortKey> keys)=>string.Join(",",keys.Select(k=>k.Column+":"+(k.Descending?"desc":"asc")));
    public static SortKey[] Parse(string text,SortKey[] defaults,IEnumerable<string> allowed)
    {
        var names=new HashSet<string>(allowed,StringComparer.Ordinal);
        var keys=new List<SortKey>();
        foreach(var token in text.Split(',',StringSplitOptions.TrimEntries|StringSplitOptions.RemoveEmptyEntries)){
            var pair=token.Split(':',StringSplitOptions.TrimEntries);
            if(pair.Length!=2||!names.Contains(pair[0])||pair[1] is not ("asc" or "desc")||keys.Any(k=>k.Column==pair[0]))
                return (SortKey[])defaults.Clone();
            keys.Add(new(pair[0],pair[1]=="desc"));
        }
        return keys.Count==3?keys.ToArray():(SortKey[])defaults.Clone();
    }
    public static SortKey[] Reverse(SortKey[] keys,int priority)
    {
        var result=(SortKey[])keys.Clone();
        result[priority]=result[priority] with {Descending=!result[priority].Descending};
        return result;
    }
    public static SortKey[] Assign(SortKey[] keys,SortKey key,int priority)
    {
        var result=(SortKey[])keys.Clone();
        int existing=Array.FindIndex(result,k=>k.Column==key.Column);
        if(existing>=0){
            (result[priority],result[existing])=(result[existing],result[priority]);
        }else result[priority]=key;
        return result;
    }
    public static SortKey[] Promote(SortKey[] keys,SortKey key)
    {
        var existing=keys.FirstOrDefault(k=>k.Column==key.Column);
        return new[]{existing??key}.Concat(keys.Where(k=>k.Column!=key.Column)).Take(3).ToArray();
    }
    static bool Missing(IComparable? value)=>value==null||(value is double d&&!double.IsFinite(d))||(value is string s&&string.IsNullOrWhiteSpace(s));
    internal static int Compare(IComparable? a,IComparable? b,bool descending)
    {
        bool ma=Missing(a),mb=Missing(b);
        if(ma||mb)return ma==mb?0:ma?1:-1;
        int cmp=a is string sa&&b is string sb?StringComparer.OrdinalIgnoreCase.Compare(sa,sb):a!.CompareTo(b);
        return descending?-Math.Sign(cmp):Math.Sign(cmp);
    }
    public static IEnumerable<T> Apply<T>(IEnumerable<T> rows,IReadOnlyList<SortKey> keys,Func<T,string,IComparable?> value)
    {
        return rows.OrderBy(x=>x,Comparer<T>.Create((a,b)=>{
            foreach(var key in keys){
                int cmp=Compare(value(a,key.Column),value(b,key.Column),key.Descending);
                if(cmp!=0)return cmp;
            }
            return 0; // LINQ OrderBy is stable; exact ties retain scanner order.
        }));
    }
}
