"""HTML の表（tables.js が測ったもの）を、PowerPoint の表（a:tbl）としてスライドに置く。export_pptx.py が使う。

- 行の高さ、列の幅、結合、塗り、文字揃え、縦揃え、余白、四方の罫線、文字（太字、色、大きさ）を写す
- 表のスタイルは「スタイルなし、グリッドなし」にし、見た目はセルごとの書式で決める
- 表は、export_pptx.py が HTML の順番の位置に置く（表を載せたカードの上、表に重ねた札や注記の下。2026-11-15）。
  順番の印がないときは、本文の図形より下（プレースホルダーのすぐ後ろ）に入れる
- clip-path の付いたセル（矢羽など）は、セルを空にして、表の上に同じ形の多角形を置き、文字はその図形に入れる
- PowerPoint の字幅はブラウザより広く、表のセルは広げられないので、文字を TEXT_SCALE 倍にする（表ごとに data-pptx-scale で変えられる）
"""
from lxml import etree
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn

import deck_pptx as dp

TEXT_SCALE = 0.95
NO_STYLE = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"  # スタイルなし、グリッドなし
AL = {"left": PP_ALIGN.LEFT, "start": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT, "end": PP_ALIGN.RIGHT}
VA = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}
BORDERS = ["a:lnL", "a:lnR", "a:lnT", "a:lnB"]


def _border(tcPr, tag, w, col):
    old = tcPr.find(qn(tag))
    if old is not None:
        tcPr.remove(old)
    ln = etree.Element(qn(tag))
    if not w or not col:
        ln.set("w", "0")
        etree.SubElement(ln, qn("a:noFill"))
    else:
        ln.set("w", str(int(w * dp.PX))); ln.set("cap", "flat"); ln.set("cmpd", "sng"); ln.set("algn", "ctr")
        sf = etree.SubElement(ln, qn("a:solidFill"))
        etree.SubElement(sf, qn("a:srgbClr")).set("val", col)
        etree.SubElement(ln, qn("a:prstDash")).set("val", "solid")
    return ln


def _borders(cell, sides):
    """sides: 左、右、上、下の順の (幅 px, 色)。線のない辺は幅 0"""
    tcPr = cell._tc.get_or_add_tcPr()
    els = [_border(tcPr, tag, w, col) for tag, (w, col) in zip(BORDERS, sides)]
    for i, el in enumerate(els):  # 罫線は tcPr の先頭に lnL, lnR, lnT, lnB の順
        tcPr.insert(i, el)


def _fill(cell, bg):
    tcPr = cell._tc.get_or_add_tcPr()
    for t in ("a:solidFill", "a:noFill"):
        e = tcPr.find(qn(t))
        if e is not None:
            tcPr.remove(e)
    if bg:
        cell.fill.solid(); cell.fill.fore_color.rgb = RGBColor.from_string(bg)
    else:
        etree.SubElement(tcPr, qn("a:noFill"))


def _text(tf, paras, align, scale):
    tf.text = ""
    tf.word_wrap = True
    first = True
    # 二段の見出しは各行の文字サイズと CSS 行高が見た目を決める。
    # 表全体向けの字幅補正を掛けると補足だけ目立って小さくなる。
    text_scale = 1 if len(paras) > 1 else scale
    for para in paras:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = AL.get(align, PP_ALIGN.LEFT)
        p.space_after = dp.Pt(0)
        if para and len(para[0]) > 4 and para[0][4]:
            p.line_spacing = dp.Pt(para[0][4] * 0.75)
        for t, size, bold, col, *rest in para:
            t = t.replace("⁠", "")  # 単語結合子（改行位置の調整）は PowerPoint では要らない
            if t:
                r = p.add_run(); r.text = t
                dp._set_font(r, size * text_scale, col or "000000", bool(bold))


def add_table(slide, t, bottom=True):
    """slide: python-pptx のスライド。t: tables.js の1つの表。置いた表の graphicFrame を返す。
    bottom なら本文の図形より下に入れる。False なら、いま置いた図形の上に入れる。"""
    rows, xs = t["rows"], t["xs"]
    scale = t.get("scale") or TEXT_SCALE
    nr, nc = len(rows), len(xs)
    right = t["box"][0] + t["box"][2]
    ws = [(xs[i + 1] if i + 1 < nc else right) - xs[i] for i in range(nc)]
    gf = slide.shapes.add_table(nr, nc, dp.px(xs[0]), dp.px(rows[0][1]), dp.px(right - xs[0]), dp.px(sum(r[3] for r in rows)))
    tbl = gf.table
    tblPr = tbl._tbl.tblPr
    for a in ("firstRow", "bandRow", "firstCol", "lastRow", "lastCol", "bandCol"):
        tblPr.set(a, "0")
    sid = tblPr.find(qn("a:tableStyleId"))
    if sid is None:
        sid = etree.SubElement(tblPr, qn("a:tableStyleId"))
    sid.text = NO_STYLE
    for i, w in enumerate(ws):
        tbl.columns[i].width = dp.px(w)
    for i, r in enumerate(rows):
        tbl.rows[i].height = dp.px(r[3])
    shapes = []
    for c in t["cells"]:
        ri = c["ri"]
        ci = min(range(nc), key=lambda i: abs(xs[i] - c["r"][0]))
        cell = tbl.cell(ri, ci)
        if c["rs"] > 1 or c["cs"] > 1:
            cell.merge(tbl.cell(min(nr - 1, ri + c["rs"] - 1), min(nc - 1, ci + c["cs"] - 1)))
        shaped = bool(c["clip"] and c["bg"])
        _fill(cell, None if shaped else c["bg"])
        pl, pt, pr, pb = c["pad"]
        cell.margin_left, cell.margin_top, cell.margin_right, cell.margin_bottom = dp.px(pl), dp.px(pt), dp.px(pr), dp.px(pb)
        cell.vertical_anchor = VA.get(c["va"], MSO_ANCHOR.MIDDLE)
        _text(cell.text_frame, [] if shaped else c["p"], c["al"], scale)
        # 四方の罫線。前の測り方（下の罫線だけ）のデータなら、下だけ引く
        sides = c.get("bd") or [[0, None], [0, None], [0, None], c["bb"]]
        _borders(cell, [[0, None]] * 4 if shaped else sides)
        if shaped:
            shapes.append(c)
    # 表は本文の図形より下に置く（プレースホルダーのすぐ後ろ）
    if bottom:
        tree = slide.shapes._spTree
        el = gf._element
        tree.remove(el)
        kids = list(tree)
        phs = [kids.index(p._element) for p in slide.placeholders if p._element in kids]
        tree.insert(max(phs) + 1 if phs else 2, el)
    # clip-path のセル（矢羽など）は、表の上に下向きの五角形で置く（HTML の clip-path の形は問わず、セルの下端 12px を三角にする）
    s = dp.Slide(slide)
    for c in shapes:
        x, y, w, h = c["r"]
        tip = min(12, h / 3)
        sh = s.freeform([(x, y), (x + w, y), (x + w, y + h - tip), (x + w / 2, y + h), (x, y + h - tip)], fill=c["bg"])
        tf = sh.text_frame
        tf.margin_left = tf.margin_right = dp.px(1); tf.margin_top = 0; tf.margin_bottom = dp.px(tip)
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        _text(tf, c["p"], "center", scale)
    return gf
