"""多角形の頂点が PowerPoint の既定の図形（矢印、矢羽、ひし形、台形、三角、平行四辺形、六角形など）の形に合うかを見て、置き方を返す。

形と調整値の決まりは、ECMA-376 Part 1 の図形の定義（presetShapeDefinitions.xml）に合わせてある。

export_pptx.py が、clip-path: polygon(...) の箱と、SVG を分解した多角形に使う。合えば既定の図形として置き、
PowerPoint で調整ハンドルが使えるようにする。合わなければ None を返し、呼ぶ側はフリーフォームで置く。

match(pts, hint=None) の戻り値は dict:
    shape  図形の名前（deck_pptx.SHAPES の名前か、PowerPoint の prst の名前）
    x, y, w, h  図形の枠（回す前。px）
    adj    調整値（0〜1 の比のリスト。deck_pptx.Slide.rect の adj にそのまま渡す）
    rot    回転（度）
    flipH, flipV  左右、上下の反転
hint は HTML の data-pptx-shape の値（deck_pptx.SHAPES の名前か prst の名前）。指定すると、その図形だけを、ゆるめの許容で探す。
"""
import math

TOL = 1.5        # 頂点のずれの許容（px）
TOL_HINT = 6.0   # data-pptx-shape で形を指定したときの許容（px）

# 向きの変換。点を (W, H) の枠の左上を原点にした座標で受け、「右向き」に直した座標と、直した枠の幅と高さを返す
#   id  そのまま。右向き
#   mx  左右を反転。左向きのものが右向きになる
#   tr  縦横を入れ替え。下向きのものが右向きになる
#   trm 縦横を入れ替えて左右を反転。上向きのものが右向きになる
#   my  上下を反転（台形と三角の向きに使う）
ORIENT = {
    "id": lambda x, y, W, H: (x, y),
    "mx": lambda x, y, W, H: (W - x, y),
    "tr": lambda x, y, W, H: (y, x),
    "trm": lambda x, y, W, H: (H - y, x),
    "my": lambda x, y, W, H: (x, H - y),
    "mxy": lambda x, y, W, H: (W - x, H - y),
}


def _dims(o, W, H):
    return (H, W) if o in ("tr", "trm") else (W, H)


def clean(pts, eps=0.3):
    """重なった点と、一直線の途中の点を落とす。閉じた多角形として扱う。"""
    out = []
    for p in pts:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > eps:
            out.append((float(p[0]), float(p[1])))
    if len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= eps:
        out.pop()
    changed = True
    while changed and len(out) > 3:
        changed = False
        for i in range(len(out)):
            a, b, c = out[i - 1], out[i], out[(i + 1) % len(out)]
            L = math.hypot(c[0] - a[0], c[1] - a[1]) or 1
            d = abs((c[0] - a[0]) * (a[1] - b[1]) - (a[0] - b[0]) * (c[1] - a[1])) / L
            between = min(a[0], c[0]) - eps <= b[0] <= max(a[0], c[0]) + eps and min(a[1], c[1]) - eps <= b[1] <= max(a[1], c[1]) + eps
            if d <= eps and between:
                out.pop(i)
                changed = True
                break
    return out


def same(a, b, tol):
    """2つの閉じた多角形が、始点と回る向きを問わずに同じ頂点の並びか。"""
    n = len(a)
    if n != len(b) or n < 3:
        return False
    for seq in (b, b[::-1]):
        for s in range(n):
            if all(math.hypot(a[i][0] - seq[(i + s) % n][0], a[i][1] - seq[(i + s) % n][1]) <= tol for i in range(n)):
                return True
    return False


def _near(v, t, tol):
    return abs(v - t) <= tol


# 右向きの形。q は右向きに直した点、(w, h) は直した枠。合えば (形の点, 調整値に使う値) を返す
def _right_arrow(q, w, h, tol):
    if len(q) != 7:
        return None
    top = [x for x, y in q if _near(y, 0, tol)]
    left = [y for x, y in q if _near(x, 0, tol)]
    if len(top) != 1 or len(left) != 2:
        return None
    x1, y1, y2 = top[0], min(left), max(left)
    shape = [(0, y1), (x1, y1), (x1, 0), (w, h / 2), (x1, h), (x1, y2), (0, y2)]
    return shape, {"shaft": y2 - y1, "head": w - x1}


def _lr_arrow(q, w, h, tol):
    if len(q) != 10:
        return None
    top = sorted(x for x, y in q if _near(y, 0, tol))
    if len(top) != 2:
        return None
    hd = (top[0] + (w - top[1])) / 2
    mid = [y for x, y in q if not _near(y, 0, tol) and not _near(y, h, tol) and not _near(y, h / 2, tol)]
    if len(mid) != 4:
        return None
    y1, y2 = min(mid), max(mid)
    shape = [(0, h / 2), (hd, 0), (hd, y1), (w - hd, y1), (w - hd, 0), (w, h / 2), (w - hd, h), (w - hd, y2), (hd, y2), (hd, h)]
    return shape, {"shaft": y2 - y1, "head": hd}


def _point(q, w, h, tol, notch):
    if len(q) != (6 if notch else 5):
        return None
    top = [x for x, y in q if _near(y, 0, tol)]
    if not top:
        return None
    d = w - max(top)
    shape = [(0, 0), (w - d, 0), (w, h / 2), (w - d, h), (0, h)] + ([(d, h / 2)] if notch else [])
    return shape, {"depth": d}


def _triangle(q, w, h, tol):  # 右向きの二等辺三角
    if len(q) != 3:
        return None
    return [(0, 0), (w, h / 2), (0, h)], {}


def _diamond(q, w, h, tol):
    if len(q) != 4:
        return None
    return [(w / 2, 0), (w, h / 2), (w / 2, h), (0, h / 2)], {}


def _trapezoid(q, w, h, tol):  # 上辺が短い
    if len(q) != 4:
        return None
    top = [x for x, y in q if _near(y, 0, tol)]
    if len(top) != 2:
        return None
    i = (min(top) + (w - max(top))) / 2
    if i <= tol or i >= w / 2 - tol:
        return None
    return [(0, h), (i, 0), (w - i, 0), (w, h)], {"inset": i}


def _rt_triangle(q, w, h, tol):  # 直角が左下
    if len(q) != 3:
        return None
    return [(0, h), (0, 0), (w, h)], {}


def _parallelogram(q, w, h, tol):  # 上辺が右にずれる（／の傾き）
    if len(q) != 4:
        return None
    top = [x for x, y in q if _near(y, 0, tol)]
    if len(top) != 2:
        return None
    x2 = min(top)
    if x2 <= tol or x2 >= w - tol:
        return None
    return [(0, h), (x2, 0), (w, 0), (w - x2, h)], {"inset": x2}


def _hexagon(q, w, h, tol):  # 左右がとがる
    if len(q) != 6:
        return None
    top = [x for x, y in q if _near(y, 0, tol)]
    if len(top) != 2:
        return None
    x1 = min(top)
    return [(0, h / 2), (x1, 0), (w - x1, 0), (w, h / 2), (w - x1, h), (x1, h)], {"inset": x1}


def _octagon(q, w, h, tol):  # 4つの角を同じ長さで切る
    if len(q) != 8:
        return None
    top = [x for x, y in q if _near(y, 0, tol)]
    if len(top) != 2:
        return None
    a = min(top)
    return [(0, a), (a, 0), (w - a, 0), (w, a), (w, h - a), (w - a, h), (a, h), (0, h - a)], {"inset": a}


def _plus(q, w, h, tol):  # 十字。縦と横の棒の、外からの食い込みが同じ
    if len(q) != 12:
        return None
    top = [x for x, y in q if _near(y, 0, tol)]
    if len(top) != 2:
        return None
    a = min(top)
    return [(0, a), (a, a), (a, 0), (w - a, 0), (w - a, a), (w, a), (w, h - a), (w - a, h - a), (w - a, h), (a, h),
            (a, h - a), (0, h - a)], {"inset": a}


def _notched_arrow(q, w, h, tol):  # 尾に切り欠きのある右向きの矢印。切り欠きの深さは、軸の太さと頭の長さで決まる
    if len(q) != 8:
        return None
    top = [x for x, y in q if _near(y, 0, tol)]
    left = [y for x, y in q if _near(x, 0, tol)]
    if len(top) != 1 or len(left) != 2:
        return None
    x2, y1, y2 = top[0], min(left), max(left)
    x1 = (y2 - y1) * (w - x2) / h
    shape = [(0, y1), (x2, y1), (x2, 0), (w, h / 2), (x2, h), (x2, y2), (0, y2), (x1, h / 2)]
    return shape, {"shaft": y2 - y1, "head": w - x2}


def _manual_input(q, w, h, tol):  # フローチャートの手操作入力。左上が高さの 1/5 だけ下がる
    if len(q) != 4:
        return None
    return [(0, h / 5), (w, 0), (w, h), (0, h)], {}


# (形を見る関数, 試す向きと、向きごとの図形の名前)。名前は deck_pptx.SHAPES の名前か prst の名前
KINDS = [
    (_right_arrow, {"id": "right_arrow", "mx": "left_arrow", "tr": "down_arrow", "trm": "up_arrow"}),
    (_lr_arrow, {"id": "left_right_arrow", "tr": "up_down_arrow"}),
    (_notched_arrow, {o: "notchedRightArrow" for o in ("id", "mx", "tr", "trm")}),
    (lambda q, w, h, t: _point(q, w, h, t, False), {o: "pentagon" for o in ("id", "mx", "tr", "trm")}),
    (lambda q, w, h, t: _point(q, w, h, t, True), {o: "chevron" for o in ("id", "mx", "tr", "trm")}),
    (_triangle, {o: "triangle" for o in ("id", "mx", "tr", "trm")}),
    (_rt_triangle, {o: "rtTriangle" for o in ("id", "mx", "my", "mxy")}),
    (_diamond, {"id": "diamond"}),
    (_trapezoid, {"id": "trapezoid", "my": "trapezoid"}),
    (_parallelogram, {"id": "parallelogram", "mx": "parallelogram"}),
    (_manual_input, {"id": "flowChartManualInput"}),
    (_hexagon, {"id": "hexagon", "tr": "hexagon"}),
    (_octagon, {"id": "octagon"}),
    (_plus, {"id": "plus"}),
]

# deck_pptx.SHAPES の名前と prst の名前の対応（hint をどちらで書いてもよいように）。同じ形の別名も同じものとして扱う
PRST = {"right_arrow": "rightArrow", "left_arrow": "leftArrow", "up_arrow": "upArrow", "down_arrow": "downArrow",
        "left_right_arrow": "leftRightArrow", "up_down_arrow": "upDownArrow", "pentagon": "homePlate",
        "flowChartDecision": "diamond", "flowChartProcess": "rect"}


def prst(name):
    return PRST.get(name, name)


# 右向きの形を、元の向きにするのに要る回転（度）。180 は反転で表す
TURN = {"id": 0, "mx": 180, "tr": 90, "trm": 270}


def _place(name, o, info, L, T, W, H):
    """右向きで見つけた形を、元の向きの PowerPoint の図形の置き方にする。"""
    ss = min(W, H)
    w2, h2 = _dims(o, W, H)   # 右向きに直した枠
    r = {"shape": name, "x": L, "y": T, "w": W, "h": H, "adj": [], "rot": 0, "flipH": False, "flipV": False}
    if name.endswith("arrow") or name == "notchedRightArrow":
        # 軸の太さは、矢の向きと直角の辺で割る。頭の長さは短いほうの辺で割る（PowerPoint の矢印の決まり）
        r["adj"] = [info["shaft"] / h2, info["head"] / ss]
    elif name in ("pentagon", "chevron"):
        r["adj"] = [info["depth"] / ss]
    elif name in ("trapezoid", "parallelogram", "hexagon", "octagon", "plus"):
        r["adj"] = [info["inset"] / ss]
    if name == "trapezoid":
        r["flipV"] = o == "my"
    if name == "parallelogram":
        r["flipH"] = o == "mx"
    if name == "rtTriangle":
        r["flipH"], r["flipV"] = o in ("mx", "mxy"), o in ("my", "mxy")
    rot = 0
    if name in ("pentagon", "chevron", "notchedRightArrow", "hexagon"):
        # PowerPoint の矢羽と切り欠きの矢印は右向き。左向きは左右の反転、上下向きは枠の縦横を入れ替えて回す
        rot = TURN[o]
        if rot == 180:
            r["flipH"], rot = True, 0
    elif name == "triangle":
        # PowerPoint の三角は上向き。右向きにするには 90 度回す
        rot = (90 + TURN[o]) % 360
        if rot == 180:
            r["flipV"], rot = True, 0
    if rot in (90, 270):
        cx, cy = L + W / 2, T + H / 2
        r.update(x=cx - H / 2, y=cy - W / 2, w=H, h=W)
    r["rot"] = rot
    return r


def match(pts, hint=None):
    """多角形 pts（ページの px の点のリスト）に合う既定の図形の置き方。合わなければ None。"""
    if hint == "freeform":
        return None
    q0 = clean(pts)
    if len(q0) < 3:
        return None
    xs, ys = [p[0] for p in q0], [p[1] for p in q0]
    L, T, W, H = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    if W < 2 or H < 2:
        return None
    tol = TOL_HINT if hint else TOL
    loc = [(x - L, y - T) for x, y in q0]
    for fn, names in KINDS:
        for o, name in names.items():
            if hint and prst(name) != prst(hint):
                continue
            w2, h2 = _dims(o, W, H)
            q = [ORIENT[o](x, y, W, H) for x, y in loc]
            got = fn(q, w2, h2, tol)
            if not got or not same(q, got[0], tol):
                continue
            r = _place(name, o, got[1], L, T, W, H)
            if hint:
                r["shape"] = hint   # 同じ形の別名（flowChartDecision など）で指定されたら、その名前で置く
            return r
    return None


def connector(pts):
    """縦と横の線だけでできた折れ線（2つか3つの区間）が、カギ線のコネクタ（bentConnector2、bentConnector3）の形に
    合えば、置き方を返す。始点と終点の向きも合わせる。合わなければ None。
    戻り値の dict: shape、x、y、w、h、rot、flipH、flipV、adj（bentConnector3 の折れる位置の比）、rev（点の並びが逆向きか）"""
    q0 = clean(pts) if len(pts) > 2 else None
    if not q0 or len(q0) not in (3, 4):
        return None
    # clean は閉じた多角形として間引くので、端の点が落ちていないかを確かめる
    if q0[0] != tuple(map(float, pts[0])) or q0[-1] != tuple(map(float, pts[-1])):
        return None
    xs, ys = [p[0] for p in q0], [p[1] for p in q0]
    L, T, W, H = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    if W < 1 or H < 1:
        return None
    cx, cy = L + W / 2, T + H / 2
    for rot in (0, 90):
        w, h = (W, H) if rot == 0 else (H, W)
        for fh in (False, True):
            for fv in (False, True):
                # 画面の点を、図形の中の座標（反転と回転の前）に戻す
                loc = []
                for x, y in q0:
                    dx, dy = x - cx, y - cy
                    if rot == 90:
                        dx, dy = dy, -dx
                    if fh:
                        dx = -dx
                    if fv:
                        dy = -dy
                    loc.append((dx + w / 2, dy + h / 2))
                for rev in (False, True):
                    q = loc[::-1] if rev else loc
                    if len(q) == 3:
                        want, shape, adj = [(0, 0), (w, 0), (w, h)], "bentConnector2", []
                    else:
                        a = q[1][0]
                        want, shape, adj = [(0, 0), (a, 0), (a, h), (w, h)], "bentConnector3", [a / w]
                    if all(math.hypot(p[0] - t[0], p[1] - t[1]) <= TOL for p, t in zip(q, want)):
                        return {"shape": shape, "x": cx - w / 2, "y": cy - h / 2, "w": w, "h": h, "rot": rot,
                                "flipH": fh, "flipV": fv, "adj": adj, "rev": rev}
    return None


def bbox(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
