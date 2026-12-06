"""新しいスライドを作る。

    python3 new_deck.py <出力.html> --name スライド名 [--purpose 目的] [--project プロジェクト] [--content 伝え方] [--theme テーマ]
                        [--messaging-rule メッセージングの基本ルール] [--design-rule デザインの基本ルール]
    python3 new_deck.py <出力.html> --name スライド名 --from <元のスライド.html>

--from を付けると、元のスライドを丸ごと写して名前を変え、「手本」に元のスライドを書く（定例の次の回、似たスライド）。
基本ルールは、既定（空）でないときだけ欄「メッセージングルール」「デザインルール」に書く。
プロジェクトは --project がなければ元のスライドのものを引き継ぐ（古い --series も --project として受ける）。出力先にファイルがあれば止まる。
"""
import argparse
import html
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from serve import default_theme, rule_names, theme_dir  # noqa: E402
from embed_parts import BLOCK, embed  # noqa: E402

SKILL = Path(__file__).resolve().parent.parent

# Windows のコンソールやパイプでも日本語が化けないように、出力を UTF-8 にそろえる
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


def set_field(src, key, value):
    pat = re.compile(rf"(<dt>{re.escape(key)}</dt>\s*<dd>)(.*?)(</dd>)", re.S)
    if pat.search(src):
        return pat.sub(lambda m: m.group(1) + value + m.group(3), src, count=1)
    return src.replace("</dl>", f"  <dt>{key}</dt><dd>{value}</dd>\n  </dl>", 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--name", required=True)
    ap.add_argument("--purpose", default="")
    ap.add_argument("--project", "--series", dest="project")
    ap.add_argument("--content")
    ap.add_argument("--theme", "--design", dest="design")
    ap.add_argument("--messaging-rule", dest="rule_msg", help="メッセージングの基本ルールの組の名前（空なら既定）")
    ap.add_argument("--design-rule", dest="rule_design", help="デザインの基本ルールの組の名前（空なら既定）")
    ap.add_argument("--from", dest="src")
    a = ap.parse_args()

    out = Path(a.out).resolve()
    if out.exists():
        sys.exit(f"すでにある: {out}")
    if not a.src and not theme_dir(a.design or default_theme()):
        sys.exit("使えるテーマが見つからない。会社のライブラリを使っているなら、OneDrive の同期と設定（README の「会社のライブラリを使う」）を確かめる。"
                 if not a.design else f"テーマ「{a.design}」が見つからない。画面の「テーマ」で名前を確かめる。")
    for kind, val in (("rules_msg", a.rule_msg), ("rules_design", a.rule_design)):
        if val and val not in rule_names(kind):
            sys.exit(f"基本ルール「{val}」が見つからない。画面の「基本ルール」で名前を確かめる。")
    name = html.escape(a.name)
    if a.src:
        src_path = Path(a.src).resolve()
        src = src_path.read_text(encoding="utf-8")
        src = re.sub(r'(<h1 class="deck-name">)(.*?)(</h1>)', lambda m: m.group(1) + name + m.group(3), src, count=1, flags=re.S)
        src = re.sub(r"<title>.*?</title>", f"<title>{name}</title>", src, count=1, flags=re.S)
        src = set_field(src, "手本", html.escape(os.path.relpath(src_path, out.parent)))
        if a.project is not None:
            src = set_field(src, "プロジェクト", html.escape(a.project))
        if a.purpose:
            src = set_field(src, "目的", html.escape(a.purpose))
        for key, val in (("伝え方", a.content), ("テーマ", a.design)):
            if val is not None:
                src = set_field(src, key, html.escape(val))
    else:
        src = (SKILL / "assets" / "template.html").read_text(encoding="utf-8")
        src = (src.replace("{{name}}", name).replace("{{purpose}}", html.escape(a.purpose))
               .replace("{{project}}", html.escape(a.project or ""))
               .replace("{{content}}", html.escape(a.content or "基本")).replace("{{design}}", html.escape(a.design or default_theme())))
    for key, val in (("メッセージングルール", a.rule_msg), ("デザインルール", a.rule_design)):
        if val is not None:
            src = set_field(src, key, html.escape(val))
    # 部品の見た目をスライドに写す（スキルの部品が変わっても、このスライドの見た目は変わらない）。
    # --from で元のスライドに写しがあり、テーマを変えないなら、元の写しをそのまま使う（元のスライドと同じ見た目にする）
    # ひな形から作るスライドは、旧部品を写さない（見た目はテーマのスタイルと、スライド全体や個別のページの <style> で書く。2026-11-20）。
    # --from で作るスライドは、元のスライドの部品の持ち方に合わせる
    if not (a.src and BLOCK.search(src) and a.design is None):
        src = embed(out, src, kit=None if a.src else True) or src
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:  # write_text の newline は 3.10 から
        f.write(src)
    print(out)


if __name__ == "__main__":
    main()
