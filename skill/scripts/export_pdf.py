"""スライドを PDF に書き出す（スライドの1ページを PDF の1ページに対応させる。用紙はテーマのページの大きさ）。ヘッドレスの Chrome（なければ Edge）で印刷する。

    python3 export_pdf.py <スライド.html> [--out 出力.pdf] [--material]

出力の既定は、スライドと同じフォルダの <スライド名>.pdf。確認用のサーバーが動いていなくても使える
（書き出しの間だけ、スライドのフォルダを根にした一時的なサーバーを立てる）。
素材ページ（data-role="素材"）は出さない。--material を付けると出す。
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from serve import make_handler, root_for  # noqa: E402

CHROME = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    str(Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    str(Path(os.environ.get("LOCALAPPDATA", "~")).expanduser() / "Google/Chrome/Application/chrome.exe"),
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def browser():
    found = next((b for b in CHROME if Path(b).exists()), None)
    found = found or next(filter(None, map(shutil.which, ["google-chrome", "chromium", "chrome", "msedge"])), None)
    if not found:
        sys.exit("Chrome も Edge も見つからない。export_pdf.py の CHROME にパスを足す。")
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("deck")
    ap.add_argument("--out")
    ap.add_argument("--material", action="store_true", help="素材ページ（data-role=\"素材\"）も出す")
    a = ap.parse_args()
    deck = Path(a.deck).resolve()
    out = Path(a.out).resolve() if a.out else deck.with_suffix(".pdf")

    # 画像などを親のフォルダから読むこともあるので、探すフォルダの中ならそこを根にする
    root = root_for(deck)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(root))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/deck/{quote(deck.relative_to(root).as_posix())}?print" + ("&material" if a.material else "")
    tmp = tempfile.mkdtemp()
    try:
        out.unlink(missing_ok=True)
        subprocess.run([browser(), "--headless=new", "--use-mock-keychain", "--password-store=basic", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={tmp}", "--virtual-time-budget=5000",
                        f"--print-to-pdf={out}", url], capture_output=True, timeout=120)
    finally:
        srv.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    if not out.exists():
        sys.exit("PDF を書き出せなかった。")
    print(out)


if __name__ == "__main__":
    main()
