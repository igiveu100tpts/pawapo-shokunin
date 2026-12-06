"""持ち物の段（標準・全社・個人）。どこから素材を探すかを決める（SLD-029。2026-11-17）。

段と置き場所:
- 標準: スキルの中（skill/）。スキルの作者が書き換える
- 全社: 会社のライブラリの `全社/`。会社で決めた入れ方で入れる
- 自分: スキルの外の手元の置き場所（~/.pawapo-shokunin/。作者の手元ではリポジトリの shared/）と、会社のライブラリの `個人/<自分の ID>/`。
  足したものは手元に入る（未共有）。共有すると（scripts/share.py）、会社のライブラリの自分のフォルダに移る（共有済み）
- 〇〇さん: ほかの人の `個人/<ID>/`。見るだけ。画面の「チーム」に、全社と並べて出す

設定はスキルとライブラリのどちらの外にも置く。既定は `~/.pawapo-shokunin/設定.json`（環境変数 SLIDES_CONFIG で変えられる）:
    {"library": "<会社のライブラリのフォルダ>", "id": "tanaka"}
同じ役割・同じ名前のものがあれば、自分（手元、共有済み）、全社、標準、他の人の順に優先する（docs/持ち物と置き場所.md）。
"""
import json
import os
import re
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
HOME_DIR = Path("~/.pawapo-shokunin").expanduser()  # 利用者の持ち物の置き場所。スキルのフォルダを入れ替えても消えない
PERSONAL_SEED = SKILL / "assets" / "personal"  # 手元の置き場所に置く説明とひな形


def _shared_root():
    """手元の置き場所。環境変数があればそこ。作者の手元（隣の shared/ に edit_skill）なら shared/。ほかは ~/.pawapo-shokunin/。"""
    env = os.environ.get("SLIDES_SHARED")
    if env:
        return Path(env).expanduser()
    dev = SKILL.parent / "shared"
    try:
        if json.loads((dev / "設定.json").read_text(encoding="utf-8")).get("edit_skill") is True:
            return dev
    except (OSError, ValueError, AttributeError):
        pass
    return HOME_DIR


SHARED = _shared_root()
CONFIG = Path(os.environ.get("SLIDES_CONFIG") or HOME_DIR / "設定.json").expanduser()


def prepare_personal():
    """利用者の置き場所を用意し、説明とひな形を今の版にそろえる。利用者が置いたものには触らない。"""
    if SHARED != HOME_DIR:
        return
    try:
        SHARED.mkdir(parents=True, exist_ok=True)
        for f in PERSONAL_SEED.iterdir():
            to = SHARED / f.name
            if f.is_file() and (not to.is_file() or to.read_bytes() != f.read_bytes()):
                to.write_bytes(f.read_bytes())
    except OSError:
        pass

# 素材の種類ごとの置き場所（段の根からの相対）
# rules_msg と rules_design は基本ルール（メッセージングとデザイン）の名前付きの組。1つの組が1つのフォルダ（<置き場所>/<名前>/）
SKILL_LAYOUT = {"content": "presets/content", "themes": "themes", "parts_css": "library/parts.css",
                "parts_html": "library/旧部品/部品見本.html", "pages": "library/手本ページ/手本ページ.html", "icons": "icons",
                "stock": "library/ストック/ストック.html", "rules_msg": "rules/messaging", "rules_design": "rules/design"}
SHARED_LAYOUT = dict(SKILL_LAYOUT)
LIB_LAYOUT = {"content": "伝え方", "themes": "テーマ", "parts_css": "部品/parts.css", "parts_html": "部品/部品見本.html",
              "pages": "手本/手本ページ.html", "icons": "アイコン", "stock": "ストック/ストック.html",
              "rules_msg": "メッセージングルール", "rules_design": "デザインルール"}
ID_RE = re.compile(r"^[a-z][a-z0-9]{0,31}$")
# 段の札（画面に出す呼び名）。デフォルト: スキルに付属。チーム: 会社のライブラリ（全社/ と、各自の 個人/<ID>/）。
# パーソナル: 自分のもの全部（手元の置き場所と、会社のライブラリの自分のフォルダ）
DEFAULT, TEAM, PERSONAL = "デフォルト", "チーム", "パーソナル"
# パーソナルのものに付ける、共有したかどうかの札（会社のライブラリを使うときだけ）
SHARED_DONE, SHARED_NOT = "共有済み", "未共有"
COMPANY = "全社"  # チームの中の、会社で決めたもの


SKILL_CONFIG = SKILL / "設定.json"  # 配る側がスキルに入れておく設定（会社に配るときに使う。書き方は docs/持ち物と置き場所.md の「配る側の設定」）
_found = {}  # 探したライブラリのフォルダの名前 → (探した時刻, 見つけたフォルダ か None)


def skill_settings():
    """配る側がスキルに入れた設定（skill/設定.json）。なければ空。使う項目:
    default_theme（既定のテーマ）、themes（一覧に出す付属のテーマ。書くと、ほかの付属のテーマを出さない）、
    hide_default_stock（付属のストックを出さない）、library_folder（OneDrive で同期した会社のライブラリのフォルダの名前）、
    sync_url（OneDrive の同期を始めるリンク）。"""
    try:
        cfg = json.loads(SKILL_CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return cfg if isinstance(cfg, dict) else {}


def onedrive_roots():
    """OneDrive が同期したフォルダを置く場所の候補（会社のアカウントの OneDrive と、同期したチームのライブラリ）。"""
    home = Path.home()
    out = [Path(v) for v in (os.environ.get(k) for k in ("OneDriveCommercial", "OneDrive")) if v]
    cloud = home / "Library" / "CloudStorage"  # Mac
    try:
        out += sorted(p for p in cloud.iterdir() if p.name.startswith("OneDrive"))
    except OSError:
        pass
    try:  # Windows と前の Mac: ホームの直下の「OneDrive - 会社名」と、同期したチームのライブラリを置く「会社名」のフォルダ
        out += sorted(p for p in home.iterdir() if p.is_dir() and not p.name.startswith(".") and (p.name.startswith("OneDrive") or any(
            c.is_dir() and " - " in c.name for c in _children(p, 40))))
    except OSError:
        pass
    seen, uniq = set(), []
    for p in out:
        if p.is_dir() and p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq


def _children(p, limit):
    try:
        out = []
        for c in p.iterdir():
            out.append(c)
            if len(out) >= limit:
                break
        return out
    except OSError:
        return []


def find_library(name):
    """OneDrive で同期した会社のライブラリのフォルダを、名前で探す（中に「全社」のフォルダがあるもの）。
    同期先の場所は人によって違うので、OneDrive の置き場所の直下、1つ下、2つ下を見る。見つかれば30秒、見つからなければ5秒は覚えておく。なければ None。
    フォルダだけを同期したときやショートカットでは、名前が「サイト名 - <名前>」になることがある。同じ名前のものがなければ、これも使う。"""
    import time
    import unicodedata
    name = str(name or "").strip().strip("/\\")
    if not name:
        return None
    c = _found.get(name)
    if c and time.time() - c[0] < (30 if c[1] else 5):
        return c[1]
    hit = None
    for root in onedrive_roots():
        cands = [root / name]
        for a in _children(root, 200):
            if a.is_dir():
                cands.append(a / name)
                cands += [b / name for b in _children(a, 200) if b.is_dir()]
        hit = next((p for p in cands if (p / "全社").is_dir()), None)
        if hit:
            break
    if not hit:
        tail = unicodedata.normalize("NFC", " - " + name)
        for root in onedrive_roots():
            dirs = [a for a in sorted(_children(root, 200)) if a.is_dir()]
            dirs += [b for a in dirs for b in sorted(_children(a, 200)) if b.is_dir()]
            hit = next((p for p in dirs if unicodedata.normalize("NFC", p.name).endswith(tail) and (p / "全社").is_dir()), None)
            if hit:
                break
    _found[name] = (time.time(), hit)
    return hit


def settings():
    """個人の設定。読めなければ空。library はフォルダがあるときだけ、id は英小文字の短い名前のときだけ使う。
    個人の設定に library がなく、配る側の設定（skill/設定.json）に library_folder があれば、OneDrive の同期先から探す。
    会社のライブラリを使うはずなのに見つからないときは、missing に、探したもの（フォルダの名前かパス）を入れる。
    id は、初めて共有するときに scripts/share.py が決めて設定に書く。なければ、共有済みの段はない。"""
    cfg = raw_settings()
    out = {}
    lib = Path(str(cfg.get("library") or "")).expanduser() if cfg.get("library") else None
    if lib and lib.is_dir():
        out["library"] = lib
    elif lib:
        out["missing"] = str(lib)
    if ID_RE.match(str(cfg.get("id") or "")):
        out["id"] = cfg["id"]
    if not lib:
        name = skill_settings().get("library_folder")
        found = find_library(name)
        if found:
            out["library"] = found
        elif name:
            out["missing"] = str(name)
    return out


def raw_settings():
    """個人の設定ファイルの中身。読めなければ空。"""
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return cfg if isinstance(cfg, dict) else {}


class Tier:
    """1つの段。key は内部の名前（std、company、shared、person:<ID>）、label は画面に出す札、url は置き場所の URL の頭。
    state は共有したかどうかの札（パーソナルだけ）、who はチームの中での持ち主（全社か ID。チームに出さない段は空）。"""

    def __init__(self, key, label, root, layout, url, owner=None, state="", who=""):
        self.key, self.label, self.root, self.layout, self.url, self.owner = key, label, root, layout, url, owner
        self.state, self.who = state, who

    def path(self, kind):
        rel = self.layout.get(kind)
        return self.root / rel if rel else None

    def url_of(self, path):
        """段の中のファイルの URL（標準は None。スキルの中は別の道で開く）。"""
        if not self.url:
            return None
        from urllib.parse import quote
        return self.url + quote(Path(path).resolve().relative_to(self.root.resolve()).as_posix())

    def __repr__(self):
        return f"Tier({self.key}, {self.root})"


def library_root():
    return settings().get("library")


def my_id():
    return settings().get("id")


def people():
    """会社のライブラリの 個人/ にいる人の ID。"""
    lib = library_root()
    d = lib / "個人" if lib else None
    if not d or not d.is_dir():
        return []
    return sorted(p.name for p in d.iterdir() if p.is_dir() and ID_RE.match(p.name))


def uses_library():
    """会社のライブラリを使う設定か（いまは見つからないときも含む）。"""
    cfg = settings()
    return bool(cfg.get("library") or cfg.get("missing"))


def tiers(others=False):
    """優先する順の段の並び（自分の手元、自分の共有済み、全社、標準。others=True なら最後に他の人の段）。"""
    cfg = settings()
    lib, me = cfg.get("library"), cfg.get("id")
    linked = bool(lib or cfg.get("missing"))
    out = [Tier("shared", PERSONAL, SHARED, SHARED_LAYOUT, "/_shared/", state=SHARED_NOT if linked else "")]
    if lib and me:
        out.append(Tier(f"person:{me}", PERSONAL, lib / "個人" / me, LIB_LAYOUT, f"/_lib/個人/{me}/", owner=me, state=SHARED_DONE, who=me))
    if lib:
        out.append(Tier("company", TEAM, lib / "全社", LIB_LAYOUT, "/_lib/全社/", who=COMPANY))
    out.append(Tier("std", DEFAULT, SKILL, SKILL_LAYOUT, None))
    if others and lib:
        for p in people():
            if p != me:
                out.append(Tier(f"person:{p}", TEAM, lib / "個人" / p, LIB_LAYOUT, f"/_lib/個人/{p}/", owner=p, who=p))
    return out


# ---- 基本ルール（メッセージングとデザイン）。シーンやテーマと同じく、名前付きの組を段ごとに置ける。
# デフォルトの「標準」は skill/core/ のファイルそのもの。ほかの組は <段の置き場所>/<名前>/ に、下のファイルを1つ以上置く。
# 置いていないファイルは、デフォルト（skill/core/）の同じ名前のファイルを使う
RULE_FILES = {"rules_msg": ("メッセージング方法.md", "メッセージング制約.md", "点検する語.tsv"),
              "rules_design": ("デザイン方法.md", "デザイン制約.md")}
CORE = SKILL / "core"
STD_RULE = "標準"


def rule_dirs(kind, others=False):
    """基本ルールの組の名前 → フォルダ（優先する順。同じ名前は先の段が勝つ）。_ で始まる名前（準備中）も含む。"""
    out = {}
    for t in tiers(others=others):
        if t.key == "std":
            out.setdefault(STD_RULE, CORE)
        d = t.path(kind)
        if not d or not d.is_dir():
            continue
        for sub in sorted(d.iterdir(), key=lambda x: x.name):
            if sub.is_dir() and not sub.name.startswith(".") and any((sub / f).is_file() for f in RULE_FILES[kind]):
                out.setdefault(sub.name, sub)
    return out


def rule_file(kind, name, fname):
    """基本ルールの組 name のファイル fname。組にそのファイルがなければ（組がなくても）、デフォルト（skill/core/）のもの。"""
    d = rule_dirs(kind, others=True).get(name or STD_RULE)
    if d and (d / fname).is_file():
        return d / fname
    return CORE / fname


def write_tier():
    """足したり直したりしたものを書く段。いつも自分の手元の置き場所（共有するときに、会社のライブラリの自分のフォルダへ移す）。"""
    return tiers()[0]


def tier_of(path, others=True):
    """ファイルがどの段のものか（なければ None）。もっとも深い根を選ぶ（手元の置き場所の中にライブラリがあっても分けられるように）。"""
    p = Path(path).resolve()
    best = None
    for t in tiers(others=others):
        try:
            p.relative_to(t.root.resolve())
        except ValueError:
            continue
        if best is None or len(t.root.resolve().parts) > len(best.root.resolve().parts):
            best = t
    return best


# ---- 個人の CSS の確かめ（読み込み）。持ち主の ID で始まらない指定は読み飛ばす（1人の CSS が全員のスライドを崩さないように）
def _blocks(css):
    """CSS を最上位のかたまり（前置き、{ 中身 }）に分ける。コメントは外す。"""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out, i, n = [], 0, len(css)
    while i < n:
        j = css.find("{", i)
        if j < 0:
            break
        depth, k = 1, j + 1
        while k < n and depth:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        out.append((css[i:j].strip(), css[j + 1:k - 1]))
        i = k
    return out


def scope_css(css, owner):
    """持ち主の ID（.tanaka- など）で始まる指定だけを残す。返り値は（残した CSS、読み飛ばした指定の数）。
    @media と @supports の中も同じように見る。@keyframes は名前が ID で始まるものだけ残す。:root などは読み飛ばす。"""
    head = f".{owner}-"
    kept, dropped = [], 0

    def ok_sel(sel):
        return all(s.strip().startswith(head) for s in sel.split(",") if s.strip())

    for pre, body in _blocks(css):
        if pre.startswith(("@media", "@supports")):
            inner, d = scope_css(body, owner)
            dropped += d
            if inner.strip():
                kept.append(f"{pre}{{\n{inner}\n}}")
        elif pre.startswith(("@keyframes", "@-webkit-keyframes")):
            if pre.split()[-1].startswith(f"{owner}-"):
                kept.append(f"{pre}{{{body}}}")
            else:
                dropped += 1
        elif pre and ok_sel(pre):
            kept.append(f"{pre}{{{body}}}")
        else:
            dropped += 1
    return "\n".join(kept), dropped
