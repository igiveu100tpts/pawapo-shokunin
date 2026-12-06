"""スライドを、デザインテーマのスライドマスタ（themes/<テーマ>/template.pptx）に載せた、編集できる PPTX に書き出す。

    python3 export_pptx.py <スライド.html> [--out 出力.pptx] [--pages 3,5-7] [--compare <フォルダ>] [--custom <フォルダ>] [--material]

- タイトル、リード文、表紙のタイトルと副題、章扉のタイトルは、テンプレートのプレースホルダーに入れる。
  ロゴ、罫線、ページ番号などのテーマの飾りは、テンプレートのものが出る。
- 本文は、ヘッドレスの Chrome（なければ Edge）で印刷用の表示を開いて測り、箱は図形、文字はテキストボックス、
  アイコンは SVG の画像で、図（グラフや図解の SVG）は PowerPoint の図形と文字に分解して、同じ位置と大きさに置く（2026-11-19）。
  分解できない SVG（切り抜き、グラデーション、中の画像を含むもの）と data-pptx="svg" を付けた SVG は画像のまま置く。
  文字はブラウザが折り返した位置で改行する。
- clip-path: polygon(...) の箱と、SVG を分解した多角形は、頂点が既定の図形（太い矢印、矢羽、三角、ひし形、台形、
  平行四辺形、六角形など）の形に合えば、その図形にし、軸の太さや頭の長さを調整値に写す（pptx/preset_shape.py）。合わなければ
  フリーフォームにする。SVG の縦横だけの折れ線は、カギ線のコネクタにする。
  data-pptx-shape="wedgeRectCallout" のように deck_pptx.SHAPES の名前か PowerPoint の図形の名前（prst）を箱か svg に付けると、
  その図形にする（"freeform" でフリーフォームのまま）。調整値は data-pptx-adj="-0.3,0.9" で決められる。
- 図形にできないもの（clip-path の多角形以外、背景画像、counter() の番号など）と、data-pptx="image" を付けた要素は、
  画面のスクリーンショットを切り抜いた画像で置く。data-pptx="skip" を付けた要素は置かない。
- 本文の <table> は、PowerPoint の表（行、列、結合、塗り、罫線、文字の書式）にする（pptx/tables.js で測り、pptx/ptable.py で置く）。
  図形に分解したい表には data-pptx="shapes" を付ける。
- --compare を付けると、PowerPoint で描いた画像と HTML の画像を左右に並べた cmp-NN.png をそのフォルダに作る
  （Windows で PowerPoint が入っているときだけ）。
- --custom に、ページ番号の pNN.py（例 p05.py）を置くと、そのページの本文は自動で置かずに、
  pNN.py の build(slide, data) を呼ぶ（手で作るページ。slide は deck_pptx の Slide。scripts/pptx/README.md）。

- テーマの pptx.json に after_export があれば、書き出した後にそのスクリプトを別のプログラムとして呼ぶ（手元の置き場所のテーマだけ。
  --no-after で掛けない。presets/README.md の「テーマの差し込み口」）。
- ナレーション（aside.narr）は、そのページのノートに入れる。
- 素材ページ（data-role="素材"）は書き出さない。--material を付けると書き出す。--pages の番号は、素材ページを除いた通し番号。

出力の既定は、スライドと同じフォルダの <スライド名>.pptx。サーバーは不要（一時的に立てる）。
"""
import argparse
import html
import importlib.util
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "pptx"))
import use_venv  # noqa: E402
use_venv.ensure()
from serve import SHARED, deck_size, library_root, make_handler, my_id, root_for, under  # noqa: E402
from export_pdf import browser  # noqa: E402
import deck_pptx as dp  # noqa: E402
from pptx.util import Pt  # noqa: E402
from pptx.enum.text import MSO_AUTO_SIZE  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from lxml import etree  # noqa: E402

import ptable  # noqa: E402
import preset_shape  # noqa: E402
from check_clean import check as check_clean  # noqa: E402

EXTRACT = (HERE / "pptx" / "extract.js").read_text(encoding="utf-8")
TABLES = (HERE / "pptx" / "tables.js").read_text(encoding="utf-8")
# 表を先に測り（測った表には data-pptx="table" を付ける）、そのあとで extract.js が残り（表の中は図形だけ）を拾う。結果は data["tables"]
# データから描く図（data-chart。library/charts.js）があれば、描き終わるまで待ってから測る（最大5秒。2026-11-19）
INJECT = ("<script>window.addEventListener('load',()=>{const t0=Date.now();const wait=()=>{const ok=!document.querySelector('[data-chart]')||"
          "(window.Charts&&[...document.querySelectorAll('[data-chart]')].every(b=>b.querySelector('svg.chart-svg')||b.hasAttribute('data-chart-error')));"
          "if(!ok&&Date.now()-t0<5000)return setTimeout(wait,100);go();};wait();});"
          "function go(){setTimeout(()=>{let r,tb=[];try{tb=" + TABLES.strip()
          + ";}catch(e){tb=[]}try{r=JSON.parse(" + EXTRACT.strip() + ");r.tables=tb;r=JSON.stringify(r)"
          "}catch(e){r=JSON.stringify({error:String(e&&e.stack||e)})}const p=document.createElement('pre');p.id='__pptx';"
          "p.textContent=r;document.body.appendChild(p);},1500);}</script>")
SHOT = 2  # スクリーンショットの倍率（切り抜いた画像の細かさ）


def parse_pages(s, total):
    if not s:
        return list(range(1, total + 1))
    out = []
    for part in s.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return [n for n in out if 1 <= n <= total]


NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Server:
    """スライドのフォルダ（探すフォルダの中ならそこ）を根にした一時的なサーバー。
    ?pptx を付けたスライドには拾い出しの script を、?shot=a-b を付けたスライドには a〜b 枚目だけを出す style を差し込む。"""

    def __init__(self, deck, material=False):
        self.material = material
        self.root = root_for(deck)
        self.size = deck_size(deck)
        rel = deck.relative_to(self.root).as_posix()
        self.path = "/deck/" + quote(rel)
        base = make_handler(self.root)
        me = self

        class Handler(base):
            def send(self, code, body, ctype):
                u = urlparse(self.path)
                if u.path == me.path and ctype.startswith("text/html"):
                    text = body.decode("utf-8") if isinstance(body, bytes) else body
                    if "pptx" in u.query:
                        text = text.replace("</body>", INJECT + "</body>", 1)
                    m = re.search(r"shot=(\d+)-(\d+)", u.query)
                    if m:
                        a, b = int(m.group(1)), int(m.group(2))
                        hide = (f"section.slide:nth-of-type(-n+{a - 1})," if a > 1 else "") + f"section.slide:nth-of-type(n+{b + 1})"
                        text = text.replace("</head>", f"<style>{hide}{{display:none!important}}</style></head>", 1)
                    body = text
                return super().send(code, body, ctype)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def url(self, query):
        return f"{self.base}{self.path}?print&{'material&' if self.material else ''}{query}"

    def get(self, url):
        with NO_PROXY.open(url, timeout=30) as r:  # 自分の PC の中の一時的なサーバーとだけ話すので、プロキシを通さない
            return r.read()

    def close(self):
        self.srv.shutdown()


def chrome(args, timeout=180):
    tmp = tempfile.mkdtemp()
    try:
        return subprocess.run([browser(), "--headless=new", "--use-mock-keychain", "--password-store=basic", "--disable-gpu", "--hide-scrollbars",
                               f"--user-data-dir={tmp}", *args], capture_output=True, timeout=timeout)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def extract(srv):
    r = chrome(["--window-size={},{}".format(*srv.size), "--virtual-time-budget=10000", "--dump-dom", srv.url("pptx")])
    m = re.search(r'<pre id="__pptx">(.*?)</pre>', r.stdout.decode("utf-8", "replace"), re.S)
    if not m:
        sys.exit("ページを測れなかった（ブラウザの出力に結果がない）。")
    data = json.loads(html.unescape(m.group(1)))
    if "error" in data:
        sys.exit("ページを測るときのエラー: " + data["error"])
    return data


def screenshots(srv, nums, tmp, scale=SHOT):
    """nums の各ページのスクリーンショット（ページの大きさの scale 倍）を {番号: PIL.Image} で返す。8枚ずつ撮る。"""
    from PIL import Image
    out = {}
    pw, ph = srv.size
    nums = sorted(nums)
    chunks, cur = [], []
    for n in nums:
        if cur and (n != cur[-1] + 1 or len(cur) >= 8):
            chunks.append(cur); cur = []
        cur.append(n)
    if cur:
        chunks.append(cur)
    for c in chunks:
        a, b = c[0], c[-1]
        png = Path(tmp) / f"shot-{a}-{b}.png"
        chrome([f"--window-size={pw},{ph * len(c)}", f"--force-device-scale-factor={scale}",
                "--virtual-time-budget=10000", f"--screenshot={png}", srv.url(f"shot={a}-{b}")])
        if not png.exists():
            continue
        img = Image.open(png).convert("RGB")
        for i, n in enumerate(c):
            out[n] = img.crop((0, ph * scale * i, pw * scale, ph * scale * (i + 1)))
    return out


# ---- 置く ----

def color(hexstr):
    """テンプレートのテーマ色と同じ値なら、テーマ色として置く（PowerPoint で配色を変えると追従する）。"""
    for k, v in dp.THEME_RGB.items():
        if v and v.upper() == hexstr.upper():
            return k
    return hexstr


def alpha_on(el_fill, a):
    """solidFill（srgbClr か schemeClr）に透明度を付ける。"""
    if a >= 0.999 or el_fill is None:
        return
    clr = el_fill[0] if len(el_fill) else None
    if clr is not None:
        for old in clr.findall(qn("a:alpha")):
            clr.remove(old)
        etree.SubElement(clr, qn("a:alpha"), val=str(int(a * 100000)))


def gradient_on(shape, gradient, opacity=1):
    """箱の塗りだけを DrawingML のグラデーションに替える。文字と枠は保つ。"""
    sp_pr = shape._element.spPr
    old = next((e for e in sp_pr if e.tag in (qn("a:noFill"), qn("a:solidFill"), qn("a:gradFill"),
                                                 qn("a:blipFill"), qn("a:pattFill"), qn("a:grpFill"))), None)
    index = list(sp_pr).index(old) if old is not None else len(sp_pr)
    if old is not None:
        sp_pr.remove(old)
    grad = etree.Element(qn("a:gradFill"), rotWithShape="1")
    gs_list = etree.SubElement(grad, qn("a:gsLst"))
    for stop in gradient["stops"]:
        gs = etree.SubElement(gs_list, qn("a:gs"), pos=str(round(stop["pos"] * 100000)))
        clr = etree.SubElement(gs, qn("a:srgbClr"), val=stop["c"])
        alpha = stop["a"] * opacity
        if alpha < 0.999:
            etree.SubElement(clr, qn("a:alpha"), val=str(round(alpha * 100000)))
    if gradient["kind"] == "linear":
        # CSS の 0deg は上、DrawingML の 0 は右。どちらも画面座標で時計回り。
        angle = ((gradient["deg"] - 90) % 360) * 60000
        etree.SubElement(grad, qn("a:lin"), ang=str(round(angle)), scaled="0")
    else:
        path = etree.SubElement(grad, qn("a:path"), path="circle")
        x, y = gradient["cx"], gradient["cy"]
        etree.SubElement(path, qn("a:fillToRect"), l=str(round(x * 1000)), t=str(round(y * 1000)),
                         r=str(round((100 - x) * 1000)), b=str(round((100 - y) * 1000)))
    sp_pr.insert(index, grad)


def fonts(st):
    return ("Consolas", "BIZ UDGothic") if st.get("mono") else (dp.SANS, dp.SANS)


def put_text(s, it):
    tb = s.shapes.add_textbox(dp.px(it["x"]), dp.px(it["y"]), dp.px(max(it["w"], 1)), dp.px(max(it["h"], 1)))
    tf = tb.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    # 縦書きは折り返す。ただし1列の縦書き（軸の言葉など）は折り返さない。字幅が広いと最後の字が次の列に回る（2026-11-15）
    tf.word_wrap = bool(it.get("vert")) and not it.get("vcol")
    tf.vertical_anchor = dp.ANCHOR["middle"]
    if it.get("vert"):
        tf._txBody.bodyPr.set("vert", "eaVert")
    # 測った箱は文字の外形ちょうど。PowerPoint は字幅がわずかに広いので、そろえ方に合わせて広げる
    if not it.get("vert") and not it.get("rot"):
        grow = it["w"] * 0.06 + 4
        x = it["x"] - (grow / 2 if it["align"] == "center" else grow if it["align"] == "right" else 0)
        tb.left, tb.width = dp.px(x), dp.px(it["w"] + grow)
    bu = it.get("bullet")
    if bu:  # 記号は文字の左に出るので、その分だけ箱を左に広げ、ぶら下げにする
        tb.left = dp.px(it["x"] - bu["gap"]); tb.width = tb.width + dp.px(bu["gap"])
    fill_paras(tf, it)
    if it.get("rot"):
        tb.rotation = it["rot"]
    return tb


def can_merge(box, txt):
    """箱の図形に文字を直接書けるか。回転、縦書き、多角形の箱、インラインの箱は別に置く。"""
    return (box["t"] == "box" and not box.get("inline") and not box.get("clip") and not box.get("shape") and not box.get("rot")
            and txt["t"] == "text" and not txt.get("vert") and not txt.get("rot") and box.get("z", 0) == txt.get("z", 0))


def mergeable_group(box, kids):
    """箱の中身が、縦に並んだ文字だけ（箇条書きの li が並ぶ形など）なら、上から順の文字のリストを返す。
    そろえ方と左端（記号の分を除く）が同じで、上下に重ならないものだけ。ほかは None。"""
    if not kids or not all(can_merge(box, k) for k in kids):
        return None
    kids = fold_marks(kids)
    if kids is None:
        return None
    ks = sorted(kids, key=lambda k: k["y"])
    if len({k["align"] for k in ks}) > 1:
        return None
    for a, b in zip(ks, ks[1:]):
        if b["y"] < a["y"] + a["h"] - 1:
            return None
    if ks[0]["align"] == "left" and len(ks) > 1:
        lefts = [k["x"] for k in ks]
        if max(lefts) - min(lefts) > 2 or len({bool(k.get("bullet")) for k in ks}) > 1:
            return None
    return ks


def fold_marks(kids):
    """::before で付けた記号（「・」など、1〜2字の文字）を、右隣の同じ行の文字の箇条書きの記号に読み替える。
    読み替えられない記号が残れば None。"""
    marks = [k for k in kids if k.get("pseudo") and len(plain(k)) <= 2 and not k.get("bullet")]
    rest = [k for k in kids if k not in marks]
    out = []
    for k in rest:
        mk = next((m for m in marks if m["x"] + m["w"] <= k["x"] + 1 and abs(m["y"] - k["y"]) < max(m["h"], 4)), None)
        if mk is not None and not k.get("bullet"):
            marks.remove(mk)
            r = mk["paras"][0]["lines"][0]["runs"][0]
            # 文字の左端はそのまま。記号の分は gap（ぶら下げの幅）で持つ
            k = dict(k, bullet={"char": plain(mk), "gap": k["x"] - mk["x"], "c": r["col"]["c"]})
        out.append(k)
    return None if marks else out


def plain(it):
    return "".join(r["text"] for p in it["paras"] for ln in p["lines"] for r in ln["runs"]).strip()


def text_into(shape, box, ks):
    """箱の中身が文字だけのとき、テキストボックスを重ねずに、箱の図形に直接書く。並んだ文字は段落として続ける。
    文字の位置は、測った文字の外形と箱の差を余白にして写す（字幅の広がりの分は put_text と同じだけ余白から削る）。
    文字どうしの空き（li の間隔など）は段落前の間隔で写す。"""
    tf = shape.text_frame
    # 改行はブラウザの位置で入れてある。1行だけの文字（札、ラベル）は、PowerPoint の字幅が広くても折り返さない
    tf.word_wrap = not all(len(p["lines"]) <= 1 for k in ks for p in k["paras"])
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = dp.ANCHOR["middle"]
    bx, by, bw, bh = box["x"], box["y"], box["w"], box["h"]
    tx, ty = min(k["x"] for k in ks), ks[0]["y"]
    tw, th = max(k["x"] + k["w"] for k in ks) - tx, ks[-1]["y"] + ks[-1]["h"] - ty
    grow = tw * 0.06 + 4
    left, right = tx - bx, (bx + bw) - (tx + tw)
    align = ks[0]["align"]
    if align == "center":
        left, right = left - grow / 2, right - grow / 2
    elif align == "right":
        left -= grow
    else:
        right -= grow
    gap = max((k["bullet"]["gap"] for k in ks if k.get("bullet")), default=0)
    left -= gap
    top, bottom = ty - by, (by + bh) - (ty + th)
    tf.margin_left, tf.margin_right = dp.px(max(left, 0)), dp.px(max(right, 0))
    tf.margin_top, tf.margin_bottom = dp.px(max(top, 0)), dp.px(max(bottom, 0))
    prev = None
    for k in ks:
        first = fill_paras(tf, k, first=prev is None)
        if prev is not None:
            # DOM の文字外形の下端と CSS の行ボックスの下端は異なる。
            # 行ボックスを差し引き、PowerPoint 側の行間と二重に数えない。
            lines = sum(len(p["lines"]) for p in prev["paras"])
            space = k["y"] - prev["y"] - lines * prev.get("lineHeight", prev["h"])
            if space > 0.5:
                first.space_before = Pt(space * 0.75)
        prev = k


def fill_paras(tf, it, first=True):
    """it の段落を tf に書く。first なら最初の段落は tf の既存の段落を使う。最初に書いた段落を返す。"""
    bu = it.get("bullet")
    head = None
    for i, para in enumerate(it["paras"]):
        p = tf.paragraphs[0] if (i == 0 and first) else tf.add_paragraph()
        head = head or p
        p.alignment = dp.ALIGN[it["align"]]
        if it.get("pitch") and len(it["paras"]) + sum(len(q["lines"]) for q in it["paras"]) > 2:
            p.line_spacing = Pt(it["pitch"] * 0.75)
        ind = para["lines"][0].get("indent", 0)
        if bu and i == 0:
            set_bullet(p, bu)
        elif it["align"] == "left" and ind > 1:
            p._p.get_or_add_pPr().set("indent", str(int(ind * dp.PX)))
        for j, line in enumerate(para["lines"]):
            if j:
                p.add_line_break()
            for r in line["runs"]:
                lat, ea = fonts(r)
                opt = {}
                if r.get("i"): opt["italic"] = True
                if r.get("s"): opt["strike"] = True
                if r.get("ls"): opt["spacing"] = r["ls"]
                if r.get("baseline"): opt["baseline"] = r["baseline"]
                run = dp._add_run(p, (r["text"], r["size"], color(r["col"]["c"]), r["b"], lat, ea, opt) if opt
                                  else (r["text"], r["size"], color(r["col"]["c"]), r["b"], lat, ea))
                if r.get("u"):
                    run.font.underline = True
                    if r["u"] != r["col"]["c"]:  # 下線の色が文字の色と違うとき（text-decoration-color）
                        rPr = run._r.get_or_add_rPr()
                        ufill = etree.SubElement(rPr, qn("a:uFill"))
                        etree.SubElement(etree.SubElement(ufill, qn("a:solidFill")), qn("a:srgbClr"), val=r["u"])
                        # uFill は latin / ea より前に置く
                        for tag in ("a:latin", "a:ea", "a:cs"):
                            el = rPr.find(qn(tag))
                            if el is not None:
                                rPr.remove(el); rPr.append(el)
                a = r["col"]["a"] * it.get("op", 1)
                if a < 0.999:
                    alpha_on(run._r.get_or_add_rPr().find(qn("a:solidFill")), a)
    return head


BULLET = {"disc": "dot", "circle": "circle", "square": "square", "decimal": "num",
          "decimal-leading-zero": "num", "cjk-decimal": "num"}


def set_bullet(p, bu):
    """li の記号を、PowerPoint の箇条書きの書式（ぶら下げ）で付ける。番号は li の位置から始める。"""
    spec = ({"char": bu["char"], "font": dp.SANS} if bu.get("char")
            else dp.BULLETS[BULLET.get(bu["type"], "dot")])
    ind = int(bu["gap"] * dp.PX)
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", str(ind)); pPr.set("indent", str(-ind))
    clr = color(bu["c"])
    buClr = etree.SubElement(pPr, qn("a:buClr"))
    if isinstance(clr, str):
        etree.SubElement(buClr, qn("a:srgbClr"), val=clr)
    else:
        etree.SubElement(buClr, qn("a:schemeClr"), val=dp.THEME_NAME[clr].lower())
    etree.SubElement(pPr, qn("a:buSzPct"), val=str(spec.get("size", 100) * 1000))
    if "autonum" in spec:
        etree.SubElement(pPr, qn("a:buFont"), typeface=dp.SANS)
        etree.SubElement(pPr, qn("a:buAutoNum"), type=spec["autonum"], startAt=str(bu["start"]))
    else:
        etree.SubElement(pPr, qn("a:buFont"), typeface=spec["font"])
        etree.SubElement(pPr, qn("a:buChar"), char=spec["char"])


DASH = {"dashed": "dash", "dotted": "dot"}


def put_preset(s, m, fill=None, line=None, lw=1):
    """preset_shape.match の置き方で、既定の図形を置く。"""
    sh = s.rect(m["x"], m["y"], m["w"], m["h"], fill=fill, line=line, lw=lw, shape=m["shape"], adj=m["adj"] or None)
    xfrm = sh._element.spPr.find(qn("a:xfrm"))
    if m.get("flipH"):
        xfrm.set("flipH", "1")
    if m.get("flipV"):
        xfrm.set("flipV", "1")
    if m.get("rot"):
        sh.rotation = m["rot"]
    return sh


def box_preset(it, notes=None):
    """箱を既定の図形で置くときの置き方。多角形の頂点が形に合うか、data-pptx-shape で指定したとき。
    data-pptx-adj（it["adj"]）があれば、調整値をその値にする（吹き出しの尻尾の位置など）。"""
    m = _box_preset(it, notes)
    if m and it.get("adj"):
        m["adj"] = it["adj"]
    return m


def _box_preset(it, notes=None):
    hint = it.get("shape")
    if hint and hint != "freeform" and dp.shape_type(hint) is None:
        if notes is not None:
            notes.append(f"data-pptx-shape の「{hint}」は図形の名前にない（フリーフォームで置いた）")
        hint = None
    if it.get("clip"):
        m = preset_shape.match(it["clip"], hint)
        if m or not hint or hint == "freeform":
            return m
        # 指定の図形に形が合わない。多角形の範囲に、指定の図形を既定の調整値で置く
        if notes is not None:
            notes.append(f"多角形が「{hint}」の形に合わないので、既定の調整値で置いた")
        x, y, w, h = preset_shape.bbox(it["clip"])
    elif hint and hint != "freeform":
        x, y, w, h = it["x"], it["y"], it["w"], it["h"]
    else:
        return None
    return {"shape": hint, "x": x, "y": y, "w": w, "h": h, "adj": [], "rot": 0, "flipH": False, "flipV": False}


def put_connector(s, m, lc, lw, dash=None, head=False, tail=False):
    """preset_shape.connector の置き方で、カギ線のコネクタを置く。"""
    c = s.shapes.add_connector(dp.MSO_CONNECTOR.ELBOW, 0, 0, dp.px(1), dp.px(1))
    sp = c._element.spPr
    xfrm = sp.find(qn("a:xfrm"))
    for k in ("flipH", "flipV", "rot"):
        xfrm.attrib.pop(k, None)
    xfrm.find(qn("a:off")).set("x", str(int(dp.px(m["x"])))); xfrm.find(qn("a:off")).set("y", str(int(dp.px(m["y"]))))
    xfrm.find(qn("a:ext")).set("cx", str(int(dp.px(m["w"])))); xfrm.find(qn("a:ext")).set("cy", str(int(dp.px(m["h"]))))
    if m["flipH"]:
        xfrm.set("flipH", "1")
    if m["flipV"]:
        xfrm.set("flipV", "1")
    if m["rot"]:
        xfrm.set("rot", str(int(m["rot"] * 60000)))
    geom = sp.find(qn("a:prstGeom"))
    geom.set("prst", m["shape"])
    av = geom.find(qn("a:avLst"))
    if av is None:
        av = etree.SubElement(geom, qn("a:avLst"))
    for gd in list(av):
        av.remove(gd)
    for i, v in enumerate(m["adj"]):
        etree.SubElement(av, qn("a:gd"), name=f"adj{i + 1}", fmla=f"val {int(round(v * 100000))}")
    dp._color(c.line.color, lc); c.line.width = Pt(lw * 0.75)
    if dash:
        dp._dash(c.line, dash)
    st = c._element.find(qn("p:style"))  # コネクタはテーマ既定の影が付くので外す
    if st is not None:
        c._element.remove(st)
    if m.get("rev"):  # 折れ線の向きがコネクタと逆なら、矢じりの端も入れ替える
        head, tail = tail, head
    if head or tail:
        dp.arrow_ends(c, head=("med", "med") if head else None, tail=("med", "med") if tail else None)
    return c


def put_box(s, it, notes=None):
    x, y, w, h = it["x"], it["y"], it["w"], it["h"]
    fill = it.get("fill")
    sides = it.get("sides") or [None] * 4
    uni = sides[0] and all(sd and (sd["w"], sd["st"], sd["c"]) == (sides[0]["w"], sides[0]["st"], sides[0]["c"]) for sd in sides)
    op = it.get("op", 1)
    shapes = []
    fc = color(fill["c"]) if fill else None
    shadow = it.get("shadow")
    spread_halo = bool(shadow and shadow.get("spread", 0) > 0 and shadow["blur"] < 0.5
                       and abs(shadow["x"]) < 0.5 and abs(shadow["y"]) < 0.5)
    if spread_halo:
        spread = shadow["spread"]
        round_box = (it.get("radius") or 0) >= min(w, h) / 2 - 0.5 and abs(w - h) < 1
        halo = s.rect(x - spread, y - spread, w + 2 * spread, h + 2 * spread,
                      fill=color(shadow["c"]), shape="oval" if round_box else "rect")
        if shadow["a"] * op < 0.999:
            dp.fill_alpha(halo, shadow["a"] * op)
    pm = box_preset(it, notes)
    if pm:
        shapes.append(put_preset(s, pm, fill=fc, line=color(sides[0]["c"]) if uni else None, lw=sides[0]["w"] if uni else 1))
    elif it.get("clip"):
        sh = s.freeform(it["clip"], fill=fc, line=color(sides[0]["c"]) if uni else None, lw=sides[0]["w"] if uni else 1)
        shapes.append(sh)
    else:
        r = it.get("radius") or 0
        kind = "rect"
        if r > 0.5:
            kind = "oval" if r >= min(w, h) / 2 - 0.5 and abs(w - h) < 1 else "round"
            r = min(r, min(w, h) / 2)
        kw = {"shape": kind}
        if kind == "round":
            kw["radius"] = r
        if uni:
            sd = sides[0]
            sh = s.border_box(x, y, w, h, fill=fc, line=color(sd["c"]), lw=sd["w"], dash=DASH.get(sd["st"]), **kw)
            alpha_on(sh.line._get_or_add_ln().find(qn("a:solidFill")), sd["a"] * op)
        else:
            sh = s.rect(x, y, w, h, fill=fc, **kw)
        shapes.append(sh)
        if not uni:  # 辺ごとに違う枠は、辺ごとの細い四角（破線は線）で描く
            for k, sd in enumerate(sides):
                if not sd:
                    continue
                bw = sd["w"]
                box = [(x, y, w, bw), (x + w - bw, y, bw, h), (x, y + h - bw, w, bw), (x, y, bw, h)][k]
                if sd["st"] in DASH:
                    bx, by, bww, bh = box
                    ln = s.line(bx + (bww / 2 if k in (1, 3) else 0), by + (bh / 2 if k in (0, 2) else 0),
                                bx + (bww / 2 if k in (1, 3) else bww), by + (bh / 2 if k in (0, 2) else bh),
                                color=color(sd["c"]), lw=bw, dash=DASH[sd["st"]])
                    shapes.append(ln)
                else:
                    shapes.append(s.rect(*box, fill=color(sd["c"])))
    if it.get("outline"):
        o = it["outline"]
        k = o["off"] + o["w"]
        shapes.append(s.border_box(x - k, y - k, w + 2 * k, h + 2 * k, line=color(o["c"]), lw=o["w"], dash=DASH.get(o["st"])))
    main = shapes[0]
    if it.get("gradient"):
        gradient_on(main, it["gradient"], op)
    elif fill:
        a = fill["a"] * op
        if a < 0.999:
            dp.fill_alpha(main, a)
    if shadow and not spread_halo:
        sd = shadow
        dp.Slide.shadow(s, main, blur=sd["blur"], dist=max(sd["y"], 0), alpha=int(sd["a"] * 100 * op), color=sd["c"])
    if it.get("rot"):
        # 辺ごとの細い四角や線は、自分の中心でなく箱の中心のまわりで回す（吹き出しの尻尾などで辺がばらけないように）
        th = math.radians(it["rot"])
        cx, cy = main.left + main.width / 2, main.top + main.height / 2
        for sh in shapes:
            sx, sy = sh.left + sh.width / 2, sh.top + sh.height / 2
            dx, dy = sx - cx, sy - cy
            nx, ny = cx + dx * math.cos(th) - dy * math.sin(th), cy + dx * math.sin(th) + dy * math.cos(th)
            sh.left, sh.top = int(round(nx - sh.width / 2)), int(round(ny - sh.height / 2))
            sh.rotation = (sh.rotation + it["rot"]) % 360  # 既定の図形の向きの回転に足す
    return main


def crop(shots, n, it, tmp):
    img = shots.get(n)
    if img is None:
        return None
    k = SHOT
    box = (int(it["x"] * k), int(it["y"] * k), int((it["x"] + it["w"]) * k + 0.999), int((it["y"] + it["h"]) * k + 0.999))
    out = Path(tmp) / f"crop-{n}-{abs(hash((box, it.get('t')))) % 10**10}.png"
    img.crop(box).save(out)
    return out


def put_svg(s, it, png):
    pic = s.shapes.add_picture(str(png), dp.px(it["x"]), dp.px(it["y"]), dp.px(it["w"]), dp.px(it["h"]))
    part = s.shapes.part
    pkg = part.package
    svg_part = dp.Part(pkg.next_partname("/ppt/media/image%d.svg"), "image/svg+xml", pkg, it["svg"].encode("utf-8"))
    rid = part.relate_to(svg_part, dp.RT.IMAGE)
    blip = pic._element.blipFill.find(qn("a:blip"))
    ext = etree.SubElement(etree.SubElement(blip, qn("a:extLst")), qn("a:ext"), uri="{96DAC541-7B7A-43D3-8B79-37D633B846F1}")
    etree.SubElement(ext, "{http://schemas.microsoft.com/office/drawing/2016/SVG/main}svgBlip", {qn("r:embed"): rid})
    pic._element.nvPicPr.cNvPr.set("descr", it.get("name", "svg"))
    if it.get("rot"):
        pic.rotation = it["rot"]
    return pic


def put_svg_shapes(s, it):
    """SVG を分解した図形（pptx/extract.js の svgShapes）を、1つのグループにまとめて置く（2026-11-19）。
    PowerPoint で色、位置、文字を直せる。線は SVG と同じく輪郭の中心に描く。矢印の先は線の端の三角にする。"""
    g = s.group()
    for p in it["shapes"]:
        k = p["k"]
        if k == "text":
            put_text(g, p)
            continue
        fill, st = p.get("fill"), p.get("stroke")
        fc = color(fill["c"]) if fill else None
        lc = color(st["c"]) if st else None
        lw = max(p.get("sw") or 1, 0.25)
        if k in ("rect", "ellipse"):
            kind = "oval" if k == "ellipse" else ("round" if (p.get("rx") or 0) > 0.5 else "rect")
            kw = {"shape": kind}
            if kind == "round":
                kw["radius"] = min(p["rx"], min(p["w"], p["h"]) / 2)
            sh = g.rect(p["x"], p["y"], max(p["w"], 0.1), max(p["h"], 0.1), fill=fc, line=lc, lw=lw, dash=p.get("dash"), **kw)
        elif k == "poly":
            pm = preset_shape.match(p["pts"])
            sh = put_preset(g, pm, fill=fc, line=lc, lw=lw) if pm else g.freeform(p["pts"], fill=fc, line=lc, lw=lw)
            if lc and p.get("dash"):
                dp._dash(sh.line, p["dash"])
        else:  # 線と折れ線
            if not lc:
                continue
            pts = p["pts"]
            cm = preset_shape.connector(pts) if len(pts) in (3, 4) else None
            if cm:  # 縦横の線だけの折れ線は、カギ線のコネクタにする
                cn = put_connector(g, cm, lc, lw, dash=p.get("dash"), head=p.get("head"), tail=p.get("tail"))
                if st["a"] < 0.999:
                    dp.line_alpha(cn, st["a"])
                continue
            if len(pts) == 2:
                (x1, y1), (x2, y2) = pts
                sh = g.line(x1, y1, x2, y2, color=lc, lw=lw, dash=p.get("dash"))
            else:
                sh = g.polyline(pts, color=lc, lw=lw, dash=p.get("dash"))
            if p.get("head") or p.get("tail"):
                dp.arrow_ends(sh, head=("med", "med") if p.get("head") else None, tail=("med", "med") if p.get("tail") else None)
        if fill and fill["a"] < 0.999 and k != "line":
            dp.fill_alpha(sh, fill["a"])
        if p.get("shadow") and k in ("rect", "ellipse", "poly"):  # filter: drop-shadow() の影
            sd = p["shadow"]
            g.shadow(sh, blur=sd["blur"], dist=max(sd["y"], 0), alpha=int(sd["a"] * 100), color=sd["c"])
        if st and st["a"] < 0.999:
            try:
                dp.line_alpha(sh, st["a"])
            except (AttributeError, IndexError, TypeError):
                pass
    return g


def title_runs(paras, exact=False):
    """プレースホルダーに入れるラン。書式はテンプレートに任せ、色だけを写す（強調の色など）。
    最初のランより小さい文字（タイトルの横の <small> など）は、大きさと太さも写し、前に空白を1つ入れる。"""
    if not paras:
        return None
    out = []
    base = max((r["size"] for runs in paras for r in runs), default=0)
    for i, runs in enumerate(paras):
        if i:
            out.append(("\n",))
        prev_small = False
        for r in runs:
            opt = {"color": color(r["col"]["c"])} if r["col"]["c"] not in ("000000", "1A1A1A") else {}
            small = r["size"] < base * 0.9
            if small or exact:
                opt.update(size=r["size"], b=r["b"])
                if small and not exact and not r.get("baseline") and not prev_small and out and out[-1][0] != "\n" and not r["text"].startswith(" "):
                    out.append((" ", {"size": r["size"]}))
            if r.get("baseline"):
                opt["baseline"] = r["baseline"]
            prev_small = small
            out.append((r["text"], opt))
    return out


def fit_to_page(prs):
    """文字の箱は PowerPoint の字幅に合わせて少し広げて置くので、ページの右端を超えた分だけ戻す。"""
    for s in prs.slides:
        for z in s.shapes:
            if z.shape_type == 17 and z.left is not None and z.left + z.width > prs.slide_width and z.left < prs.slide_width:
                z.width = prs.slide_width - z.left


def set_placeholder(ph, paras):
    tf = ph.text_frame
    tf.text = ""
    p = tf.paragraphs[0]
    for item in paras:
        if item[0] == "\n":
            p = tf.add_paragraph(); continue
        r = p.add_run(); r.text = item[0]
        if item[1].get("color") is not None:
            dp._color(r.font.color, item[1]["color"])
        if item[1].get("size"):
            r.font.size = Pt(item[1]["size"] * 0.75)   # 測った大きさは px
        if "b" in item[1]:
            r.font.bold = item[1]["b"]
        if item[1].get("baseline"):
            r._r.get_or_add_rPr().set("baseline", str(item[1]["baseline"]))


def build(data, pages, srv, shots, tmp, custom):
    deck = dp.Deck(data["theme"])
    tw, th = round(deck.prs.slide_width / dp.PX), round(deck.prs.slide_height / dp.PX)
    if abs(tw - srv.size[0]) > 1 or abs(th - srv.size[1]) > 1:
        sys.exit(f"テーマのページの大きさ（{srv.size[0]}x{srv.size[1]}）と template.pptx の大きさ（{tw}x{th}）が違う。tokens.css の --w と --h をテンプレートに合わせる")
    first = data["slides"][pages[0] - 1]["n"] if pages else "1"
    deck.first_slide_number(int(first) if first.isdigit() else 1)  # ページ番号を HTML にそろえる（テンプレートは 0 始まりのことがある）
    report = []
    for n in pages:
        sd = data["slides"][n - 1]
        layout = sd["kind"]
        title, lead = title_runs(sd["title"]), title_runs(sd["lead"], exact=layout == "cover")
        # section の data-pptx-layout があれば、テーマの対応表より優先してそのレイアウトを使う
        s = deck.add_slide(sd.get("layout") or layout, title=None if layout == "blank" else "", lead="x" if lead else None,
                           notes=sd.get("narr") or None)  # ナレーションはノートに入れる
        sl = s.slide
        if title and sl.shapes.title is not None:
            set_placeholder(sl.shapes.title, title)
        if lead:
            ph = next((p for p in sl.placeholders if p.placeholder_format.idx == 1), None)
            if ph is not None:
                set_placeholder(ph, lead)
                if layout == "cover" and sd.get("leadBox"):
                    box = sd["leadBox"]
                    ph.left, ph.top, ph.width, ph.height = (dp.px(box[k]) for k in ("x", "y", "w", "h"))
                    tf = ph.text_frame
                    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
                    tf.vertical_anchor = dp.ANCHOR["top"]
        if not title and sl.shapes.title is not None and layout == "blank":
            sl.shapes.title._element.getparent().remove(sl.shapes.title._element)
        notes, placed = [], set()
        mod = custom / f"p{n:02d}.py" if custom else None
        if mod and mod.exists():
            spec = importlib.util.spec_from_file_location(f"p{n:02d}", mod)
            m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
            m.build(s, sd)
            notes.append(f"手で作ったページ（{mod.name}）")
        else:
            # 箱の中身が文字だけ（1つ、または縦に並んだ箇条書きなど）なら、箱の図形に直接書く（テキストボックスを重ねない）
            inner = {}
            for it in sd["items"]:
                for b in it.get("in") or []:
                    inner.setdefault(b, []).append(it)
            merged, into = set(), {}
            for it in sd["items"]:
                kids = inner.get(it.get("bid"), []) if it["t"] == "box" else []
                ks = mergeable_group(it, kids) if kids else None
                if ks:  # ks は記号を読み替えた写しなので、置かずに飛ばすのは元の中身すべて
                    into[id(it)] = ks; merged.update(id(k) for k in kids)
            for it in sd["items"]:
                t = it["t"]
                if id(it) in merged:
                    continue
                if t == "tbl":  # 表は HTML の順番の位置に置く（表を載せたカードの塗りの上に来るように。2026-11-15）
                    tb = data.get("tables", [])
                    if 0 <= it["ti"] < len(tb) and tb[it["ti"]]["slide"] == n - 1:
                        ptable.add_table(sl, tb[it["ti"]], bottom=False)
                        placed.add(it["ti"])
                        notes.append(f"表を PowerPoint の表にした（{len(tb[it['ti']]['rows'])}行 × {len(tb[it['ti']]['xs'])}列）")
                elif t == "box":
                    main = put_box(s, it, notes)
                    if id(it) in into:
                        text_into(main, it, into[id(it)])
                elif t == "tri":
                    sh = s.triangle(it["x"], it["y"], it["w"], it["h"], direction=it["dir"], fill=color(it["fill"]["c"]))
                    if it["fill"]["a"] * it.get("op", 1) < 0.999:
                        dp.fill_alpha(sh, it["fill"]["a"] * it.get("op", 1))
                elif t == "text":
                    put_text(s, it)
                elif t == "mask":
                    png = crop(shots, n, it, tmp)
                    try:
                        svg = srv.get(it["url"]).decode("utf-8", "replace")
                    except OSError:
                        svg = None
                    if svg and png:
                        svg = dp._color_svg(svg.replace('fill="currentColor" ', "", 1), it["fill"]["c"])
                        put_svg(s, dict(it, svg=svg, name=Path(urlparse(it["url"]).path).stem), png)
                    elif png:
                        s.picture(png, it["x"], it["y"], it["w"], it["h"], alt="icon")
                    else:
                        notes.append(f"アイコンを読み込めなかった: {it['url']}")
                elif t in ("svg", "raster", "img"):
                    png = crop(shots, n, it, tmp)
                    if t == "svg":
                        if it.get("shapes"):
                            put_svg_shapes(s, it)
                        elif png:
                            put_svg(s, it, png)
                    elif t == "img":
                        src = it["src"]
                        try:
                            raw = srv.get(src) if src.startswith(srv.base + "/") else None  # 一時的なサーバーの画像だけ（外のサイトには取りに行かない）
                        except OSError:
                            raw = None
                        if raw and (src.lower().split("?")[0].endswith(".svg") or raw.lstrip()[:5] in (b"<?xml", b"<svg ")):
                            if png:
                                put_svg(s, dict(it, svg=raw.decode("utf-8", "replace"), name=Path(urlparse(src).path).stem), png)
                        elif raw:
                            pic = s.shapes.add_picture(io.BytesIO(raw), dp.px(it["x"]), dp.px(it["y"]), dp.px(it["w"]), dp.px(it["h"]))
                            pic._element.nvPicPr.cNvPr.set("descr", Path(urlparse(src).path).stem)
                        elif png:
                            s.picture(png, it["x"], it["y"], it["w"], it["h"])
                    elif png:
                        s.picture(png, it["x"], it["y"], it["w"], it["h"], alt=it.get("why"))
                        notes.append(f"画像にした: {it.get('why')}")
        for i, t in enumerate(data.get("tables", [])):  # 本文の表は PowerPoint の表にする（pptx/ptable.py）。順番の印がなかった表は一番下に置く
            if t["slide"] == n - 1 and i not in placed:
                ptable.add_table(sl, t)
                notes.append(f"表を PowerPoint の表にした（{len(t['rows'])}行 × {len(t['xs'])}列）")
        if sd["stage"] and sd["stage"] != "作り込み":
            notes.append(f"段階が「{sd['stage']}」")
        if sd["variant"]:
            notes.append(f"選んでいない案（{sd['variant']}）")
        notes += sd.get("warn", [])
        report.append((n, sd["n"], notes))
    return deck, report


def compare(pptx, srv, pages, folder, tmp):
    """PowerPoint で描いた画像と HTML の画像を左右に並べる（左が HTML、右が PPTX）。"""
    from PIL import Image
    from render import render
    folder.mkdir(parents=True, exist_ok=True)
    pw, ph = srv.size
    pngs = render(pptx, Path(tmp) / "render", size=(pw, ph))
    html_shots = screenshots(srv, pages, tmp, scale=1)
    outs = []
    for i, n in enumerate(pages):
        a = html_shots.get(n)
        b = Image.open(pngs[i]).convert("RGB").resize((pw, ph))
        img = Image.new("RGB", (pw * 2 + 16, ph), "#888888")
        if a is not None:
            img.paste(a, (0, 0))
        img.paste(b, (pw + 16, 0))
        out = folder / f"cmp-{n:02d}.png"
        img.save(out); outs.append(out)
    return outs


def after_export(out):
    """テーマの pptx.json の "after_export" に書いたスクリプト（テーマのフォルダからの相対パス）を、書き出した PPTX に掛ける。
    テーマの差し込み口（SLD-025。2026-11-17）。会社のテンプレートに合わせた最後の調整（ロゴの差し替え、独自のタグなど）に使う。
    - 動かすのは、手元の置き場所と会社のライブラリのテーマだけ。スキルに付属のテーマや、ほかの場所のテーマでは動かさない
    - 別のプログラムとして `<Python> <スクリプト> <一時的な PPTX>` で呼ぶ（作業フォルダはテーマのフォルダ）。終了コード 0 のときだけ結果で置き換える
    - 掛けたあとに、人や会社の情報が戻っていないかを点検する（pptx/check_clean.py）
    返り値は、画面に出す行の並び。"""
    try:
        cfg = json.loads((dp.THEME_DIR / "pptx.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    name = cfg.get("after_export")
    if not name:
        return []
    script = (dp.THEME_DIR / name).resolve()
    # 手元の置き場所のテーマ、全社のテーマ、自分が共有したテーマだけ（ほかの人のフォルダのスクリプトは自動では動かさない）
    lib, me = library_root(), my_id()
    allowed = [(SHARED / "themes").resolve()]
    if lib:
        allowed.append((lib / "全社" / "テーマ").resolve())
        if me:
            allowed.append((lib / "個人" / me / "テーマ").resolve())
    if not any(under(script, r) for r in allowed) or not under(script, dp.THEME_DIR.resolve()):
        return [f"書き出しの後の調整（{name}）は動かさなかった: 手元の置き場所、全社、自分のテーマのフォルダの中のスクリプトだけを動かす"]
    if not script.is_file():
        return [f"書き出しの後の調整がない: {script}"]
    tmp = out.with_name(out.stem + ".調整中" + out.suffix)
    shutil.copyfile(out, tmp)
    try:
        r = subprocess.run([sys.executable, str(script), str(tmp)], cwd=str(dp.THEME_DIR), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=300)
    except subprocess.TimeoutExpired:
        tmp.unlink(missing_ok=True)
        return [f"書き出しの後の調整（{name}）が 300 秒で終わらなかった。調整の前の PPTX を残した"]
    lines = [l for l in (r.stdout + r.stderr).splitlines() if l.strip()]
    if r.returncode != 0:
        tmp.unlink(missing_ok=True)
        return [f"書き出しの後の調整（{name}）が失敗した（終了コード {r.returncode}）。調整の前の PPTX を残した"] + ["  " + l for l in lines[-10:]]
    os.replace(tmp, out)
    out_lines = [f"書き出しの後の調整（{name}）を掛けた"] + ["  " + l for l in lines[-10:]]
    out_lines += [f"  注意: 調整の後に残った情報: {x}" for x in check_clean(out)]
    return out_lines


def main():
    for st in (sys.stdout, sys.stderr):
        st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("deck")
    ap.add_argument("--out")
    ap.add_argument("--pages", help="書き出すページ（1始まりの通し番号）。例 3,5-7。既定はすべて")
    ap.add_argument("--compare", help="HTML と PPTX を並べた画像を作るフォルダ（PowerPoint が要る）")
    ap.add_argument("--custom", help="手で作るページの pNN.py を置いたフォルダ")
    ap.add_argument("--material", action="store_true", help="素材ページ（data-role=\"素材\"）も書き出す")
    ap.add_argument("--no-after", action="store_true", help="テーマの書き出しの後の調整（pptx.json の after_export）を掛けない")
    ap.add_argument("--author", default="", help="作成者と最終更新者に入れる名前。既定は空（テンプレートの名前も残さない）")
    a = ap.parse_args()
    deck = Path(a.deck).resolve()
    out = Path(a.out).resolve() if a.out else deck.with_suffix(".pptx")
    srv = Server(deck, a.material)
    tmp = tempfile.mkdtemp()
    try:
        data = extract(srv)
        pages = parse_pages(a.pages, len(data["slides"]))
        need = [n for n in pages if any(it["t"] in ("svg", "raster", "img", "mask") for it in data["slides"][n - 1]["items"])]
        shots = screenshots(srv, need, tmp) if need else {}
        pres, report = build(data, pages, srv, shots, tmp, Path(a.custom).resolve() if a.custom else None)
        out.parent.mkdir(parents=True, exist_ok=True)
        fit_to_page(pres.prs)
        pres.save(str(out), author=a.author)   # 保存の前に、テンプレートから引き継いだ作成者、変更履歴などを消す（deck_pptx.scrub）
        after = [] if a.no_after else after_export(out)
        print(out)
        print(f"テーマ: {dp.THEME_DIR.name}、{len(pages)} 枚")
        for x in after:
            print(x)
        for i, (n, label, notes) in enumerate(report, 1):
            if notes:
                print(f"== {label}（PPTX の {i} 枚目）")
                for x in notes:
                    print("  " + x)
        if a.compare:
            for p in compare(out, srv, pages, Path(a.compare).resolve(), tmp):
                print(p)
    finally:
        srv.close()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
