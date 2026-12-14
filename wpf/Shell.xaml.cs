using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using Microsoft.Win32;

public partial class Shell : Window {
    readonly Bridge pipe=new();
    Deck? deck;
    int rev,at=-1,pick=-1;
    bool busy,dirty,undo,redo;
    string name="";
    [STAThread] public static int Main(string[] args){
        try{
            if(args.Length==2 && args[0]=="--check") return Proof.Run(args[1]).GetAwaiter().GetResult();
            var app=new Application();
            var shell=new Shell();
            if(args.Length==1) shell.Loaded+=(_,_)=>shell.Open(args[0]);
            if(args.Length==2 && args[0]=="--ui-test") shell.Loaded+=(_,_)=>shell.Test(args[1]);
            return app.Run(shell);
        }catch(Exception e){
            if(args.Length==2) File.WriteAllText(args[1]+".error",e.ToString());
            else MessageBox.Show(e.Message,"起動できません");
            return 1;
        }
    }
    public Shell(){
        InitializeComponent();
        Choose.Click+=OpenBtn_Click;
        OpenBtn.Click+=OpenBtn_Click;
        SaveBtn.Click+=(_,_)=>Save(".nptx");
        ExportBtn.Click+=(_,_)=>Save(".pptx");
        UndoBtn.Click+=(_,_)=>History("undo");
        RedoBtn.Click+=(_,_)=>History("redo");
        EditBtn.Click+=(_,_)=>Edit();
        CopyBtn.Click+=(_,_)=>CopySelection();
        RefBtn.Click+=(_,_)=>ShowRef();
        LayoutBtn.Click+=(_,_)=>Adjust();
        ChartBtn.Click+=(_,_)=>AddChart();
        HideRef.Click+=(_,_)=>{SideWidth.Width=new GridLength(0);Split.Visibility=Visibility.Collapsed;};
        Rail.SelectionChanged+=(_,_)=>{if(Rail.SelectedIndex>=0) Navigate(Rail.SelectedIndex);};
        PreviewKeyDown+=Keys;
        Closing+=(_,e)=>e.Cancel=busy||!Permit();
        Closed+=(_,_)=>pipe.Dispose();
        State();
    }
    bool Permit()=>!dirty||MessageBox.Show(this,"保存していない変更を破棄しますか？","エネポ",
        MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)==MessageBoxResult.Yes;
    void State(){
        FileTitle.Text=name+(dirty?"   未保存":"");
        SaveBtn.IsEnabled=ExportBtn.IsEnabled=deck!=null;
        UndoBtn.IsEnabled=undo;
        RedoBtn.IsEnabled=redo;
        EditBtn.IsEnabled=pick>=0 && (deck!.Pages[at].Items[pick].Runs.Length>0||deck.Pages[at].Items[pick].Graph!=null);
        CopyBtn.IsEnabled=deck!=null;
        LayoutBtn.IsEnabled=pick>=0&&deck!.Pages[at].Items[pick].Kind!="cell";
        ChartBtn.IsEnabled=deck!=null;
    }
    async void Work(Func<Task> fn){
        if(busy)return;
        busy=true; Body.IsEnabled=false;
        try{await fn();}
        catch(Exception e){MessageBox.Show(this,e.Message,"処理できませんでした");}
        finally{busy=false;Body.IsEnabled=true;State();}
    }
    void OpenBtn_Click(object sender,RoutedEventArgs args)=>Open(null);
    void Open(string? path){
        if(path==null){
            var dialog=new OpenFileDialog{Filter="エネポ・PowerPoint|*.pptx;*.nptx"};
            if(dialog.ShowDialog(this)!=true)return;
            path=dialog.FileName;
        }
        if(!Permit())return;
        Work(async()=>{
            Status.Text="読み込み中";
            var opened=await pipe.Call<Deck>(new{op="open",path});
            name=Path.GetFileName(path);LoadDeck(opened);
        });
    }
    void LoadDeck(Deck opened){
        deck=opened;rev=opened.Rev;dirty=undo=redo=false;
        Rail.Items.Clear();at=-1;
        for(int i=0;i<opened.Pages.Length;i++) Rail.Items.Add(LabelFor(i));
        Welcome.Visibility=Visibility.Collapsed;
        Navigate(0);
    }
    void Save(string ext){
        if(deck==null)return;
        var dlg=new SaveFileDialog{FileName=Path.GetFileNameWithoutExtension(name)+"_編集",DefaultExt=ext,
            Filter=ext+"|*"+ext,OverwritePrompt=false};
        if(dlg.ShowDialog(this)!=true)return;
        string path=dlg.FileName;
        if(File.Exists(path)||!path.EndsWith(ext,StringComparison.OrdinalIgnoreCase)){
            MessageBox.Show(this,"指定の拡張子で新しいファイル名を選択してください");return;
        }
        Work(async()=>{
            await pipe.Call<bool>(new{op="save",rev,path});
            dirty=false;name=Path.GetFileName(path);
            Status.Text="保存しました  "+path;
        });
    }
    void History(string op){
        if(op=="undo"?!undo:!redo)return;
        Work(async()=>Update(await pipe.Call<Change>(new{op,rev})));
    }
    void Update(Change c){
        rev=c.Rev;undo=c.Undo;redo=c.Redo;dirty=true;
        deck!.Pages[c.Index]=c.Page;
        ((TextBlock)Rail.Items[c.Index]).Text=TitleFor(c.Index);
        int previous=pick;
        Navigate(c.Index,true);
        if(previous>=0&&previous<c.Page.Items.Length)SelectItem(previous);
    }
    void ShowRef(){
        var d=new OpenFileDialog{Filter="参照用の文書|*.docx;*.pptx;*.nptx"};
        if(d.ShowDialog(this)!=true)return;
        Work(async()=>{
            Reference.Text=await pipe.Call<string>(new{op="ref",path=d.FileName});
            Reference.ScrollToHome();RefName.Text=Path.GetFileName(d.FileName);
            SideWidth.Width=new GridLength(Math.Min(335,ActualWidth*.26));
            Split.Visibility=Visibility.Visible;
        });
    }
    void Keys(object sender,KeyEventArgs e){
        if(busy||Reference.IsKeyboardFocusWithin)return;
        if(Keyboard.Modifiers==ModifierKeys.Control){
            switch(e.Key){
                case Key.O:Open(null);break;
                case Key.S:Save(".nptx");break;
                case Key.Z:History("undo");break;
                case Key.Y:History("redo");break;
                case Key.C:CopySelection();break;
                default:return;
            }
        }else if(deck!=null){
            switch(e.Key){
                case Key.Up:case Key.PageUp:Navigate(at-1);break;
                case Key.Down:case Key.PageDown:Navigate(at+1);break;
                case Key.Home:Navigate(0);break;
                case Key.End:Navigate(deck.Pages.Length-1);break;
                case Key.F2:Edit();break;
                default:return;
            }
        }else return;
        e.Handled=true;
    }
}
