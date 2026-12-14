using System.IO;
using System.Text.Json;
using System.Xml.Linq;
record SpanStyle(string Text,double Size,bool Bold,string? Ink,string Face);
record Para(SpanStyle[] Spans,string Align,double Before,double After);
record Item(string Kind,double[] Box,string Text,string? Fill,string? Ink,bool Bold,double Size,string[] Runs){
    public Para[] Lines=[];
    public double[] Pad=[2,0,2,0];
    public string Anchor="ctr";
    public string? Stroke;
    public XElement Shape=null!;
    public XElement[] Nodes=[];
    public Series? Graph;
}
record Slide(Item[] Items,string Bg);
record Deck(int Rev,Slide[] Pages,double W,double H);
record Change(int Rev,int Index,Slide Page,bool Undo,bool Redo);
sealed class Bridge : IDisposable {
    Package file=null!;
    int rev;
    readonly Stack<(int page,Dictionary<string,byte[]> parts)> back=new(),forward=new();
    public void Dispose(){}
    public Task<T> Call<T>(object command)=>Task.Run(()=>(T)Execute(JsonSerializer.SerializeToElement(command)));
    object Execute(JsonElement cmd){
        string S(string k)=>cmd.GetProperty(k).GetString()!;
        int I(string k)=>cmd.GetProperty(k).GetInt32();
        string op=S("op");
        if(op=="ref")return Package.Reference(S("path"));
        if(op=="open"){
            var next=new Package(S("path"));
            var pages=next.Names.Select((_,i)=>next.ReadPage(i)).ToArray();
            file=next;back.Clear();forward.Clear();
            return new Deck(++rev,pages,file.W,file.H);
        }
        if(I("rev")!=rev)throw new IOException("再度開いてください");
        if(op=="save"){file.Save(S("path"));return true;}
        int page;
        Slide result;
        if(op is "undo" or "redo"){
            var (src,dst)=op=="undo"?(back,forward):(forward,back);
            var action=src.Pop();page=action.page;
            dst.Push((page,file.Changes));file.Changes=action.parts;
            result=file.ReadPage(page);
        }else{
            page=I("page");
            if(file.Signed)throw new IOException("署名付きファイルは閲覧専用です");
            var before=file.Changes;file.Changes=new(before);
            try{
                var slide=file.ReadPage(page);
                var root=file.Current;
                if(op=="chart")file.AddChart(page,root,S("data"),S("title"),cmd.TryGetProperty("index",out var idx)&&idx.GetInt32()>=0?slide.Items[idx.GetInt32()]:null);
                else{
                    var it=slide.Items[I("index")];
                    if(op=="edit"){
                        string[] values=cmd.GetProperty("values").Deserialize<string[]>()!;
                        if(values.Length!=it.Nodes.Length||values.Length==0)throw new IOException("編集対象外です");
                        for(int k=0;k<values.Length;k++)
                            if(it.Nodes[k].Value!=values[k])it.Nodes[k].Value=values[k];
                    }else if(op=="layout")file.Layout(it,cmd.GetProperty("rect").Deserialize<double[]>()!,I("indent"));
                    else throw new IOException("不明な操作");
                }
                file.Write(file.Names[page],root);
                result=file.ReadPage(page);
                if(back.Count>=50){
                    var keep=back.Take(49).Reverse().ToArray();back.Clear();
                    foreach(var e in keep)back.Push(e);
                }
                back.Push((page,before));forward.Clear();
            }catch{file.Changes=before;throw;}
        }
        return new Change(++rev,page,result,back.Count>0,forward.Count>0);
    }
}
