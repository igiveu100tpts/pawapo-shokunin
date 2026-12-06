# 手引き: Windows で使うとき

- 作成日: 2026-11-10
- 読むとき: Windows で使うとき。毎回は読まない

- `python3` は Microsoft Store の案内が出るだけで動かないことがあるので、スキルの文書（SKILL.md、`steps/`、`docs/`）の `python3` はすべて `python` に読み替える（launch.json の `runtimeExecutable` も `python`）。
- `<このスキル>` は、リンク（`~/.claude/skills/pawapo-shokunin`）ではなく実体のパス（`<リポジトリ>/skill`）を書く。ほかの場所のスライドは `--root`、`SLIDES_ROOTS`、手元の置き場所の `設定.json` の `"roots"` で足す（SKILL.md の「確認用の画面」）。探すフォルダが別のドライブにまたがるときは、最初のフォルダと同じドライブのものだけを使う。
- Fluent のアイコンはスキルに同梱しているので、設定は要らない。ほかのアイコン集の `~/icons` は `%USERPROFILE%\icons`。手元のアイコン置き場をジャンクションでつなぐか、環境変数 `SLIDES_ICONS` で場所を指定する。Fluent は大きさ付きの名前（`person_24_filled.svg`）でも、大きさを外した形（`fluent/person.svg`、`fluent_regular/person.svg`）でも読める。
- PDF の書き出しと点検は、Chrome がなければ Edge を使う（Windows には Edge が入っている）。
- 画面のダークモードは、Windows の「設定 > 個人用設定 > 色 > 既定のアプリ モード」に従う（Chrome と Edge のどちらでも）。コントラスト テーマ（ハイコントラスト）を使っていても、ページ内、縮小図、PDF は色を置き換えさせず、元の色で出す。
