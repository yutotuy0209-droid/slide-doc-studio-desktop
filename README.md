# エネポ WPF版

Windows x64向けのC#版です．[配布ZIP](./Enepo-WPF-win-x64.zip) をダウンロードして展開し，Enepo.exe を起動してください．[.NET 9 Desktop Runtime](https://dotnet.microsoft.com/download/dotnet/9.0) が必要です．ルートの旧版とは独立して動作します．

- PPTXまたはNPTXを開き，上下キーで移動します．本文や表セルはダブルクリックかF2で編集します．Ctrl+Zで取り消し，Ctrl+Yでやり直します．
- 「位置・寸法」で文字枠やグラフを調整できます．「折れ線グラフ」には見出しを除いた項目名と数値の2列を貼り付けます．1系列，等間隔の横軸です．
- 「右に資料を開く」でWordやPPTXのテキストを参照できます．Ctrl+Cで選択範囲の文字をコピーします．
- Ctrl+Sで別名のNPTXを保存し，「PPTX 出力」で発表用に書き出します．元の資料を含む形式なので，NPTXの共有時には元資料の内容にも注意してください．

表示は簡易版です．写真は枠で示します．複雑な書式や既存グラフの再現，PowerPointでの表示は未検証です．上書きと自動保存は行いません．

ソースは [wpf](./wpf) にあります．Windowsで.NET 9 SDKを使い，リポジトリ直下から `dotnet publish wpf/Enepo.csproj -c Release -r win-x64 --self-contained false -o wpf/release` でビルドできます．

## 旧版 Slide & Doc Studio Desktop 0.2.0

論文や仕事の下書きを端末の中だけで扱う、ブラウザ不要のデスクトップアプリ試作です。WebView、開発サーバー、外部AIは起動しません。

## Windowsで開く

1. ZIPを解凍します。Python 3.11以降（Tkinter付き）が必要です。
2. `Start-Studio.cmd` をダブルクリックします。これはWindows用インストーラーではありません。
3. **PPTX・Word・Excel・画像を使う場合だけ**、先に `Setup-Export.cmd` を1回実行します。ライブラリを専用環境にインストールするため、初回だけ通信します。その後の編集・変換に通信は不要です。

macOS/LinuxではTkinter付きPythonで `python3 app.py`。変換用ライブラリは `python3 -m venv .venv` の後、専用環境から `python -m pip install -r requirements.txt` で入れてください。

## 機能

- **スライド・文書**：スライドとメモを並べて編集。4:3・16:9、PNG・JPEG・GIF、Word本文の取り込み、JSON／gzipバックアップ。
- **PPTX変換**：テキストは編集可能。スライドの大きさ、座標、フォント指定を保持します。画像は元データを埋め込みます。GIFはアニメーションデータを保持します。WordとPPTXは完全互換ではなく、OSやフォントにより見え方が変わります。
- **Excelの表**：シートを選び、必要な表の範囲だけをMarkdown／TSVとして持ち出せます。元ブックは変更しません。
- **コンテキスト比較**：削減前後の文字数とUTF-8バイト数を測ります。同じモデル・同じ測定範囲の実トークン数が分かる場合は、別に入力すると削減率も出ます。
- **引き継ぎ**：目的、確定事項、参照先、検証結果、次の手順を1枚のMarkdownにまとめます。

## 実PCで比較する

- `examples/before.txt` と `examples/after.txt` を「コンテキスト比較」で開くと、**318→170バイト（46.54%減）**。同梱の架空例の結果であり、トークン削減率ではありません。
- 実作業では、同じモデル・設定・参照ファイルで新規セッションを2つ使い、元の履歴と短い引き継ぎメモを比較します。入力トークン、経過時間、合格したテストを記録します。出力／推論トークンとキャッシュは別々に扱ってください。
- 同梱の `examples/studio-4x3.json.gz` と `examples/studio-16x9.json.gz` を書き出し、PowerPointで「4:3・16:9の表示」「日本語と改行」「文字を選択・編集」「スライドショーでGIF再生」をそれぞれ確認してください。PPTX内部の構造とLibreOfficeでの読み込みは検証していますが、Windows版PowerPointでの再生は未検証です。

## CLI

```sh
python context_cli.py examples/before.txt examples/after.txt
python context_cli.py before.txt after.txt --before-tokens 1000 --after-tokens 550
python convert.py project.json.gz output.pptx
```

`convert.py` は既存の出力を上書きしません。明示的に上書きするときだけ `--overwrite` を指定します。

## 開発・検証

`python -m unittest discover -s tests -v`。機能はPython/Tkinterで統合し、Office変換、Excelファイルの読込や画像表示の依存は使う場面でのみ読み込みます。このフォルダには試験用の架空サンプルだけが含まれ、個人の原稿・研究データ・認証情報は含めません。

## AIに渡すコンテキストの設計

- **AIワークスペース**では、依頼内容・参照したい抜粋・図の索引だけを選ぶ。抜粋の共有は既定でオフ。画像ファイルやフォルダを自動スキャンしない。
- 写真やグラフは、まず **プロジェクト内の相対パス・何を示すか・軸や単位・撮影／測定条件** をREADMEに記載する。作成例は [図の索引サンプル](examples/FIGURES.md)。
- **AI用Markdown** と **READMEに貼る索引** を生成できる。バイト予算を超えると表示して、コピー・保存を止める。本文の自動削除やAIへの自動送信はしない。
- PPTX用の写真・グラフは相対パスのままにせず、ファイルに埋め込む。画像を共有する必要がないときは、画像抜きのAI用Markdownだけを持ち出す。
- この版はAIへ渡す入力を設計・比較するアプリ。モデルへの直接送信、画像の自動読解、論文の自動要約は行わない。
