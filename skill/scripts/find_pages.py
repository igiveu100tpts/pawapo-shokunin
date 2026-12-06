"""写して使うストックと部品を、優先する順に探す。

    python3 find_pages.py [--theme テーマ] [語 ...]     # 一覧。語を渡すと、名前と説明に当たるものだけを出す
    python3 find_pages.py [--theme テーマ] --show <id>  # そのページの HTML とメモを出す
    python3 find_pages.py --hidden [語 ...]              # 配る側が出さないと決めた付属のストックも探す

探す順: 選んだテーマに付属のストックと部品（<テーマ>/ストック.html、<テーマ>/部品.html）、
持ち主の段のストック（パーソナル、全社）、スキルに付属のストックと部品。
--theme を省くと、既定のテーマを使う。
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from serve import LIBRARY, default_theme, hide_default_stock, page_list, theme_dir, theme_size, tiers  # noqa: E402
from tiers import DEFAULT  # noqa: E402


def sources(theme, hidden=False):
    """(種類, 持ち主の札, ファイル) を優先する順に返す。"""
    out, seen = [], set()

    def add(kind, owner, path):
        if path and path.is_file() and path.resolve() not in seen:
            seen.add(path.resolve())
            out.append((kind, owner, path))

    d = theme_dir(theme)
    if d:
        add("ストック", f"テーマ:{theme}", d / "ストック.html")
        add("部品", f"テーマ:{theme}", d / "部品.html")
    steps = tiers()
    for t in steps:
        if t.label != DEFAULT:
            add("ストック", t.label, t.path("stock"))
    for t in steps:
        if t.label == DEFAULT and (hidden or not hide_default_stock()):  # 配る側が付属のストックを出さないと決めていれば、探さない
            add("ストック", t.label, t.path("stock"))
    add("部品", DEFAULT, LIBRARY / "部品" / "部品.html")
    return out


def frame(theme):
    """写す先のテーマの枠を、1行の説明にする。"""
    d = theme_dir(theme)
    try:
        css = re.sub(r"/\*.*?\*/", "", (d / "tokens.css").read_text(encoding="utf-8"), flags=re.S)
    except (OSError, TypeError):
        return ""
    val = lambda n, x=0: int(float((re.findall(rf"(?<![\w-]){n}\s*:\s*([\d.]+)px", css) or [x])[-1]))
    w, h = theme_size(theme)
    lead = val("--lead-h")
    return (f"写す先の枠（テーマ {theme}）: ページ {w}x{h}、本文 幅{val('--frame-w')} 高さ{val('--body-b') - val('--body-y')}、"
            + (f"リード文の枠 高さ{lead}" if lead else "リード文の枠なし（nolead を付ける）") + "。このページは 1280x720、本文 1234x525 で作ってあるので、合わせて組み直す")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("words", nargs="*")
    ap.add_argument("--theme")
    ap.add_argument("--show")
    ap.add_argument("--hidden", action="store_true", help="配る側が出さないと決めた付属のストックも探す（会社のテーマで作り直すときに使う）")
    a = ap.parse_args()
    theme = a.theme or default_theme() or "コンサル・ミニマル・ブルー"
    if a.theme and not theme_dir(a.theme):
        sys.exit(f"テーマが見つからない: {a.theme}")
    found = False
    for kind, owner, path in sources(theme, a.hidden):
        for p in page_list(path):
            if p["id"] == "cover":
                continue
            if a.show:
                if p["id"] == a.show:
                    print(f"<!-- {frame(theme)} -->\n<!-- {kind} [{owner}] {path} -->\n{p['html']}")
                    if p.get("memo"):
                        print("\n<!-- メモ（写す前に読む） -->\n" + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", p["memo"])).strip())
                    return
                continue
            text = " ".join((p["id"], p["chapter"], p["title"], p["aim"]))
            if a.words and not any(w.lower() in text.lower() for w in a.words):
                continue
            found = True
            print(f"{kind} [{owner}] {p['id']} | {p['chapter']} | {p['title']} | {p['aim'][:70]}")
    if a.show:
        sys.exit(f"ページが見つからない: {a.show}")
    if not found:
        print("当たるものがない")


if __name__ == "__main__":
    main()
