"""スライドの確認用サーバー。1つのポートで、スライドごとに異なる URL を使って表示する。

    python3 serve.py [--port 8790] [--root <探すフォルダ>]...

- /                    起動時の画面（スライドの一覧）
- /deck/<置き場所>      スライド（流れ・一覧・1枚の画面は deck.js が作る）
- /_assets/<ファイル>   スキルの assets/（deck.css、deck.js）
- /_themes/<名前>/<ファイル>  デザインテーマ（手元の置き場所の themes/ か、スキルの themes/。tokens.css、README、書体、テーマだけの部品の parts.css と 部品見本.html など）
- /_library/<ファイル>  汎用のライブラリ（library/。部品、構図の当たり）。parts.css は手元の置き場所の library/parts.css をつなげて返す
- /_icons/fluent/<名前>.svg?style=regular|filled  Fluent UI System Icons（日本語の呼び名も使える）
- /_icons/<アイコン集>/<ファイル名>.svg  Fluent 以外のアイコン集（各段のアイコンのフォルダか ~/icons/ の <アイコン集>/ に置いた SVG。自分、全社、手元、標準、~/icons/ の順に探す）
- /api/icons           アイコン集の一覧（名前、数、ライセンス）と日本語の呼び名。?lib=<アイコン集> でアイコンの名前の一覧
- /_shared/images/<パス>、/_shared/materials/<パス>  手元の置き場所の画像と資料（スライドでは <img src="/_shared/images/..."> と書く）
- /_shared/library/<パス>、/_shared/presets/<パス>  手元の置き場所に足した部品見本、手本ページ、シーン
- /_shared/rules/<パス>  手元の置き場所の基本ルール（rules/messaging/<名前>/、rules/design/<名前>/ の .md と .tsv）
- /_lib/<パス>          会社のライブラリ（全社/、個人/<ID>/。設定は scripts/tiers.py）。スライドでは <img src="/_lib/全社/画像/..."> と書く
- /_library/people.css?deck=<スライドの URL>  スライドが使っている他の人の部品の見た目（クラス名の頭の ID から）
- /api/decks           スライドの一覧（JSON）
- /api/thumb?src=...&draft=1|only=<id>  一覧の画面の縮小図（PNG。thumbs.py がヘッドレスの Chrome で撮り、~/.pawapo-shokunin/cache/thumbs/ に覚える。撮っている間は 202）
- /api/mtime?path=...  ファイルの更新時刻（画面の自動更新に使う）と、サーバーが古いか（serve.py が起動後に変わったか）
- /api/presets         伝え方、デザインテーマ、基本ルール（rules_msg、rules_design）の名前の一覧と、版・最終更新（概要の画面で、欄の名前が実在するかを示す）
- POST /api/edit       1枚の画面で直したテキストを、スライドのファイルに書く（直前の版を 版/ に残す。ローカルホストからだけ）

探すフォルダ: --root（何度でも）、なければ環境変数 SLIDES_ROOTS（os.pathsep 区切り）、なければ手元の置き場所の 設定.json の
"roots"（フォルダの並び）、なければ既定の2つ（スキルのリポジトリと、サーバーを動かしたフォルダ。ホームとドライブの直下は探さない）。
<section class="deck-info"> を持つ HTML だけをスライドとして扱う。版/ の中は数えない。シンボリックリンクのフォルダはたどらない
（リンク先も探すフォルダに入っていれば、そちらで見つかる）。スライドの URL は、探すフォルダに共通する親からの相対パス。
"""
import argparse
import hashlib
import html
import json
import mimetypes
import re
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import webbrowser
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

SKILL = Path(__file__).resolve().parent.parent
ASSETS = SKILL / "assets"
THEMES = SKILL / "themes"  # スキルに付属するテーマ（誰に配っても困らないもの）
# 手元の置き場所（スキルの外。プロジェクトをまたぐが、人や会社に結びつくもの）。既定は ~/.pawapo-shokunin/（作者の手元はリポジトリの shared/）。
# テーマ（themes/）、画像（images/）、資料（materials/）と、利用者が足したり直したりした伝え方（presets/content/）、
# 部品（library/parts.css と library/部品見本.html）、手本（library/手本ページ/手本ページ.html）を置く。
# スキルの中は更新で上書きされるので、利用者のものはここに置く（SLD-036。2026-11-17）
# 2026-11-17 に、標準・全社・個人の3段から探すようにした（SLD-029。scripts/tiers.py）。会社のライブラリの設定がなければ、
# 自分の置き場所は手元の置き場所（shared/）
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tiers import CORE, COMPANY, DEFAULT, PERSONAL, RULE_FILES, SHARED, STD_RULE, TEAM, library_root, my_id, people, prepare_personal, rule_dirs, rule_file, scope_css, settings, skill_settings, tier_of, tiers, uses_library  # noqa: E402
SHARED_LIBRARY = SHARED / "library"
DEFAULT_THEME = "コンサル・ミニマル・ブルー"  # 既定のテーマ。全社か手元の置き場所の 設定.json で変えられる（default_theme()）


def theme_dirs(others=True):
    """テーマを探すフォルダ（自分、全社、手元の置き場所、スキル、他の人の順）。"""
    return [t.path("themes") for t in tiers(others=others)]


# 名前を変えたテーマの、前の名前（前に作ったスライドの「テーマ」の欄と、設定.json の default_theme を読み替える）
THEME_ALIASES = {"シンプル": "コンサル・ミニマル・ブルー", "スタンダード": "コンサル・ミニマル・ブルー",
                 "実務コンサル": "コンサル・ボールド・ブラック", "ストラクチャー": "コンサル・ボールド・ブラック",
                 "図解提案": "コンサル・ソフト・パープル", "ビジュアル": "コンサル・ソフト・パープル",
                 "アナリティクス": "コンサル・フォーマル・グリーン", "コンサル・ソフト・ティール": "コンサル・ソフト・パープル"}


def theme_dir(name):
    """テーマの名前からフォルダを返す（自分、全社、手元の置き場所、スキル、他の人の順に探す）。なければ None。
    他の人のテーマも探すのは、引き継いだスライドがそのまま出るように（名前に ID が付くので、ぶつからない）。
    見つからない名前が前の名前（THEME_ALIASES）なら、今の名前で探す。"""
    for n in (name, THEME_ALIASES.get(name)):
        for d in theme_dirs():
            if n and (d / n / "tokens.css").is_file():
                return d / n
    return None


def theme_size(name=None):
    """テーマのページの大きさ (幅, 高さ) を px で返す。tokens.css の --w と --h を読む。読めなければ 1280x720。"""
    d = theme_dir(name) or theme_dir(default_theme())
    try:
        css = re.sub(r"/\*.*?\*/", "", (d / "tokens.css").read_text(encoding="utf-8"), flags=re.S)
        w, h = re.findall(r"(?<![\w-])--w\s*:\s*(\d+)px", css)[-1], re.findall(r"(?<![\w-])--h\s*:\s*(\d+)px", css)[-1]
        return int(w), int(h)
    except (OSError, TypeError, IndexError):
        return 1280, 720


def deck_size(path):
    """スライドのファイルが使うテーマの、ページの大きさ。"""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return theme_size()
    m = re.search(r"<dt>\s*(?:テーマ|デザイン)\s*</dt>\s*<dd>(.*?)</dd>", text, re.S)
    name = html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))).strip().split("\n")[0].strip() if m else ""
    return theme_size(name or None)


def default_theme():
    """スライドの「テーマ」が空のときに使うテーマ。全社か手元の置き場所の 設定.json に {"default_theme": "<テーマの名前>"} と書くと、
    そのテーマになる（会社に配るときに、既定を会社のテーマにする。2026-11-15）。書いていないか、そのテーマがなければコンサル・ミニマル・ブルー。"""
    for t in sorted((t for t in tiers() if t.key in ("company", "shared")), key=lambda t: t.key != "company"):  # 全社を先に見る
        try:
            name = json.loads((t.root / "設定.json").read_text(encoding="utf-8")).get("default_theme")
        except (OSError, ValueError, AttributeError):
            continue
        if name and theme_dir(name):
            return theme_dir(name).name
    name = skill_settings().get("default_theme")  # 配る側がスキルに入れた既定（skill/設定.json）
    if name and theme_dir(name):
        return theme_dir(name).name
    if theme_dir(DEFAULT_THEME):
        return DEFAULT_THEME
    names = theme_names()  # 付属の既定のテーマを外して配ったとき
    return names[0] if names else DEFAULT_THEME


def theme_names(others=False):
    """テーマの名前。画面の一覧では others=True で、他の人のものも出す。"""
    names = []
    only = skill_settings().get("themes")  # 配る側が、一覧に出す付属のテーマを絞っているとき（作者の手元では絞らない）
    only = set(only) if isinstance(only, list) and not is_author() else None
    for d in theme_dirs(others=others):
        if d.is_dir():
            names += [p.name for p in d.iterdir() if (p / "tokens.css").is_file() and p.name not in names
                      and (only is None or d.resolve() != THEMES.resolve() or p.name in only)]
    return sorted(names)


def theme_previews(name):
    """テーマの見本の画像（scripts/theme_preview.py が作る 見本画像/一覧.json）。画面の一覧のカードと、テーマの画面に出す。
    見本.html があれば、開く URL も返す（探すフォルダの外のテーマもあるので /_themes/ から開く）。"""
    d = theme_dir(name)
    out = {}
    if d and (d / "見本.html").is_file():
        out["model"] = f"/_themes/{quote(d.name)}/{quote('見本.html')}"
    try:
        data = json.loads((d / "見本画像" / "一覧.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return out
    url = lambda f: f"/_themes/{quote(d.name)}/{quote('見本画像')}/{quote(f)}"  # noqa: E731
    out["previews"] = [{"src": url(p["file"]), "title": p.get("title", ""), "id": p.get("id", "")} for p in data.get("pages", [])]
    out["card"] = [url(f) for f in data.get("card", [])]
    out["parts"] = [{"src": url(p["file"]), "title": p.get("title", ""), "id": p.get("id", "")} for p in data.get("parts", [])]
    out["parts_own"] = bool(data.get("parts_own"))
    return out


def tier_info(path):
    """ファイルの段の札、共有したかどうかの札、チームの中での持ち主。"""
    t = tier_of(path)
    return {"tier": t.label, "state": t.state, "who": t.who} if t else {"tier": "", "state": "", "who": ""}


def tier_label(path):
    """ファイルの段の札（デフォルト、チーム、パーソナル）。"""
    t = tier_of(path)
    return t.label if t else ""


THEME_PARTS = "旧部品/部品見本.html"  # テーマだけの旧部品の見本（themes/<名前>/旧部品/部品見本.html。見た目はテーマのフォルダの parts.css。2026-11-20 に退避した）


def split_names(v):
    """「、」で区切った名前の並びをリストにする（, と ， も区切りとして読む）。"""
    return [x.strip() for x in (v or "").replace("，", "、").replace(",", "、").split("、") if x.strip()]


def part_pages(tools, others=False):
    """部品の一覧に出すページ。library の部品見本のページに、各テーマの部品見本（themes/<名前>/部品見本.html）のページを足す。
    テーマの部品は、同じ役割（data-form）の共通の型のすぐ後ろに並べる。同じ役割がなければ同じ章の後ろ、それもなければ末尾。
    ページごとに、テーマのタグ（themes。空なら全テーマ）、一覧の画面での名前（key）、開く URL（src）、置き場所（file）を付ける。
    テーマの部品見本のページには、data-themes に書いていなくても、そのテーマのタグを付ける。"""
    def src_of(path):
        d = next((d for d in tools if Path(d["path"]).resolve() == path.resolve()), None)
        return "/deck/" + quote(d["rel"]) if d else None

    out = []
    lib = LIBRARY / "旧部品" / "部品見本.html"  # 2026-11-20 に退避した（docs/設計_デザインの持ち方.md）
    if lib.is_file():
        src = src_of(lib)
        for p in page_list(lib):
            out.append({**p, "key": p["id"], "src": src, "file": shown_path(lib.parent) + lib.name, "own": ""})
    for p in out:
        p["tier"] = DEFAULT
    extra = []
    # 自分、全社、手元の置き場所（others なら他の人も）に足した部品。スキルの更新で消えない
    for t in tiers(others=others):
        f = t.path("parts_html")
        if t.key == "std" or not f or not f.is_file():
            continue
        src = src_of(f) or t.url_of(f)
        for p in page_list(f):
            extra.append({**p, "key": f"{t.key}:{p['id']}", "src": src, "file": shown_path(f.parent) + f.name, "own": "",
                          "shared": True, "tier": t.label})
    for n in theme_names():
        f = theme_dir(n) / THEME_PARTS
        if not f.is_file():
            continue
        # 探すフォルダの外にあるテーマ（手元の置き場所など）は /deck/ で開けないので、/_themes/ から開く
        src = src_of(f) or f"/_themes/{quote(n)}/{quote(THEME_PARTS)}"
        for p in page_list(f):
            p["themes"] = [n] + [x for x in p["themes"] if x != n]
            extra.append({**p, "key": f"{n}:{p['id']}", "src": src, "file": shown_path(f.parent) + f.name, "own": n,
                          "tier": tier_label(f)})
    for p in extra:
        fs = set(split_names(p["form"]))
        at = ([i for i, x in enumerate(out) if fs & set(split_names(x["form"]))]
              or [i for i, x in enumerate(out) if p["chapter"] and x["chapter"] == p["chapter"]])
        out.insert(at[-1] + 1 if at else len(out), p)
    return out




def shown_path(p):
    """画面に出す置き場所（スキルのリポジトリからの相対。外ならそのまま）。"""
    try:
        return str(p.relative_to(SKILL.parent)) + "/"
    except ValueError:
        return str(p) + "/"
LIBRARY = SKILL / "library"
# アイコンの置き場所（SLD-051。2026-11-19）。各段のアイコンのフォルダ（標準は skill/icons/、手元は shared/icons/、
# 全社と自分は会社のライブラリの アイコン/）の下のフォルダを1つのアイコン集として扱う（スライドでは data-icon="<フォルダ名>:<ファイル名>"）。
# Fluent UI System Icons はスキルに同梱した（skill/icons/fluent/。大きさは1つ）。探す順は自分、全社、手元、標準、最後にスキルの外の
# ~/icons/（環境変数 SLIDES_ICONS。人に配れないもの）。同じアイコン集に同じ名前があれば、先の段のものを使う。
# フォルダに _lib.json を置くと、表示名などを書ける
ICONS = Path(os.environ.get("SLIDES_ICONS", "~/icons")).expanduser()
# Windows のコンソールやパイプでも日本語が化けないように、出力を UTF-8 にそろえる
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
ICON_ALIAS = {
    "人": "person", "自分": "person", "ユーザー": "person", "複数人": "people", "チーム": "people_team",
    "会議": "people_audience", "吹き出し": "chat", "会話": "chat_multiple", "書類": "document",
    "文書": "document_text", "フォルダ": "folder", "メール": "mail", "カレンダー": "calendar",
    "時計": "clock", "チェック": "checkmark_circle", "注意": "warning", "情報": "info",
    "電球": "lightbulb", "検索": "search", "設定": "settings", "グラフ": "data_bar_vertical",
    "上昇": "arrow_trending", "目標": "target", "鍵": "lock_closed", "ロボット": "bot", "AI": "sparkle",
    "ビジネス": "briefcase", "かばん": "briefcase", "解決済み": "checkmark_circle", "ツール": "developer_board",
    "道具箱": "toolbox", "工具": "wrench",
}


def icon_roots():
    """アイコンを探すフォルダと段の札の並び（自分、全社、標準、他の人、~/icons/ の順）。札は (段, 共有したかどうか, チームの中での持ち主)。
    標準の段は空。~/icons/ は本人の手元のものなのでパーソナル。"""
    ts = tiers(others=True)
    out = [(t.path("icons"), ("" if t.key == "std" else t.label, t.state, t.who)) for t in ts]
    return out + [(ICONS, (PERSONAL, ts[0].state, ""))]


def icon_lib_dirs(lib):
    """アイコン集 lib のフォルダと段の札の並び（探す順。あるものだけ）。"""
    return [(d / lib, label) for d, label in icon_roots() if (d / lib).is_dir()]


def fluent_file(name, style):
    """Fluent のアイコンのファイル。段の順に探し、段の中では大きさ 24 を優先し、なければ近いものを使う。"""
    name = ICON_ALIAS.get(name, name)
    style = "regular" if style == "regular" else "filled"
    for d, _ in icon_roots():
        cands = [d / "fluent" / f"{name}_{size}_{style}.svg" for size in (24, 20, 28, 32, 48, 16, 12)]
        # 大きさを外して1種類ずつ置いた形（fluent/<名前>.svg が filled、fluent_regular/<名前>.svg が regular）
        cands.append(d / ("fluent" if style == "filled" else "fluent_regular") / f"{name}.svg")
        for f in cands:
            if f.is_file():
                return f
    return None


def fluent_svg(name, style):
    """Fluent のアイコンを、色を currentColor にして返す。"""
    f = fluent_file(name, style)
    if not f:
        return None
    for _ in range(3):  # OneDrive でクラウドにだけあるファイルは、読み込みの途中で失敗することがある
        try:
            return f.read_text(encoding="utf-8").replace("<svg ", '<svg fill="currentColor" ', 1)
        except OSError:
            time.sleep(0.3)
    return None
# アイコン集の _lib.json に書けるもの: name（表示名）、license（ライセンスと使い方の注意）、url（入手先）、
# mono（true なら一色のアイコンとして、色を currentColor に置き換えて返す。CSS の color で色を変えられる）
ICON_SKIP = {"fluent_regular"}  # 独立したアイコン集でないフォルダ（Fluent の regular を大きさなしで置いた形）
FLUENT_META = {"name": "Fluent UI System Icons", "license": "MIT（Microsoft）。標準で使えるアイコンです。", "url": "https://github.com/microsoft/fluentui-system-icons", "mono": True}


def icon_lib_meta(d):
    """アイコン集のフォルダ d の _lib.json。なければ、同じ名前のアイコン集のほかの段のフォルダの _lib.json を探す。"""
    if d.name == "fluent":
        return dict(FLUENT_META)
    meta = {"name": d.name, "license": "", "url": "", "mono": False}
    for x in [d] + [x for x, _ in icon_lib_dirs(d.name) if x != d]:
        try:
            meta.update(json.loads((x / "_lib.json").read_text(encoding="utf-8")))
            break
        except (OSError, ValueError):
            pass
    return meta


_icon_cache = {}


def icon_names(lib):
    """アイコン集の中のアイコンの名前。[名前, ある形, 段の札, 共有したかどうか, チームの中での持ち主]。Fluent は大きさと形を外した名前と、ある形（f: 塗り、r: 線画）。
    同じ名前が複数の段にあれば、先の段の札を付ける（標準の札は空）。フォルダの更新時刻で覚えておく。"""
    if lib == "fluent":
        dirs = icon_lib_dirs("fluent") + [(d, label) for d, label in icon_lib_dirs("fluent_regular")]
    else:
        dirs = icon_lib_dirs(lib)
    try:
        key = (lib,) + tuple((str(d), label, d.stat().st_mtime) for d, label in dirs)
    except OSError:
        return []
    if key in _icon_cache:
        return _icon_cache[key]
    m, tier = {}, {}
    for d, label in dirs:
        for f in sorted(os.listdir(d)):
            if not f.endswith(".svg") or f.startswith(("_", ".")):
                continue
            if lib != "fluent":
                n, st = f[:-4], ""
            elif d.name == "fluent_regular":
                n, st = f[:-4], "r"
            else:
                g = re.match(r"(.+?)_\d+_(filled|regular)\.svg$", f)
                if not g and re.search(r"_\d+_\w+\.svg$", f):
                    continue  # 大きさ付きの、塗りでも線画でもない形（LTR など）は数えない
                n, st = (g.group(1), g.group(2)[0]) if g else (f[:-4], "f")
            m.setdefault(n, set()).add(st)
            tier.setdefault(n, label)
    out = [[n, "".join(sorted(v - {""})), *tier[n]] for n, v in sorted(m.items())]
    _icon_cache[key] = out
    return out


def icon_libs():
    """アイコン集の一覧（Fluent を先に、ほかは名前の順）。by_tier は持ち主の段ごとのアイコンの数。family_tiers はそのアイコン集が属する段（中身が空なら、フォルダがある段）。"""
    ids = []
    for d, _ in icon_roots():
        if d.is_dir():
            ids += [x.name for x in sorted(d.iterdir(), key=lambda x: x.name)
                    if x.is_dir() and x.name not in ICON_SKIP and not x.name.startswith((".", "_")) and x.name not in ids]
    ids = (["fluent"] if "fluent" in ids else []) + sorted(x for x in ids if x != "fluent")
    libs = []
    for lib in ids:
        dirs = icon_lib_dirs(lib)
        names, by_tier = icon_names(lib), {}
        for x in names:
            for k in {x[2] or DEFAULT} | ({TEAM} if x[4] else set()):  # 自分が共有したものは、パーソナルとチームの両方で数える
                by_tier[k] = by_tier.get(k, 0) + 1
        whos = sorted({x[4] for x in names if x[4]})
        libs.append({"id": lib, "n": len(names), "by_tier": by_tier, "whos": whos,
                     # ほかの人が共有したものだけのアイコン集。段を選ばない一覧には出さない
                     "others": bool(whos) and all(x[2] == TEAM and x[4] != COMPANY for x in names),
                     "family_tiers": list(by_tier) or list(dict.fromkeys(label[0] or DEFAULT for _, label in dirs)), **icon_lib_meta(dirs[0][0])})
    return libs


def lib_svg(lib, name):
    """Fluent 以外のアイコン集の SVG（段の順に探す）。mono のアイコン集は、色（fill、stroke）を currentColor に置き換える。"""
    for d, _ in icon_lib_dirs(lib):
        try:
            f = (d / f"{name}.svg").resolve()
            f.relative_to(d.resolve())
            svg = f.read_text(encoding="utf-8")
            break
        except (OSError, ValueError):
            continue
    else:
        return None
    if icon_lib_meta(d).get("mono"):
        svg = re.sub(r'(fill|stroke)="(?!none)[^"]*"', r'\1="currentColor"', svg)
        svg = re.sub(r'(fill|stroke):\s*(?!none)[^;"]+', r'\1:currentColor', svg)
        if "fill=" not in svg.split(">", 1)[0]:
            svg = svg.replace("<svg ", '<svg fill="currentColor" ', 1)
    return svg


SELF_MTIME = Path(__file__).stat().st_mtime  # 起動後に serve.py が変わったら、自分で立て直す（構文に誤りがあれば、画面に「サーバーが古い」と出す）
OLD_STAGES = {"ねらい": "ページ割り", "骨子": "ページ割り", "役割": "ページ割り", "構図": "ラフ", "清書": "作り込み"}  # 2026-11-05 と 2026-11-12 にページの段階の名前を変えた
STAGES = ("ページ割り", "ラフ", "作り込み")


def only_page(data, pid):
    """?print&only=<id> のとき、HTML から <id> 以外のページ（section.slide）とコメントを除いて返す。
    deck.js も同じページだけを残すので、見た目は変わらない。縮小図が多い一覧の画面で、iframe ごとにスライド全体を読まずに済む。"""
    text = data.decode("utf-8", "replace")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    def keep(m):
        mid = re.search(r'\bid="([^"]*)"', m.group(1))
        return m.group(0) if mid and mid.group(1) == pid else ""
    text = re.sub(r'(<section class="slide[^"]*"[^>]*>).*?</section>', keep, text, flags=re.S)
    return text.encode("utf-8")


def default_roots():
    env = os.environ.get("SLIDES_ROOTS", "")
    if env.strip():
        return [Path(r).expanduser() for r in env.split(os.pathsep) if r.strip()]
    try:
        conf = json.loads((SHARED / "設定.json").read_text(encoding="utf-8")).get("roots") or []
    except (OSError, ValueError, AttributeError):
        conf = []
    if conf:
        cands = [Path(r).expanduser() for r in conf]
    else:
        # ホームやドライブの直下を探すと、一覧を出すたびに数秒かかる（2026-11-17。配布物の既定を利用者向けにした）
        cwd = Path.cwd()
        cands = [SKILL.parent] + ([cwd] if cwd not in (Path.home(), Path(cwd.anchor)) and SKILL.parent not in (cwd, *cwd.parents) else [])
    return [r for r in cands if r.is_dir()] or [SKILL.parent]


def root_for(deck):
    """1本のスライドを一時的なサーバーで開くときの根。探すフォルダの中ならそのフォルダ（親の画像も読めるように）、外ならスライドのフォルダ。"""
    deck = Path(deck).resolve()
    for r in default_roots():
        r = r.resolve()
        if r in deck.parents:
            return r
    return deck.parent


def under(path, root):
    try:
        Path(path).relative_to(root)
        return True
    except ValueError:
        return False


SKIP_DIRS = {"node_modules", "版", "__pycache__", "venv", ".venv", "Library"}
MARK = b'class="deck-info"'
CLOUD_ONLY = 0x400000 | 0x1000  # FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS、FILE_ATTRIBUTE_OFFLINE


class DeckParser(HTMLParser):
    """deck-info の名前と項目（dt / dd）、各ページの段階と章を読む。"""

    def __init__(self):
        super().__init__()
        self.name, self.info, self.stages, self.chapters = "", {}, [], []
        self._in_info = self._in_name = False
        self._dt = None
        self._buf = None
        self._depth = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        if tag == "section" and "deck-info" in cls:
            self._in_info, self._depth = True, 0
        if tag == "section" and "slide" in cls:
            st = a.get("data-stage") or "ページ割り"
            st = OLD_STAGES.get(st, st)
            self.stages.append(st if st in STAGES else "ページ割り")
            self.chapters.append(a.get("data-chapter") or "")
        if not self._in_info:
            return
        if tag == "section":
            self._depth += 1
        if "deck-name" in cls:
            self._in_name = True
        elif tag == "dt":
            self._buf = []
        elif tag == "dd":
            self._buf = []
        elif tag in ("br", "li", "p") and self._buf is not None:
            self._buf.append("\n")

    def handle_endtag(self, tag):
        if not self._in_info:
            return
        if tag == "section":
            self._depth -= 1
            if self._depth <= 0:
                self._in_info = False
        elif tag in ("h1", "h2", "div") and self._in_name:
            self._in_name = False
        elif tag == "dt" and self._buf is not None:
            self._dt, self._buf = "".join(self._buf).strip(), None
        elif tag == "dd" and self._buf is not None and self._dt:
            self.info[self._dt] = "".join(self._buf).strip()
            self._dt, self._buf = None, None

    def handle_data(self, data):
        if self._in_name:
            self.name += data
        elif self._buf is not None:
            self._buf.append(data)


_cache = {}
OPEN_RE = re.compile(r"<b>(未定|未決|迷っていること|あとで決める)</b>")


def read_deck(path):
    st = path.stat()
    hit = _cache.get(path)
    if hit and hit[0] == st.st_mtime:
        return hit[1]
    text = path.read_text(encoding="utf-8", errors="replace")
    p = DeckParser()
    p.feed(text)
    # 未定のあるページの数（ページのメモの「未定」と、古い「未決」「迷っていること」「あとで決める」）
    opened = sum(1 for s in text.split('<section class="slide')[1:] if OPEN_RE.search(s.split("</section>")[0]))
    deck = {"name": p.name.strip() or path.stem, "info": p.info, "stages": p.stages,
            "chapters": p.chapters, "mtime": st.st_mtime, "open": opened}
    _cache[path] = (st.st_mtime, deck)
    return deck


def find_decks(roots, base=None):
    if isinstance(roots, (str, Path)):
        roots = [roots]
    roots = [Path(os.path.abspath(Path(r).expanduser())) for r in roots]
    base = base or common_base(roots)
    decks, seen = [], set()
    for root in roots:
        decks += _walk(root, base, seen)
    decks.sort(key=lambda d: -d["mtime"])
    return decks


def common_base(roots):
    if len(roots) == 1:
        return roots[0]
    try:
        return Path(os.path.commonpath([str(r) for r in roots]))
    except ValueError:  # Windows で別のドライブにまたがるとき: 最初のフォルダと同じドライブのものだけを使う
        drive = roots[0].drive
        kept = [r for r in roots if r.drive == drive]
        print(f"別のドライブにある探すフォルダは使わない: {'、'.join(str(r) for r in roots if r.drive != drive)}", file=sys.stderr)
        roots[:] = kept
        return common_base(kept)


def _walk(root, base, seen):
    decks = []
    for dirpath, dirnames, filenames in os.walk(root):
        if Path(dirpath).resolve() == ASSETS:  # ひな形はスライドに数えない
            continue
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS
                       and not d.startswith("skills-removed") and not d.startswith("skills-archived")]
        theme_folder = "tokens.css" in filenames  # テーマのフォルダの見本、部品、ストックは、テーマの画面と部品の探し方で使うので、スライドの一覧には出さない
        for f in filenames:
            if not f.endswith(".html") or (theme_folder and f in ("見本.html", "部品.html", "ストック.html")):
                continue
            path = Path(dirpath) / f
            try:
                st = path.stat()
                if st.st_size > 8_000_000:
                    continue
                # OneDrive などでクラウドにだけあるファイルは、読むとダウンロードが始まるので飛ばす（Windows）
                if getattr(st, "st_file_attributes", 0) & CLOUD_ONLY:
                    continue
                with open(path, "rb") as fh:
                    if MARK not in fh.read(200_000):
                        continue
                real = path.resolve()
                if real in seen:
                    continue
                seen.add(real)
                d = dict(read_deck(path))
            except OSError:
                continue
            d["rel"] = path.relative_to(base).as_posix()
            d["path"] = str(path)
            # スキル付属のスライド（部品見本、手本ページ、サンプル）と、テーマの部品見本（手元の置き場所のテーマも）。作業中のスライドの一覧には出さない
            d["tool"] = (under(real, SKILL) or (real.as_posix().endswith(THEME_PARTS) and any(under(real, t.resolve()) for t in theme_dirs() if t.is_dir()))
                         or any(x and under(real, x.resolve()) for t in tiers(others=True) if t.key != "std"
                                for x in (t.path("parts_html"), t.path("pages"), t.path("stock"))))  # 各段の部品見本、手本ページ、ストック
            decks.append(d)
    return decks


class DeckList:
    """スライドの一覧を覚えておく。古くなったら（TTL 秒）、前の一覧を返しながら裏で探し直す。"""
    TTL = 30

    def __init__(self, roots, base):
        self.roots, self.base = roots, base
        self.decks, self.at, self.busy = None, 0.0, False
        self.lock = threading.Lock()

    def _refresh(self):
        decks = find_decks(self.roots, self.base)
        with self.lock:
            self.decks, self.at, self.busy = decks, time.time(), False

    def get(self):
        if self.decks is None:
            self._refresh()
        elif time.time() - self.at > self.TTL and not self.busy:
            self.busy = True
            threading.Thread(target=self._refresh, daemon=True).start()
        return self.decks


def project_of(d):
    """スライドの一覧でまとめる名前。欄「プロジェクト」、なければ古い欄「シリーズ」（回は外す）、なければパスの Projects/<名前>、
    なければスライドのフォルダの名前。"""
    v = first_line(d["info"].get("プロジェクト", ""))
    if v:
        return v
    v = re.sub(r"\s*[（(]?第?\d+回[）)]?\s*$", "", first_line(d["info"].get("シリーズ", ""))).strip()
    if v:
        return v
    parts = d["rel"].split("/")
    if "Projects" in parts[:-2]:
        return parts[parts.index("Projects") + 1]
    return parts[-2] if len(parts) > 1 else "（フォルダなし）"


def first_line(s):
    return next((l.strip() for l in s.splitlines() if l.strip()), "")


def summary(s):
    """目的の要約に使う1行。「次の2つ。」のような前置きの行は飛ばす。"""
    for l in (x.strip() for x in s.splitlines()):
        if l and not re.search(r"(次の.{0,4}つ|以下の.{0,6})[。：:]?$|[：:]$", l):
            return l
    return first_line(s)


def when_text(t):
    lt, now = time.localtime(t), time.localtime()
    if lt.tm_year == now.tm_year and lt.tm_yday == now.tm_yday:
        return time.strftime("今日 %H:%M", lt)
    if lt.tm_year == now.tm_year and lt.tm_yday == now.tm_yday - 1:
        return time.strftime("昨日 %H:%M", lt)
    return time.strftime("%Y/%m/%d" if lt.tm_year != now.tm_year else "%m/%d", lt)


def deck_item(d):
    """一覧の画面に渡すスライドの情報。"""
    info, st = d["info"], d["stages"]
    return {"rel": d["rel"], "name": d["name"], "purpose": summary(info.get("目的", "")),
            "project": project_of(d), "n": len(st),
            "stages": {k: st.count(k) for k in STAGES}, "open": d.get("open", 0), "t": d["mtime"],
            "when": when_text(d["mtime"]),
            "content": first_line(info.get("伝え方", "")),
            "theme": first_line(info.get("テーマ", "") or info.get("デザイン", "")),
            "size": list(theme_size(first_line(info.get("テーマ", "") or info.get("デザイン", "")) or None))}


def _tier_css(t):
    """段の parts.css。個人の段は、持ち主の ID で始まる指定だけを残す（tiers.scope_css）。読み飛ばしがあれば注記を付ける。"""
    f = t.path("parts_css")
    if not f or not f.is_file():
        return ""
    css = f.read_text(encoding="utf-8")
    note = f"\n\n/* ---- {t.label}（{shown_path(f.parent)}{f.name}） ---- */\n"
    if t.owner:
        css, dropped = scope_css(css, t.owner)
        if dropped:
            note += f"/* 注意: .{t.owner}- で始まらない指定を {dropped} 個読み飛ばした（個人の部品は ID を頭に付ける） */\n"
            print(f"注意: {f} で、.{t.owner}- で始まらない指定を {dropped} 個読み飛ばした", file=sys.stderr)
    return note + css


def tier_parts_css():
    """標準の部品の見た目に、手元の置き場所、全社、自分の部品の見た目を、この順につなげる（後ろが勝つ）。"""
    css = (LIBRARY / "parts.css").read_text(encoding="utf-8")
    for t in reversed([t for t in tiers() if t.key != "std"]):
        css += _tier_css(t)
    return css


def people_css(deck):
    """スライドが使っている他の人の部品の見た目。クラス名の頭の ID（.yamada- など）から、その人の parts.css を読む。"""
    me = my_id()
    try:
        text = Path(deck).read_text(encoding="utf-8") if deck else ""
    except OSError:
        return ""
    ids = {c.split("-", 1)[0] for v in re.findall(r'class="([^"]*)"', text) for c in v.split() if "-" in c}
    css = ""
    for t in tiers(others=True):
        if t.owner and t.owner != me and t.owner in ids:
            css += _tier_css(t)
    return css


def kit_data(work, tools, others=True):
    """スキルの持ち物: シーン、デザインテーマ、見本のスライド、手引き。使用数は作業中のスライドだけを対象に数える。
    素材には段の札（tier。デフォルト、チーム、パーソナル）、共有したかどうか（state）、チームの中での持ち主（who）を付ける。"""
    pr = presets(others)

    def used(key, name, default):
        n = 0
        for d in work:
            v = first_line(d["info"].get(key, "") or (d["info"].get("デザイン", "") if key == "テーマ" else ""))
            names = [ALIASES.get(x, x) for x in split_names(v)] or [default]
            n += name in names
        return n

    def deck_of(sub, pages=False):
        """スキルに付属するスライドのうち、パスに sub を含むもの（部品見本、手本ページ、進め方の例、作例）。
        pages=True なら、ページの一覧（id、分類、タイトル、ねらい、使うクラス）も付ける。"""
        d = next((d for d in tools if sub in d["rel"] and under(Path(d["path"]).resolve(), SKILL.resolve())), None)
        if not d:
            return None
        out = {"rel": d["rel"], "n": len(d["stages"])}
        if pages:
            out["pages"] = page_list(d["path"])
        return out

    # 部品: library の部品見本と、各テーマの部品見本をまとめて出す（テーマのタグ付き）
    parts = deck_of("library/旧部品/部品見本", True)
    if parts:
        parts["pages"] = part_pages(tools, others)
    # 部品: 写して使う図の組み方の見本（library/部品/部品.html。2026-11-20）
    kata = deck_of("library/部品/部品", True)
    kpage = deck_of("library/ストック/ストック.html", True)  # 仕上がったページの見本
    kadv = deck_of("library/技法/技法", True)  # 部品では表せないときの、込み入った図の見本（2026-11-21）
    for kd in (kata, kpage, kadv):  # 見本の表紙は一覧に出さない
        if kd:
            kd["pages"] = [p for p in kd["pages"] if p.get("chapter") != "表紙"]
    # ストック: スキルのストックに、ほかの段（パーソナル、チーム）のストックを足す。ページに段の札を付ける
    kpage = kpage or {"rel": "", "n": 0, "pages": []}
    hide_std = hide_default_stock()
    if hide_std:  # 配る側が、付属のストックを出さないと決めている
        kpage = {**kpage, "pages": []}
    for p in kpage["pages"]:
        p["tier"] = DEFAULT
    for t in tiers(others=others):
        f = t.path("stock")
        if t.key == "std" or not f or not f.is_file():
            continue
        d = next((d for d in tools if Path(d["path"]).resolve() == f.resolve()), None)
        src = "/deck/" + quote(d["rel"]) if d else t.url_of(f)
        kpage["pages"] += [{**p, "key": f"{t.key}:{p['id']}", "src": src, "file": shown_path(f.parent) + f.name, "tier": t.label, "state": t.state, "who": t.who}
                           for p in page_list(f) if p.get("chapter") != "表紙"]
    kpage["n"] = len(kpage["pages"])
    # メニューに出す段: デフォルト、チーム、パーソナルの順。チームは、会社のライブラリを使う設定なら、見つからないときも出す（案内を見せる）
    in_tier = lambda p, x: p["tier"] == x or (x == TEAM and p.get("who"))  # noqa: E731 自分が共有したものは、チームにも出す
    stock_tiers = [x for x in (DEFAULT, TEAM, PERSONAL) if not (x == DEFAULT and hide_std) and not (x == TEAM and not uses_library())]
    stock_tiers = [{"label": x, "n": sum(1 for p in kpage["pages"] if in_tier(p, x))} for x in stock_tiers]
    # 手本: スキルの手本ページに、ほかの段の手本ページを足す
    pages = deck_of("手本ページ", True)
    if pages:
        for p in pages["pages"]:
            p["tier"] = DEFAULT
    for t in tiers(others=others):
        f = t.path("pages")
        if t.key == "std" or not f or not f.is_file():
            continue
        d = next((d for d in tools if Path(d["path"]).resolve() == f.resolve()), None)
        src = "/deck/" + quote(d["rel"]) if d else t.url_of(f)
        extra = [{**p, "key": f"{t.key}:{p['id']}", "src": src, "file": shown_path(f.parent) + f.name, "shared": True,
                  "tier": t.label} for p in page_list(f)]
        pages = pages or {"rel": "", "n": 0, "pages": []}
        pages["pages"] = pages["pages"] + extra
        pages["n"] += len(extra)

    data = {
        "content": [{"name": n, "desc": pr["content_desc"].get(n, ""), "default": n == pr["default_content"],
                     "used": used("伝え方", n, pr["default_content"]), "path": pr["content_path"][n],
                     **pr["content_tier"][n],
                     "example": deck_of(f"examples/{n}の作例"),
                     **pr["content_meta"][n]} for n in pr["content"]]
                   + [{**x, "draft": True, "default": False, "used": 0, "example": deck_of(f"examples/{x['name']}の作例")}
                      for x in pr["content_drafts"]],
        "themes": [{"name": n, "desc": pr["theme_desc"].get(n, ""), "default": n == pr["default_theme"],
                    "used": used("テーマ", n, pr["default_theme"]), "path": shown_path(theme_dir(n)),
                    "readme": f"/_themes/{quote(n)}/README.md", **tier_info(theme_dir(n)),
                    "sample": deck_of(f"themes/{n}/スタイル見本"), **theme_previews(n),
                    **pr["theme_meta"][n]} for n in pr["themes"]],
        # 基本ルール（メッセージングとデザイン）の組。使用数は、欄が空のスライドを既定の組として数える
        **{kind: [{**x, "default": x["name"] == pr[RULE_DEFAULT_KEY[kind]], "used": used(RULE_FIELD[kind], x["name"], pr[RULE_DEFAULT_KEY[kind]])}
                  for x in pr[kind + "_items"]]
           + [{**x, "default": False, "used": 0} for x in pr[kind + "_drafts"]] for kind in RULE_FILES},
        # 文書（/_doc/ で読む）。skill はスキル本体、steps はステップ、guides は手引きなどの文書、start はヘルプ
        "docs": {**skill_docs(), "start": ["docs/はじめかた.md"]},
        "stock_tiers": stock_tiers,
        "decks": {"kata": kata, "kadv": kadv, "kpage": kpage, "parts": parts, "pages": pages, "help": {"url": "/guide/"} if GUIDE.is_file() else None, "steps": deck_of("examples/進め方の例"), "process": deck_of("examples/サンプル提案")},
        # スキルに付属する作例（examples/）。作業中のスライドの一覧には出さないので、作例として持つ
        "examples": [deck_item(d) for d in tools if d["rel"].split("/")[-2:-1] == ["examples"]],
        "icons": icon_libs(),  # アイコン集の一覧（名前の一覧は画面が /api/icons?lib= で取る）
        # 会社のライブラリ。missing は、使う設定なのに見つからないときの、探したフォルダ
        "library": {"root": str(library_root() or ""), "id": my_id() or "", "people": people(), "missing": settings().get("missing", ""),
                    "uses": uses_library(),
                    "write": shown_path(tiers()[0].root), "personal": short_home(tiers()[0].root)},
    }
    return for_viewer(data)


def short_home(p):
    """ホームフォルダの中なら ~/ で始まる形にする。"""
    try:
        return "~/" + Path(p).relative_to(Path.home()).as_posix()
    except ValueError:
        return str(p)


def reveal_personal():
    """自分の置き場所を、Finder やエクスプローラーで開く。開くのは決まったフォルダだけ。"""
    d = tiers()[0].root
    try:
        d.mkdir(parents=True, exist_ok=True)
        cmd = ["open", str(d)] if sys.platform == "darwin" else ["explorer", str(d)] if os.name == "nt" else ["xdg-open", str(d)]
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        return 500, {"error": str(e), "path": short_home(d)}
    return 200, {"path": short_home(d)}


GUIDE = SKILL / "examples" / "使い方.html"  # 使い方のスライド。探すフォルダの設定に関わらず /guide/ で開く
WELCOMED = SHARED / ".案内済み"  # 使い方のスライドを、ブラウザで一度開いた印


def first_run():
    """使い方のスライドを、まだ一度も開いていない利用者か。"""
    return GUIDE.is_file() and not is_author() and not WELCOMED.exists()


def mark_welcomed():
    if is_author():  # 作者の手元には印を残さない
        return 200, {"ok": True}
    try:
        WELCOMED.parent.mkdir(parents=True, exist_ok=True)
        WELCOMED.touch()
    except OSError as e:
        return 500, {"error": str(e)}
    return 200, {"ok": True}


TAB_ALIVE = 70  # 画面が開いているとみなす秒数。裏のタブはブラウザが確認を1分に1回まで間引く
TABS = {}  # 開いている画面: タブの ID → (最後の確認の時刻, 見ている URL のパス)
TABS_LOCK = threading.Lock()


def tab_seen(tab, path):
    if not tab:
        return
    now = time.time()
    with TABS_LOCK:
        TABS[tab[:40]] = (now, unquote(path))
        for k in [k for k, v in TABS.items() if now - v[0] > TAB_ALIVE]:
            del TABS[k]


def tab_gone(tab):
    with TABS_LOCK:
        TABS.pop(tab[:40], None)


def tab_open(path=None):
    """画面が開いているか。path があれば、そのスライドを開いているか。"""
    now = time.time()
    with TABS_LOCK:
        return any(now - t < TAB_ALIVE and (path is None or p == unquote(path)) for t, p in TABS.values())


def open_guide(port):
    """初めて起動したときに、ブラウザで使い方のスライドを開く。開けない環境では何もしない。"""
    try:
        webbrowser.open(f"http://127.0.0.1:{port}/guide/#1")
    except (webbrowser.Error, OSError):
        pass


def hide_default_stock():
    """付属のストックを出さないか（配る側の設定 skill/設定.json の hide_default_stock。作者の手元では出す）。"""
    return skill_settings().get("hide_default_stock") is True and not is_author()


def is_author():
    """スキルの作者の手元か（手元の置き場所の 設定.json の edit_skill）。"""
    try:
        return json.loads((SHARED / "設定.json").read_text(encoding="utf-8")).get("edit_skill") is True
    except (OSError, ValueError, AttributeError):
        return False


def skill_docs():
    """画面の「スキル本体」に出す、AI が読む指示の文書。ファイルを足せば自動で並ぶ（配らない文書は、配る分に入らないので出ない）。"""
    rel = lambda f: f.relative_to(SKILL).as_posix()  # noqa: E731
    guides = [SKILL / "docs" / n for n in ("はじめかた.md", "スライドの形式.md", "持ち物と置き場所.md", "画面.md")]
    guides += sorted(f for f in (SKILL / "docs").glob("手引き_*.md") if "旧部品" not in f.name)
    guides += [SKILL / "docs" / "第三者のライセンス.md", SKILL / "core" / "README.md", SKILL / "presets" / "README.md",
               SKILL / "scripts" / "pptx" / "README.md"]
    return {"skill": ["SKILL.md"], "steps": [rel(f) for f in sorted((SKILL / "steps").glob("*.md"))],
            "guides": [rel(f) for f in guides if f.is_file()]}


def scene_summary(rel):
    """シーンの概要。「どんな場面か」の項目と、このシーンで決まることの見出し（本文は画面が path から読む）。"""
    text = re.sub(r"<!-- (?:/?dev|ship:.*?) -->", "", (SKILL / rel).read_text(encoding="utf-8"), flags=re.S)
    facts, covers, sec, closed = [], [], "", False
    for line in text.splitlines():
        if line.startswith("## "):
            sec = line[3:].strip()
            name = re.sub(r"（.*", "", sec)
            if name not in ("どんな場面か", "制約", "根拠", "未定", "変更履歴"):
                covers.append(name)
        elif sec == "どんな場面か" and not closed:
            m = re.match(r"- ([^:：]{1,16})[:：]\s*(.+)", line)
            if m:
                facts.append([m.group(1), m.group(2)])
            elif facts and line.strip():
                closed = True
    return {"facts": facts, "covers": covers}


def stock_tips(memo):
    """ストックのメモの「構図」から、使う人に要る文（外してよいもの、変えてよい所）だけを取り出す。
    メモの本体は HTML の aside.memo に残り、Claude が写すときに読む。"""
    m = re.search(r"<b>構図</b>(.*)", memo, re.S)
    out = []
    for li in re.findall(r"<li>((?:(?!<li>|<ul>).)*?)</li>", m.group(1) if m else "", re.S):
        text = html.unescape(re.sub(r"<[^>]+>", "", li))
        text = re.sub(r"（(?:デザイン|メッセージング)(?:制約|方法)[^）]*）", "", text)
        for sentence in re.split(r"(?<=。)", text):
            sentence = sentence.strip().rstrip("。")
            if not re.search("使うとき|外す|外して|変えてよい|変えるとき|変えたら|増やす|減らす|増えたら|数は", sentence):
                continue
            if re.search(r"--|data-|\.[a-z]|SVG|CSS|座標|px", sentence):
                continue
            out.append(re.sub(r"^作り込んだ例なので、使うときは要らないものを外す（(.+)）$", r"外してよいもの: \1", sentence))
    return out[:3]


def for_viewer(kit):
    """画面に渡す持ち物を、見る人に合わせて整える。スキルに付属のものも含め、本文、README、変更履歴、メモはだれにでも見せる。
    利用者には、スキルに付属の準備中のシーンと、配らない見本（旧部品、旧手本、技法）を渡さない。"""
    kit["author"] = is_author()
    for x in kit["content"]:
        if x.get("tier") == DEFAULT and x.get("path") and not x.get("draft"):
            x.update(scene_summary(x["path"]))  # 向いている場面と、このシーンで AI が調整すること（本文は path から読む）
    for p in (kit["decks"].get("kpage") or {}).get("pages", []):
        if p.get("tier") == DEFAULT:  # 付属のストックは、メモとクラスに加えて、使う人に要る文を取り出して渡す
            p["tips"] = stock_tips(p.get("memo", ""))
    if kit["author"]:
        return kit
    kit["content"] = [x for x in kit["content"] if not (x.get("draft") and x.get("tier") == DEFAULT)]
    for kind in RULE_FILES:
        kit[kind] = [x for x in kit[kind] if not (x.get("draft") and x.get("tier") == DEFAULT)]
    kit["decks"] = {k: v for k, v in kit["decks"].items() if k not in ("kadv", "parts", "pages")}
    return kit


def page_list(path):
    """部品見本と手本ページの、ページごとの情報。一覧の画面で、ページを1枚ずつ並べるのに使う。"""
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    strip = lambda s: html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()
    pages = []
    for m in re.finditer(r'<section class="slide[^"]*"([^>]*)>(.*?)</section>', text, re.S):
        attrs, body = m.group(1), m.group(2)
        pid = re.search(r'\bid="([^"]+)"', attrs)
        if not pid:
            continue
        chap = re.search(r'data-chapter="([^"]*)"', attrs)
        form = re.search(r'data-form="([^"]*)"', attrs)  # 手本ページの2つ目の分類（図の形。記号と名前を「、」で区切る）
        tags = re.search(r'data-themes="([^"]*)"', attrs)  # 部品のテーマのタグ（テーマの名前を「、」で区切る。書かないか空なら全テーマ）
        title = re.search(r'<h2 class="title[^"]*">(.*?)</h2>', body, re.S)
        aim = re.search(r'<aside class="aim">(.*?)</aside>', body, re.S)
        cls = re.search(r"<b>クラス</b>\s*[:：]\s*(.*?)</li>", body, re.S)
        memo = re.search(r'<aside class="memo">(.*?)</aside>', body, re.S)
        # 写す HTML: ねらいとメモを除いたページの中身（ページの中の <style> も含む。スライド全体の <style> にある見た目は含まない）
        code = re.sub(r'\s*<aside class="(?:aim|memo|narr)"[^>]*>.*?</aside>', "", body, flags=re.S).strip("\n")
        code = "\n".join(l[2:] if l.startswith("  ") else l for l in code.splitlines())
        pages.append({"id": pid.group(1), "chapter": chap.group(1) if chap else "", "form": html.unescape(form.group(1)) if form else "", "title": strip(title.group(1)) if title else "",
                      "aim": strip(aim.group(1)) if aim else "", "cls": strip(cls.group(1)) if cls else "",
                      "memo": memo.group(1).strip() if memo else "",
                      "themes": split_names(html.unescape(tags.group(1))) if tags else [],
                      "html": f'<section class="slide" id="{pid.group(1)}" data-stage="作り込み">\n{code}\n</section>'})
    return pages


def stale():
    try:
        return Path(__file__).stat().st_mtime != SELF_MTIME
    except OSError:
        return False


def home_page(decks, roots):
    """起動時の画面。左のメニューと右の表示は、渡したデータから home.js が組み立てる。"""
    work = [d for d in decks if not d.get("tool")]
    tools = [d for d in decks if d.get("tool")]
    data = {"decks": [deck_item(d) for d in work], "kit": kit_data(work, tools),
            "roots": [str(r) for r in roots], "stale": stale(), "iconAlias": ICON_ALIAS, "welcome": first_run()}
    js = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return ('<!doctype html><html lang="ja"><head><meta charset="utf-8"><title>パワポ職人</title>'
            '<link rel="stylesheet" href="/_assets/deck.css"></head><body class="home">'
            '<aside class="side"><div class="brand">パワポ職人</div>'
            '<nav id="menu"></nav><div class="roots" id="roots"></div></aside><div class="scrim"></div>'
            '<main class="pane"><div id="stale"></div><div class="bar" id="hbar"></div><div id="hview"></div></main>'
            f'<script>window.HOME={js};</script><script src="/_assets/home.js"></script></body></html>')


def _first_para(text, after):
    """見出し after の後ろの、最初の段落（1行目）を返す。説明の一言に使う。"""
    lines = text.splitlines()
    try:
        k = next(i for i, l in enumerate(lines) if l.startswith(after))
    except StopIteration:
        return ""
    for l in lines[k + 1:]:
        l = l.strip()
        if l.startswith("#"):
            break
        if l and not l.startswith(("|", ">", "-", "（")):
            return l
    return ""


def front_matter(text):
    """冒頭の --- で囲んだ欄（版、作成者、作成日）を辞書で返す。"""
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    return {k.strip(): v.strip() for k, _, v in (l.partition(":") for l in m.group(1).splitlines()) if v.strip()}


def changelog(text):
    """「## 変更履歴」の節の箇条書きを、上から順に返す。"""
    m = re.search(r"^## 変更履歴\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return [l.strip()[2:] for l in m.group(1).splitlines() if l.strip().startswith("- ")] if m else []


def kit_meta(doc, track):
    """シーンとテーマの、版、作成者、作成日、変更履歴（doc に手で書く）と、最終更新（track の git の記録から取る）。
    コミットしていない変更があれば、ファイルの更新時刻を使い、更新者は「未コミット」とする。
    更新者は、リポジトリの .mailmap で git の名前を表示用の名前に置き換えて出す。"""
    text = doc.read_text(encoding="utf-8") if doc.is_file() else ""
    fm = front_matter(text)
    out = {"ver": fm.get("版", ""), "author": fm.get("作成者", ""), "created": fm.get("作成日", ""), "log": changelog(text)}
    files = [f for f in ([track] if track.is_file() else track.rglob("*")) if f.is_file()]
    newest = max((f.stat().st_mtime for f in files), default=0)
    dirty, last = git_state(track, newest)
    if dirty or not last:
        out.update(by="未コミット" if dirty else "", t=newest)
    else:
        by, t = last
        out.update(by=by, t=t)
    out["when"] = time.strftime("%Y-%m-%d", time.localtime(out["t"])) if out["t"] else ""
    return out


# git の記録の覚え書き（リポジトリごと）。git は起動だけで 1 回 0.7〜2 秒かかる PC があるので（Windows のウイルス対策など）、
# ファイルごとに呼ばず、リポジトリ全体の status と log を 1 回ずつ取って使い回す。
# log はコミットやブランチの切り替え（.git の HEAD、index、reflog の時刻）で、status はそれに加えて、
# 調べるファイルが前回の status より後に変わったときに取り直す。
_git_cache = {}
_git_lock = threading.Lock()


def _git_root(p):
    for d in [p, *p.parents]:
        if (d / ".git").exists():
            return d
    return None


def _git_dir(root):
    g = root / ".git"
    if g.is_file():  # worktree や submodule では .git がファイルで、中身が本当の置き場所を指す
        m = re.match(r"gitdir:\s*(.+)", g.read_text(encoding="utf-8", errors="replace").strip())
        return (root / m.group(1).strip()).resolve() if m else g
    return g


def _git(root, *a):
    try:
        r = subprocess.run(["git", "-C", str(root), "-c", "core.quotepath=false", *a],
                           capture_output=True, encoding="utf-8", errors="replace")
        return r.stdout if r.returncode == 0 else ""
    except OSError:
        return ""


def _git_log(root):
    """パス（リポジトリからの相対）→（更新者, 時刻, 何番目に新しいコミットか）。パスごとに最も新しいコミットだけ残す。"""
    out, n, cur = {}, 0, None
    for line in _git(root, "log", "--format=%x01%aN\t%at", "--name-only").splitlines():
        if line.startswith("\x01"):
            by, _, t = line[1:].partition("\t")
            cur, n = (by, int(t or 0), n), n + 1
        elif line and cur and line not in out:
            out[line] = cur
    return out


def _git_status(root):
    """コミットしていない変更があるパス（リポジトリからの相対。追跡していないフォルダは / で終わる）。"""
    parts, out, skip = _git(root, "status", "--porcelain", "-z").split("\0"), set(), False
    for p in parts:
        if skip:
            skip = False
            continue
        if len(p) > 3:
            out.add(p[3:])
            skip = p[0] in "RC"  # 名前を変えたものは、続く項目が元の名前
    return out


def git_state(track, newest):
    """track（ファイルかフォルダ）について、(コミットしていない変更があるか, 最後のコミットの (更新者, 時刻) か None)。
    newest は track の中のファイルの最も新しい更新時刻。"""
    root = _git_root(track.resolve() if track.exists() else track)
    if root is None:
        return False, None
    gd = _git_dir(root)
    key = tuple((gd / f).stat().st_mtime if (gd / f).exists() else 0 for f in ("HEAD", "index", "logs/HEAD", "packed-refs"))
    with _git_lock:
        c = _git_cache.get(root)
        if c is None or c["key"] != key:
            c = _git_cache[root] = {"key": key, "log": _git_log(root), "status": None, "at": 0}
        if c["status"] is None or newest >= c["at"]:
            c["at"] = time.time()
            c["status"] = _git_status(root)
        log, status = c["log"], c["status"]
    rel = (track.resolve() if track.exists() else track).relative_to(root).as_posix()
    dirty = any(p.rstrip("/") == rel or p.startswith(rel + "/") or (p.endswith("/") and rel.startswith(p)) for p in status)
    hits = [v for p, v in log.items() if p == rel or p.startswith(rel + "/")]
    last = min(hits, key=lambda v: v[2])[:2] if hits else None
    return dirty, last


# 古い名前 → いまの名前（2026-11-05 に名前から「（仮）」を外した。2026-11-15 に「コンサル提案・報告」を「経営報告」に改めた。古い名前を書いたスライドも、そのまま読めるように）
ALIASES = {"基本（仮）": "基本", "研修・動画（仮）": "研修・動画", "コンサル提案・報告": "経営報告"}


def content_files(others=False):
    """シーンの名前とファイル。自分、全社、手元の置き場所、スキルの順に探し、同じ名前があれば先のものを優先する。"""
    files = {}
    for t in tiers(others=others):
        d = t.path("content")
        if d and d.is_dir():
            for f in d.glob("*.md"):
                files.setdefault(f.stem, f)
    return files


def content_doc(f):
    """一覧の画面でシーンを読むときのパス（スキルの中は /_doc/ のパス、ほかの段はその段の URL）。"""
    if under(f, SKILL):
        return f.relative_to(SKILL).as_posix()
    t = tier_of(f)
    return t.url_of(f) if t else ""


def presets(others=False):
    """シーンとデザインテーマの名前と、一言の説明（伝え方は「どんな場面か」、テーマは README の最初の段落）。"""
    files = content_files(others)
    content = sorted(n for n in files if not n.startswith("_"))
    # 準備中の枠（名前が _ で始まる。写す元の _ひな形 は除く）。一覧に「準備中」として出すだけで、スライドで選べるものには入れない
    drafts = sorted(n for n in files if n.startswith("_") and n != "_ひな形")
    themes = theme_names(others)
    read = lambda f: re.sub(r"<!-- (?:/?dev|ship:.*?) -->", "", f.read_text(encoding="utf-8"), flags=re.S) if f.is_file() else ""  # 文書の中の配布用の印は画面に出さない
    return {"content": content, "themes": themes, "default_content": "基本", "default_theme": default_theme(),
            "aliases": ALIASES,
            "content_desc": {n: _first_para(read(files[n]), "## どんな場面か") for n in content},
            "content_path": {n: content_doc(files[n]) for n in content},
            "content_tier": {n: tier_info(files[n]) for n in content},
            "theme_desc": {n: _first_para(read(theme_dir(n) / "README.md"), "# ").replace("`", "") for n in themes},
            "content_meta": {n: kit_meta(files[n], files[n]) for n in content},
            "content_drafts": [{"name": n[1:], "desc": _first_para(read(files[n]), "## どんな場面か"),
                                "path": content_doc(files[n]), **tier_info(files[n]), **kit_meta(files[n], files[n])}
                               for n in drafts],
            "theme_meta": {n: kit_meta(theme_dir(n) / "README.md", theme_dir(n)) for n in themes},
            **rule_presets(others)}


# ---- 基本ルール（メッセージングとデザイン）。置き場所と探す順は tiers.py の rule_dirs。スライドでは欄「メッセージングルール」「デザインルール」に名前を書く（空なら既定）
RULE_DEFAULT_KEY = {"rules_msg": "default_messaging_rule", "rules_design": "default_design_rule"}
RULE_FIELD = {"rules_msg": "メッセージングルール", "rules_design": "デザインルール"}
RULE_LABEL = {"rules_msg": "メッセージング", "rules_design": "デザイン"}


def rule_names(kind, others=True):
    """スライドで選べる基本ルールの組の名前（準備中の _ で始まるものは除く）。"""
    return sorted(n for n in rule_dirs(kind, others=others) if not n.startswith("_"))


def default_rule(kind):
    """欄が空のときに使う基本ルールの組。全社、手元の置き場所、スキル（skill/設定.json）の 設定.json の順に
    default_messaging_rule / default_design_rule を見て、実在する名前ならそれ。なければ「標準」。"""
    key, names = RULE_DEFAULT_KEY[kind], rule_names(kind)
    for t in sorted((t for t in tiers() if t.key in ("company", "shared")), key=lambda t: t.key != "company"):  # 全社を先に見る
        try:
            name = json.loads((t.root / "設定.json").read_text(encoding="utf-8")).get(key)
        except (OSError, ValueError, AttributeError):
            continue
        if name in names:
            return name
    name = skill_settings().get(key)
    return name if name in names else STD_RULE


def default_messaging_rule():
    return default_rule("rules_msg")


def default_design_rule():
    return default_rule("rules_design")


def deck_rule(kind, text):
    """スライドの HTML の欄（メッセージングルール、デザインルール）に書いた組の名前。空なら既定。"""
    m = re.search(r'<section class="deck-info".*?</section>', text, re.S)
    m = re.search(rf"<dt>\s*{RULE_FIELD[kind]}\s*</dt>\s*<dd>(.*?)</dd>", m.group(0) if m else "", re.S)
    name = html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))).strip().split("\n")[0].strip() if m else ""
    return name or default_rule(kind)


def _quote_line(text):
    """冒頭の引用（> の行）の最初の1文。なければ最初の段落。"""
    for l in text.splitlines():
        l = l.strip()
        if l.startswith(">"):
            l = l.lstrip(">").strip()
            if l:
                return re.split(r"(?<=。)", l)[0].replace("`", "")
    return ""


def doc_url(f):
    """画面の fetch で読めるファイルの URL（スキルの中は /_doc/、ほかの段はその段の URL）。"""
    if under(f.resolve(), SKILL.resolve()):
        return "/_doc/" + quote(f.resolve().relative_to(SKILL.resolve()).as_posix())
    t = tier_of(f)
    return t.url_of(f) if t else ""


def rule_item(kind, name, d):
    """基本ルールの組 1つの、一覧と中身の画面に渡す情報。"""
    is_core = d.resolve() == CORE.resolve()
    read = lambda f: re.sub(r"<!-- (?:/?dev|ship:.*?) -->", "", f.read_text(encoding="utf-8"), flags=re.S) if f.is_file() else ""  # noqa: E731
    mine = [d / f for f in RULE_FILES[kind] if (d / f).is_file()]
    readme = None if is_core else d / "README.md"
    if readme is not None and not readme.is_file():
        readme = None
    head = readme or next((f for f in mine if f.suffix == ".md"), None) or (mine[0] if mine else CORE / RULE_FILES[kind][0])
    if readme:
        desc = _first_para(read(readme), "# ") or _quote_line(read(readme))
    else:
        desc = _quote_line(read(head)) or _first_para(read(head), "# ")
    files = []
    if readme:
        files.append({"label": "README", "url": doc_url(readme), "path": shown_path(readme.parent) + readme.name, "inherited": False})
    for fname in RULE_FILES[kind]:
        f, inherited = d / fname, False
        if not f.is_file():
            f, inherited = CORE / fname, True
        if not f.is_file():
            continue
        label = Path(fname).stem + ("（デフォルトを継承）" if inherited and not is_core else "")
        files.append({"label": label, "url": doc_url(f), "path": shown_path(f.parent) + f.name, "inherited": inherited and not is_core})
    info = {"tier": DEFAULT, "state": "", "who": ""} if is_core else tier_info(d)
    meta = kit_meta(head, head if is_core else d)
    if is_core and not meta.get("author"):
        meta["author"] = "標準"
    return {"name": name[1:] if name.startswith("_") else name, "desc": desc, "path": shown_path(d), "files": files,
            **info, **meta, **({"draft": True} if name.startswith("_") else {})}


def rule_presets(others=False):
    """presets() に足す、基本ルールの組の名前、既定、一覧の情報（準備中の組は *_drafts）。"""
    out = {}
    for kind in RULE_FILES:
        dirs = rule_dirs(kind, others=others)
        names = sorted(n for n in dirs if not n.startswith("_"))
        out[kind] = names
        out[RULE_DEFAULT_KEY[kind]] = default_rule(kind)
        out[kind + "_items"] = [rule_item(kind, n, dirs[n]) for n in names]
        out[kind + "_drafts"] = [rule_item(kind, n, dirs[n]) for n in sorted(dirs) if n.startswith("_") and n != "_ひな形"]
    return out


# 1枚の画面でのテキストの直し（2026-11-16）。deck.js は、ページの id、ページの中での位置（タグの名前と、同じタグの兄弟の中での番号の並び）、
# 元の文字、新しい中身（innerHTML）、読み込んだときのファイルの時刻を送る。サーバーは、その要素の中身だけを置き換える
INLINE_TAGS = {"span", "b", "strong", "em", "i", "u", "s", "mark", "small", "sub", "sup", "a", "code", "br", "wbr",
               "ruby", "rt", "rp", "q", "abbr", "time", "kbd"}  # 直した中身に残してよいタグ（deck.js の INLINE と同じ）
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
EDIT_LOCK = threading.Lock()


class EditError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


class SourceTree(HTMLParser):
    """ファイルの要素の木。要素ごとに、開始タグの始まり（a）と終わり（b）、終了タグの始まり（c。なければ None）を持つ。"""

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.starts = [0] + [m.end() for m in re.finditer("\n", text)]
        self.root = {"tag": "", "attrs": {}, "kids": [], "a": 0, "b": 0, "c": len(text)}
        self.stack = [self.root]
        self.feed(text)
        self.close()

    def _pos(self):
        ln, col = self.getpos()
        return self.starts[ln - 1] + col

    def _node(self, tag, attrs):
        a = self._pos()
        n = {"tag": tag, "attrs": dict(attrs), "kids": [], "a": a, "b": a + len(self.get_starttag_text()), "c": None}
        self.stack[-1]["kids"].append(n)
        return n

    def handle_starttag(self, tag, attrs):
        n = self._node(tag, attrs)
        if tag not in VOID_TAGS:
            self.stack.append(n)

    def handle_startendtag(self, tag, attrs):
        self._node(tag, attrs)

    def handle_endtag(self, tag):
        for k in range(len(self.stack) - 1, 0, -1):
            if self.stack[k]["tag"] == tag:
                self.stack[k]["c"] = self._pos()
                del self.stack[k:]  # 閉じ忘れの要素は、終了タグなし（c が None）のまま閉じる
                return


def _walk_nodes(n):
    for k in n["kids"]:
        yield k
        yield from _walk_nodes(k)


def _squash(html_text):
    """タグとコメントを除き、文字参照を戻し、空白をすべて除いた文字。画面の textContent と比べる"""
    t = re.sub(r"<!--.*?-->", "", html_text, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]*>", "", t))
    return re.sub(r"\s+", "", t)


class _FragCheck(HTMLParser):
    """直した中身に、強調などのインラインのタグ以外や、スクリプトにつながる属性がないかを見る。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.bad = []

    def handle_starttag(self, tag, attrs):
        if tag not in INLINE_TAGS:
            self.bad.append(tag)
        for k, v in attrs:
            if k.startswith("on") or "javascript:" in (v or "").lower().replace(" ", ""):
                self.bad.append(f"{tag}[{k}]")

    handle_startendtag = handle_starttag


def apply_edit(text, sid, steps, old_text, new_html):
    """text の中で、ページ sid の steps の位置の要素の中身を new_html に置き換えた全文を返す。特定できなければ EditError。"""
    chk = _FragCheck()
    chk.feed(new_html)
    chk.close()
    if chk.bad:
        raise EditError(400, "使用できない書式が含まれているため保存できません。書式を外してやり直してください: " + "、".join(chk.bad[:5]))
    tree = SourceTree(text)
    secs = [n for n in _walk_nodes(tree.root)
            if n["tag"] == "section" and n["attrs"].get("id") == sid and "slide" in (n["attrs"].get("class") or "").split()]
    if len(secs) != 1:
        raise EditError(422, f"対象のページ（{sid}）が{'見つかりません' if not secs else '重複しています'}。画面を再読み込みするか、AI に確認を頼んでください。")
    node = secs[0]
    for st in steps:
        tag, idx = str(st.get("tag", "")).lower(), st.get("i")
        if not isinstance(idx, int) or idx < 0:
            raise EditError(400, "編集位置の情報が正しくないため保存できません。画面を再読み込みしてやり直してください。")
        # ブラウザは <table> の直下の <tr> を <tbody> で包む。ファイルに <tbody> がなければ、その段を飛ばす
        if tag == "tbody" and node["tag"] == "table" and not any(k["tag"] == "tbody" for k in node["kids"]):
            continue
        same = [k for k in node["kids"] if k["tag"] == tag]
        if idx >= len(same):
            raise EditError(422, "編集した箇所がファイル内で見つからないため保存できません。画面を再読み込みしてやり直してください。")
        node = same[idx]
    if node is secs[0] or node["c"] is None:
        raise EditError(422, "編集した箇所の範囲を特定できないため保存できません。AI にファイルの確認を頼んでください。")
    if _squash(text[node["b"]:node["c"]]) != re.sub(r"\s+", "", old_text or ""):
        raise EditError(422, "画面とファイルの内容が一致しないため保存できません。画面を再読み込みしてやり直してください。")
    return text[:node["b"]] + new_html + text[node["c"]:]


def write_edit(path, req):
    """1回の保存。ファイルの時刻が画面の読み込み時と同じときだけ、直前の版を残してから書く。"""
    from snapshot import snapshot  # 同じフォルダのスクリプト
    with EDIT_LOCK:
        if path.stat().st_mtime != req.get("mtime"):
            raise EditError(409, "画面を開いた後にファイルが更新されたため、この変更は保存できません。再読み込みしてからやり直してください。")
        with open(path, encoding="utf-8", newline="") as f:  # 改行の形（\r\n など）を変えない
            text = f.read()
        out = apply_edit(text, str(req.get("id", "")), req.get("steps") or [], req.get("old_text", ""), req.get("new_html", ""))
        if out == text:
            return {"ok": True, "mtime": path.stat().st_mtime, "version": None}
        ver = snapshot(path, "テキスト", seconds=True)
        tmp = path.with_name(f".{path.name}.edit-tmp")
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(out)
        os.replace(tmp, path)  # 書きかけのファイルを画面やほかの道具に見せない
        return {"ok": True, "mtime": path.stat().st_mtime, "version": f"版/{ver.name}"}

# ---- 一覧の画面の縮小図（PNG）
# スライドの一覧とストックなどの縮小図は、サーバーがヘッドレスの Chrome で撮った PNG を出す（iframe でスライドをまるごと描くと、
# 縮小図の数だけページと CSS を読み込み、画面の切り替えが重くなるため。2026-11-25）。撮るのは thumbs.py（Chrome を1つだけ立ち上げておき、
# 同じファイルのページはまとめて撮る）。撮った PNG は中身から作った鍵で覚えておき、スライド（?only のときはそのページ）か、
# 画面と部品の CSS、そのスライドのテーマのファイル、既定のテーマが変わると撮り直す。ファイルは中身で比べる（同期のソフトが時刻だけを
# 書き換えても撮り直さない）。撮っている間は 202、Chrome がない、撮れなかったときは 404（home.js は iframe で描く）。
# スライドが使う画像とアイコンのファイルを同じ名前で差し替えただけでは撮り直さない（スライドの HTML を直せば撮り直す）
import thumbs  # noqa: E402

THEME_FILES = (".css", ".woff", ".woff2", ".ttf", ".otf", ".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif")  # テーマのフォルダで見るもの
THUMB_SRC = ("/deck/", "/_themes/", "/_library/", "/_shared/", "/_lib/", "/guide/")  # 縮小図を撮ってよいページの置き場所
_digests = {}  # ファイル → (時刻, 大きさ, 中身の指紋)。時刻か大きさが変わったときだけ読み直す
_stamps = {}  # テーマの名前 → (確かめた時刻, 指紋)
_thumb_memo = {}  # (src, params) → (確かめた時刻, スライドのファイルの時刻と大きさ, 中身の指紋, ページの大きさ, テーマの名前)
THUMB_MEMO_TTL = 300  # memo を信じる秒数。時刻と大きさを変えずに中身だけ差し替えられても、この時間がたてば読み直して気づく


def file_digest(f):
    st = f.stat()
    d = _digests.get(f)
    if d and d[:2] == (st.st_mtime_ns, st.st_size):
        return d[2]
    h = hashlib.sha1(f.read_bytes()).hexdigest()
    _digests[f] = (st.st_mtime_ns, st.st_size, h)
    return h


CSS_UI_ONLY = (  # deck.css のうち、ページの見た目に効かない節（始まりの見出し、終わりの見出し。終わりが None なら末尾まで）
    ("/* ---------- 起動時の画面", "/* ---------- 印刷"),
    ("/* ---------- ダークモード", None),
)


def deck_css_digest(f):
    """deck.css の指紋。スライドの一覧の画面とダークモードの節は入れない（ページ内、印刷、縮小図に効かないので、
    そこを直しただけで縮小図を撮り直さない）。見出しが見つからない節は、そのまま入れる。"""
    st = f.stat()
    d = _digests.get(("ui", f))
    if d and d[:2] == (st.st_mtime_ns, st.st_size):
        return d[2]
    text = f.read_text(encoding="utf-8", errors="replace")
    for a, b in CSS_UI_ONLY:
        i = text.find(a)
        if i < 0:
            continue
        j = text.find(b, i) if b else len(text)
        if j < 0:
            continue
        text = text[:i] + text[j:]
    h = hashlib.sha1(text.encode()).hexdigest()
    _digests[("ui", f)] = (st.st_mtime_ns, st.st_size, h)
    return h


def style_stamp(theme):
    """縮小図の見た目に効くファイルの指紋。画面と部品の CSS（自分、全社、手元、他の人の部品も）と、そのテーマのフォルダの
    CSS、書体、画像（見本画像/ は除く）を中身で比べる。テーマの名前が空なら既定のテーマ。2秒は覚えておく。"""
    name = theme or default_theme()
    now = time.time()
    c = _stamps.get(name)
    if c and now - c[0] < 2:
        return c[1]
    files = [ASSETS / "deck.css", ASSETS / "deck.js", *LIBRARY.glob("*.css"), *LIBRARY.glob("*.js")]
    for t in tiers(others=True):
        f = t.path("parts_css")
        if f:
            files.append(f)
    d = theme_dir(name)
    if d:
        files += [f for f in d.rglob("*") if f.suffix.lower() in THEME_FILES and "見本画像" not in f.relative_to(d).parts]
    h = hashlib.sha1(name.encode())
    for f in sorted(set(files)):
        try:
            h.update(f"{f}\0{deck_css_digest(f) if f == ASSETS / 'deck.css' else file_digest(f)}\n".encode())
        except OSError:
            continue
    _stamps[name] = (now, h.hexdigest())
    return _stamps[name][1]


def deck_theme(page):
    """スライドの HTML の冒頭の欄（section.deck-info）の「テーマ」（古い「デザイン」も）。ページの大きさを決める deck_size と同じ読み方（1行目）。"""
    text = page.decode("utf-8", "replace")
    m = re.search(r'<section class="deck-info".*?</section>', text, re.S)
    m = re.search(r"<dt>\s*(?:テーマ|デザイン)\s*</dt>\s*<dd>(.*?)</dd>", m.group(0) if m else text, re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))).strip().split("\n")[0].strip() if m else ""


# 変わらない限りブラウザに覚えさせてよいファイル（画面、部品、テーマ、アイコン、画像）。中身の ETag で、変わったかを毎回確かめる
CACHED = ("/_assets/", "/_library/", "/_themes/", "/_icons/", "/_shared/", "/_lib/", "/_presets/", "/guide/使い方_画像/")


def make_handler(roots):
    """roots: 探すフォルダ（1つでも、リストでも）。スライドの URL は、それらに共通する親（base）からの相対パス。"""
    if isinstance(roots, (str, Path)):
        roots = [roots]
    roots = [Path(os.path.abspath(Path(r).expanduser())) for r in roots]
    base = common_base(roots)
    decklist = DeckList(roots, base)

    def deck_path(rel):
        """/deck/ の後ろをファイルのパスにする。シンボリックリンクはたどらずに範囲を確かめる（リンク元が範囲の中なら開ける）。"""
        path = Path(os.path.normpath(base / unquote(rel)))
        return path if any(under(path, r) for r in roots) else None

    def deck_url(text):
        """スライドのファイルの /deck/ の URL。探すフォルダの外なら None。"""
        if not text:
            return None
        path = Path(os.path.normpath(text))
        for cand in (path, path.resolve()):
            if any(under(cand, r) for r in roots):
                try:
                    return "/deck/" + quote(cand.relative_to(base).as_posix())
                except ValueError:
                    continue
        return None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype):
            data = body.encode("utf-8") if isinstance(body, str) else body
            etag = None
            if code == 200 and not ctype.startswith("text/html") and unquote(urlparse(self.path).path).startswith(CACHED):
                # 画面、部品、テーマ、アイコンは、変わっていなければブラウザの手元のものを使わせる（毎回読み直すと重いため。2026-11-25）
                etag = '"' + hashlib.sha1(data).hexdigest()[:20] + '"'
                if self.headers.get("If-None-Match") == etag:
                    return self.not_modified(etag)
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            if etag:
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", "no-cache")
            else:
                self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def not_modified(self, etag):
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

        def send_png(self, data, stale=False):
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            if stale:
                self.send_header("X-Thumb-Stale", "1")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def thumb(self, q):
            """一覧の画面の縮小図（PNG）。src はスライドの URL のパス。draft=1 で中身のないページも出す、only=<id> でそのページ。"""
            # ほかのサイトのページから頼まれたら断る（Chrome を何度も起こさせないため。ブラウザが付ける Sec-Fetch-Site で見分ける）
            if self.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
                return self.send(403, "forbidden", "text/plain; charset=utf-8")
            src = unquote(urlparse((q.get("src") or [""])[0]).path)
            if not src.startswith(THUMB_SRC) or "\\" in src or "/../" in src:
                return self.send(400, "bad src", "text/plain; charset=utf-8")
            only = (q.get("only") or [""])[0]
            params = ["print"] + (["draft"] if q.get("draft") else []) + (["only=" + quote(only, safe="")] if only else [])
            host = f"http://127.0.0.1:{self.server.server_address[1]}"
            # スライドのファイルが前と同じなら、読み直さずに前の指紋を使う（撮れるまで2秒ごとに問い合わせが来るので）
            path = deck_path(quote(src[len("/deck/"):])) if src.startswith("/deck/") else None
            try:
                st = path.stat() if path else None
                sig = (st.st_mtime_ns, st.st_size) if st else None
            except OSError:
                sig = None
            memo = _thumb_memo.get((src, tuple(params)))
            # テーマのファイルや既定のテーマが変わったとき（ページの大きさが変わりうる）も読み直す
            if sig and memo and memo[1] == sig and time.time() - memo[0] < THUMB_MEMO_TTL and memo[5] == style_stamp(memo[4]):
                body_hash, size, theme = memo[2:5]
            else:
                try:
                    with thumbs.NO_PROXY.open(f"{host}{quote(src, safe='/')}?{'&'.join(params)}", timeout=15) as r:
                        page = r.read(20_000_001)
                        html_page = (r.headers.get("Content-Type") or "").startswith("text/html")
                except urllib.error.HTTPError:
                    return self.send(404, "no page", "text/plain; charset=utf-8")
                except Exception:  # 混み合って読めなかった。少し待って頼み直してもらう
                    return self.send(503, "busy", "text/plain; charset=utf-8")
                # スライドの HTML だけを撮る。only のときは、そのページがあること
                if not html_page or len(page) > 20_000_000 or MARK not in page or \
                        (only and not re.search(rb'<section class="slide[^"]*"[^>]*\bid="' + re.escape(html.escape(only).encode()) + rb'"', page)):
                    return self.send(404, "no slide", "text/plain; charset=utf-8")
                m = re.search(rb'<meta name="deck-size" content="(\d+) (\d+)"', page)
                size = (int(m.group(1)), int(m.group(2))) if m else (1280, 720)
                theme = deck_theme(page)
                # ファイルの時刻と場所は鍵に入れない（ほかのページを直しただけで、すべてのページを撮り直さないように）
                body = re.sub(rb'<meta name="deck-(?:mtime|path)" content="[^"]*">', b"", page)
                if only and path:
                    # ページは、ファイル全体を開いて切り抜くので、ページ番号はファイルの中の順番で決まる。前にページを足したら撮り直す
                    try:
                        ids = re.findall(rb'<section class="slide[^"]*"[^>]*\bid="([^"]*)"', path.read_bytes())
                        body += b"\0pos=" + str(ids.index(html.escape(only).encode())).encode()
                    except (OSError, ValueError):
                        pass
                body_hash = hashlib.sha1(body).hexdigest()
                if sig:
                    if len(_thumb_memo) > 5000:
                        _thumb_memo.clear()
                    _thumb_memo[(src, tuple(params))] = (time.time(), sig, body_hash, size, theme, style_stamp(theme))
            key = hashlib.sha1(repr((body_hash, style_stamp(theme), params, size, thumbs.THUMB_W)).encode()).hexdigest()[:24]
            out = thumbs.THUMB_DIR / f"{key}.png"
            etag = f'"{key}"'
            if out.is_file():
                thumbs.remember((src, tuple(params)), key)
                if self.headers.get("If-None-Match") == etag:
                    return self.not_modified(etag)
                data = out.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(data)
                return
            browser = thumbs.chrome_path()
            # 撮り直す間と、撮れなかった後しばらくは、前に撮った縮小図を出しておく（X-Thumb-Stale を付ける。画面は、新しいものが撮れたら差し替える）
            old = thumbs.last_good((src, tuple(params)))
            if not browser or thumbs.failed_recently(key):
                if old:
                    return self.send_png(old.read_bytes(), stale=True)
                return self.send(404, "no thumb", "text/plain; charset=utf-8")
            # ストックのようにページの多いファイルは、ファイルを1回開いて、頼まれたページをまとめて撮る
            shot = f"{host}{quote(src, safe='/')}?" + ("print&material" if only else "print&draft" if q.get("draft") else "print")
            queued = thumbs.request(key, shot, size, only, out, browser)
            if old:
                return self.send_png(old.read_bytes(), stale=True)
            if not queued:
                return self.send(503, "busy", "text/plain; charset=utf-8")
            return self.send(202, "", "text/plain; charset=utf-8")

        def partial(self, path, rng, ctype):
            size = path.stat().st_size
            a, _, b = rng[len("bytes="):].split(",")[0].partition("-")
            try:
                start = int(a) if a else max(0, size - int(b))
                end = min(int(b), size - 1) if (a and b) else size - 1
            except ValueError:
                start, end = 0, size - 1
            if start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            with open(path, "rb") as fh:
                fh.seek(start)
                data = fh.read(end - start + 1)
            self.send_response(206)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def file(self, base, rel):
            try:
                path = (base / unquote(rel)).resolve()
                path.relative_to(base.resolve())  # base がシンボリックリンクを含んでも（/tmp など）比べられるように
            except ValueError:
                return self.send(403, "forbidden", "text/plain; charset=utf-8")
            if not path.is_file():
                return self.send(404, "not found", "text/plain; charset=utf-8")
            ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                ctype += "; charset=utf-8"
            data = path.read_bytes()
            if ctype.startswith("text/html") and MARK in data:
                # テーマの見本や部品のように /deck/ 以外から開くスライドにも、ページの大きさを渡す（画面の縮尺がテーマに合うように）
                pw, ph = deck_size(path)
                data = data.replace(b"</head>", f'<meta name="deck-size" content="{pw} {ph}">\n</head>'.encode("utf-8"), 1)
            self.send(200, data, ctype)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/":
                return self.send(200, home_page(decklist.get(), roots), "text/html; charset=utf-8")
            if u.path.startswith("/_assets/"):
                return self.file(ASSETS, u.path[len("/_assets/"):])
            if u.path.startswith("/_icons/fluent/"):
                name = unquote(u.path[len("/_icons/fluent/"):]).removesuffix(".svg")
                svg = fluent_svg(name, (parse_qs(u.query).get("style") or ["filled"])[0])
                if svg:
                    return self.send(200, svg, "image/svg+xml; charset=utf-8")
                return self.send(404, "no icon", "text/plain; charset=utf-8")
            if u.path.startswith("/_icons/"):
                lib, _, name = unquote(u.path[len("/_icons/"):]).partition("/")
                svg = lib_svg(lib, name.removesuffix(".svg")) if lib and "/" not in name else None
                if svg:
                    return self.send(200, svg, "image/svg+xml; charset=utf-8")
                return self.send(404, "no icon", "text/plain; charset=utf-8")
            if u.path == "/api/icons":
                lib = (parse_qs(u.query).get("lib") or [""])[0]
                body = {"names": icon_names(lib)} if lib else {"libs": icon_libs(), "alias": ICON_ALIAS}
                return self.send(200, json.dumps(body, ensure_ascii=False), "application/json")
            if u.path.startswith(("/_shared/images/", "/_shared/materials/", "/_shared/library/", "/_shared/presets/")):
                kind, _, rest = u.path[len("/_shared/"):].partition("/")
                return self.file(SHARED / kind, rest)
            if u.path.startswith("/_shared/rules/"):  # 手元の置き場所の基本ルール（.md と .tsv だけ）
                rest = u.path[len("/_shared/rules/"):]
                if not unquote(rest).endswith((".md", ".tsv")):
                    return self.send(403, "forbidden", "text/plain; charset=utf-8")
                return self.file(SHARED / "rules", rest)
            if u.path.startswith("/_themes/"):
                name, _, rest = unquote(u.path[len("/_themes/"):]).partition("/")
                d = theme_dir(default_theme() if name == "_default" else name)  # _default は既定のテーマ（deck.js がテーマの欄が空のときに使う）
                if not d:
                    return self.send(404, "no theme", "text/plain; charset=utf-8")
                if rest == "parts.css" and not (d / rest).is_file():  # テーマだけの部品がないテーマは空で返す（deck.js は毎回読みにいく。2026-11-16）
                    return self.send(200, "", "text/css; charset=utf-8")
                return self.file(d, quote(rest))
            if u.path == "/_library/parts.css":
                # 標準の部品の後に、手元の置き場所、全社、自分の部品の見た目をつなげて返す（スライドは1つの parts.css を読む。後ろが勝つ）
                return self.send(200, tier_parts_css(), "text/css; charset=utf-8")
            if u.path == "/_library/people.css":
                # スライドが使っている他の人の部品（クラス名の頭の ID）の見た目。引き継いだスライドがそのまま出るように
                p = (parse_qs(u.query).get("deck") or [""])[0]
                path = deck_path(unquote(p[len("/deck/"):])) if p.startswith("/deck/") else None
                return self.send(200, people_css(path), "text/css; charset=utf-8")
            if u.path.startswith("/_lib/") and library_root():
                return self.file(library_root(), u.path[len("/_lib/"):])
            if u.path.startswith("/_library/"):
                return self.file(LIBRARY, u.path[len("/_library/"):])
            if u.path.startswith("/_presets/design/"):  # 古い置き場所（版/ の古いスライド用）
                return self.file(THEMES, u.path[len("/_presets/design/"):])
            if u.path == "/guide/":
                if not GUIDE.is_file():
                    return self.send(404, "not found", "text/plain; charset=utf-8")
                return self.send(200, GUIDE.read_bytes(), "text/html; charset=utf-8")
            if unquote(u.path).startswith("/guide/使い方_画像/"):
                return self.file(GUIDE.with_name("使い方_画像").resolve(), quote(unquote(u.path)[len("/guide/使い方_画像/"):]))
            if u.path.startswith("/deck/"):
                path = deck_path(u.path[len("/deck/"):])
                if path is None:
                    return self.send(403, "このフォルダは表示の対象外です。AI に「このフォルダも表示して」と頼んでください。", "text/plain; charset=utf-8")
                if not path.is_file():
                    return self.send(404, "not found", "text/plain; charset=utf-8")
                ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
                if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                    ctype += "; charset=utf-8"
                rng = self.headers.get("Range", "")
                if rng.startswith("bytes=") and (ctype.startswith("audio/") or ctype.startswith("video/")):
                    return self.partial(path, rng, ctype)  # 音声の再生位置を動かせるように
                m = path.stat().st_mtime  # 読む前に取る（読んでいる間に変わったら、テキストの保存は断られる側に倒れる）
                data = path.read_bytes()
                q = parse_qs(u.query, keep_blank_values=True)
                if ctype.startswith("text/html") and "print" in q and q.get("only"):
                    data = only_page(data, q["only"][0])  # 一覧の縮小図: そのページだけを返す（大きなスライドで縮小図ごとに全体を読まないように。2026-11-19）
                if ctype.startswith("text/html") and MARK in data:
                    # 読み込んだときのファイルの時刻。テキストの保存で、外の書き換えと重ならないかを確かめるのに使う
                    team = '<meta name="deck-team" content="1">' if library_root() else ""  # 会社のライブラリがあれば、ストック化でチームを選べる
                    pw, ph = deck_size(path)  # ページの大きさはテーマが決める。画面の縮尺と PDF の用紙に使う
                    data = data.replace(b"</head>", f'<meta name="deck-mtime" content="{m!r}">\n<meta name="deck-path" content="{html.escape(str(path), quote=True)}">\n<meta name="deck-size" content="{pw} {ph}">\n<style>@page{{size:{pw}px {ph}px;margin:0}}</style>\n{team}</head>'.encode(), 1)
                return self.send(200, data, ctype)
            if u.path == "/api/thumb":
                return self.thumb(parse_qs(u.query))
            if u.path == "/api/decks":
                return self.send(200, json.dumps(decklist.get(), ensure_ascii=False), "application/json")
            if u.path.startswith("/_doc/"):  # 一覧の画面で読む決まりの文書（スキルの中の .md と .tsv だけ）
                rel = unquote(u.path[len("/_doc/"):])
                if not rel.endswith((".md", ".tsv")):
                    return self.send(403, "forbidden", "text/plain; charset=utf-8")
                return self.file(SKILL, rel)
            if u.path == "/api/presets":
                return self.send(200, json.dumps(presets(), ensure_ascii=False), "application/json")
            if u.path == "/api/viewer":  # open_viewer.py が、開くかどうかを決めるのに使う
                target = deck_url((parse_qs(u.query).get("deck") or [""])[0])
                wanted = bool(parse_qs(u.query).get("deck"))
                return self.reply(200, {"app": "pawapo-shokunin", "first_run": first_run(), "url": target,
                                        "open": tab_open(target) if wanted and target else (False if wanted else tab_open())})
            if u.path == "/api/mtime":
                p = (parse_qs(u.query).get("path") or [""])[0]
                tab_seen((parse_qs(u.query).get("tab") or [""])[0], p)
                path = deck_path(unquote(p[len("/deck/"):])) if p.startswith("/deck/") else None
                try:
                    m = path.stat().st_mtime if path else None
                except OSError:
                    m = None
                return self.send(200, json.dumps({"mtime": m, "stale": stale()}), "application/json")
            self.send(404, "not found", "text/plain; charset=utf-8")

        def local(self, need_json=True):
            """ローカルホストからの、この画面の要求か。ほかのサイトのページからの送信は Origin で断る"""
            if self.client_address[0] not in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
                return False
            origin = self.headers.get("Origin")
            if origin:
                o = urlparse(origin)
                if o.hostname not in ("127.0.0.1", "localhost", "::1") or o.netloc != self.headers.get("Host"):
                    return False
            return not need_json or (self.headers.get("Content-Type") or "").startswith("application/json")

        def reply(self, code, obj):
            return self.send(code, json.dumps(obj, ensure_ascii=False), "application/json")

        def do_POST(self):
            u = urlparse(self.path)
            if u.path == "/api/reveal":
                if not self.local():
                    return self.reply(403, {"error": "この操作は、この PC で開いた確認用の画面からのみ実行できます。確認用の画面からやり直してください。"})
                return self.reply(*reveal_personal())
            if u.path == "/api/bye":  # 画面を閉じたとき（sendBeacon は JSON で送れない）
                if not self.local(need_json=False):
                    return self.reply(403, {"error": "この操作は、この PC で開いた確認用の画面からのみ実行できます。確認用の画面からやり直してください。"})
                tab_gone((parse_qs(u.query).get("tab") or [""])[0])
                return self.reply(200, {"ok": True})
            if u.path == "/api/welcomed":
                if not self.local():
                    return self.reply(403, {"error": "この操作は、この PC で開いた確認用の画面からのみ実行できます。確認用の画面からやり直してください。"})
                return self.reply(*mark_welcomed())
            if u.path != "/api/edit":
                return self.send(404, "not found", "text/plain; charset=utf-8")
            if not self.local():
                return self.reply(403, {"error": "この操作は、この PC で開いた確認用の画面からのみ実行できます。確認用の画面からやり直してください。"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 < n <= 1_000_000:
                    raise ValueError
                req = json.loads(self.rfile.read(n).decode("utf-8"))
                p = str(req.get("path", ""))
                if not p.startswith("/deck/"):
                    raise ValueError
            except (ValueError, UnicodeDecodeError, AttributeError):
                return self.reply(400, {"error": "送信内容が正しくないため処理できませんでした。画面を再読み込みしてやり直してください。"})
            # 書き換えるのは、スライドとして配っているファイルだけ（探すフォルダの中の、deck-info を持つ .html。版/ の中は直さない）
            path = deck_path(p[len("/deck/"):])
            if path is None or path.suffix != ".html" or "版" in path.parts or not path.is_file() or MARK not in path.read_bytes():
                return self.reply(403, {"error": "編集対象のスライドファイルではないため保存できません。確認用の画面でスライドを開き直してください。"})
            try:
                return self.reply(200, write_edit(path, req))
            except EditError as e:
                return self.reply(e.code, {"error": str(e)})

    return Handler


class Server(ThreadingHTTPServer):
    # 一覧の画面は縮小図を一度にたくさん頼むので、待たせておける接続を増やす（既定の 5 では、あふれた接続が切られる）
    request_queue_size = 128


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--root", action="append", help="探すフォルダ。何度でも指定できる。既定は SLIDES_ROOTS、設定.json の roots、スキルのリポジトリと動かしたフォルダの順")
    a = ap.parse_args()
    prepare_personal()
    roots = [Path(r) for r in a.root] if a.root else default_roots()
    srv = Server(("127.0.0.1", a.port), make_handler(roots))
    print(f"http://127.0.0.1:{a.port}/  （探すフォルダ: {'、'.join(str(r) for r in roots)}）", flush=True)
    if first_run() and not os.environ.get("SLIDES_RESTARTED") and not os.environ.get("SLIDES_NO_BROWSER"):
        timer = threading.Timer(0.6, open_guide, args=(a.port,))
        timer.daemon = True
        timer.start()
    thumbs.use_port(a.port)  # 縮小図の Chrome は、サーバーのポートごとに分ける
    threading.Thread(target=thumbs.prune, daemon=True).start()
    if hasattr(signal, "SIGTERM"):  # kill で止められたときも、縮小図の Chrome を閉じる（atexit を通す）
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    restart = threading.Event()
    threading.Thread(target=watch_self, args=(srv, restart), daemon=True).start()
    # 一覧の画面で使う git の記録を、最初に開かれる前に裏で取っておく（git の起動が遅い PC で、最初の表示を待たせないため）
    threading.Thread(target=presets, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)
    if restart.is_set():
        # serve.py が変わったので、同じ引数で起動し直す（ソケットは閉じてから。プロセスの番号は変わらない）
        srv.server_close()
        print("serve.py が変わったので、サーバーを立て直す", flush=True)
        os.environ["SLIDES_RESTARTED"] = "1"  # 立て直しでは、ブラウザを開き直さない
        os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve())] + sys.argv[1:])


def watch_self(srv, restart):
    """serve.py が起動後に変わり、書き終わって（2秒続けて同じ時刻）構文も通ったら、サーバーを止めて立て直しを頼む。
    構文に誤りがあるあいだは立て直さず、画面に「サーバーが古い」と出し続ける。"""
    me = Path(__file__).resolve()
    seen, tried = SELF_MTIME, None
    while True:
        time.sleep(2)
        try:
            m = me.stat().st_mtime
        except OSError:
            continue
        if m == SELF_MTIME or m != seen or m == tried:
            seen = m
            continue
        tried = m
        try:
            compile(me.read_text(encoding="utf-8"), str(me), "exec")
        except (SyntaxError, ValueError, OSError) as e:
            print(f"serve.py に構文の誤りがあるので、立て直さない: {e}", flush=True)
            continue
        restart.set()
        srv.shutdown()
        return


if __name__ == "__main__":
    main()
