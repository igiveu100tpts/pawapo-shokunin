# PPTX への書き出し

スライドの HTML を、デザインテーマのスライドマスタ（`~/.pawapo-shokunin/themes/<テーマ>/template.pptx` か、スキルの `themes/<テーマ>/template.pptx`）に載せた、編集できる PPTX にする。

```
python3 <スキル>/scripts/export_pptx.py <スライド.html> [--out 出力.pptx] [--pages 3,5-7] [--compare <フォルダ>] [--custom <フォルダ>]
```

HTML を測って PPTX を自動で組み立て、写らないページだけを手で作る。

## 手順

1. `scripts/check_deck.py <スライド.html> --export` を流し、残り物（ねらいやラフの段階のページ、選んでいない案、仮の印）をユーザーと片付ける。書き出し自体は残り物があっても進むが、最後に一覧で出る。作例のページ（`data-role="素材"`）は書き出さない（`--material` で書き出す）。
2. `export_pptx.py <スライド.html> --compare <scratchpad の作業フォルダ>` で書き出す。出力の既定はスライドの HTML と同じフォルダの `<スライド名>.pptx`。
3. `--compare` のフォルダの `cmp-NN.png`（左が HTML、右が PowerPoint で描いた PPTX）を Read で見比べる。見る点: 文字の欠けと位置、改行、図形の形、アイコン、線のつながり、重なり順。
4. 違うページは「写らないとき」に沿って直し、書き出し直す。
5. 一覧に出た注意（画像にした要素、読み込めないアイコン、読めないグラデーションを1色にした、など）をユーザーに伝える。

`--compare` は Windows で PowerPoint が入っているときだけ使える（`render.py`）。Mac では書き出した PPTX を開いて見る。

## 何がどうなるか

| HTML | PPTX |
| --- | --- |
| `h2.title`、`p.lead` | レイアウト「スライド(罫線あり)」のタイトルと本文のプレースホルダー。書式はテンプレートのまま、強調の色だけを写す |
| `section.slide.cover` の `.m`、`.s` | 表紙のタイトルと副題のプレースホルダー。副題は HTML の文字サイズと位置を写す。`.ct` の中の区切り線（`hr`）はテンプレートに任せ、ほかの文字はそのまま置く |
| `section.slide.divider` の `h2.title` | 章扉のタイトルのプレースホルダー |
| タイトルのないページ | レイアウト「blank」（既定は DEFAULT） |
| ロゴ、罫線、ページ番号、著作権の表示、表紙の縦棒、章扉の背景（テーマの飾り） | テンプレートのものが出る。HTML からは拾わない |
| 塗り、枠、角丸、影、outline のある要素 | 四角、角丸四角、楕円。辺ごとに違う枠は細い四角や線を重ねる。ぼかしとずれのない正の `box-shadow` spread は背後の図形で写す |
| 要素の `linear-gradient()`、`radial-gradient(circle at X% Y%)` | 図形の PowerPoint グラデーション。角度、色の止め位置、透明度、円の中心を写す。角丸、楕円、多角形、文字入りの箱にも付く |
| SVG の図形に `filter: drop-shadow()` で付けた影（図形か、SVG の中の親の `g` に書く） | 塗りのある四角、楕円、多角形の影。文字と線には付けない |
| `clip-path: polygon(...)`（矢羽など） | 頂点が既定の図形の形に合えば、その図形にし、軸の太さ、頭の長さ、矢羽の深さ、食い込みを調整値に写す（`pptx/preset_shape.py`。形と調整値は ECMA-376 の図形の定義に合わせてある）。見る図形は、上下左右と両向きの太い矢印、尾に切り欠きのある矢印、矢羽（先頭の平らなものと切り欠きのあるもの）、二等辺三角、直角三角、ひし形、台形、平行四辺形、六角形、八角形、十字、フローチャートの手操作入力。合わなければ多角形のフリーフォーム（`calc()` も読む） |
| `data-pptx-shape="<名前>"`（箱か `svg` に付ける） | 指定の図形にする。名前は `deck_pptx.SHAPES` の名前か、PowerPoint の図形の名前（prst。ECMA-376 の ST_ShapeType）。多角形の箱は形を探して調整値を写し、合わなければ多角形の範囲に既定の調整値で置く。`clip-path` のない箱は箱の範囲に、`svg` は描いた範囲に置き、塗りと線は SVG の最初の図形から取る（括弧や波かっこを path で描いたときなど）。`"freeform"` でフリーフォームのまま。調整値は `data-pptx-adj="-0.3,0.9"`（0〜1 の比を図形の調整値の順に）で決められる。よく使う名前は、吹き出し `wedgeRectCallout`、`wedgeRoundRectCallout`、`wedgeEllipseCallout`、`cloudCallout`、括弧 `bracketPair`、`bracePair`、`leftBracket`、`rightBracket`、`leftBrace`、`rightBrace`、円弧 `arc`、フローチャート `flowChartProcess`、`flowChartAlternateProcess`、`flowChartDecision`、`flowChartInputOutput`、`flowChartPredefinedProcess`、`flowChartDocument`、`flowChartMultidocument`、`flowChartTerminator`、`flowChartPreparation`、`flowChartManualInput`、`flowChartManualOperation`、`flowChartConnector`、`flowChartOffpageConnector`、`flowChartMagneticDisk`、`flowChartDelay`、曲がった矢印 `curvedRightArrow`、`curvedLeftArrow`、`curvedUpArrow`、`curvedDownArrow`、`circularArrow`、`uturnArrow` |
| border で作った三角（幅と高さが 0 で、色の辺が1つ） | 三角形 |
| 文字 | テキストボックス。ブラウザが折り返した位置で改行し、行送りも写す。`sup` / `sub` は上付き・下付きにする。インラインの丸数字など同じ大きさの文字間の空きは空白で埋めるが、大きさの異なる文字の字面差は空きとみなさない |
| 箱（塗りや枠のある要素）の中身が文字だけ（1つ、または縦に並んだ箇条書きなど） | テキストボックスを重ねず、箱の図形に直接書く。並んだ文字は段落として続け、間の空きは段落前の間隔で写す。`::before` で付けた「・」などの記号は、その行の箇条書きの記号に読み替える。文字の位置は図形の余白で写す。アイコンや別の箱（札、記号の枠など）がある、そろえ方や左端が違う、回転、縦書き、多角形の箱のときは、テキストボックスで置く |
| `li` の記号、番号 | PowerPoint の箇条書き（ぶら下げ） |
| `table`（本文の表） | PowerPoint の表（`pptx/tables.js` で測り、`pptx/ptable.py` で置く）。行の高さ、列の幅、結合（rowspan、colspan）、セルの塗り、文字揃え、縦揃え、余白、四方の罫線、文字の大きさ・太字・色・行高を写す。表のスタイルは「スタイルなし、グリッドなし」。表は HTML の順番の位置に入れる（表を載せたカードの上、後ろに書いた図形の下）。セルの中の図形（札、丸など。札の文字ごと）、選んだ行の枠（セルの inset の影）、セルの outline は、表の上に図形で置く。clip-path の付いたセル（矢羽など）はセルを空にし、表の上に下向きの五角形を置く。PowerPoint の字幅が広くセルは広げられないので、単一段落の文字は 0.95 倍にする（表ごとに `data-pptx-scale="0.9"` などで変えられる）。二段以上のセルは原寸にする。図形に分解したい表には `data-pptx="shapes"` を付ける |
| `::before`、`::after` | 計算済みのスタイルを写した要素にしてから測る（文字、`open-quote` も写る） |
| 図の `svg`（グラフ、図解） | PowerPoint の図形と文字に分解し、1つのグループにまとめる。四角、円、線、折れ線、多角形（path は点列にする）、文字（回した文字も可）。矢印の先は線の端の三角、破線は線種、透明度もそのまま。多角形が既定の図形の形に合えば、その図形にする（上の `clip-path` の行と同じ）。縦と横の線だけでできた折れ線（2つか3つの区間）は、カギ線のコネクタ（`bentConnector2`、`bentConnector3`）にし、折れる位置と矢じりの向きを写す。切り抜き（clip-path）は、切り抜く形か切り抜かれる形のどちらかが円、楕円、四角なら交わりの多角形にする。中の画像、`use`、マスク、グラデーションを含む SVG と、`data-pptx="svg"` を付けた SVG は、下の行と同じく SVG の画像で置き、画面の注意に理由を出す。`preserveAspectRatio="none"` で引き伸ばした SVG は、絵の描いてある範囲に縮め、引き伸ばしを中身の座標に写して置く（PowerPoint は `none` を守らずに描くため） |
| アイコン（`data-icon`、mask-image の `.ic`） | SVG の画像（PowerPoint の標準アイコンと同じ形。「図形に変換」で編集できる）。箱の外まで描いた線も含める |
| `img` | 画像。SVG なら SVG の画像 |
| `aside.narr`（ナレーション） | そのページのノート（段落ごとに改行） |
| `transform: rotate()` | 図形の回転 |
| `opacity`、半透明の色 | 透明度 |
| `z-index` | 重なり順（同じなら HTML の順） |
| テーマの配色と同じ色 | テーマ色（PowerPoint で配色を変えると追従する） |

テーマの対応表と違うレイアウトを使うページは、`section` に `data-pptx-layout="<レイアウト名>"` を付ける（例: 表紙を `3_タイトル スライド｜type Custom-01` にする）。タイトルと副題は、そのレイアウトのプレースホルダーに入る。HTML の見た目は、そのページの `<style>` でレイアウトに合わせる。

PPTX のページ番号は HTML にそろえる（最初のページの番号から始める）。案（`data-variant`）は1枚ずつ別のページになる。

## 写らないとき

画像で置いたもの、近い形にしたものは、書き出しの最後に「== ページ」ごとに出る。

| 症状 | 直し方 |
| --- | --- |
| 背景画像、`clip-path` の多角形以外、`counter()`、`canvas` が画像になった | そのままでよいか聞く。編集したいなら HTML の作りを図形にできる形に変える |
| 読めないグラデーションが1色になった（`repeating-*`、`conic-gradient`、背景の重ねなど） | 単色にしてよいか聞く。編集できる塗りにしたい場合は、単一の `linear-gradient()` または `radial-gradient(circle at X% Y%)` に直す |
| アイコンが空、四角になる | アイコンを読み込めていない（HTML の画面でも空になる）。名前が `icons/fluent/` にあるかを確かめる。ほかのアイコン集なら、各段のアイコンのフォルダ（`全社/アイコン/`、`~/.pawapo-shokunin/icons/` など）と `~/icons` を確かめる。OneDrive の上なら「このデバイス上に常に保持する」にする |
| 文字の位置が少しずれる、行が増える | PowerPoint の字幅はブラウザよりわずかに広い。箱は 6% 広げてある。詰まった箇所は HTML で幅に余裕を持たせる |
| 同じ色・太字でも濃い地の文字がやや細く見える | PPTX の文字書式を確認する。白・太字が入っている場合は PowerPoint とブラウザのフォント描画差が残る |
| 写したくない飾りがある | 要素に `data-pptx="skip"` |
| 図形にすると崩れる、絵として見せればよい | 要素に `data-pptx="image"`（スクリーンショットの切り抜きで置く） |
| ページ全体を PowerPoint らしく組み直したい | 下の「手で作るページ」 |

ライブラリの部品では、言葉入りの広い下向きの矢印（`.dnarw`）、式のカード版、番号つきの指摘、悪い例／良い例の見出し、前提の行、締めの箱、結びの一行、見出しつきの列のカード一覧、右上がりの階段、重みの札、工程と範囲の帯、充足度の丸と札がそのまま写る。

- 充足度の丸の「一部だけ」（`.ball.half`）は、左半分の塗りを半円の多角形（`::before` の `clip-path`）で描く
- 札（`.btag`）の字幅は PowerPoint で広くなるため、箱の中の文字が1行だけのときは折り返さない（`text_into` の `word_wrap`）
- 部品の形は `clip-path` の多角形で描ける。グラデーションはその図形の塗りとして写る

## 手で作るページ

`--custom <フォルダ>` に `pNN.py`（PPTX の通し番号。例 `p05.py`）を置くと、そのページの本文は自動で置かず、`build(slide, data)` を呼ぶ。タイトルとリード文は自動のまま入る。作業フォルダは scratchpad に置く。

```python
from deck_pptx import ACCENT3, TX


def build(slide, data):
    # slide: deck_pptx.Slide。座標と文字の大きさは px（テーマのページの大きさ。1px = 9525 EMU）
    # data: そのページを測った結果（data["items"] に箱、文字などの位置。写すときの参考に）
    g = slide.group()
    box = g.rect(100, 300, 400, 120, fill=ACCENT3, shape="round", radius=12)
    g.text(100, 300, 400, 120, [[("手で作ったページ", 28, "FFFFFF", True)]], align="center")
```

`deck_pptx.Slide` のおもな部品（引数の詳しい説明は `deck_pptx.py` の docstring）:

| 部品 | 使うところ |
| --- | --- |
| `text(x, y, w, h, paras, align, anchor, line, wrap)` | 文字。paras は段落のリスト、段落はラン `(文字, 大きさpx, 色, 太字)` のリスト |
| `bullets(x, y, w, h, items, size, bullet=…)`、`column_bullets` | 箇条書き、段組みの箇条書き |
| `rect(x, y, w, h, fill, line, lw, shape, radius, dash, adj)`、`border_box` | 図形（rect、round、oval、chevron、pentagon、trapezoid、diamond、矢印など） |
| `line`、`polyline`、`freeform`、`triangle`、`arrow_ends` | 線、折れ線、多角形、三角、矢印の先 |
| `icon(name, x, y, w, color, style)` | Fluent のアイコン（同梱の `icons/fluent/`。日本語の呼び名も使える） |
| `picture`、`svg_picture` | 画像 |
| `shadow`、`fade`、`fill_alpha`、`rot_rect`、`left_bar_card`、`svg_text` | 影、透明度、回転、左の帯付きカード、SVG の文字 |
| `group()` | 一緒に動かしたい図形をまとめる |

色は `"RRGGBB"` か、テーマ色の `ACCENT1`〜`ACCENT6`（テンプレートの配色に追従する）。

## テーマの設定（テーマのフォルダの `pptx.json`）

```json
{"layouts": {"slide": "スライド(罫線あり)", "cover": "タイトル スライド｜type C", "divider": "ディバイダー_1", "blank": "DEFAULT"},
 "title_fmt": {"タイトル スライド｜type C": {"pt": 28}}}
```

- `layouts`: HTML のページの種類と、template.pptx のレイアウト名の対応。テンプレートを替えたら書き換える。
- `title_fmt`（任意）: レイアウトの既定とは別に、タイトルに後から掛ける書式。
- `font`（任意）: PPTX の文字の書体。
- `after_export`（任意）: 書き出した後に呼ぶ調整のスクリプト（テーマのフォルダからの相対パス）。手元の置き場所のテーマでだけ動く。決まりは `presets/README.md` の「テーマの差し込み口」
- テーマ色は template.pptx から読む。設定は要らない。

## ファイル

| ファイル | 中身 |
| --- | --- |
| `tables.js` | 本文の表を測る。測った表には `data-pptx="table"` を付け、extract.js は表の中の図形（`data-pptx-g` を付けたもの）と枠だけを拾う |
| `ptable.py` | 測った表を PowerPoint の表として置く |
| `../export_pptx.py` | 書き出しの本体。一時的なサーバーを立て、ヘッドレスの Chrome（なければ Edge）で測り、スクリーンショットを撮り、PPTX を組み立てる |
| `extract.js` | 印刷用の表示から、置くもの（箱、文字、SVG、画像など）を拾い出す。`export_pptx.py` がページに差し込む |
| `deck_pptx.py` | テンプレートの上に px で図形を置く部品集 |
| `preset_shape.py` | 多角形の頂点が既定の図形（矢印、矢羽、三角、ひし形、台形、平行四辺形、六角形など）に合うか、折れ線がカギ線のコネクタに合うかを見て、図形の名前、調整値、向きを返す |
| `render.py` | PowerPoint 本体で PPTX を PNG にする（Windows） |
