"""スライドの今の版を、同じフォルダの 版/ に日時付きで残す。流れや割り振りを大きく変える前に使う。

    python3 snapshot.py <スライド.html> [メモ]

出力は 版/<スライド名>_YYYY-MM-DD_HHMM[_メモ].html。版/ の中は直さない（起動時の画面にも出ない）。
画像などの相対パスがそのまま使えるように、<base href="../"> を足して保存する。
"""
import re
import sys
import time
from pathlib import Path

# Windows のコンソールやパイプでも日本語が化けないように、出力を UTF-8 にそろえる
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


def snapshot(src, memo="", seconds=False):
    """版/ に写しを残し、そのパスを返す。seconds: 名前に秒まで入れる（画面でのテキストの直しは保存のたびに残すため。2026-11-16）"""
    src = Path(src).resolve()
    memo = ("_" + re.sub(r"[\\/:*?\"<>|\s]+", "-", memo)) if memo else ""
    stamp = time.strftime("%Y-%m-%d_%H%M%S" if seconds else "%Y-%m-%d_%H%M")
    dst = src.parent / "版" / f"{src.stem}_{stamp}{memo}.html"
    n = 2
    while seconds and dst.exists():  # 同じ秒に2回保存しても、前の写しを消さない
        dst = src.parent / "版" / f"{src.stem}_{stamp}{memo}_{n}.html"
        n += 1
    dst.parent.mkdir(exist_ok=True)
    text = src.read_text(encoding="utf-8")
    if "<base " not in text:
        text = text.replace("<head>", '<head>\n<base href="../">', 1)
    with open(dst, "w", encoding="utf-8", newline="\n") as f:  # write_text の newline は 3.10 から
        f.write(text)
    return dst


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print(snapshot(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""))


if __name__ == "__main__":
    main()
