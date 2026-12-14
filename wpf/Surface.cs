using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Input;
using System.Text.Json;

public partial class Shell {
    readonly Border outline=new(){BorderBrush=Brushes.OrangeRed,BorderThickness=new Thickness(1.5),IsHitTestVisible=false};
    static Brush Paint(string? hex,Brush fallback){
        if(hex==null)return fallback;
        var brush=new SolidColorBrush((Color)ColorConverter.ConvertFromString(hex));
        brush.Freeze();return brush;
    }
    string TitleFor(int i){
        var t=deck!.Pages[i].Items.FirstOrDefault(x=>x.Kind=="text"&&!string.IsNullOrWhiteSpace(x.Text))?.Text;
        return $"{i+1:00}    "+(t??"スライド").Split('\n')[0];
    }
    TextBlock LabelFor(int i)=>new(){Text=TitleFor(i),TextWrapping=TextWrapping.Wrap,
        TextTrimming=TextTrimming.CharacterEllipsis,MaxHeight=58,Margin=new Thickness(6,9,4,9)};
    static void Locate(FrameworkElement box,double[] r){
        Canvas.SetLeft(box,r[0]);Canvas.SetTop(box,r[1]);
        box.Width=Math.Max(1,r[2]);box.Height=Math.Max(1,r[3]);
    }
    void Navigate(int index,bool refresh=false){
        if(deck==null||index<0||index>=deck.Pages.Length||index==at&&!refresh)return;
        at=index;pick=-1;Rail.SelectedIndex=index;
        Rail.ScrollIntoView(Rail.Items[index]);
        var page=deck.Pages[index];
        Count.Text=$"スライド  {index+1} / {deck.Pages.Length}";
        Status.Text="ダブルクリックで編集    上下キーで移動";
        Paper.Children.Clear();Paper.Width=deck.W;Paper.Height=deck.H;
        Paper.Background=Paint(page.Bg,Brushes.White);
        for(int k=0;k<page.Items.Length;k++){
            var it=page.Items[k];int j=k;
            bool cell=it.Kind=="cell",image=it.Kind=="image";
            var box=new Border{
                Background=Paint(it.Fill,image?Brushes.WhiteSmoke:Brushes.Transparent),
                BorderBrush=Paint(it.Stroke,Brushes.LightSlateGray),BorderThickness=new Thickness(it.Stroke!=null?1:cell||image?.45:0),
                ClipToBounds=true,IsHitTestVisible=cell||it.Text.Length>0||it.Graph!=null
            };
            Locate(box,it.Box);
            box.Child=ContentFor(it);
            box.MouseLeftButtonDown+=(_,ev)=>{
                ev.Handled=true;Keyboard.Focus(Rail);SelectItem(j);
                if(ev.ClickCount==2)Edit();
            };
            Paper.Children.Add(box);
        }
        outline.Visibility=Visibility.Hidden;Paper.Children.Add(outline);
        Paper.MouseLeftButtonDown-=ClearPick;
        Paper.MouseLeftButtonDown+=ClearPick;
        State();
    }
    void ClearPick(object sender, MouseButtonEventArgs ev){
        pick=-1;outline.Visibility=Visibility.Hidden;State();Keyboard.Focus(Rail);
        Status.Text="ページ全体を選択中";
    }
    void SelectItem(int j){
        pick=j;var it=deck!.Pages[at].Items[j];
        Locate(outline,it.Box);outline.Visibility=Visibility.Visible;
        Status.Text=it.Graph!=null?"F2  データ編集    位置・寸法で調整できます":it.Runs.Length>0?"F2  編集     Ctrl+C  選択範囲をコピー":"文字編集の対象外です";
        State();
    }
    void CopySelection(){
        if(deck==null)return;
        var text=deck.Pages[at].Items.Select((v,i)=>new{v,i})
            .Where(z=>(pick<0||z.i==pick)&&z.v.Kind is "text" or "cell" or "formula" &&z.v.Text.Length>0)
            .Select(z=>new{index=z.i,text=z.v.Text}).ToArray();
        if(text.Length==0)return;
        try{
            var data=JsonSerializer.Serialize(new{page=at+1,text},new JsonSerializerOptions{
                Encoder=System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping});
            int bytes=System.Text.Encoding.UTF8.GetByteCount(data);
            if(bytes>16384){Status.Text="16 KBを超えます．項目を選んでください";return;}
            Clipboard.SetText(data);Status.Text=$"コピーしました  {bytes:N0} バイト";
        }catch(Exception ex){Status.Text=ex.Message;}
    }
    void Edit(){
        if(!EditBtn.IsEnabled||deck==null||pick<0)return;
        if(deck.Pages[at].Items[pick].Graph!=null){AddChart(pick);return;}
        var orig=deck.Pages[at].Items[pick].Runs;
        var dialog=new Window{Owner=this,WindowStartupLocation=WindowStartupLocation.CenterOwner,
            Width=560,Height=Math.Min(530,190+orig.Length*72),Title="選択した内容を編集",FontFamily=FontFamily,FontSize=15};
        var panel=new DockPanel{Margin=new Thickness(16)};
        var ok=new Button{Content="反映",Padding=new Thickness(18,5,18,5),HorizontalAlignment=HorizontalAlignment.Right,Margin=new Thickness(0,10,0,0)};
        ok.Click+=(_,_)=>dialog.DialogResult=true;
        DockPanel.SetDock(ok,Dock.Bottom);panel.Children.Add(ok);
        var list=new StackPanel();
        var inputs=orig.Select(t=>new TextBox{Text=t,AcceptsReturn=true,TextWrapping=TextWrapping.Wrap,
            Padding=new Thickness(8),MinHeight=45,Margin=new Thickness(0,0,0,7)}).ToArray();
        foreach(var t in inputs) list.Children.Add(t);
        panel.Children.Add(new ScrollViewer{Content=list});dialog.Content=panel;
        dialog.Loaded+=(_,_)=>{inputs[0].Focus();inputs[0].SelectAll();};
        dialog.PreviewKeyDown+=(_,e)=>{if(e.Key==Key.Escape)dialog.DialogResult=false;};
        if(dialog.ShowDialog()!=true)return;
        var values=inputs.Select(t=>t.Text.Replace("\r\n","\n")).ToArray();
        if(!orig.SequenceEqual(values))
            Work(async()=>Update(await pipe.Call<Change>(new{op="edit",rev,page=at,index=pick,values})));
    }
}
