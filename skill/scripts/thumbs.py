"""一覧の画面の縮小図（PNG）を撮る。serve.py の /api/thumb が使う。

- ヘッドレスの Chrome（なければ Edge）を1つだけ立ち上げておき、DevTools Protocol で操作して撮る。
  1枚ごとに Chrome を起動すると、起動のたびに数秒と CPU を使い、遅い PC では一覧が長く「準備中」になるため（2026-11-25）。
- 同じファイルのページ（ストックなど）は、ファイルを1回開いて、頼まれたページを続けて切り抜く。
- 頼まれてから STALE 秒、だれも問い合わせなくなった縮小図は撮らない（画面を移ったら、前の画面の分を撮り続けない）。
- 撮るものがないまま IDLE 秒たったら Chrome を閉じる。サーバーが立て直しで入れ替わったときは、残った Chrome をそのまま使う
  （DevToolsActivePort に書かれた Chrome の識別子が合うときだけ。サーバーのポートごとに設定のフォルダを分け、ほかのサーバーと取り合わない）。
- Chrome は低い優先度で動かす（Windows は BELOW_NORMAL、Mac と Linux は nice）。
外のライブラリは使わない（WebSocket も標準ライブラリで話す）。
"""
import atexit
import base64
import http.client
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

CACHE = Path(os.environ.get("SLIDES_CACHE") or "~/.pawapo-shokunin/cache").expanduser()
THUMB_DIR = CACHE / "thumbs"  # 撮った PNG（<鍵>.png）
PROFILES = CACHE / "chrome"  # 縮小図を撮る Chrome の設定のフォルダの置き場所（使い回す。毎回作ると遅く、Windows では消し残る）
THUMB_W = 640  # 撮る PNG の幅
QUEUE_MAX = 300  # 撮る順番に入れておける数
RETRY = 300  # 撮れなかった縮小図を、また撮ってみるまでの秒数
KEEP = 3000  # 覚えておく縮小図の数（新しいものから）
STALE = 15  # この秒数だれも問い合わせなかった縮小図は撮らない（画面は撮れるまで2秒ごとに問い合わせる）
IDLE = 60  # 撮るものがないまま、この秒数たったら Chrome を閉じる
WIN = os.name == "nt"
PNG = b"\x89PNG\r\n\x1a\n"
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 自分の PC の中とだけ話すので、プロキシを通さない

# 開いたページの準備ができるまで待つ（アイコンが差し込まれ、書体が読み終わり、2回描き終わるまで。最大3秒）
READY_JS = """new Promise(function(res){var t0=Date.now();(function chk(){
  var p=[].some.call(document.querySelectorAll('svg[data-icon]'),function(s){return !s.firstElementChild;});
  if(!p||Date.now()-t0>3000){document.fonts.ready.then(function(){requestAnimationFrame(function(){requestAnimationFrame(function(){res(1);});});});}
  else setTimeout(chk,50);})();})"""
# ページ（section.slide）の位置。'' は先頭のページ（スライドの一覧の縮小図）
RECTS_JS = """(function(){var o={};[].forEach.call(document.querySelectorAll('section.slide'),function(s,k){
  var r=s.getBoundingClientRect(),v=[r.left+scrollX,r.top+scrollY,r.width,r.height];
  if(k===0)o['']=v;if(s.id&&!(s.id in o))o[s.id]=v;});return o;})()"""


def chrome_path():
    """縮小図を撮る Chrome（なければ Edge）。見つからなければ None。"""
    try:
        from export_pdf import CHROME
    except Exception:
        CHROME = []
    return next((b for b in CHROME if Path(b).exists()), None) or \
        next(filter(None, map(shutil.which, ["google-chrome", "chromium", "chrome", "msedge"])), None)


class WS:
    """DevTools Protocol と話すだけの、小さな WebSocket のクライアント。"""

    def __init__(self, url, timeout=30):
        u = urlparse(url)
        self.s = socket.create_connection((u.hostname, u.port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET {u.path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.s.recv(4096)
            if not chunk:
                raise ConnectionError("WebSocket の接続が切れた")
            buf += chunk
        if b" 101 " not in buf.split(b"\r\n", 1)[0]:
            raise ConnectionError("WebSocket につながらない")
        self.rest = buf.split(b"\r\n\r\n", 1)[1]
        self.n = 0
        self.events = []

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass

    def _read(self, k):
        while len(self.rest) < k:
            chunk = self.s.recv(1 << 20)
            if not chunk:
                raise ConnectionError("WebSocket の接続が切れた")
            self.rest += chunk
        d, self.rest = self.rest[:k], self.rest[k:]
        return d

    def _recv(self):
        out = b""
        while True:
            b1, b2 = self._read(2)
            n = b2 & 127
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            data = self._read(n)
            op = b1 & 15
            if op == 8:
                raise ConnectionError("WebSocket が閉じられた")
            if op in (9, 10):  # ping と pong は読み捨てる
                continue
            out += data
            if b1 & 0x80:
                return json.loads(out)

    def call(self, method, **params):
        self.n += 1
        data = json.dumps({"id": self.n, "method": method, "params": params}).encode()
        mask = os.urandom(4)
        n = len(data)
        head = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536
                                else bytes([0x80 | 127]) + struct.pack(">Q", n))
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))
        while True:
            m = self._recv()
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error'].get('message')}")
                return m.get("result", {})
            if "method" in m:
                self.events.append(m)

    def wait(self, match, timeout):
        """match（イベントを受けて真偽を返す関数）に合うイベントが来るまで待つ。先に来て取っておいたものも見る。"""
        end = time.time() + timeout
        old = self.s.gettimeout()
        try:
            while not any(match(e) for e in self.events):
                left = end - time.time()
                if left <= 0:
                    raise TimeoutError("イベントが来ない")
                self.s.settimeout(left)  # ほかのイベントが続いても、全体で timeout 秒を超えない
                m = self._recv()
                if "method" in m:
                    self.events.append(m)
        finally:
            self.s.settimeout(old)


def _kill_tree(proc):
    try:
        if WIN:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=10)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.wait(5)
    except subprocess.SubprocessError:
        pass


class Chrome:
    """縮小図を撮るための、ヘッドレスの Chrome 1つ。"""

    def __init__(self):
        self.proc = None
        self.port = None
        self.ws = None
        self.profile = PROFILES / "default"

    def _port(self):
        """設定のフォルダの Chrome が動いていれば、その DevTools の番号。前のサーバーが残したものも使う。
        DevToolsActivePort が古く、同じ番号をほかの Chrome が使っていることがあるので、ファイルに書かれた識別子
        （/devtools/browser/<id>）が、その番号で答えた Chrome のものと同じときだけ使う。"""
        try:
            port, path = (self.profile / "DevToolsActivePort").read_text().split()[:2]
            v = json.load(NO_PROXY.open(f"http://127.0.0.1:{int(port)}/json/version", timeout=2))
            return int(port) if urlparse(v.get("webSocketDebuggerUrl", "")).path == path else None
        except (OSError, ValueError, IndexError, http.client.HTTPException):
            return None

    def start(self, browser):
        if self.ws:
            return
        self.profile.mkdir(parents=True, exist_ok=True)
        port = self._port()
        if port:
            # 前のサーバーが残した Chrome を引き取る。応答しないなど、つなげなければ閉じて、新しく立ち上げる
            try:
                return self._attach(port, close_old=True)
            except Exception:
                self.port = port
                try:
                    self.stop()
                except Exception:
                    pass
        self._launch(browser)

    def _launch(self, browser):
        try:
            (self.profile / "DevToolsActivePort").unlink()
        except OSError:
            pass
        cmd = [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--mute-audio", "--no-first-run",
               "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
               "--disable-component-update", "--disable-sync", "--use-mock-keychain", "--password-store=basic",
               f"--user-data-dir={self.profile}", "--remote-debugging-port=0", "about:blank"]
        kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if WIN:  # 窓を出さず、ほかの作業より低い優先度で動かす
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
        else:
            kw["start_new_session"] = True  # 閉じるときに子のプロセスごと止められるように
            if shutil.which("nice"):
                cmd = ["nice", "-n", "10"] + cmd
        self.proc = subprocess.Popen(cmd, **kw)
        end, port = time.time() + 30, None
        while not port:
            if time.time() > end or self.proc.poll() is not None:
                raise RuntimeError("Chrome が立ち上がらない")
            time.sleep(0.1)
            port = self._port()
        self._attach(port, close_old=False)

    def _attach(self, port, close_old):
        """port の Chrome に新しいタブを開いて、つなぐ。close_old なら、前のサーバーが開いたタブを閉じる。
        最後のタブを閉じると Chrome ごと終わるので、新しいタブを先に開いてから、ほかのタブを閉じる。"""
        self.port = port
        req = urllib.request.Request(f"http://127.0.0.1:{port}/json/new?about:blank", method="PUT")
        target = json.load(NO_PROXY.open(req, timeout=10))
        if close_old:
            try:
                for t in json.load(NO_PROXY.open(f"http://127.0.0.1:{port}/json/list", timeout=5)):
                    if t.get("type") == "page" and t.get("id") != target["id"]:
                        NO_PROXY.open(f"http://127.0.0.1:{port}/json/close/{t['id']}", timeout=5).read()
            except (OSError, ValueError, KeyError, http.client.HTTPException):
                pass
        self.ws = WS(target["webSocketDebuggerUrl"])
        self.ws.call("Page.enable")
        self.ws.call("Page.setLifecycleEventsEnabled", enabled=True)

    def stop(self):
        if self.ws:
            self.ws.close()
            self.ws = None
        if self.port and self._port() == self.port:
            try:  # 前のサーバーが残した Chrome は、プロセスを握っていないので、DevTools で閉じる（自分の設定のフォルダの Chrome と確かめてから）
                v = json.load(NO_PROXY.open(f"http://127.0.0.1:{self.port}/json/version", timeout=2))
                b = WS(v["webSocketDebuggerUrl"], timeout=5)
                try:
                    b.call("Browser.close")
                except (OSError, ConnectionError, RuntimeError):
                    pass
                b.close()
            except (OSError, ValueError, KeyError, ConnectionError, RuntimeError, http.client.HTTPException):
                pass
        self.port = None
        if self.proc:
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                _kill_tree(self.proc)
            self.proc = None

    def shoot(self, url, size, pages, done):
        """url を開き、pages（[(ページの id か '', 出力の PNG)]）を切り抜いて保存する。撮れたものの出力を done に足していく
        （途中で止まっても、それまでに撮れたものが分かるように）。"""
        w, h = size
        ws = self.ws
        ws.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
        ws.events.clear()
        r = ws.call("Page.navigate", url=url)
        if r.get("errorText"):
            raise RuntimeError(r["errorText"])
        lid = r.get("loaderId")  # この読み込みの load を待つ（前のページの遅れて届いたイベントと取り違えない）
        ws.wait(lambda e: e.get("method") == "Page.lifecycleEvent" and e["params"].get("name") == "load"
                and e["params"].get("loaderId") == lid, 30)
        ws.call("Runtime.evaluate", expression=READY_JS, awaitPromise=True)
        rects = ws.call("Runtime.evaluate", expression=RECTS_JS, returnByValue=True).get("result", {}).get("value") or {}
        for pid, out in pages:
            rc = rects.get(pid)
            if not rc or rc[2] <= 0 or rc[3] <= 0:
                continue
            data = base64.b64decode(ws.call("Page.captureScreenshot", format="png", captureBeyondViewport=True,
                                            clip={"x": rc[0], "y": rc[1], "width": rc[2], "height": rc[3], "scale": THUMB_W / w})["data"])
            if data[:8] == PNG and _save(out, data):
                done.append(out)


def _save(out, data):
    part = out.with_name(f"{out.stem}.{os.getpid()}-{threading.get_ident()}.part.png")
    part.write_bytes(data)
    for i in range(5):  # Windows では、ウイルス対策などがファイルをつかんでいて置き換えに失敗することがある
        try:
            os.replace(part, out)
            return True
        except PermissionError:
            time.sleep(0.2 * (i + 1))
    try:
        part.unlink()
    except OSError:
        pass
    return False


# ---- 撮る順番
_cv = threading.Condition()
_jobs = {}  # 鍵 → {url, size, page, out, browser}
_order = []  # 頼まれた順の鍵（後から頼まれたものから撮る）
_busy = set()  # 撮っている途中の鍵
_asked = {}  # 鍵 → 最後に問い合わせのあった時刻
_failed = {}  # 鍵 → 撮れなかった時刻
_worker = []
_chrome = Chrome()
_chrome_lock = threading.Lock()  # Chrome を触るのは、撮るスレッドと、サーバーを止めるときの stop() だけ。同時に触らない
_closing = threading.Event()


_last = None  # 縮小図の宛先（URL とパラメータ）→ 最後に撮れた鍵。撮り直す間に、前の縮小図を出すために覚える
_last_lock = threading.Lock()
_last_saved = 0.0
LAST_FILE = "last.json"


def _last_load():
    global _last
    if _last is None:
        try:
            _last = json.loads((THUMB_DIR / LAST_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _last = {}
    return _last


def remember(dest, key):
    """dest の縮小図が key で撮れていることを覚える。ファイルには、変わったときに多くても5秒に1回書く。"""
    global _last_saved
    name = json.dumps(dest, ensure_ascii=False)
    with _last_lock:
        m = _last_load()
        if m.get(name) == key:
            return
        m[name] = key
        if len(m) > KEEP:
            for k in list(m)[: len(m) - KEEP]:
                del m[k]
        if time.time() - _last_saved < 5:
            return
        _last_saved = time.time()
        text = json.dumps(m, ensure_ascii=False)
    try:
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        tmp = THUMB_DIR / (LAST_FILE + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, THUMB_DIR / LAST_FILE)
    except OSError:
        pass


def last_good(dest):
    """dest の縮小図のうち、最後に撮れたもののファイル。なければ None。"""
    with _last_lock:
        key = _last_load().get(json.dumps(dest, ensure_ascii=False))
    f = THUMB_DIR / f"{key}.png" if key else None
    return f if f and f.is_file() else None


def use_port(port):
    """サーバーのポートごとに Chrome の設定のフォルダを分ける（serve.py が起動のときに呼ぶ）。
    立て直しても同じポートなので、残った Chrome を使い回せる。ほかのポートのサーバーとは取り合わない。"""
    _chrome.profile = PROFILES / str(port)
    # 立て直す前のサーバーが残した Chrome があれば引き取る。撮るものがなければ IDLE 秒で閉じる
    # （引き取らないと、次に縮小図を頼まれるまで残り続ける）
    port_ = _chrome._port()
    if port_:
        with _cv:
            _chrome.port = port_
            _ensure_worker()


def failed_recently(key):
    with _cv:
        return time.time() - _failed.get(key, 0) < RETRY


def request(key, url, size, page, out, browser):
    """縮小図を撮る順番に入れる（url を開いて、page の id のページを撮る。'' は先頭のページ）。
    撮っている途中か、入れたら True。順番が詰まっていれば False。"""
    with _cv:
        if key in _jobs or key in _busy:
            _asked[key] = time.time()
            return True
        if len(_jobs) >= QUEUE_MAX:
            return False
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        _asked[key] = time.time()
        _jobs[key] = {"url": url, "size": size, "page": page, "out": out, "browser": browser}
        _order.append(key)
        _ensure_worker()
        _cv.notify()
    return True


def _ensure_worker():
    """撮るスレッドがなければ立てる（_cv を持って呼ぶ）。思わぬ例外で止まっていたら立て直す。"""
    if not (_worker and _worker[0].is_alive()):
        t = threading.Thread(target=_work, daemon=True)
        t.start()
        _worker[:] = [t]


def _work():
    while True:
        with _cv:
            while True:
                now = time.time()
                for k in [k for k in _order if now - _asked.get(k, 0) > STALE]:  # 画面を移って、だれも待っていないもの
                    _order.remove(k)
                    _jobs.pop(k, None)
                    _asked.pop(k, None)
                if _order:
                    break
                if not _cv.wait(IDLE) and not _order:
                    _cv.release()
                    try:
                        with _chrome_lock:
                            _chrome.stop()  # しばらく撮るものがないので閉じる（メモリを空ける）
                    except Exception:
                        pass
                    finally:
                        _cv.acquire()
            job = _jobs[_order[-1]]
            # 同じページの開き方（同じ URL と大きさ）で待っているものを、まとめて撮る
            group = [k for k in _order if _jobs[k]["url"] == job["url"] and _jobs[k]["size"] == job["size"]]
            batch = [(k, _jobs.pop(k)) for k in group]
            for k in group:
                _order.remove(k)
                _busy.add(k)
        saved, broke = [], False
        with _chrome_lock:
            if not _closing.is_set():
                try:
                    _chrome.start(job["browser"])
                    _chrome.shoot(job["url"], job["size"], [(j["page"], j["out"]) for _, j in batch], saved)
                except Exception:  # Chrome が止まった、時間切れなど。Chrome を閉じ、次に頼まれたときに立ち上げ直す
                    broke = True
                    try:
                        _chrome.stop()
                    except Exception:
                        pass
        with _cv:
            first = True
            for k, j in batch:
                _busy.discard(k)
                _asked.pop(k, None)
                if j["out"] in saved:
                    _failed.pop(k, None)
                elif not broke or first:
                    # ページが見つからないページと、Chrome が立ち上がらない・撮っている途中で止まったときの先頭の1件。しばらく撮らない
                    _failed[k] = time.time()
                    first = False
                # 途中で止まったときの残りのページは失敗にしない（画面が頼み直せば、また撮る）


def stop():
    """サーバーを止めるときに、縮小図の Chrome も閉じる。撮っている途中なら、その1回が終わるまで待つ（最大40秒）。"""
    _closing.set()
    got = _chrome_lock.acquire(timeout=40)
    try:
        _chrome.stop()
    finally:
        if got:
            _chrome_lock.release()


atexit.register(stop)


def prune(days=60):
    """古い縮小図を消す。撮ってから days 日を過ぎたもの、新しい順に KEEP 個を超えたもの、撮る途中で残ったファイル。
    30日使っていない Chrome の設定のフォルダ（前に使ったポートの分）も消す。起動のときと、そのあと1日ごとに行う。"""
    while True:
        if PROFILES.is_dir():
            for d in PROFILES.iterdir():
                try:
                    if d.is_dir() and d != _chrome.profile and d.stat().st_mtime < time.time() - 30 * 86400:
                        shutil.rmtree(d, ignore_errors=True)
                except OSError:
                    pass
        if THUMB_DIR.is_dir():
            now = time.time()
            files = []
            for f in THUMB_DIR.glob("*.png"):
                try:
                    m = f.stat().st_mtime
                    if (f.name.endswith(".part.png") and m < now - 3600) or m < now - days * 86400:
                        f.unlink()
                    elif not f.name.endswith(".part.png"):
                        files.append((m, f))
                except OSError:
                    pass
            for _, f in sorted(files, reverse=True)[KEEP:]:
                try:
                    f.unlink()
                except OSError:
                    pass
        time.sleep(86400)
