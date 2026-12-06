"""確認用の画面を、必要なときだけブラウザで開く。作業を始めるときに1回動かす。

    python3 open_viewer.py [スライド.html] [--port 8790]

- サーバーが動いていなければ起動して開く。動いていれば、そのサーバーの画面を開く。
- 見たい画面がすでに開いていれば、何もしない（タブを増やさない）。
- ポートを別のアプリが使っているとき、スライドがそのサーバーの探すフォルダの外にあるときは、次の空いているポートで起動する。
- 使い方のスライドをまだ開いていない利用者には、先にそれを開く。
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from serve import default_roots, under  # noqa: E402

SERVE = Path(__file__).resolve().with_name("serve.py")
PORTS = 10  # 指定のポートから、いくつ先まで試すか
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 自分の PC の中とだけ話すので、プロキシを通さない


def probe(port, deck):
    """ポートの状態を返す。free（空き）、ours（このスキルのサーバー。中身も返す）、old（更新前のサーバー）、other（別のアプリ）。"""
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1", port)) != 0:
            return "free", None
    q = "?" + urllib.parse.urlencode({"deck": deck}) if deck else ""
    try:
        with NO_PROXY.open(f"http://127.0.0.1:{port}/api/viewer{q}", timeout=5) as r:
            data = json.loads(r.read().decode("utf-8"))
        return ("ours", data) if data.get("app") == "pawapo-shokunin" else ("other", None)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            return "other", None
    except (OSError, ValueError):
        return "other", None
    try:  # /api/viewer がなくても /api/mtime があれば、更新前のこのスキルのサーバー。少し待つと自分で立て直す
        with NO_PROXY.open(f"http://127.0.0.1:{port}/api/mtime", timeout=5) as r:
            return ("old", None) if "stale" in json.loads(r.read().decode("utf-8")) else ("other", None)
    except (OSError, ValueError):
        return "other", None


def start(port, deck):
    """サーバーを裏で起動する。ブラウザはこのスクリプトが開くので、サーバーには開かせない。"""
    cmd = [sys.executable, str(SERVE), "--port", str(port)]
    if deck:
        roots = default_roots()
        if not any(under(deck, r) or under(deck, r.resolve()) for r in roots):
            for r in roots + [deck.parent]:
                cmd += ["--root", str(r)]
    kw = {"creationflags": 0x00000008 | 0x00000200} if os.name == "nt" else {"start_new_session": True}
    subprocess.Popen(cmd, env={**os.environ, "SLIDES_NO_BROWSER": "1"}, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
    for _ in range(100):
        state, data = probe(port, str(deck) if deck else "")
        if state == "ours":
            return data
        time.sleep(0.2)
    return None


def find_server(first, deck):
    """使えるサーバーを探す。なければ空いているポートで起動する。"""
    text = str(deck) if deck else ""
    for port in range(first, first + PORTS):
        state, data = probe(port, text)
        if state == "old":
            time.sleep(4)
            state, data = probe(port, text)
        if state == "ours" and (not deck or data.get("url")):
            return port, data
        if state == "free":
            data = start(port, deck)
            if data and (not deck or data.get("url")):
                return port, data
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("deck", nargs="?")
    ap.add_argument("--port", type=int, default=8790)
    a = ap.parse_args()
    deck = Path(os.path.abspath(a.deck)) if a.deck else None
    if deck and not deck.is_file():
        sys.exit(f"スライドが見つからない: {deck}")
    port, data = find_server(a.port, deck)
    if not port:
        sys.exit(f"使えるポートがない（{a.port}〜{a.port + PORTS - 1}）")
    base = f"http://127.0.0.1:{port}"
    if data.get("first_run"):
        path = "/guide/#1"
    elif data.get("open"):
        print(f"すでに開いている: {base}{data.get('url') or '/'}")
        return
    else:
        path = data.get("url") or "/"
    url = base + path
    try:
        opened = webbrowser.open(url)
    except (webbrowser.Error, OSError):
        opened = False
    print(f"開いた: {url}" if opened else f"ブラウザを開けなかった。この URL を開く: {url}")
    if data.get("first_run") and data.get("url"):  # 初回は使い方を先に見せるので、作業中のスライドの URL も伝える
        print(f"作業中のスライド: {base}{data['url']}")


if __name__ == "__main__":
    main()
