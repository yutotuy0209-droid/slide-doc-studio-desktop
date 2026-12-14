using System.IO;
using System.Xml.Linq;
using System.Text.RegularExpressions;
partial class Package {
    static double Pt(XElement? n,string key,double fallback=0)=>((double?)n?.Attribute(key)??fallback*12700)/12700;
    static string? ColorOf(XElement? n){
        var s=(string?)n?.Element(A+"solidFill")?.Element(A+"srgbClr")?.Attribute("val");
        return s!=null&&Regex.IsMatch(s,"^[A-Fa-f0-9]{6}$")?"#"+s:null;
    }
    static XElement? Transform(XElement s)=>s.Element(P+"xfrm")??s.Element(P+"spPr")?.Element(A+"xfrm");
    static double[] Rect(XElement x){
        var o=x.Element(A+"off");var e=x.Element(A+"ext");
        return [Pt(o,"x"),Pt(o,"y"),Pt(e,"cx"),Pt(e,"cy")];
    }
    static Item Make(XElement s,XElement n,double[] rect,string kind){
        bool cell=kind=="cell";
        var props=n.Element(cell?A+"tcPr":P+"spPr");
        var body=n.Element(cell?A+"txBody":P+"txBody");
        var pad=cell?props:body?.Element(A+"bodyPr");
        var nodes=new List<XElement>();
        var paras=new List<Para>();
        foreach(var p in body?.Elements(A+"p")??[]){
            var pp=p.Element(A+"pPr");
            var spans=new List<SpanStyle>();
            foreach(var r in p.Elements()){
                if(r.Name==A+"br"){spans.Add(new("\n",16,false,null,"Yu Gothic"));continue;}
                var t=r.Element(A+"t");
                if(t==null)continue;
                if(r.Name==A+"r")nodes.Add(t);
                var style=r.Element(A+"rPr");
                spans.Add(new(t.Value,((double?)style?.Attribute("sz")??(cell?1300:1800))/100,
                    (string?)style?.Attribute("b") is "1" or "true",ColorOf(style),
                    (string?)style?.Element(A+"ea")?.Attribute("typeface")??"Yu Gothic"));
            }
            double Space(string k)=>((double?)pp?.Element(A+k)?.Element(A+"spcPts")?.Attribute("val")??0)/100;
            if(spans.Count>0)paras.Add(new(spans.ToArray(),(string?)pp?.Attribute("algn")??"l",Space("spcBef"),Space("spcAft")));
        }
        var text=string.Join("\n",paras.Select(p=>string.Concat(p.Spans.Select(s=>s.Text)))).TrimEnd('\n');
        if(kind=="image")text="写真";
        if(body?.Descendants(M+"oMath").Any()==true){
            text=string.Concat(body.Descendants(M+"t").Select(t=>t.Value));nodes.Clear();
        }
        if(cell&&n.Attributes().Any(a=>a.Name.LocalName is "gridSpan" or "hMerge" or "rowSpan" or "vMerge")) nodes.Clear();
        string[] attrs=cell?["marL","marT","marR","marB"]:["lIns","tIns","rIns","bIns"];
        return new(kind,rect,text,ColorOf(props),null,false,16,nodes.Select(t=>t.Value).ToArray()){
            Lines=paras.ToArray(),Nodes=nodes.ToArray(),Shape=s,Stroke=ColorOf(props?.Element(A+"ln")),
            Anchor=(string?)pad?.Attribute("anchor")??"t",
            Pad=attrs.Select((k,i)=>Pt(pad,k,i%2==0?7.2:3.6)).ToArray()
        };
    }
    public Slide ReadPage(int i){
        var doc=Get(Names[i]);Current=doc;
        var common=doc.Element(P+"cSld")!;
        var list=new List<Item>();
        foreach(var s in common.Element(P+"spTree")!.Elements()){
            var xf=Transform(s);if(xf==null)continue;
            var b=Rect(xf);
            var table=s.Descendants(A+"tbl").FirstOrDefault();
            if(table==null){
                var it=Make(s,s,b,s.Name==P+"pic"?"image":"text");
                var chart=s.Descendants(C+"chart").FirstOrDefault();
                if(chart!=null)it.Graph=ReadChart(i,(string?)chart.Attribute(R+"id"));
                list.Add(it);continue;
            }
            var widths=table.Element(A+"tblGrid")!.Elements(A+"gridCol").Select(c=>Pt(c,"w")).ToArray();
            var rows=table.Elements(A+"tr").ToArray();
            double sw=widths.Sum(),sh=rows.Sum(r=>Pt(r,"h")),y=b[1];
            if(sw<=0||sh<=0)continue;
            foreach(var row in rows){
                double x=b[0],h=Pt(row,"h")*b[3]/sh;
                foreach(var (col,cw) in row.Elements(A+"tc").Zip(widths)){
                    double w=cw*b[2]/sw;
                    list.Add(Make(s,col,[x,y,w,h],"cell"));x+=w;
                }
                y+=h;
            }
        }
        return new(list.ToArray(),ColorOf(common.Element(P+"bg")?.Element(P+"bgPr"))??"#FFFFFF");
    }
    public void Layout(Item it,double[] rect,int indent){
        var xf=Transform(it.Shape)!;
        if(rect.Length!=4||rect.Any(n=>!double.IsFinite(n))||rect.Min()<0||rect[2]<1||rect[3]<1||
            rect[0]+rect[2]>W+.01||rect[1]+rect[3]>H+.01)throw new IOException("スライドに収まる位置と寸法を指定してください");
        if(it.Kind=="cell")throw new IOException("表はセル編集のみ対応しています");
        var old=Rect(xf);
        var pad=it.Shape.Element(P+"txBody")?.Element(A+"bodyPr");
        if(pad!=null&&indent>=0){
            if(indent>=rect[2])throw new IOException("左余白が大きすぎます");
            pad.SetAttributeValue("lIns",indent*12700);
        }
        static void Set(XElement t,double[] r){
            for(int j=0;j<4;j++)t.Element(A+(j<2?"off":"ext"))!.SetAttributeValue(new[]{"x","y","cx","cy"}[j],(long)Math.Round(r[j]*12700));
        }
        var next=it.Shape.ElementsAfterSelf().FirstOrDefault();
        if(next!=null&&Transform(next) is XElement line){
            var bar=Rect(line);
            if(bar[2]<old[2]*.1&&bar[2]<15&&Math.Abs(bar[0]-old[0])<.1&&Math.Abs(bar[1]-old[1])<.1&&Math.Abs(bar[3]-old[3])<.1)
                Set(line,[rect[0],rect[1],bar[2],rect[3]]);
        }
        Set(xf,rect);
    }
}
