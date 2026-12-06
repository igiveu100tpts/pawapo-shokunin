"""PowerPoint 本体で pptx を PNG に書き出す（見た目の確認用）。Windows と Mac で、PowerPoint が入っているときに使える。

    python render.py <pptx> <出力フォルダ> [スライド番号 ...]

出力は <出力フォルダ>/slide-<番号>.png（既定 1280x720）。番号を省くと全スライド。
PowerPoint が開けないファイル（XML が壊れている）だと Open で例外になるので、それ自体が壊れ検出になる。

Mac（2026-11-15）: PowerPoint に開かせて PDF に書き出させ、pdftoppm（Homebrew の poppler）で PNG に分ける。
- PowerPoint はサンドボックスの中で動くので、ファイルは PowerPoint のコンテナの中（~/Library/Containers/com.microsoft.Powerpoint/Data/）に写して渡す
- 開いている人のプレゼンテーションには触らない。PowerPoint が起動していなかったときだけ、終わったら終了する
- テーマの書体（コンサル・ミニマル・ブルーなら BIZ UDPゴシック）を Mac に入れておく。入れたあとは PowerPoint を終了（⌘Q）して開き直す。入っていないと別の書体で描かれ、折り返しがずれる
"""
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path


def render(pptx, out, nums=None, size=(1280, 720)):
    """pptx の各スライドを out/slide-NN.png にする。書き出した PNG のパスのリストを返す。"""
    if sys.platform == "darwin":
        return render_mac(pptx, out, nums, size)
    import win32com.client
    src = str(Path(pptx).resolve())
    out = Path(out).resolve(); out.mkdir(parents=True, exist_ok=True)
    app = win32com.client.Dispatch("PowerPoint.Application")
    try:
        pres = app.Presentations.Open(src, True, False, False)  # 読み取り専用・ウィンドウなし
    except AttributeError:
        # 開いている PowerPoint でダイアログ（ストック画像、保存確認など）が出ていると、外部からの操作を受け付けない
        sys.exit("PowerPoint が操作を受け付けない。開いている PowerPoint のダイアログを閉じてから、やり直す。")
    pngs = []
    try:
        for n in (nums or range(1, pres.Slides.Count + 1)):
            png = out / f"slide-{n:02d}.png"
            pres.Slides(n).Export(str(png), "PNG", *size)
            pngs.append(png)
    finally:
        pres.Close()
        if app.Presentations.Count == 0:
            app.Quit()
    return pngs


def _osa(script, timeout=300):
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def render_mac(pptx, out, nums=None, size=(1280, 720)):
    if not shutil.which("pdftoppm"):
        sys.exit("pdftoppm がない。brew install poppler で入れる。")
    out = Path(out).resolve(); out.mkdir(parents=True, exist_ok=True)
    box = Path.home() / "Library/Containers/com.microsoft.Powerpoint/Data/slides-render"
    if not box.parent.is_dir():
        sys.exit("PowerPoint for Mac が見つからない（一度起動するとコンテナができる）。")
    box.mkdir(exist_ok=True)
    name = f"render-{uuid.uuid4().hex[:8]}"
    src, pdf = box / f"{name}.pptx", box / f"{name}.pdf"
    shutil.copyfile(pptx, src)
    was_running = subprocess.run(["pgrep", "-x", "Microsoft PowerPoint"], capture_output=True).returncode == 0
    try:
        subprocess.run(["open", "-a", "Microsoft PowerPoint", str(src)], check=True)
        for _ in range(60):   # 開き終わるまで待つ（最初の起動は時間がかかる）
            code, names = _osa('tell application "Microsoft PowerPoint" to get name of every presentation')
            if code == 0 and src.name in names:
                break
            time.sleep(2)
        else:
            sys.exit("PowerPoint がファイルを開かない。PowerPoint にダイアログが出ていれば閉じてから、やり直す。")
        code, msg = _osa(f'''with timeout of 600 seconds
tell application "Microsoft PowerPoint"
set p to presentation "{src.name}"
save p in (POSIX file "{pdf}") as save as PDF
close p saving no
end tell
end timeout''', timeout=660)
        if code != 0 or not pdf.exists():
            sys.exit(f"PowerPoint が PDF に書き出せなかった: {msg}")
        prefix = out / name
        subprocess.run(["pdftoppm", "-png", "-scale-to-x", str(size[0]), "-scale-to-y", str(size[1]), str(pdf), str(prefix)], check=True)
        pages = sorted(out.glob(f"{name}-*.png"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))
        pngs = []
        for n, p in enumerate(pages, 1):
            dst = out / f"slide-{n:02d}.png"
            if nums and n not in nums:
                p.unlink(); continue
            p.replace(dst); pngs.append(dst)
        return pngs
    finally:
        for f in (src, pdf):
            f.unlink(missing_ok=True)
        if not was_running:
            _osa('tell application "Microsoft PowerPoint" to if (count of presentations) is 0 then quit')


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    for p in render(sys.argv[1], sys.argv[2], [int(a) for a in sys.argv[3:]] or None):
        print(p)
