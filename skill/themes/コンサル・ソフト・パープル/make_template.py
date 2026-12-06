"""テーマ「コンサル・ソフト・パープル」の template.pptx を、部品を1つずつ書いて組み立てる（2026-11-15）。

    python3 make_template.py          # 同じフォルダに template.pptx を作る

- PowerPoint で作ったファイルを元にしない。作成者、変更履歴、作業者の ID、サムネイル、プリンタの設定などが入らないように、
  中身の XML をここで全部書く。入る部品は PARTS の一覧だけ（../../scripts/pptx/check_clean.py で確かめる）
- 色、書体、位置は tokens.css から読む。tokens.css を直したら、これを流し直す
- レイアウトは4つ: 本文、表紙、章扉、白紙（pptx.json の対応表と同じ名前）
- テーマ色の順番は書き出しの決まりに合わせる: accent1 マーカー、accent2 補助色、accent3 強調、accent4 課題
"""
import re
import zipfile
from xml.etree import ElementTree
from pathlib import Path

HERE = Path(__file__).resolve().parent
EMU = 9525  # 1px


def tokens():
    css = (HERE / "tokens.css").read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", css))


T = tokens()


def px(name):
    return int(round(float(T[name].strip().removesuffix("px")) * EMU))


def pt(name):
    """'24pt' を PowerPoint の文字の大きさ（1/100pt）にする。"""
    return int(round(float(T[name].strip().removesuffix("pt")) * 100))


def hexc(name):
    return T[name].strip().lstrip("#").upper()


FONT = "Zen Maru Gothic"
W, H = px("--w"), px("--h")

NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"


def rels(items):
    body = "".join(f'<Relationship Id="rId{i}" Type="{REL}/{t}" Target="{target}"/>' for i, (t, target) in enumerate(items, 1))
    return f'{XML}<Relationships xmlns="{PKG_REL}">{body}</Relationships>'


# ---- 図形 ----

def xfrm(x, y, w, h):
    return f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'


def body_pr(anchor="t", r_ins=0):
    return f'<a:bodyPr wrap="square" lIns="0" tIns="0" rIns="{r_ins}" bIns="0" anchor="{anchor}"><a:normAutofit/></a:bodyPr>'


def ph(sid, name, kind, idx, box, anchor, lvl, text, r_ins=0):
    """プレースホルダー。kind は title / ctrTitle / body / subTitle / sldNum。lvl は1段目の書式（a:lvl1pPr の中身と属性）。"""
    attrs = f' type="{kind}"' + (f' idx="{idx}"' if idx is not None else "")
    para = (f'<a:p><a:fld id="{{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}}" type="slidenum"><a:rPr lang="ja-JP"/><a:t>‹#›</a:t></a:fld></a:p>'
            if kind == "sldNum" else f'<a:p><a:r><a:rPr lang="ja-JP" altLang="en-US"/><a:t>{text}</a:t></a:r></a:p>')
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{name}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
            f'<p:nvPr><p:ph{attrs}/></p:nvPr></p:nvSpPr><p:spPr>{xfrm(*box)}</p:spPr>'
            f'<p:txBody>{body_pr(anchor, r_ins)}<a:lstStyle>{lvl}</a:lstStyle>{para}</p:txBody></p:sp>')


def lvl1(sz, color, bold=False, algn="l"):
    return (f'<a:lvl1pPr marL="0" indent="0" algn="{algn}"><a:buNone/>'
            f'<a:defRPr sz="{sz}" b="{1 if bold else 0}"><a:solidFill>{color}</a:solidFill></a:defRPr></a:lvl1pPr>')


def rect(sid, name, box, color):
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{name}"/><p:cNvSpPr/><p:nvPr userDrawn="1"/></p:nvSpPr>'
            f'<p:spPr>{xfrm(*box)}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:solidFill>{color}</a:solidFill><a:ln><a:noFill/></a:ln></p:spPr>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="ja-JP"/></a:p></p:txBody></p:sp>')


def hline(sid, name, x, y, w, width_emu, color):
    return (f'<p:cxnSp><p:nvCxnSpPr><p:cNvPr id="{sid}" name="{name}"/><p:cNvCxnSpPr/><p:nvPr userDrawn="1"/></p:nvCxnSpPr>'
            f'<p:spPr>{xfrm(x, y, w, 0)}<a:prstGeom prst="line"><a:avLst/></a:prstGeom>'
            f'<a:ln w="{width_emu}"><a:solidFill>{color}</a:solidFill></a:ln></p:spPr></p:cxnSp>')


def poly(sid, name, pts, color):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, y0, w, h = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    path = "".join(f'<a:{"moveTo" if i == 0 else "lnTo"}><a:pt x="{int(x - x0)}" y="{int(y - y0)}"/></a:{"moveTo" if i == 0 else "lnTo"}>' for i, (x, y) in enumerate(pts))
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{name}"/><p:cNvSpPr/><p:nvPr userDrawn="1"/></p:nvSpPr>'
            f'<p:spPr>{xfrm(int(x0), int(y0), int(w), int(h))}<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="0" t="0" r="r" b="b"/>'
            f'<a:pathLst><a:path w="{int(w)}" h="{int(h)}">{path}<a:close/></a:path></a:pathLst></a:custGeom><a:solidFill>{color}</a:solidFill><a:ln><a:noFill/></a:ln></p:spPr>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="ja-JP"/></a:p></p:txBody></p:sp>')


def cover_band(first_id):
    n, g, y0, y1 = 28, 6, 548, 612
    step = (1280 - (n - g)) / 5
    w = step + n - g
    out = []
    for i, c in enumerate(["1E2A3B", "1C3753", "18477A", "1156A0", "0B63C5"]):
        x = i * step
        pts = [(x, y0), (x + w - n, y0), (x + w, (y0 + y1) / 2), (x + w - n, y1), (x, y1)]
        if i:
            pts.append((x + n, (y0 + y1) / 2))
        out.append(poly(first_id + i, f"矢羽{i + 1}", [(a * EMU, b * EMU) for a, b in pts], srgb(c)))
    return out


def pic(sid, name, rid, box):
    return (f'<p:pic><p:nvPicPr><p:cNvPr id="{sid}" name="{name}"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr userDrawn="1"/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            f'<p:spPr>{xfrm(*box)}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')


def srgb(v):
    return f'<a:srgbClr val="{v}"/>'


def scheme(v):
    return f'<a:schemeClr val="{v}"/>'


def sp_tree(shapes):
    return ('<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            + "".join(shapes) + "</p:spTree>")


# ---- 位置（tokens.css の値） ----

FX, FW = px("--frame-x"), px("--frame-w")
TITLE = (FX, px("--title-y"), px("--title-w"), px("--title-h"))
LEAD = (FX, px("--lead-y"), FW, px("--lead-h"))
PG = (px("--pg-x") - 3 * EMU, px("--pg-y"), 81 * EMU, 21 * EMU)  # deck.css の .pg と同じ（左に 3px、幅 81px、右の余白 6px）
PG_RINS = 6 * EMU
RULE_W = int(round(float(T["--rule-w"].removesuffix("px")) * EMU))

CX = px("--cover-title-x")
COVER_TITLE = (CX, 273 * EMU, px("--cover-title-w"), 80 * EMU)
COVER_SUB = (CX, 406 * EMU, px("--cover-title-w"), 72 * EMU)
COVER_RULE_Y = 383 * EMU
DIV_TITLE = (px("--divider-x"), px("--divider-y") - 4 * EMU, W - px("--divider-x") - FX, px("--divider-h"))

TX1, SUB = scheme("tx1"), srgb(hexc("--text-sub"))


def pg_ph(sid, color=None):
    return ph(sid, "スライド番号", "sldNum", 12, PG, "ctr", lvl1(pt("--fs-pg"), color or TX1, algn="r"), "", r_ins=PG_RINS)


# ---- レイアウト ----

def layout(name, shapes, bg=None, show_master=False):
    bg_xml = f'<p:bg><p:bgPr><a:solidFill>{bg}</a:solidFill><a:effectLst/></p:bgPr></p:bg>' if bg else ""
    smsp = "" if show_master else ' showMasterSp="0"'
    return (f'{XML}<p:sldLayout {NS} preserve="1" userDrawn="1"{smsp}><p:cSld name="{name}">{bg_xml}{sp_tree(shapes)}</p:cSld>'
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')


TITLE_LVL = lvl1(pt("--fs-title"), srgb(hexc("--accent")), bold=False)
LAYOUTS = [
    ("本文", layout("本文", [
        ph(2, "タイトル", "title", None, TITLE, "t", TITLE_LVL, "スライドのタイトル"),
        pg_ph(5),
    ])),
    ("表紙", layout("表紙", [
        pic(10, "表紙の図", "rId2", (0, 0, W, H)),
        hline(4, "区切り線", CX, COVER_RULE_Y, 120 * EMU, 3 * EMU, srgb(hexc("--cover-rule-color"))),
        ph(3, "タイトル", "ctrTitle", None, COVER_TITLE, "b", lvl1(pt("--fs-cover"), srgb(hexc("--cover-text")), bold=True), "資料のタイトル"),
        ph(5, "副題", "subTitle", 1, COVER_SUB, "t", lvl1(pt("--fs-body"), SUB).replace("<a:buNone/>", '<a:lnSpc><a:spcPct val="128000"/></a:lnSpc><a:buNone/>'), "日付、提案会社"),
    ])),
    ("章扉", layout("章扉", [
        ph(2, "タイトル", "title", None, DIV_TITLE, "ctr", lvl1(pt("--fs-divider"), srgb(hexc("--divider-text")), bold=True), "章の名前"),
        pic(10, "章扉の図", "rId2", (0, 0, W, H)),
        pg_ph(3, scheme("bg1")),
    ])),
    ("白紙", layout("白紙", [pg_ph(2)])),
]


# ---- マスター ----

def master():
    shapes = [
        ph(2, "タイトル", "title", None, TITLE, "b", "", "マスター タイトルの書式設定"),
        ph(3, "テキスト", "body", 1, (FX, px("--body-y"), FW, px("--body-b") - px("--body-y")), "t", "", "マスター テキストの書式設定"),
        ph(4, "スライド番号", "sldNum", 12, PG, "ctr", lvl1(pt("--fs-pg"), TX1, algn="r"), "", r_ins=PG_RINS),
    ]
    font = '<a:latin typeface="+mj-lt"/><a:ea typeface="+mj-ea"/><a:cs typeface="+mj-cs"/>'
    bfont = '<a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/>'
    body_lvls = ""
    for i, (sz, mar) in enumerate([(pt("--fs-lead"), 0), (pt("--fs-body"), 285750), (pt("--fs-sub"), 571500),
                                   (pt("--fs-note"), 857250), (pt("--fs-note"), 1143000)], 1):
        bu = '<a:buNone/>' if i == 1 else '<a:buFont typeface="Arial"/><a:buChar char="•"/>'
        indent = 0 if i == 1 else -228600
        body_lvls += (f'<a:lvl{i}pPr marL="{mar}" indent="{indent}" algn="l" rtl="0" eaLnBrk="1" latinLnBrk="0" hangingPunct="1">'
                      f'<a:lnSpc><a:spcPct val="110000"/></a:lnSpc><a:spcBef><a:spcPts val="0"/></a:spcBef>{bu}'
                      f'<a:defRPr sz="{sz}" kern="1200"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill>{bfont}</a:defRPr></a:lvl{i}pPr>')
    other = ('<a:defPPr><a:defRPr lang="ja-JP"/></a:defPPr>'
             f'<a:lvl1pPr marL="0" algn="l" eaLnBrk="1" latinLnBrk="0" hangingPunct="1"><a:defRPr sz="1600" kern="1200"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill>{bfont}</a:defRPr></a:lvl1pPr>')
    styles = (f'<p:txStyles><p:titleStyle><a:lvl1pPr algn="l" rtl="0" eaLnBrk="1" latinLnBrk="0" hangingPunct="1">'
              f'<a:lnSpc><a:spcPct val="100000"/></a:lnSpc><a:spcBef><a:spcPct val="0"/></a:spcBef><a:buNone/>'
              f'<a:defRPr sz="{pt("--fs-title")}" b="1" kern="1200"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill>{font}</a:defRPr></a:lvl1pPr></p:titleStyle>'
              f'<p:bodyStyle>{body_lvls}</p:bodyStyle><p:otherStyle>{other}</p:otherStyle></p:txStyles>')
    ids = "".join(f'<p:sldLayoutId id="{2147483649 + i}" r:id="rId{i + 1}"/>' for i in range(len(LAYOUTS)))
    return (f'{XML}<p:sldMaster {NS}><p:cSld><p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg>{sp_tree(shapes)}</p:cSld>'
            '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" '
            'accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            f'<p:sldLayoutIdLst>{ids}</p:sldLayoutIdLst>{styles}</p:sldMaster>')


# ---- テーマ ----

def theme():
    c = {"dk1": hexc("--text"), "lt1": "FFFFFF", "dk2": hexc("--accent-2"), "lt2": hexc("--surface"),
         "accent1": hexc("--marker"), "accent2": hexc("--accent-2"), "accent3": hexc("--accent"), "accent4": hexc("--alert"),
         "accent5": hexc("--accent-line"), "accent6": hexc("--text-sub"), "hlink": hexc("--accent"), "folHlink": hexc("--accent-2")}
    clr = "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in c.items())
    fonts = f'<a:latin typeface="{FONT}"/><a:ea typeface="{FONT}"/><a:cs typeface=""/>'
    solid = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    fmt = ('<a:fmtScheme name="コンサル・ソフト・パープル">'
           f'<a:fillStyleLst>{solid}{solid}{solid}</a:fillStyleLst>'
           '<a:lnStyleLst>' + "".join(f'<a:ln w="{w}" cap="flat" cmpd="sng" algn="ctr">{solid}<a:prstDash val="solid"/><a:miter lim="800000"/></a:ln>'
                                      for w in (6350, 12700, 19050)) + '</a:lnStyleLst>'
           '<a:effectStyleLst>' + '<a:effectStyle><a:effectLst/></a:effectStyle>' * 3 + '</a:effectStyleLst>'
           f'<a:bgFillStyleLst>{solid}{solid}{solid}</a:bgFillStyleLst></a:fmtScheme>')
    return (f'{XML}<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="コンサル・ソフト・パープル"><a:themeElements>'
            f'<a:clrScheme name="コンサル・ソフト・パープル">{clr}</a:clrScheme>'
            f'<a:fontScheme name="コンサル・ソフト・パープル"><a:majorFont>{fonts}</a:majorFont><a:minorFont>{fonts}</a:minorFont></a:fontScheme>'
            f'{fmt}</a:themeElements><a:objectDefaults/><a:extraClrSchemeLst/></a:theme>')


# ---- パッケージ ----

def presentation():
    lvl = "".join(f'<a:lvl{i}pPr marL="{(i - 1) * 457200}" algn="l" rtl="0" eaLnBrk="1" latinLnBrk="0" hangingPunct="1">'
                  '<a:defRPr sz="1800" kern="1200"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill>'
                  f'<a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr></a:lvl{i}pPr>'
                  for i in range(1, 10))
    return (f'{XML}<p:presentation {NS} saveSubsetFonts="1">'
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            f'<p:sldSz cx="{W}" cy="{H}"/><p:notesSz cx="6858000" cy="9144000"/>'
            f'<p:defaultTextStyle><a:defPPr><a:defRPr lang="ja-JP"/></a:defPPr>{lvl}</p:defaultTextStyle></p:presentation>')


CT = "application/vnd.openxmlformats-officedocument"
CONTENT_TYPES = (f'{XML}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 '<Default Extension="xml" ContentType="application/xml"/>'
                 '<Default Extension="png" ContentType="image/png"/>'
                 f'<Override PartName="/ppt/presentation.xml" ContentType="{CT}.presentationml.presentation.main+xml"/>'
                 f'<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="{CT}.presentationml.slideMaster+xml"/>'
                 + "".join(f'<Override PartName="/ppt/slideLayouts/slideLayout{i}.xml" ContentType="{CT}.presentationml.slideLayout+xml"/>'
                           for i in range(1, len(LAYOUTS) + 1)) +
                 f'<Override PartName="/ppt/theme/theme1.xml" ContentType="{CT}.theme+xml"/>'
                 f'<Override PartName="/ppt/presProps.xml" ContentType="{CT}.presentationml.presProps+xml"/>'
                 f'<Override PartName="/ppt/viewProps.xml" ContentType="{CT}.presentationml.viewProps+xml"/>'
                 f'<Override PartName="/ppt/tableStyles.xml" ContentType="{CT}.presentationml.tableStyles+xml"/>'
                 '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
                 f'<Override PartName="/docProps/app.xml" ContentType="{CT}.extended-properties+xml"/></Types>')

# 作成者、更新者、会社名、日時は書かない
CORE = (f'{XML}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title></dc:title><dc:creator></dc:creator>'
        '<cp:lastModifiedBy></cp:lastModifiedBy><cp:revision>1</cp:revision></cp:coreProperties>')
APP = (f'{XML}<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
       '<Application>Microsoft Office PowerPoint</Application><Slides>0</Slides></Properties>')


def parts():
    out = {
        "[Content_Types].xml": CONTENT_TYPES,
        "_rels/.rels": rels([("officeDocument", "ppt/presentation.xml")]).replace(
            "</Relationships>",
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            f'<Relationship Id="rId3" Type="{REL}/extended-properties" Target="docProps/app.xml"/></Relationships>'),
        "docProps/core.xml": CORE,
        "docProps/app.xml": APP,
        "ppt/presentation.xml": presentation(),
        "ppt/_rels/presentation.xml.rels": rels([("slideMaster", "slideMasters/slideMaster1.xml"), ("theme", "theme/theme1.xml"),
                                                 ("presProps", "presProps.xml"), ("viewProps", "viewProps.xml"),
                                                 ("tableStyles", "tableStyles.xml")]),
        "ppt/presProps.xml": f'{XML}<p:presentationPr {NS}/>',
        "ppt/viewProps.xml": f'{XML}<p:viewPr {NS}><p:normalViewPr><p:restoredLeft sz="15620"/><p:restoredTop sz="94660"/></p:normalViewPr>'
                             '<p:gridSpacing cx="72008" cy="72008"/></p:viewPr>',
        "ppt/tableStyles.xml": f'{XML}<a:tblStyleLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" def="{{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}}"/>',
        "ppt/theme/theme1.xml": theme(),
        "ppt/slideMasters/slideMaster1.xml": master(),
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": rels([("slideLayout", f"../slideLayouts/slideLayout{i}.xml")
                                                              for i in range(1, len(LAYOUTS) + 1)] + [("theme", "../theme/theme1.xml")]),
    }
    art = {"表紙": "art_cover.png", "章扉": "art_divider.png"}
    for i, (name, xml) in enumerate(LAYOUTS, 1):
        out[f"ppt/slideLayouts/slideLayout{i}.xml"] = xml
        items = [("slideMaster", "../slideMasters/slideMaster1.xml")]
        if name in art:
            items.append(("image", f"../media/{art[name]}"))
            out[f"ppt/media/{art[name]}"] = (HERE / art[name]).read_bytes()
        out[f"ppt/slideLayouts/_rels/slideLayout{i}.xml.rels"] = rels(items)
    return out


def main():
    dst = HERE / "template.pptx"
    for name, xml in parts().items():  # 書き間違いで PowerPoint が開けなくならないように、先に XML として読めるかを見る
        if isinstance(xml, str):
            ElementTree.fromstring(xml.encode("utf-8"))
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in parts().items():
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))  # 中の日時も残さない
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, xml if isinstance(xml, bytes) else xml.encode("utf-8"))
    print(dst)


if __name__ == "__main__":
    main()
