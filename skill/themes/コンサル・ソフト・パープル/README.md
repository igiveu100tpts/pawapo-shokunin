---
版: v0
作成者: 標準
作成日: 2026-11-24
---
# デザインテーマ: コンサル・ソフト・パープル

円とアイコンの図解と、淡い面とグラデーションで見せる、提案書や説明資料向けのテーマ。

提案書や説明資料に向けたテーマ。細めの色文字のタイトル、円とアイコンの図解、淡い面と控えめなグラデーション、広い余白を基本にする。書体は Zen Maru Gothic。ページは 1280×720。

| 持つもの | 中身 |
| --- | --- |
| `tokens.css` | ページの枠、色、スタイルの上書き、表紙と章扉。値の正本 |
| `template.pptx` | PPTX のスライドマスタ。`make_template.py` が `tokens.css` と `art_*.png` から組み立てる。手で直さない |
| `make_template.py` | `template.pptx` を作るスクリプト。`tokens.css` を直したら流し直す |
| `art_cover.svg`、`art_divider.svg` | 表紙と章扉のイラスト（画面と PDF 用） |
| `art_cover.png`、`art_divider.png` | 同じイラストの PNG（2倍の解像度）。テンプレートの表紙と章扉のレイアウトに入る。SVG を直したら Chrome で描き直す |
| `pptx.json` | HTML の型とレイアウトの対応、PPTX の書体 |
| `fonts/` | Zen Maru Gothic（Regular、Bold）と、そのライセンス |
| `見本.html`、`見本画像/` | 同じお題（受発注業務改革の提案）で組んだ見本と、その画像。画像は `scripts/theme_preview.py` が作り、テーマの一覧と画面に出る。一覧のカードに出す本文のページに `data-card` を付ける |

## ページの枠

- タイトルは 26pt の標準の太さで、強調色の文字。上寄せで左揃え、1行に収める（全角で約34字まで）。罫線はない
- リード文の枠はない。本文のページには `nolead` を付け、主張はタイトルで言い切る
- 本文の領域は x=40、y=108 から、幅 1200、下端 686

## 色

| 役割 | `tokens.css` | 色 |
| --- | --- | --- |
| 強調（タイトル、施策、改善後、推奨） | `--accent` | `#6D4FC2`（紫） |
| 強調の補助色（グラデーションの明るい側） | `--accent-2` | `#8A6FD6` |
| 強調の薄い面、薄い線 | `--accent-soft`、`--accent-line` | `#F0ECFA`、`#C9BCEB` |
| 濃い強調の文字 | `--accent-ink` | `#4B2F95` |
| 課題 | `--alert` | `#D9480F`（朱色） |
| 文字、補足の文字 | `--text`、`--text-sub` | `#1F2933`、`#52606D` |
| 控えめ（現状、変わらない工程） | `--gray-1`〜`--gray-6` | 青みの灰 |

グラデーションは同じ色の濃淡だけで付ける（`--accent-2` から `--accent`、白から `--accent-soft`、白から `--alert-soft`）。違う色相をまぜない。PPTX では PowerPoint のグラデーションになる。

## スタイル

図形は `<div class="sh m-main">…</div>` のように、`.sh` と意味のクラスを書く。角は 10px で丸める。

| 意味 | クラス | 見た目 | 使う所 |
| --- | --- | --- | --- |
| 中立 | `m-base` | 淡い灰の面、枠なし | 原因、現状の説明 |
| 主役 | `m-main` | 紫の塗り、白い文字。グラデーションを重ねてよい | 施策、改善後 |
| 推奨・良い | `m-rec` | 淡い紫の面、濃い紫の文字 | 結論の帯、見出しの帯 |
| 課題 | `m-alert` | 淡い朱の面、朱の枠と文字 | 課題の円 |
| 課題の主役 | `m-alert-main` | 朱の塗り、白い文字 | 特に目立たせる課題 |
| 対象外 | `m-off` | 灰の面と灰の文字 | 変更のない工程 |

## 小さい形とアイコン

- 工程は、アイコンを入れた円（白から淡い紫のグラデーション、紫の枠）を、淡い線と小さな三角でつなぐ
- 課題は、数値を入れた円で示す。円の上部にアイコンを置く
- 箱には左にアイコンを置き、文字は左揃えにする。施策の箱のアイコンは白
- 枝分かれは、淡い紫の線（2px）と三角の矢じりで描く
- 見出しの横には、グラデーションの丸にアイコンを入れた札を置いてよい
- アイコンは線画（`data-icon-style="regular"`）を使う

## テーマが持つ部品

見本は `部品.html`（1ページに1つの形）。下の8つの形は `tokens.css` の「figure-kit」にあり、どのページでもそのまま使える。ページ単位の形は、部品.html の該当ページの `<style>` と本文を写し、id を替える。

| 部品 | 書き方 | 使う所 |
| --- | --- | --- |
| 丸の札 | `<span class="sf-bdg"><svg class="ic" data-icon="…" data-icon-style="regular"></svg></span>`。大きさは `style="--d:60px"`。`.lt`（白から淡い紫）、`.gr`（灰）、`.al`（朱） | 見出し、行、柱、カードの見出しの横 |
| 工程の円 | `<div class="sf-node"><svg class="ic" …></svg></div>`。変わらない工程は `.same` | 業務フロー、循環 |
| 数値の円 | `<div class="sf-ring al"><svg class="ic" …></svg><span>指標</span><b>数値</b></div>`。改善後や目標は `.ok` | 課題の数値、現状と目標の対 |
| カード | `<div class="sf-card">` と、見出しの `<h3 class="sf-h">`（丸の札と文字） | グラフ、段階ごとの作業 |
| 数値の札 | `<em class="sf-tag"><svg class="ic" …></svg><span>目標 月5件以下</span></em>` | カードの見出しの右上 |
| 結論の帯 | `<div class="sf-band"><svg class="ic" …></svg><span>…</span></div>` | 表や図の下の結論、枝分かれの上の問題 |
| 小さな三角 | 右向き `<i class="sf-tri"></i>`、下向き `<i class="sf-tri d"></i>` | 工程や段のあいだ |
| 現状と改善後の面 | `<div class="sf-pane now">`（淡い灰）、`<div class="sf-pane aft">`（淡い紫） | 現状と改善後を上下で比べる |

部品.html のページと、使う所:

| ページ | 形 | 使う所 |
| --- | --- | --- |
| p2 並列 | アイコンの円を見出しにした柱を横に並べ、細い線で区切る | 方針の柱、施策の全体像 |
| p3 並列 | 丸の札を付けた行を、左が淡い紫の面で縦に積む | 支援の範囲、検討の観点 |
| p4 順序 | 工程の円を淡い線と小さな三角でつなぎ、下に説明の面 | 業務の流れ |
| p5 順序 | 番号の円の道のりと、段階ごとのカード（作業と成果物） | 進め方、フェーズ |
| p6 枝分かれ | 問題の帯から課題の円、原因の箱、施策の塗りへ縦に下ろす | 課題、原因、施策のつながり |
| p7 集約と分岐 | 中心のグラデーションの円に、周りの丸の札から線を集める | データ基盤、関係者の整理 |
| p8 循環 | 円環に工程の円を置き、右に番号の行で各段を説明する | 改善のサイクル、運用の流れ |
| p9 囲みと区切り | 現状と改善後を灰と淡い紫の面で上下に分ける | 業務ごとの変化 |
| p10 強調 | 現状（朱）と目標（紫）の数値の円を対にする | 指標の目標 |
| p11 表 | 行頭にアイコンの列、推奨の行、下に結論の帯 | 案や製品の比較 |
| p12 グラフ | 白いカードに見出しの札と目標の札、灰の棒と強調の棒 | 推移、内訳 |
| p13 順序 | マスタスケジュール。分類ごとの淡い面、丸い端の棒、丸の札のマイルストーンと破線 | 全体の日程 |
| p14 囲みと区切り | 支援体制。会社ごとの面、人の札、チームのカード、窓口の破線 | 体制図 |

## 表

`<table class="tb">` で書く。見出しは塗らず、紫の太字と下の太い線。罫線は横だけ。推奨の行は `tr.t-pick`（淡い紫の面と枠、太字）、悪い数値は `.t-alert`。

行の見出しにアイコンを付けるときは、アイコンだけの列（`td` に丸の札）を分けて置き、見出しの `th` に `colspan="2"` を付ける。1つのセルにアイコンと文字を並べると、PPTX で崩れる。

## グラフ

白いカードに載せ、カードの上端に淡いグラデーションを付ける。見出しはアイコンの札と紫の文字。右上に目標や結論の数値の札を置いてよい。棒グラフは補助線と縦軸の目盛りを出さず、棒に数値を直接載せる。基本は灰で、見てほしい棒だけ `focus` で紫にする。

## 表紙と章扉

表紙は宛先、題名、日付、提案会社を書く。副題に標語を入れない。右のイラストはテーマが持つ。

```html
<section class="slide cover" id="cover" data-stage="作り込み">
<style>#cover .to{font-size:var(--fs-h);font-weight:400;color:var(--text-sub);margin-bottom:28px}#cover .s{font-size:var(--fs-body);line-height:1.7;margin-top:18px}</style>
<div class="ct"><div class="to">〇〇株式会社 御中</div><div class="m">資料の題名</div><hr><div class="s">2026年12月<br>提案会社の名前</div></div>
</section>
```

章扉は、章番号の円、章の名前、章の位置を示すアイコンの道のりを置く。道のりは章の数に合わせて `grid-template-columns` を変え、いまの章に `class="on"` を付ける。

```html
<section class="slide divider" id="ch1" data-stage="作り込み">
<div class="chno">01</div>
<h2 class="title">現状と課題</h2>
<div class="trk"><span class="on"><i class="nd"><svg class="ic" data-icon="search" data-icon-style="regular"></svg></i><b>現状と課題</b></span><span><i class="nd"><svg class="ic" data-icon="lightbulb" data-icon-style="regular"></svg></i><b>施策案の比較</b></span><span><i class="nd"><svg class="ic" data-icon="data_trending" data-icon-style="regular"></svg></i><b>導入効果</b></span></div>
</section>
```

## 書体

Zen Maru Gothic（SIL Open Font License。`fonts/OFL.txt`）。PPTX で同じ見た目にするには、開く PC にこの書体が入っている必要がある。
