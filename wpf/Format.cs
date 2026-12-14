using System.Windows;
using System.Windows.Input;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Media;
using System.Windows.Shapes;
using System.Globalization;

public partial class Shell {
    static FrameworkElement ContentFor(Item item){
        if(item.Graph is Series g)return ChartPreview(g);
        var panel=new StackPanel{
            Margin=new Thickness(item.Pad[0],item.Pad[1],item.Pad[2],item.Pad[3]),
            VerticalAlignment=item.Anchor switch{"ctr"=>VerticalAlignment.Center,"b"=>VerticalAlignment.Bottom,_=>VerticalAlignment.Top}
        };
        if(item.Lines.Length==0){
            if(item.Text.Length>0)panel.Children.Add(new TextBlock{Text=item.Text,FontSize=item.Size,TextWrapping=TextWrapping.Wrap});
            return panel;
        }
        foreach(var p in item.Lines){
            var text=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,p.Before,0,p.After),
                TextAlignment=p.Align switch{"ctr"=>TextAlignment.Center,"r"=>TextAlignment.Right,_=>TextAlignment.Left}};
            foreach(var run in p.Spans){
                var family=run.Face switch{"Yu Gothic UI"=>"Yu Gothic UI","Meiryo"=>"Meiryo","Cambria Math"=>"Cambria Math",_=>"Yu Gothic"};
                text.Inlines.Add(new Run(run.Text){FontFamily=new FontFamily(family),FontSize=Math.Clamp(run.Size,5,200),
                    FontWeight=run.Bold?FontWeights.Bold:FontWeights.Normal,Foreground=Paint(run.Ink,Brushes.Black)});
            }
            panel.Children.Add(text);
        }
        return panel;
    }
    static FrameworkElement ChartPreview(Series g){
        var c=new Canvas{Width=440,Height=260,Background=Brushes.White};
        void Label(string s,double x,double y){
            var t=new TextBlock{Text=s,FontSize=13,Foreground=Brushes.DarkSlateGray};
            Canvas.SetLeft(t,x);Canvas.SetTop(t,y);c.Children.Add(t);
        }
        Label(g.Title,16,5);
        var line=new Polyline{Stroke=Brushes.SteelBlue,StrokeThickness=2.2};
        double low=g.Values.Min(),high=g.Values.Max();
        if(low==high){low-=1;high+=1;}
        for(int i=0;i<=4;i++){
            var y=38+i*46;
            c.Children.Add(new Line{X1=72,X2=422,Y1=y,Y2=y,Stroke=Brushes.Gainsboro});
            Label((high-(high-low)*i/4).ToString("G4"),3,y-9);
        }
        for(int i=0;i<g.Values.Length;i++){
            var x=72+350d*i/(g.Values.Length-1);
            line.Points.Add(new Point(x,38+184*(high-g.Values[i])/(high-low)));
            if(i==0||i==g.Values.Length-1||i==g.Values.Length/2)Label(g.Labels[i],x-14,226);
        }
        c.Children.Add(line);
        return new Viewbox{Child=c,Stretch=Stretch.Fill};
    }
    string[]? Prompt(string title,string[] labels,string[] values,bool multi=false){
        var dialog=new Window{Owner=this,WindowStartupLocation=WindowStartupLocation.CenterOwner,
            Title=title,Width=465,SizeToContent=SizeToContent.Height,FontFamily=FontFamily,FontSize=14};
        var panel=new StackPanel{Margin=new Thickness(18)};
        var fields=new List<TextBox>();
        for(int i=0;i<labels.Length;i++){
            panel.Children.Add(new TextBlock{Text=labels[i],Margin=new Thickness(0,6,0,3),TextWrapping=TextWrapping.Wrap});
            bool large=multi&&i==1;
            var input=new TextBox{Text=values[i],Padding=new Thickness(6),Height=large?195:34,AcceptsReturn=large,
                AcceptsTab=large,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
            fields.Add(input);panel.Children.Add(input);
        }
        var ok=new Button{Content="反映",Margin=new Thickness(0,14,0,0),Height=35,Background=Brushes.SteelBlue,Foreground=Brushes.White};
        ok.Click+=(_,_)=>dialog.DialogResult=true;panel.Children.Add(ok);
        dialog.PreviewKeyDown+=(_,e)=>{if(e.Key==Key.Escape)dialog.DialogResult=false;};
        dialog.Content=panel;
        return dialog.ShowDialog()==true?fields.Select(t=>t.Text).ToArray():null;
    }
    void Adjust(){
        if(deck==null||pick<0)return;
        var item=deck.Pages[at].Items[pick];
        var input=Prompt("位置と寸法   /   ポイント",["左から","上から","幅","高さ","文字の左余白（整数，テキスト枠のみ）"],
            item.Box.Select(x=>x.ToString("0.#####",CultureInfo.InvariantCulture)).Append(Math.Round(item.Pad[0]).ToString()).ToArray());
        if(input==null)return;
        double[] rect=new double[4];
        for(int i=0;i<4;i++){
            if(!double.TryParse(input[i],NumberStyles.Float,CultureInfo.InvariantCulture,out rect[i])||!double.IsFinite(rect[i])){
                MessageBox.Show("数値を確認してください");return;}
        }
        if(!int.TryParse(input[4],out int indent)||indent<0){MessageBox.Show("余白は0以上の整数です");return;}
        if(indent==Math.Round(item.Pad[0]))indent=-1;
        Work(async()=>Update(await pipe.Call<Change>(new{op="layout",rev,page=at,index=pick,rect,indent})));
    }
    void AddChart(int index=-1){
        if(deck==null)return;
        var g=index<0?null:deck.Pages[at].Items[index].Graph;
        var data=g==null?"":string.Join("\r\n",g.Labels.Zip(g.Values,(x,y)=>x+"\t"+y.ToString("R",CultureInfo.InvariantCulture)));
        var input=Prompt("折れ線グラフ",["系列名と単位","Excelの2列を貼り付け（見出しを除く項目名と数値）\n横軸は等間隔です．挿入後に位置・寸法を調整できます"],[g?.Title??"",data],true);
        if(input==null)return;
        Work(async()=>{
            Update(await pipe.Call<Change>(new{op="chart",rev,page=at,title=input[0],data=input[1],index}));
            SelectItem(index<0?deck.Pages[at].Items.Length-1:index);
        });
    }
}
