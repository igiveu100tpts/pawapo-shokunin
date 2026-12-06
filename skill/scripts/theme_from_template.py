"""会社のスライドテンプレート（.pptx か .potx）から、テーマのたたき台を作る（2026-11-17）。

    python3 theme_from_template.py <テンプレート> --list                 # レイアウトの一覧だけを出す
    python3 theme_from_template.py <テンプレート> <テーマのフォルダ>     # たたき台を作る
        [--slide 名] [--cover 名] [--divider 名] [--blank 名]            # レイアウトを名指しする（なければ推し量る）
        [--force]                                                         # フォルダにファイルがあっても上書きする
        [--template-only]                                                 # template.pptx だけを作り直す（tokens.css などは触らない）

作るもの（手順は docs/手引き_会社のテーマの取り込み.md）:
- template.pptx: テンプレートの写し。見本のスライド、作成者や会社名などの文書の情報、変更履歴、コメント、サムネイル、
  プリンタの設定、タグ、ユーザー定義の XML を外す。.potx は .pptx として保存する。最後に pptx/check_clean.py で点検する
- pptx.json: HTML のページの型とレイアウトの対応、PPTX の書体
- tokens.css: テーマ「コンサル・ミニマル・ブルー」の tokens.css を元に、位置（タイトル、リード文、ページ番号、表紙、章扉）、色（テーマ色）、
  書体を、テンプレートから読んだ値に置き換えたもの。読めない値（罫線、ロゴの枠、文字の大きさなど）はコンサル・ミニマル・ブルーのまま
- README.md: レイアウトの対応、色、書体、テンプレートが自分で描くもの（ロゴ、帯など）、点検の残り

位置は 1px = 9525 EMU で px に直す。ページの大きさはテンプレートのまま（16:9、4:3、A4 など）。値はたたき台なので、部品見本と作例で見て直す。
"""
import argparse
import base64
import html
import colorsys
import datetime
import io
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import use_venv  # noqa: E402
use_venv.ensure()
from lxml import etree  # noqa: E402
from pptx import Presentation
from pptx.enum.dml import MSO_COLOR_TYPE, MSO_FILL
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER
from pptx.oxml.ns import qn

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "pptx"))
from check_clean import check as check_clean  # noqa: E402

BASE = HERE.parent / "themes" / "コンサル・ミニマル・ブルー" / "tokens.css"   # たたき台の元
W, H = 1280, 720  # main でテンプレートの大きさに置き換える
PX = 9525
LEAD_MAX = .22  # idx 1 の枠の高さがページのこの割合以下ならリード文、超えたら本文の枠として読む

# 外す部品（pptx/check_clean.py が見るもの）。関係の種類の末尾で見る。drop_rel は XML から指されている関係を外さないので、
# マスタやレイアウトに置かれた埋め込み（think-cell の部品など）は残る。残ったものは最後の点検で出る
DROP_RELS = ("/changesInfo", "/revisionInfo", "/commentAuthors", "/authors", "/printerSettings", "/tags", "/customXml",
             "/customXmlData", "/oleObject", "/package")
DROP_PKG_RELS = ("/thumbnail", "/custom-properties")
SECTION_EXT = "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"

# 配ってよい（ライセンスで再配布を認める）書体。ここにない書体は「配れない」として扱う
FREE_FONTS = ("BIZ UDPGothic", "BIZ UDGothic", "BIZ UDPゴシック", "BIZ UDゴシック", "Noto Sans JP", "Noto Sans CJK JP",
              "Source Han Sans", "源ノ角ゴシック", "M PLUS 1p", "M PLUS 2", "IBM Plex Sans JP", "Zen Kaku Gothic New",
              "Murecho", "Sawarabi Gothic", "さわらびゴシック")
# 和名と英名（CSS には両方を書く。Chrome は端末によって片方でしか引けないことがある）
ALIASES = {"メイリオ": "Meiryo", "Meiryo": "メイリオ", "游ゴシック": "Yu Gothic", "Yu Gothic": "游ゴシック",
           "游ゴシック Medium": "Yu Gothic Medium", "Yu Gothic Medium": "游ゴシック Medium",
           "ＭＳ Ｐゴシック": "MS PGothic", "MS PGothic": "ＭＳ Ｐゴシック", "ＭＳ ゴシック": "MS Gothic", "MS Gothic": "ＭＳ ゴシック",
           "BIZ UDPゴシック": "BIZ UDPGothic", "BIZ UDPGothic": "BIZ UDPゴシック"}


# ---- 読む ----

def open_template(path):
    """.potx は中身の種類を .pptx に書き換えてから開く（python-pptx は .potx をそのまま開けない）。"""
    data = Path(path).read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        ct = z.read("[Content_Types].xml")
        if b"presentationml.template.main+xml" in ct:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as o:
                for n in z.namelist():
                    d = z.read(n)
                    if n == "[Content_Types].xml":
                        d = d.replace(b"presentationml.template.main+xml", b"presentationml.presentation.main+xml")
                    o.writestr(n, d)
            data = buf.getvalue()
    return Presentation(io.BytesIO(data))


def box(sh, k):
    """図形の位置を px（x, y, 幅, 高さ）で返す。位置を持たない（マスタから引き継ぐ）ものは None。"""
    if sh.left is None or sh.width is None:
        return None
    return tuple(round(v / k) for v in (sh.left, sh.top, sh.width, sh.height))


def ph_kind(ph):
    t = ph.placeholder_format.type
    return t.name if t is not None else "?"


def text_fmt(els):
    """文字の大きさ（pt）、横の揃え、縦の揃え。els を順に見て、最初に書いてあるものを取る（レイアウト、マスタ、マスタの文字の書式の順）。"""
    out = {}
    for el in els:
        if el is None:
            continue
        lvl = el.find(".//" + qn("a:lvl1pPr"))
        rpr = lvl.find(qn("a:defRPr")) if lvl is not None else None
        if "pt" not in out and rpr is not None and rpr.get("sz"):
            out["pt"] = int(rpr.get("sz")) / 100
        if "algn" not in out and lvl is not None and lvl.get("algn"):
            out["algn"] = lvl.get("algn")
        bp = el.find(".//" + qn("a:bodyPr"))
        if "anchor" not in out and bp is not None and bp.get("anchor"):
            out["anchor"] = bp.get("anchor")
    return out


def placeholders(layout, k):
    """レイアウトのプレースホルダー。位置と文字の書式がなければマスタの同じ種類のものから取る。"""
    sm = layout.slide_master
    master = {ph_kind(m): m for m in sm.placeholders}
    styles = sm._element.find(qn("p:txStyles"))
    out = []
    for ph in layout.placeholders:
        kind = ph_kind(ph)
        m = master.get(kind) or master.get({"CENTER_TITLE": "TITLE", "SUBTITLE": "BODY", "OBJECT": "BODY"}.get(kind, ""))
        b = box(ph, k)
        if b is None and m is not None:
            b = box(m, k)
        style = None
        if styles is not None:
            style = styles.find(qn("p:titleStyle" if kind in ("TITLE", "CENTER_TITLE") else "p:bodyStyle"))
        fmt = text_fmt([ph._element, m._element if m is not None else None, style])
        out.append({"idx": ph.placeholder_format.idx, "kind": kind, "box": b, **fmt})
    return out


def drawn(shapes, k):
    """プレースホルダーでない図形（ロゴ、帯、社名、決まった文言など）。"""
    out = []
    for sh in shapes:
        if sh.is_placeholder:
            continue
        text = sh.text_frame.text.strip().replace("\n", " ")[:30] if sh.has_text_frame else ""
        out.append({"type": sh.shape_type.name if sh.shape_type else "?", "name": sh.name, "box": box(sh, k), "text": text})
    return out


def theme_xml(prs):
    part = prs.slide_master.part.part_related_by(
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme")
    return etree.fromstring(part.blob)


def theme_colors(root):
    out = {}
    for el in root.find(".//" + qn("a:clrScheme")):
        c = el.find(qn("a:srgbClr"))
        if c is not None:
            out[etree.QName(el).localname] = c.get("val").upper()
        else:
            c = el.find(qn("a:sysClr"))
            out[etree.QName(el).localname] = (c.get("lastClr") or "000000").upper() if c is not None else None
    return out


def theme_fonts(root):
    """{"major": {"latin": .., "ea": ..}, "minor": {...}}"""
    out = {}
    for key in ("majorFont", "minorFont"):
        el = root.find(".//" + qn(f"a:{key}"))
        out[key[:5]] = {t: (el.find(qn(f"a:{t}")).get("typeface") if el is not None and el.find(qn(f"a:{t}")) is not None else "")
                        for t in ("latin", "ea")}
    return out


# ---- マスタの図形を、画面と PDF 用の絵にする ----

SCHEME = {"ACCENT_1": "accent1", "ACCENT_2": "accent2", "ACCENT_3": "accent3", "ACCENT_4": "accent4", "ACCENT_5": "accent5", "ACCENT_6": "accent6",
          "TEXT_1": "dk1", "DARK_1": "dk1", "BACKGROUND_1": "lt1", "LIGHT_1": "lt1", "TEXT_2": "dk2", "DARK_2": "dk2", "BACKGROUND_2": "lt2", "LIGHT_2": "lt2"}


def color_of(c, colors):
    try:
        if c.type == MSO_COLOR_TYPE.RGB:
            return f"#{c.rgb}"
        if c.type == MSO_COLOR_TYPE.SCHEME:
            v = colors.get(SCHEME.get(c.theme_color.name, ""))
            return f"#{v}" if v else None
    except (AttributeError, TypeError, ValueError):
        pass
    return None


def art_items(shapes, colors, tf, out, skipped):
    """プレースホルダーでない図形を SVG の要素にする。tf は (x, y, 横の倍率, 縦の倍率)。描けない形は skipped に名前を残す。"""
    ox, oy, sx, sy = tf
    for sh in shapes:
        if sh.is_placeholder:
            continue
        if sh.left is None:
            skipped.append(sh.name)
            continue
        x, y, w, h = ox + sh.left * sx / PX, oy + sh.top * sy / PX, sh.width * sx / PX, sh.height * sy / PX
        rot = f' transform="rotate({sh.rotation:g} {x + w / 2:.1f} {y + h / 2:.1f})"' if getattr(sh, "rotation", 0) else ""
        kind = sh.shape_type
        if kind == MSO_SHAPE_TYPE.GROUP:
            xf = sh._element.grpSpPr.find(qn("a:xfrm"))
            off, ext = xf.find(qn("a:chOff")), xf.find(qn("a:chExt"))
            csx, csy = sh.width / max(int(ext.get("cx")), 1), sh.height / max(int(ext.get("cy")), 1)
            art_items(sh.shapes, colors, (x - int(off.get("x")) * csx * sx / PX, y - int(off.get("y")) * csy * sy / PX, csx * sx, csy * sy), out, skipped)
        elif kind == MSO_SHAPE_TYPE.PICTURE:
            if sh.image.content_type not in ("image/png", "image/jpeg", "image/gif", "image/svg+xml"):
                skipped.append(sh.name)
                continue
            data = base64.b64encode(sh.image.blob).decode()
            out.append(f'<image x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" preserveAspectRatio="none" href="data:{sh.image.content_type};base64,{data}"{rot}/>')
        elif kind == MSO_SHAPE_TYPE.LINE or sh.element.tag == qn("p:cxnSp"):
            c = color_of(sh.line.color, colors) if sh.line.fill.type == MSO_FILL.SOLID else None
            if not c:
                skipped.append(sh.name)
                continue
            lw = sh.line.width / PX if sh.line.width else 1
            x2, y2 = sh.end_x * sx / PX + ox, sh.end_y * sy / PX + oy
            x1, y1 = sh.begin_x * sx / PX + ox, sh.begin_y * sy / PX + oy
            out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{c}" stroke-width="{lw:.2f}"/>')
        else:
            geom = sh.element.spPr.find(qn("a:prstGeom"))
            prst = geom.get("prst") if geom is not None else ""
            try:
                fill = color_of(sh.fill.fore_color, colors) if sh.fill.type == MSO_FILL.SOLID else None
                stroke = color_of(sh.line.color, colors) if sh.line.fill.type == MSO_FILL.SOLID else None
            except (AttributeError, TypeError, ValueError):
                fill, stroke = None, None
            paint = f'fill="{fill or "none"}"' + (f' stroke="{stroke}" stroke-width="{(sh.line.width or PX) / PX:.2f}"' if stroke else "")
            if fill or stroke:
                if prst == "ellipse":
                    out.append(f'<ellipse cx="{x + w / 2:.1f}" cy="{y + h / 2:.1f}" rx="{w / 2:.1f}" ry="{h / 2:.1f}" {paint}{rot}/>')
                elif prst in ("rect", "roundRect", ""):
                    rx = f' rx="{min(w, h) * .167:.1f}"' if prst == "roundRect" else ""
                    out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}"{rx} {paint}{rot}/>')
                else:
                    skipped.append(sh.name)
            text = sh.text_frame.text.strip() if sh.has_text_frame else ""
            if text:
                run = next((r for p in sh.text_frame.paragraphs for r in p.runs), None)
                size = run.font.size.pt / .75 if run is not None and run.font.size else 16
                tc = (color_of(run.font.color, colors) if run is not None and run.font.color and run.font.color.type else None) or f"#{colors.get('dk1') or '1A1A1A'}"
                out.append(f'<text x="{x + w / 2:.1f}" y="{y + h / 2:.1f}" text-anchor="middle" dominant-baseline="central" font-size="{size:.1f}" fill="{tc}" font-family="sans-serif">{html.escape(text)}</text>')


def write_art(prs, layout, colors, out_dir, name):
    """マスタとレイアウトに描いてある図形（帯、ロゴ、社名など）を SVG にする。PPTX にはテンプレートの実物が載るので、この絵は画面と PDF だけに使う。"""
    items, skipped = [], []
    if layout._element.get("showMasterSp") != "0":
        art_items(prs.slide_master.shapes, colors, (0, 0, 1, 1), items, skipped)
    art_items(layout.shapes, colors, (0, 0, 1, 1), items, skipped)
    if not items:
        return None, skipped
    f = out_dir / f"art_{name}.svg"
    f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">' + "".join(items) + "</svg>", encoding="utf-8")
    return f.name, skipped


# ---- 選ぶ ----

def find_ph(phs, *kinds, idx=None):
    for p in phs:
        if (idx is None or p["idx"] == idx) and (not kinds or p["kind"] in kinds) and p["box"]:
            return p
    return None


def content_box(info):
    """タイトルの下の、本文のプレースホルダーの枠（リード文より高さのあるもの）。一番広いものを返す。"""
    boxes = [p["box"] for l in info if find_ph(l["phs"], "TITLE") and not re.search(r"section|セクション|vertical|縦", l["name"], re.I)
             for p in l["phs"] if p["kind"] in ("BODY", "OBJECT") and p["box"] and p["box"][2] >= W * .6 and p["box"][3] > H * LEAD_MAX]
    return max(boxes, key=lambda b: b[2] * b[3]) if boxes else None


def guess(info):
    """レイアウトの対応を推し量る。info はレイアウトごとの {"name", "phs"}。"""
    def by_name(*words):
        for l in info:
            if any(w.lower() in l["name"].lower() for w in words):
                return l["name"]
        return None

    def has_lead(l):
        """タイトルと、幅の広い idx 1 の枠（リード文が入る）だけを持つ（日付、フッター、ページ番号はあってよい）。"""
        lead = find_ph(l["phs"], idx=1)
        rest = [p for p in l["phs"] if p["idx"] not in (0, 1) and p["kind"] not in ("DATE", "FOOTER", "SLIDE_NUMBER")]
        return find_ph(l["phs"], "TITLE") and lead and lead["box"][2] >= W * .6 and lead["box"][3] <= H * LEAD_MAX and not rest

    def title_only(l):
        return find_ph(l["phs"], "TITLE") and not [p for p in l["phs"] if p["kind"] not in ("TITLE", "DATE", "FOOTER", "SLIDE_NUMBER")]

    # 本文: タイトルとリード文の枠があるもののうち、リード文の枠がいちばん低いもの
    cands = [l for l in info if has_lead(l)]
    cands = [l for l in cands if not re.search(r"section|セクション|ディバイダー|divider|章扉|中扉|vertical|縦", l["name"], re.I)]
    slide = min(cands, key=lambda l: find_ph(l["phs"], idx=1)["box"][3])["name"] if cands else None
    if not slide:  # リード文の枠がないテンプレート: タイトルだけのレイアウトに、本文を図形で置く
        slide = next((l["name"] for l in info if title_only(l) and not re.search(r"section|セクション|vertical|縦", l["name"], re.I)), None)
    cover = next((l["name"] for l in info if find_ph(l["phs"], "CENTER_TITLE")), None) or by_name("title slide", "タイトル スライド", "表紙", "cover")
    divider = by_name("section", "セクション", "ディバイダー", "divider", "章扉", "中扉")
    blank = by_name("blank", "白紙", "default") or next((l["name"] for l in info if not find_ph(l["phs"], "TITLE", "CENTER_TITLE")), None)
    return {"slide": slide, "cover": cover, "divider": divider, "blank": blank or slide}


# ---- 色 ----

def mix(hexc, t, to="FFFFFF"):
    """hexc を to の色へ t（0〜1）だけ寄せる。"""
    a = [int(hexc[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(to[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(a, b))


def rgb(hexc):
    return ",".join(str(int(hexc[i:i + 2], 16)) for i in (0, 2, 4))


def reddish(hexc):
    r, g, b = (int(hexc[i:i + 2], 16) / 255 for i in (0, 2, 4))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return (h < 0.04 or h > 0.95) and s > 0.5 and 0.25 < l < 0.6


# ---- 書く ----

def css_font(name):
    names = [name] + ([ALIASES[name]] if name in ALIASES else [])
    return ",".join(f'"{n}"' for n in names)


def set_var(css, name, value):
    """tokens.css の変数の値を置き換える（末尾のコメントは残す）。"""
    new, n = re.subn(rf"({re.escape(name)}\s*:\s*)[^;]+;", lambda m: f"{m.group(1)}{value};", css, count=1)
    if not n:  # コンサル・ミニマル・ブルーに無い変数は、:root の末尾に足す
        i = css.index("}")
        return css[:i] + f"  {name}:{value};\n" + css[i:]
    return new


def make_tokens(theme, layouts, phs, colors, font, src_name, content=None):
    css = BASE.read_text(encoding="utf-8")
    # 頭の説明と、コンサル・ミニマル・ブルーの書体の @font-face は書き換える
    css = css[css.index(":root{"):]
    sl, cv, dv = phs["slide"], phs["cover"], phs["divider"]
    v = {"--w": f"{W}px", "--h": f"{H}px"}
    if (W, H) != (1280, 720):  # テンプレートから読めない位置の予備は、コンサル・ミニマル・ブルーの値をページの大きさに合わせて伸縮する
        for name, axis in [(n, "x") for n in ("--frame-x", "--frame-w", "--title-w", "--rule-len", "--pg-x", "--cover-title-x",
                                              "--cover-title-w", "--divider-x")] + \
                          [(n, "y") for n in ("--title-y", "--title-h", "--rule-y", "--lead-y", "--lead-h", "--body-y", "--body-b", "--pg-y",
                                              "--cover-title-y", "--cover-title-h", "--divider-y", "--divider-h")]:
            m = re.search(rf"{re.escape(name)}\s*:\s*([\d.]+)px", css)
            if m:
                v[name] = f"{round(float(m.group(1)) * (W / 1280 if axis == 'x' else H / 720))}px"
    t = find_ph(sl, "TITLE")
    lead = find_ph(sl, idx=1)
    if lead and lead["box"][3] > H * LEAD_MAX:
        lead = None
    pg = find_ph(sl, "SLIDE_NUMBER")
    if t:
        x, y, w, h = t["box"]
        v.update({"--title-y": f"{y}px", "--title-h": f"{h}px", "--title-w": f"{w}px", "--rule-y": f"{y + h + 1}px", "--rule-len": f"{w}px"})
        v["--frame-x"] = f"{x}px"
    if lead:
        x, y, w, h = lead["box"]
        v.update({"--frame-x": f"{x}px", "--frame-w": f"{w}px", "--lead-y": f"{y}px", "--lead-h": f"{h}px", "--body-y": f"{y + h + 5}px"})
    elif t:  # リード文の枠がないテーマ: --lead-h を 0 にし、本文はタイトルの下の枠から使う
        tx, ty, tw_, th_ = t["box"]
        x, y, w, h = content or (tx, ty + th_ + 12, tw_, H - (ty + th_ + 12) - 30)
        v.update({"--frame-x": f"{x}px", "--frame-w": f"{w}px", "--lead-y": f"{y}px", "--lead-h": "0px", "--body-y": f"{y}px", "--body-b": f"{min(y + h, H - 16)}px"})
    ALGN, ANCHOR = {"l": "left", "ctr": "center", "r": "right"}, {"t": "flex-start", "ctr": "center", "b": "flex-end"}
    if t and t.get("algn") in ALGN:
        v["--title-align"] = ALGN[t["algn"]]
        v["--title-justify"] = {"l": "flex-start", "ctr": "center", "r": "flex-end"}[t["algn"]]
    if t and t.get("anchor") in ANCHOR:
        v["--title-anchor"] = ANCHOR[t["anchor"]]
    if lead and lead.get("algn") in ALGN:
        v["--lead-align"] = ALGN[lead["algn"]]
    cv_t = find_ph(cv, "CENTER_TITLE", "TITLE") if cv else None
    if cv_t and cv_t.get("algn") in ALGN:
        v["--cover-align"] = ALGN[cv_t["algn"]]
    for p_, var in ((t, "--fs-title"), (lead, "--fs-lead")):
        if p_ and p_.get("pt"):
            v[var] = f"{p_['pt']:g}pt"
    if pg:
        x, y, w, h = pg["box"]
        v.update({"--pg-x": f"{x + w - 79}px", "--pg-y": f"{y}px"})
        v["--body-b"] = f"{min(int(v.get('--body-b', str(H - 30)).replace('px', '')), H - 30, y - 9)}px"
    c = find_ph(cv, "CENTER_TITLE", "TITLE") if cv else None
    if c:
        x, y, w, h = c["box"]
        v.update({"--cover-title-x": f"{x}px", "--cover-title-y": f"{y}px", "--cover-title-w": f"{w}px", "--cover-title-h": f"{h}px"})
        if c.get("pt"):
            v["--fs-cover"] = f"{c['pt']:g}pt"
    cs = find_ph(cv, idx=1) if cv else None
    if cs and cs.get("pt"):
        v["--fs-cover-sub"] = f"{cs['pt']:g}pt"
    d = find_ph(dv, "TITLE") if dv else None
    if d:
        x, y, w, h = d["box"]
        v.update({"--divider-x": f"{x}px", "--divider-y": f"{y}px", "--divider-h": f"{h}px"})
        if d.get("pt"):
            v["--fs-divider"] = f"{d['pt']:g}pt"
    a1, a2 = colors.get("accent1") or "2858C8", colors.get("accent2") or "3D6FD9"
    red = next((colors[f"accent{i}"] for i in range(1, 7) if colors.get(f"accent{i}") and reddish(colors[f"accent{i}"])), None)
    v.update({
        "--accent": f"#{a1}", "--accent-2": f"#{a2}", "--accent-soft": mix(a1, .92), "--accent-line": mix(a1, .7),
        "--accent-ink": mix(a1, .35, "000000"), "--accent-faint": mix(a1, .96), "--accent-tint": f"rgba({rgb(a1)},.10)",
        "--zone-bg": mix(a1, .94), "--sh-accent-strong": f"0 5px 14px rgba({rgb(a1)},.25)",
        "--sh-accent": f"0 4px 14px rgba({rgb(a1)},.14)", "--text": f"#{colors.get('dk1') or '1A1A1A'}",
        "--cover-bar-color": "var(--accent)", "--divider-bg": "var(--accent)",
    })
    if red:
        v.update({"--alert": f"#{red}", "--alert-soft": mix(red, .95), "--alert-line": mix(red, .75)})
    v["--font-body"] = f'{css_font(font)},"Hiragino Sans","Meiryo UI","Noto Sans JP",sans-serif'
    for k_, val in v.items():
        css = set_var(css, k_, val)
    # コンサル・ミニマル・ブルーの色や形を指す説明を、たたき台に合うように書き換える
    for old, new in (("（明るい青）。章扉の地、表紙の帯", ""), ("（青）", ""), ("色（青系）", "色（テンプレートのテーマ色）"),
                     ("ロゴの枠がないので、タイトルと罫線は全幅", "テンプレートの本文のレイアウトから読んだ。罫線の色と太さはコンサル・ミニマル・ブルーのまま"),
                     ("白地、上端に青の帯、タイトルは左寄せ。帯と章扉の地は --accent-2 を参照する（強調色を替えると一緒に替わる）",
                      "タイトルの位置はテンプレートから読んだ。地、帯はコンサル・ミニマル・ブルーのまま（テンプレートに合わせて直す）"),
                     ("青の地に白い文字", "強調の地に白い文字"), ("ロゴの枠はなし", "ロゴの枠（テンプレートのロゴの位置に合わせて直す）"),
                     ("CONFIDENTIAL と縦線はなし", "テンプレートに合わせて直す")):
        css = css.replace(old, new)
    head = (f"/* デザインテーマ「{theme}」。会社のスライドテンプレート（{src_name}）から scripts/theme_from_template.py で作ったたたき台"
            f"（{datetime.date.today()}）。\n   位置はテンプレートの「{layouts['slide']}」「{layouts['cover']}」「{layouts['divider']}」から、色はテーマ色から、"
            "書体はテーマの書体から読んだ。\n   ほかの値（罫線、ロゴの枠、文字の大きさ、角丸など）はテーマ「コンサル・ミニマル・ブルー」のまま。"
            "部品見本と作例で見て直す（docs/手引き_会社のテーマの取り込み.md）。 */\n")
    return head + css


def clean_template(prs, out):
    """見本のスライドと、人や会社に結びつく情報を外して保存する。"""
    lst = prs.slides._sldIdLst
    for sid in list(lst):
        prs.part.drop_rel(sid.rId)
        lst.remove(sid)
    ext_lst = prs.part._element.find(qn("p:extLst"))
    if ext_lst is not None:
        for ext in ext_lst.findall(qn("p:ext")):
            if ext.get("uri") == SECTION_EXT:
                ext_lst.remove(ext)
    cp = prs.core_properties
    for k in ("title", "subject", "keywords", "comments", "category", "content_status", "identifier", "language", "version",
              "author", "last_modified_by"):
        setattr(cp, k, "")
    cp.revision = 1
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None, microsecond=0)
    cp.created = cp.modified = now
    pkg = prs.part.package
    for part in pkg.iter_parts():
        for rId, rel in list(part.rels.items()):
            if rel.reltype.endswith(DROP_RELS):
                part.drop_rel(rId) if hasattr(part, "drop_rel") else part.rels.pop(rId)
    for rId, rel in list(pkg._rels.items()):
        if rel.reltype.endswith(DROP_PKG_RELS):
            pkg._rels.pop(rId)
    for part in pkg.iter_parts():
        if str(part.partname) == "/docProps/app.xml":
            xml = part.blob.decode("utf-8")
            xml = re.sub(r"<(Company|Manager|HyperlinkBase)>[^<]*</\1>", r"<\1></\1>", xml)
            part._blob = xml.encode("utf-8")
    prs.save(out)


def fmt_box(b):
    return ", ".join(map(str, b)) if b else "マスタのまま"


ALGN = {"l": "左寄せ", "ctr": "中央", "r": "右寄せ", "just": "両端", "dist": "均等"}
ANCHOR = {"t": "上寄せ", "ctr": "上下中央", "b": "下寄せ"}


def fmt_text(p):
    parts = [f"{p['pt']:g}pt"] if p.get("pt") else []
    parts += [ALGN.get(p.get("algn"), "")] + [ANCHOR.get(p.get("anchor"), "")]
    parts = [x for x in parts if x]
    return "。" + "、".join(parts) if parts else ""


def mismatches(phs):
    """HTML の形（タイトルは左寄せで下寄せ、リード文は左寄せ）と、テンプレートの書式が違うところ。"""
    out = []
    t, lead = find_ph(phs["slide"], "TITLE"), find_ph(phs["slide"], idx=1)
    if t and t.get("algn") not in (None, "l"):
        out.append(f"本文のタイトルが{ALGN.get(t['algn'], t['algn'])}（HTML は左寄せ）")
    if t and t.get("anchor") not in (None, "b"):
        out.append(f"本文のタイトルが{ANCHOR.get(t['anchor'], t['anchor'])}（HTML は下寄せ）")
    if lead and lead.get("algn") not in (None, "l"):
        out.append(f"リード文が{ALGN.get(lead['algn'], lead['algn'])}（HTML は左寄せ）")
    return out


def make_readme(theme, src_name, layouts, info, phs, drawn_master, drawn_layouts, colors, fonts, font, free):
    today = datetime.date.today()
    L = [f"---\n版: v0\n作成者: （書く）\n作成日: {today}\n---", f"# デザインテーマ: {theme}", "",
         f"会社のスライドテンプレート（{src_name}）から `scripts/theme_from_template.py` で作ったたたき台。"
         "手順は `docs/手引き_会社のテーマの取り込み.md`。値を直したら、この README も直す。", "",
         "## レイアウトの対応（pptx.json）", "", "| HTML | レイアウト | プレースホルダー（px: x, y, 幅, 高さ） |", "| --- | --- | --- |"]
    for kind, html in (("slide", "`section.slide`"), ("cover", "`section.slide.cover`"), ("divider", "`section.slide.divider`"), ("blank", "タイトルのないページ")):
        p = "、".join(f"{x['kind']}#{x['idx']}（{fmt_box(x['box'])}{fmt_text(x)}）" for x in phs[kind]) if phs[kind] else "なし"
        L.append(f"| {html} | {layouts[kind] or '（見つからない）'} | {p} |")
    L += ["", "使っていないレイアウト: " + "、".join(l["name"] for l in info if l["name"] not in layouts.values()), "",
          "## テンプレートが自分で描くもの", "",
          "プレースホルダーでない図形。PPTX には出るが、HTML の画面には出ない。ロゴや社名の位置に本文がかぶらないよう、"
          "`--title-w` や `--logo-*` で場所を空ける。社名や「社外秘」などの文言はテンプレートのものなので、そのままでよいかを確かめる。", "",
          "| 場所 | 種類 | 位置（px） | 文字 |", "| --- | --- | --- | --- |"]
    for where, items in [("マスタ", drawn_master)] + [(n, d) for n, d in drawn_layouts.items()]:
        for d in items:
            L.append(f"| {where} | {d['type']} | {fmt_box(d['box'])} | {d['text']} |")
    L += ["", "## 色（template.pptx のテーマ色）", "", "| 名前 | 色 | `tokens.css` |", "| --- | --- | --- |"]
    used = {"accent1": "`--accent`", "accent2": "`--accent-2`（表紙の帯、章扉の地は `--accent`）"}
    for k in ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6"):
        mark = used.get(k, "`--text`" if k == "dk1" else "")
        if k.startswith("accent") and colors.get(k) and reddish(colors[k]) and k not in used:
            mark = "`--alert`"
        L.append(f"| {k} | {colors.get(k) or ''} | {mark} |")
    L += ["", "強調の薄い面と枠（`--accent-soft` など）は、強調の色から計算した。マーカー（`--marker`）と灰色はコンサル・ミニマル・ブルーのまま。", "",
          "## 書体", "", f"- テーマの書体: 見出し {fonts['major']['ea'] or '-'} / {fonts['major']['latin'] or '-'}、"
          f"本文 {fonts['minor']['ea'] or '-'} / {fonts['minor']['latin'] or '-'}",
          f"- 画面と PPTX の書体: {font}（`tokens.css` の `--font-body`、`pptx.json` の `font`）",
          f"- 配れるか: {'配ってよい書体（ライセンスを確かめてから fonts/ に置いてよい）' if free else '配れない書体として扱う。fonts/ に置くなら git の管理外にし、端末に入っている前提で使う（手引きの「書体」）'}",
          "", "## 点検の残り", ""] + [f"- [ ] テンプレートと HTML の書式の違い: {m}。どちらに合わせるかを決める（手引きの「タイトルとリード文の書式」）" for m in mismatches(phs)] + [
          "- [ ] 本文のレイアウトのリード文の枠（idx 1）が、HTML のリード文の位置と合うか",
          "- [ ] 罫線（`--rule-*`）、ロゴの枠（`--logo-*`）、右下の表示（`--foot-text`、`--pg-lines`）をテンプレートに合わせる",
          "- [ ] 表紙と章扉の地の色、帯（`--cover-bar-*`、`--divider-bg`）をテンプレートに合わせる",
          "- [ ] 文字の大きさのうち、タイトル、リード文、表紙、章扉はテンプレートから読んだ。本文と部品の大きさ（`--fs-body` など）はコンサル・ミニマル・ブルーのまま",
          "- [ ] 部品見本と作例を画面で見て、PPTX に書き出して見比べる",
          "", "## 変更履歴", "", f"- v0（{today}）: {src_name} からたたき台を作った"]
    return "\n".join(L) + "\n"


def main():
    for st in (sys.stdout, sys.stderr):
        st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="会社のスライドテンプレートから、テーマのたたき台を作る")
    ap.add_argument("template")
    ap.add_argument("out", nargs="?", help="テーマのフォルダ（名前がテーマの名前になる）")
    ap.add_argument("--list", action="store_true", help="レイアウトの一覧だけを出す")
    for k in ("slide", "cover", "divider", "blank"):
        ap.add_argument(f"--{k}", help=f"{k} に使うレイアウトの名前")
    ap.add_argument("--force", action="store_true", help="フォルダにファイルがあっても上書きする")
    ap.add_argument("--template-only", action="store_true", help="template.pptx だけを作り直す（PowerPoint で直したテンプレートを入れ直すとき）")
    a = ap.parse_args()

    prs = open_template(a.template)
    sw, sh = prs.slide_width, prs.slide_height
    global W, H
    W, H = round(sw / PX), round(sh / PX)
    k = PX
    info = [{"name": l.name, "phs": placeholders(l, k), "layout": l} for l in prs.slide_layouts]
    guessed = guess(info)
    layouts = {kk: getattr(a, kk) or guessed[kk] for kk in guessed}
    names = [l["name"] for l in info]
    for kk, n in layouts.items():
        if n and n not in names:
            sys.exit(f"レイアウトがない: {n} / 候補: {names}")

    if a.list or not a.out:
        print(f"{a.template}: レイアウト {len(info)} 個、見本のスライド {len(prs.slides)} 枚")
        for l in info:
            tag = [kk for kk, n in layouts.items() if n == l["name"]]
            print(f"- {l['name']}{'  ← ' + '、'.join(tag) if tag else ''}")
            for p in l["phs"]:
                print(f"    {p['kind']}#{p['idx']}: {fmt_box(p['box'])}{fmt_text(p)}")
        return

    missing = [kk for kk in ("slide", "cover", "divider") if not layouts[kk]]
    if missing:
        sys.exit(f"レイアウトを推し量れなかった: {'、'.join(missing)}。--list で一覧を見て、--{missing[0]} などで名指しする")
    out = Path(a.out)
    if a.template_only:
        out.mkdir(parents=True, exist_ok=True)
        n_slides = len(prs.slides)
        clean_template(prs, out / "template.pptx")
        left = check_clean(out / "template.pptx")
        print(f"{out / 'template.pptx'} を作り直した（見本のスライド {n_slides} 枚を外した）。点検: {'きれい' if not left else ''}")
        for x in left:
            print("   -", x)
        return
    files = ["template.pptx", "pptx.json", "tokens.css", "README.md"]
    if out.exists() and not a.force and any((out / f).exists() for f in files):
        sys.exit(f"{out} にもうファイルがある。上書きするなら --force")
    out.mkdir(parents=True, exist_ok=True)

    root = theme_xml(prs)
    colors, fonts = theme_colors(root), theme_fonts(root)
    font = fonts["minor"]["ea"] or fonts["minor"]["latin"] or "BIZ UDPGothic"
    free = any(font.lower() == f.lower() for f in FREE_FONTS)
    by = {l["name"]: l for l in info}
    phs = {kk: by[n]["phs"] if n else [] for kk, n in layouts.items()}
    drawn_master = drawn(prs.slide_master.shapes, k)
    drawn_layouts = {n: drawn(by[n]["layout"].shapes, k) for n in dict.fromkeys(v for v in layouts.values() if v)}

    (out / "tokens.css").write_text(make_tokens(out.name, layouts, phs, colors, font, Path(a.template).name, content_box(info)), encoding="utf-8")
    (out / "pptx.json").write_text(json.dumps({"layouts": layouts, "font": font}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "README.md").write_text(make_readme(out.name, Path(a.template).name, layouts, info, phs, drawn_master, drawn_layouts,
                                               colors, fonts, font, free), encoding="utf-8")
    rules, not_drawn = [], []
    for kk, sel in (("slide", ".slide:not(.cover):not(.divider)"), ("cover", "section.slide.cover"), ("divider", "section.slide.divider")):
        if layouts.get(kk):
            art, sk = write_art(prs, by[layouts[kk]]["layout"], colors, out, kk)
            not_drawn += sk
            if art:
                rules.append(f'{sel}{{background-image:url("{art}");background-size:100% 100%;background-repeat:no-repeat}}')
    if rules:  # 帯やロゴを画面と PDF に出す（PPTX はテンプレートの実物を使う）
        with (out / "tokens.css").open("a", encoding="utf-8") as fh:
            fh.write("\n/* テンプレートのマスタに描いてある図形（画面と PDF 用） */\n" + "\n".join(rules) + "\n")
    n_slides = len(prs.slides)
    clean_template(prs, out / "template.pptx")
    left = check_clean(out / "template.pptx")

    print(f"{out} にたたき台を作った（見本のスライド {n_slides} 枚を外した）")
    for kk, n in layouts.items():
        print(f"  {kk}: {n}{'（名指し）' if getattr(a, kk) else '（推し量った）'}")
    print(f"  マスタの図形: 画面と PDF 用の絵にした（{len(rules)} 種類のレイアウト）" + (f"。描けなかった: {'、'.join(dict.fromkeys(not_drawn))}" if not_drawn else ""))
    print(f"  書体: {font}（{'配ってよい' if free else '配れない書体として扱う'}）")
    print(f"  テンプレートが自分で描く図形: マスタ {len(drawn_master)} 個（README の表）")
    for m in mismatches(phs):
        print(f"  書式の違い: {m}")
    if left:
        print("  注意: template.pptx に残った情報（手で消す。手引きの「付帯情報を消す」）:")
        for x in left:
            print("   -", x)
    else:
        print("  template.pptx の点検（check_clean）: きれい")


if __name__ == "__main__":
    main()
