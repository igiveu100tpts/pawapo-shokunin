# 同梱のアイコン

- fluent/: Fluent UI System Icons（Microsoft、MIT ライセンス。全文は fluent/LICENSE）。入手先は https://github.com/microsoft/fluentui-system-icons
- @fluentui/svg-icons 1.1.345 の icons/ から、名前と形（filled、regular）ごとに大きさを1つだけ選んで写した（2026-11-17）。24 を優先し、ないものは 20、28、32、48、16、12 の順。LTR、RTL と言語ごとの変種は入れていない
- ここは標準の段のアイコンのフォルダ。serve.py と PPTX の書き出しは、自分、全社、手元（`~/.pawapo-shokunin/icons/`）、ここ、`~/icons/`（環境変数 `SLIDES_ICONS` で変えられる）の順に探す（`docs/持ち物と置き場所.md`）。ほかのアイコン集は、各自の `~/icons/` に置ける（`library/アイコン.md`）
