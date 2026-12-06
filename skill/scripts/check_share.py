"""人と分ける前、会社の資産に上げる前に、ファイルに出してはいけないものが残っていないかを点検する（SLD-028。2026-11-17）。

    python3 check_share.py <ファイルかフォルダ> [...] [--words <禁止語の一覧>]
    python3 check_share.py --git <リポジトリ>  [--words <禁止語の一覧>]   # まだ上げていない変更（コミット前と push 前）だけを見る
    python3 check_share.py <フォルダ> --need-words   # 禁止語の一覧がない（0語の）ときも、問題ありとして終了コード 1

問題があれば一覧を出し、終了コード 1。止めはしない。出たものを直すか、残してよいかをユーザーと決める。

見るもの:
- 禁止語: 一覧の語（顧客名、案件名、人の名前など）が、ファイルの中身と名前に出ていないか。一覧は1行に1語（# から後は注記）。
  既定は手元の置き場所と、会社のライブラリの `全社/` の `禁止語.txt`（会社の資産の側に置く。スキルには置かない）。--words で別の一覧を足せる。
  一覧がない（0語の）ときは、その旨を出す（禁止語は見ないまま通るため）。ひな形は手元の置き場所の `禁止語_ひな形.txt`
- 手元の情報: 自分のパソコンのパス（/Users/<名前>/、C:\\Users\\<名前>\\）、メールアドレス
- PPTX: 文書の情報（作成者、会社など）、コメント、変更履歴、埋め込みなど（pptx/check_clean.py と同じもの）と、スライドの文字の禁止語
- 画像: JPEG の Exif（撮影日時、機種、位置情報）、PNG の文字の情報（tEXt、iTXt、zTXt、eXIf）、
  SVG の作成者の情報（<metadata>、Inkscape の docname と書き出し先のパス）
見る拡張子: .html .htm .md .txt .tsv .css .js .json .svg .py .yml .yaml .pptx .png .jpg .jpeg。.git、__pycache__、fonts/、版/ は見ない。
"""
import argparse
import re
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "pptx"))
from serve import SHARED, library_root  # noqa: E402
from check_clean import check as check_pptx_meta  # noqa: E402

TEXT_EXT = {".html", ".htm", ".md", ".txt", ".tsv", ".css", ".js", ".json", ".svg", ".py", ".yml", ".yaml"}
IMAGE_EXT = {".png", ".jpg", ".jpeg"}
SKIP_DIRS = {".git", "__pycache__", "fonts", "版", "node_modules"}
WORDS_FILE = "禁止語.txt"

LOCAL_PATH = re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\\\?Users\\\\?)([\w.%-]+)")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
# 手元のパスやメールアドレスとして数えないもの（見本の書き方）
LOCAL_OK = {"<名前>", "name", "user", "USERNAME", "%USERNAME%", "you", "Shared", "Public"}
EMAIL_OK = re.compile(r"(?:@example\.(?:com|org|net|jp)|\.(?:example|test|invalid)|@users\.noreply\.github\.com|@anthropic\.com)$", re.I)


def load_words(paths):
    words = []
    for p in paths:
        try:
            text = Path(p).read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            w = line.split("#", 1)[0].strip()
            if w and w not in words:
                words.append(w)
    return words


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def check_text(text, words, where):
    found = []
    low = text.lower()
    for w in words:
        i = low.find(w.lower())
        if i >= 0:
            found.append(f"禁止語「{w}」: {where} {line_of(text, i)}行目（ほか {low.count(w.lower()) - 1} か所）")
    for m in LOCAL_PATH.finditer(text):
        if m.group(1) not in LOCAL_OK:
            found.append(f"手元のパス: {where} {line_of(text, m.start())}行目 {m.group(0)}")
            break  # 同じファイルでは1つ出せば足りる
    for m in EMAIL.finditer(text):
        if not EMAIL_OK.search(m.group(0)):
            found.append(f"メールアドレス: {where} {line_of(text, m.start())}行目 {m.group(0)}")
    if where.lower().endswith(".svg"):
        if re.search(r"<metadata\b", text):
            found.append(f"SVG の作成者の情報（<metadata>）: {where}")
        for attr in ("sodipodi:docname", "inkscape:export-filename"):
            if attr in text:
                found.append(f"SVG の {attr}（元のファイル名や書き出し先）: {where}")
    return found


def check_pptx(path, words):
    found = [f"PPTX の{x}: {path}" for x in check_pptx_meta(path)]
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if re.match(r"ppt/(slides|notesSlides|slideLayouts|slideMasters)/[^/]+\.xml$", n):
                text = " ".join(re.findall(r"<a:t>([^<]*)</a:t>", z.read(n).decode("utf-8", "replace")))
                for w in words:
                    if w.lower() in text.lower():
                        found.append(f"禁止語「{w}」: {path} の {n}")
    return found


def png_chunks(data):
    """PNG のチャンクの名前と中身。"""
    i = 8
    while i + 8 <= len(data):
        n = int.from_bytes(data[i:i + 4], "big")
        kind = data[i + 4:i + 8].decode("latin-1")
        yield kind, data[i + 8:i + 8 + n]
        i += 12 + n


def check_image(path):
    data = Path(path).read_bytes()
    found = []
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        for kind, body in png_chunks(data):
            if kind in ("tEXt", "iTXt", "zTXt"):
                key = body.split(b"\0", 1)[0].decode("latin-1")
                if key not in ("Software",):  # 書き出したソフトの名前だけなら問題にしない
                    found.append(f"PNG の文字の情報（{kind} の {key}）: {path}")
            elif kind == "eXIf":
                found.append(f"PNG の Exif: {path}")
    elif data[:2] == b"\xff\xd8":
        i = 2
        while i + 4 <= len(data) and data[i] == 0xFF:
            marker, size = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
            seg = data[i + 4:i + 2 + size]
            if marker == 0xE1 and seg.startswith(b"Exif"):
                gps = b"\x88\x25" in seg[:4096] or b"\x25\x88" in seg[:4096]  # GPS の情報を指すタグ（0x8825）
                found.append(f"JPEG の Exif{'（位置情報を含む）' if gps else ''}: {path}")
            elif marker == 0xE1 and b"http://ns.adobe.com/xap" in seg[:64]:
                found.append(f"JPEG の XMP（作成者や編集の履歴）: {path}")
            if marker == 0xDA:  # 画像の本体の始まり。ここから後に情報の欄はない
                break
            i += 2 + size
    return found


def files_in(targets):
    for t in targets:
        p = Path(t)
        if p.is_file():
            yield p
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file() and not any(x in SKIP_DIRS for x in f.relative_to(p).parts[:-1]):
                    yield f


def git_targets(repo):
    """push していないコミットと、コミットしていない変更・新しいファイル。"""
    run = lambda *a: subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, encoding="utf-8").stdout
    names = set(run("diff", "--name-only", "-z", "@{u}", "HEAD").split("\0")) if run("rev-parse", "--abbrev-ref", "@{u}").strip() else set()
    names |= set(run("diff", "--name-only", "-z", "HEAD").split("\0"))
    names |= set(run("ls-files", "--others", "--exclude-standard", "-z").split("\0"))
    top = Path(run("rev-parse", "--show-toplevel").strip() or repo)
    return [top / n for n in sorted(names) if n and (top / n).is_file()]


def check_file(f, words):
    ext = f.suffix.lower()
    found = [f"禁止語「{w}」: ファイル名 {f}" for w in words if w.lower() in f.name.lower()]
    if ext == ".pptx":
        found += check_pptx(f, words)
    elif ext in IMAGE_EXT:
        found += check_image(f)
    elif ext in TEXT_EXT:
        try:
            found += check_text(f.read_text(encoding="utf-8"), words, str(f))
        except (OSError, UnicodeDecodeError):
            pass
    return found


def main():
    ap = argparse.ArgumentParser(description="人と分ける前、上げる前の点検")
    ap.add_argument("targets", nargs="*", help="ファイルかフォルダ")
    ap.add_argument("--git", help="このリポジトリの、まだ上げていない変更だけを見る")
    ap.add_argument("--words", action="append", default=[], help=f"禁止語の一覧（既定は手元の置き場所の {WORDS_FILE}）")
    ap.add_argument("--need-words", action="store_true", help="禁止語の一覧がない（0語の）ときも、問題ありとする")
    a = ap.parse_args()
    if not a.targets and not a.git:
        ap.error("ファイルかフォルダ、または --git を指定する")
    words_files = [SHARED / WORDS_FILE] + ([library_root() / "全社" / WORDS_FILE] if library_root() else []) + a.words
    words = load_words(words_files)
    own = {Path(p).resolve() for p in words_files}  # 禁止語の一覧そのものは見ない
    files = [f for f in list(files_in(a.targets)) + (git_targets(a.git) if a.git else []) if f.resolve() not in own and f.name != WORDS_FILE]
    found = []
    for f in files:
        found += check_file(f, words)
    have = [str(p) for p in words_files if Path(p).is_file()]
    print(f"{len(files)} ファイル、禁止語 {len(words)} 語（{'、'.join(have) or '一覧なし'}）: {'問題なし' if not found else f'{len(found)} 件'}")
    for x in dict.fromkeys(found):
        print("  -", x)
    if not words:
        print(f"  ! 禁止語の一覧がないので、禁止語は見ていない。顧客名、案件名、人の名前などを1行に1語で {SHARED / WORDS_FILE} に書く"
              f"（ひな形は {SHARED / '禁止語_ひな形.txt'}）")
    sys.exit(1 if found or (a.need_words and not words) else 0)


if __name__ == "__main__":
    main()
