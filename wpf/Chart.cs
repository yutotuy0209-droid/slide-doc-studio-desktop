using System.IO;
using System.Xml.Linq;
using System.Globalization;
record Series(string Title,string[] Labels,double[] Values);
partial class Package {
    string Links(int page)=>"ppt/slides/_rels/"+Path.GetFileName(Names[page])+".rels";
    Series? ReadChart(int page,string? id){
        if(id==null)return null;
        var link=Get(Links(page)).Elements().FirstOrDefault(n=>(string?)n.Attribute("Id")==id);
        if(link==null||(string?)link.Attribute("TargetMode")=="External")return null;
        var name=Resolve(Names[page],(string)link.Attribute("Target")!);
        if(!name.StartsWith("ppt/charts/enepo"))return null;
        var ser=Get(name).Descendants(C+"ser").First();
        string[] Points(string key)=>ser.Element(C+key)!.Descendants(C+"v").Select(v=>v.Value).ToArray();
        return new(ser.Element(C+"tx")!.Value,Points("cat"),Points("val").Select(x=>double.Parse(x,CultureInfo.InvariantCulture)).ToArray());
    }
    public void AddChart(int page,XElement doc,string input,string title,Item? existing=null){
        var lines=input.Trim().Split('\n',StringSplitOptions.RemoveEmptyEntries);
        if(lines.Length is <2 or >5000||string.IsNullOrWhiteSpace(title))throw new IOException("系列名と2～5000行のデータを入力してください");
        var labels=new List<string>();var values=new List<string>();
        foreach(var row in lines){
            var fields=row.Trim().Split(['\t',',']);
            if(fields.Length!=2||fields[0].Trim()==""||!double.TryParse(fields[1],NumberStyles.Float,CultureInfo.InvariantCulture,out var y)||!double.IsFinite(y))
                throw new IOException("各行は項目名と数値の2列です．見出し行を除いてください");
            labels.Add(fields[0].Trim());values.Add(y.ToString("R",CultureInfo.InvariantCulture));
        }
        string key=existing==null?"enepo"+Guid.NewGuid().ToString("N"):
            (string)existing.Shape.Descendants(C+"chart").Single().Attribute(R+"id")!;
        string chart="ppt/charts/"+key+".xml";
        if(existing!=null&&(existing.Graph==null||!System.Text.RegularExpressions.Regex.IsMatch(key,"^enepo[0-9a-f]{32}$")))
            throw new IOException("エネポで作成したグラフを選択してください");
        XElement V(string tag,object val)=>new(C+tag,new XAttribute("val",val));
        XElement Points(string type,List<string> data)=>new(C+type,type=="numLit"?new XElement(C+"formatCode","General"):null,
            V("ptCount",data.Count),data.Select((s,i)=>new XElement(C+"pt",new XAttribute("idx",i),new XElement(C+"v",s))));
        var ser=new XElement(C+"ser",V("idx",0),V("order",0),new XElement(C+"tx",new XElement(C+"v",title)),
            new XElement(C+"marker",V("symbol",lines.Length<30?"circle":"none")),
            new XElement(C+"cat",Points("strLit",labels)),new XElement(C+"val",Points("numLit",values)),V("smooth",0));
        XElement Axis(bool cat)=>new(C+(cat?"catAx":"valAx"),V("axId",cat?1:2),
            new XElement(C+"scaling",V("orientation","minMax")),V("delete",0),V("axPos",cat?"b":"l"),
            cat?null:new XElement(C+"majorGridlines"),V("tickLblPos","nextTo"),V("crossAx",cat?2:1),V("crosses","autoZero"));
        var plot=new XElement(C+"plotArea",new XElement(C+"layout"),
            new XElement(C+"lineChart",V("grouping","standard"),ser,V("axId",1),V("axId",2)),Axis(true),Axis(false));
        Write(chart,new XElement(C+"chartSpace",new XAttribute(XNamespace.Xmlns+"c",C.NamespaceName),
            new XElement(C+"chart",V("autoTitleDeleted",1),plot,new XElement(C+"legend",V("legendPos","b")),V("plotVisOnly",1))));
        if(existing!=null){
            existing.Shape.Descendants(P+"cNvPr").Single().SetAttributeValue("name",title);
            return;
        }
        var types=Get("[Content_Types].xml");
        types.Add(new XElement(types.Name.Namespace+"Override",new XAttribute("PartName","/"+chart),
            new XAttribute("ContentType","application/vnd.openxmlformats-officedocument.drawingml.chart+xml")));
        Write("[Content_Types].xml",types);
        string path=Links(page);
        var links=files.ContainsKey(path)||Changes.ContainsKey(path)?Get(path):new XElement(Rel+"Relationships");
        links.Add(new XElement(Rel+"Relationship",new XAttribute("Id",key),new XAttribute("Type",R.NamespaceName+"/chart"),
            new XAttribute("Target","../charts/"+key+".xml")));
        Write(path,links);
        var tree=doc.Element(P+"cSld")!.Element(P+"spTree")!;
        long sid=tree.Descendants(P+"cNvPr").Max(n=>(long?)n.Attribute("id"))??1;
        XElement Coords(string tag,string prefix,double w,double h)=>new(A+tag,new XAttribute(prefix+"x",(long)(W*w*12700)),new XAttribute(prefix+"y",(long)(H*h*12700)));
        var frame=new XElement(P+"graphicFrame",
            new XElement(P+"nvGraphicFramePr",new XElement(P+"cNvPr",new XAttribute("id",sid+1),new XAttribute("name",title)),
                new XElement(P+"cNvGraphicFramePr"),new XElement(P+"nvPr")),
            new XElement(P+"xfrm",Coords("off","",.2,.2),Coords("ext","c",.6,.6)),
            new XElement(A+"graphic",new XElement(A+"graphicData",new XAttribute("uri",C.NamespaceName),
                new XElement(C+"chart",new XAttribute(XNamespace.Xmlns+"c",C.NamespaceName),new XAttribute(R+"id",key)))));
        if(tree.Element(P+"extLst") is XElement end)end.AddBeforeSelf(frame);else tree.Add(frame);
    }
}
