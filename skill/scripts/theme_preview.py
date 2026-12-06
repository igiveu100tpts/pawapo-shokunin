"""テーマの見本（themes/<名前>/見本.html）の全ページを画像にして、テーマの画面に出す。

    python3 theme_preview.py <テーマの名前> [...]     # 名前を並べると、まとめて作る
    python3 theme_preview.py --all                    # 一覧に出るすべてのテーマ（見本.html があるもの）
    python3 theme_preview.py <テーマの名前> --parts   # 部品（library/部品/部品.html）をそのテーマで描いた画像も作る

- 出力はテーマのフォルダの 見本画像/。ページごとの JPEG（NN.jpg、幅 960px）と、一覧.json（ページの並びと、一覧のカードに出す3枚）
- カードに出す3枚は、最初のページ（表紙）と、見本.html で data-card を付けたページ（先頭から2つ）。
  付けていなければ、表紙と章扉を除いた最初の2ページ
- 見本.html を直したら、これを流し直す。テーマの画面は 見本画像/一覧.json を読む
- --parts を付けると、部品を撮って 見本画像/部品/ に置く（テーマの画面の「部品」に出る）。テーマのフォルダに 部品.html
  （そのテーマ固有の形の見本）があればそれを、なければ library の部品の見本をそのテーマに替えて撮る。
  一度付けたテーマは、付けずに流しても部品を撮り直す。やめるときは 見本画像/部品/ を消す
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import use_venv  # noqa: E402
use_venv.ensure()
from PIL import Image  # noqa: E402
from serve import theme_dir, theme_names  # noqa: E402

HERE = Path(__file__).resolve().parent
PARTS = HERE.parent / "library" / "部品" / "部品.html"
OUT = "見本画像"
WIDTH = 960


def pages(deck):
    """見本のページ（id、表紙か章扉か、data-card、タイトル）を並び順で返す。"""
    text = re.sub(r"<!--.*?-->", "", deck.read_text(encoding="utf-8"), flags=re.S)  # 書き方の例のコメントを拾わない
    out = []
    for m in re.finditer(r'<section\s+([^>]*\bclass="slide\b[^"]*"[^>]*)>(.*?)</section>', text, re.S):
        attrs, body = m.group(1), m.group(2)
        pid = re.search(r'\bid="([^"]+)"', attrs)
        if not pid:
            continue
        cls = re.search(r'class="([^"]*)"', attrs).group(1).split()
        title = re.search(r'<h2 class="title">(.*?)</h2>|<div class="m">(.*?)</div>', body, re.S)
        title = re.sub(r"<[^>]+>", "", next((g for g in title.groups() if g), "")) if title else ""
        out.append({"id": pid.group(1), "cover": "cover" in cls, "divider": "divider" in cls,
                    "card": "data-card" in attrs, "title": title.strip()})
    return out


def shoot(deck, ps, out, prefix=""):
    """ページを撮って、幅 WIDTH の JPEG にする。撮れたページの一覧を返す。"""
    with tempfile.TemporaryDirectory() as tmp:
        r = subprocess.run([sys.executable, str(HERE / "shot.py"), str(deck), *[p["id"] for p in ps], "--out", tmp],
                           capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"{deck.name}: 撮れなかった\n{r.stderr[-800:]}")
        listed = []
        for i, p in enumerate(ps, 1):
            src = Path(tmp) / f"{p['id']}.png"
            if not src.is_file():
                continue
            im = Image.open(src).convert("RGB")
            im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
            f = f"{i:02d}.jpg"
            im.save(out / f, "JPEG", quality=85, optimize=True)
            listed.append({**p, "file": prefix + f})
    return listed


def parts_of(d):
    """テーマの部品を撮る。テーマ固有の 部品.html があればそれを撮り、なければ library の部品の見本を、
    テーマの欄だけ替えた写しで撮る（写しは部品の見本と同じフォルダに一時的に置き、撮ったら消す）。"""
    out = d / OUT / "部品"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*.jpg"):
        f.unlink()
    own = d / "部品.html"
    if own.is_file():
        return shoot(own, [p for p in pages(own) if not p["cover"]], out, "部品/"), True
    text = PARTS.read_text(encoding="utf-8")
    text, n = re.subn(r"(<dt>テーマ</dt>\s*<dd>)[^<]*(</dd>)", lambda m: m.group(1) + d.name + m.group(2), text, count=1)
    if not n:
        sys.exit("部品の見本に「テーマ」の欄がない")
    tmp = PARTS.with_name(f".部品_{d.name}.html")
    tmp.write_text(text, encoding="utf-8")
    try:
        ps = [p for p in pages(tmp) if not p["cover"]]
        return shoot(tmp, ps, out, "部品/"), False
    finally:
        tmp.unlink(missing_ok=True)


def build(name, with_parts=False):
    d = theme_dir(name)
    if not d:
        sys.exit(f"テーマ「{name}」が見つからない")
    deck = d / "見本.html"
    if not deck.is_file():
        print(f"{d.name}: 見本.html がないので作らない")
        return
    ps = pages(deck)
    out = d / OUT
    out.mkdir(exist_ok=True)
    for f in out.glob("*.jpg"):
        f.unlink()
    listed = shoot(deck, ps, out)
    parts, own = parts_of(d) if with_parts or (out / "部品").is_dir() else ([], False)
    marked = [p["file"] for p in listed if p["card"]]
    body = [p["file"] for p in listed if not p["cover"] and not p["divider"]]
    card = listed[:1] and [listed[0]["file"]] + (marked or body)[:2]
    (out / "一覧.json").write_text(json.dumps({"pages": [{"file": p["file"], "id": p["id"], "title": p["title"]} for p in listed],
                                               "card": card,
                                               "parts": [{"file": p["file"], "id": p["id"], "title": p["title"]} for p in parts],
                                               "parts_own": own},
                                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{d.name}: {len(listed)} ページ（カード {', '.join(card)}）{f'、部品 {len(parts)} ページ' if parts else ''} → {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--parts", action="store_true", help="部品の見本もそのテーマで撮る")
    a = ap.parse_args()
    names = theme_names() if a.all else a.names
    if not names:
        ap.error("テーマの名前か --all を指定する")
    for n in names:
        build(n, a.parts)


if __name__ == "__main__":
    main()
