using System.IO;
using System.IO.Compression;
using System.Xml;
using System.Xml.Linq;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text;

partial class Package {
    static readonly XNamespace P="http://schemas.openxmlformats.org/presentationml/2006/main",
      A="http://schemas.openxmlformats.org/drawingml/2006/main",
      R="http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      Rel="http://schemas.openxmlformats.org/package/2006/relationships",
      C="http://schemas.openxmlformats.org/drawingml/2006/chart",
      M="http://schemas.openxmlformats.org/officeDocument/2006/math";
    const long Limit=512L<<20;
    byte[] original;
    Dictionary<string,byte[]> files;
    public Dictionary<string,byte[]> Changes=new();
    public string[] Names;
    public double W,H;
    public bool Signed;
    public XElement Current=null!;
    static Dictionary<string,byte[]> Unzip(byte[] bytes){
        using var z=new ZipArchive(new MemoryStream(bytes));
        if(z.Entries.Count>15000||z.Entries.Sum(e=>e.Length)>Limit)throw new IOException("容量上限を超えています");
        return z.Entries.ToDictionary(e=>e.FullName,e=>{
            using var src=e.Open();using var data=new MemoryStream();src.CopyTo(data);return data.ToArray();
        });
    }
    static byte[] Zip(Dictionary<string,byte[]> parts){
        using var ms=new MemoryStream();
        using(var z=new ZipArchive(ms,ZipArchiveMode.Create))
            foreach(var (name,bytes) in parts){
                using var s=z.CreateEntry(name,name=="original.pptx"?CompressionLevel.NoCompression:CompressionLevel.Fastest).Open();
                s.Write(bytes);
            }
        return ms.ToArray();
    }
    static XElement Parse(byte[] raw){
        using var r=XmlReader.Create(new MemoryStream(raw),new XmlReaderSettings{DtdProcessing=DtdProcessing.Prohibit,MaxCharactersInDocument=33554432,XmlResolver=null});
        return XElement.Load(r,LoadOptions.PreserveWhitespace);
    }
    XElement Get(string name)=>Parse(Changes.TryGetValue(name,out var bytes)?bytes:files[name]);
    public void Write(string name,XElement root)=>Changes[name]=Encoding.UTF8.GetBytes(root.ToString(SaveOptions.DisableFormatting));
    static string Resolve(string source,string target){
        var u=new Uri(new Uri("https://local.invalid/"+source),target);
        if(u.Host!="local.invalid")throw new IOException("外部参照は開けません");
        return Uri.UnescapeDataString(u.AbsolutePath.TrimStart('/'));
    }
    public Package(string path){
        if(new FileInfo(path).Length>Limit)throw new IOException("512 MiBを超えています");
        original=File.ReadAllBytes(path);
        files=Unzip(original);
        JsonDocument? manifest=null;
        var outer=files;
        if(outer.TryGetValue("enepo-manifest.json",out var meta)){
            manifest=JsonDocument.Parse(meta);original=outer["original.pptx"];
            if(manifest.RootElement.GetProperty("version").GetInt32()!=1||
                Convert.ToHexStringLower(SHA256.HashData(original))!=manifest.RootElement.GetProperty("sha256").GetString())
                throw new IOException("NPTXの元データが一致しません");
            files=Unzip(original);
        }
        Signed=files.Keys.Any(n=>n.StartsWith("_xmlsignatures/",StringComparison.OrdinalIgnoreCase));
        var doc=Get("ppt/presentation.xml");
        var size=doc.Element(P+"sldSz")!;
        W=Pt(size,"cx");H=Pt(size,"cy");
        var map=Get("ppt/_rels/presentation.xml.rels").Elements(Rel+"Relationship")
           .Where(n=>(string?)n.Attribute("Type")==R.NamespaceName+"/slide"&&(string?)n.Attribute("TargetMode")!="External")
           .ToDictionary(n=>(string)n.Attribute("Id")!,n=>Resolve("ppt/presentation.xml",(string)n.Attribute("Target")!));
        Names=doc.Element(P+"sldIdLst")!.Elements(P+"sldId").Select(n=>map[(string)n.Attribute(R+"id")!]).ToArray();
        if(Names.Length==0||W<=0||H<=0)throw new IOException("スライド寸法または枚数が不正です");
        if(manifest!=null){
            foreach(var n in manifest.RootElement.GetProperty("changed").EnumerateArray()){
                var key=n.GetString()!;
                if(!Names.Contains(key)||Signed)throw new IOException("変更部品が不正です");
                Changes.Add(key,outer["changed/"+key]);
            }
            manifest.Dispose();
        }
    }
    public void Save(string path){
        var all=new Dictionary<string,byte[]>(files);
        foreach(var (key,value) in Changes)all[key]=value;
        byte[] bytes=Changes.Count==0?original:Zip(all);
        if(path.EndsWith(".nptx",StringComparison.OrdinalIgnoreCase)){
            bool rebase=Changes.Keys.Any(k=>!Names.Contains(k));
            var source=rebase?bytes:original;
            string[] changed=rebase?[]:Changes.Keys.ToArray();
            var meta=new{version=1,sha256=Convert.ToHexStringLower(SHA256.HashData(source)),changed};
            var bundle=new Dictionary<string,byte[]>{{"original.pptx",source},{"enepo-manifest.json",JsonSerializer.SerializeToUtf8Bytes(meta)}};
            foreach(string key in changed)bundle["changed/"+key]=Changes[key];
            bytes=Zip(bundle);
        }else if(!path.EndsWith(".pptx",StringComparison.OrdinalIgnoreCase))throw new IOException("保存形式を確認してください");
        using var stream=new FileStream(path,FileMode.CreateNew,FileAccess.Write);
        stream.Write(bytes);
    }
    public static string Reference(string path){
        if(path.EndsWith(".docx",StringComparison.OrdinalIgnoreCase)){
            if(new FileInfo(path).Length>Limit)throw new IOException("容量上限を超えています");
            XNamespace w="http://schemas.openxmlformats.org/wordprocessingml/2006/main";
            var doc=Parse(Unzip(File.ReadAllBytes(path))["word/document.xml"]);
            return string.Join("\n",doc.Descendants(w+"p").Select(p=>string.Concat(p.Descendants().Where(n=>n.Name==w+"t"||n.Name==M+"t").Select(n=>n.Value))));
        }
        var f=new Package(path);
        return string.Join("\n\n",f.Names.Select((_,i)=>$"{i+1}\n"+string.Join("\n",f.ReadPage(i).Items.Select(it=>it.Text))));
    }
}
