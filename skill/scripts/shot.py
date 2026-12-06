"""ページを PNG に撮る。見せる前に自分で見るときと、素材ページを画像にして別のページに貼るときに使う。

    python3 shot.py <スライド.html> <ページの id か番号> [--memo] [--out 出力.png]
    python3 shot.py <スライド.html> <id> <id> ... [--memo] [--out 出力のフォルダ]   # 複数のページを1回で

- ページは id（推奨）か、スライドのファイルの中の順番（1始まり。案と素材ページも数える）で指定する。
- 既定では指定したページだけをテーマのページの大きさで撮る（印刷用の表示。仮の印、ねらい、メモは出ない）。
- --memo を付けると、1枚表示の画面（ページの下に、ねらい、メモ、部品のメモが出る）を撮る。
- 出力の既定は、スライドと同じフォルダの img/<id か番号>.png。見せる前の確認なら --out で作業用のフォルダに出す。
  ページを2つ以上並べたときは、--out はフォルダになり、<id か番号>.png で撮る（ページをまたぐ直しの確かめに使う）。
ヘッドレスの Chrome（なければ Edge）を使う。サーバーは不要（一時的に立てる）。
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import use_venv  # noqa: E402
if "--memo" in sys.argv:  # 切り抜きに Pillow を使う
    use_venv.ensure()
from serve import deck_size, make_handler, root_for  # noqa: E402
from export_pdf import browser  # noqa: E402

BG = (0xF5, 0xF3, 0xF0)  # 閲覧画面の地の色（deck.css の --ui-bg）


def crop(png):
    """--memo のとき、画面の地の色だけの余白を切り落とす。Pillow がなければそのまま。"""
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return
    img = Image.open(png).convert("RGB")
    box = ImageChops.difference(img, Image.new("RGB", img.size, BG)).getbbox()
    if box:
        pad = 16
        img.crop((max(0, box[0] - pad), max(0, box[1] - pad), min(img.width, box[2] + pad),
                  min(img.height, box[3] + pad))).save(png)


def shoot(deck, page, memo, out):
    by_num = page.isdigit()
    out.parent.mkdir(parents=True, exist_ok=True)
    root = root_for(deck)
    rel = deck.relative_to(root).as_posix()
    if memo:
        style = "#bar{display:none!important}#view{padding:20px 28px!important}"
    else:
        target = f":nth-of-type({int(page)})" if by_num else '[id="' + page.replace("\\", "\\\\").replace('"', '\\"') + '"]'  # 数字で始まる id も書ける形
        style = f"section.slide:not({target}){{display:none!important}}"

    base = make_handler(root)

    class Handler(base):
        def send(self, code, body, ctype):
            if urlparse(self.path).path == "/deck/" + quote(rel) and ctype.startswith("text/html"):
                text = body.decode("utf-8") if isinstance(body, bytes) else body
                body = text.replace("</head>", f"<style>{style}</style></head>", 1)
            return super().send(code, body, ctype)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/deck/{quote(rel)}"
    url += f"#{quote(page)}" if memo else "?print&material"
    pw, ph = deck_size(deck)
    size = f"{pw + 56},1600" if memo else f"{pw},{ph}"
    tmp = tempfile.mkdtemp()
    try:
        out.unlink(missing_ok=True)
        subprocess.run([browser(), "--headless=new", "--use-mock-keychain", "--password-store=basic", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}",
                        f"--window-size={size}", "--virtual-time-budget=10000", f"--screenshot={out}", url],
                       capture_output=True, timeout=120)
    finally:
        srv.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    if not out.exists():
        return False
    if memo:
        crop(out)
    print(out)
    return True


def main():
    for st in (sys.stdout, sys.stderr):
        if hasattr(st, "reconfigure"):
            st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("deck")
    ap.add_argument("pages", nargs="+", help="ページの id か、ファイルの中の順番（1始まり）。2つ以上並べてよい")
    ap.add_argument("--memo", action="store_true", help="1枚表示の画面を、ねらいとメモ込みで撮る")
    ap.add_argument("--out", help="出力の PNG。ページが2つ以上ならフォルダ")
    a = ap.parse_args()
    deck = Path(a.deck).resolve()
    many = len(a.pages) > 1
    failed = []
    for page in a.pages:
        if a.out:
            out = Path(a.out).resolve() / f"{page}.png" if many else Path(a.out).resolve()
        else:
            out = deck.parent / "img" / f"{page}.png"
        if not shoot(deck, page, a.memo, out):
            failed.append(page)
    if failed:
        sys.exit("撮れなかった: " + "、".join(failed))


if __name__ == "__main__":
    main()
