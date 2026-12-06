"""スライドの各ページを、デザインテーマのスライドマスタ（themes/<名前>/template.pptx）の上に置くための部品。
export_pptx.py が HTML から自動で組み立てるときにも、手で1ページを作るときにも使う。

座標の単位はすべて HTML の px（テーマのページの大きさ）。1px = 9525 EMU = 1/96 インチ。
文字サイズも px で渡す（内部で px * 0.75 = pt に変換）。

使い方:
    import sys; sys.path.insert(0, r"<スキル>/scripts/pptx")
    from deck_pptx import Deck, ACCENT3, TX, MU
    deck = Deck("コンサル・ミニマル・ブルー")                         # テーマのテンプレートを開き、見本のページを全部外す
    s = deck.add_slide(title="ステップ1：フォルダを整える", lead="リード文")
    s.text(44, 189, 584, 37, [[("やること", 25, TX, True)]], align="center")
    deck.save(r"out.pptx")
"""
import copy
import hashlib
import math
import re
import subprocess
import tempfile
import uuid
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import use_venv  # noqa: E402
use_venv.ensure()
from pptx import Presentation  # noqa: E402
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.opc.package import Part
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_THEME_COLOR, MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.oxml.ns import qn
from lxml import etree

# アイコンとブラウザは、確認用の画面と同じものを使う（scripts/serve.py、scripts/export_pdf.py）
import json
import sys as _sys
import zipfile
_sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from serve import theme_dir, default_theme, fluent_svg  # noqa: E402
from export_pdf import browser  # noqa: E402

ICON_CACHE = Path(tempfile.gettempdir()) / "slides_icon_png"   # SVG の代替 PNG のキャッシュ

# テーマの設定。load_theme() で書き換わる。レイアウト名はテーマの pptx.json の "layouts" で変えられる
THEME_DIR = None
TEMPLATE = None
LAYOUTS = {"slide": "スライド(罫線あり)", "cover": "タイトル スライド｜type C", "divider": "ディバイダー_1", "blank": "DEFAULT"}
TITLE_FMT = {}      # レイアウトごとに、タイトルに後から掛ける書式（例 {"タイトル スライド｜type C": {"pt": 28}}）
_THEME = {}         # テンプレートのテーマ色 {"accent1": "RRGGBB", ...}


def theme_colors(template):
    """template.pptx のスライドマスタが使うテーマの配色（accent1〜6、dk1、lt1 など）を {"accent1": "RRGGBB"} で返す。"""
    with zipfile.ZipFile(template) as z:
        names = sorted(n for n in z.namelist() if n.startswith("ppt/theme/theme") and n.endswith(".xml"))
        root = etree.fromstring(z.read(names[0]))
    out = {}
    scheme = root.find(".//" + qn("a:clrScheme"))
    for el in scheme:
        tag = etree.QName(el).localname
        c = el.find(qn("a:srgbClr"))
        if c is None:
            c = el.find(qn("a:sysClr"))
            out[tag] = (c.get("lastClr") or "000000").upper() if c is not None else None
        else:
            out[tag] = c.get("val").upper()
    return out


def load_theme(theme=None):
    """デザインテーマを読む。theme はテーマの名前（手元の置き場所の themes/、スキルの themes/ の順に探す）か、テーマのフォルダのパス。
    template.pptx、pptx.json（あれば。{"layouts": {...}, "title_fmt": {...}, "font": "書体名"}）、テンプレートのテーマ色を読む。"""
    global THEME_DIR, TEMPLATE, TITLE_FMT, _THEME
    theme = theme or default_theme()   # 空なら既定のテーマ
    d = Path(theme)
    THEME_DIR = d if d.is_dir() else (theme_dir(theme) or Path(theme))
    TEMPLATE = THEME_DIR / "template.pptx"
    if not TEMPLATE.is_file():
        raise FileNotFoundError(f"テーマにスライドマスタがない: {TEMPLATE}")
    cfg = THEME_DIR / "pptx.json"
    cfg = json.loads(cfg.read_text(encoding="utf-8")) if cfg.is_file() else {}
    LAYOUTS.update(cfg.get("layouts", {}))
    TITLE_FMT = cfg.get("title_fmt", {})
    global SANS
    SANS = cfg.get("font", "Yu Gothic UI")   # 文字の書体（pptx.json の "font"。ないときは Yu Gothic UI）
    _THEME = theme_colors(TEMPLATE)
    for i, k in enumerate((ACCENT1, ACCENT2, ACCENT3, ACCENT4, ACCENT5, ACCENT6), 1):
        THEME_RGB[k] = _THEME.get(f"accent{i}", "000000")
    return THEME_DIR


PX = 9525
def px(v): return Emu(int(round(v * PX)))

# テーマ色（テンプレートの配色を変えると追従する。実際の値は load_theme() がテンプレートから読む）
ACCENT1 = MSO_THEME_COLOR.ACCENT_1  # 黄（--y）
ACCENT2 = MSO_THEME_COLOR.ACCENT_2  # 山吹
ACCENT3 = MSO_THEME_COLOR.ACCENT_3  # オレンジ（--o）
ACCENT4 = MSO_THEME_COLOR.ACCENT_4  # 赤（--red）
ACCENT5 = MSO_THEME_COLOR.ACCENT_5
ACCENT6 = MSO_THEME_COLOR.ACCENT_6
TX, MU = "1A1A1A", "5A5A5A"
SANS, MONO, MONO_JA = "Yu Gothic UI", "Consolas", "BIZ UDGothic"

def _dash(line, kind):
    """CSS の dotted / dashed に近い線種にする。PowerPoint の「破線」(dash, 4:3) は CSS の dashed より粗いので、
    短い破線 sysDash (3:1) を使う。python-pptx に sysDash の定数がないため XML の値を書き換える。"""
    if kind == "dot":
        line.dash_style = MSO_LINE_DASH_STYLE.ROUND_DOT
    elif kind == "dash":
        line.dash_style = MSO_LINE_DASH_STYLE.DASH
        line._get_or_add_ln().find(qn("a:prstDash")).set("val", "sysDash")


# PowerPoint の箇条書きの既定セット（ホーム > 箇条書き）と同じ文字・フォント。HTML の記号に最も近いものを選ぶ
BULLETS = {
    "dot":     {"char": "•", "font": "Arial"},                     # 黒丸。<li>、小さい丸の <i>（.dli i など）
    "circle":  {"char": "o", "font": "Courier New"},               # 白丸。list-style: circle、枠だけの丸
    "square":  {"char": "§", "font": "Wingdings"},                 # 黒四角。list-style: square、小さい四角
    "diamond": {"char": "u", "font": "Wingdings"},                 # 黒ひし形
    "arrow":   {"char": "Ø", "font": "Wingdings"},                 # 矢印。→ や ▶ を頭に付けた行
    "check":   {"char": "ü", "font": "Wingdings"},                 # チェック。✓ ✔
    "num":     {"autonum": "arabicPeriod"},                         # 1. 2. 3.
    "num_paren": {"autonum": "arabicParenR"},                       # 1) 2) 3)
    "num_circle": {"autonum": "circleNumDbPlain"},                  # ① ② ③
    "num_circle_black": {"autonum": "circleNumWdBlackPlain", "size": 110},  # ❶ ❷ ❸。塗りの丸に白数字のバッジ
}

ALIGN = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
ANCHOR = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}
SHAPES = {"rect": MSO_SHAPE.RECTANGLE, "round": MSO_SHAPE.ROUNDED_RECTANGLE, "oval": MSO_SHAPE.OVAL,
          "doc": MSO_SHAPE.ROUND_1_RECTANGLE,   # 右上だけ丸い四角（ファイルアイコン）
          "chevron": MSO_SHAPE.CHEVRON,          # 矢羽（左が凹、右が凸）。clip-path の矢羽ステップ
          "pentagon": MSO_SHAPE.PENTAGON,        # ホームベース（左が平ら、右が凸）。矢羽の先頭
          "triangle": MSO_SHAPE.ISOSCELES_TRIANGLE,  # 上向き三角。CSS の border で作った矢印の先
          "trapezoid": MSO_SHAPE.TRAPEZOID,      # 台形（上辺が短い）。clip-path:polygon の台形、ピラミッドの段
          # 太い矢印（軸 + 三角の頭）。adj=[軸の太さ, 頭の長さ]。軸の太さは矢の向きと直角の辺（左右向きは h、上下向きは w）で、
          # 頭の長さは min(w, h) で割った値
          "up_arrow": MSO_SHAPE.UP_ARROW, "down_arrow": MSO_SHAPE.DOWN_ARROW,
          "left_arrow": MSO_SHAPE.LEFT_ARROW, "right_arrow": MSO_SHAPE.RIGHT_ARROW,
          "left_right_arrow": MSO_SHAPE.LEFT_RIGHT_ARROW,  # 両向きの太い矢印（⇔）。adj は右向きの矢印と同じ
          "up_down_arrow": MSO_SHAPE.UP_DOWN_ARROW,        # 上下両向きの太い矢印（⇕）。adj は上向きの矢印と同じ
          "diamond": MSO_SHAPE.DIAMOND,          # ひし形（フローチャートの判断。clip-path のひし形）
          # 上の2角だけ丸い四角（overflow:hidden で角を切った画面のタイトルバーなど）。radius は角丸の半径
          "round2same": MSO_SHAPE.ROUND_2_SAME_RECTANGLE}
PRST = {m.xml_value: m for m in MSO_SHAPE if getattr(m, "xml_value", None)}


def shape_type(name):
    """図形の名前を MSO_SHAPE にする。SHAPES の名前か、PowerPoint の prst の名前（ECMA-376 の ST_ShapeType。
    wedgeRectCallout、flowChartDecision、bracePair など）を受ける。どちらでもなければ None。"""
    return SHAPES.get(name) or PRST.get(name)


def _color(target, color):
    """target は font.color / fill.fore_color / line.color。color は 'RRGGBB' かテーマ色。"""
    if isinstance(color, str):
        target.rgb = RGBColor.from_string(color)
    else:
        target.theme_color = color


def _set_font(run, size, color=TX, bold=False, latin=None, ea=None):
    latin, ea = latin or SANS, ea or SANS   # 既定はテーマの書体（読み込んだあとの値を使うため、引数の既定値に書かない）
    f = run.font
    f.size = Pt(size * 0.75); f.bold = bold; _color(f.color, color)
    rPr = run._r.get_or_add_rPr()
    # 日本語は a:ea を指定しないと PowerPoint 側の既定フォントに化ける
    for tag, face in (("a:latin", latin), ("a:ea", ea)):
        el = rPr.find(qn(tag))
        if el is None:
            el = etree.SubElement(rPr, qn(tag))
        el.set("typeface", face)


THEME_NAME = {ACCENT1: "Accent1", ACCENT2: "Accent2", ACCENT3: "Accent3", ACCENT4: "Accent4", ACCENT5: "Accent5", ACCENT6: "Accent6"}
THEME_RGB = {}      # load_theme() がテンプレートの配色で埋める


def _color_svg(svg, color):
    """SVG のすべての図形を1色で塗る。テーマ色なら、PowerPoint の標準アイコンと同じ class
    (MsftOfcThm_Accent3_Fill_v2 など) を付ける。PowerPoint はこの class を見てテーマ色として扱う。"""
    if isinstance(color, str):
        rgb, cls = color, None
    else:
        rgb, cls = THEME_RGB[color], f"MsftOfcThm_{THEME_NAME[color]}_Fill_v2"
    shapes = r"<(path|circle|rect|ellipse|polygon)\b"
    if cls:
        svg = re.sub(r"(<svg\b[^>]*>)", rf"\1<style>.{cls}{{fill:#{rgb};}}</style>", svg, count=1)
        svg = re.sub(shapes, rf'<\1 class="{cls}" fill="#{rgb}"', svg)
    else:
        svg = re.sub(shapes, rf'<\1 fill="#{rgb}"', svg)
    return svg


def _svg_png(svg, size=256):
    """代替用の PNG を Chrome（なければ Edge）のヘッドレスで描く（透明背景）。同じ SVG は ICON_CACHE に保存して使い回す。"""
    key = hashlib.md5(svg.encode("utf-8")).hexdigest()[:16]
    png = ICON_CACHE / f"{key}.png"
    if png.exists():
        return png
    ICON_CACHE.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    page = tmp / "icon.html"
    page.write_text("<!doctype html><html><body style='margin:0;background:transparent'>"
                    + re.sub(r"<svg\b", f'<svg style="display:block;width:{size}px;height:{size}px"', svg, count=1)
                    + "</body></html>", encoding="utf-8")
    for _ in range(5):  # ブラウザはまれに何も保存せずに終わるので、保存されるまでやり直す
        subprocess.run([browser(), "--headless=new", "--use-mock-keychain", "--password-store=basic", "--disable-gpu", "--hide-scrollbars",
                        f"--user-data-dir={tmp / 'profile'}", f"--window-size={size},{size}",
                        "--default-background-color=00000000", f"--screenshot={png}", page.as_uri()],
                       capture_output=True, timeout=60)
        if png.exists():
            return png
    raise RuntimeError(f"PNG を作れませんでした: {png}")


def bezier(p0, p1, p2, p3, n=16):
    """3次ベジェ曲線を n 分割した点列（p0 は含まない）。SVG の path の C コマンドを freeform にするときに使う。"""
    pts = []
    for i in range(1, n + 1):
        t = i / n; u = 1 - t
        pts.append(tuple(u**3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t**3 * d
                         for a, b, c, d in zip(p0, p1, p2, p3)))
    return pts


def quad(p0, q, p1, n=16):
    """SVG の path の Q（2次ベジェ）を3次に直して点列にする（p0 は含まない）。"""
    c1 = (p0[0] + 2 / 3 * (q[0] - p0[0]), p0[1] + 2 / 3 * (q[1] - p0[1]))
    c2 = (p1[0] + 2 / 3 * (q[0] - p1[0]), p1[1] + 2 / 3 * (q[1] - p1[1]))
    return bezier(p0, c1, c2, p1, n)


def svg_box(sx, sy, sw, sh, vw, vh):
    """SVG の viewBox（幅 vw, 高さ vh）を preserveAspectRatio="xMidYMid meet"（既定）で svg 要素の実寸
    (sx, sy, sw, sh) に当てはめる。戻り値は (f, k)。f(x, y) は viewBox の座標をページの px にする関数、k は倍率。
    縦横比が違うと絵柄は中央に寄るので、svg 要素の左上を足すだけでは位置がずれる。"""
    k = min(sw / vw, sh / vh)
    ox, oy = sx + (sw - vw * k) / 2, sy + (sh - vh * k) / 2
    return (lambda x, y: (ox + x * k, oy + y * k)), k


def arc_path_points(d, f=lambda x, y: (x, y), n=10):
    """SVG の path（M と A だけでできた閉じた形。雲の吹き出しなど）を点列にする。HTML の path をそのまま渡す。
    A は large-arc=0 の弧だけを想定。sweep=1 は画面上で時計回り。f は viewBox → px の変換（svg_box の戻り値）。"""
    toks = re.findall(r"[MAZ]|-?[\d.]+", d)
    pts, i, cur = [], 0, None
    while i < len(toks):
        t = toks[i]
        if t == "M":
            cur = (float(toks[i + 1]), float(toks[i + 2])); pts.append(cur); i += 3
        elif t == "A":
            r, _, _, _, sweep, x, y = (float(v) for v in toks[i + 1:i + 8]); i += 8
            (x0, y0), (x1, y1) = cur, (x, y)
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            dx, dy = x1 - x0, y1 - y0
            half = math.hypot(dx, dy) / 2
            hgt = math.sqrt(max(r * r - half * half, 0))
            s = 1 if sweep else -1
            nx, ny = -dy / (2 * half), dx / (2 * half)  # 進行方向の右手（y 下向き座標）
            cx, cy = mx + s * hgt * nx, my + s * hgt * ny
            a0, a1 = math.atan2(y0 - cy, x0 - cx), math.atan2(y1 - cy, x1 - cx)
            if sweep:
                while a1 <= a0: a1 += 2 * math.pi
            else:
                while a1 >= a0: a1 -= 2 * math.pi
            for j in range(1, n + 1):
                a = a0 + (a1 - a0) * j / n
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
            cur = (x1, y1)
        else:
            i += 1
    return [f(x, y) for x, y in pts]


def rotate_point(cx, cy, x, y, deg):
    """点 (x, y) を (cx, cy) の周りに deg 度回す（画面上で時計回り。CSS の rotate と同じ向き）。"""
    a = math.radians(deg)
    dx, dy = x - cx, y - cy
    return cx + dx * math.cos(a) - dy * math.sin(a), cy + dx * math.sin(a) + dy * math.cos(a)


def fade(shape, opacity):
    """CSS の opacity 相当。図形の塗りと文字のすべての a:solidFill に透明度 (a:alpha) を付ける（テーマ色のままにできる）。
    opacity: 0〜1。グループに渡すと中の図形すべてに掛かる。"""
    for sf in shape._element.iter(qn("a:solidFill")):
        clr = sf[0]
        for a in clr.findall(qn("a:alpha")):
            clr.remove(a)
        etree.SubElement(clr, qn("a:alpha"), val=str(int(opacity * 100000)))
    return shape


def fill_alpha(shape, opacity):
    """塗りだけに透明度を付ける（CSS の background: rgba(...)）。fade() と違い、枠線と文字には掛からない。
    opacity: 0〜1。"""
    sf = shape._element.spPr.find(qn("a:solidFill"))
    etree.SubElement(sf[0], qn("a:alpha"), val=str(int(opacity * 100000)))
    return shape


def line_alpha(shape, opacity):
    """枠線の色だけに透明度を付ける（rgba() の枠）。opacity: 0〜1。"""
    sf = shape.line._ln.find(qn("a:solidFill"))
    etree.SubElement(sf[0], qn("a:alpha"), val=str(int(opacity * 100000)))
    return shape


def svg_path_points(d, f=lambda x, y: (x, y), n=16):
    """SVG の path の d（M L H V C S Q T Z。大文字の絶対座標だけ）を点列にする。曲線は n 分割。
    A（円弧）は arc_path_points を使う。f は viewBox → px の変換（svg_box の戻り値か、svg 要素の左上を足す関数）。
    戻り値は点列（M が複数あるときは続けてつなぐので、別々の線は path を分けて呼ぶ）。"""
    toks = re.findall(r"[MLHVCSQTZ]|-?\d*\.?\d+(?:e-?\d+)?", d)
    pts, i, cmd, cur, start, ctrl = [], 0, None, (0.0, 0.0), (0.0, 0.0), None
    num = lambda k: float(toks[i + k])
    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]; i += 1
            if cmd == "Z":
                pts.append(start); cur = start; ctrl = None
            continue
        if cmd in "ML":
            cur = (num(0), num(1)); i += 2
            if cmd == "M":
                start = cur; cmd = "L"  # M の後に続く座標は L として扱う（SVG の決まり）
            pts.append(cur); ctrl = None
        elif cmd == "H":
            cur = (num(0), cur[1]); i += 1; pts.append(cur); ctrl = None
        elif cmd == "V":
            cur = (cur[0], num(0)); i += 1; pts.append(cur); ctrl = None
        elif cmd in "CS":
            if cmd == "C":
                c1, c2, end = (num(0), num(1)), (num(2), num(3)), (num(4), num(5)); i += 6
            else:  # S の1つ目の制御点は、直前の制御点を現在の点で折り返した点
                c1 = (2 * cur[0] - ctrl[0], 2 * cur[1] - ctrl[1]) if ctrl else cur
                c2, end = (num(0), num(1)), (num(2), num(3)); i += 4
            pts += bezier(cur, c1, c2, end, n)
            cur, ctrl = end, c2
        elif cmd in "QT":
            if cmd == "Q":
                q, end = (num(0), num(1)), (num(2), num(3)); i += 4
            else:
                q = (2 * cur[0] - ctrl[0], 2 * cur[1] - ctrl[1]) if ctrl else cur
                end = (num(0), num(1)); i += 2
            pts += quad(cur, q, end, n)
            cur, ctrl = end, q
        else:
            i += 1
    return [f(x, y) for x, y in pts]


def area_under(curve, a, b, base):
    """曲線の下で x が a〜b の範囲の領域を、閉じた多角形の点列にする（曲線は x が増える向きの点列、px）。
    SVG の clipPath で曲線の下を区分ごとに塗り分けた分布を、区分ごとの freeform にするときに使う。base は底の線の y。"""
    def at(x):
        for (x0, y0), (x1, y1) in zip(curve, curve[1:]):
            if x0 <= x <= x1:
                return (x, y0 + (y1 - y0) * (x - x0) / (x1 - x0) if x1 != x0 else y0)
        return (x, base)
    return [at(a)] + [p for p in curve if a < p[0] < b] + [at(b), (b, base), (a, base)]


def svg_path_line(s, d, f, color="222222", lw=2, dash=None, head=None, tail=None):
    """SVG の path（marker の矢じり付きの線）を1本の折れ線にする。head / tail は arrow_ends と同じ (幅, 長さ)。
    s はページかグループ。f は viewBox → px の変換。"""
    sh = s.polyline(svg_path_points(d, f), color=color, lw=lw, dash=dash)
    return arrow_ends(sh, head=head, tail=tail) if head or tail else sh


def sector_points(cx, cy, r, a0, a1, f=lambda x, y: (x, y), step=3):
    """扇形（中心 → 円弧 → 中心）の点列。角度は度で、12時の向きを 0 に時計回り（SVG の sweep-flag 1 の向き）。
    a1 < a0 なら 360 を足す。円弧は step 度ごとに分ける。f は viewBox → px の変換（svg 要素の左上を足す関数など）。"""
    if a1 <= a0:
        a1 += 360
    n = max(2, math.ceil((a1 - a0) / step))
    pts = [(cx, cy)]
    for i in range(n + 1):
        t = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((cx + r * math.sin(t), cy - r * math.cos(t)))
    return [f(x, y) for x, y in pts]

def rot_label(s, cx, cy, w, h, paras, deg=-90):
    """SVG の <text transform="rotate(-90 ...)">（縦軸の見出し）。中心 cx, cy、回す前の幅 w と高さ h の
    テキストボックスを中央寄せで置き、deg だけ回す。"""
    tb = s.text(cx - w / 2, cy - h / 2, w, h, paras, align="center")
    tb.rotation = deg
    return tb


def arrow_ends(shape, head=None, tail=None):
    """線（line / polyline の戻り値）の端に三角の矢じりを付ける。head は始点、tail は終点。
    値は (幅, 長さ) で 'sm' / 'med' / 'lg'（線幅の 2 / 3 / 5 倍）。SVG で線と三角を別々に描いた矢印を1本の線にできる。"""
    ln = shape.line._get_or_add_ln()
    for tag, spec in (("a:headEnd", head), ("a:tailEnd", tail)):
        if spec:
            w, l = spec
            etree.SubElement(ln, qn(tag), type="triangle", w=w, len=l)
    return shape


def strike(textbox):
    """テキストボックス（または文字の入った図形）の全ランに取り消し線を付ける（CSS の text-decoration: line-through）。"""
    for p in textbox.text_frame.paragraphs:
        for r in p.runs:
            r._r.get_or_add_rPr().set("strike", "sngStrike")
    return textbox


def _add_run(p, r, size=16, color=TX, spacing=None):
    """段落 p にラン r = (文字, size, color, bold, latin, ea[, {オプション}]) を足す。size 以降は省略可。
    最後に dict を付けると {"italic": True, "spacing": px（字間、CSS の letter-spacing）, "strike": True} を指定できる。"""
    opt = r[-1] if len(r) > 1 and isinstance(r[-1], dict) else {}
    r = r[:-1] if opt else r
    t, sz, c, bold, latin, ea = (list(r) + [size, color, False, SANS, SANS][len(r) - 1:])[:6]
    run = p.add_run(); run.text = t
    _set_font(run, sz, c, bold, latin, ea)
    if opt.get("italic"):
        run.font.italic = True
    sp = opt.get("spacing", spacing)
    if sp:
        run._r.get_or_add_rPr().set("spc", str(int(sp * 75)))  # 1/100 pt
    if opt.get("strike"):
        run._r.get_or_add_rPr().set("strike", "sngStrike")
    if opt.get("baseline"):
        run._r.get_or_add_rPr().set("baseline", str(opt["baseline"]))
    return run


def _nth(v, i):
    """数値ならそのまま、リストなら i 番目（段落ごとの行送り・余白）。"""
    if isinstance(v, (list, tuple)):
        return v[i] if i < len(v) else None
    return v


def _fill_paras(tf, paras, align, line=None, before=None, spacing=None):
    """テキストフレームに段落を入れる。line: 行送り px（数値かリスト）。
    before: 段落の前の余白 px。数値なら2段落目から（CSS の gap）、リストなら段落ごと。"""
    for i, runs in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = ALIGN[align]
        ln = _nth(line, i)
        if ln:
            p.line_spacing = Pt(ln * 0.75)
        bf = _nth(before, i) if isinstance(before, (list, tuple)) else (before if i else None)
        if bf:
            p.space_before = Pt(bf * 0.75)
        for r in runs:
            _add_run(p, r, spacing=spacing)


class Slide:
    """ページやグループ（group() の戻り値）に図形を置く部品。"""
    def __init__(self, slide):
        self.slide = slide
        self.shapes = slide.shapes

    def text(self, x, y, w, h, paras, align="left", anchor="middle", line=None, wrap=False, before=None,
             vert=None, spacing=None):
        """paras: 段落のリスト。段落はランのリスト。ランは (文字, size, color, bold, latin, ea) で、size 以降は省略可。
        最後に {"italic": True, "spacing": px, "strike": True} の dict を付けてもよい。
        HTML の <br> は段落を分けて再現する（wrap=False で PowerPoint 側の勝手な折り返しを防ぐ）。
        line: 行送り（px）。CSS で line-height を指定している箇所は font-size * line-height を渡す。
              段落ごとに違うとき（見出し + 小さい補足など）はリストで渡す。
        before: 段落の前の余白（px）。数値なら2段落目から（CSS の gap）、リストなら段落ごと。
        vert: "eaVert" で縦書き（CSS の writing-mode: vertical-rl）。spacing: 全ランの字間（px、letter-spacing）。"""
        tb = self.shapes.add_textbox(px(x), px(y), px(w), px(h))
        tf = tb.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.word_wrap = wrap
        tf.vertical_anchor = ANCHOR[anchor]
        if vert:
            tf._txBody.bodyPr.set("vert", vert)
        _fill_paras(tf, paras, align, line, before, spacing)
        return tb

    def shape_text(self, shape, paras, align="center", anchor="middle", line=None, gap=0, wrap=True, vert=None,
                   margins=0, spacing=None, before=None):
        """図形の中に複数段落・複数ランの文字を入れる（label() の複数段落版）。paras は text() と同じ。
        gap: 段落の間の余白 px（CSS の gap）。before を渡すと gap より優先。
        margins: 内側の余白 px。数値か (左, 上, 右, 下)。vert="eaVert" で縦書き。"""
        tf = shape.text_frame
        m = margins if isinstance(margins, (list, tuple)) else (margins,) * 4
        tf.margin_left, tf.margin_top, tf.margin_right, tf.margin_bottom = [px(v) for v in m]
        tf.word_wrap = wrap
        tf.vertical_anchor = ANCHOR[anchor]
        if vert:
            tf._txBody.bodyPr.set("vert", vert)
        _fill_paras(tf, paras, align, line, before if before is not None else gap, spacing)
        return shape

    def bullets(self, x, y, w, h, items, size, color=TX, bullet="dot", bullet_color=None,
                indent=None, gap=0, line=None, anchor="top", bullet_size=None):
        """同じ性質の項目の並び（箇条書き・番号付きの手順）を、1つのテキストボックスの段落として描く。
        項目ごとにテキストボックスを分けず、行頭記号は PowerPoint の箇条書き書式で付ける（後から項目を足しても崩れない）。
        items: 項目のリスト。項目は文字列か、text() と同じラン列 [(文字, size, color, bold), ...]。
        bullet: BULLETS のキー（HTML の記号に見た目が最も近いものを選ぶ）。
        indent: 記号から本文までの幅（px）。省略時は文字サイズの1.2倍。gap: 項目間の余白（px、CSS の gap / margin）。
        bullet_size: 記号の大きさ（本文に対する %）。HTML のバッジが本文より大きいときに上げる。"""
        tb = self.shapes.add_textbox(px(x), px(y), px(w), px(h))
        tf = tb.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.word_wrap = True  # 箇条書きは折り返したとき2行目が本文の頭にそろう
        tf.vertical_anchor = ANCHOR[anchor]
        ind = px(indent if indent is not None else size * 1.2)
        for i, item in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            if line:
                p.line_spacing = Pt(line * 0.75)
            if gap and i < len(items) - 1:
                p.space_after = Pt(gap * 0.75)
            for r in ([(item, size, color)] if isinstance(item, str) else item):
                _add_run(p, r, size, color)
            pPr = p._p.get_or_add_pPr()
            pPr.set("marL", str(ind)); pPr.set("indent", str(-ind))
            spec = BULLETS[bullet]
            bc = bullet_color or color
            buClr = etree.SubElement(pPr, qn("a:buClr"))
            if isinstance(bc, str):
                etree.SubElement(buClr, qn("a:srgbClr"), val=bc)
            else:  # テーマ色
                etree.SubElement(buClr, qn("a:schemeClr"), val={ACCENT1: "accent1", ACCENT2: "accent2",
                                                                ACCENT3: "accent3", ACCENT4: "accent4"}[bc])
            etree.SubElement(pPr, qn("a:buSzPct"), val=str(int((bullet_size or spec.get("size", 100)) * 1000)))
            if "autonum" in spec:
                etree.SubElement(pPr, qn("a:buFont"), typeface=SANS)
                etree.SubElement(pPr, qn("a:buAutoNum"), type=spec["autonum"])
            else:
                etree.SubElement(pPr, qn("a:buFont"), typeface=spec["font"])
                etree.SubElement(pPr, qn("a:buChar"), char=spec["char"])
        return tb

    def rect(self, x, y, w, h, fill=None, line=None, lw=1, shape="rect", radius=None, dash=None, adj=None):
        """radius: 図形の1つ目の調整値を px で渡す。round/doc は角丸の半径（CSS の border-radius）、
        chevron/pentagon は矢羽の深さ（clip-path の calc(100% - 30px) なら 30）、trapezoid は上辺の左右の食い込み。
        adj: 調整値を 0〜1 の比のリストで順に渡す（矢印の軸の太さと頭の長さなど）。radius より後に掛かる。
        dash: 枠線を 'dot' / 'dash' にする（CSS の border-style）。"""
        sh = self.shapes.add_shape(shape_type(shape), px(x), px(y), px(w), px(h))
        if fill:
            sh.fill.solid(); _color(sh.fill.fore_color, fill)
        else:
            sh.fill.background()
        if line:
            _color(sh.line.color, line); sh.line.width = Pt(lw * 0.75)
            if dash:
                _dash(sh.line, dash)
        else:
            sh.line.fill.background()
        if radius is not None:
            sh.adjustments[0] = radius / min(w, h)
        for i, v in enumerate(adj or ()):
            sh.adjustments[i] = v
        sh.shadow.inherit = False  # テーマ既定の影を消す（空の a:effectLst ができる）
        return sh

    def label(self, shape, t, size, color=TX, bold=False, wrap=None):
        """図形の中央に文字を置く（番号の丸、ステップ表示の箱など）。
        wrap=False で折り返さない（ラベルの字幅が PowerPoint で少し広がって2行になるのを防ぐ）。"""
        tf = shape.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        if wrap is not None:
            tf.word_wrap = wrap
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
        r = p.add_run(); r.text = t
        _set_font(r, size, color, bold)
        return shape

    def line(self, x1, y1, x2, y2, color="222222", lw=2, dash=None):
        """dash: None / 'dot' / 'dash'。CSS の border を線で描くときに使う。"""
        c = self.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, px(x1), px(y1), px(x2), px(y2))
        _color(c.line.color, color); c.line.width = Pt(lw * 0.75)
        if dash:
            _dash(c.line, dash)
        st = c._element.find(qn("p:style"))  # コネクタはテーマ既定の影が付くので外す
        if st is not None:
            c._element.remove(st)
        return c

    def polyline(self, points, color="222222", lw=2, dash=None):
        """折れ線（閉じない）。CSS で border の3辺だけ描いたコの字などを、角がつながった1本の線で描く。
        points: [(x, y), ...]（px）。線を3本に分けると角で破線の継ぎ目がずれる。"""
        (x0, y0), rest = points[0], points[1:]
        fb = self.shapes.build_freeform(px(x0), px(y0), scale=1.0)
        fb.add_line_segments([(px(x), px(y)) for x, y in rest], close=False)
        sh = fb.convert_to_shape()
        sh.fill.background()
        _color(sh.line.color, color); sh.line.width = Pt(lw * 0.75)
        if dash:
            _dash(sh.line, dash)
        sh.shadow.inherit = False
        return sh

    def freeform(self, points, fill=None, line=None, lw=1):
        """閉じた多角形。SVG の path は bezier() で点列にしてから渡す（python-pptx は曲線を描けないため）。"""
        (x0, y0), rest = points[0], points[1:]
        fb = self.shapes.build_freeform(px(x0), px(y0), scale=1.0)
        fb.add_line_segments([(px(x), px(y)) for x, y in rest], close=True)
        sh = fb.convert_to_shape()
        if fill:
            sh.fill.solid(); _color(sh.fill.fore_color, fill)
        else:
            sh.fill.background()
        if line:
            _color(sh.line.color, line); sh.line.width = Pt(lw * 0.75)
        else:
            sh.line.fill.background()
        sh.shadow.inherit = False
        return sh

    def triangle(self, x, y, w, h, direction="up", fill=None, line=None, lw=1):
        """向きを指定した二等辺三角形。x, y, w, h は回転後の外接矩形（CSS の border で作った三角の実寸）。
        PowerPoint の三角形は頂点が上なので、left/right は縦横を入れ替えた箱を回転させる。"""
        rot = {"up": 0, "right": 90, "down": 180, "left": 270}[direction]
        if rot in (90, 270):
            cx, cy = x + w / 2, y + h / 2
            sh = self.rect(cx - h / 2, cy - w / 2, h, w, fill=fill, line=line, lw=lw, shape="triangle")
        else:
            sh = self.rect(x, y, w, h, fill=fill, line=line, lw=lw, shape="triangle")
        sh.rotation = rot
        return sh

    def step_tracker(self, active, total=7, sep_after=2, right=1027, y=36, color=None):
        """右上のステップ表示（研修スライドの .trk から作った）。右上のロゴ（テンプレートにあれば）を避け、タイトル下罫線の右端 right に右寄せする。
        active: 強調する番号。sep_after: その番号の後ろに区切りの縦線を入れる（初回だけ / 会議のたびに）。"""
        color = color or ACCENT3
        g = self.group()
        xs, x = [], right - (total * 34 + (total - 1) * 4 + 20)
        for n in range(1, total + 1):
            xs.append(x); x += 38
            if n == sep_after:
                x += 20
        for n, bx in enumerate(xs, 1):
            on = n == active
            box = g.rect(bx, y, 34, 32, fill=color if on else "FFFFFF", line=color if on else "DDDDDD",
                         shape="round", radius=3)
            g.label(box, str(n), 17, "FFFFFF" if on else "999999", on)
        if sep_after:
            g.text(xs[sep_after - 1] + 38, y, 16, 32, [[("|", 17, "CCCCCC")]], align="center")
        return g

    def icon(self, name, x, y, w, h=None, color=None, alt=None, style="filled"):
        """Fluent のアイコン（自分、全社、手元、標準〔skill/icons/fluent/〕、~/icons/fluent/ の順に探す。serve.fluent_svg）の SVG を、PowerPoint の標準アイコンと同じ形（SVG + 代替PNG）で置く。
        name: ファイル名（拡張子なし。例 "person", "people_team"）。日本語の別名は ICON_ALIAS を参照。
        color: 'RRGGBB' かテーマ色。テーマ色は標準アイコンと同じ class 名で埋め込むので、PowerPoint で色を変えられる。
        style: "filled"（塗りつぶし）か "regular"（線画）。HTML で枠線だけの絵柄（書類、吹き出し、i の丸）は regular。
        置いたあと PowerPoint の「図形に変換」で編集可能な図形にもできる。"""
        src = fluent_svg(name, style)  # 確認用の画面と同じ置き場と日本語の呼び名
        if src is None:
            raise FileNotFoundError(f"アイコンがありません: {name}（skill/icons/fluent を検索して近い名前を探す）")
        color = color or ACCENT3
        svg = _color_svg(src.replace('fill="currentColor" ', "", 1), color)
        h = h if h is not None else w
        return self._svg_pic(svg, x, y, w, h, alt or name)

    def _svg_pic(self, svg, x, y, w, h, alt):
        """SVG 文字列を、PowerPoint の標準アイコンと同じ形（代替PNG の画像 + a:extLst の svgBlip）で置く。"""
        png = _svg_png(svg)
        pic = self.shapes.add_picture(str(png), px(x), px(y), px(w), px(h))
        part = self.shapes.part
        pkg = part.package
        svg_part = Part(pkg.next_partname("/ppt/media/image%d.svg"), "image/svg+xml", pkg, svg.encode("utf-8"))
        rid = part.relate_to(svg_part, RT.IMAGE)
        blip = pic._element.blipFill.find(qn("a:blip"))
        ext_lst = etree.SubElement(blip, qn("a:extLst"))
        ext = etree.SubElement(ext_lst, qn("a:ext"), uri="{96DAC541-7B7A-43D3-8B79-37D633B846F1}")
        etree.SubElement(ext, "{http://schemas.microsoft.com/office/drawing/2016/SVG/main}svgBlip",
                         {qn("r:embed"): rid})
        pic._element.nvPicPr.cNvPr.set("descr", alt)
        return pic

    def svg_picture(self, path, x, y, h):
        """HTML の <img src="*.svg" style="height:h">（色付きのロゴなど）を、色を変えずに SVG + 代替PNG で置く。
        viewBox を正方形に広げて代替PNG（_svg_png は正方形で描く）と縦横比をそろえ、実寸の箱の中央に置く。
        x, y は img の左上。戻り値: (図形, 絵柄の実際の幅 px)。横に並ぶ文字の x は x + 幅 + gap で求める。"""
        svg = Path(path).read_text(encoding="utf-8")
        vb = re.search(r'viewBox="([^"]+)"', svg)
        vx, vy, vw, vh = map(float, vb.group(1).split())
        side = max(vw, vh)
        sq = f"{vx - (side - vw) / 2:g} {vy - (side - vh) / 2:g} {side:g} {side:g}"
        svg = svg.replace(vb.group(0), f'viewBox="{sq}"', 1)
        w = h * vw / vh                       # 絵柄の実際の幅
        box = h * side / vh                   # 正方形の箱の一辺
        pic = self._svg_pic(svg, x + w / 2 - box / 2, y + h / 2 - box / 2, box, box, Path(path).stem)
        return pic, w

    def picture(self, path, x, y, w, h, alt=None):
        """<img src="*.png / *.jpg">（スクリーンショット、写真）を実測の位置と大きさで置く。SVG は svg_picture を使う。"""
        pic = self.shapes.add_picture(str(path), px(x), px(y), px(w), px(h))
        pic._element.nvPicPr.cNvPr.set("descr", alt or Path(path).stem)
        return pic

    def border_box(self, x, y, w, h, fill=None, line=None, lw=1, **kw):
        """CSS の border（box-sizing:border-box）の箱。PowerPoint の線は輪郭の中心に描かれるので、
        線の太さの半分だけ内側に縮めて、外形を実測の箱に合わせる。x, y, w, h は実測の箱。kw は rect と同じ。"""
        k = lw / 2 if line else 0
        return self.rect(x + k, y + k, w - 2 * k, h - 2 * k, fill=fill, line=line, lw=lw, **kw)

    def group(self):
        """関連する図形をまとめるグループを作る。戻り値は Slide と同じ部品が使える。
        カード1枚、吹き出しと中身など、PowerPoint で一緒に動かしたいものはグループに入れる。"""
        return Slide(self.shapes.add_group_shape())

    def shadow(self, shape, blur=16, dist=6, alpha=8, color="000000"):
        """CSS の box-shadow: 0 <dist>px <blur>px rgba(0,0,0,<alpha/100>) 相当の影を付ける。
        color: 影の色 'RRGGBB'（rgba(232,115,12,.14) のような色付きの影なら "E8730C", alpha=14）。
        rect() 済みの図形には空の effectLst があるので、新しく作らずそこへ足す（2つあると PowerPoint で開けない）。"""
        spPr = shape._element.spPr
        eff = spPr.find(qn("a:effectLst"))
        if eff is None:
            eff = etree.SubElement(spPr, qn("a:effectLst"))
        sh = etree.SubElement(eff, qn("a:outerShdw"), blurRad=str(blur * PX), dist=str(dist * PX),
                              dir="5400000", algn="t", rotWithShape="0")
        clr = etree.SubElement(sh, qn("a:srgbClr"), val=color)
        etree.SubElement(clr, qn("a:alpha"), val=str(alpha * 1000))
        return shape

    def column_bullets(self, x, y, w, h, items, cols, size, col_gap=0, **kw):
        """CSS grid の段組みの箇条書き（ul { display:grid; grid-template-columns: repeat(N, 1fr) }）を、
        段組みのテキストボックス1つで描く。items は HTML の並び（行優先）で渡す。PowerPoint の段組みは列優先で
        流れるので、ここで並べ替える。h は1列の行数ぶんの高さにする（余ると次の列へ送られない）。
        col_gap: 列の間隔 px。残りの引数は bullets() と同じ。"""
        rows = -(-len(items) // cols)
        order = [items[r * cols + c] for c in range(cols) for r in range(rows) if r * cols + c < len(items)]
        tb = self.bullets(x, y, w, h, order, size, **kw)
        bp = tb.text_frame._txBody.bodyPr
        bp.set("numCol", str(cols))
        bp.set("spcCol", str(int(col_gap * PX)))
        return tb

    def left_bar_card(self, x, y, w, h, r, bw, bar, line="CFCFCF", lw=1.5, fill="FFFFFF"):
        """左だけ太い帯のある角丸カード（border: 1.5px + border-left: 6px + border-radius: 8px）。
        r: 角丸の半径、bw: 左の帯の太さ、bar: 帯の色。角丸の枠を描き、左辺に沿って外側の角の丸みに合わせた帯を
        freeform で重ねる（細長い四角を重ねると角からはみ出す）。戻り値は枠の図形（影はこれに付ける）。"""
        card = self.rect(x, y, w, h, fill=fill, line=line, lw=lw, shape="round", radius=r)
        k = r * 0.448  # 円弧を3次ベジェで近似するときの制御点の距離（1 - 0.552）
        pts = [(x + r, y)]
        pts += bezier((x + r, y), (x + k, y), (x, y + k), (x, y + r))
        pts += [(x, y + h - r)]
        pts += bezier((x, y + h - r), (x, y + h - k), (x + k, y + h), (x + r, y + h))
        pts += [(x + bw, y + h - lw), (x + bw, y + lw)]
        self.freeform(pts, fill=bar)
        return card

    def svg_text(self, x, base, t, size, color=TX, bold=False, anchor="middle", w=None):
        """SVG の <text x y text-anchor> を置く。SVG の y はベースラインなので、箱の上端を size ほど上げる。
        anchor: text-anchor の値（middle は x が中心、start は左端、end は右端）。"""
        w = w or max(60, len(t) * size * 1.15)
        x0 = {"middle": x - w / 2, "start": x, "end": x - w}[anchor]
        al = {"middle": "center", "start": "left", "end": "right"}[anchor]
        return self.text(x0, base - size * 1.08, w, size * 1.4, [[(t, size, color, bold)]], align=al, anchor="top")

    def rot_rect(self, cx, cy, deg, x, y, w, h, **kw):
        """CSS で transform: rotate(deg) した親（中心 cx, cy）の中の箱を置く。x, y, w, h は回す前の位置。
        箱の中心を親の中心の周りに回し、箱も同じ角度だけ回す。残りの引数は rect() と同じ。"""
        mx, my = rotate_point(cx, cy, x + w / 2, y + h / 2, deg)
        sh = self.rect(mx - w / 2, my - h / 2, w, h, **kw)
        sh.rotation = deg
        return sh


class Deck:
    def __init__(self, theme=None, keep_slides=False):
        load_theme(theme)
        self.prs = Presentation(TEMPLATE)
        if not keep_slides:
            lst = self.prs.slides._sldIdLst
            for sldId in list(lst):
                self.prs.part.drop_rel(sldId.rId); lst.remove(sldId)
            # 見本のページ用のセクションも外す（消したページを指したまま残ると PowerPoint が修復を求める）
            ext_lst = self.prs.part._element.find(qn("p:extLst"))
            if ext_lst is not None:
                for ext in ext_lst.findall(qn("p:ext")):
                    if ext.get("uri") == "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}":
                        ext_lst.remove(ext)

    def layout(self, name):
        for l in self.prs.slide_layouts:
            if l.name == name:
                return l
        raise KeyError(f"レイアウトがありません: {name} / 候補: {[l.name for l in self.prs.slide_layouts]}")

    def add_slide(self, layout=None, title=None, lead=None, notes=None, slide_number=True,
                  title_fmt=None):
        """title: 文字列、または [(文字,), (文字, {"size": px, "color": .., "bold": ..}), ...] のラン列。
        書式を省いたランはテンプレートのタイトル書式（Yu Gothic UI 24pt 太字）のまま。
        文字列の "\\n" は段落の区切りになる（表紙の2行タイトルなど）。lead の "\\n" も同じ。
        title_fmt: タイトル全体に後から掛ける書式 {"pt": 28, "bold": True}。レイアウトの既定書式と、
        テンプレートの見本ページで手動で付けている書式が違うときに使う（テーマの pptx.json の "title_fmt"）。"""
        layout = LAYOUTS.get(layout, layout) if layout else LAYOUTS["slide"]  # "slide" "cover" "divider" "blank" か、レイアウト名
        lay = self.layout(layout)
        sl = self.prs.slides.add_slide(lay)
        if isinstance(title, str) and "\n" in title:
            sl.shapes.title.text_frame.text = title
        elif title is not None:
            p = sl.shapes.title.text_frame.paragraphs[0]
            for item in ([(title,)] if isinstance(title, str) else title):
                r = p.add_run(); r.text = item[0]
                opt = item[1] if len(item) > 1 else {}
                if "size" in opt: r.font.size = Pt(opt["size"] * 0.75)
                if "color" in opt: _color(r.font.color, opt["color"])
                if "bold" in opt: r.font.bold = opt["bold"]
        title_fmt = title_fmt if title_fmt is not None else TITLE_FMT.get(layout, {})
        if title is not None and title_fmt:
            for p in sl.shapes.title.text_frame.paragraphs:
                for r in p.runs:
                    if "pt" in title_fmt and r.font.size is None: r.font.size = Pt(title_fmt["pt"])
                    if "bold" in title_fmt: r.font.bold = title_fmt["bold"]
        if lead is not None:
            body = next((ph for ph in sl.placeholders if ph.placeholder_format.idx == 1), None)
            if body is not None:
                body.text_frame.text = lead
        # 空のプレースホルダー（リード文や表紙の宛名を使わない等）は消す。残すと「テキストを入力」が出る
        for ph in list(sl.placeholders):
            if ph.placeholder_format.type in (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE):
                continue
            if not ph.has_text_frame or not ph.text_frame.text.strip():
                ph._element.getparent().remove(ph._element)
        # add_slide はページ番号のプレースホルダーを作らないので、レイアウトから写す
        if slide_number:
            for lph in lay.placeholders:
                if "SLIDE_NUMBER" in str(lph.placeholder_format.type):
                    sl.shapes._spTree.append(copy.deepcopy(lph._element))
        if notes:
            sl.notes_slide.notes_text_frame.text = notes
        return Slide(sl)

    def sections(self, sections):
        """PowerPoint のセクションを付け直す。テンプレートの見本ページ用のセクション（自己・会社紹介 など）は消す。
        sections: [(セクション名, 開始ページ番号 1始まり), ...]。最初のセクションは 1 から始める。"""
        p14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
        uri = "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"
        pres = self.prs.part._element
        ext_lst = pres.find(qn("p:extLst"))
        if ext_lst is None:
            ext_lst = etree.SubElement(pres, qn("p:extLst"))
        for ext in ext_lst.findall(qn("p:ext")):
            if ext.get("uri") == uri:
                ext_lst.remove(ext)
        ext = etree.Element(qn("p:ext"), uri=uri)
        ext_lst.insert(0, ext)
        lst = etree.SubElement(ext, f"{{{p14}}}sectionLst", nsmap={"p14": p14})
        ids = [s.get("id") for s in self.prs.slides._sldIdLst]
        starts = [n for _, n in sections] + [len(ids) + 1]
        for (name, start), end in zip(sections, starts[1:]):
            sec = etree.SubElement(lst, f"{{{p14}}}section", name=name, id="{%s}" % str(uuid.uuid4()).upper())
            sl = etree.SubElement(sec, f"{{{p14}}}sldIdLst")
            for sid in ids[start - 1:end - 1]:
                etree.SubElement(sl, f"{{{p14}}}sldId", id=sid)

    def first_slide_number(self, n):
        """ページ番号の開始値。標準テンプレートは 1 始まり（表紙が1）。HTML の番号に合わせたいときに使う。"""
        self.prs.part._element.set("firstSlideNum", str(n))

    def save(self, path, author=""):
        scrub(self.prs, author)
        self.prs.save(path)
        return path


# 保存の前に消す部品（関係の種類の末尾で見る）。テンプレートから引き継いだ変更履歴や作業者の ID など
_SCRUB_RELS = ("/changesInfo", "/revisionInfo", "/commentAuthors", "/authors", "/printerSettings")
_SCRUB_PKG_RELS = ("/thumbnail", "/custom-properties")


def scrub(prs, author=""):
    """作成者、更新者、会社名などの文書の情報を空にし、変更履歴、作業者の一覧、サムネイルを外す（2026-11-15）。
    テンプレートに残っていた人や会社の情報が、書き出したファイルに引き継がれないようにする。
    author を渡すと、作成者と最終更新者にその名前を入れる。点検は scripts/pptx/check_clean.py。"""
    import datetime
    cp = prs.core_properties
    for k in ("title", "subject", "keywords", "comments", "category", "content_status", "identifier", "language", "version"):
        setattr(cp, k, "")
    cp.author = cp.last_modified_by = author
    cp.revision = 1
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None, microsecond=0)
    cp.created = cp.modified = now
    for rId, rel in list(prs.part.rels.items()):
        if rel.reltype.endswith(_SCRUB_RELS):
            prs.part.drop_rel(rId)
    pkg = prs.part.package
    for rId, rel in list(pkg._rels.items()):
        if rel.reltype.endswith(_SCRUB_PKG_RELS):
            pkg._rels.pop(rId)
    for part in pkg.iter_parts():
        if str(part.partname) == "/docProps/app.xml":
            xml = part.blob.decode("utf-8")
            xml = re.sub(r"<(Company|Manager|HyperlinkBase)>[^<]*</\1>", r"<\1></\1>", xml)
            part._blob = xml.encode("utf-8")
