/* スライドの HTML（印刷用の表示 ?print）から、PPTX に置くものを拾い出す。export_pptx.py がページに差し込んで使う。
   ページごとに、テンプレートのプレースホルダーに入れるもの（タイトル、リード文、表紙の副題）と、
   本文の図形（箱、文字、画像、SVG、画像にするもの）を、ページの左上を原点にした px で返す。

   - 疑似要素（::before / ::after）は、計算済みのスタイルを写した span に置き換えてから測る（矢印、記号、帯など）
   - 文字はブラウザが折り返した位置で行に分ける（PowerPoint の折り返しに任せると行が変わるため）
   - data-pptx="image" の要素は画像（スクリーンショットの切り抜き）、data-pptx="skip" の要素は置かない
   - テーマの飾り（ロゴ、罫線、表紙の縦棒、章扉の背景、ページ番号、著作権の表示）はテンプレートが持つので拾わない */
(() => {
  const SKIP = 'aside,.draft,.ghost,.pg,.note,.deck-info,script,style,template,[data-pptx="skip"]';
  const warn = [];
  const css = document.createElement('style');
  css.textContent = '.__nb::before{content:none!important}.__na::after{content:none!important}';
  document.head.appendChild(css);

  const rgba = s => {
    const m = /rgba?\(([^)]+)\)/.exec(s || '');
    if (!m) return null;
    const p = m[1].split(/[\s,/]+/).filter(Boolean).map(Number);
    const a = p.length > 3 ? p[3] : 1;
    if (a <= 0) return null;
    return { c: p.slice(0, 3).map(v => Math.round(v).toString(16).padStart(2, '0')).join('').toUpperCase(), a };
  };
  const num = v => parseFloat(v) || 0;
  const r1 = v => Math.round(v * 10) / 10;

  // 計算済み background-image は関数内にもカンマを含む。最上位だけを分ける。
  function cssParts(s) {
    const out = []; let depth = 0, start = 0;
    for (let i = 0; i < s.length; i++) {
      if (s[i] === '(') depth++;
      else if (s[i] === ')') depth--;
      else if (s[i] === ',' && depth === 0) { out.push(s.slice(start, i).trim()); start = i + 1; }
      if (depth < 0) return null;
    }
    if (depth !== 0) return null;
    out.push(s.slice(start).trim());
    return out;
  }

  function gradientOf(bg, g) {
    const m = /^(linear|radial)-gradient\((.*)\)$/s.exec(bg.trim());
    if (!m) return null;
    const parts = cssParts(m[2]);
    if (!parts || parts.length < 2) return null;
    const kind = m[1];
    let deg = 180, cx = 50, cy = 50, radius = 0;
    if (kind === 'linear') {
      const head = parts[0].toLowerCase();
      if (/^-?[\d.]+deg$/.test(head)) { deg = parseFloat(head); parts.shift(); }
      else if (/^to (?:top|bottom|left|right)(?: (?:top|bottom|left|right))?$/.test(head)) {
        const x = (head.includes('right') ? 1 : 0) - (head.includes('left') ? 1 : 0);
        const y = (head.includes('bottom') ? 1 : 0) - (head.includes('top') ? 1 : 0);
        if (!x && !y) return null;
        deg = (Math.atan2(x * g.w, -y * g.h) * 180 / Math.PI + 360) % 360;
        parts.shift();
      }
    } else {
      const head = parts[0].toLowerCase();
      const rm = /^circle(?: farthest-corner)?(?: at (-?[\d.]+)% (-?[\d.]+)%)?$/.exec(head);
      if (rm) {
        if (rm[1] !== undefined) { cx = Number(rm[1]); cy = Number(rm[2]); }
        parts.shift();
      } else if (!/^(?:rgba?\(|#)/.test(head)) return null;
      if (cx < 0 || cx > 100 || cy < 0 || cy > 100) return null;
      radius = Math.max(...[0, 1].flatMap(x => [0, 1].map(y => Math.hypot(g.w * (x - cx / 100), g.h * (y - cy / 100)))));
    }
    if (parts.length < 2) return null;
    const line = Math.abs(g.w * Math.sin(deg * Math.PI / 180)) + Math.abs(g.h * Math.cos(deg * Math.PI / 180));
    const stops = [];
    for (const part of parts) {
      const sm = /^(rgba?\([^)]*\)|#[\da-fA-F]{3,8})(?:\s+(-?[\d.]+)(%|px))?(?:\s+(-?[\d.]+)(%|px))?$/.exec(part);
      if (!sm) return null;
      let col = rgba(sm[1]);
      if (!col && /^rgba?\(/.test(sm[1])) {
        const values = sm[1].match(/-?[\d.]+/g)?.map(Number) || [];
        if (values.length >= 4 && values[3] === 0) col = { c: values.slice(0, 3).map(v => Math.round(v).toString(16).padStart(2, '0')).join('').toUpperCase(), a: 0 };
      }
      if (!col && sm[1][0] === '#') {
        const hex = sm[1].slice(1);
        if ([3, 4, 6, 8].includes(hex.length)) {
          const expanded = hex.length <= 4 ? [...hex].map(c => c + c).join('') : hex;
          col = { c: expanded.slice(0, 6).toUpperCase(), a: expanded.length === 8 ? parseInt(expanded.slice(6), 16) / 255 : 1 };
        }
      }
      if (!col) return null;
      for (const [value, unit] of [[sm[2], sm[3]], ...(sm[4] === undefined ? [] : [[sm[4], sm[5]]])]) {
        const pos = value === undefined ? null : Number(value) * (unit === '%' ? 0.01 : 1 / (kind === 'linear' ? line : radius));
        if (pos !== null && !Number.isFinite(pos)) return null;
        stops.push({ ...col, pos });
      }
    }
    if (stops.length < 2) return null;
    if (stops[0].pos === null) stops[0].pos = 0;
    if (stops[stops.length - 1].pos === null) stops[stops.length - 1].pos = 1;
    let previous = stops[0].pos;
    for (let i = 1; i < stops.length; i++) if (stops[i].pos !== null) {
      stops[i].pos = Math.max(stops[i].pos, previous);
      previous = stops[i].pos;
    }
    for (let i = 1; i < stops.length; i++) if (stops[i].pos === null) {
      let j = i; while (j < stops.length && stops[j].pos === null) j++;
      const a = stops[i - 1].pos, b = stops[j].pos;
      for (let k = i; k < j; k++) stops[k].pos = a + (b - a) * (k - i + 1) / (j - i + 1);
      i = j;
    }
    return { kind, deg, cx, cy, stops: stops.map(s => ({ c: s.c, a: s.a, pos: Math.max(0, Math.min(1, s.pos)) })) };
  }

  // 疑似要素を span にする。中身が文字列でないもの（counter() など）は、その span を画像にする
  // 疑似要素はすべて先に読んでから span を入れる。span を入れると :first-child や :only-child の当たり方が変わるので、
  // span を入れた要素とその子は、入れる前の計算済みのスタイルに止める（要因の分解の葉の幅や枝の線の長さが変わらないように。2026-11-15）
  function materialize(root) {
    const els = [root, ...root.querySelectorAll('*')];
    const todo = [];
    for (const el of els) {
      if (el.closest(SKIP) || el.closest('svg')) continue;
      if (el.closest('table[data-pptx="table"]') && !el.closest('[data-pptx-g]')) continue;   // 表の文字は tables.js が読んだ
      for (const [pseudo, cls, before] of [['::before', '__nb', true], ['::after', '__na', false]]) {
        const cs = getComputedStyle(el, pseudo);
        const content = cs.content;
        if (!content || content === 'none' || content === 'normal') continue;
        const span = document.createElement('span');
        for (let i = 0; i < cs.length; i++) {
          const k = cs[i];
          if (k === 'content') continue;
          span.style.setProperty(k, cs.getPropertyValue(k));
        }
        // 文字列と open-quote / close-quote（quotes の1組目）は文字にする
        const q = (getComputedStyle(el).quotes.match(/"((?:[^"\\]|\\.)*)"/g) || ['"“"', '"”"']).map(s => s.slice(1, -1));
        let text = '';
        const rest = content.replace(/"((?:[^"\\]|\\.)*)"|open-quote|close-quote|no-open-quote|no-close-quote/g, m => {
          if (m === 'open-quote') text += q[0] || '';
          else if (m === 'close-quote') text += q[1] || '';
          else if (m[0] === '"') text += m.slice(1, -1).replace(/\\(.)/g, '$1');
          return '';
        }).trim();
        if (text) span.textContent = text;
        if (rest) span.setAttribute('data-pptx', 'image');   // counter()、attr()、url() は画像で写す
        span.setAttribute('data-pseudo', pseudo);
        todo.push([el, span, before, cls]);
      }
    }
    const snap = e => { const cs = getComputedStyle(e), m = {}; for (let i = 0; i < cs.length; i++) m[cs[i]] = cs.getPropertyValue(cs[i]); return m; };
    const hosts = [...new Set(todo.map(t => t[0]))];
    const frozen = [...new Set(hosts.flatMap(h => [h, ...h.children]))].map(e => [e, snap(e)]);
    for (const [el, span, before, cls] of todo) {
      if (before) el.insertBefore(span, el.firstChild); else el.appendChild(span);
      el.classList.add(cls);
    }
    for (const [e, m] of frozen) {
      const cs = getComputedStyle(e);
      for (const k in m) if (cs.getPropertyValue(k) !== m[k]) e.style.setProperty(k, m[k], 'important');
    }
  }

  // 祖先の transform の回転と opacity を足し合わせる
  function chain(el, top) {
    let rot = 0, op = 1;
    for (let e = el; e && e !== top.parentElement; e = e.parentElement) {
      const cs = getComputedStyle(e);
      op *= num(cs.opacity === '' ? 1 : cs.opacity);
      const m = /matrix\(([^)]+)\)/.exec(cs.transform);
      if (m) { const [a, b] = m[1].split(',').map(Number); rot += Math.atan2(b, a) * 180 / Math.PI; }
    }
    return { rot: Math.round(rot * 10) / 10, op };
  }

  // 回転を外した箱（中心はそのまま、幅と高さは回す前）
  function geom(el, o, rot) {
    const r = el.getBoundingClientRect();
    let w = r.width, h = r.height;
    if (rot && el.offsetWidth !== undefined) { w = el.offsetWidth; h = el.offsetHeight; }
    const cx = r.left + r.width / 2 - o.left, cy = r.top + r.height / 2 - o.top;
    return { x: r1(cx - w / 2), y: r1(cy - h / 2), w: r1(w), h: r1(h) };
  }

  function side(cs, s) {
    const w = num(cs[`border${s}Width`]), st = cs[`border${s}Style`], c = rgba(cs[`border${s}Color`]);
    return w > 0 && c && st !== 'none' && st !== 'hidden' ? { w, st, c: c.c, a: c.a } : null;
  }

  function clipPoints(cp, g) {
    const m = /^polygon\((.*)\)$/.exec(cp);
    if (!m) return null;
    // 点は「x y」。calc(100% - 30px) のような式は、% を長さに直して四則演算で求める
    const pts = m[1].replace(/^\s*(nonzero|evenodd)\s*,/, '').split(/,(?![^(]*\))/).map(pt => {
      const parts = pt.trim().match(/calc\([^)]*\)|\S+/g) || [];
      const v = (s, len) => {
        const e = (s || '').replace(/calc/g, '').replace(/(-?[\d.]+)%/g, (_, a) => `(${len * a / 100})`).replace(/px/g, '');
        if (!/^[\d.\s+\-*/()]+$/.test(e)) return NaN;
        try { return Function(`return (${e})`)(); } catch (_) { return NaN; }
      };
      return [r1(g.x + v(parts[0], g.w)), r1(g.y + v(parts[1], g.h))];
    });
    return pts.length >= 3 && pts.every(p => p.every(Number.isFinite)) ? pts : null;
  }

  function shadowOf(cs) {
    const s = cs.boxShadow;
    if (!s || s === 'none' || /inset/.test(s)) return null;
    const first = s.split(/,(?![^(]*\))/)[0];
    const c = rgba(first);
    const n = first.replace(/rgba?\([^)]*\)/, '').trim().split(/\s+/).map(num);
    if (!c) return null;
    return { x: n[0] || 0, y: n[1] || 0, blur: n[2] || 0, spread: n[3] || 0, c: c.c, a: c.a };
  }

  // data-pptx-adj="0.2,0.6" の調整値（0〜1 の比を、図形の調整値の順に。吹き出しの尻尾の位置など）
  function adjOf(el) {
    const v = el.getAttribute('data-pptx-adj');
    if (!v) return null;
    const a = v.split(/[\s,]+/).filter(Boolean).map(Number);
    return a.length && a.every(Number.isFinite) ? a : null;
  }

  function boxItem(el, cs, o, ch) {
    const g = geom(el, o, ch.rot);
    if (g.w < 0.5 && g.h < 0.5) return null;
    const fill = rgba(cs.backgroundColor);
    const sides = ['Top', 'Right', 'Bottom', 'Left'].map(s => side(cs, s));
    const shadow = shadowOf(cs);
    const bg = cs.backgroundImage && cs.backgroundImage !== 'none' ? cs.backgroundImage : null;
    const cp = cs.clipPath && cs.clipPath !== 'none' ? cs.clipPath : null;
    const ol = num(cs.outlineWidth) > 0 && cs.outlineStyle !== 'none' ? rgba(cs.outlineColor) : null;
    // mask-image で形を抜いたアイコン（背景色で塗った SVG）は、SVG の画像として置く
    const mask = cs.webkitMaskImage || cs.maskImage;
    if (mask && mask !== 'none') {
      const u = /url\("?([^")]+)"?\)/.exec(mask);
      if (u && fill) return { t: 'mask', ...g, rot: ch.rot, op: ch.op, url: new URL(u[1], location.href).href, fill };
      return { t: 'raster', ...g, rot: 0, why: 'mask-image' };
    }
    if (!fill && !sides.some(Boolean) && !shadow && !bg && !ol) return null;
    // border で作った三角（中身の幅と高さが 0 で、色の付いた辺が1つだけ）。色の辺の反対を向く
    const bw = ['Top', 'Right', 'Bottom', 'Left'].map(s => num(cs[`border${s}Width`]));
    const colored = sides.map((sd, k) => sd ? k : -1).filter(k => k >= 0);
    if (!fill && colored.length === 1 && g.w - bw[1] - bw[3] < 0.5 && g.h - bw[0] - bw[2] < 0.5) {
      const k = colored[0], sd = sides[k];
      return { t: 'tri', ...g, rot: ch.rot, op: ch.op, dir: ['down', 'left', 'up', 'right'][k], fill: { c: sd.c, a: sd.a } };
    }
    const item = { t: 'box', ...g, rot: ch.rot, op: ch.op, fill, sides, shadow };
    const rad = cs.borderTopLeftRadius;
    item.radius = rad.endsWith('%') ? Math.min(g.w, g.h) * parseFloat(rad) / 100 : num(rad);
    if (bg) {
      const grad = gradientOf(bg, g);
      if (grad) item.gradient = grad;
      else if (/url\(/.test(bg) && !/gradient\(/.test(bg)) return { t: 'raster', ...g, rot: 0, why: '背景画像' };
      else {
        const stop = rgba(bg);
        if (stop) item.fill = stop;
        warn.push(`読めないグラデーションを1色で塗った（${el.className || el.tagName}）`);
      }
    }
    // data-pptx-shape="up_arrow" などで、PowerPoint の既定の図形を指定できる（"freeform" でフリーフォームのまま）
    const hint = el.getAttribute('data-pptx-shape');
    if (hint) item.shape = hint;
    const adj = adjOf(el);
    if (adj) item.adj = adj;
    if (cp) {
      const pts = clipPoints(cp, g);
      if (pts) item.clip = pts;
      else if (!hint || hint === 'freeform') return { t: 'raster', ...g, rot: 0, why: 'clip-path' };
    }
    if (ol) {
      const ow = num(cs.outlineWidth), off = num(cs.outlineOffset);
      item.outline = { w: ow, off, st: cs.outlineStyle, c: ol.c, a: ol.a };
    }
    return item;
  }

  // 文字: el の中のインラインの文字を、ブラウザの行に分けて拾う
  const isInline = cs => cs.display === 'inline' || cs.display === 'contents';
  // flexItems: el が flex のとき、直下の子（ブロック扱いになる）の文字も拾う。プレースホルダーに入れるタイトル（下寄せの flex）の <small> など
  function textItem(el, cs, o, ch, flexItems) {
    const chars = [];   // {ch, k, r} k はランの書式の鍵
    const styles = {};
    let hard = false;
    const walk = node => {
      for (const n of node.childNodes) {
        if (n.nodeType === 3) {
          const pcs = getComputedStyle(n.parentElement);
          const fam = pcs.fontFamily;
          let deco = null;   // 下線と取り消し線は、祖先に指定したものも文字に掛かる
          for (let e = n.parentElement; e && !deco; e = e === el ? null : e.parentElement) {
            const ecs = getComputedStyle(e);
            if (/underline|line-through/.test(ecs.textDecorationLine)) deco = ecs;
          }
          const st = {
            size: num(pcs.fontSize), b: num(pcs.fontWeight) >= 600, i: pcs.fontStyle === 'italic',
            u: deco && /underline/.test(deco.textDecorationLine) ? (rgba(deco.textDecorationColor) || { c: '000000' }).c : false,
            s: !!deco && /line-through/.test(deco.textDecorationLine),
            // 等幅かは、書体の並びの1つ目で見る（BIZ UDPゴシックのような本文の書体を等幅と取り違えないように。2026-11-15）
            mono: /Consolas|monospace|Courier|Menlo|Monaco|BIZ UDGothic|MS Gothic/i.test(fam.split(',')[0]),
            ls: pcs.letterSpacing === 'normal' ? 0 : num(pcs.letterSpacing), col: rgba(pcs.color) || { c: '000000', a: 1 },
            hl: rgba(pcs.backgroundColor),
            baseline: n.parentElement.closest('sup') || pcs.verticalAlign === 'super' ? 30000
              : n.parentElement.closest('sub') || pcs.verticalAlign === 'sub' ? -25000 : 0
          };
          // PowerPoint は上付きと下付きの文字を、指定の大きさの約3分の2に縮めて描く。HTML の大きさに見えるように、割り戻して書く
          if (st.baseline) st.size = Math.round(st.size / 0.67 * 10) / 10;
          const k = JSON.stringify(st);
          styles[k] = st;
          const range = document.createRange();
          for (let i = 0; i < n.data.length; i++) {
            range.setStart(n, i); range.setEnd(n, i + 1);
            const rs = range.getClientRects();
            if (!rs.length) continue;
            const r = rs[rs.length - 1];
            let c = n.data[i];
            if (/[ \t\n\r\f]/.test(c)) { if (r.width < 0.5) continue; c = ' '; }   // 全角の空白はそのまま残す
            chars.push({ c, k, r, hard });
            hard = false;
          }
        } else if (n.nodeType === 1) {
          if (n.matches(SKIP)) continue;
          const ncs = getComputedStyle(n);
          if (ncs.display === 'none') continue;
          if (n.tagName === 'BR') { hard = true; continue; }
          const flexChild = flexItems && node === el && /flex|grid/.test(cs.display);
          if ((isInline(ncs) || flexChild) && !n.matches('svg,img') && n.getAttribute('data-pptx') !== 'image') walk(n);
        }
      }
    };
    walk(el);
    while (chars.length && chars[0].c === ' ') chars.shift();
    if (!chars.length || chars.every(x => x.c === ' ')) return null;
    const vert = /vertical/.test(cs.writingMode);
    // 行に分ける（文字の上端が、いまの行の下端から文字の高さの半分より下なら次の行）。
    // 大きさの違う文字（数字の横の小さな単位など）は、上端がずれても同じ行にする（2026-11-15）
    const lines = [];
    let cur = null;
    for (const x of chars) {
      if (!cur || x.hard || (!vert && !ch.rot && x.r.top > cur.bottom - Math.min(x.r.height, cur.h) * 0.5)) {
        cur = { top: x.r.top, left: x.r.left, bottom: x.r.bottom, h: x.r.height, chars: [], hard: x.hard || !lines.length };
        lines.push(cur);
      }
      cur.chars.push(x);
      cur.left = Math.min(cur.left, x.r.left);
      cur.bottom = Math.max(cur.bottom, x.r.bottom);
      if (x.r.height > 0) cur.h = Math.min(cur.h || x.r.height, x.r.height);
    }
    let L = Infinity, T = Infinity, R = -Infinity, B = -Infinity;
    for (const x of chars) { L = Math.min(L, x.r.left); T = Math.min(T, x.r.top); R = Math.max(R, x.r.right); B = Math.max(B, x.r.bottom); }
    // 段落（<br> で分かれる）> 行（ブラウザの折り返し）> ラン（同じ書式の続き）
    const paras = [];
    for (const ln of lines) {
      while (ln.chars.length && ln.chars[ln.chars.length - 1].c === ' ') ln.chars.pop();
      while (ln.chars.length && ln.chars[0].c === ' ') ln.chars.shift();
      if (!ln.chars.length) continue;
      const runs = [];
      let prev = null;
      for (const x of ln.chars) {
        // 文字の間の空き（インラインの丸数字、margin など、文字にならないもの）は、全角と半角の空白で埋める
        if (prev && !vert && !ch.rot) {
          const gap = x.r.left - prev.r.right - styles[prev.k].ls;
          // 大きさの違う文字のあいだは、字面の外形の差だけでも空いて見える。そこで、大きさが違うときは、
          // 小さい方の文字で測って 0.35 字より広い空き（margin など、本当に空けたもの）だけを、小さい方の文字の空白で埋める。
          // 上付きと下付きの前後には空白を足さない
          const same = styles[x.k].size === styles[prev.k].size;
          const k = same || styles[x.k].size < styles[prev.k].size ? (same ? prev.k : x.k) : prev.k;
          const em = styles[k].size;
          if (!styles[x.k].baseline && !styles[prev.k].baseline &&
              gap > em * (same ? 0.15 : 0.35) && x.c !== ' ' && prev.c !== ' ') {
            const fw = Math.floor(gap / em), hw = Math.max(fw ? 0 : 1, Math.round((gap - fw * em) / (em * 0.3)));
            const fill = '　'.repeat(fw) + ' '.repeat(hw);
            const last = runs[runs.length - 1];
            if (last && last.k === k) last.text += fill; else runs.push({ k, text: fill });
          }
        }
        const last = runs[runs.length - 1];
        if (last && last.k === x.k) last.text += x.c; else runs.push({ k: x.k, text: x.c });
        prev = x;
      }
      const line = { runs: runs.map(r => ({ text: r.text, ...styles[r.k] })), indent: r1(ln.left - L) };
      if (ln.hard || !paras.length) paras.push({ lines: [line] }); else paras[paras.length - 1].lines.push(line);
    }
    const tops = lines.map(l => l.top);
    const pitch = tops.length > 1 ? (tops[tops.length - 1] - tops[0]) / (tops.length - 1) : null;
    let align = { center: 'center', right: 'right', end: 'right', '-webkit-center': 'center' }[cs.textAlign] || 'left';
    if (align === 'left' && /flex/.test(cs.display) && cs.justifyContent === 'center') align = 'center';
    let g = { x: r1(L - o.left), y: r1(T - o.top), w: r1(R - L), h: r1(B - T) };
    if (ch.rot || vert) g = geom(el, o, ch.rot);
    // 箇条書きの記号（li の ::marker）。PowerPoint の箇条書きの書式で付ける
    let bullet = null;
    if (cs.display === 'list-item' && cs.listStyleType !== 'none') {
      const mk = getComputedStyle(el, '::marker');
      const idx = [...el.parentElement.children].filter(c => c.tagName === 'LI').indexOf(el) + num(el.parentElement.getAttribute('start') || 1);
      bullet = { type: cs.listStyleType, c: (rgba(mk.color) || rgba(cs.color) || { c: '000000' }).c,
                 size: num(mk.fontSize) || num(cs.fontSize), start: idx, gap: num(cs.fontSize) * 1.1 };
    }
    // 縦書きが1列か（縦の軸の言葉など）。1列なら PPTX で折り返さない（字幅が広く、最後の字が次の列に回るため。2026-11-15）
    const vcol = vert && R - L < Math.max(...chars.map(x => x.r.width)) * 1.5;
    return { t: 'text', ...g, rot: ch.rot, op: ch.op, align, vert, vcol, pitch: pitch && r1(pitch),
             lineHeight: num(cs.lineHeight) || num(cs.fontSize) * 1.2, paras, bullet };
  }

  // SVG を、PowerPoint の図形に分解できる形（四角、円、線、折れ線、多角形、文字）に読み替える（2026-11-19）。
  // 座標はページの左上からの px。分解できないもの（切り抜き、マスク、グラデーション、中の画像や use、回した文字）が
  // 1つでもあれば null を返し、呼び出し側は今までどおり SVG の画像で置く。アイコン（data-icon、.ic）は画像のまま
  function svgShapes(el, o) {
    if (el.getAttribute('data-icon') || el.classList.contains('ic')) return { why: null };
    const bad = el.querySelector('image,use,foreignObject,textPath,pattern,mask,filter,linearGradient,radialGradient');
    if (bad) return { why: `${bad.tagName} を含む` };
    const out = [];
    const inDefs = d => d.closest('defs,marker,clipPath,symbol,mask,pattern');
    const P = (m, x, y) => [r1(m.a * x + m.c * y + m.e - o.left), r1(m.b * x + m.d * y + m.f - o.top)];
    const alpha = d => { let a = 1; for (let e = d; e && e !== el.parentNode; e = e.parentNode) { if (e.nodeType === 1) a *= num(getComputedStyle(e).opacity || 1); } return a; };
    const paint = (v, op) => { if (!v || v === 'none' || /url\(/.test(v)) return null; const c = rgba(v); return c ? { c: c.c, a: c.a * op } : null; };
    const dashOf = cs => { const v = cs.strokeDasharray; if (!v || v === 'none') return null; const f = num(v.split(/[\s,]+/)[0]); return f <= num(cs.strokeWidth) * 1.2 ? 'dot' : 'dash'; };
    const hasMark = (cs, k) => { const v = cs[k]; return !!v && v !== 'none'; };
    // CSS の filter: drop-shadow() の影。図形か、SVG の中の親（g）に付いたものを拾う
    const dropOf = d => { for (let e = d; e && e !== el.parentNode; e = e.parentNode) { if (e.nodeType !== 1) continue; const m = /drop-shadow\((.*)\)/.exec(getComputedStyle(e).filter || ''); if (m) return shadowOf({ boxShadow: m[1] }); } return null; };
    // 点列を間引く（ほぼ一直線の点を落とす）
    const simplify = (pts, eps) => {
      if (pts.length < 3) return pts;
      const [fx, fy] = pts[0], [lx, ly] = pts[pts.length - 1];
      if (pts.length > 4 && Math.hypot(lx - fx, ly - fy) < 0.5) {  // 閉じた線は、いちばん遠い点で2つに割ってから間引く
        let mi = 1, md = 0; pts.forEach((q, i) => { const dd = Math.hypot(q[0] - fx, q[1] - fy); if (dd > md) { md = dd; mi = i; } });
        const a = simplify(pts.slice(0, mi + 1), eps), b = simplify(pts.slice(mi), eps);
        return a.concat(b.slice(1));
      }
      const keep = new Array(pts.length).fill(false); keep[0] = keep[pts.length - 1] = true;
      const st = [[0, pts.length - 1]];
      while (st.length) {
        const [a, b] = st.pop(); let mx = 0, mi = -1;
        const [ax, ay] = pts[a], [bx, by] = pts[b], L = Math.hypot(bx - ax, by - ay) || 1;
        for (let i = a + 1; i < b; i++) { const d = Math.abs((bx - ax) * (ay - pts[i][1]) - (ax - pts[i][0]) * (by - ay)) / L; if (d > mx) { mx = d; mi = i; } }
        if (mx > eps && mi > 0) { keep[mi] = true; st.push([a, mi], [mi, b]); }
      }
      return pts.filter((_, i) => keep[i]);
    };
    // 円、楕円、四角を、ページの座標の多角形にする（切り抜きの計算に使う）
    function shapePoly(c) {
      const m = c.getScreenCTM(); if (!m) return null;
      const a = n => num(c.getAttribute(n)), t = c.tagName.toLowerCase(), pts = [];
      if (t === 'rect') { const x = a('x'), y = a('y'), w = a('width'), h = a('height'); for (const [px, py] of [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]) pts.push(P(m, px, py)); }
      else { const cx = a('cx'), cy = a('cy'), rx = t === 'circle' ? a('r') : a('rx'), ry = t === 'circle' ? a('r') : a('ry');
             for (let i = 0; i < 72; i++) { const th = i / 72 * 2 * Math.PI; pts.push(P(m, cx + rx * Math.cos(th), cy + ry * Math.sin(th))); } }
      return pts;
    }
    // path や polygon の切り抜きの形を、ページの座標の多角形にする。座標は切り抜かれる要素と同じ座標系（既定の userSpaceOnUse）
    function pathPoly(c, target) {
      const m = target.getScreenCTM(); if (!m || !c.getTotalLength) return null;
      const L = c.getTotalLength(), pts = [];
      for (let s2 = 0; s2 <= L; s2 += Math.max(0.5, L / 400)) { const q = c.getPointAtLength(s2); pts.push(P(m, q.x, q.y)); }
      return simplify(pts, 0.3);
    }
    // 多角形 subj を、凸の多角形 clip で切り取る（Sutherland–Hodgman）
    function clipTo(subj, clip) {
      let out = subj; const n = clip.length;
      let area = 0; for (let i = 0; i < n; i++) { const [x1, y1] = clip[i], [x2, y2] = clip[(i + 1) % n]; area += x1 * y2 - x2 * y1; }
      const sgn = area >= 0 ? 1 : -1;
      const inside = (p, a, b) => sgn * ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) >= 0;
      const cross = (p, q, a, b) => { const A1 = q[1] - p[1], B1 = p[0] - q[0], C1 = A1 * p[0] + B1 * p[1], A2 = b[1] - a[1], B2 = a[0] - b[0], C2 = A2 * a[0] + B2 * a[1], D = A1 * B2 - A2 * B1;
                                     return D ? [r1((B2 * C1 - B1 * C2) / D), r1((A1 * C2 - A2 * C1) / D)] : p; };
      for (let i = 0; i < n && out.length; i++) {
        const a = clip[i], b = clip[(i + 1) % n], inp = out; out = [];
        for (let j = 0; j < inp.length; j++) {
          const p = inp[j], q = inp[(j + 1) % inp.length], pi = inside(p, a, b), qi = inside(q, a, b);
          if (pi) { out.push(p); if (!qi) out.push(cross(p, q, a, b)); } else if (qi) out.push(cross(p, q, a, b));
        }
      }
      return out;
    }
    for (const d of el.querySelectorAll('rect,circle,ellipse,line,polyline,polygon,path,text')) {
      if (inDefs(d)) continue;
      const cs = getComputedStyle(d);
      if (cs.display === 'none' || cs.visibility === 'hidden') continue;
      if (cs.mask && cs.mask !== 'none') return { why: 'マスクを含む' };
      // 切り抜きは、切り抜く形が円、楕円、四角の1つだけ（凸の形）なら、多角形どうしの切り取りで図形にする
      let clipPoly = null, clipEl = null, clipConvex = false;
      for (let e = d; e && e !== el; e = e.parentNode) {
        const ref = ((e.getAttribute && e.getAttribute('clip-path')) || '').match(/url\(["']?#([^"')]+)["']?\)/);
        if (ref) {
          if (clipEl) return { why: '切り抜き（clip-path）を重ねて含む' };
          const cp = document.getElementById(ref[1]);
          if (!cp || cp.children.length !== 1 || !/^(circle|ellipse|rect|path|polygon)$/i.test(cp.children[0].tagName)) return { why: '切り抜き（clip-path）を含む' };
          clipEl = cp.children[0]; clipConvex = /^(circle|ellipse|rect)$/i.test(clipEl.tagName);
        }
      }
      if (!clipEl && cs.clipPath && cs.clipPath !== 'none') return { why: '切り抜き（clip-path）を含む' };
      if (clipEl) {
        clipPoly = clipConvex ? shapePoly(clipEl) : pathPoly(clipEl, d);
        if (!clipPoly) return { why: '切り抜き（clip-path）を含む' };
      }
      if (/url\(/.test(cs.fill) || /url\(/.test(cs.stroke)) return { why: 'グラデーションか模様の塗りを含む' };
      const m = d.getScreenCTM(); if (!m) continue;
      const k = Math.sqrt(Math.abs(m.a * m.d - m.b * m.c)) || 1;
      const op = alpha(d), axis = Math.abs(m.b) < 1e-6 && Math.abs(m.c) < 1e-6;
      const tag = d.tagName.toLowerCase();
      if (tag === 'text') {
        const t = d.textContent.replace(/[ \t\r\n]+/g, ' ').replace(/^[ ]+|[ ]+$/g, ''); if (!t.trim()) continue;   // 全角の空白（字下げ）は残す
        const r = d.getBoundingClientRect(); if (r.width < 1) continue;
        const col = paint(cs.fill, op * num(cs.fillOpacity || 1)) || { c: '000000', a: op };
        const anc = cs.textAnchor === 'middle' ? 'center' : cs.textAnchor === 'end' ? 'right' : 'left';
        let gx = r1(r.left - o.left), gy = r1(r.top - o.top), gw = r1(r.width), gh = r1(r.height), rot = 0;
        if (!axis) {  // 回した文字（縦の軸の名前など）は、回す前の大きさの箱を、中心を合わせて回す
          rot = Math.round(Math.atan2(m.b, m.a) * 180 / Math.PI * 10) / 10;
          const bb = d.getBBox(); const cx = r.left + r.width / 2 - o.left, cy = r.top + r.height / 2 - o.top;
          gw = r1(bb.width * k); gh = r1(bb.height * k); gx = r1(cx - gw / 2); gy = r1(cy - gh / 2);
        }
        out.push({ k: 'text', t: 'text', x: gx, y: gy, w: gw, h: gh, rot, op: 1, align: anc,
                   paras: [{ lines: [{ runs: [{ text: t, size: r1(num(cs.fontSize) * k), b: num(cs.fontWeight) >= 600, col, ls: 0 }] }] }] });
        continue;
      }
      const fill = paint(cs.fill, op * num(cs.fillOpacity || 1));
      const sw = num(cs.strokeWidth) * (cs.vectorEffect === 'non-scaling-stroke' ? 1 : k);  // 拡大しても太さが変わらない線は、画面の太さのまま
      const stroke = sw > 0 ? paint(cs.stroke, op * num(cs.strokeOpacity || 1)) : null;
      if (!fill && !stroke) continue;
      const st = { fill, stroke, sw: r1(sw), dash: stroke ? dashOf(cs) : null, shadow: fill ? dropOf(d) : null };
      const g = n => num(d.getAttribute(n));
      if (clipPoly) {
        const sp = /^(circle|ellipse|rect)$/.test(tag) ? shapePoly(d) : null;
        if (!sp) return { why: '切り抜き（clip-path）を含む' };
        // 交わりは対称なので、凸のほうで切り取る（切り抜く形が曲線でも、切り抜かれる側が四角や円ならよい）
        const cut = clipConvex ? clipTo(sp, clipPoly) : clipTo(clipPoly, sp);
        if (cut.length >= 3) out.push({ k: 'poly', pts: cut, ...st });
        continue;
      }
      if (tag === 'rect' && axis) {
        const [x1, y1] = P(m, g('x'), g('y')), [x2, y2] = P(m, g('x') + g('width'), g('y') + g('height'));
        out.push({ k: 'rect', x: Math.min(x1, x2), y: Math.min(y1, y2), w: r1(Math.abs(x2 - x1)), h: r1(Math.abs(y2 - y1)), rx: r1((g('rx') || g('ry')) * k), ...st });
        continue;
      }
      if ((tag === 'circle' || tag === 'ellipse') && axis) {
        const rx = tag === 'circle' ? g('r') : g('rx'), ry = tag === 'circle' ? g('r') : g('ry');
        const [cx, cy] = P(m, g('cx'), g('cy'));
        out.push({ k: 'ellipse', x: r1(cx - rx * Math.abs(m.a)), y: r1(cy - ry * Math.abs(m.d)), w: r1(2 * rx * Math.abs(m.a)), h: r1(2 * ry * Math.abs(m.d)), ...st });
        continue;
      }
      let subs = [], closed = false;
      if (tag === 'line') subs = [[P(m, g('x1'), g('y1')), P(m, g('x2'), g('y2'))]];
      else if (tag === 'polyline' || tag === 'polygon') {
        const nums = (d.getAttribute('points') || '').trim().split(/[\s,]+/).map(Number);
        const pts = []; for (let i = 0; i + 1 < nums.length; i += 2) pts.push(P(m, nums[i], nums[i + 1]));
        subs = [pts]; closed = tag === 'polygon';
      } else {
        // path や、回した四角と円は、線の長さに沿って点を取り、移動（M）で飛んだところで別の線に分ける
        let src = d, tmp = null;
        if (tag !== 'path') {
          tmp = document.createElementNS('http://www.w3.org/2000/svg', 'path');
          if (tag === 'rect') { const x = g('x'), y = g('y'), w = g('width'), h = g('height'); tmp.setAttribute('d', `M${x} ${y}H${x + w}V${y + h}H${x}Z`); }
          else { const cx = g('cx'), cy = g('cy'), rx = tag === 'circle' ? g('r') : g('rx'), ry = tag === 'circle' ? g('r') : g('ry'); tmp.setAttribute('d', `M${cx - rx} ${cy}A${rx} ${ry} 0 1 0 ${cx + rx} ${cy}A${rx} ${ry} 0 1 0 ${cx - rx} ${cy}Z`); }
          d.parentNode.appendChild(tmp); src = tmp;
        }
        const L = src.getTotalLength(); const step = Math.max(0.5, Math.min(2, L / 600));
        let cur = [], prev = null;
        for (let s = 0; s <= L + 1e-6; s += step) {
          const q = src.getPointAtLength(Math.min(s, L)), pt = P(m, q.x, q.y);
          if (prev && Math.hypot(pt[0] - prev[0], pt[1] - prev[1]) > step * k * 3) { subs.push(cur); cur = []; }
          cur.push(pt); prev = pt;
        }
        if (cur.length) subs.push(cur);
        closed = /z/i.test(src.getAttribute('d') || '') || !!fill;
        if (tmp) tmp.remove();
        subs = subs.map(p => simplify(p, 0.3));
      }
      subs = subs.filter(p => p.length >= 2);
      for (const pts of subs) {
        out.push({ k: closed && pts.length >= 3 ? 'poly' : 'line', pts, ...st,
                   fill: closed ? fill : null,
                   head: hasMark(cs, 'markerStart'), tail: hasMark(cs, 'markerEnd') });
      }
    }
    return out.length ? { shapes: out } : { why: '図形にできる要素がない' };
  }

  // SVG: 計算済みの色と線を属性に写して、1つの SVG 文字列にする
  function svgItem(el, o, ch) {
    let g = geom(el, o, ch.rot);
    const drawn = [...el.querySelectorAll('path,line,polyline,polygon,rect,circle,ellipse,text,use,image')];
    // data-pptx-shape を付けた SVG（括弧、波かっこ、円弧などを path で描いたもの）は、描いた範囲に指定の図形を置く。
    // 塗りと線は、SVG の中の最初の図形のものを使う
    const hint = el.getAttribute('data-pptx-shape');
    if (hint && hint !== 'freeform' && !ch.rot && drawn.length) {
      const ds = drawn.filter(d => !d.closest('defs,marker,clipPath,symbol,mask,pattern'));
      let L = Infinity, T = Infinity, R = -Infinity, B = -Infinity;
      for (const d of ds) { const r = d.getBoundingClientRect(); if (!r.width && !r.height) continue; L = Math.min(L, r.left); T = Math.min(T, r.top); R = Math.max(R, r.right); B = Math.max(B, r.bottom); }
      if (ds.length && L < R && T < B) {
        const d = ds[0], dcs = getComputedStyle(d), m = d.getScreenCTM();
        const k = m ? Math.sqrt(Math.abs(m.a * m.d - m.b * m.c)) : 1;
        const fill = dcs.fill && dcs.fill !== 'none' && !/url\(/.test(dcs.fill) ? rgba(dcs.fill) : null;
        const sw = num(dcs.strokeWidth) * (dcs.vectorEffect === 'non-scaling-stroke' ? 1 : k);
        const sc = sw > 0 && dcs.stroke && dcs.stroke !== 'none' ? rgba(dcs.stroke) : null;
        const sd = sc ? { w: r1(sw), st: 'solid', c: sc.c, a: sc.a } : null;
        const it = { t: 'box', x: r1(L - o.left), y: r1(T - o.top), w: r1(R - L), h: r1(B - T), rot: 0, op: ch.op,
                     fill, sides: [sd, sd, sd, sd], shadow: null, radius: 0, shape: hint };
        const adj = adjOf(el); if (adj) it.adj = adj;
        return it;
      }
    }
    if (!drawn.length) { warn.push(`中身のない SVG を置かなかった（${el.getAttribute('data-icon') ? 'アイコン「' + el.getAttribute('data-icon') + '」を読み込めない' : el.className.baseVal || 'svg'}）`); return null; }
    // 画像で置く範囲を、絵の描いてある範囲に合わせる（画面の座標の [L, T, R, B]。null なら svg の箱のまま）
    // - overflow:visible で箱の外まで描いた線（引き出し線など）があれば、絵の範囲まで広げる
    // - preserveAspectRatio="none" で見た目より大きな枠に引き伸ばした SVG は、描いてある範囲まで縮める。
    //   PowerPoint は preserveAspectRatio="none" を守らずに縦横比を保って描くので、そのままだと絵の位置と範囲がずれる（GitHub #1）
    let bake = null;
    const box = el.getBoundingClientRect();
    const sm = el.getScreenCTM();
    if (!ch.rot && sm && Math.abs(sm.b) < 1e-6 && Math.abs(sm.c) < 1e-6) {
      const visible = getComputedStyle(el).overflow === 'visible';
      const stretched = /^\s*none\b/.test(el.getAttribute('preserveAspectRatio') || '');
      let L = Infinity, T = Infinity, R = -Infinity, B = -Infinity;
      for (const d of drawn) {
        if (d.closest('defs,marker,clipPath,symbol,mask,pattern')) continue;
        const r = d.getBoundingClientRect(); if (!r.width && !r.height) continue;
        // 線の太さの半分と、矢印の先（marker）の分だけ広げる（getBoundingClientRect は線の太さを含まない）
        const dcs = getComputedStyle(d), dm = d.getScreenCTM();
        const k = dm ? Math.sqrt(Math.abs(dm.a * dm.d - dm.b * dm.c)) : 1;
        const sw = dcs.stroke && dcs.stroke !== 'none' ? num(dcs.strokeWidth) * (dcs.vectorEffect === 'non-scaling-stroke' ? 1 : k) : 0;
        const mk = [dcs.markerStart, dcs.markerEnd, dcs.markerMid].some(v => v && v !== 'none') ? sw * 3 : 0;
        const e = sw / 2 + mk + 1;
        L = Math.min(L, r.left - e); T = Math.min(T, r.top - e); R = Math.max(R, r.right + e); B = Math.max(B, r.bottom + e);
      }
      if (L < R && T < B) {
        if (visible && (L < box.left - 1 || T < box.top - 1 || R > box.right + 1 || B > box.bottom + 1)) {
          bake = [Math.min(L, box.left), Math.min(T, box.top), Math.max(R, box.right), Math.max(B, box.bottom)];
        }
        if (stretched) {
          const b = bake || (visible ? [Math.min(L, box.left), Math.min(T, box.top), Math.max(R, box.right), Math.max(B, box.bottom)]
                                     : [Math.max(L, box.left), Math.max(T, box.top), Math.min(R, box.right), Math.min(B, box.bottom)]);
          if (b[0] < b[2] && b[1] < b[3]) bake = b;
        }
      }
      if (bake) g = { x: r1(bake[0] - o.left), y: r1(bake[1] - o.top), w: r1(bake[2] - bake[0]), h: r1(bake[3] - bake[1]) };
    }
    if (g.w < 1 || g.h < 1) return null;
    const clone = el.cloneNode(true);
    const src = [el, ...el.querySelectorAll('*')], dst = [clone, ...clone.querySelectorAll('*')];
    src.forEach((s, i) => {
      const cs = getComputedStyle(s), d = dst[i];
      for (const k of ['fill', 'stroke', 'stroke-width', 'stroke-dasharray', 'stroke-linecap', 'stroke-linejoin',
                       'opacity', 'fill-opacity', 'stroke-opacity', 'font-size', 'font-family', 'font-weight']) {
        const v = cs.getPropertyValue(k);
        if (v && v !== 'none' || k === 'fill' || k === 'stroke') d.setAttribute(k, v || 'none');
      }
      // vector-effect: non-scaling-stroke の線は、画面の線の太さを SVG の座標の太さに直す（PowerPoint は vector-effect を見ない。2026-11-15）
      if (cs.vectorEffect === 'non-scaling-stroke' && s.getScreenCTM) {
        const m = s.getScreenCTM(), k = m && Math.sqrt(Math.abs(m.a * m.d - m.b * m.c));
        if (k) d.setAttribute('stroke-width', num(cs.strokeWidth) / k);
      }
      d.removeAttribute('class'); d.removeAttribute('style');
    });
    // <use href="#id"> は、参照先（ページの別の場所の symbol など）を写した中身に置き換える。切り出した SVG には参照先がないため
    for (const u of [...clone.querySelectorAll('use')]) {
      const href = u.getAttribute('href') || u.getAttribute('xlink:href') || '';
      const ref = href.startsWith('#') && document.getElementById(href.slice(1));
      if (!ref) continue;
      const ns = 'http://www.w3.org/2000/svg';
      const x = num(u.getAttribute('x') || 0), y = num(u.getAttribute('y') || 0);
      const rep = document.createElementNS(ns, 'g');
      let tf = `translate(${x},${y})`;
      if (ref.tagName.toLowerCase() === 'symbol') {
        // symbol は viewBox を use の幅と高さ（なければ外の SVG の大きさ）に収める。preserveAspectRatio は既定の xMidYMid meet
        const ovb = el.viewBox && el.viewBox.baseVal && el.viewBox.baseVal.width ? el.viewBox.baseVal : null;
        const W = num(u.getAttribute('width')) || (ovb ? ovb.width : num(el.getAttribute('width')) || box.width);
        const H = num(u.getAttribute('height')) || (ovb ? ovb.height : num(el.getAttribute('height')) || box.height);
        const vb = (ref.getAttribute('viewBox') || '').trim().split(/[\s,]+/).map(Number);
        if (vb.length === 4 && vb[2] && vb[3]) {
          const s = Math.min(W / vb[2], H / vb[3]);
          tf += ` translate(${(W - vb[2] * s) / 2},${(H - vb[3] * s) / 2}) scale(${s}) translate(${-vb[0]},${-vb[1]})`;
        }
        for (const c of ref.childNodes) rep.appendChild(c.cloneNode(true));
      } else {
        const c = ref.cloneNode(true); c.removeAttribute('id'); rep.appendChild(c);
      }
      rep.setAttribute('transform', tf);
      for (const a of [...u.attributes]) if (!['href', 'xlink:href', 'x', 'y', 'width', 'height'].includes(a.name)) rep.setAttribute(a.name, a.value);
      u.replaceWith(rep);
    }
    clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    clone.setAttribute('width', g.w); clone.setAttribute('height', g.h);
    if (bake) {
      // 画面での拡大と位置（引き伸ばしを含む）を中身の transform に写し、viewBox は置く範囲の px にする。
      // PowerPoint が preserveAspectRatio をどう読んでも、画面と同じ位置と大きさに描ける
      const wrap = document.createElementNS('http://www.w3.org/2000/svg', 'g');
      wrap.setAttribute('transform', `matrix(${sm.a} 0 0 ${sm.d} ${sm.e - bake[0]} ${sm.f - bake[1]})`);
      while (clone.firstChild) wrap.appendChild(clone.firstChild);
      clone.appendChild(wrap);
      clone.setAttribute('viewBox', `0 0 ${g.w} ${g.h}`);
      clone.removeAttribute('preserveAspectRatio');
    }
    else if (!clone.getAttribute('viewBox')) clone.setAttribute('viewBox', `0 0 ${g.w} ${g.h}`);
    const it = { t: 'svg', ...g, rot: ch.rot, op: ch.op, svg: clone.outerHTML, name: el.getAttribute('data-icon') || 'svg' };
    // 図や表の SVG は、PowerPoint の図形に分解して置けるようにする（回した SVG と data-pptx="svg" を付けたものは画像のまま）
    if (!ch.rot && el.getAttribute('data-pptx') !== 'svg') {
      const r = svgShapes(el, o);
      if (r.shapes) it.shapes = r.shapes;
      else if (r.why) warn.push(`SVG を画像で置いた（${r.why}。${el.className.baseVal || 'svg'}）`);
    }
    return it;
  }

  // st: この要素を囲む箱（box）の番号の列。PPTX で「箱の中の文字が1つだけなら、箱の図形に直接書く」ために使う
  let BID = 0;
  // flex や grid の箱の中に、文字と強調の span などが混ざって並ぶとき（<div class="sol"><span class="hl">…</span>、…</div>）、
  // ブラウザは別々の項目として並べるが、書く側の意図は1つの文。1つの段落として読み、箱の図形に直接書く（2026-11-15）。
  // 文字が別々のテキストボックスになると、PowerPoint では字の幅が少し広がり、前の文字が後ろに重なる
  const PHRASING = /^(SPAN|B|STRONG|EM|I|SMALL|CODE|A|MARK|SUB|SUP|BR)$/;
  function mixedText(el, cs) {
    // 文の途中で色や太さを変えただけのときに限る: 横並びで隙間がなく、子は塗りも枠も位置の指定もなく、文字の大きさが地の文と同じ
    if (!/flex|grid/.test(cs.display) || /column/.test(cs.flexDirection)) return false;
    if (num(cs.columnGap) > 0 || /space-(between|around|evenly)/.test(cs.justifyContent)) return false;
    let text = false;
    for (const n of el.childNodes) {
      if (n.nodeType === 3) { if (n.data.trim()) text = true; continue; }
      if (n.nodeType !== 1 || n.matches(SKIP)) continue;
      if (!PHRASING.test(n.tagName)) return false;
      if (n.tagName === 'BR') continue;
      const ncs = getComputedStyle(n);
      if (ncs.position !== 'static' || num(ncs.fontSize) !== num(cs.fontSize)) return false;
      if (rgba(ncs.backgroundColor) || num(ncs.borderTopWidth) > 0 || num(ncs.borderBottomWidth) > 0 || num(ncs.borderLeftWidth) > 0) return false;
      if (num(ncs.marginLeft) > 0 || num(ncs.marginRight) > 0 || ncs.marginLeft === 'auto') return false;
    }
    return text;
  }

  // 表（tables.js が PowerPoint の表にしたもの）の上に置く図形（2026-11-15）。
  // セルの中の札や丸（tables.js が data-pptx-g を付けた要素。札の文字も一緒に置く）と、セルの inset の影（選んだ行の枠）
  // 表そのものは、HTML の順番の位置に印（t: 'tbl'）を置き、export_pptx.py がそこに PowerPoint の表を入れる（表を載せたカードの塗りの上に来るように）
  function tableItems(t, slide, o, out, z, st) {
    out.push({ t: 'tbl', ti: +t.getAttribute('data-pptx-ti'), z, in: st });
    for (const g of t.querySelectorAll('[data-pptx-g]')) {
      if (g.parentElement.closest('[data-pptx-g]')) continue;
      const cs = getComputedStyle(g);
      walk(g, slide, o, out, false, z, st);
      if (isInline(cs)) {   // インラインの札の文字は walk が拾わないので、ここで拾う
        const ti = textItem(g, cs, o, chain(g, slide));
        if (ti) out.push(Object.assign(ti, { z, in: st }));
      }
    }
    // inset の影は、セルの辺に沿った帯にする。隣のセルの帯は1本につなぐ。セルの outline（指摘の破線の枠など）は枠だけの箱にする
    const bars = [];
    for (const c of t.querySelectorAll('th,td')) {
      const cs = getComputedStyle(c);
      const r = c.getBoundingClientRect(), L = r.left - o.left, T = r.top - o.top, W = r.width, H = r.height;
      const op = chain(c, slide).op;
      const ol = num(cs.outlineWidth) > 0 && cs.outlineStyle !== 'none' ? rgba(cs.outlineColor) : null;
      if (ol) {
        const w = num(cs.outlineWidth), k = num(cs.outlineOffset) + w, sd = { w, st: cs.outlineStyle, c: ol.c, a: ol.a };
        out.push({ t: 'box', x: r1(L - k), y: r1(T - k), w: r1(W + 2 * k), h: r1(H + 2 * k), rot: 0, op, fill: null,
                   sides: [sd, sd, sd, sd], shadow: null, radius: 0, z, in: st });
      }
      if (!cs.boxShadow || cs.boxShadow === 'none') continue;
      for (const sh of cs.boxShadow.split(/,(?![^(]*\))/)) {
        if (!/inset/.test(sh)) continue;
        const col = rgba(sh);
        if (!col) continue;
        const [x, y] = sh.replace(/rgba?\([^)]*\)/, '').replace('inset', '').trim().split(/\s+/).map(num);
        if (x > 0) bars.push([L, T, x, H, col, op]);
        if (x < 0) bars.push([L + W + x, T, -x, H, col, op]);
        if (y > 0) bars.push([L, T, W, y, col, op]);
        if (y < 0) bars.push([L, T + H + y, W, -y, col, op]);
      }
    }
    const merged = [];
    for (const b of bars.sort((a, b) => a[1] - b[1] || a[0] - b[0])) {
      const hz = b[2] >= b[3];
      const m = merged.find(a => a[4].c === b[4].c && (hz
        ? a[2] >= a[3] && Math.abs(a[1] - b[1]) < 0.5 && Math.abs(a[3] - b[3]) < 0.5 && b[0] <= a[0] + a[2] + 1 && b[0] >= a[0] - 1
        : a[2] < a[3] && Math.abs(a[0] - b[0]) < 0.5 && Math.abs(a[2] - b[2]) < 0.5 && b[1] <= a[1] + a[3] + 1 && b[1] >= a[1] - 1));
      if (m) { if (hz) m[2] = Math.max(m[2], b[0] + b[2] - m[0]); else m[3] = Math.max(m[3], b[1] + b[3] - m[1]); }
      else merged.push(b.slice());
    }
    for (const [x, y, w, h, fill, op] of merged)
      out.push({ t: 'box', x: r1(x), y: r1(y), w: r1(w), h: r1(h), rot: 0, op, fill, sides: [null, null, null, null], shadow: null, radius: 0, z, in: st });
  }

  function walk(el, slide, o, out, skipSelf, z = 0, st = []) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || num(cs.opacity) === 0) return;
    // z-index は位置を指定した要素と、flex や grid の子に効く（ラフの箱の左上の仮の単語など。2026-11-15）
    const pd = el.parentElement ? getComputedStyle(el.parentElement).display : '';
    if ((cs.position !== 'static' || /flex|grid/.test(pd)) && cs.zIndex !== 'auto') z = parseInt(cs.zIndex) || 0;
    if (el.matches('table[data-pptx="table"]')) { tableItems(el, slide, o, out, z, st); return; }
    const items = { push: it => out.push(Object.assign(it, { z, in: st })) };
    const ch = chain(el, slide);
    if (el.getAttribute('data-pptx') === 'image') {
      const g = geom(el, o, 0);
      if (g.w >= 1 && g.h >= 1) items.push({ t: 'raster', ...g, rot: 0, why: 'data-pptx="image"' });
      return;
    }
    if (el.tagName === 'svg' || el.tagName === 'SVG') {
      // svg 自身の枠や塗り（グラフの軸を border で描くなど）は、箱として絵の下に置く（2026-11-15）
      const b = cs.visibility !== 'hidden' ? boxItem(el, cs, o, ch) : null;
      if (b && b.t === 'box') items.push(b);
      const it = svgItem(el, o, ch); if (it) items.push(it); return;
    }
    if (el.tagName === 'IMG') {
      const g = geom(el, o, ch.rot);
      if (g.w >= 1 && g.h >= 1) items.push({ t: 'img', ...g, rot: ch.rot, src: el.currentSrc || el.src });
      return;
    }
    if (/^(CANVAS|VIDEO|IFRAME)$/.test(el.tagName)) { items.push({ t: 'raster', ...geom(el, o, 0), rot: 0, why: el.tagName }); return; }
    let at = -1;   // 自分の文字を置いた位置。インラインの子の箱（白地の札など）は、この前に入れて文字の下にする（2026-11-15）
    if (!skipSelf && cs.visibility !== 'hidden') {
      const b = boxItem(el, cs, o, ch);
      if (b) { items.push(b); if (b.t === 'raster') return; }
      if (b && b.t === 'box') { b.bid = ++BID; st = st.concat(b.bid); }
      if (!isInline(cs) || el.getAttribute('data-pseudo')) {
        const t = textItem(el, cs, o, ch, mixedText(el, cs));
        if (t) { at = out.length; out.push(Object.assign(t, { z, in: st }, el.getAttribute('data-pseudo') ? { pseudo: 1 } : {})); }
      }
    }
    const under = b => { if (at >= 0) out.splice(at++, 0, b); else out.push(b); };
    const mixed = !skipSelf && mixedText(el, cs);
    for (const c of el.children) {
      if (c.matches(SKIP)) continue;
      const ccs = getComputedStyle(c);
      // 文字と混ざった強調の span などは、親の段落に含めた。塗りや枠があれば箱だけ置く
      if (mixed && PHRASING.test(c.tagName)) {
        const b = boxItem(c, ccs, o, chain(c, slide));
        if (b && b.t === 'box') { b.inline = true; under(Object.assign(b, { z, in: st })); }
        continue;
      }
      // インラインの子は親の文字に含めた。ただし枠や塗りのあるインライン（マーカーなど）は箱だけ置く
      if (isInline(ccs) && !c.matches('svg,img') && c.getAttribute('data-pptx') !== 'image') {
        const b = boxItem(c, ccs, o, chain(c, slide));
        if (b && b.t === 'box') { b.inline = true; under(Object.assign(b, { z, in: st })); }
        for (const cc of c.children) if (!isInline(getComputedStyle(cc)) || cc.matches('svg,img')) walk(cc, slide, o, out, false, z, st);
        continue;
      }
      walk(c, slide, o, out, false, z, st);
    }
  }

  // タイトル、リード文、表紙の文字（プレースホルダーに入れる）: 段落ごとのランの列
  function runsOf(el) {
    if (!el) return null;
    const t = textItem(el, getComputedStyle(el), el.getBoundingClientRect(), { rot: 0, op: 1 }, true);
    if (!t) return null;
    return t.paras.map(p => p.lines.map(l => l.runs).reduce((a, b) => a.concat(b), []));
  }

  const out = [];
  let theme = '';   // 空なら書き出しが既定のテーマを使う（serve.default_theme）
  document.querySelectorAll('.deck-info dt').forEach(dt => {
    const k = dt.textContent.trim(), dd = dt.nextElementSibling, v = dd && dd.textContent.trim();
    if ((k === 'テーマ' || k === 'デザイン') && v) theme = v;
  });
  document.querySelectorAll('section.slide').forEach((s, idx) => {
    warn.length = 0;
    const o = s.getBoundingClientRect();
    const kind = s.classList.contains('cover') ? 'cover' : s.classList.contains('divider') ? 'divider'
               : s.querySelector(':scope > h2.title') ? 'slide' : 'blank';
    const title = kind === 'cover' ? s.querySelector('.ct .m') : s.querySelector(':scope > h2.title');
    const lead = kind === 'cover' ? s.querySelector('.ct .s')
               : (s.classList.contains('nolead') ? null : s.querySelector(':scope > .lead'));
    const own = new Set([title, lead].filter(Boolean));
    materialize(s);
    const items = [];
    for (const c of s.children) {
      if (c.matches(SKIP) || own.has(c) || c.getAttribute('data-pseudo')) continue;
      if (kind === 'cover' && c.matches('.ct')) {   // 表紙: タイトルと副題はプレースホルダー、区切り線はテンプレートに任せる。ほかの文字（シリーズ名など）は置く
        for (const cc of c.children) if (!own.has(cc) && cc.tagName !== 'HR') walk(cc, s, o, items);
        continue;
      }
      walk(c, s, o, items);
    }
    items.forEach((it, i) => { it.i = i; });
    items.sort((a, b) => (a.z || 0) - (b.z || 0) || a.i - b.i);   // z-index の順（同じなら HTML の順）
    out.push({
      n: s.querySelector('.pg') ? s.querySelector('.pg').textContent.trim() : String(idx + 1),
      kind, layout: s.getAttribute('data-pptx-layout') || '',   // テンプレートのレイアウト名を直接指定（表紙を別の型にするなど）
      stage: s.getAttribute('data-stage') || '', variant: s.getAttribute('data-variant') || '',
      title: runsOf(title), lead: runsOf(lead),
      leadBox: kind === 'cover' && lead ? geom(lead, o, 0) : null,
      items, warn: [...new Set(warn)],
      narr: (() => {  // ナレーション（aside.narr）。段落ごとに改行して、PPTX のノートに入れる
        const na = s.querySelector('aside.narr'); if (!na) return '';
        const ps = [...na.querySelectorAll('p,li')];
        return (ps.length ? ps.map(p => p.textContent) : [na.textContent]).map(x => x.replace(/\s+/g, ' ').trim()).filter(Boolean).join('\n');
      })()
    });
  });
  return JSON.stringify({ theme, slides: out });
})()
