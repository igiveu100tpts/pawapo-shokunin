"""スライドに部品の見た目（CSS）を写す。写したスライドは、スキルの部品が変わっても見た目が変わらない（2026-11-20。SLD-053）。

    python3 embed_parts.py <スライド.html> [<スライド.html> ...]           # 写す（写しがあれば、今の部品で置き換える）
    python3 embed_parts.py --check <スライド.html> ...                  # 写しが今の部品と違うかを表示するだけ
    python3 embed_parts.py --remove <スライド.html> ...                 # 写しを外し、スキルの部品を毎回読む形に戻す

写すもの: 確認用の画面がスライドに読ませている部品の CSS を、今と同じ順につなげたもの。
  1. library/parts.css（手元の置き場所、全社、自分の段の parts.css をつなげたもの）
  2. 他の人の部品（クラス名の頭の ID から。引き継いだスライドだけ）
  3. library/sketches.css（ラフと図の当たり）
  4. スライドのテーマの parts.css（テーマだけの部品）
写さないもの: ページの枠（assets/deck.css）とテーマの値（tokens.css）。これは今どおり毎回読む。
2026-11-20 から、new_deck.py で作るスライドは旧部品（1、2、4）を写さず、3 と、アイコンとデータの図（library/kit.css）だけを写す（写しに data-kit="2" が付く）。
このスクリプトは、今の写しに合わせてかけ直す（data-kit のあるスライドには旧部品を入れない）。
写した CSS は、deck.css を読む <link> の直後の <style data-parts> に入る。deck.js はこれを見つけると、
1〜4 を読まずに tokens.css だけを読む。部品の既定の値（parts.css の :root）は :where(:root) に変えて、
テーマの値（tokens.css の :root）が読む順に関係なく勝つようにする。

部品見本、手本ページ、作例は、部品と一緒に直すので写さない。
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from serve import LIBRARY, default_theme, people_css, theme_dir, tier_parts_css  # noqa: E402

LINK = re.compile(r'<link rel="stylesheet" href="[^"]*/_assets/deck\.css">\n?')
BLOCK = re.compile(r'<style data-parts[^>]*>.*?</style>\n?', re.S)


def theme_of(text):
    m = re.search(r"<dt>\s*(?:テーマ|デザイン)\s*</dt>\s*<dd>(.*?)</dd>", text, re.S)
    name = re.sub(r"<[^>]+>", "", m.group(1)).strip() if m else ""
    return name.splitlines()[0].strip() if name else default_theme()


def weak_root(css):
    """セレクタの :root を :where(:root) にする（優先度を0にして、テーマの値に負けるようにする）。"""
    return re.sub(r'(^|[},\s]):root(?=\s*[{,])', r'\1:where(:root)', css)


def parts_css(deck, text, kit=False):
    name = theme_of(text)
    d = theme_dir(name)
    if not d:
        raise SystemExit(f"{deck}: テーマ「{name}」が見つからない")
    if kit:  # 新しい持ち方のスライド: 旧部品を写さず、ラフと図の当たりだけを写す（docs/設計_デザインの持ち方.md）
        body = (f"/* ---- ラフと図の当たり（library/sketches.css） ---- */\n{(LIBRARY / 'sketches.css').read_text(encoding='utf-8').strip()}\n"
                f"/* ---- アイコンとデータの図（library/kit.css） ---- */\n{(LIBRARY / 'kit.css').read_text(encoding='utf-8').strip()}\n")
        return name, re.sub(r"/\*.*?\*/", lambda m: m.group(0).replace("<", "＜"), body, flags=re.S)
    chunks = [("部品（library/parts.css と各段の parts.css）", weak_root(tier_parts_css())),
              ("他の人の部品", people_css(str(deck))),
              ("ラフと図の当たり（library/sketches.css）", (LIBRARY / "sketches.css").read_text(encoding="utf-8")),
              (f"テーマ「{name}」だけの部品（parts.css）", (d / "parts.css").read_text(encoding="utf-8") if (d / "parts.css").is_file() else "")]
    body = "".join(f"/* ---- {k} ---- */\n{v.strip()}\n" for k, v in chunks if v.strip())
    # 注記の中の「<style>」などの文字が、スライドの <style> を探す道具（check_deck.py など）を惑わさないように、注記の < を全角にする
    body = re.sub(r"/\*.*?\*/", lambda m: m.group(0).replace("<", "＜"), body, flags=re.S)
    return name, body


def block_of(name, body, kit=False):
    if kit:
        head = (f"/* ラフと図の当たり、アイコン、データの図の写し（scripts/embed_parts.py が書く。テーマ「{name}」）。手で直さない。"
                "旧部品（library/parts.css）は入れていない。見た目はテーマのスタイル（.sh、.m-*、.tb）と、スライド全体や個別のページの style 要素で書く */\n")
        return f'<style data-parts="{name}" data-kit="2">\n{head}{body}</style>\n'
    head = (f"/* 部品の写し（scripts/embed_parts.py が書く。テーマ「{name}」）。手で直さない。"
            "部品の新しい見た目を入れるときは embed_parts.py をかけ直す。このスライド全体に使う見た目は、この下の style 要素に書く */\n")
    return f'<style data-parts="{name}">\n{head}{body}</style>\n'


def is_kit(text):
    """新しい持ち方のスライドか（写しに data-kit がある）。"""
    m = BLOCK.search(text)
    return bool(m and "data-kit" in m.group(0).split(">", 1)[0])


def embed(deck, text, kit=None):
    """スライドの HTML に部品の写しを入れて返す（写しがあれば置き換える）。deck.css を読んでいなければ None。
    kit=True は新しい持ち方（旧部品を写さない）。None のときは、今の写しに合わせる（写しがなければ旧部品を写す）。"""
    m = LINK.search(text)
    if not m:
        return None
    if kit is None:
        kit = is_kit(text)
    name, body = parts_css(deck, text, kit)
    new = block_of(name, body, kit)
    old = BLOCK.search(text)
    if old:
        return text[:old.start()] + new + text[old.end():]
    link = m.group(0) if m.group(0).endswith("\n") else m.group(0) + "\n"
    return text[:m.start()] + link + new + text[m.end():]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("decks", nargs="+")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true")
    g.add_argument("--remove", action="store_true")
    a = ap.parse_args()
    bad = 0
    for p in a.decks:
        deck = Path(p).resolve()
        text = deck.read_text(encoding="utf-8")
        old = BLOCK.search(text)
        if a.remove:
            if old:
                deck.write_text(BLOCK.sub("", text, count=1), encoding="utf-8")
                print(f"外した: {p}")
            else:
                print(f"写しなし: {p}")
            continue
        if not LINK.search(text):
            print(f"とばした（deck.css を読んでいない）: {p}")
            bad += 1
            continue
        out = embed(deck, text)
        if a.check:
            now = BLOCK.search(out).group(0)
            state = "写しなし" if not old else ("今の部品と同じ" if old.group(0) == now else "今の部品と違う")
            print(f"{state}: {p}")
            continue
        deck.write_text(out, encoding="utf-8")
        print(f"{'置き換えた' if old else '写した'}: {p}（{len(BLOCK.search(out).group(0).encode()) // 1024} KB）")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
