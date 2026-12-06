/* データから図を描く小さな道具。
   ページには data-chart とデータ（JSON）だけを書き、図の座標は書かない。数を直せば図も直る。
     <div class="chart" data-chart="waterfall" style="width:840px;height:420px">
       <script type="application/json">{ ... }</script>
     </div>
   - 大きさは置いた箱（style の width と height）で決まる。図はその中に SVG で描く
   - 色と文字の大きさは library/kit.css の .chart のクラス（library/parts.css を使うスライドでは、そのファイルの .chart のクラス）が持つ（テーマの変数で書く）。ここでは座標だけを計算する
   - PPTX の書き出しは、描いた SVG を PowerPoint の図形に分解して置く（pptx/extract.js）
   - 型の一覧は Charts.types。棒、割合、折れ線の見本は library/部品/部品.html の「グラフ」、そのほかは旧部品の見本にある
   deck.js が、ページに data-chart があるときだけ読み込む。 */
(function () {
  'use strict';
  var NS = 'http://www.w3.org/2000/svg';

  // ---- 小さな道具 ----
  function el(tag, attrs, parent, text) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) if (attrs[k] !== undefined && attrs[k] !== null) e.setAttribute(k, attrs[k]);
    if (text !== undefined) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  function r1(v) { return Math.round(v * 10) / 10; }
  // 文字。"\n" で改行（行の高さは lh）。中央の y に合わせて行を上下に振り分ける
  function text(parent, x, y, s, cls, anchor, lh) {
    var lines = String(s).split('\n'), y0 = y - (lines.length - 1) * (lh || 15) / 2;
    lines.forEach(function (ln, i) {
      el('text', { x: r1(x), y: r1(y0 + i * (lh || 15)), 'text-anchor': anchor || 'middle', 'dominant-baseline': 'central', 'class': cls }, parent, ln);
    });
  }
  function fmt(v, d) {
    var n = Number(v);
    if (!isFinite(n)) return String(v);
    var s = n.toLocaleString('ja-JP', { minimumFractionDigits: d === undefined ? 0 : d, maximumFractionDigits: d === undefined ? 1 : d });
    return s.replace('-', '−');
  }
  // 目盛り: 0 から max までを、3〜6本のきりのよい間隔に分ける（core/デザイン制約.md の図13）
  function ticks(max, min, most, keep) {
    most = Math.max(3, Math.min(6, most || 6));
    min = keep ? min : Math.min(0, min || 0);   // keep: 0 を含めず、min から目盛りを取る（年など）
    var span = max - min || 1, best = null;
    [1, 2, 2.5, 5, 10].forEach(function (m) {
      var p = Math.pow(10, Math.floor(Math.log10(span / 4)));
      var step = m * p, n = Math.ceil(max / step) - Math.floor(min / step);
      if (n >= 2 && n <= most && (!best || n > best.n)) best = { step: step, n: n };
    });
    if (!best) { var p2 = Math.pow(10, Math.floor(Math.log10(span))); best = { step: p2 / 2 }; }
    var lo = Math.floor(min / best.step) * best.step, hi = Math.ceil(max / best.step) * best.step, out = [];
    for (var t = lo; t <= hi + 1e-9; t += best.step) out.push(r1(t * 1000) / 1000);
    return out;
  }

  // ---- 滝グラフ（Q10） ----
  // データ:
  //  names:   項目の名前の並び（上に1回だけ出す。"\n" で改行）
  //  rows:    指標ごとの行。{ label, unit, values: [...], target?, start? } を上から並べる（2つ以上なら上下に重ね、項目名を共有する）
  //           values は項目ごとの増減（負の値は減る向き）。start があれば最初に「始点」の棒を置く
  //  total:   合計の棒の名前（既定「合計」。false で出さない）
  //  target:  目標の棒の名前（既定「目標」。行に target があるときだけ出る）
  //  focus:   強調する項目。"max"（行ごとに一番大きい項目。既定）、項目の番号（0 から）、"none"
  //  startName: 始点の棒の名前（既定「現状」）
  function waterfall(box, d) {
    var W = box._cw, H = box._ch;
    var rows = d.rows || [], names = d.names || [];
    var hasStart = rows.some(function (r) { return r.start !== undefined; });
    var hasTarget = rows.some(function (r) { return r.target !== undefined; });
    var cols = (hasStart ? [{ k: 'start', name: d.startName || '現状' }] : [])
      .concat(names.map(function (n, i) { return { k: 'item', i: i, name: n }; }))
      .concat(d.total === false ? [] : [{ k: 'total', name: d.total || '合計' }])
      .concat(hasTarget ? [{ k: 'target', name: d.target || '目標' }] : []);
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'class': 'chart-svg' });
    var labW = rows.length > 1 || rows[0] && rows[0].label ? 84 : 0, axW = 40, headH = 50, gap = 30;
    var x0 = labW + axW, cw = (W - x0) / cols.length, bw = Math.min(cw * 0.62, 64);
    var rowH = (H - headH - gap * (rows.length - 1)) / Math.max(rows.length, 1);
    // 項目名（上に1回だけ）
    cols.forEach(function (c, j) {
      var cx = x0 + cw * j + cw / 2;
      var nl = String(c.name).split('\n').length;
      text(svg, cx, 27 - (nl - 1) * 9, c.name, 'c-hd', 'middle', 18);   // 下線の上に、間を空けてそろえる（文字の下端と線の間が 6px ほど）
      el('line', { x1: r1(cx - cw / 2 + 6), y1: 42, x2: r1(cx + cw / 2 - 6), y2: 42, 'class': 'c-hdl' }, svg);
    });
    rows.forEach(function (row, ri) {
      var top = headH + ri * (rowH + gap) + (row.target !== undefined ? 26 : 10), bot = headH + ri * (rowH + gap) + rowH - 4;   // 目標との差の言葉の場所を上に空ける
      var vals = row.values || [], cum = row.start || 0, path = [], lo = Math.min(0, cum), hi = Math.max(0, cum);
      vals.forEach(function (v) { var a = cum; cum += v; path.push([a, cum]); lo = Math.min(lo, cum); hi = Math.max(hi, cum); });
      if (row.target !== undefined) hi = Math.max(hi, row.target);
      var tk = ticks(hi, lo, Math.floor((bot - top) / 26)), vmin = tk[0], vmax = tk[tk.length - 1];
      var Y = function (v) { return bot - (v - vmin) / (vmax - vmin) * (bot - top); };
      // 行の名前（左の札）
      if (labW) {
        el('rect', { x: 0, y: r1(top), width: labW - 12, height: r1(bot - top), 'class': 'c-rl' }, svg);
        text(svg, (labW - 12) / 2, (top + bot) / 2 - (row.unit ? 9 : 0), row.label || '', 'c-rlt');
        if (row.unit) text(svg, (labW - 12) / 2, (top + bot) / 2 + 11, '（' + row.unit + '）', 'c-rlu');
      }
      // 目盛りと補助線
      tk.forEach(function (t) {
        if (t !== 0) el('line', { x1: x0, y1: r1(Y(t)), x2: W, y2: r1(Y(t)), 'class': 'c-gd' }, svg);
        text(svg, x0 - 8, Y(t), fmt(t), 'c-tick', 'end');
      });
      el('line', { x1: x0, y1: r1(Y(0)), x2: W, y2: r1(Y(0)), 'class': 'c-ax' }, svg);
      // 強調する項目
      var fi = -1;
      if (d.focus === undefined || d.focus === 'max') { var m = -Infinity; vals.forEach(function (v, i) { if (Math.abs(v) > m) { m = Math.abs(v); fi = i; } }); }
      else if (typeof d.focus === 'number') fi = d.focus;
      var prevTop = null, prevX = null;
      function bar(j, a, b, cls, label, lcls) {
        var cx = x0 + cw * j + cw / 2, y1 = Y(Math.max(a, b)), y2 = Y(Math.min(a, b)), h = y2 - y1;
        // 前の棒の端から、この棒の始まりまでを破線でつなぐ
        if (prevTop !== null) el('line', { x1: r1(prevX), y1: r1(prevTop), x2: r1(cx - bw / 2), y2: r1(prevTop), 'class': 'c-con' }, svg);   // 前の棒の端の高さで、水平につなぐ
        if (h < 0.5) {  // 0 の項目は、つなぎの線の上に「0」と書く
          text(svg, cx, Y(a), label, 'c-val', 'middle');
        } else {
          el('rect', { x: r1(cx - bw / 2), y: r1(y1), width: r1(bw), height: r1(h), 'class': cls }, svg);
          if (h >= 22) text(svg, cx, (y1 + y2) / 2, label, lcls || 'c-in');
          else text(svg, cx, b >= a ? y1 - 10 : y2 + 10, label, 'c-val');
        }
        prevTop = Y(b); prevX = cx + bw / 2;
        return { cx: cx, y1: y1, y2: y2 };
      }
      var j = 0;
      if (hasStart) { bar(j, 0, row.start || 0, 'c-tot', fmt(row.start || 0), 'c-in k'); j++; }
      path.forEach(function (p, i) {
        var v = p[1] - p[0];
        bar(j, p[0], p[1], 'c-bar' + (i === fi ? ' on' : '') + (v < 0 ? ' neg' : ''), fmt(v), i === fi ? null : (v < 0 ? 'c-in dk' : 'c-in k'));   // 強調色の面の上は c-in、灰色の面の上は c-in k
        j++;
      });
      var tot = null;
      if (d.total !== false) { tot = bar(j, 0, cum, 'c-tot', fmt(cum), 'c-in k'); j++; }
      if (hasTarget && row.target !== undefined) {
        prevTop = null;
        var tg = bar(j, 0, row.target, 'c-tgt', fmt(row.target), 'c-tgin');
        if (tot) {  // 目標との差: 目標の高さを合計の上まで延ばし、差を縦の線で示す
          var diff = cum - row.target, mx = x0 + cw * j, ty = Y(row.target), cy = Y(cum);
          el('line', { x1: r1(tot.cx - bw / 2), y1: r1(ty), x2: r1(tg.cx - bw / 2), y2: r1(ty), 'class': 'c-tl' }, svg);
          if (Math.abs(diff) > 1e-9) {
            el('line', { x1: r1(mx), y1: r1(ty), x2: r1(mx), y2: r1(cy), 'class': 'c-gap' + (diff < 0 ? ' ng' : '') }, svg);
            text(svg, mx, Math.min(ty, cy) - 12, diff < 0 ? '目標まで' + fmt(-diff) + '不足' : '目標を' + fmt(diff) + '上回る', 'c-dif' + (diff < 0 ? ' ng' : ''));
          }
        }
      }
    });
    return svg;
  }

  // ---- 面積図（Q9） ----
  // 横の幅と縦の高さで四角を作り、面積で量を見せる。
  // データ:
  //  mode:    "share"（既定。縦は各列の100%内訳。横は列の量）か "value"（縦も量。列の高さは values の合計）
  //  panels:  [{ title, columns }] を横に並べる（軸の範囲と目盛りは全部でそろえる。図13）。1つなら columns だけを書いてよい
  //  columns: [{ name, width, values: [下から順の量か割合] }]。値は数か { v, label, mark } で書ける
  //           mark は処置の濃さ "strong"（濃い青）、"mid"（薄い青）、"none"（白）。書けば凡例 legend の名前で凡例を出す
  //  series:  values の並びの名前（share のとき右端に1回だけ出す）。focus: 強調する series の名前（強調色。ほかは灰色の濃淡）
  //  xUnit, yUnit: 単位。total: 全体の幅の合計を下に括弧で書くときの言葉（"市場全体" など。{sum} を合計に置き換える）
  //  avg:     value のとき、幅で重みを付けた平均の高さを破線で引く（true）
  //  ghost:   2つ目からのパネルに、1つ前のパネルの列の外形を破線で残し、高さの変化を率で書く（true）
  //  yLabels: [{ at, text }] 縦軸の目盛りの代わりに、決めた高さ（share は % の位置）に言葉を書く
  //  legend:  { strong: "閉鎖", mid: "統合", none: "現状維持" } mark の凡例
  function mekko(box, d) {
    var W = box._cw, H = box._ch;
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'class': 'chart-svg' });
    var share = (d.mode || 'share') === 'share';
    var panels = d.panels || [{ columns: d.columns || [] }];
    var series = d.series || [], fo = series.indexOf(d.focus);
    var val = function (x) { return typeof x === 'object' ? Number(x.v) : Number(x); };
    var hasTitle = panels.some(function (p) { return p.title; });
    var top = (hasTitle ? 46 : 14) + (!share && d.yUnit && !d.yLabels ? 22 : 0), axW = d.yLabels ? 86 : 46;   // 縦軸の単位の分だけ上を空ける
    var rightW = share && series.length ? 92 : 16, gapP = panels.length > 1 ? 56 : 0;
    var botH = 22 + (share ? 20 : 0) + (d.total ? 46 : 0) + (d.legend ? 26 : 0) + (share ? 0 : 18);
    var pw = (W - rightW - gapP * (panels.length - 1)) / panels.length - axW;
    var bot = H - botH;
    // 横と縦の範囲は、すべてのパネルでそろえる
    var wmax = 0, hmax = 0;
    panels.forEach(function (p) {
      var sw = 0; p.columns.forEach(function (c) { sw += Number(c.width); var t = 0; (c.values || []).forEach(function (v) { t += val(v); }); hmax = Math.max(hmax, t); }); wmax = Math.max(wmax, sw);
    });
    var tk = share ? [0, 25, 50, 75, 100] : ticks(hmax, 0, Math.floor((bot - top) / 34));
    var ymax = share ? 100 : tk[tk.length - 1];
    var shades = ['c-m1', 'c-m2', 'c-m3', 'c-m4', 'c-m5', 'c-m6'];
    var prevRects = null, prevTotH = null;
    panels.forEach(function (p, pi) {
      var px = pi * (pw + axW + gapP) + axW;
      var X = function (w) { return px + w / wmax * pw; }, Y = function (v) { return bot - v / ymax * (bot - top); };
      if (p.title) {
        text(svg, px + pw / 2, 16, p.title, 'c-hd');
        el('line', { x1: r1(px - 6), y1: 30, x2: r1(px + pw + 6), y2: 30, 'class': 'c-hdl' }, svg);
      }
      // 縦軸
      if (d.yLabels) d.yLabels.forEach(function (l) { text(svg, px - 8, Y(l.at), l.text, 'c-tick', 'end'); });
      else tk.forEach(function (t) { text(svg, px - 8, Y(t), fmt(t) + (share ? '%' : ''), 'c-tick', 'end'); });
      if (!share && d.yUnit && !d.yLabels) text(svg, px - 8, top - 20, '（' + d.yUnit + '）', 'c-tick', 'end');
      // 縦も量のときは、目盛りの横線を先に引く（四角の後ろ）
      if (!share && !d.yLabels) tk.forEach(function (t) { if (t > 0) el('line', { x1: r1(px), y1: r1(Y(t)), x2: r1(px + pw + 4), y2: r1(Y(t)), 'class': 'c-gd' }, svg); });
      el('line', { x1: r1(px), y1: r1(bot), x2: r1(px + pw + 4), y2: r1(bot), 'class': 'c-ax' }, svg);
      if (!share) {   // 横軸の目盛り（量のとき）
        ticks(wmax, 0, 6).forEach(function (t) { if (t <= wmax + 1e-9) text(svg, X(t), bot + 12, fmt(t), 'c-tick'); });
        if (d.xUnit) text(svg, px + pw + 4, bot + 30, '（' + d.xUnit + '）', 'c-tick', 'end');
      }
      var x = 0, rects = [], sumW = 0, sumWH = 0;
      p.columns.forEach(function (c, ci) {
        var w = Number(c.width), xa = X(x), xb = X(x + w), vs = c.values || [], tot = 0;
        vs.forEach(function (v) { tot += val(v); });
        var y = 0;
        vs.forEach(function (v, si) {
          var h = share ? val(v) / (tot || 1) * 100 : val(v);
          var ya = Y(y + h), yb = Y(y), mk = typeof v === 'object' && v.mark;
          var cls = mk ? 'c-mk ' + mk : (fo >= 0 ? (si === fo ? 'c-m on' : 'c-m ' + shades[Math.min(si + (si >= fo ? 0 : 1), 5)]) : 'c-m ' + shades[Math.min(si + 1, 5)]);
          // 量×量で1つの値の列: 強調する列があれば強調色とそれ以外の灰色、なければ全部を強調の補助色にする
          if (!share && vs.length === 1 && !mk) cls = 'c-m ' + (c.focus ? 'on' : (p.columns.some(function (q) { return q.focus; }) ? 'c-m2' : 'pr'));
          el('rect', { x: r1(xa), y: r1(ya), width: r1(xb - xa), height: r1(yb - ya), 'class': cls }, svg);
          var lab = typeof v === 'object' && v.label !== undefined ? v.label : (share ? fmt(h, 0) + '%' : (vs.length === 1 ? '' : fmt(val(v))));
          if (!share && vs.length === 1 && c.name) lab = c.name;
          // 強調色の面の上は c-in、濃い灰色と濃い処置の面の上は c-in k（濃い地のテーマで文字の色が替わる）、明るい面の上は c-in dk
          var lc = /\bon\b|\bpr\b/.test(cls) ? 'c-in' : (/c-m[456]\b|strong/.test(cls) ? 'c-in k' : 'c-in dk');
          if (lab !== '' && yb - ya >= 20 && xb - xa >= 36) text(svg, (xa + xb) / 2, (ya + yb) / 2, lab, lc);
          // series の名前は、最後のパネルの最後の列の右に1回だけ
          if (share && series[si] && pi === panels.length - 1 && ci === p.columns.length - 1) text(svg, xb + 10, (ya + yb) / 2, series[si], si === fo ? 'c-sn on' : 'c-sn', 'start');
          y += h;
        });
        rects.push({ xa: xa, xb: xb, h: share ? 100 : tot });
        sumW += w; sumWH += w * tot;
        if (share) {   // 列の名前と量を下に
          text(svg, (xa + xb) / 2, bot + 14, c.name || '', 'c-cn');
          if (d.xUnit) text(svg, (xa + xb) / 2, bot + 32, fmt(w) + d.xUnit, 'c-tick');   // 幅の量は、単位を書いたときだけ
        }
        x += w;
      });
      // 縦も量のときは、縦軸と横軸の線を、四角の前に引く（四角に隠れて、軸が見えなくなるため）
      if (!share) {
        el('line', { x1: r1(px), y1: r1(top), x2: r1(px), y2: r1(bot), 'class': 'c-ax' }, svg);
        el('line', { x1: r1(px), y1: r1(bot), x2: r1(px + pw + 4), y2: r1(bot), 'class': 'c-ax' }, svg);
      }
      // 1つ前のパネルの残像と、高さの変化
      if (d.ghost && prevRects) {
        prevRects.forEach(function (q, i) {
          var r = rects[i]; if (!r) return;
          el('rect', { x: r1(X(0) + (q.xa - prevRects.px)), y: r1(Y(q.h)), width: r1(q.xb - q.xa), height: r1(bot - Y(q.h)), 'class': 'c-ghost' }, svg);
          if (q.h > r.h + 1e-9) text(svg, (r.xa + r.xb) / 2, Y(q.h) + 12, '−' + fmt((1 - r.h / q.h) * 100, 0) + '%', 'c-val');
        });
      }
      prevRects = rects; prevRects.px = X(0);
      // 平均の線
      if (d.avg && !share && sumW) {
        var avg = sumWH / sumW;
        el('line', { x1: r1(px), y1: r1(Y(avg)), x2: r1(X(sumW) + 18), y2: r1(Y(avg)), 'class': 'c-tl' }, svg);
        text(svg, X(sumW) + 22, Y(avg), '平均 ' + fmt(avg), 'c-tick', 'start');
      }
      // 全体の合計を括弧で
      if (d.total) {
        var by = bot + (share ? 46 : 36);
        el('path', { d: 'M' + r1(px) + ' ' + by + ' v8 H' + r1(X(sumW)) + ' v-8 M' + r1((px + X(sumW)) / 2) + ' ' + (by + 8) + ' v8', 'class': 'c-brace' }, svg);
        text(svg, (px + X(sumW)) / 2, by + 28, String(d.total).replace('{sum}', fmt(sumW)), 'c-cn');
      }
    });
    if (d.legend) {   // 処置の凡例
      var lx = 0, ly = H - 12;
      ['strong', 'mid', 'none'].forEach(function (k) {
        if (!d.legend[k]) return;
        el('rect', { x: lx + axW, y: ly - 6, width: 16, height: 12, 'class': 'c-mk ' + k }, svg);
        text(svg, lx + axW + 22, ly, d.legend[k], 'c-tick', 'start');
        lx += 40 + String(d.legend[k]).length * 14;
      });
    }
    return svg;
  }

  // ---- 散布図（Q7 の拡張） ----
  // 2つの量で対象の位置を見せる。軌跡、目安の線、線分（始まりと終わり）を描ける。
  // データ:
  //  x, y:    軸 { label, unit, min, max, ends: ["低", "高"] }（ends を書くと数の目盛りの代わりに両端に言葉）
  //  points:  [{ x, y, label, focus }]。path: true で並びの順に線でつなぐ（軌跡）。pathFocusFrom: 番号（そこから先の線と点を強調色）
  //  guides:  true で、点から両軸へ破線を下ろし、縦軸の値を札で示す（label のある点だけ）
  //  curve:   { k, label } で y = k / x の線（売上 = 市場 × シェア が一定の線など）。{ points: [[x, y], ...], label } でも書ける
  //  notes:   [{ x, y, text, anchor, focus }] 図の中の言葉（データの座標で置く）
  //  segments:[{ x0, x1, y, end }] 線分。x0 に●、end が true なら x1 に◆（終わり）。続いているものは右端まで線を引く
  //  legend:  { start: "新プランの投入", end: "プランの廃止" } 線分の印の凡例
  //  panels:  [{ title, points, segments, notes }] を横に並べる（軸の範囲はそろう。図13）
  function scatter(box, d) {
    var W = box._cw, H = box._ch;
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'class': 'chart-svg' });
    var panels = d.panels || [{ points: d.points, segments: d.segments, notes: d.notes }];
    var ax = d.x || {}, ay = d.y || {};
    // 範囲（すべてのパネルで共通）
    var xs = [], ys = [];
    panels.forEach(function (p) {
      (p.points || []).forEach(function (q) { xs.push(q.x); ys.push(q.y); });
      (p.segments || []).forEach(function (q) { xs.push(q.x0, q.x1); ys.push(q.y); });
    });
    var txk = ticks(ax.max !== undefined ? ax.max : Math.max.apply(null, xs), ax.min !== undefined ? ax.min : Math.min(0, Math.min.apply(null, xs)), 6, ax.min !== undefined);
    var tyk = ticks(ay.max !== undefined ? ay.max : Math.max.apply(null, ys), ay.min !== undefined ? ay.min : Math.min(0, Math.min.apply(null, ys)), 6, ay.min !== undefined);
    var yearX = txk[0] >= 1900 && txk[txk.length - 1] <= 2100;   // 年は桁区切りを付けない
    var xmin = ax.min !== undefined ? ax.min : txk[0], xmax = ax.max !== undefined ? ax.max : txk[txk.length - 1];
    var ymin = ay.min !== undefined ? ay.min : tyk[0], ymax = ay.max !== undefined ? ay.max : tyk[tyk.length - 1];
    var hasTitle = panels.some(function (p) { return p.title; });
    var top = (hasTitle ? 46 : 14) + (ay.unit || ay.label ? 24 : 0), bot = H - 38 - (ax.label ? 20 : 0);
    var axW = (d.guides ? 66 : 46) + (ay.ends ? 0 : 0), gapP = panels.length > 1 ? 50 : 0, rightW = 110;
    var pw = (W - rightW - gapP * (panels.length - 1)) / panels.length - axW;
    if (d.legend) {   // 線分の印の凡例は、右の空きの上に
      var lx = W - rightW + 12, ly = top + 4;
      el('circle', { cx: lx, cy: ly, r: 4.5, 'class': 'c-dot' }, svg); text(svg, lx + 10, ly, d.legend.start || '', 'c-tick', 'start');
      el('path', { d: 'M' + lx + ' ' + (ly + 12) + ' l5 5 l-5 5 l-5 -5z', 'class': 'c-dot' }, svg); text(svg, lx + 10, ly + 17, d.legend.end || '', 'c-tick', 'start');
    }
    panels.forEach(function (p, pi) {
      var px = pi * (pw + axW + gapP) + axW;
      var X = function (v) { return px + (v - xmin) / (xmax - xmin) * pw; }, Y = function (v) { return bot - (v - ymin) / (ymax - ymin) * (bot - top); };
      if (p.title) { text(svg, px + pw / 2, 16, p.title, 'c-hd'); el('line', { x1: r1(px - 6), y1: 30, x2: r1(px + pw + 6), y2: 30, 'class': 'c-hdl' }, svg); }
      // 軸と目盛り
      if (ay.ends) { text(svg, px - 8, Y(ymin) - 6, ay.ends[0], 'c-tick', 'end'); text(svg, px - 8, Y(ymax) + 6, ay.ends[1], 'c-tick', 'end'); }
      else tyk.forEach(function (t) {
        if (t < ymin - 1e-9 || t > ymax + 1e-9) return;
        if (t !== ymin) el('line', { x1: r1(px), y1: r1(Y(t)), x2: r1(px + pw), y2: r1(Y(t)), 'class': 'c-gd' }, svg);
        text(svg, px - 8, Y(t), fmt(t), 'c-tick', 'end');
      });
      txk.forEach(function (t) { if (t >= xmin - 1e-9 && t <= xmax + 1e-9) text(svg, X(t), bot + 14, yearX ? String(t) : fmt(t), 'c-tick'); });
      el('line', { x1: r1(px), y1: r1(bot), x2: r1(px + pw), y2: r1(bot), 'class': 'c-ax' }, svg);
      el('line', { x1: r1(px), y1: r1(bot), x2: r1(px), y2: r1(top - 6), 'class': 'c-ax' }, svg);
      if (pi === 0 && (ay.label || ay.unit)) text(svg, px, top - 20, (ay.label || '') + (ay.unit ? '（' + ay.unit + '）' : ''), 'c-axl', 'start');
      if (ax.label || ax.unit) text(svg, px + pw, bot + (ax.label ? 34 : 30), (ax.label || '') + (ax.unit ? '（' + ax.unit + '）' : ''), 'c-axl', 'end');
      // 目安の線
      if (d.curve && pi === 0) {
        var cp = d.curve.points || [];
        if (d.curve.k) { for (var i = 0; i <= 160; i++) { var xv = xmin + (xmax - xmin) * i / 160; if (xv > 0) { var yv = d.curve.k / xv; if (yv <= ymax * 1.02 && yv >= ymin) cp.push([xv, yv]); } } }
        el('polyline', { points: cp.map(function (q) { return r1(X(q[0])) + ',' + r1(Y(q[1])); }).join(' '), 'class': 'c-curve' }, svg);
        var last = cp[cp.length - 1];
        if (d.curve.label && last) text(svg, X(last[0]) + 6, Y(last[1]), d.curve.label, 'c-curvet', 'start');
      }
      // 線分（始まり● と 終わり◆）
      (p.segments || []).forEach(function (q) {
        var x1 = q.end ? X(q.x1) : px + pw, y = Y(q.y);
        el('line', { x1: r1(X(q.x0)), y1: r1(y), x2: r1(x1), y2: r1(y), 'class': 'c-seg' + (q.focus ? ' on' : '') }, svg);
        el('circle', { cx: r1(X(q.x0)), cy: r1(y), r: 5, 'class': 'c-dot' + (q.focus ? ' on' : '') }, svg);
        if (q.end) el('path', { d: 'M' + r1(x1) + ' ' + r1(y - 6) + ' l6 6 l-6 6 l-6 -6z', 'class': 'c-dot' + (q.focus ? ' on' : '') }, svg);
      });
      // 点と軌跡
      var pts = p.points || [], ff = d.pathFocusFrom;
      if (d.path && pts.length > 1) {
        var split = ff !== undefined ? ff : pts.length;
        var a = pts.slice(0, split + 1), b = pts.slice(split);
        if (a.length > 1) el('polyline', { points: a.map(function (q) { return r1(X(q.x)) + ',' + r1(Y(q.y)); }).join(' '), 'class': 'c-path' }, svg);
        if (ff !== undefined && b.length > 1) el('polyline', { points: b.map(function (q) { return r1(X(q.x)) + ',' + r1(Y(q.y)); }).join(' '), 'class': 'c-path on' }, svg);
      }
      pts.forEach(function (q, i) {
        var on = q.focus || (ff !== undefined && i >= ff);
        if (d.guides && q.label) {
          el('line', { x1: r1(px), y1: r1(Y(q.y)), x2: r1(X(q.x)), y2: r1(Y(q.y)), 'class': 'c-con' }, svg);
          el('line', { x1: r1(X(q.x)), y1: r1(Y(q.y)), x2: r1(X(q.x)), y2: r1(bot), 'class': 'c-con' }, svg);
          var tx = px - 60;
          el('polygon', { points: [tx + ',' + r1(Y(q.y) - 10), (px - 22) + ',' + r1(Y(q.y) - 10), (px - 12) + ',' + r1(Y(q.y)), (px - 22) + ',' + r1(Y(q.y) + 10), tx + ',' + r1(Y(q.y) + 10)].join(' '), 'class': 'c-tag' }, svg);
          text(svg, (tx + px - 22) / 2, Y(q.y), fmt(q.y, 0), 'c-tagt');
        }
        el('circle', { cx: r1(X(q.x)), cy: r1(Y(q.y)), r: on ? 6 : 5, 'class': 'c-dot' + (on ? ' on' : '') }, svg);
        if (q.label !== undefined && q.label !== '') text(svg, X(q.x) + (d.path ? 8 : 10), Y(q.y) + (d.path ? 14 : -10), q.label, d.path ? 'c-yr' + (on ? ' on' : '') : 'c-pl' + (on ? ' on' : ''), 'start');
      });
      (p.notes || d.notes && pi === 0 && d.notes || []).forEach(function (n) {
        text(svg, X(n.x), Y(n.y), n.text, 'c-note' + (n.focus ? ' on' : ''), n.anchor || 'start', 18);
      });
    });
    return svg;
  }

  // ---- 積み上げ面と実績・予測の境目（Q5 の拡張） ----
  // 時間とともに全体と内訳がどう変わるかを、積み上げた面で見せる。実績と予測の境目を図の中に書く（core/デザイン制約.md の図14）。
  // データ:
  //  x:       { values: [時点の並び], label, step }（step: 横軸の目盛りを何個おきに書くか。既定は自動）
  //  y:       { label, unit, max }
  //  series:  [{ name, values: [...], focus }] 下から順に積む。focus の区分だけ強調色、ほかは灰色の濃淡
  //  split:   実績と予測の境目の時点（x.values の値）。境目に縦の破線と「実績」「予測」。予測の側は薄くする
  //  totals:  合計を書く時点の並び（既定は 始点、境目、終点）。false で書かない
  //  stacked: false で積まずに線にする（推移の折れ線と同じ見た目）
  function area(box, d) {
    var W = box._cw, H = box._ch;
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'class': 'chart-svg' });
    var xv = (d.x || {}).values || [], ay = d.y || {}, ser = d.series || [], n = xv.length;
    var stacked = d.stacked !== false;
    var tops = xv.map(function (_, i) { var t = 0; ser.forEach(function (s) { t += stacked ? Number(s.values[i]) : 0; }); return t; });
    var hi = stacked ? Math.max.apply(null, tops) : Math.max.apply(null, ser.map(function (s) { return Math.max.apply(null, s.values); }));
    var top = 36 + (ay.label || ay.unit ? 16 : 0), bot = H - 30, labW = 150;
    var tk = ticks(ay.max || hi * 1.08, 0, Math.floor((bot - top) / 34)), ymax = tk[tk.length - 1];
    var x0 = 46, x1 = W - labW;
    var X = function (i) { return x0 + (x1 - x0) * i / Math.max(n - 1, 1); }, Y = function (v) { return bot - v / ymax * (bot - top); };
    if (ay.label || ay.unit) text(svg, x0, top - 22, (ay.label || '') + (ay.unit ? '（' + ay.unit + '）' : ''), 'c-axl', 'start');
    tk.forEach(function (t) { if (t) el('line', { x1: x0, y1: r1(Y(t)), x2: x1, y2: r1(Y(t)), 'class': 'c-gd' }, svg); text(svg, x0 - 8, Y(t), fmt(t), 'c-tick', 'end'); });
    var step = (d.x || {}).step || Math.ceil(n / 7);
    xv.forEach(function (v, i) { if (i % step === 0 || i === n - 1) text(svg, X(i), bot + 14, String(v), 'c-tick'); });
    var si = d.split !== undefined ? xv.indexOf(d.split) : -1;
    var fo = -1; ser.forEach(function (s, k) { if (s.focus) fo = k; });
    var shades = ['c-m5', 'c-m4', 'c-m3', 'c-m2', 'c-m1'];
    var lo = xv.map(function () { return 0; }), labs = [];
    ser.forEach(function (s, k) {
      var hiv = xv.map(function (_, i) { return (stacked ? lo[i] : 0) + Number(s.values[i]); });
      var cls = k === fo ? 'on' : shades[Math.min(k, 4)];
      function poly(a, b, fc) {
        var pts = [];
        for (var i = a; i <= b; i++) pts.push(r1(X(i)) + ',' + r1(Y(hiv[i])));
        if (stacked) for (var j = b; j >= a; j--) pts.push(r1(X(j)) + ',' + r1(Y(lo[j])));
        el(stacked ? 'polygon' : 'polyline', { points: pts.join(' '), 'class': (stacked ? 'c-ar ' : 'c-ln c-s' + (Math.min(k, 5) + 1) + ' ') + cls + (fc ? ' fc' : '') }, svg);
      }
      if (si > 0) { poly(0, si, false); poly(si, n - 1, true); } else poly(0, n - 1, false);
      var mid = stacked ? (hiv[n - 1] + lo[n - 1]) / 2 : hiv[n - 1];
      labs.push({ y: Y(mid), t: s.name + ' ' + fmt(s.values[n - 1]), c: k === fo ? 'c-sn on' : 'c-sn' });
      lo = hiv;
    });
    // 右端の名前は、上下に18px以上あけて並べ直す（細い区分の名前が重ならないように）
    labs.sort(function (a, b) { return a.y - b.y; });
    for (var it = 0; it < 20; it++) for (var q = 1; q < labs.length; q++) {
      var dy = labs[q].y - labs[q - 1].y;
      if (dy < 18) { labs[q - 1].y -= (18 - dy) / 2; labs[q].y += (18 - dy) / 2; }
    }
    labs.forEach(function (l) { text(svg, x1 + 10, l.y, l.t, l.c, 'start'); });
    el('line', { x1: x0, y1: r1(bot), x2: x1, y2: r1(bot), 'class': 'c-ax' }, svg);
    if (si > 0) {
      var cx = X(si);
      el('line', { x1: r1(cx), y1: r1(top - 22), x2: r1(cx), y2: r1(bot), 'class': 'c-cut' }, svg);
      text(svg, cx - 8, top - 12, '実績', 'c-cl', 'end'); text(svg, cx + 8, top - 12, '予測', 'c-cl', 'start');
    }
    if (stacked && d.totals !== false) {
      var at = d.totals || [0, si > 0 ? si : null, n - 1].filter(function (v) { return v !== null; }).map(function (i) { return xv[i]; });
      at.forEach(function (v) {
        var i = xv.indexOf(v); if (i < 0) return;
        var anc = i === 0 ? 'start' : 'end';   // 右端の点では左に寄せ、右の名前と重ねない
        text(svg, X(i) + (i === 0 ? 4 : -8), Y(lo[i]) - 12, '合計 ' + fmt(lo[i]), 'c-val', anc);
      });
    }
    return svg;
  }

  // ---- 並べた小さなグラフ（Q11） ----
  // 同じ項目の棒グラフを縦に重ね、項目名を上に1回だけ置き、縦軸の範囲をそろえる（伝え方の頁1、デザイン制約の図13）。
  // 行ごとに一番大きく減る所へ、減り幅の札と吹き出しを付け、右に課題と対応策を置ける。
  // データ:
  //  stages:  項目名の並び（上に矢羽で1回だけ）
  //  rows:    [{ name, values, note, notesAt, actions, drop }]
  //           note は吹き出しの言葉（"\n" で改行）。drop は減り幅を示す位置（前の項目の番号。既定は一番大きく減る所。false で示さない）
  //           notesAt は drop がないときに吹き出しを付ける項目の番号（既定 0）。actions は右の箇条
  //  unit, max: 縦軸の単位と最大（既定は全部の行の最大から決める。すべての行でそろう）
  //  rightTitle: 右の列の見出し（actions があるときに出る。既定「課題と対応策」）
  function multiples(box, d) {
    var W = box._cw, H = box._ch;
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'class': 'chart-svg' });
    var st = d.stages || [], rows = d.rows || [], n = st.length;
    var hasAct = rows.some(function (r) { return r.actions && r.actions.length; });
    var all = []; rows.forEach(function (r) { all = all.concat(r.values); });
    var tk = ticks(d.max || Math.max.apply(null, all), 0, 3), ymax = tk[tk.length - 1];
    var labW = 96, axW = 46, rightW = hasAct ? 230 : 0, x0 = labW + axW, x1 = W - rightW - (hasAct ? 36 : 0);
    var cw = (x1 - x0) / n, bw = Math.min(cw * 0.45, 44), headH = 40, gap = 16;
    var rh = (H - headH - gap * (rows.length - 1)) / rows.length;
    // 項目の矢羽（上に1回だけ）
    st.forEach(function (s, i) {
      var a = x0 + cw * i + 2, b = a + cw - 4, f = i ? 9 : 0;
      el('polygon', { points: [a + ',2', (b - 9) + ',2', b + ',17', (b - 9) + ',32', a + ',32', (a + f) + ',17'].join(' '), 'class': 'c-chev' }, svg);
      text(svg, (a + b) / 2 + f / 2, 17, s, 'c-chevt');
    });
    if (hasAct) {
      var rx = W - rightW;
      text(svg, rx + 4, 17, d.rightTitle || '課題と対応策', 'c-hd', 'start');
      el('line', { x1: rx, y1: 32, x2: W, y2: 32, 'class': 'c-hdl' }, svg);
    }
    rows.forEach(function (r, ri) {
      var top = headH + ri * (rh + gap) + 14, bot = headH + ri * (rh + gap) + rh - 4;
      var Y = function (v) { return bot - v / ymax * (bot - top); };
      // 行の名前（楕円）
      el('ellipse', { cx: labW / 2 - 4, cy: r1((top + bot) / 2), rx: labW / 2 - 8, ry: 22, 'class': 'c-ov' }, svg);
      text(svg, labW / 2 - 4, (top + bot) / 2, r.name || '', 'c-ovt', 'middle', 15);
      tk.forEach(function (t) { text(svg, x0 - 8, Y(t), fmt(t), 'c-tick', 'end'); });
      if (d.unit && ri === 0) text(svg, x0 - 8, top - 16, '（' + d.unit + '）', 'c-tick', 'end');   // 単位は一番上の行だけ（軸はそろっている）
      el('line', { x1: x0, y1: r1(bot), x2: x1, y2: r1(bot), 'class': 'c-ax' }, svg);
      el('line', { x1: x0, y1: r1(bot), x2: x0, y2: r1(top), 'class': 'c-ax' }, svg);
      var v = r.values || [];
      v.forEach(function (val, i) {
        var cx = x0 + cw * i + cw / 2;
        el('rect', { x: r1(cx - bw / 2), y: r1(Y(val)), width: r1(bw), height: r1(bot - Y(val)), 'class': 'c-bar' }, svg);
        text(svg, cx, Y(val) - 9, fmt(val), 'c-val');
      });
      // 一番大きく減る所
      var k = r.drop;
      if (k === undefined) { var best = -1; k = -1; for (var i = 0; i + 1 < v.length; i++) { var rt = v[i] ? 1 - v[i + 1] / v[i] : 0; if (rt > best) { best = rt; k = i; } } }
      if (k !== false && k >= 0 && k + 1 < v.length && v[k] > v[k + 1]) {
        var c0 = x0 + cw * k + cw / 2, c1 = c0 + cw, y0 = Y(v[k]), y1 = Y(v[k + 1]), axx = c1 - bw / 2 - 14;
        el('line', { x1: r1(c0 + bw / 2), y1: r1(y0), x2: r1(c1 + bw / 2), y2: r1(y0), 'class': 'c-con' }, svg);
        el('line', { x1: r1(axx), y1: r1(y0), x2: r1(axx), y2: r1(y1 - 2), 'class': 'c-drop' }, svg);
        el('path', { d: 'M' + r1(axx - 5) + ' ' + r1(y1 - 8) + ' l5 8 l5 -8z', 'class': 'c-droph' }, svg);
        var dp = Math.round((1 - v[k + 1] / v[k]) * 100), my = (y0 + y1) / 2;
        el('rect', { x: r1(axx - 58), y: r1(my - 11), width: 52, height: 22, rx: 11, 'class': 'c-badge' }, svg);   // 札は矢印の左（次の棒の数字に重ねない）
        text(svg, axx - 32, my, '−' + dp + '%', 'c-badget');
        if (r.note) bubble(svg, Math.min(c1 + 10, x1 - 190), top - 12, 184, 38, r.note, axx + 2, y0 + 4);
      } else if (r.note) {
        var j = r.notesAt || 0, cxx = x0 + cw * j + cw / 2;
        bubble(svg, Math.min(cxx + bw, x1 - 184), top - 8, 178, 38, r.note, cxx + bw / 2, Y(v[j]) - 4);
      }
      if (hasAct) {
        var rx2 = W - rightW;
        el('polygon', { points: [(x1 + 8) + ',' + r1(top), (x1 + 30) + ',' + r1((top + bot) / 2), (x1 + 8) + ',' + r1(bot)].join(' '), 'class': 'c-bigarr' }, svg);
        var yy = top + 6;
        (r.actions || []).forEach(function (a) {
          var ls = String(a).split('\n');
          ls.forEach(function (ln, q) { text(svg, rx2 + 6, yy + q * 17, (q ? '　' : '・') + ln, 'c-act', 'start'); });
          yy += 17 * ls.length + 6;
        });
      }
    });
    return svg;
  }
  // 吹き出し: 角丸の箱と、(tx, ty) を指すしっぽ
  function bubble(svg, x, y, w, h, s, tx, ty) {
    var cx = Math.min(Math.max(tx, x + 14), x + w - 14), cy = ty > y + h ? y + h : y;
    var pts = (ty >= y && ty <= y + h)
      ? [(tx > x + w ? x + w : x) + ',' + (ty - 7), tx + ',' + ty, (tx > x + w ? x + w : x) + ',' + (ty + 7)]
      : [(cx - 8) + ',' + cy, tx + ',' + ty, (cx + 8) + ',' + cy];
    el('polygon', { points: pts.join(' '), 'class': 'c-bb tail' }, svg);
    el('rect', { x: r1(x), y: r1(y), width: w, height: h, rx: 8, 'class': 'c-bb' }, svg);
    text(svg, x + w / 2, y + h / 2, s, 'c-bbt', 'middle', 15);
  }

  // ---- 段を縦軸にしたスケジュール（S11） ----
  // 左に計画の段（下向きの矢羽）を置き、段ごとの行に活動を並べる。段の境目は破線。個々の活動が全体のどの段に当たるかを見せる。
  // データ:
  //  periods: 期間の名前の並び（横軸。"1-3月" や 週の番号）。top: [{ name, span }] 上の段の見出し（年など）
  //  steps:   [{ name, rows: [[活動, ...], ...] }] 段ごとの行。活動は { from, to, label, dash, focus }
  //           from と to は期間の番号（0 から。to は含まない。小数も可）。dash: true で未定（破線）
  //  kind:    "arrow"（既定。線の矢印と上の言葉）か "bar"（矢羽の帯の中に言葉）
  //  groups:  [{ name, steps: 段の数 }] 段をさらにまとめる名前（左の楕円と括弧）
  //  grid:    true（既定。期間ごとに縦の線）か [期間の番号]（その位置だけ縦の破線）
  //  note:    右下の注記
  function schedule(box, d) {
    var W = box._cw, H = box._ch;
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'class': 'chart-svg' });
    var per = d.periods || [], np = per.length, steps = d.steps || [], bar = d.kind === 'bar';
    var nrow = 0; steps.forEach(function (s) { nrow += s.rows.length; });
    var gW = d.groups ? 60 : 0, sW = 130, x0 = gW + sW + 10, x1 = W - 4;
    var headH = (d.top ? 26 : 0) + 26, botH = d.note ? 22 : 4, top = headH + 6;
    var rh = (H - top - botH) / Math.max(nrow, 1), cw = (x1 - x0) / np;
    var X = function (p) { return x0 + cw * p; };
    // 見出し
    var hy = 0;
    if (d.top) { var c = 0; d.top.forEach(function (t) { el('rect', { x: r1(X(c)), y: 0, width: r1(cw * t.span - 2), height: 22, 'class': 'c-yh' }, svg); text(svg, X(c) + cw * t.span / 2, 11, t.name, 'c-yht'); c += t.span; }); hy = 26; }
    per.forEach(function (p, i) {
      if (bar && !d.top) { text(svg, X(i) + cw / 2, hy + 11, p, 'c-tick'); }
      else { el('rect', { x: r1(X(i)), y: hy, width: r1(cw - 2), height: 22, 'class': 'c-qh' }, svg); text(svg, X(i) + cw / 2, hy + 11, p, 'c-qht'); }
    });
    if (bar && !d.top) el('line', { x1: x0, y1: hy + 24, x2: x1, y2: hy + 24, 'class': 'c-ax' }, svg);
    var by = top + rh * nrow;
    // 縦の線
    if (d.grid === undefined || d.grid === true) { for (var i = 1; i < np; i++) el('line', { x1: r1(X(i)), y1: top, x2: r1(X(i)), y2: r1(by), 'class': 'c-vl' }, svg); el('rect', { x: x0, y: top, width: r1(x1 - x0), height: r1(by - top), 'class': 'c-frame' }, svg); }
    else if (d.grid) d.grid.forEach(function (p) { el('line', { x1: r1(X(p)), y1: top - 4, x2: r1(X(p)), y2: r1(by), 'class': 'c-vd' }, svg); });
    // 段と行
    var r = 0;
    steps.forEach(function (s, si) {
      var y0 = top + rh * r, y1 = y0 + rh * s.rows.length;
      var a = gW + 4, b = gW + sW - 4, t0 = y0 + 4, t1 = y1 - 4, tip = Math.min(14, (t1 - t0) / 3);
      el('polygon', { points: [a + ',' + r1(t0), b + ',' + r1(t0), b + ',' + r1(t1 - tip), ((a + b) / 2) + ',' + r1(t1), a + ',' + r1(t1 - tip)].join(' '), 'class': 'c-step' }, svg);
      text(svg, (a + b) / 2, (t0 + t1 - tip) / 2, s.name, 'c-stept', 'middle', 16);
      if (si) el('line', { x1: gW + sW - 2, y1: r1(y0), x2: x1, y2: r1(y0), 'class': 'c-sep' }, svg);
      s.rows.forEach(function (row, k) {
        var ry = top + rh * (r + k);
        row.forEach(function (it) {
          var xa = X(it.from) + 4, xb = X(it.to) - 4, cls = (it.dash ? ' dash' : '') + (it.focus ? ' on' : '');
          if (bar) {
            var t = ry + 6, bt = ry + rh - 6, nt = it.from > 0 ? 9 : 0;
            el('polygon', { points: [xa + ',' + r1(t), (xb - 9) + ',' + r1(t), xb + ',' + r1((t + bt) / 2), (xb - 9) + ',' + r1(bt), xa + ',' + r1(bt), (xa + nt) + ',' + r1((t + bt) / 2)].join(' '), 'class': 'c-pent' + cls }, svg);
            text(svg, (xa + xb) / 2 + nt / 2 - 3, (t + bt) / 2, it.label || '', 'c-pentt' + (it.focus ? ' on' : ''), 'middle', 14);
          } else {
            var ly = ry + rh * 0.68;
            el('line', { x1: r1(xa), y1: r1(ly), x2: r1(xb - 2), y2: r1(ly), 'class': 'c-act2' + cls }, svg);
            el('path', { d: 'M' + r1(xb - 8) + ' ' + r1(ly - 4.5) + ' L' + r1(xb) + ' ' + r1(ly) + ' L' + r1(xb - 8) + ' ' + r1(ly + 4.5) + 'z', 'class': 'c-acth' + (it.focus ? ' on' : '') }, svg);
            text(svg, xa + 2, ly - 11, it.label || '', 'c-actt' + (it.focus ? ' on' : ''), 'start');
          }
        });
      });
      r += s.rows.length;
    });
    // 段のまとまり（左の楕円と括弧）
    if (d.groups) {
      var gs = 0;
      d.groups.forEach(function (g) {
        var rows = 0; steps.slice(gs, gs + g.steps).forEach(function (s) { rows += s.rows.length; });
        var gy0 = top + rh * (steps.slice(0, gs).reduce(function (n, s) { return n + s.rows.length; }, 0)), gy1 = gy0 + rh * rows;
        el('path', { d: 'M' + (gW - 2) + ' ' + r1(gy0 + 4) + ' h-6 V' + r1(gy1 - 4) + ' h6', 'class': 'c-brace' }, svg);
        el('ellipse', { cx: (gW - 12) / 2, cy: r1((gy0 + gy1) / 2), rx: (gW - 14) / 2, ry: Math.min(34, (gy1 - gy0) / 2 - 4), 'class': 'c-ov' }, svg);
        text(svg, (gW - 12) / 2, (gy0 + gy1) / 2, g.name, 'c-ovt', 'middle', 15);
        if (gs) el('line', { x1: 4, y1: r1(gy0), x2: x1, y2: r1(gy0), 'class': 'c-sep' }, svg);
        gs += g.steps;
      });
    }
    if (d.note) text(svg, x1, H - 9, d.note, 'c-tick', 'end');
    return svg;
  }

  // ---- 棒 ----
  // データ:
  //  names:  項目の名前の並び（"\n" で改行）
  //  values: 項目ごとの値
  //  label:  何の値かと単位（左上に書く。例「件数（件）」）
  //  dir:    "v"（縦の棒。既定）か "h"（横の棒。項目の名前が長いとき、項目が多いとき）
  //  focus:  強調する項目。番号（0 から）、番号の並び、"max"、"none"（既定。先に灰色で作り、見てほしい棒だけ色を付ける）
  //  digits: 値の小数の桁（そろえて書く。既定は、小数1桁までで、0 は書かない）
  //  cols:   true にすると、縦の棒を格子の列にそろえる（目盛りと縦軸を描かず、箱の幅を項目の数で等分する。names を省くと、下の名前の場所も取らない）
  // 棒（縦）、折れ線、棒と折れ線に共通の split: 予測が始まる項目（名前か、0 から数えた番号）。境目に縦の破線と「実績」「予測」を描き、予測の側は棒を薄く、線を破線にする。splitLabels: ["実績", "見込み"] で呼び名を変える
  function splitAt(d, names) {
    if (d.split === undefined || d.split === null) return -1;
    var i = typeof d.split === 'number' ? d.split : names.map(String).indexOf(String(d.split));
    return i > 0 && i < names.length ? i : -1;
  }
  function cutMark(svg, cx, y0, y1, ty, names) {
    names = names || ['実績', '予測'];
    el('line', { x1: r1(cx), y1: r1(y0), x2: r1(cx), y2: r1(y1), 'class': 'c-cut' }, svg);
    text(svg, cx - 8, ty, names[0], 'c-cl', 'end'); text(svg, cx + 8, ty, names[1], 'c-cl', 'start');
  }
  function focusSet(d, vals) {
    var f = d.focus, out = {};
    if (f === 'max') { var m = -Infinity, mi = -1; vals.forEach(function (v, i) { if (v > m) { m = v; mi = i; } }); out[mi] = 1; }
    else if (typeof f === 'number') out[f] = 1;
    else if (Array.isArray(f)) f.forEach(function (i) { out[i] = 1; });
    return out;
  }
  function bar(box, d) {
    var W = box._cw, H = box._ch, names = d.names || [], vals = d.values || [], n = vals.length, on = focusSet(d, vals);
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'class': 'chart-svg' });
    var top = d.label ? 30 : 12;
    if (d.label) text(svg, 0, 10, d.label, 'c-un', 'start');
    var hi = Math.max.apply(null, vals.concat([0])), lo = Math.min.apply(null, vals.concat([0]));
    if (d.dir === 'h') {
      var nameW = Math.min(W * 0.4, 16 * Math.max.apply(null, names.map(function (s) { return String(s).length; }).concat([2])) + 12);
      var x0 = nameW, x1 = W - 56, rh = (H - top) / Math.max(n, 1), bh = Math.min(rh * 0.62, 40);
      var X = function (v) { return x0 + (v - Math.min(lo, 0)) / ((hi - Math.min(lo, 0)) || 1) * (x1 - x0); };
      vals.forEach(function (v, i) {
        var cy = top + rh * i + rh / 2, a = X(0), b = X(v);
        text(svg, x0 - 10, cy, names[i] || '', 'c-nm', 'end');
        el('rect', { x: r1(Math.min(a, b)), y: r1(cy - bh / 2), width: r1(Math.abs(b - a)), height: r1(bh), 'class': 'c-bar' + (on[i] ? ' on' : '') }, svg);
        text(svg, Math.max(a, b) + 8, cy, fmt(v), 'c-val', 'start');
      });
      el('line', { x1: r1(X(0)), y1: top, x2: r1(X(0)), y2: H, 'class': 'c-ax' }, svg);
      return svg;
    }
    var cols = d.cols === true, si = splitAt(d, names);
    if (si > 0) top = Math.max(top, 42);
    var nl = names.length ? Math.max.apply(null, names.map(function (s) { return String(s).split('\n').length; }).concat([1])) : 0;
    var axW = cols ? 0 : 44, bot = H - (nl ? 12 + nl * 18 : 2), cw = (W - axW) / Math.max(n, 1), bw = Math.min(cw * 0.62, 72);
    var tk = ticks(hi, lo, Math.floor((bot - top) / 32)), vmin = tk[0], vmax = tk[tk.length - 1];
    var Y = function (v) { return bot - (v - vmin) / ((vmax - vmin) || 1) * (bot - top); };
    if (!cols) tk.forEach(function (tv) {
      if (tv !== 0) el('line', { x1: axW, y1: r1(Y(tv)), x2: W, y2: r1(Y(tv)), 'class': 'c-gd' }, svg);
      text(svg, axW - 8, Y(tv), fmt(tv), 'c-tick', 'end');
    });
    vals.forEach(function (v, i) {
      var cx = axW + cw * i + cw / 2, y1 = Y(Math.max(v, 0)), y2 = Y(Math.min(v, 0));
      el('rect', { x: r1(cx - bw / 2), y: r1(y1), width: r1(bw), height: r1(Math.max(y2 - y1, 0.5)), 'class': 'c-bar' + (on[i] ? ' on' : '') + (si > 0 && i >= si ? ' fc' : '') }, svg);
      text(svg, cx, v >= 0 ? y1 - 11 : y2 + 11, fmt(v, d.digits), 'c-val');
      if (nl) text(svg, cx, bot + 8 + nl * 9, names[i] || '', 'c-nm', 'middle', 18);
    });
    el('line', { x1: axW, y1: r1(Y(0)), x2: W, y2: r1(Y(0)), 'class': 'c-ax' }, svg);
    if (si > 0) cutMark(svg, axW + cw * si, 2, bot, 11, d.splitLabels);
    return svg;
  }

  // ---- 割合 ----
  // データ:
  //  names:  区分の名前の並び
  //  values: 区分ごとの値（合計を 100% として割合にする）。帯を2本以上並べて比べるときは rows: [{ label, values }]
  //  mode:   "band"（100% の帯。既定）か "pie"（円。区分が少なく、1つの全体を見せるとき）
  //  focus:  強調する区分の番号（0 から）、"max"、"none"（既定）
  //  digits: 割合の小数の桁（既定 0）
  function share(box, d) {
    var W = box._cw, H = box._ch, names = d.names || [];
    var rows = d.rows || [{ label: '', values: d.values || [] }];
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'class': 'chart-svg' });
    var on = focusSet(d, rows[0].values || []);
    var cls = function (i, n) { return 'c-m ' + (on[i] ? 'on' : 'c-m' + (n <= 1 ? 3 : 1 + Math.round(i * 4 / (n - 1)))); };
    var pct = function (v, sum) { return fmt(v / (sum || 1) * 100, d.digits || 0) + '%'; };
    if (d.mode === 'pie') {
      var vals = rows[0].values || [], sum = vals.reduce(function (a, b) { return a + b; }, 0), cx = W / 2, cy = H / 2, R = Math.min(W / 2 - 110, H / 2 - 30), a0 = -Math.PI / 2;
      vals.forEach(function (v, i) {
        var a1 = a0 + v / (sum || 1) * Math.PI * 2, mid = (a0 + a1) / 2, big = a1 - a0 > Math.PI ? 1 : 0;
        el('path', { d: 'M' + r1(cx) + ',' + r1(cy) + ' L' + r1(cx + R * Math.cos(a0)) + ',' + r1(cy + R * Math.sin(a0)) + ' A' + r1(R) + ',' + r1(R) + ' 0 ' + big + ' 1 ' + r1(cx + R * Math.cos(a1)) + ',' + r1(cy + R * Math.sin(a1)) + ' Z', 'class': cls(i, vals.length) + ' c-pie' }, svg);
        var lx = cx + (R + 14) * Math.cos(mid), ly = cy + (R + 14) * Math.sin(mid), right = Math.cos(mid) >= 0;
        text(svg, lx, ly - 9, names[i] || '', 'c-nm' + (on[i] ? ' on' : ''), right ? 'start' : 'end');
        text(svg, lx, ly + 9, pct(v, sum), 'c-val', right ? 'start' : 'end');
        a0 = a1;
      });
      return svg;
    }
    var multi = rows.length > 1, labW = rows.some(function (r) { return r.label; }) ? 96 : 0, headH = 30;
    var rh = (H - headH) / rows.length, bh = Math.min(rh * 0.6, 56), x0 = labW, bw = W - x0;
    if (multi) {  // 帯が2本以上のときは、上に凡例を置く
      var lx = x0;
      names.forEach(function (nm, i) {
        el('rect', { x: r1(lx), y: 4, width: 14, height: 14, 'class': cls(i, names.length) }, svg);
        text(svg, lx + 20, 11, nm, 'c-nm', 'start'); lx += 20 + String(nm).length * 16 + 18;
      });
    }
    rows.forEach(function (row, ri) {
      var vals = row.values || [], sum = vals.reduce(function (a, b) { return a + b; }, 0), cy = headH + rh * ri + rh / 2, x = x0;
      if (labW) text(svg, labW - 12, cy, row.label || '', 'c-nm', 'end');
      vals.forEach(function (v, i) {
        var w = v / (sum || 1) * bw;
        el('rect', { x: r1(x), y: r1(cy - bh / 2), width: r1(w), height: r1(bh), 'class': cls(i, vals.length) + ' c-sgm' }, svg);
        if (w >= 44) text(svg, x + w / 2, cy, pct(v, sum), 'c-in' + (on[i] ? '' : (1 + Math.round(i * 4 / Math.max(vals.length - 1, 1)) >= 4 && vals.length > 1 ? ' k' : ' dk')));
        if (!multi) text(svg, x + w / 2, cy - bh / 2 - 12, names[i] || '', 'c-nm' + (on[i] ? ' on' : ''));
        x += w;
      });
    });
    return svg;
  }

  // ---- 折れ線 ----
  // データ:
  //  x:      横軸の目盛りの名前の並び（年、月など）
  //  series: [{ name, values }]。値のない所は null
  //  label:  何の値かと単位（左上に書く）
  //  focus:  強調する系列の番号（0 から）か名前、"none"（既定。1本だけなら、その1本を強調する）
  //  zero:   false にすると、縦軸を 0 から始めない（変化の幅が小さいとき。既定は 0 から）
  //  split:  予測が始まる項目（名前か番号）。境目を描き、予測の側の線を破線にする
  //  cols:   true にすると、点を格子の列の中央にそろえる（棒の cols と同じ並び）。目盛りと系列の名前を描かず、点ごとに値を書く（桁は digits）。x の名前は棒の名前と同じ大きさで書き、x を省くと、下の名前の場所も取らない
  function line(box, d) {
    var W = box._cw, H = box._ch, ser = d.series || [], cols = d.cols === true;
    var xs = d.x || (cols && ser[0] ? (ser[0].values || []).map(function () { return ''; }) : []);
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'class': 'chart-svg' });
    var si = splitAt(d, xs), top = Math.max(d.label ? 30 : (cols ? 26 : 12), si > 0 ? 42 : 0), bot = H - (cols && !d.x ? 12 : 32), axW = cols ? 0 : 44;
    if (d.label) text(svg, 0, 10, d.label, 'c-un', 'start');
    var all = []; ser.forEach(function (s) { (s.values || []).forEach(function (v) { if (v !== null && v !== undefined) all.push(v); }); });
    var hi = Math.max.apply(null, all.concat([0])), lo = Math.min.apply(null, all.length ? all : [0]);
    var endW = Math.min(W * 0.25, 16 * Math.max.apply(null, ser.map(function (s) { return String(s.name || '').length; }).concat([0])) + 16);
    var x0 = axW + 16, x1 = W - endW - 8, n = xs.length;
    var tk = ticks(hi, lo, Math.floor((bot - top) / 32), d.zero === false), vmin = tk[0], vmax = tk[tk.length - 1];
    var X = cols ? function (i) { return W / Math.max(n, 1) * (i + 0.5); } : function (i) { return n > 1 ? x0 + (x1 - x0) * i / (n - 1) : (x0 + x1) / 2; };
    var Y = function (v) { return bot - (v - vmin) / ((vmax - vmin) || 1) * (bot - top); };
    if (!cols) tk.forEach(function (tv) {
      el('line', { x1: axW, y1: r1(Y(tv)), x2: r1(x1 + 8), y2: r1(Y(tv)), 'class': tv === vmin ? 'c-ax' : 'c-gd' }, svg);
      text(svg, axW - 8, Y(tv), fmt(tv), 'c-tick', 'end');
    });
    var every = Math.max(1, Math.ceil(n / 8));
    xs.forEach(function (nm, i) { if (i % every === 0 || i === n - 1) text(svg, X(i), bot + 16, nm, cols ? 'c-nm' : 'c-tick'); });
    var fi = ser.length === 1 ? 0 : -1;
    if (typeof d.focus === 'number') fi = d.focus;
    else if (d.focus === 'none') fi = -1;
    else if (typeof d.focus === 'string') ser.forEach(function (s, i) { if (s.name === d.focus) fi = i; });
    var order = ser.map(function (s, i) { return i; }).sort(function (a, b) { return (a === fi) - (b === fi); });   // 強調する線を最後に描いて、前に出す
    var cut = si;
    order.forEach(function (k) {
      var s = ser[k], pts = [], last = null, isOn = k === fi;
      (s.values || []).forEach(function (v, i) { if (v !== null && v !== undefined) { pts.push(r1(X(i)) + ',' + r1(Y(v))); last = [X(i), Y(v), v]; } });
      var lc = 'c-li c-s' + (Math.min(k, 5) + 1) + (isOn ? ' on' : '');
      if (cut > 0) {
        var ptsOf = function (a, b) { var o = []; (s.values || []).forEach(function (v, i) { if (i >= a && i <= b && v !== null && v !== undefined) o.push(r1(X(i)) + ',' + r1(Y(v))); }); return o.join(' '); };
        el('polyline', { points: ptsOf(0, cut - 1), 'class': lc }, svg);
        el('polyline', { points: ptsOf(cut - 1, n), 'class': lc + ' fc' }, svg);
      } else el('polyline', { points: pts.join(' '), 'class': lc }, svg);
      if (isOn || cols) (s.values || []).forEach(function (v, i) { if (v !== null && v !== undefined) el('circle', { cx: r1(X(i)), cy: r1(Y(v)), r: 4, 'class': 'c-lp' + (isOn ? ' on' : '') }, svg); });
      if (cols) { (s.values || []).forEach(function (v, i) { if (v !== null && v !== undefined) text(svg, X(i), Y(v) - 16, fmt(v, d.digits), 'c-val'); }); return; }
      if (last) {
        if (s.name) text(svg, last[0] + 12, last[1], s.name, 'c-nm' + (isOn ? ' on' : ''), 'start');
        if (isOn) text(svg, last[0], last[1] - 14, fmt(last[2]), 'c-val');
      }
    });
    if (cut > 0) cutMark(svg, (X(cut - 1) + X(cut)) / 2, 2, bot, 11, d.splitLabels);
    return svg;
  }

  // ---- 棒と折れ線を1つに（業績の推移など） ----
  // データ:
  //  x:       横軸の名前の並び（年度など）。省くと名前を書かず、下の場所も取らない（下に置く表の見出しを横軸の名前にするとき）
  //  bars:    [{ name, values, digits }]。同じ単位の系列（2〜3系列）。どれも 0 から描く
  //  overlap: true にすると、系列を1本の棒に重ねる（売上高の中に利益を描くように、大きい系列を先に書く）。既定は横に並べる
  //  line:    { name, values, unit }。単位の違う1系列（率など）を、棒に重ねて折れ線で描く。軸は描かない。点は項目の中央に置く
  //  values:  false にすると、棒と点の値を書かない（下に置く表で数字を見せるとき）。overlap のときは、外側の系列を棒の上、いちばん内側を棒の中、そのあいだを棒の右に書く
  //  legend:  false にすると、凡例を書かない（下に置く表の行の見出しを凡例にするとき）
  //  digits:  棒の値の小数の桁（系列ごとに bars[].digits でも書ける）。lineDigits: 折れ線の値の小数の桁
  //  lineTop, lineH: 折れ線が使う高さの範囲。描く範囲の上端から測った割合で、最大の値が lineTop、最小の値が lineH に来る（既定 0.3 と 0.72）
  //  split:   予測が始まる項目（名前か番号）。境目を描き、予測の側の棒を薄く、折れ線を破線にする
  // 棒の色は c-cb1〜3（変数 --chart-c1〜3）、折れ線は c-cl（--chart-cl）
  function combo(box, d) {
    var W = box._cw, H = box._ch, bars = d.bars || [], ln = d.line;
    var xs = d.x || [], n = xs.length || ((bars[0] && bars[0].values) || []).length;
    var showV = d.values !== false, showL = d.legend !== false;
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'class': 'chart-svg' });
    if (showL) {
      var lx = 0;
      bars.forEach(function (b, i) {
        el('rect', { x: lx, y: 4, width: 14, height: 14, 'class': 'c-cb' + (i + 1) }, svg);
        text(svg, lx + 20, 11, b.name || '', 'c-nm', 'start'); lx += 20 + String(b.name || '').length * 16 + 20;
      });
      if (ln) {
        el('line', { x1: lx, y1: 11, x2: lx + 22, y2: 11, 'class': 'c-cl' }, svg);
        el('circle', { cx: lx + 11, cy: 11, r: 4, 'class': 'c-clp' }, svg);
        text(svg, lx + 28, 11, ln.name || '', 'c-nm', 'start');
      }
    }
    var cut = splitAt(d, d.x || new Array(n).join(',').split(',').map(function (_, i) { return i; }));
    var top = (showL ? 34 : 4) + (cut > 0 ? 22 : 0), bot = H - (d.x ? 30 : 0), cw = W / Math.max(n, 1);
    var bTop = top + (showV ? 22 : 0);
    var lTop = bTop + (bot - bTop) * (d.lineTop || 0.3), lBot = bTop + (bot - bTop) * (d.lineH || 0.72);
    // 棒
    var all = []; bars.forEach(function (b) { (b.values || []).forEach(function (v) { all.push(v); }); });
    var hi = Math.max.apply(null, all.concat([0]));
    var Y = function (v) { return bot - v / (hi || 1) * (bot - bTop); };
    var ov = d.overlap === true;
    var gw = ov ? Math.min(cw * 0.5, 96) : Math.min(cw * 0.72, 64 * bars.length), bw = ov ? gw : gw / Math.max(bars.length, 1);
    for (var i = 0; i < n; i++) {
      var cx = cw * (i + 0.5);
      bars.forEach(function (b, j) {
        var v = (b.values || [])[i]; if (v === null || v === undefined) return;
        var x = ov ? cx - bw / 2 : cx - gw / 2 + bw * j, y = Y(Math.max(v, 0)), pad = ov ? 0 : 2;
        el('rect', { x: r1(x + pad), y: r1(y), width: r1(bw - pad * 2), height: r1(Math.max(bot - y, 0.5)), 'class': 'c-cb' + (j + 1) + (cut > 0 && i >= cut ? ' fc' : '') }, svg);
        if (!showV) return;
        var lab = fmt(v, b.digits !== undefined ? b.digits : d.digits);
        if (!ov || j === 0) { text(svg, x + bw / 2, y - 11, lab, 'c-val'); return; }
        // 重ねた棒の内側の系列: いちばん内側は、入るなら棒の中に白で。ほかは棒の右に、見えている帯の中ほどの高さで
        var inner = bars[j + 1] ? (bars[j + 1].values || [])[i] : null, yb = inner === null || inner === undefined ? bot : Y(Math.max(inner, 0));
        if (j === bars.length - 1 && bot - y >= 16) text(svg, cx, (y + bot) / 2, lab, 'c-in');
        else text(svg, x + bw + 8, (y + yb) / 2, lab, 'c-val', 'start');
      });
      if (xs[i] !== undefined) text(svg, cx, bot + 16, xs[i], 'c-nm');
    }
    el('line', { x1: 0, y1: r1(bot), x2: W, y2: r1(bot), 'class': 'c-ax' }, svg);
    // 折れ線（棒に重ねる）
    if (ln) {
      var lv = (ln.values || []).filter(function (v) { return v !== null && v !== undefined; });
      var lhi = Math.max.apply(null, lv), llo = Math.min.apply(null, lv);
      var LY = function (v) { return lhi === llo ? (lTop + lBot) / 2 : lBot - (v - llo) / (lhi - llo) * (lBot - lTop); };
      var pts = [];
      (ln.values || []).forEach(function (v, i) { if (v !== null && v !== undefined) pts.push(r1(cw * (i + 0.5)) + ',' + r1(LY(v))); });
      if (cut > 0) {
        var part = function (a, b) { var o = []; (ln.values || []).forEach(function (v, i) { if (i >= a && i <= b && v !== null && v !== undefined) o.push(r1(cw * (i + 0.5)) + ',' + r1(LY(v))); }); return o.join(' '); };
        el('polyline', { points: part(0, cut - 1), 'class': 'c-cl' }, svg);
        el('polyline', { points: part(cut - 1, n), 'class': 'c-cl fc' }, svg);
      } else el('polyline', { points: pts.join(' '), 'class': 'c-cl' }, svg);
      (ln.values || []).forEach(function (v, i) {
        if (v === null || v === undefined) return;
        el('circle', { cx: r1(cw * (i + 0.5)), cy: r1(LY(v)), r: 4, 'class': 'c-clp' }, svg);
        if (showV) text(svg, cw * (i + 0.5), LY(v) - 16, fmt(v, d.lineDigits) + (ln.unit || ''), 'c-val');
      });
    }
    if (cut > 0) cutMark(svg, cw * cut, top - 20, bot, top - 11, d.splitLabels);
    return svg;
  }

  var types = { waterfall: waterfall, mekko: mekko, scatter: scatter, area: area, multiples: multiples, schedule: schedule, bar: bar, share: share, line: line, combo: combo };

  // 箱の大きさ。1枚表示で見ていないページは display:none で、clientWidth が 0 になる。
  // そのときは style に書いた幅と高さ（計算済みの値）を使う。それも取れなければ、表示されたときに描く（下の ResizeObserver）
  function size(box) {
    var w = box.clientWidth, h = box.clientHeight;
    if (!w || !h) { var cs = getComputedStyle(box); w = parseFloat(cs.width) || parseFloat(box.style.width) || 0; h = parseFloat(cs.height) || parseFloat(box.style.height) || 0; }
    return [w, h];
  }
  var watch = window.ResizeObserver ? new ResizeObserver(function (es) {
    es.forEach(function (e) {
      var b = e.target, r = size(b);
      if (r[0] && r[1] && (r[0] !== b._cw || r[1] !== b._ch)) draw(b);   // 表示されて大きさが変わったら描き直す
    });
  }) : null;
  function draw(box) {
    var fn = types[box.getAttribute('data-chart')];
    var src = box.querySelector('script[type="application/json"]');
    if (!fn || !src) return;
    var r = size(box);
    if (!r[0] || !r[1]) return;   // 大きさが取れないうちは描かない（表示されたら ResizeObserver が描く）
    var data;
    try { data = JSON.parse(src.textContent); } catch (e) { box.setAttribute('data-chart-error', 'データの JSON を読めない: ' + e.message); return; }
    box._cw = r[0]; box._ch = r[1];
    var old = box.querySelector('svg.chart-svg'); if (old) old.remove();
    try { box.appendChild(fn(box, data)); box.removeAttribute('data-chart-error'); }
    catch (e) { box.setAttribute('data-chart-error', String(e && e.message || e)); }
  }
  // ページの [data-chart] をすべて描く（描き直すときにも呼べる）。画面の縮小図（ページの複製）の中も描く
  function render(root) {
    [].forEach.call((root || document).querySelectorAll('[data-chart]'), function (box) {
      if (watch && !box._watched) { watch.observe(box); box._watched = true; }
      draw(box);
    });
  }
  window.Charts = { render: render, types: types, ticks: ticks };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { render(); });
  else render();
})();
