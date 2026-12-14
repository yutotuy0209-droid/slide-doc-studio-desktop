using System.IO;
using System.Diagnostics;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Windows;

static class Proof {
    static Dictionary<string,string> Parts(string file){
        using var z=ZipFile.OpenRead(file);
        return z.Entries.ToDictionary(e=>e.FullName,e=>{
            using var stream=e.Open();
            return Convert.ToHexString(SHA256.HashData(stream));
        });
    }
    public static async Task<int> Run(string dir){
        using var pipe=new Bridge();
        string TestPath(string file)=>Path.Combine(dir,file);
        var lines=new List<string>();
        foreach(string path in File.ReadAllLines(TestPath("inputs.txt"))){
            var deck=await pipe.Call<Deck>(new{op="open",path});
            int rev=deck.Rev;
            var original=Parts(path);
            var stem=deck.Pages.Length.ToString();
            var nptx=TestPath(stem+".nptx");
            await pipe.Call<bool>(new{op="save",rev,path=nptx});
            rev=(await pipe.Call<Deck>(new{op="open",path=nptx})).Rev;
            var same=TestPath(stem+".pptx");
            await pipe.Call<bool>(new{op="save",rev,path=same});
            if(!File.ReadAllBytes(same).SequenceEqual(File.ReadAllBytes(path)))throw new Exception("roundtrip");
            int page=Array.FindIndex(deck.Pages,s=>s.Items.Any(t=>t.Kind=="cell"&&t.Runs.Length>0));
            if(page<0)throw new InvalidDataException("Expected an editable table");
            int index=Array.FindIndex(deck.Pages[page].Items,t=>t.Kind=="cell"&&t.Runs.Length>0);
            var item=deck.Pages[page].Items[index];
            var values=item.Runs.ToArray();values[0]="テスト & 1";
            var c=await pipe.Call<Change>(new{op="edit",rev,page,index,values});
            var u=await pipe.Call<Change>(new{op="undo",rev=c.Rev});
            if(u.Page.Items[index].Text!=item.Text)throw new Exception("undo");
            var r=await pipe.Call<Change>(new{op="redo",rev=u.Rev});
            var changed=TestPath(stem+"-edit.nptx");
            await pipe.Call<bool>(new{op="save",rev=r.Rev,path=changed});
            var check=await pipe.Call<Deck>(new{op="open",path=changed});
            if(check.Pages[page].Items[index].Runs[0]!=values[0])throw new Exception("edit");
            var saved=TestPath(stem+"-edit.pptx");
            await pipe.Call<bool>(new{op="save",rev=check.Rev,path=saved});
            var edited=Parts(saved);
            var parts=original.Keys.Where(k=>original[k]!=edited[k]).ToArray();
            if(edited.Count!=original.Count||parts.Single()!=$"ppt/slides/slide{page+1}.xml")throw new Exception("parts");
            lines.Add($"PASS {stem} slides, identical unedited, undo redo reopen, changed only {parts[0]}");
        }
        File.WriteAllLines(TestPath("result.txt"),lines);
        return 0;
    }
}
public partial class Shell {
    void Test(string report){
        try{
            var items=Enumerable.Range(0,200).Select(i=>new Item("cell",[i%10*70,i/10*24,70,24],"123",null,null,false,12,["123"])).ToArray();
            var pages=Enumerable.Range(0,43).Select(_=>new Slide(items,"#ffffff")).ToArray();
            LoadDeck(new Deck(1,pages,720,540));
            for(int i=0;i<43;i++){Navigate(i);if(at!=i||Rail.SelectedIndex!=i)throw new Exception("down");}
            for(int i=42;i>=0;i--){Navigate(i);if(at!=i)throw new Exception("up");}
            Paper.UpdateLayout();
            var times=new List<double>();
            for(int i=0;i<60;i++){
                var sw=Stopwatch.StartNew();
                SelectItem(i);
                times.Add(sw.Elapsed.TotalMilliseconds);
            }
            times.Sort();
            File.WriteAllText(report,$"PASS synthetic navigation 43 x 2, 200 cells 60 selections median {times[30]:F4} ms (handler only)");
        }catch(Exception e){File.WriteAllText(report,e.ToString());}
        Close();
    }
}
