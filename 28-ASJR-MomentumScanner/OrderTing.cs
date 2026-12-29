using System.Media;
using System.Text;

namespace ASJR.Scanner;

// Original ASJR confirmation cue. No Windows common notification sounds.
// Synthesis and playback are off the broker/UI thread. Windows mixer/device volume still applies.
internal static class OrderTing
{
    static readonly object gate=new();
    static readonly Lazy<byte[]> cue=new(BuildWave);
    const int MaxQueued=8;
    static int queued;
    static bool worker;

    internal static void Play()
    {
        lock(gate){
            if(queued<MaxQueued)queued++;
            if(worker)return;
            worker=true;
        }
        try{_=Task.Run(Drain);}
        catch(Exception ex){System.Diagnostics.Debug.WriteLine("ASJR ting scheduling: "+ex.GetBaseException().Message);lock(gate){queued=0;worker=false;}}
    }

    static void Drain()
    {
        try{
            using var stream=new MemoryStream(cue.Value,false);
            using var player=new SoundPlayer(stream);
            player.Load();
            while(true){
                lock(gate){
                    if(queued==0){worker=false;return;}
                    queued--;
                }
                player.PlaySync();
            }
        }catch(Exception ex){
            // Audio failure must never change an order's state or block its acknowledgement.
            System.Diagnostics.Debug.WriteLine("ASJR ting playback: "+ex.GetBaseException().Message);
            lock(gate){queued=0;worker=false;}
        }
    }

    internal const int SampleRate=32000;
    internal const int SampleCount=18560; // 580 ms
    internal static byte[] BuildWave()
    {
        var samples=new double[SampleCount];
        double peak=0;
        for(int i=0;i<samples.Length;i++){
            double t=(double)i/SampleRate;
            // A struck bell has inharmonic partials rather than a flat system beep.
            double attack=Math.Min(1,t/.006);
            double end=Math.Min(1,(samples.Length-1-i)/(SampleRate*.045));
            double signal= .90*Math.Exp(-t*6.1)*Math.Sin(2*Math.PI*1260*t)
                         + .46*Math.Exp(-t*10)*Math.Sin(2*Math.PI*1730*t)
                         + .30*Math.Exp(-t*15)*Math.Sin(2*Math.PI*2510*t)
                         + .12*Math.Exp(-t*42)*Math.Sin(2*Math.PI*3710*t);
            samples[i]=signal*attack*end;
            peak=Math.Max(peak,Math.Abs(samples[i]));
        }
        using var stream=new MemoryStream();
        using var writer=new BinaryWriter(stream,Encoding.ASCII,true);
        int bytes=SampleCount*2;
        writer.Write(Encoding.ASCII.GetBytes("RIFF"));writer.Write(36+bytes);
        writer.Write(Encoding.ASCII.GetBytes("WAVEfmt "));writer.Write(16);
        writer.Write((short)1);writer.Write((short)1);writer.Write(SampleRate);
        writer.Write(SampleRate*2);writer.Write((short)2);writer.Write((short)16);
        writer.Write(Encoding.ASCII.GetBytes("data"));writer.Write(bytes);
        foreach(double sample in samples)writer.Write((short)Math.Round(sample/peak*short.MaxValue*.92));
        writer.Flush();
        return stream.ToArray();
    }
}
