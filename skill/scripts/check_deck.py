"""スライドを機械で点検する。見せる前と、書き出す前に使う。

    python3 check_deck.py <スライド.html>            # 見せる前（残り物は「注意」）
    python3 check_deck.py <スライド.html> --export   # 書き出す前（残り物も「直す」）

点検すること（基準が決まっているものだけ。決まりが固まったら足す）:
- はみ出し: 文字や要素が、箱、本文の領域、ページの外に出ていないか。タイトルとリード文に重なっていないか
- 残り物: 仮の印（.tbd）、ページ割り・ラフの段階のページ、選んでいない案（data-variant）、作り込みの段階の空のリード文。
  仮の印があるのに、ページのメモに未定がない（「注意」）
- 箱の重なり（2026-11-19）: 座標で置いた要素（絶対配置）どうしが重なっていないか。面か四方の枠のある箱から、中の文字が出ていないか。
  わざと重ねる要素（data-overlap を付けた要素の中）、ラフの箱と図の当たり、
  回した要素、円どうし、同じ大きさの箱どうしは見ない
- アイコン: data-icon のアイコンが読み込めているか
- 画像: img が読み込めているか
- 文字の大きさ: 8pt 未満は「直す」。12pt 未満と、段階（40〜8pt の偶数、ページ番号の 10.5pt）の外の値は「注意」。
  スライドの <style> で px の文字の大きさを直書きしていたら「注意」
- 日本語（作り込みの段階のページだけ）: core/点検する語.tsv の語と言い回し、1文の中の同じ語（2字以上の漢字の語）、
  名前らしいまとまり（24字以内、句読点なし、名詞で終わる）の中の2つ以上の「の」と、見出しと札のうち「熟語の熟語」だけの名前。すべて「注意」
- 配置: 本文の領域から出て、ページの端から 16px 以内に来た絶対配置の要素（飾りを除く）。作り込みの段階のページだけ、本文の中身が上に寄り、下が大きく空いている
- 折り返し（作り込みの段階のページだけ）: 2行以上の文で、最後の行が2文字以下
- ページの参照: メモと前提のメモの中の「N枚目」（id で書く。スライド全体で1行）
- メモ: 決まっていない見出し、同じ見出しの重なり、古い状態の記述（のちに、当初は、（古い））、600字を超える長さ
- id: ページの id がない、重なっている。ページや中の要素の id が、確認用の画面の要素の id と同じ（「直す」。画面で全部のページが崩れる）。
  ページの id が画面の表示の名前（grid、overview、flow）と同じ（「注意」）
- 画面: 確認用の画面のグリッド表示で、要素や文字の位置と大きさが、印刷用の表示と違う（「注意」。ページの CSS と画面の CSS がぶつかると起きる）
- ナレーション: スライドのどこかにナレーション（aside.narr）があるとき、ないページ。data-audio の音声ファイルがないもの

点検から外すもの: 素材ページ（section.slide[data-role="素材"]）は、はみ出しとアイコンだけを見る。
data-check="off" を付けた要素、飾り（data-deco）、ラフの箱（.area）と図の当たり（.sk、.skl）の中は、文字の大きさと日本語を見ない。

- 部品: 別のデザインテーマだけの部品（themes/<名前>/parts.css のクラス）を使っていたら「直す」（見た目が付かないため）
結果は「直す」と「注意」の2段階。「直す」が1つでもあれば終了コード 1。
ヘッドレスの Chrome（なければ Edge）で、印刷用の表示（PDF と同じ配置）を開いて測り、確認用の画面の表示とも比べる。サーバーは不要（一時的に立てる）。
"""
import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from serve import LIBRARY, deck_rule, deck_size, default_theme, tier_parts_css, tiers, make_handler, root_for, rule_file, theme_dir, theme_names, under  # noqa: E402
from export_pdf import browser  # noqa: E402

SKILL = Path(__file__).resolve().parent.parent
WORDS = SKILL / "core" / "点検する語.tsv"  # デフォルト。スライドの欄「メッセージングルール」の組に 点検する語.tsv があれば、そちらを使う（words_file）


def screen_ids():
    """確認用の画面が作る要素の id。"""
    js = (SKILL / "assets" / "deck.js").read_text(encoding="utf-8")
    return sorted(set(re.findall(r"\.id='([\w-]+)'", js)))


# ページの中の要素と文字の位置と大きさ（ページの左上から、1ページの幅を基準に戻した px）。印刷用の表示と画面の表示で比べる
MEASURE_JS = r"""
(() => {
  const bad = 'aside,.draft,.ghost,.pg,.note,svg *,style,script';
  const out = {};
  document.querySelectorAll('section.slide').forEach((s, k) => {
    const o = s.getBoundingClientRect();
    if (!o.width || !s.offsetWidth) return;
    const z = o.width / s.offsetWidth, rows = [];
    const at = r => [r.left - o.left, r.top - o.top, r.width, r.height].map(v => Math.round(v / z * 10) / 10);
    s.querySelectorAll('*').forEach((e, i) => {
      if (e.closest(bad)) return;
      const c = (e.className.baseVal ?? e.className).toString().trim().split(/\s+/).filter(Boolean).slice(0, 2).join('.');
      const t = (e.textContent || '').replace(/\s+/g, '').slice(0, 16);
      const texts = [...e.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim()).map(n => {
        const g = document.createRange(); g.selectNodeContents(n); return at(g.getBoundingClientRect());
      });
      rows.push([e.tagName.toLowerCase() + (c ? '.' + c : '') + (t ? '「' + t + '」' : ''), at(e.getBoundingClientRect()), texts]);
    });
    out[k] = { id: s.id, title: ((s.querySelector('h2.title') || {}).textContent || '').trim(), rows };
  });
  return JSON.stringify(out);
})()
"""


def screen_diff(printed, screen):
    """印刷用の表示と画面の表示で、3px を超えて位置か大きさが違うページを、1ページ1行にまとめる。"""
    lines = []
    for k, p in printed.items():
        v = screen.get(k)
        if not v or len(v["rows"]) != len(p["rows"]):  # 画面に出ていないページ（見るだけのスライドなど）と、要素の数が違うページは比べない
            continue
        hit = []
        for (name, a, ta), (_, b, tb) in zip(p["rows"], v["rows"]):
            boxes = [(a, b)] + (list(zip(ta, tb)) if len(ta) == len(tb) else [])
            gap = max(abs(x - y) for q, w in boxes for x, y in zip(q, w))
            if gap > 3:
                hit.append((name, gap))
        if hit:
            name, gap = max(hit, key=lambda h: h[1])
            lines.append(f"注意 [画面] {'#' + p['id'] if p['id'] else str(int(k) + 1) + '番目'} {p['title']}: 確認用の画面で、印刷用の表示と配置が違う"
                         f"（{len(hit)}か所。{name} が {round(gap)}px ほか）。ページの CSS と画面の CSS の id かクラス名がぶつかっていないかを見る")
    return lines

CHECK_JS = r"""
(() => {
  const EXPORT = /[?&]export\b/.test(location.search);
  const WORDS = __WORDS__.map(w => ({ re: new RegExp(w[0]), why: w[1], fix: w[2] }));
  const SCREEN_IDS = __SCREEN_IDS__;
  const SCALE = [40, 36, 32, 28, 24, 20, 18, 16, 14, 12, 10.5, 10, 8];
  const out = [];
  const label = e => {
    const c = (e.className.baseVal ?? e.className).toString().trim().split(/\s+/).filter(Boolean).slice(0, 2).join('.');
    const t = (e.textContent || '').replace(/\s+/g, '').slice(0, 16);
    return `${e.tagName.toLowerCase()}${c ? '.' + c : ''}${t ? '「' + t + '」' : ''}`;
  };
  const skip = e => e.closest('aside,.draft,.ghost,.pg,svg *,.deck-info') || getComputedStyle(e).display === 'none';
  const noText = e => e.closest('aside,.draft,.ghost,.pg,.note,svg,[data-check="off"],[data-deco],.sk,.skl,.area,.lbl,.deck-info');
  const ownText = e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
  const isBlock = e => !/^inline/.test(getComputedStyle(e).display);
  // わざと重ねる部品（範囲の囲み、注記の吹き出し、角の番号の札、ベン図など）。スライドの中では data-overlap を付けた要素の中を外す
  // クラスで外すのは、ラフの箱と図の当たり（.area、.sk、.skl）だけ。旧部品（書類の山、画像の上の枠と番号、ベン図など）も、data-overlap を付けて外す
  const OVERLAP_OK = '[data-overlap],.area,.sk,.skl';
  const slides = [...document.querySelectorAll('section.slide')];
  const NARR = !!document.querySelector('section.slide aside.narr');
  const ids = {};
  slides.forEach(s => { if (s.id) ids[s.id] = (ids[s.id] || 0) + 1; });
  let num = 0;
  slides.forEach((s, k) => {
    const mat = s.getAttribute('data-role') === '素材';
    const v = s.getAttribute('data-variant'), pv = k > 0 && slides[k - 1].getAttribute('data-variant');
    if (!mat && !(v && pv)) num++;
    const name = (mat ? '素材' : num + (v ? '-' + (v.replace(/^案/, '').match(/^[^：:\s]+/) || [''])[0] : '')) + (s.id ? ' #' + s.id : '');
    const title = (s.querySelector('h2.title') || {}).textContent || (s.classList.contains('cover') ? '表紙' : '');
    const fix = [], warn = [];
    const o = s.getBoundingClientRect();
    const st = s.getAttribute('data-stage') || 'ページ割り';
    const lead = s.querySelector(':scope > .lead');
    if (lead && !s.classList.contains('nolead') && lead.textContent.trim() && lead.clientHeight < 2) fix.push('[枠] このテーマにはリード文の枠がない。内容を本文の先頭の p.claim に移し、ページに nolead を付ける');
    // id
    if (NARR && !mat && !s.querySelector('aside.narr')) warn.push('[ナレーション] このページにナレーションがない');
    if (!s.id) warn.push('[id] ページの id がない（英数字の短い名前を付ける）');
    else if (ids[s.id] > 1) warn.push(`[id] id「${s.id}」がほかのページと重なっている`);
    for (const e of [s, ...s.querySelectorAll('[id]')]) if (SCREEN_IDS.includes(e.id))
      fix.push(`[id] id「${e.id}」は確認用の画面が使う（画面で全部のページが崩れる）。ページの CSS と参照ごと、別の名前に変える`);
    if (['grid', 'overview', 'flow'].includes(s.id)) warn.push(`[id] id「${s.id}」は画面の表示の名前と同じなので、URL からこのページを開けない（別の名前に変える）`);
    // ページのメモ: いまの状態だけを、決まった見出しで短く書く（docs/スライドの形式.md の「ページ」）
    const pm = s.querySelector('aside.memo'), ul = pm && pm.querySelector(':scope > ul, :scope > ol');
    if (pm) {
      const heads = ul ? [...ul.children].map(li => {
        const b = li.firstElementChild, lead = li.firstChild && li.firstChild.nodeType === 3 && li.firstChild.textContent.trim();
        return b && b.tagName === 'B' && !lead ? b.textContent.trim() : '';
      }).filter(Boolean) : [];
      const odd = [...new Set(heads.filter(h => !/^(中身|構図|素材|言葉|未定|やめたこと|未決|迷っていること|あとで決める)$/.test(h)))];
      const dup = [...new Set(heads.filter((h, i) => heads.indexOf(h) !== i))];
      const text = pm.textContent.replace(/\s+/g, '');
      const old = text.match(/のちに|当初は|[（(]古い[)）]/);
      const issues = [];
      if (odd.length) issues.push(`決まっていない見出し「${odd.join('」「')}」`);
      if (dup.length) issues.push(`同じ見出しが2回以上「${dup.join('」「')}」`);
      if (old) issues.push(`古い状態の記述「${old[0]}」`);
      if (text.length > 600) issues.push(`${text.length}字（目安 600字）`);
      if (issues.length) warn.push(`[メモ] ${issues.join('、')}。いまの状態に書き直し、経緯は「やめたこと」に1行ずつ`);
    }
    // 残り物（素材ページは見ない）
    if (!mat) {
      if (st !== '作り込み') (EXPORT ? fix : warn).push(`[残り物] 段階が「${st}」のまま`);
      if (v) (EXPORT ? fix : warn).push(`[残り物] 選んでいない案（${v}）`);
      s.querySelectorAll('.tbd').forEach(e => (EXPORT ? fix : warn).push(`[残り物] 仮の印 ${label(e)}`));
      const memo = s.querySelector('aside.memo');
      if (s.querySelector('.tbd') && !(memo && [...memo.querySelectorAll('b')].some(b => /^(未定|未決|迷っていること|あとで決める)$/.test(b.textContent.trim()))))
        warn.push('[残り物] 仮の印があるのに、ページのメモに未定がない（何が仮かを未定に1行書く）');
      if (st === '作り込み' && lead && !lead.textContent.trim() && parseFloat(getComputedStyle(lead).height) > 0)
        warn.push('[残り物] リード文が空（使わないなら p.lead を消すか、ページに nolead を付ける）');
    }
    // アイコン
    s.querySelectorAll('svg[data-icon]').forEach(e => { if (!e.children.length) fix.push(`[アイコン] 読み込めない data-icon="${e.getAttribute('data-icon')}"`); });
    // 画像（手元の置き場所の /_shared/images/ も、スライドの隣の img/ も）
    s.querySelectorAll('img').forEach(e => { if (e.complete && !e.naturalWidth) fix.push(`[画像] 読み込めない src="${e.getAttribute('src')}"`); });
    // はみ出し
    const body = s.querySelector(':scope > .body'), title2 = s.querySelector(':scope > h2.title');
    const br = body && body.getBoundingClientRect();
    const tops = [title2, lead].filter(Boolean).map(e => e.getBoundingClientRect());
    const nearEdge = [];
    for (const e of s.querySelectorAll('*')) {
      if (skip(e)) continue;
      const cs = getComputedStyle(e), r = e.getBoundingClientRect();
      if (!r.width || !r.height) continue;
      if (e.scrollWidth > e.clientWidth + 2 && cs.overflowX !== 'visible' && e.clientWidth && !(e.tagName === 'svg'))
        fix.push(`[はみ出し] ${label(e)} 中身が横に ${e.scrollWidth - e.clientWidth}px 出ている`);
      if (e.scrollHeight > e.clientHeight + 2 && cs.overflowY !== 'visible' && e.clientHeight && e !== s && !(e.tagName === 'svg'))
        fix.push(`[はみ出し] ${label(e)} 中身が縦に ${e.scrollHeight - e.clientHeight}px 出ている`);
      if (r.right > o.right + 1 || r.bottom > o.bottom + 1 || r.left < o.left - 1 || r.top < o.top - 1)
        fix.push(`[はみ出し] ${label(e)} ページの外に出ている`);
      if (!mat && br && body.contains(e) && ['absolute', 'fixed'].includes(cs.position) && !e.closest('[data-deco],.note')) {
        // 本文の領域から出て、ページの端に近いもの（角に重ねる番号の札のように、少しだけ出すものは見ない）
        const over = Math.max(r.bottom - br.bottom, r.right - br.right, br.left - r.left, br.top - r.top);
        const edge = Math.min(o.right - r.right, o.bottom - r.bottom, r.left - o.left, r.top - o.top);
        if (over > 2 && edge < 16) nearEdge.push([e, Math.max(0, Math.round(edge))]);
      }
      if (br && body.contains(e) && e !== body && !['absolute', 'fixed'].includes(cs.position)) {
        const over = Math.max(r.bottom - br.bottom, r.right - br.right, br.left - r.left);
        if (over > 2 && e.parentElement === body) fix.push(`[はみ出し] ${label(e)} 本文の領域から ${Math.round(over)}px 出ている`);
        else if (over > 2 && Math.max(r.width, r.height) > 24 && !e.closest('svg,[data-deco],.note')) {  // 端に重ねる小さな印は見ない
           // 入れ子の要素は、親がまだ本文の中にある一番外側だけを出す
          const p = e.parentElement.getBoundingClientRect();
          if (Math.max(p.bottom - br.bottom, p.right - br.right, br.left - p.left) <= 2) fix.push(`[はみ出し] ${label(e)} 本文の領域から ${Math.round(over)}px 出ている`);
        }
        if (e.parentElement === body && tops.some(t => r.top < t.bottom - 1 && r.bottom > t.top && r.left < t.right && r.right > t.left))
          fix.push(`[重なり] ${label(e)} タイトルかリード文に重なっている`);
      }
    }
    // 箱どうしの重なりと、枠から出た文字（2026-11-19）。座標で置いた要素（絶対配置）どうしが重なっていないか、
    // 面か四方の枠のある箱から、中の文字が出ていないかを見る。次は、わざと重ねたものとして外す:
    // OVERLAP_OK と data-overlap の付いた要素の中、回した要素、円どうし、同じ大きさの箱どうし（書類の山など、座標をずらして重ねたもの。文が長くて伸びた箱は大きさが変わるので拾う）。
    // 面も枠もない要素は、文字の範囲どうしで見る（図の上に出典を重ねるような置き方は拾わない）
    if (!mat && body) {
      const okOv = e => e.closest(OVERLAP_OK);
      const visBox = e => {
        const cs = getComputedStyle(e);
        const bg = cs.backgroundColor;
        const all4 = ['Top', 'Right', 'Bottom', 'Left'].every(d => parseFloat(cs['border' + d + 'Width']) > 0 && cs['border' + d + 'Style'] !== 'none');
        return (bg && bg !== 'transparent' && !/rgba\(.*,\s*0\)$/.test(bg)) || all4 || cs.backgroundImage !== 'none';
      };
      // 箱 e の中で流れている文字（中の別の箱、絶対配置、SVG の中の文字は除く）の行の範囲
      const textRects = e => {
        const out2 = [], tw3 = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
        for (let n; (n = tw3.nextNode());) {
          if (!n.textContent.trim()) continue;
          let p = n.parentElement, free = true;
          for (; p && p !== e; p = p.parentElement) {
            const ps = getComputedStyle(p);
            if (['absolute', 'fixed'].includes(ps.position) || ps.display === 'none' || visBox(p) || p.tagName === 'svg') { free = false; break; }
          }
          if (!free) continue;
          const rg = document.createRange(); rg.selectNodeContents(n);
          for (const c of rg.getClientRects()) if (c.width && c.height) out2.push(c);
        }
        return out2;
      };
      const rotated = e => { const m = /matrix\(([^)]+)\)/.exec(getComputedStyle(e).transform); if (!m) return false; const v = m[1].split(',').map(parseFloat); return Math.abs(v[1]) > 0.01 || Math.abs(v[2]) > 0.01; };
      const circle = (e, r) => { const rad = parseFloat(getComputedStyle(e).borderTopLeftRadius) || 0; return rad >= Math.min(r.width, r.height) * 0.4 && Math.abs(r.width - r.height) < 4; };
      const cut = (a, b) => [Math.min(a.right, b.right) - Math.max(a.left, b.left), Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top)];
      const abs = [];
      for (const e of body.querySelectorAll('*')) {
        if (skip(e) || okOv(e) || e.closest('svg')) continue;
        const cs = getComputedStyle(e);
        if (cs.position !== 'absolute' || cs.visibility === 'hidden' || rotated(e)) continue;
        const r = e.getBoundingClientRect();
        if (r.width < 4 || r.height < 4) continue;
        // 面も枠もない要素は、中の文字の行と、中の箱（札など。絶対配置でないもの）の範囲で見る
        const box = visBox(e), tr = box ? [] : textRects(e);
        if (!box) for (const d of e.querySelectorAll('*')) {
          if (d.closest('svg') || !visBox(d) || ['absolute', 'fixed'].includes(getComputedStyle(d).position)) continue;
          const dr = d.getBoundingClientRect(); if (dr.width && dr.height) tr.push(dr);
        }
        if (box || tr.length) abs.push({ e, r, box, tr });
      }
      for (let i = 0; i < abs.length; i++) for (let j = i + 1; j < abs.length; j++) {
        const A = abs[i], B = abs[j];
        if (A.e.contains(B.e) || B.e.contains(A.e) || A.e.offsetParent !== B.e.offsetParent) continue;
        if (A.box && B.box && circle(A.e, A.r) && circle(B.e, B.r)) continue;
        let w = 0, h = 0;
        const ra = A.box ? [A.r] : A.tr, rb = B.box ? [B.r] : B.tr;
        for (const x of ra) for (const y of rb) { const [cw, ch] = cut(x, y); if (cw > 2 && ch > 2 && cw * ch > w * h) { w = cw; h = ch; } }
        if (!w) continue;
        if (A.box && B.box && Math.abs(A.r.width - B.r.width) < 3 && Math.abs(A.r.height - B.r.height) < 3) continue;
        fix.push(`[箱の重なり] ${label(A.e)} と ${label(B.e)} が重なっている（${Math.round(w)}×${Math.round(h)}px）`);
      }
      for (const e of body.querySelectorAll('*')) {
        if (skip(e) || okOv(e) || e.closest('svg') || !visBox(e)) continue;
        const r = e.getBoundingClientRect();
        if (r.width < 4 || r.height < 4) continue;
        const tr = textRects(e);
        if (!tr.length) continue;
        const over = Math.max(...tr.map(c => Math.max(r.left - c.left, r.top - c.top, c.right - r.right, c.bottom - r.bottom)));
        if (over > 3) fix.push(`[枠からの文字] ${label(e)} の文字が枠から ${Math.round(over)}px 出ている`);
      }
    }
    if (nearEdge.length)
      warn.push(`[配置] 絶対配置の要素が、ページの端から ${Math.min(...nearEdge.map(x => x[1]))}px のところまで出ている（${nearEdge.length}か所。${label(nearEdge[0][0])} ほか）。ページの端に付けない（間7）`);
    if (!mat) {
      // 文字の大きさ（大きさごとにまとめて出す）
      const small = {}, off = {};
      for (const e of s.querySelectorAll('*')) {
        if (skip(e) || noText(e) || !ownText(e)) continue;
        const pt = Math.round(parseFloat(getComputedStyle(e).fontSize) * 0.75 * 10) / 10;
        if (pt < 7.95) fix.push(`[文字] ${label(e)} が ${pt}pt（8pt 未満）`);
        else if (pt < 11.95) (small[pt] = small[pt] || []).push(e);
        if (!SCALE.some(x => Math.abs(x - pt) < 0.3) && !e.matches('h2.title,.slide > .lead,.ct .m,.ct .s')) (off[pt] = off[pt] || []).push(e);  // タイトルなどの大きさはテーマが決める
      }
      for (const [pt, es] of Object.entries(small))
        warn.push(`[文字] ${pt}pt が ${es.length}か所（${label(es[0])} ほか）。本文の最小は 12pt。注記なら可`);
      for (const [pt, es] of Object.entries(off))
        warn.push(`[文字] 段階の外の ${pt}pt が ${es.length}か所（${label(es[0])} ほか）（字2）`);
    }
    if (!mat && st === '作り込み') {
      // 日本語: 文字を、いちばん近いブロックの要素ごとにまとめて読む
      const blocks = new Map(), nodes = new Map();
      const tw = document.createTreeWalker(s, NodeFilter.SHOW_TEXT);
      for (let n; (n = tw.nextNode());) {
        const p = n.parentElement;
        if (!p || noText(p) || p.closest('style,script') || !n.textContent.trim()) continue;
        if (getComputedStyle(p).display === 'none') continue;
        let b = p; while (b !== s && !isBlock(b)) b = b.parentElement;
        blocks.set(b, (blocks.get(b) || '') + n.textContent);
        (nodes.get(b) || nodes.set(b, []).get(b)).push(n);
      }
      // 折り返し: 2行以上の文で、最後の行が2文字以下
      for (const [b, ns] of nodes) {
        const lines = [];
        let last = null;
        for (const n of ns) for (let i = 0; i < n.length; i++) {
          if (!n.data[i].trim()) continue;
          const rg = document.createRange(); rg.setStart(n, i); rg.setEnd(n, i + 1);
          const rc = rg.getBoundingClientRect();
          if (!rc.height) continue;
          if (!last || rc.top > last.top + rc.height * 0.6) { lines.push(''); last = rc; }
          lines[lines.length - 1] += n.data[i];
        }
        if (lines.length >= 2 && lines[lines.length - 1].length <= 2)
          warn.push(`[折り返し] 最後の行が「${lines[lines.length - 1]}」だけ …${lines[lines.length - 2].slice(-12)}｜${lines[lines.length - 1]}（字4 → 幅か言葉を変えて1行に収めるか、行を整える）`);
      }
      for (const [b, raw] of blocks) {
        const text = raw.replace(/\s+/g, ' ').trim();
        // 1文の中の同じ語（2字以上の漢字の語）
        for (const sen of text.split(/[。！？]/)) {
          const seen = {};
          for (const w of sen.match(/[一-龠々]{2,}/g) || []) seen[w] = (seen[w] || 0) + 1;
          const dup = Object.keys(seen).filter(w => seen[w] > 1);
          if (dup.length) warn.push(`[日本語] 1文に「${dup.join('」「')}」が2回以上 …${sen.trim().slice(0, 30)}…（文2 → 片方を外す）`);
        }
        // 名前の中の「の」の重なり（要2）。名前らしいもの（24字以内、句点と読点がなく、漢字かカタカナか閉じ括弧で終わる）だけを見る。
        // 文やリード文、「、」で並べた語は見ない。「AとB」や括弧の補足は分けて数え（「機能の開発と不具合の修正」は見ない）、「のうち」「のため」「のような」の「の」は数えない
        const nameLike = !b.matches('p.lead') && text.length <= 24 && !/[。！？、，,]/.test(text) && /[一-龠々ァ-ヶー）)]$/.test(text);
        if (nameLike && text.replace(/の(うち|ため|よう)/g, '').split(/[と（）()]/).some(x => (x.match(/の/g) || []).length >= 2))
          warn.push(`[日本語] 名前に「の」が重なる …${text}…（要2 → 熟語にまとめられないか。意味が変わる、読みにくい所は残す。シーンが名前の形を決めていれば従う）`);
        // 見出しと札（下線の見出し、表の見出しの行、濃い灰か青の塗りの図形）のうち、「熟語の熟語」だけの名前（「選定の理由」など）。
        // 「の」が1つでも、熟語にまとめられることが多い（要2）。施策や作業の名前は、数が多く、残すものも多いので見ない
        else if (nameLike && b.matches('.hu, thead th, .sh.st-dark, .sh.st-solid') && /^[一-龠々]{2,}の[一-龠々]{2,}$/.test(text))
          warn.push(`[日本語] 名前の「の」を抜けないか …${text}…（要2 → 「選定の理由」→「選定理由」。意味が変わる、硬くて読みにくい所は残す）`);
        for (const w of WORDS) {
          const m = text.match(w.re);
          if (!m) continue;
          const at = m.index, frag = text.slice(Math.max(0, at - 8), at + m[0].length + 8);
          warn.push(`[日本語] 「${m[0].trim()}」…${frag}…（${w.why} → ${w.fix}）`);
        }
      }
      // 文字: 本文の領域に空きがあるのに、主な文字が小さい（字2）。文字の上下の範囲と、大きさごとの字数で見る
      if (body) {
        const by = {}; let t0 = Infinity, t1 = -Infinity, tw2 = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
        for (let n; (n = tw2.nextNode());) {
          const p = n.parentElement, t = n.textContent.trim();
          if (!t || !p || noText(p) || p.closest('style,script') || getComputedStyle(p).display === 'none') continue;
          const rg = document.createRange(); rg.selectNodeContents(n);
          const r = rg.getBoundingClientRect(); if (!r.width || !r.height) continue;
          const pt = Math.round(parseFloat(getComputedStyle(p).fontSize) * 0.75);
          by[pt] = (by[pt] || 0) + t.length; t0 = Math.min(t0, r.top); t1 = Math.max(t1, r.bottom);
        }
        const all = Object.values(by).reduce((a, b) => a + b, 0);
        if (all >= 60) {
          const main = +Object.keys(by).sort((a, b) => by[b] - by[a])[0], free = br.height - (t1 - t0);
          if (main <= 14 && main >= 10 && free >= br.height * 0.2)
            warn.push(`[文字] 空きがあるのに、主な文字が ${main}pt（上下の空き 計${Math.round(free)}px）。一段大きくできないか（字2）。注記や、詰まった表なら可`);
        }
      }
      // 配置: 本文の中身が上に寄り、下が大きく空いている
      if (body) {
        const kids = [...body.children].filter(c => !skip(c) && !['absolute', 'fixed'].includes(getComputedStyle(c).position));
        const rs = kids.map(c => c.getBoundingClientRect()).filter(r => r.width && r.height);
        if (rs.length) {
          const top = Math.min(...rs.map(r => r.top)) - br.top, bottom = br.bottom - Math.max(...rs.map(r => r.bottom));
          if (bottom >= br.height * 0.25 && bottom >= 3 * Math.max(top, 4))
            warn.push(`[配置] 中身が上に寄っている（上の空き ${Math.round(top)}px、下の空き ${Math.round(bottom)}px）。上下の中央に寄せるか、中身を大きくする（間8）`);
        }
      }
    }
    const uniq = a => [...new Set(a)];
    if (fix.length || warn.length) {
      out.push(`== ${name} ${title.trim()}`);
      uniq(fix).forEach(x => out.push('直す ' + x));
      uniq(warn).forEach(x => out.push('注意 ' + x));
    }
  });
  return out.length ? out.join('\n') : '（問題なし）';
})()
"""


def words_file(text):
    """スライドのメッセージングルール（欄が空なら既定の組）の 点検する語.tsv。組になければデフォルトのもの。"""
    return rule_file("rules_msg", deck_rule("rules_msg", text), "点検する語.tsv")


def load_words(path=WORDS):
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        cols = line.split("\t")
        rows.append((cols + ["", ""])[:3])
    return rows


def px_font_sizes(text):
    """スライドの <style> で、文字の大きさを px で直書きしているところ（セレクタ）を拾う。"""
    hits = []
    for css in re.findall(r"<style(?![^>]*data-parts)[^>]*>(.*?)</style>", text, re.S):  # 部品の写し（data-parts）は数えない
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if re.search(r"font-size\s*:\s*[\d.]+px", decl):
                hits.append(sel.strip().split(",")[0].strip())
    return hits


def page_number_refs(text):
    """ページのメモ、部品のメモ、前提のメモ（deck-info）の中で、ページを「N枚目」で指している数。"""
    parts = re.findall(r'<aside class="memo"[^>]*>.*?</aside>', text, re.S)
    parts += re.findall(r'<div class="note"[^>]*>.*?</div>', text, re.S)
    parts += re.findall(r'<section class="deck-info"[^>]*>.*?</section>', text, re.S)
    return sum(len(re.findall(r"\d+枚目", re.sub(r"<[^>]+>", "", p))) for p in parts)


def classes_in(css):
    """CSS のセレクタに出てくるクラスの名前。"""
    css = re.sub(r"\{[^{}]*\}", "", re.sub(r"/\*.*?\*/", "", css, flags=re.S))
    return set(re.findall(r"\.(-?[A-Za-z_][\w-]*)", css))


def other_theme_parts(text):
    """スライドのテーマと、別のテーマだけの部品を使っている所（{テーマ: [クラス]}）を返す。
    テーマだけの部品の見た目（themes/<名前>/parts.css）は、そのテーマのスライドでしか読み込まれない。
    library、スライドのテーマ、スライドの <style> のどれかにあるクラスは数えない。"""
    m = re.search(r"<dt>\s*(?:テーマ|デザイン)\s*</dt>\s*<dd>(.*?)</dd>", text, re.S)
    mine = (re.sub(r"<[^>]+>", "", m.group(1)).strip() if m else "") or default_theme()

    def css_of(p):
        return classes_in(p.read_text(encoding="utf-8")) if p.is_file() else set()

    known = css_of(LIBRARY / "sketches.css") | css_of(SKILL / "assets" / "deck.css")
    for t in tiers(others=True):  # 各段の部品（他の人の部品も、引き継いだスライドで読み込まれる）
        known |= css_of(t.path("parts_css"))
    if theme_dir(mine):
        known |= css_of(theme_dir(mine) / "parts.css") | css_of(theme_dir(mine) / "tokens.css")
    for st in re.findall(r"<style[^>]*>(.*?)</style>", text, re.S):
        known |= classes_in(st)
    used = {c for v in re.findall(r'class="([^"]*)"', text) for c in v.split()}
    out = {}
    for n in theme_names():
        hit = sorted((css_of(theme_dir(n) / "parts.css") - known) & used) if n != mine else []
        if hit:
            out[n] = hit
    return mine, out


def parts_snapshot(deck, text):
    """部品の写し（<style data-parts>。embed_parts.py）の点検。写しがないスライドと、写しにない部品のクラスを使っているスライドを拾う。
    部品見本、手本ページ、テーマの部品見本、試しのスライドは、部品を毎回読むので数えない。戻り値は (写しがあるか, 写しにないクラス)。"""
    p = Path(deck).resolve()
    if any(under(p, d) for d in (LIBRARY, SKILL / "themes", SKILL.parent / "tests")):
        return None, []
    m = re.search(r"<style data-parts[^>]*>(.*?)</style>", text, re.S)
    if not m:
        return False, []
    if "data-kit" in m.group(0).split(">", 1)[0]:  # 新しい持ち方のスライドは旧部品を使わない（embed_parts.py の kit）
        return True, []
    own = set()
    for st in re.findall(r"<style(?![^>]*data-parts)[^>]*>(.*?)</style>", text, re.S):
        own |= classes_in(st)
    now = classes_in(tier_parts_css()) | classes_in((LIBRARY / "sketches.css").read_text(encoding="utf-8"))
    mine = re.search(r"<dt>\s*(?:テーマ|デザイン)\s*</dt>\s*<dd>(.*?)</dd>", text, re.S)
    d = theme_dir((re.sub(r"<[^>]+>", "", mine.group(1)).strip() if mine else "") or default_theme())
    if d and (d / "parts.css").is_file():
        now |= classes_in((d / "parts.css").read_text(encoding="utf-8"))
    used = {c for v in re.findall(r'class="([^"]*)"', text) for c in v.split()}
    return True, sorted((used & now) - classes_in(m.group(1)) - own)


def main():
    for st in (sys.stdout, sys.stderr):
        if hasattr(st, "reconfigure"):
            st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("deck")
    ap.add_argument("--export", action="store_true", help="書き出す前の点検（残り物も直す対象にする）")
    a = ap.parse_args()
    deck = Path(a.deck).resolve()
    root = root_for(deck)
    rel = deck.relative_to(root).as_posix()
    js = (CHECK_JS.replace("__WORDS__", json.dumps(load_words(words_file(deck.read_text(encoding="utf-8"))), ensure_ascii=False))
          .replace("__SCREEN_IDS__", json.dumps(screen_ids())))
    # アイコン（svg[data-icon]）は deck.js が1つずつ取りに行く。数が多いと 1.5 秒では読み終わらないことがあるので、
    # 全部に中身が入るまで待ってから点検する（最大5秒。読み込めないアイコンは、5秒たってから「直す」に出る）
    inject = ("<script>window.addEventListener('load',()=>{const t0=Date.now();const wait=()=>{"
              "const ok=[...document.querySelectorAll('svg[data-icon]')].every(e=>e.children.length);"
              "if((!ok||document.fonts.status!=='loaded')&&Date.now()-t0<5000)return setTimeout(wait,100);setTimeout(go,1500);};wait();});"
              "function go(){let r;try{r=" + js.strip()
              + "}catch(e){r='点検のエラー: '+e}const p=document.createElement('pre');p.id='__check';"
              "p.textContent=r;"
              # 画面の表示でしか出ない札とメモは、比べる前に消す
              "const y=document.createElement('style');y.textContent='.slide .tbd::after,.slide .note{display:none!important}';document.head.appendChild(y);"
              "let m;try{m=" + MEASURE_JS.strip() + "}catch(e){m='{}'}"
              "const q=document.createElement('pre');q.id='__measure';q.textContent=m;document.body.append(p,q);}</script>")

    base = make_handler(root)

    class Handler(base):
        def send(self, code, body, ctype):
            # 点検するスライドの HTML にだけ、点検の script を差し込む
            if urlparse(self.path).path == "/deck/" + quote(rel) and ctype.startswith("text/html"):
                text = body.decode("utf-8") if isinstance(body, bytes) else body
                body = text.replace("</body>", inject + "</body>", 1)
            return super().send(code, body, ctype)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{srv.server_address[1]}/deck/{quote(rel)}"

    def dump(url):
        tmp = tempfile.mkdtemp()
        try:
            return subprocess.run([browser(), "--headless=new", "--use-mock-keychain", "--password-store=basic", "--disable-gpu", f"--user-data-dir={tmp}",
                                   "--window-size={},{}".format(*deck_size(deck)), "--virtual-time-budget=12000", "--dump-dom", url],
                                  capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def pre(text, key):
        m = re.search(rf'<pre id="{key}">(.*?)</pre>', text, re.S)
        return html.unescape(m.group(1)) if m else None

    try:
        printed = dump(base_url + "?print&material" + ("&export" if a.export else ""))
        try:
            screen = dump(base_url + "#grid")
        except subprocess.TimeoutExpired:
            screen = ""
    finally:
        srv.shutdown()
    result = pre(printed, "__check")
    if result is None:
        sys.exit("点検の結果を読み取れなかった。")
    m1, m2 = pre(printed, "__measure"), pre(screen, "__measure")
    guide = re.search(r'<meta[^>]*name="deck-mode"[^>]*content="guide"', deck.read_text(encoding="utf-8"))  # 見るだけのスライドは、画面に1枚しか出ない
    seen = json.loads(m2) if m2 else {}
    diff = screen_diff(json.loads(m1), seen) if m1 and seen else []
    if not seen and not guide:
        diff = ["注意 [画面] 確認用の画面の表示を読み取れなかった（画面の点検をしていない）"]
    if diff:
        result = (result.replace("（問題なし）", "").rstrip() + "\n== 確認用の画面\n" + "\n".join(diff)).lstrip()
    text = re.sub(r"<!--.*?-->", "", deck.read_text(encoding="utf-8"), flags=re.S)  # ひな形のコメントの例は数えない
    missing = [a for a in re.findall(r'data-audio="([^"]+)"', text) if not (deck.parent / html.unescape(a)).is_file()]
    if missing:
        result = (result.replace("（問題なし）", "").rstrip() + "\n== 音声\n"
                  + "\n".join(f"注意 [ナレーション] 音声ファイルがない: {m}" for m in missing)).lstrip()
    refs = page_number_refs(text)
    if refs:
        result = (result.replace("（問題なし）", "").rstrip() + "\n== メモと概要\n"
                  f"注意 [参照] ページを番号で参照している（{refs}か所。「N枚目」）。ページを足したり消したりするとずれるので、id で書く").lstrip()
    px = px_font_sizes(text)
    if px:
        result = (result.replace("（問題なし）", "").rstrip() + "\n== スライドの <style>\n"
                  f"注意 [文字] px で直書きした文字の大きさが {len(px)}か所（{'、'.join(px[:3])}{' ほか' if len(px) > 3 else ''}）。"
                  "変数（var(--fs-body) など）か段階の pt で書く").lstrip()
    has, lack = parts_snapshot(deck, text)
    if has is False:
        result = (result.replace("（問題なし）", "").rstrip() + "\n== 部品の写し\n"
                  "注意 [部品] 部品の写しがない。スキルの部品が変わると、このスライドの見た目も変わる。scripts/embed_parts.py をかける").lstrip()
    elif lack:
        result = (result.replace("（問題なし）", "").rstrip() + "\n== 部品の写し\n"
                  f"直す [部品] 写しにない部品のクラスを使っている（{'、'.join('.' + c for c in lack[:4])}{' ほか' if len(lack) > 4 else ''}）。"
                  "部品見本の新しい部品を使ったら、scripts/embed_parts.py をかけ直す").lstrip()
    mine, other = other_theme_parts(text)
    if other:
        result = (result.replace("（問題なし）", "").rstrip() + "\n== 部品とテーマ\n" + "\n".join(
            f"直す [部品] テーマ「{n}」だけの部品を使っている（{'、'.join('.' + c for c in cs[:4])}{' ほか' if len(cs) > 4 else ''}）。"
            f"スライドのテーマは「{mine}」なので見た目が付かない。共通の型に替えるか、スライドのテーマを替える"
            for n, cs in other.items())).lstrip()
    print(result)
    sys.exit(1 if re.search(r"^直す ", result, re.M) else 0)


if __name__ == "__main__":
    main()
