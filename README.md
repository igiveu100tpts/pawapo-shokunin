# パワポ職人（pawapo-shokunin）

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)

Claude Code や Codex などの AI エージェントと対話しながら、**実務でそのまま出せる PowerPoint（`.pptx`）・PDF** を作るオープンソースのスライドエディター型スキルです。

- **専用ブラウザ画面**で「概要・一覧・1 枚」を見ながら部分修正＆文字の直接編集
- **ヘッドレスブラウザ実測**で、表・グラフ・図解まで編集可能な PowerPoint 図形として書き出し
- **自社 PowerPoint テンプレート（`.pptx` / `.potx`）対応**＋デザインテーマ 4 種・完成済みスライド見本 48 ページを MIT ライセンスで全同梱

![専用ブラウザ画面でのプレビューと直接編集](./docs/images/demo_edit.gif)

### 出力イメージ（付属デザインテーマの切り替え）

同じ架空の提案資料を、付属のデザインテーマ別に書き出した例です。別のお題（9 ページの問い合わせ対応改善提案）では、初版 9 分 53 秒・確認と手直し 4 件込みで約 14 分で仕上がりました。

![付属デザインテーマによる出力例](./docs/images/themes_compare.png)

- **技術・設計の詳しい解説（Zenn）**: https://zenn.dev/igiveu100tpts/articles/f5186ee0bf807f
- **実務での使いどころ（note）**: https://note.com/igiveu100tpts/n/n11a871c781df

## 動作環境

- **OS**: macOS / Windows
- **必須ソフト**:
  - **Python 3.9 以上**
  - **Google Chrome** または **Microsoft Edge**（画面の縮小図撮影、PDF・PPTX 書き出し時のレイアウト計測に使用）
  - **git**（取得と更新に使用）
- **対応 AI エージェント**: Claude Code、OpenAI Codex（そのほか、`SKILL.md` 形式のスキルフォルダを読み込めるエージェントでも `skill/` をリンクして利用可能）

## セットアップ（3行で導入）

ターミナル（Windows は PowerShell）で次のコマンドを実行します。

```sh
git clone https://github.com/igiveu100tpts/pawapo-shokunin.git ~/pawapo-shokunin
python3 ~/pawapo-shokunin/skill/scripts/setup_skill.py
```

※ Windows では `~/pawapo-shokunin` を `%USERPROFILE%\pawapo-shokunin`、`python3` を `python` に読み替えてください。

AI エージェントにそのまま任せる場合は、Claude Code または Codex に次の1文を送るだけでも導入できます。

> https://github.com/igiveu100tpts/pawapo-shokunin を `~/pawapo-shokunin` に clone して、`README.md` の手順どおりセットアップして

### セットアップで行われること

`setup_skill.py` は標準ライブラリだけで起動し、普段使っている Python 環境を汚さずに次を整えます。何度実行しても安全で、既存の別ファイルを上書きしません。

1. Python・git・ブラウザ（Chrome / Edge）の確認（不足があれば導入コマンドを案内して停止）
2. 専用の仮想環境（`~/.pawapo-shokunin/venv`）の作成と依存ライブラリの導入
3. 手元にある AI エージェントへのスキル登録（`~/pawapo-shokunin/skill` へのシンボリックリンク／Windows ジャンクション）
4. テーマ同梱フォント（BIZ UDPゴシック、IBM Plex Sans JP、Zen Maru Gothic）のユーザーフォントフォルダへの導入（Mac・Windows）
5. PDF・PPTX の試験書き出しによる動作確認と、ブラウザでの使い方ガイド表示

確認だけを行うときは `--check`、最後にブラウザを開かないときは `--no-open`、登録先を指定するときは `--agent claude` / `--agent codex` を付けます。

| AI エージェント | 自動登録先 | 呼び出し方 |
| --- | --- | --- |
| Claude Code | `~/.claude/skills/pawapo-shokunin`（`CLAUDE_CONFIG_DIR` 設定時はその配下） | `/pawapo-shokunin` または自然文で依頼 |
| Codex | `~/.codex/skills/pawapo-shokunin`（`CODEX_HOME` 設定時はその配下） | `$pawapo-shokunin` または自然文で依頼 |
| その他のスキル対応ツール | 各ツールの `skills/` 配下に `~/pawapo-shokunin/skill` へのリンクを手動作成 | 各ツールの仕様に準拠 |

セットアップ後に AI エージェントを開き直し、「〇〇の提案スライドを作りたい」「この資料からスライドを作って」と頼むと作業が始まります。

## フォルダ構成とカスタマイズの仕組み

本スキルは、更新で入れ替わる「スキル本体」と、手元に残る「パーソナルフォルダ」を分離しています。**`skill/` の中は直接編集しないでください**（`git pull` 時に競合します）。

- `skill/`: スキル本体（`SKILL.md`、5ステップの手順、標準の基本ルール、シーン別ルール、デザインテーマ4種、部品・ストック、スクリプト群）
- `~/.pawapo-shokunin/`（Windows は `%USERPROFILE%\.pawapo-shokunin\`）: パーソナルフォルダ。自分で追加・調整したルールや素材、設定を置きます。スキル本体より優先して読み込まれ、スキルを更新しても消えません。
  - **メッセージング基本ルール**（`rules/messaging/<名前>/`）・**デザイン基本ルール**（`rules/design/<名前>/`）: 標準ルールの上書きや、自社・個人用のルールセット追加
  - **シーン別ルール**（`presets/content/<名前>.md`）: 提案・定例・研修など場面ごとの方針
  - **デザインテーマ**（`themes/<名前>/`）: 自社 PowerPoint テンプレート（`.pptx` / `.potx`）から取り込んだ専用テーマ
  - **ストック**（`library/ストック/ストック.html`）・**アイコン**（`icons/<名前>/`）: 再利用する完成ページや自社ロゴ等
- `VERSION` / `リリースの記録.md`: バージョン番号と変更履歴
- `LICENSE` / `skill/LICENSE.md`: MIT ライセンス（第三者素材のライセンスは `skill/docs/第三者のライセンス.md`）

よく使う作業フォルダが決まっている場合は、`~/.pawapo-shokunin/設定.json` に `{"roots": ["~/仕事/資料"]}` と書いておくと、確認用サーバーが常にその配下のスライドを探します。

## チーム・会社でルールやテーマを共有する

複数のメンバーで自社テーマ、基本ルール、シーン別ルール、ストック、アイコンを共有したい場合は、共有用のフォルダ（Git リポジトリや SharePoint / OneDrive 同期フォルダ）を1つ用意し、`~/.pawapo-shokunin/設定.json` で接続します。

```json
{"library": "~/slide-library", "id": "yamada"}
```

- `全社/` に置いたテーマやルールはメンバー全員に「チーム（全社）」として共有されます。
- 手元で作ったストックやルールは、AI に「チームに共有して」と頼むと、機密・個人情報の事前チェック（`check_share.py`）を通したうえで `個人/<自分のID>/` に共有されます。
- 自社の PowerPoint テンプレートからテーマを作る手順は `skill/docs/手引き_会社のテーマの取り込み.md`、置き場所と優先順位の詳細は `skill/docs/持ち物と置き場所.md` を参照してください。

## 更新方法

AI エージェントに「パワポ職人を更新して」と伝えるか、次のコマンドを実行します。

```sh
cd ~/pawapo-shokunin
git pull
python3 skill/scripts/setup_skill.py --no-open
```

もし誤って `skill/` 配下を編集して `git pull` が止まった場合は、必要な変更を `~/.pawapo-shokunin/` に退避してから `git checkout -- skill` で戻し、再度 `git pull` してください。

## Issue・Pull Request とサポート方針

- 使い方に迷ったときは、まず確認用画面の「ヘルプ」または「スキル本体」タブを見るか、AI エージェントに直接質問してください。
- 不具合報告や改善提案は GitHub の Issue / Pull Request で受け付けています。**公開リポジトリのため、社名・顧客名・実データ・秘密情報は絶対に含めないでください。**
- **Issue / Pull Request への対応はベストエフォートで行っており、個別の回答・修正・サポート保証は行っていません。**

## ライセンス

[MIT License](./LICENSE)（同梱フォント・アイコン等の第三者ライセンスは [`skill/docs/第三者のライセンス.md`](./skill/docs/第三者のライセンス.md) を参照）

---

### 法人導入・自社テンプレート組み込みのご相談

「OSS を試して手応えはあったが、自社の PowerPoint テンプレートへの組み込みや、チームで使い回す仕組みづくりまで手が回らない」という企業様向けに、個別の導入支援を行っています。

- **自社専用 AIスライド環境 構築パック**（目安: 2〜3週間／個別見積もり）
  - 自社の PowerPoint テンプレートからの専用デザインテーマ作成（1種）
  - よく使う自社スライドのひな形化（10〜20ページ）
  - 自社テーマやひな形をチームで共有する仕組み（SharePoint / Git 等）の設計・導入手順書
  - 使い方ガイド＋オンラインQA（60分×1回 または チャット2週間）
  - ※費用は要件・規模に応じて商談時にご案内します。
- スライド以外の業務（議事録・リサーチ・定例報告など）の AI エージェント化・スポット相談も承っています。

まずは現状の環境と課題を伺う無料ヒアリングから対応します（着手時期はご相談のうえ調整）。
👉 [法人導入のご相談フォーム](https://forms.gle/32gQNohopMzSjhQf7)
