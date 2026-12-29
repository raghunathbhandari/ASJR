using System.Globalization;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
namespace ASJR.Scanner;

// Daily append-only JSONL research archive. No credentials, automatic deletion,
// or dependency on the live log window. UK date controls the filename.
internal sealed class ScanHistory
{
    readonly object gate=new();
    static readonly TimeZoneInfo London=TimeZoneInfo.FindSystemTimeZoneById("GMT Standard Time");
    static readonly JsonSerializerOptions Json=new(){NumberHandling=JsonNumberHandling.AllowNamedFloatingPointLiterals};
    public string DirectoryPath {get;}
    public ScanHistory(string home){DirectoryPath=Path.Combine(home,"ScanHistory");}
    internal string FilePath(DateTimeOffset timestamp,bool yahoo=false)=>Path.Combine(DirectoryPath,
        TimeZoneInfo.ConvertTime(timestamp,London).ToString("yyyy-MM-dd",CultureInfo.InvariantCulture)+(yahoo?".yahoo.jsonl":".scans.jsonl"));
    public void Write(string kind,object data,DateTimeOffset timestamp,bool yahoo=false,bool backdate=false)
    {
        var line=JsonSerializer.Serialize(new {SchemaVersion=1,Kind=kind,TimestampUtc=timestamp.ToUniversalTime(),TimestampUK=TimeZoneInfo.ConvertTime(timestamp,London),Data=data},Json);
        lock(gate){
            Directory.CreateDirectory(DirectoryPath);
            using var stream=new FileStream(backdate?Path.Combine(DirectoryPath,TimeZoneInfo.ConvertTime(timestamp,London).ToString("yyyy-MM-dd",CultureInfo.InvariantCulture)+".backdate.jsonl"):FilePath(timestamp,yahoo),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.Read);
            // Isolate a partial tail if a previous process terminated during a write.
            bool needsNewline=false;
            if(stream.Length>0){stream.Seek(-1,SeekOrigin.End);needsNewline=stream.ReadByte()!=10;}
            stream.Seek(0,SeekOrigin.End);
            var bytes=Encoding.UTF8.GetBytes((needsNewline?"\n":"")+line+"\n");
            stream.Write(bytes,0,bytes.Length);stream.Flush(true);
        }
    }
}
