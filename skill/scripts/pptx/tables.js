/* スライドの HTML（印刷用の表示 ?print）から、本文の <table> を測る。export_pptx.py が extract.js の前に差し込んで使う。
   測った表には data-pptx="table" を付け、extract.js が図形に分解しないようにする。PPTX では ptable.py が PowerPoint の表にする。

   - 対象: section.slide の中の table。data-pptx="shapes"（図形に分解する）、"skip"（置かない）、"image"（画像）を付けた表は測らない
   - 行の高さ、列の幅、セルの位置と結合（rowspan、colspan）、塗り、文字揃え、縦揃え、余白、四方の罫線、文字（段落とラン）を返す
   - li の番号（ol）と ::before の記号（「・」など）は、段落の頭の文字にする
   - clip-path の付いたセル（矢羽など）は clip: true。ptable.py が表の上に多角形の図形で置く
   - セルの中の図形（塗りや枠のある札、丸、::before の形など）には data-pptx-g を付け、その文字はセルの文字から外す。
     extract.js が図形と文字を表の上に置く（2026-11-15）
   - extract.js は、測った表（data-pptx="table"）の位置に表の印（t: 'tbl'）を置き、表の中は data-pptx-g と、セルの inset の影（選んだ行の枠）だけを拾う */
(() => {
  const hex = c => {
    const m = c.match(/[\d.]+/g); if (!m) return null;
    const a = m[3] !== undefined ? +m[3] : 1; if (a === 0) return null;
    return m.slice(0, 3).map(v => Math.round(+v).toString(16).padStart(2, '0')).join('').toUpperCase();
  };
  // セルの中の図形か: 塗り、枠、影があるか、形のある ::before / ::after を持つ要素（2026-11-15）
  const shape = cs => !!hex(cs.backgroundColor) || cs.boxShadow !== 'none'
    || ['Top', 'Right', 'Bottom', 'Left'].some(s => parseFloat(cs[`border${s}Width`]) > 0 && cs[`border${s}Style`] !== 'none');
  function graphic(el) {
    if (shape(getComputedStyle(el))) return true;
    return ['::before', '::after'].some(ps => {
      const pc = getComputedStyle(el, ps);
      return pc.content && pc.content !== 'none' && pc.content !== 'normal' && shape(pc);
    });
  }
  function paras(cell) {
    const out = [[]];
    const nl = () => { if (out[out.length - 1].length) out.push([]); };
    function run(t, el) {
      if (!t) return;
      const cs = getComputedStyle(el);
      out[out.length - 1].push([t, parseFloat(cs.fontSize), (+cs.fontWeight) >= 600 ? 1 : 0, hex(cs.color),
        parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.2]);
    }
    function walk(n) {
      for (const ch of n.childNodes) {
        if (ch.nodeType === 3) { const t = ch.textContent.replace(/\s+/g, ' '); if (t.trim()) run(t, ch.parentElement); continue; }
        if (ch.nodeType !== 1) continue;
        const tag = ch.tagName, cs = getComputedStyle(ch);
        if (cs.display === 'none') continue;
        // 図形は表の上に別に置く。文の中の札なら、その幅の分だけ全角の空白をセルの文字に残す
        if (tag !== 'BR' && tag !== 'LI' && graphic(ch)) {
          ch.setAttribute('data-pptx-g', '');
          const b = ch.getBoundingClientRect(), fs = parseFloat(getComputedStyle(ch.parentElement).fontSize);
          const n = Math.round((b.width + (parseFloat(cs.marginLeft) || 0) + (parseFloat(cs.marginRight) || 0)) / fs);
          if (/inline/.test(cs.display) && n > 0) out[out.length - 1].push(['　'.repeat(n), fs, 0, null, null, 1]);
          continue;
        }
        if (tag === 'BR') { out.push([]); continue; }
        if (tag === 'LI') {
          nl();
          const par = ch.parentElement, idx = [...par.children].indexOf(ch) + 1;
          const bf = getComputedStyle(ch, '::before').content;
          let pre = '';
          if (par.tagName === 'OL' && cs.listStyleType !== 'none') pre = idx + '. ';
          else if (bf && bf !== 'none' && bf !== 'normal') pre = bf.replace(/^"|"$/g, '');
          if (pre) run(pre, ch);
          walk(ch); nl(); continue;
        }
        if (cs.display === 'block' || cs.display === 'flex' || cs.display === 'list-item') { nl(); walk(ch); nl(); continue; }
        walk(ch);
      }
    }
    walk(cell);
    // 図形の代わりの空白だけの段落は捨てる
    return out.filter(p => p.some(r => !r[5]))
      .map(p => p.map(r => r.slice(0, 5))).map(p => {
      p[0][0] = p[0][0].replace(/^[ \t\r\n]+/, '');   // 全角の空白（図形の代わり）は残す
      const l = p[p.length - 1]; l[0] = l[0].replace(/[ \t\r\n]+$/, '');
      return p;
    });
  }
  const slides = [...document.querySelectorAll('section.slide')];
  const res = [];
  for (const t of document.querySelectorAll('section.slide table')) {
    if (t.hasAttribute('data-pptx') || t.closest('[data-pptx], aside')) continue;
    const sec = t.closest('section.slide');
    const S = sec.getBoundingClientRect(), k = sec.offsetWidth / S.width;
    const r = t.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) continue;
    const R = e => { const b = e.getBoundingClientRect(); return [(b.left - S.left) * k, (b.top - S.top) * k, b.width * k, b.height * k]; };
    const cells = [];
    [...t.rows].forEach((tr, ri) => [...tr.cells].forEach(td => {
      const cs = getComputedStyle(td);
      // セルに塗りがなければ、行（tr.on など）や行のまとまりの塗りを使う（2026-11-15）
      const bg = hex(cs.backgroundColor) || hex(getComputedStyle(tr).backgroundColor) || hex(getComputedStyle(tr.parentElement).backgroundColor);
      cells.push({
        ri, rs: td.rowSpan, cs: td.colSpan, r: R(td), bg, al: cs.textAlign, va: cs.verticalAlign,
        bb: [parseFloat(cs.borderBottomWidth) || 0, hex(cs.borderBottomColor)],
        // 四方の罫線（左、右、上、下）。線のない辺は幅 0
        bd: ['Left', 'Right', 'Top', 'Bottom'].map(s => cs[`border${s}Style`] === 'none' ? [0, null] : [parseFloat(cs[`border${s}Width`]) || 0, hex(cs[`border${s}Color`])]),
        pad: [parseFloat(cs.paddingLeft), parseFloat(cs.paddingTop), parseFloat(cs.paddingRight), parseFloat(cs.paddingBottom)],
        clip: cs.clipPath !== 'none', p: paras(td)
      });
    }));
    // 列の境目: 結合のないセルの左端を集める
    const xs = [...new Set(cells.filter(c => c.cs === 1).map(c => Math.round(c.r[0] * 10) / 10))].sort((a, b) => a - b);
    res.push({
      slide: slides.indexOf(sec), box: R(t), rows: [...t.rows].map(tr => R(tr)), xs, cells,
      scale: parseFloat(t.getAttribute('data-pptx-scale')) || 0
    });
    t.setAttribute('data-pptx', 'table');
    t.setAttribute('data-pptx-ti', res.length - 1);   // data["tables"] の何番目か。extract.js が表を置く順番の印に使う
  }
  return res;
})()
