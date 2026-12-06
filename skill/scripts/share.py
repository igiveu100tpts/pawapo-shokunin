"""自分のもの（シーン、テーマ、ストック、アイコン、基本ルール）を、チームに共有する、共有をやめる。

    python3 share.py id                          # 自分の ID を見る。なければ、Claude Code のログインのメールアドレスから決める
    python3 share.py id <ID>                     # 自分の ID を決める
    python3 share.py push <種類> <名前> [--check] # 共有する: 手元の置き場所から、会社のライブラリの 個人/<自分の ID>/ へ移す
    python3 share.py pull <種類> <名前>           # 共有をやめる: 会社のライブラリから、手元の置き場所へ戻す

種類は ストック、シーン、テーマ、アイコン、メッセージングルール、デザインルール。名前は、ストックはページの id、
アイコンはアイコン集のフォルダの名前、基本ルール（メッセージングルール、デザインルール）は組のフォルダの名前。
- 移す前のものは、手元の置き場所の `共有の控え/<日時>/` に写しを残す。移した先に同じ名前があれば、移さずに止める。
- push は、先に check_share.py で点検し、出たものがあれば止める（ユーザーが残してよいと言ったら --force）。--check は点検だけで移さない。
- ID は、会社のライブラリの中の自分のフォルダの名前で、画面の「チーム」に出る。初めて共有するときに決め、設定.json に残す。
  メールアドレスの @ の前の英数字から作り、アドレスは保存しない。取れないとき（Claude Code でない、API キーで使っているなど）は、
  終了コード 2 で止まるので、ユーザーに聞いて `share.py id <ID>` で決める。
- 同じ ID のフォルダがほかの人のものなら、末尾に番号を付ける（フォルダの `.持ち主` に、アドレスをそのまま戻せない符号を置いて見分ける）。
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tiers as T  # noqa: E402

KINDS = {"ストック": "stock", "シーン": "content", "テーマ": "themes", "アイコン": "icons",
         "メッセージングルール": "rules_msg", "デザインルール": "rules_design"}
MARK = ".持ち主"


def stop(msg, code=1):
    print(msg)
    sys.exit(code)


def write_text(f, text):
    """途中で止まっても壊れないように、別の名前で書いてから入れ替える。"""
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f".{f.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, f)


# ---- ID
def claude_email():
    """Claude Code にログインしているメールアドレス（claude auth status）。取れなければ空。"""
    exe = shutil.which("claude")
    if not exe:
        return ""
    try:
        r = subprocess.run([exe, "auth", "status", "--json"], capture_output=True, text=True, encoding="utf-8", timeout=30, stdin=subprocess.DEVNULL)
        v = json.loads(r.stdout).get("email")
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return ""
    return v.strip().lower() if isinstance(v, str) and "@" in v else ""


def id_from(text):
    v = re.sub(r"^[0-9]+", "", re.sub(r"[^a-z0-9]", "", text.lower()))[:32]
    return v if T.ID_RE.match(v) else ""


def owner_of(d):
    try:
        return (d / MARK).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def set_id(want, owner, numbered):
    """ID を決めて設定に書く。ほかの人のフォルダなら、numbered のときは末尾に番号を付け、そうでなければ止める。"""
    lib = T.library_root()
    if not lib:
        stop("会社のライブラリが見つからない。つないでから動かす（docs/持ち物と置き場所.md の「共有する」）。")
    if not T.ID_RE.match(want):
        stop("ID は、英小文字で始まる32文字以内の英小文字と数字にする。")
    n, me = 1, want
    while True:
        d = lib / "個人" / me
        if not d.is_dir() or owner_of(d) == owner or (not owner_of(d) and not any(d.iterdir())):
            break
        if not numbered:
            stop(f"「{me}」は、ほかの人のフォルダで使われている。別の ID にする。")
        n += 1
        me = f"{want[:32 - len(str(n))]}{n}"
    d.mkdir(parents=True, exist_ok=True)
    write_text(d / MARK, owner + "\n")
    cfg = T.raw_settings()
    if T.CONFIG.is_file() and not cfg and T.CONFIG.read_text(encoding="utf-8").strip() not in ("", "{}"):
        stop(f"{T.CONFIG} を JSON として読めないので、書き換えない。直してから動かす。")
    cfg.update(id=me, owner=owner)
    write_text(T.CONFIG, json.dumps(cfg, ensure_ascii=False, indent=1) + "\n")
    print(f"ID を「{me}」に決めた（{T.CONFIG}）。")
    return me


def ensure_id(want=""):
    me = T.my_id()
    if me and not want:
        return me
    mail = claude_email()
    owner = T.raw_settings().get("owner") or (hashlib.sha256(("slide-owner:" + mail).encode()).hexdigest()[:16] if mail else uuid.uuid4().hex[:16])
    if want:
        return set_id(want, owner, False)
    auto = id_from(mail.split("@")[0]) if mail else ""
    if not auto:
        stop("ID を自動で決められない。チームの画面に出す名前（英小文字と数字、32文字以内）をユーザーに聞き、`share.py id <ID>` で決める。", 2)
    return set_id(auto, owner, True)


# ---- 移す
SECTION = re.compile(r'[ \t]*<section class="slide[^"]*"[^>]*\bid="([^"]*)"[^>]*>.*?</section>[ \t]*\n?', re.S)


def keep(src, stamp):
    """移す前のものの写しを、手元の置き場所に残す。"""
    box = T.SHARED / "共有の控え" / stamp
    n = 1
    while (box / src.name).exists():  # 同じ秒に続けて動かしても、前の写しを上書きしない
        n += 1
        box = T.SHARED / "共有の控え" / f"{stamp}_{n}"
    to = box / src.name
    to.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, to) if src.is_dir() else shutil.copy2(src, to)


def move_stock(src, dst, pid, stamp):
    text = src.path("stock").read_text(encoding="utf-8") if src.path("stock").is_file() else ""
    hit = [m for m in SECTION.finditer(text) if m.group(1) == pid]
    if len(hit) != 1:
        stop(f"ストックに、id が「{pid}」のページが{'ない' if not hit else '複数ある'}（{src.path('stock')}）。")
    page, f = hit[0], dst.path("stock")
    if f.is_file():
        old = f.read_text(encoding="utf-8")
        if any(m.group(1) == pid for m in SECTION.finditer(old)):
            stop(f"移す先に、同じ id「{pid}」のページがある（{f}）。id を変えるか、先にそちらを直す。")
        ms = list(SECTION.finditer(old))
        at = ms[-1].end() if ms else old.rfind("</main>") if "</main>" in old else old.rfind("</body>")
        new = old[:at] + ("" if old[:at].endswith("\n") else "\n") + page.group(0) + old[at:]
        keep(f, stamp + "_移す先")
    else:  # 移す先のファイルがなければ、元のファイルの枠を使って作る
        new = SECTION.sub(lambda m: m.group(0) if m.start() == page.start() else "", text)
    keep(src.path("stock"), stamp)
    write_text(f, new)
    if not any(m.group(1) == pid for m in SECTION.finditer(f.read_text(encoding="utf-8"))):
        stop(f"移した先にページが見当たらない。元のファイルはそのまま（{src.path('stock')}）。")
    write_text(src.path("stock"), text[:page.start()] + text[page.end():])


def item_path(t, kind, name):
    if not name or name in (".", "..") or re.search(r'[\\/:*?"<>|]', name):
        stop("名前に使えない文字がある。")
    return t.path(kind) / (f"{name}.md" if kind == "content" else name)


def move_item(src, dst, kind, name, stamp):
    a, b = item_path(src, kind, name), item_path(dst, kind, name)
    if not a.exists():
        stop(f"「{name}」がない（{a}）。")
    if b.exists():
        stop(f"移す先に同じ名前のものがある（{b}）。名前を変えるか、先にそちらを直す。")
    keep(a, stamp)
    b.parent.mkdir(parents=True, exist_ok=True)
    tmp = b.with_name(f".{b.name}.{os.getpid()}.tmp")
    shutil.copytree(a, tmp) if a.is_dir() else shutil.copy2(a, tmp)
    os.replace(tmp, b)
    shutil.rmtree(a) if a.is_dir() else a.unlink()


def check(src, kind, name):
    """check_share.py で点検する。ストックは、そのページだけを見る。手元のファイルを指す画像も拾う。問題がなければ True。"""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        if kind == "stock":
            f = src.path("stock")
            text = f.read_text(encoding="utf-8") if f.is_file() else ""
            page = "".join(m.group(0) for m in SECTION.finditer(text) if m.group(1) == name)
            if not page:
                stop(f"ストックに、id が「{name}」のページがない（{f}）。")
            target = Path(tmp) / "ページ.html"
            target.write_text(page, encoding="utf-8")
        else:
            target = item_path(src, kind, name)
            if not target.exists():
                stop(f"「{name}」がない（{target}）。")
            page = target.read_text(encoding="utf-8") if target.is_file() else ""
        targets = [target]
        if kind in ("rules_msg", "rules_design") and target.is_dir():  # 基本ルールの組は、フォルダの中の文書を1つずつ点検する
            files = sorted(f for f in target.rglob("*") if f.is_file() and f.suffix in (".md", ".tsv", ".txt", ".json"))
            targets = files or [target]
            page = "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in files)
        code = 0
        for t in targets:
            r = subprocess.run([sys.executable, str(Path(__file__).with_name("check_share.py")), str(t)], capture_output=True, text=True, encoding="utf-8",
                               env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            print(r.stdout.strip())
            if r.stderr.strip() and r.returncode not in (0, 1):
                print(r.stderr.strip()[-600:])
            code = code or r.returncode
    local = sorted(set(re.findall(r'/_shared/[^"\'\s)]+', page)))
    if local:
        print("  - 手元の置き場所のファイルを使っている（ほかの人の画面に出ない）: " + "、".join(local[:5]))
    return code == 0 and not local


def main():
    ap = argparse.ArgumentParser(description="自分のものを、チームに共有する、共有をやめる")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("id")
    p.add_argument("value", nargs="?", default="")
    for c in ("push", "pull"):
        p = sub.add_parser(c)
        p.add_argument("kind", choices=list(KINDS))
        p.add_argument("name")
        if c == "push":
            p.add_argument("--check", action="store_true", help="点検だけ")
            p.add_argument("--force", action="store_true", help="点検で出たものを、ユーザーが残してよいと言ったとき")
    a = ap.parse_args()
    if a.cmd == "id":
        me = ensure_id(a.value)
        print(f"自分の ID: {me}")
        return
    if not T.library_root():
        stop("会社のライブラリが見つからない。つないでから動かす（docs/持ち物と置き場所.md の「共有する」）。")
    kind, local = KINDS[a.kind], next(t for t in T.tiers() if t.key == "shared")
    if a.cmd == "push":
        ok = check(local, kind, a.name)
        if a.check:
            sys.exit(0 if ok else 1)
        if not ok and not a.force:
            stop("点検で出たものがあるので、共有していない。直すか、残してよいかをユーザーに聞く（残すなら --force）。")
    elif not T.my_id():
        stop("まだ何も共有していない（ID がない）。")
    me = ensure_id()
    mine = next((t for t in T.tiers() if t.key == f"person:{me}"), None)
    if not mine:
        stop("自分の共有のフォルダを開けない。")
    src, dst = (local, mine) if a.cmd == "push" else (mine, local)
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    move_stock(src, dst, a.name, stamp) if kind == "stock" else move_item(src, dst, kind, a.name, stamp)
    print(f"{a.kind}「{a.name}」を{'チームに共有した' if a.cmd == 'push' else '未共有に戻した'}。移す前の写し: {T.SHARED / '共有の控え'}")


if __name__ == "__main__":
    main()
