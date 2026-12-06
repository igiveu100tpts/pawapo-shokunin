/* pawapo-shokunin スキルの閲覧画面。スライドの HTML の最後で読み込む。
   画面: 概要（O。スライドの前提を読む画面）、一覧（G。格子とリストを L で切り替え）、1枚（S）。
   URL の #overview、#grid、#番号、#ページの id でも開ける。
   1枚: ← → で移動、Esc で一覧へ。一覧の格子: − ＋ で列の数。N でねらいとメモの表示。
   ページの段階は ページ割り／ラフ／作り込み（2026-11-05 と 2026-11-12 に改名。古い ねらい・骨子・役割／構図／清書 も読み、画面の中では新しい名前に置き換える）。
   ねらいは aside.aim（古い aside.role も読む）、ページのメモは aside.memo、部品ごとのメモは部品の中の .note。
   ナレーションは aside.narr（音声は data-audio にスライドの HTML ファイルからの相対パスを書く）。V で表示を切り替え、1枚表示では P で音声を再生・停止する。
   中身のないページ（作り込みより前の段階）は、ねらいとメモをそのページに出す。<style> と data-deco を付けた飾りは中身に数えない。
   素材ページ（section.slide[data-role="素材"]）は番号を振らず、一覧で薄く出す。?print では外す（&material を付けると残す）。
   ファイルが変わると自動で読み直す（サーバー経由のときだけ）。?print を付けると印刷用の表示になる。
   1枚では E（上の帯の「テキスト」）で、表示中のページのテキストをその場で直してファイルに保存できる（サーバー経由のときだけ。2026-11-16）。 */
(function(){
  var STAGES=['ページ割り','ラフ','作り込み'], OLD={'ねらい':'ページ割り','骨子':'ページ割り','役割':'ページ割り','構図':'ラフ','清書':'作り込み'};
  var PRINT=/[?&]print\b/.test(location.search), KEEP_MAT=/[?&]material\b/.test(location.search);
  var KEEP_DRAFT=/[?&]draft\b/.test(location.search);  // ?print&draft: 中身のないページでも、ねらいを出す（スライドの一覧の縮小図。2026-11-16）
  var ONLY=(location.search.match(/[?&]only=([^&]+)/)||[])[1];if(ONLY)ONLY=decodeURIComponent(ONLY);
  var isMat=function(s){return s.getAttribute('data-role')==='素材';};
  // 段階の名前をそろえる（CSS と点検は新しい名前だけを見る）。印刷では素材ページを外す
  [].forEach.call(document.querySelectorAll('section.slide'),function(s){
    var st=s.getAttribute('data-stage');st=OLD[st]||st;
    s.setAttribute('data-stage',STAGES.indexOf(st)>=0?st:'ページ割り');
    if(PRINT&&!KEEP_MAT&&isMat(s))s.parentNode.removeChild(s);
    else if(PRINT&&ONLY&&s.id!==ONLY)s.parentNode.removeChild(s);  // ?print&only=<id>: そのページだけ（一覧の画面の縮小図）
  });
  // デザインテーマと汎用のライブラリを読み込む。deck.css のすぐ後に、ライブラリ（部品、構図の当たり）→ テーマ（値）→ テーマの追加の部品（あれば）の順。
  // テーマは deck-info の「テーマ」（古い「デザイン」も読む）に書いた名前。空なら既定のテーマ（コンサル・ミニマル・ブルー。手元の置き場所の 設定.json で変えられる）。スライドの <style> での上書きが効くように、スライドの <style> より前に置く
  (function(){
    if(location.protocol.indexOf('http')!==0)return;
    var name='_default';
    [].forEach.call(document.querySelectorAll('.deck-info dt'),function(dt){
      var k=dt.textContent.trim();
      if(k==='テーマ'||k==='デザイン'){var dd=dt.nextElementSibling,v=dd&&dd.textContent.trim();if(v)name=v;}
    });
    var th='/_themes/'+encodeURIComponent(name)+'/';
    var base=document.querySelector('link[href*="deck.css"]'), after=base;
    // 他の人の部品（クラス名の頭の ID）を使っていれば、その人の部品の見た目も読む（/_library/people.css。引き継いだスライド用）
    var people=location.pathname.indexOf('/deck/')===0?['/_library/people.css?deck='+encodeURIComponent(location.pathname)]:[];
    // 部品の写し（<style data-parts>。scripts/embed_parts.py が書く）があるスライドは、部品を読まずにテーマの値（tokens.css）だけを読む。
    // スキルの部品が変わっても、写したスライドの見た目は変わらない（2026-11-20）
    var list=document.querySelector('style[data-parts]')?[th+'tokens.css']:['/_library/parts.css'].concat(people,['/_library/sketches.css',th+'tokens.css',th+'parts.css']);
    list.forEach(function(href){
      var l=document.createElement('link');l.rel='stylesheet';l.href=href;
      if(after&&after.parentNode){after.parentNode.insertBefore(l,after.nextSibling);after=l;}else document.head.appendChild(l);
    });
  })();
  // データから描く図（data-chart）があれば、library/charts.js を読み込む（SLD-049。2026-11-19）。load の前に入れるので、印刷や書き出しは描いた後の図を測る
  if(location.protocol.indexOf('http')===0&&document.querySelector('[data-chart]')){
    var cs=document.createElement('script');cs.src='/_library/charts.js';document.body.appendChild(cs);
  }
  // アイコン: <svg class="ic" data-icon="person"></svg>（Fluent。線画は data-icon-style="regular"）。
  // ほかのアイコン集は data-icon="<アイコン集>:<ファイル名>"（各段のアイコンのフォルダか ~/icons/ の <アイコン集>/ の SVG。自分、全社、手元、標準、~/icons/ の順に探す）。
  // サーバーから SVG を取ってきて中身を差し込む（Fluent と一色のアイコン集の色は CSS の color で決まる）。印刷のときも同じ
  if(location.protocol.indexOf('http')===0){
    [].forEach.call(document.querySelectorAll('svg[data-icon]'),function(el){
      var n=el.getAttribute('data-icon'), st=el.getAttribute('data-icon-style')||'filled', c=n.indexOf(':'), ux=c>0;
      var url=ux?'/_icons/'+encodeURIComponent(n.slice(0,c))+'/'+encodeURIComponent(n.slice(c+1))+'.svg':'/_icons/fluent/'+encodeURIComponent(n)+'.svg?style='+st;
      // アイコンが多いページでは、一度に取りに行くと、まれに取りこぼす。失敗したら、間を空けて2回までやり直す
      var left=2;
      (function get(){
        fetch(url).then(function(r){if(r.ok)return r.text(); if(r.status>=500)throw new Error('retry'); return null;}).then(function(t){
          if(!t)return;
          var d=new DOMParser().parseFromString(t,'image/svg+xml').documentElement;
          if(d.getAttribute('viewBox'))el.setAttribute('viewBox',d.getAttribute('viewBox'));
          if(!ux)el.setAttribute('fill','currentColor');
          el.innerHTML=d.innerHTML;
        }).catch(function(){ if(left-->0)setTimeout(get,300); });
      })();
    });
  }
  var slides=[].slice.call(document.querySelectorAll('section.slide'));
  // 案（data-variant）: 続けて並んだ案は同じページ番号を共有する。素材ページは番号を振らない
  var num=0, nums=slides.map(function(s,k){
    if(isMat(s))return '素材';
    var v=s.getAttribute('data-variant'), pv=k>0&&slides[k-1].getAttribute('data-variant');
    if(!(v&&pv))num++;
    return num;
  });
  var pageCount=num;
  // 1枚表示の番号: 案なら「4-A」のように案の記号を付ける（data-variant の「案A：…」の A）
  var labels=slides.map(function(s,k){
    var v=s.getAttribute('data-variant');if(!v||isMat(s))return String(nums[k]);
    var m=v.replace(/^案/,'').match(/^[^：:\s]+/);
    return nums[k]+'-'+(m?m[0]:v);
  });
  slides.forEach(function(s,k){
    var r=s.querySelector('.aim,.role');
    s.setAttribute('data-aim',r?r.textContent.trim():'');
    var m=s.querySelector('.memo');
    var has=s.getAttribute('data-stage')==='作り込み'||[].some.call(s.children,function(c){  // 作り込みは、テーマが全面を描くページなど、要素がなくても中身がある
      return c.tagName!=='STYLE'&&!c.hasAttribute('data-deco')&&!/\b(aim|role|memo|pg|draft|ghost)\b/.test(c.className);
    });
    s.classList.toggle('empty',!has);
    if(!has&&!s.querySelector('.draft')){
      var d=document.createElement('div');d.className='draft';
      var da=document.createElement('div');da.className='d-aim';da.textContent=r?r.textContent.trim():'';d.appendChild(da);
      if(m&&m.innerHTML.trim()){var dm=document.createElement('div');dm.className='d-memo';dm.innerHTML=m.innerHTML;d.appendChild(dm);}
      s.appendChild(d);
      if(!s.classList.contains('cover')){
        var gt=document.createElement('div');gt.className='ghost g-title';gt.textContent='（タイトル）';s.appendChild(gt);
        var gl=document.createElement('div');gl.className='ghost g-lead';gl.textContent='（リード文）';s.appendChild(gl);
      }
    }
    var pg=s.querySelector('.pg');if(!pg){pg=document.createElement('div');pg.className='pg';s.appendChild(pg);}pg.textContent=isMat(s)?'':nums[k];
  });
  if(PRINT){document.body.classList.add('print');if(KEEP_DRAFT)document.body.classList.add('keep-draft');return;}

  var body=document.body, info=document.querySelector('.deck-info');
  var deck=document.querySelector('main.deck');
  if(!deck){deck=document.createElement('main');deck.className='deck';slides[0]&&slides[0].parentNode.insertBefore(deck,slides[0]);slides.forEach(function(s){deck.appendChild(s);});}
  var name=((info&&info.querySelector('.deck-name')||{}).textContent||document.title).trim();
  var store=window.localStorage, i=0, mode='grid', prev='grid', HTTP=location.protocol.indexOf('http')===0;
  var cols=parseInt(store.getItem('slides.cols'),10)||3;
  var list=store.getItem('slides.layout')==='list';
  // 1枚の拡大率。1 が画面の幅いっぱい（既定）。'page' は1枚がまるごと画面に収まる大きさ
  var ZOOMS=[0.5,0.67,0.75,0.9,1,1.25,1.5,2];
  var zoom=parseFloat(store.getItem('slides.zoom'))||1;if(store.getItem('slides.zoom')==='page')zoom='page';
  if(store.getItem('slides.role')!=='0')body.classList.add('show-role');
  if(store.getItem('slides.narr')==='1')body.classList.add('show-narr');
  // ページの大きさはテーマが決める（serve.py が <meta name="deck-size"> で渡す）
  var dsz=(document.querySelector('meta[name="deck-size"]')||{}).content, PW=dsz?+dsz.split(' ')[0]:1280, PH=dsz?+dsz.split(' ')[1]:720;
  // 見るだけのスライド（<meta name="deck-mode" content="guide">）: 1枚表示だけにし、概要、一覧、メモ、編集を出さない
  var GUIDE=!!document.querySelector('meta[name="deck-mode"][content="guide"]');
  if(GUIDE){body.classList.add('guide');body.classList.remove('show-role','show-narr');zoom='page';}
  body.classList.add('viewer');

  // 上の帯
  var bar=document.createElement('div');bar.id='bar';
  bar.innerHTML='<a href="/" title="スライドの一覧"><span class="lbl">スライド一覧</span></a><span class="name"></span>'+
    '<span class="modes"><button data-m="flow" title="概要（O）">概要</button><button data-m="grid" title="一覧（G）">一覧</button><button data-m="single" title="1枚（S）">1枚</button></span>'+
    '<span class="modes lay" title="表示形式（L）"><button data-l="cards" title="グリッド表示（L）" aria-label="グリッド表示"><svg viewBox="0 0 16 16" aria-hidden="true"><rect x="1.5" y="1.5" width="5.5" height="5.5" rx="1"/><rect x="9" y="1.5" width="5.5" height="5.5" rx="1"/><rect x="1.5" y="9" width="5.5" height="5.5" rx="1"/><rect x="9" y="9" width="5.5" height="5.5" rx="1"/></svg></button><button data-l="list" title="リスト表示（L）" aria-label="リスト表示"><svg viewBox="0 0 16 16" aria-hidden="true"><rect x="1.5" y="2" width="13" height="2.5" rx="1"/><rect x="1.5" y="6.75" width="13" height="2.5" rx="1"/><rect x="1.5" y="11.5" width="13" height="2.5" rx="1"/></svg></button></span>'+  // アイコンはスライドの一覧の画面（home.js）と同じ
    '<span class="grp cols"><button data-c="-1" title="列を減らす（−）">−</button><span class="cv"></span><button data-c="1" title="列を増やす（＋）">＋</button></span>'+
    '<span class="grp zoom"><button data-z="-1" title="縮小（−）" aria-label="縮小">−</button><button class="zv" title="幅に合わせる（0）"></button><button data-z="1" title="拡大（＋）" aria-label="拡大">＋</button><button class="zp" title="画面に合わせる（9）">全体</button></span>'+
    '<button class="ed" title="文字を直す（E）：テキストをクリックして編集（Enter で保存、Esc でキャンセル）">文字を直す</button><button class="rt" title="ねらいとメモの表示／非表示（N）">メモ</button><button class="nt" title="ナレーションの表示／非表示（V）">ナレーション</button><label class="find"><input type="search" placeholder="ページを検索" autocomplete="off" aria-label="ページを検索"><kbd>/</kbd></label><span class="stale" hidden title="AI に「サーバーを再起動して」と頼んでください">サーバーが古い</span><span class="sp"></span><span class="cnt"></span><button class="xp" title="PowerPoint や PDF にエクスポート">エクスポート</button><button class="kh" title="ショートカット一覧（?）" aria-label="ショートカット一覧">?</button><button class="gp">前へ</button><button class="gn">次へ</button>';
  bar.querySelector('.name').textContent=name;
  // キーの一覧（? で開く）。ボタンにはキーを書かず、触れたときの説明とここに置く
  var hasNarr=[].some.call(document.querySelectorAll('aside.narr'),function(n){return n.textContent.trim()||n.getAttribute('data-audio');});  // ナレーションがあるスライドだけ、ボタンとキーの説明を出す
  var KEYS=[['O','概要'],['G','一覧'],['S','1枚'],['L','一覧のグリッド表示とリスト表示を切り替え'],['− ＋','一覧の列数を減らす・増やす／1枚表示では縮小・拡大'],['0','1枚表示を幅に合わせる'],['9','1枚表示を画面に合わせる・戻す'],
    ['N','ねらいとメモを表示・非表示'],['E','文字を直すモードを切り替え（1枚表示）。テキストをクリックして編集（Enter で保存、Shift+Enter で改行、Esc でキャンセル、Tab で次の項目へ）'],['V','ナレーションを表示・非表示（1枚表示）'],['P','ナレーション音声を再生・停止（1枚表示）'],
    ['← →','前のページ・次のページへ移動（1枚表示）'],['/','ページを検索（一覧）。Enter で最初に見つかったページを1枚表示で開く'],['Esc','一覧に戻る／この表示を閉じる'],['?','ショートカット一覧を表示・閉じる']].filter(function(x){return hasNarr||(x[0]!=='V'&&x[0]!=='P');});
  var keys=document.createElement('div');keys.id='keys';keys.hidden=true;
  keys.innerHTML='<div class="kbox">'+(HTTP?'<a class="khelp" href="/#help">使い方を見る</a>':'')+'<b>ショートカット一覧</b><dl>'+KEYS.map(function(x){return '<dt><kbd>'+x[0]+'</kbd></dt><dd>'+x[1]+'</dd>';}).join('')+'</dl></div>';
  keys.addEventListener('click',function(e){if(e.target===keys)keys.hidden=true;});
  body.appendChild(keys);
  // エクスポートとストック化: Claude に頼む文をコピーする窓。実際の作業は Claude が点検してから行う
  var xp=document.createElement('div');xp.id='xport';xp.hidden=true;
  var xbox=document.createElement('div');xbox.className='kbox';
  var dpm=document.querySelector('meta[name="deck-path"]'), dpath=dpm?dpm.content:decodeURIComponent(location.pathname);
  function showCopy(title,note,rows){
    xbox.innerHTML='';
    var xh=document.createElement('b');xh.textContent=title;xbox.appendChild(xh);
    var xn=document.createElement('p');xn.className='xn';xn.textContent=note;xbox.appendChild(xn);
    rows.forEach(function(x){
      if(x.head){var g=document.createElement('div');g.className='xg';g.textContent=x.head;xbox.appendChild(g);return;}
      if(x.off){var o=document.createElement('p');o.className='xoff';o.textContent=x.off;xbox.appendChild(o);return;}
      var text=x[1];
      var r=document.createElement('button');r.className='xrow';r.title=text;
      var l=document.createElement('span');l.className='xl';l.textContent=x[0];r.appendChild(l);
      var c=document.createElement('em');c.textContent='コピー';r.appendChild(c);
      r.addEventListener('click',function(){
        function done(){c.textContent='コピーしました';setTimeout(function(){c.textContent='コピー';},1600);}
        function old(){var a=document.createElement('textarea');a.value=text;body.appendChild(a);a.select();document.execCommand('copy');a.remove();done();}
        if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(text).then(done,old);else old();
      });
      xbox.appendChild(r);
    });
    xp.hidden=false;
  }
  function showExport(){
    var rows=[['PowerPoint（PPTX）','PowerPoint（PPTX）に書き出して'],['PDF','PDFに書き出して']].map(function(x){return [x[0],'「'+name+'」を'+x[1]+'。ファイル: '+dpath];});
    rows.push({head:'ストックに追加'});
    if(mode==='single'){  // ストック化は、見ている1ページに対して行う
      var s=slides[i], h=s.querySelector('h2.title'), tt=h?h.textContent.trim():'';
      var page='「'+name+'」の'+(i+1)+'ページ目'+(tt?'「'+tt+'」':'');
      var tiers=[['このページをパーソナルに追加','パーソナル']];
      if(document.querySelector('meta[name="deck-team"]'))tiers.push(['このページをパーソナルに追加して、チームに共有','パーソナル','。追加したら、チームに共有して']);
      tiers.forEach(function(x){rows.push([x[0],page+'を、'+x[1]+'のストックに入れて'+(x[2]||'')+'。社名、人名、実際の数字は架空のものに置き換えて。ファイル: '+dpath+' ページの id: '+s.id]);});
    }else rows.push({off:'1枚表示で開いているページをストックに追加できます。'});
    showCopy('エクスポート','クリックすると依頼文をコピーします。AI のチャットに貼り付けて送信してください。',rows);
  }
  xp.appendChild(xbox);
  xp.addEventListener('click',function(e){if(e.target===xp)xp.hidden=true;});
  body.appendChild(xp);
  body.insertBefore(bar,body.firstChild);
  var view=document.createElement('div');view.id='view';
  deck.parentNode.insertBefore(view,deck);view.appendChild(deck);
  var flow=document.createElement('div');flow.id='flowview';view.insertBefore(flow,deck);

  // ページのメモの「未定」（古い「未決」「迷っていること」「あとで決める」も）の数。見出しの下に箇条があればその数、なければ1
  // ページのメモを、見出し（左）と中身（右）の2列にして返す。同じ見出しは1行にまとめ、未定を先頭、やめたことを末尾にたたんで置く。
  // 古い見出し（未決、迷っていること、あとで決める）は未定に寄せる。箇条書きでないメモは、そのまま返す
  function memoView(memo){
    var top=memo.querySelector(':scope > ul, :scope > ol');
    if(!top)return memo.innerHTML;
    var groups={}, order=[];
    [].forEach.call(top.children,function(li){
      var b=li.firstElementChild, head='';
      var lead=li.firstChild&&li.firstChild.nodeType===3&&li.firstChild.textContent.trim();
      if(b&&b.tagName==='B'&&!lead)head=b.textContent.trim();
      if(/^(未決|迷っていること|あとで決める)$/.test(head))head='未定';
      var items=[], c=li.cloneNode(true);
      if(head)c.removeChild(c.firstElementChild);
      var sub=c.querySelector(':scope > ul, :scope > ol');
      if(sub){[].forEach.call(sub.children,function(x){items.push(x.innerHTML);});c.removeChild(sub);}
      var rest=c.innerHTML.replace(/^[\s:：]+/,'').trim();
      if(rest)items.unshift(rest);
      if(!(head in groups)){groups[head]=[];order.push(head);}
      groups[head]=groups[head].concat(items);
    });
    var known=['未定','中身','構図','素材','言葉'];
    order.sort(function(x,y){
      var r=function(h){return h==='やめたこと'?99:(known.indexOf(h)<0?50:known.indexOf(h));};
      return r(x)-r(y);
    });
    var list=function(items){return items.length?'<ul>'+items.map(function(t){return '<li>'+t+'</li>';}).join('')+'</ul>':'';};
    return '<dl class="mv">'+order.map(function(h){
      var body=list(groups[h]);
      if(h==='やめたこと')body='<details><summary>'+groups[h].length+'件</summary>'+body+'</details>';
      return '<dt class="'+(h==='未定'?'mv-open':'')+'">'+(h||'')+'</dt><dd>'+body+'</dd>';
    }).join('')+'</dl>';
  }
  // 触れたときに出す文も返す（項目ごとに1行）
  function openItems(memo){
    var items=[];
    if(!memo)return items;
    [].forEach.call(memo.querySelectorAll('b'),function(b){
      if(!/^(未定|未決|迷っていること|あとで決める)$/.test(b.textContent.trim()))return;
      var li=b.closest('li'), sub=li&&li.querySelector('ul,ol');
      if(sub)[].forEach.call(sub.children,function(c){items.push(c.textContent.replace(/\s+/g,' ').trim());});
      else items.push((li||b.parentNode).textContent.replace(b.textContent,'').replace(/^[\s:：]+/,'').replace(/\s+/g,' ').trim()||'未定');
    });
    return items;
  }
  // 各ページを枠に入れる（元の要素をそのまま使う）。章が変わるところに見出しを置く
  var lastChap=null;
  var cells=slides.map(function(s,k){
    var ch=s.getAttribute('data-chapter')||'';
    if(ch&&ch!==lastChap){var d=document.createElement('div');d.className='chap';d.textContent=ch;s.parentNode.insertBefore(d,s);}
    lastChap=ch;
    var cell=document.createElement('div');cell.className='cell';
    var fr=document.createElement('div');fr.className='frame';
    s.parentNode.insertBefore(cell,s);fr.appendChild(s);cell.appendChild(fr);
    var cap=document.createElement('div');cap.className='cap';
    var vv=s.getAttribute('data-variant');
    if(vv)cell.classList.add('variant');
    if(isMat(s))cell.classList.add('material');
    cap.innerHTML='<span class="n">'+nums[k]+'</span>'+(vv?'<span class="vt"></span>':'')+'<span class="badge"></span><span class="mflag">メモ</span><span class="nflag">ナレーション</span><span class="aflag">音声</span><span class="txt">'+(vv?'<span class="vd"></span>':'')+'<span class="role-t"></span><span class="memo-t"></span></span>';
    if(vv){
      // 「案A：説明」を、短い印（案A）と説明に分ける
      var mm2=vv.match(/^([^：:]+)[：:]\s*(.*)$/);
      cap.querySelector('.vt').textContent=mm2?mm2[1]:vv;
      var vd=cap.querySelector('.vd');if(mm2&&mm2[2])vd.textContent=mm2[2];else vd.parentNode.removeChild(vd);
    }
    var b=cap.querySelector('.badge');b.textContent=s.getAttribute('data-stage');b.classList.add(s.getAttribute('data-stage'));
    var unks=openItems(s.querySelector('.memo'));
    if(unks.length){var u=document.createElement('span');u.className='unk';u.textContent='未定 '+unks.length;u.title=unks.map(function(t){return '・'+t;}).join('\n');b.parentNode.insertBefore(u,b.nextSibling);}
    cap.querySelector('.role-t').textContent=s.getAttribute('data-aim');
    var mm=s.querySelector('.memo');
    if(mm&&mm.innerHTML.trim())cap.querySelector('.memo-t').innerHTML=memoView(mm);
    else{cap.removeChild(cap.querySelector('.mflag'));cap.querySelector('.txt').removeChild(cap.querySelector('.memo-t'));}
    // ナレーションと音声
    var na=s.querySelector('aside.narr');
    if(na&&(na.textContent.trim()||na.getAttribute('data-audio'))){
      var nb=document.createElement('div');nb.className='narr-t';
      var nx=document.createElement('div');nx.className='nx';nx.innerHTML=na.innerHTML;nb.appendChild(nx);
      var src=na.getAttribute('data-audio');
      if(src){var au=document.createElement('audio');au.controls=true;au.preload='none';au.src=src;
        au.addEventListener('click',function(e){e.stopPropagation();});nb.appendChild(au);}
      else cap.removeChild(cap.querySelector('.aflag'));
      if(!na.textContent.trim())cap.removeChild(cap.querySelector('.nflag'));
      cap.querySelector('.txt').appendChild(nb);
    }else{cap.removeChild(cap.querySelector('.nflag'));cap.removeChild(cap.querySelector('.aflag'));}
    if(s.classList.contains('empty'))cell.classList.add('is-draft');
    cell.appendChild(cap);
    cell.addEventListener('click',function(){if(mode==='grid')go('single',k);});
    return cell;
  });

  // 1枚: 左右の前後ボタンと、下の縮小図の帯（押したページに移る）。縮小図はページの複製を小さくしたもの
  var STRIP_H=72, STRIP_W=Math.round(STRIP_H*PW/PH);  // 縮小図の大きさ（CSS の #strip .vw-tf と同じ）。画面の部品のクラスには vw- を付け、スライドの部品（.pg など）とぶつけない
  var prevB=mk0('button','vw-pg prev','‹'), nextB=mk0('button','vw-pg next','›');
  prevB.title='前のページ（←）';nextB.title='次のページ（→）';prevB.setAttribute('aria-label','前のページ');nextB.setAttribute('aria-label','次のページ');
  prevB.addEventListener('click',function(){go('single',i-1);});nextB.addEventListener('click',function(){go('single',i+1);});
  body.appendChild(prevB);body.appendChild(nextB);
  var strip=mk0('div','');strip.id='strip';
  var thumbs=slides.map(function(s,k){
    var b=mk0('button','vw-th');b.title=labels[k]+'　'+(s.getAttribute('data-aim')||'');
    var fr=mk0('div','vw-tf');fr.style.width=STRIP_W+'px';b.appendChild(fr);  // 中身（ページの複製）は、帯を初めて出すときに入れる（buildStrip）
    b.appendChild(mk0('span','vw-tn',labels[k]));
    if(cells[k].classList.contains('material'))b.classList.add('material');
    b.addEventListener('click',function(){go('single',k);});
    strip.appendChild(b);return b;
  });
  body.appendChild(strip);
  // 帯の縮小図は、帯を初めて出すときにページを複製して作る。最初から作ると、隠している間も全ページの複製を描き続けて重いため（2026-11-25）
  var stripBuilt=false;
  function buildStrip(){
    if(stripBuilt)return;stripBuilt=true;
    thumbs.forEach(function(b,k){
      var c=slides[k].cloneNode(true);
      // id は残す（ページだけの <style> が id で書かれているため）。帯は本体より後ろに置くので、# やリンクは本体のページを指す
      [].forEach.call(c.querySelectorAll('audio,video'),function(x){x.remove();});
      // 文字を直している途中に帯を初めて出したときは、直す状態の印を複製から外す（本体の印は edEnd が外すが、複製には届かない）
      [].forEach.call(c.querySelectorAll('[contenteditable],.vw-ed,.vw-editing,.vw-ed-err'),function(x){x.removeAttribute('contenteditable');x.classList.remove('vw-ed','vw-editing','vw-ed-err');});
      c.style.transform='scale('+(STRIP_W/PW)+')';b.firstChild.appendChild(c);
    });
  }
  // 前後ボタンは画面の左右の端に、縮小図の帯は下の端に、マウスを寄せたときだけ出す（ページの表示幅を削らないため）
  var EDGE=90;
  document.addEventListener('mousemove',function(e){
    if(mode!=='single')return;
    var w=window.innerWidth,h=window.innerHeight, onStrip=strip.contains(e.target);
    body.classList.toggle('near-l',e.clientX<EDGE);
    body.classList.toggle('near-r',e.clientX>w-EDGE);
    body.classList.toggle('near-b',onStrip||e.clientY>h-(strip.classList.contains('shown')?strip.offsetHeight:EDGE*0.6));
    if(body.classList.contains('near-b'))buildStrip();
    strip.classList.toggle('shown',body.classList.contains('near-b'));
  });
  document.addEventListener('mouseleave',function(){body.classList.remove('near-l','near-r','near-b');strip.classList.remove('shown');});
  function mk0(tag,cls,text){var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e;}

  // 概要: スライドの前提だけを読む画面（ページごとの話は置かない）。書いてあるものは決まっていること、という前提で読む。
  // 並び: 作り方の指定（1行。シーン、テーマ など）→ 本文の欄（目的、読み手・場面、制約〔書いてあれば〕、ストーリーライン）→ 前提のメモ（スライドの決まり、未定 など）→ 経緯と資料（たたむ）
  var REQ=[['目的','ストーリーラインの前に決めます。'],['読み手・場面','ストーリーラインの前に決めます。'],['制約',null],['ストーリーライン','ページ割りの前に決めます。']];  // null は任意（書いてあれば出す）
  var SPEC=['伝え方','テーマ','メッセージングルール','デザインルール','プロジェクト','シリーズ','手本','テーマの補足'];  // 基本ルールは任意の欄（空なら既定。書いてあれば出す）  // シリーズは古い欄（いまはプロジェクトに書く）  // テーマの補足は古い欄（いまはスライドの決まりに書く）。書いてあれば出す
  var ALIAS={'流れ':'ストーリーライン','デザイン':'テーマ','デザインの補足':'テーマの補足'};
  var LABEL={'伝え方':'シーン'};  // 画面での呼び名（欄の名前は短いまま）。テーマは欄の名前のまま（2026-11-16 に「デザインテーマ」から戻した）
  function mk(tag,cls,text){var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e;}
  function fields(){
    var o={};if(!info)return o;
    [].forEach.call(info.querySelectorAll('dl > dt'),function(dt){
      var dd=dt.nextElementSibling;if(dd&&dd.tagName==='DD'){var k=dt.textContent.trim();o[ALIAS[k]||k]=dd;}
    });
    return o;
  }
  function buildFlow(){
    flow.innerHTML='';
    var box=mk('div','info');box.appendChild(mk('h1','',name));
    var f=fields();
    // 作り方の指定: 1行に並べる。空の伝え方とテーマは既定を出し、ほかの空の項目は出さない
    var spec=mk('div','spec');
    SPEC.forEach(function(k){
      var dd=f[k], v=dd?dd.textContent.trim():'';
      if(!v&&k!=='伝え方'&&k!=='テーマ')return;
      var it=mk('span','it');it.appendChild(mk('b','',LABEL[k]||k));
      var val=mk('span','v');
      if(KITKEY[k]&&presetList&&(v||k==='伝え方'||k==='テーマ'))kitLinks(k,v,val);
      else if(v)val.innerHTML=dd.innerHTML;else val.textContent='既定';
      presetNote(k,dd||{textContent:''},val);
      it.appendChild(val);
      spec.appendChild(it);
    });
    box.appendChild(spec);
    REQ.forEach(function(r){
      var dd=f[r[0]];
      if(!r[1]&&!(dd&&dd.textContent.trim()))return;
      var sec=mk('section','long');sec.appendChild(mk('h2','',r[0]));
      var v=mk('div','val');
      if(dd&&dd.textContent.trim())v.innerHTML=dd.innerHTML;else{v.classList.add('need');v.textContent='未記入です。'+r[1];}
      sec.appendChild(v);box.appendChild(sec);
    });
    // 前提のメモ: 見出し（h2）ごとに区切る。中身のない見出しは出さない。「経緯」で始まる見出しはたたむ
    var notes=info&&info.querySelector('.notes');
    if(notes){
      var n=notes.cloneNode(true), groups=[], cur=null;
      [].slice.call(n.childNodes).forEach(function(c){
        if(c.nodeType===8||(c.nodeType===3&&!c.textContent.trim()))return;
        if(c.nodeType===1&&c.tagName==='H2'){cur={h:c,items:[]};groups.push(cur);return;}
        if(!cur){cur={h:null,items:[]};groups.push(cur);}
        cur.items.push(c);
      });
      var out=mk('div','notes');
      groups.forEach(function(g){
        if(!g.items.length)return;
        var title=g.h?g.h.textContent.trim():'';
        if(/^経緯/.test(title)){
          var d=mk('details','fold');d.appendChild(mk('summary','',title));
          g.items.forEach(function(x){d.appendChild(x);});out.appendChild(d);
        }else{if(g.h)out.appendChild(g.h);g.items.forEach(function(x){out.appendChild(x);});}
      });
      if(out.childNodes.length)box.appendChild(out);
    }
    flow.appendChild(box);
  }

  // 概要の「伝え方」「テーマ」に、実際に使っているものを添える（空なら既定、名前に合うものがなければその旨）
  var presetList=null;
  if(location.protocol.indexOf('http')===0)fetch('/api/presets').then(function(r){return r.json();}).then(function(j){presetList=j;if(mode==='flow')buildFlow();}).catch(function(){});
  // 伝え方とテーマの名前を、スライドの一覧の画面にある中身の画面（/#kit:content/名前 など）へのリンクにする。古い名前は、いまの名前で出す
  // 欄の名前 → [スライドの一覧の画面での種類, /api/presets の名前の一覧, 既定の名前]
  var KITKEY={'伝え方':['content','content','default_content'],'テーマ':['themes','themes','default_theme'],
              'メッセージングルール':['rules_msg','rules_msg','default_messaging_rule'],'デザインルール':['rules_design','rules_design','default_design_rule']};
  function kitHref(k,n){return '/#kit:'+KITKEY[k][0]+'/'+encodeURIComponent(n);}
  function kitLinks(k,v,val){
    var names=presetList[KITKEY[k][1]]||[], al=k==='伝え方'||k==='テーマ'?(presetList.aliases||{}):{};
    if(!v){var a0=mk('a','',presetList[KITKEY[k][2]]||'');a0.href=kitHref(k,a0.textContent);val.appendChild(a0);return;}
    v.split(/([、,，＋+])/).forEach(function(x){
      var t=x.trim(), n=al[t]||t;
      if(names.indexOf(n)<0){val.appendChild(document.createTextNode(x));return;}
      var a=mk('a','',x.replace(t,n));a.href=kitHref(k,n);val.appendChild(a);
    });
  }
  function presetNote(key,dd,el){
    if(!presetList||!KITKEY[key])return;
    var v=dd.textContent.trim(), isT=key==='テーマ';
    var names=presetList[KITKEY[key][1]]||[], def=presetList[KITKEY[key][2]]||'';
    var msg='';
    if(!v)msg=def+'（既定）を使います';
    else{
      var al=presetList.aliases||{}, parts=v.split(/[、,，＋+]/).map(function(x){return x.trim();}).filter(Boolean);
      var miss=parts.filter(function(x){return names.indexOf(al[x]||x)<0;});
      if(miss.length)msg='「'+miss.join('」「')+'」が見つかりません。'+(isT?'既定のテーマで表示します。':def+'を使います。');
    }
    if(!msg)return;
    var n=document.createElement('span');n.className='pnote';n.textContent=msg;
    if(!v)el.textContent='';
    el.appendChild(n);
  }

  function layout(){
    if(mode==='grid'){
      body.classList.toggle('list',list);
      deck.style.setProperty('--cols',cols);
      bar.querySelector('.cv').textContent=cols+'列';
      size(cells,list?200:(view.clientWidth-56-22*(cols-1))/cols);
    }else if(mode==='single'){
      var aw=view.clientWidth-2*12, ah=window.innerHeight-52-48-40;  // 前後ボタンと縮小図の帯は重ねて出すので、場所を空けない（幅を最大に取る）
      // 既定は画面の幅いっぱい（縦ははみ出したらスクロール）。「全体」は1枚が画面に収まる大きさ
      size([cells[i]],zoom==='page'?PW*Math.min(aw/PW,ah/PH):aw*zoom);
      bar.querySelector('.zv').textContent=zoom==='page'?'全体':Math.round(zoom*100)+'%';
      bar.querySelector('.zp').classList.toggle('on',zoom==='page');
      // 前後ボタンは、ページの縦の中央にそろえる（画面の真ん中だと、幅が狭いときにページより下にずれる）
      var fr=cells[i]&&cells[i].firstChild;
      if(fr){var r=fr.getBoundingClientRect(),y=r.top+window.scrollY+r.height/2-28;prevB.style.top=nextB.style.top=y+'px';}
    }
  }
  function size(arr,w){
    var sc=w/PW;
    arr.forEach(function(c){var f=c.firstChild;f.style.width=w+'px';f.style.height=(PH*sc)+'px';f.firstChild.style.transform='scale('+sc+')';});
  }

  function sync(){
    [].forEach.call(bar.querySelectorAll('[data-m]'),function(b){b.classList.toggle('on',b.getAttribute('data-m')===mode);});
    [].forEach.call(bar.querySelectorAll('[data-l]'),function(b){b.classList.toggle('on',(b.getAttribute('data-l')==='list')===list);});
    bar.querySelector('.lay').style.display=mode==='grid'?'':'none';
    bar.querySelector('.cols').style.display=mode==='grid'&&!list?'':'none';
    bar.querySelector('.rt').style.display=mode==='flow'||(mode==='grid'&&list)?'none':'';  // リストではメモを出さないので、ボタンも隠す
    bar.querySelector('.nt').style.display=mode==='single'&&hasNarr?'':'none';
    bar.querySelector('.zoom').style.display=mode==='single'?'':'none';  // ナレーションは1枚でだけ読む。一覧はタグで有無を出す
    bar.querySelector('.find').style.display=mode==='grid'?'':'none';
    bar.querySelector('.ed').style.display=mode==='single'&&HTTP?'':'none';
    prevB.disabled=i<=0;nextB.disabled=i>=slides.length-1;
    thumbs.forEach(function(b,k){b.classList.toggle('on',k===i);});
    // 下の縮小図の帯の中だけを横に動かし、いまのページを中央に寄せる。scrollIntoView を使うと、画面の外に隠した帯を見せようとして
    // 画面全体が下にスクロールし、部品の一覧などから開いたときにページの上端が見えなくなる（2026-11-15）
    if(mode==='single'&&thumbs[i])strip.scrollLeft=thumbs[i].offsetLeft-(strip.clientWidth-thumbs[i].offsetWidth)/2;
    bar.querySelector('.cnt').textContent=mode==='single'&&slides.length?labels[i]+' / '+pageCount:pageCount+'枚'+(slides.length>pageCount?'（案と素材を含めて'+slides.length+'）':'');
  }

  function go(m,n){
    if(GUIDE)m='single';
    edDone();  // 直している途中でページや画面を移ったら、確定して保存する
    if(m!==mode&&mode!=='single')prev=mode;
    mode=m;
    if(typeof n==='number')i=Math.max(0,Math.min(slides.length-1,n));
    if(m==='single')window.scrollTo(0,0);  // ページの id へのリンクで飛んだときも、そのページの上端から見せる
    [].forEach.call(document.querySelectorAll('.narr-t audio'),function(a){if(!a.paused)a.pause();});  // ページを移ったら止める
    body.classList.remove('mode-flow','mode-grid','mode-single');body.classList.add('mode-'+mode);
    cells.forEach(function(c,k){c.classList.toggle('active',k===i);});
    if(mode==='flow')buildFlow();
    sync();layout();markBoxes();
    var h=mode==='single'?'#'+(slides[i]&&slides[i].id||(i+1)):mode==='flow'?'#overview':'#'+mode;
    if(location.hash!==h)try{history.replaceState(null,'',h);}catch(e){}
    if(GUIDE){bar.querySelector('.gp').disabled=i===0;bar.querySelector('.gn').textContent=i===slides.length-1?'スライド一覧へ':'次へ';}
  }
  function setList(v){list=v;store.setItem('slides.layout',list?'list':'cards');sync();layout();}
  function setCols(c){cols=Math.max(1,Math.min(8,c));store.setItem('slides.cols',cols);sync();layout();}
  function toggleRole(){body.classList.toggle('show-role');store.setItem('slides.role',body.classList.contains('show-role')?'1':'0');roleTitle();}
  function toggleNarr(){body.classList.toggle('show-narr');store.setItem('slides.narr',body.classList.contains('show-narr')?'1':'0');}
  function playNarr(){var a=cells[i]&&cells[i].querySelector('.narr-t audio');if(!a)return;if(a.paused)a.play();else a.pause();}
  function roleTitle(){bar.querySelector('.rt').title='ねらいとメモ: '+(body.classList.contains('show-role')?'表示中':'非表示')+'（N で切り替え）';}
  roleTitle();

  function fromHash(){
    var h=location.hash.slice(1);
    if(h==='overview'||h==='flow')return go('flow');
    if(h==='grid')return go('grid');
    var n=/^\d+$/.test(h)?parseInt(h,10):0;
    if(n>0)return go('single',n-1);
    var byId=h?slides.map(function(s){return s.id;}).indexOf(decodeURIComponent(h)):-1;
    if(byId>=0)return go('single',byId);
    // 最初の表示は概要（スライドの前提から読む）
    go('flow');
  }

  // 一覧の検索: ページの文字（タイトル、本文、ねらい、メモ、ナレーション）で絞る。章の見出しは、中に当てはまるページがあるときだけ残す
  var find=bar.querySelector('.find input');
  function applyFind(){
    var q=find.value.trim().toLowerCase();
    cells.forEach(function(c,k){c.classList.toggle('miss',!!q&&slides[k].textContent.toLowerCase().indexOf(q)<0);});
    [].forEach.call(deck.querySelectorAll('.chap'),function(h){
      var any=false,n=h.nextElementSibling;
      while(n&&!n.classList.contains('chap')){if(n.classList.contains('cell')&&!n.classList.contains('miss'))any=true;n=n.nextElementSibling;}
      h.classList.toggle('miss',!!q&&!any);
    });
    body.classList.toggle('finding',!!q);
    var hit=cells.filter(function(c){return !c.classList.contains('miss');}).length;
    bar.querySelector('.cnt').textContent=q?hit+' / '+slides.length+'枚':'';
    if(!q)sync();
  }
  find.addEventListener('input',applyFind);
  find.addEventListener('keydown',function(e){if(e.key==='Escape'){find.value='';applyFind();find.blur();}else if(e.key==='Enter'){var c=cells.filter(function(c){return !c.classList.contains('miss');})[0];if(c)go('single',cells.indexOf(c));}});

  bar.addEventListener('click',function(e){
    var b=e.target.closest('button');if(!b)return;
    if(b.getAttribute('data-m'))go(b.getAttribute('data-m'));
    else if(b.getAttribute('data-l'))setList(b.getAttribute('data-l')==='list');
    else if(b.getAttribute('data-c'))setCols(cols+parseInt(b.getAttribute('data-c'),10));
    else if(b.getAttribute('data-z'))stepZoom(parseInt(b.getAttribute('data-z'),10));
    else if(b.classList.contains('zv'))setZoom(1);
    else if(b.classList.contains('zp'))setZoom(zoom==='page'?1:'page');
    else if(b.classList.contains('rt'))toggleRole();
    else if(b.classList.contains('nt'))toggleNarr();
    else if(b.classList.contains('kh'))keys.hidden=!keys.hidden;
    else if(b.classList.contains('xp'))showExport();
    else if(b.classList.contains('gp'))go('single',i-1);
    else if(b.classList.contains('gn')){if(i===slides.length-1)location.href='/';else go('single',i+1);}
    else if(b.classList.contains('ed'))setEdit(!edOn);
  });

  document.addEventListener('keydown',function(e){
    var t=e.target;if(t&&(t.isContentEditable||/INPUT|TEXTAREA|SELECT/.test(t.tagName)))return;
    if(e.metaKey||e.ctrlKey||e.altKey)return;
    var k=e.key;
    if(GUIDE){
      if(k==='ArrowRight'||k==='PageDown'||k===' '){go('single',i+1);e.preventDefault();}
      else if(k==='ArrowLeft'||k==='PageUp'){go('single',i-1);e.preventDefault();}
      return;
    }
    if(k==='Escape'&&!xp.hidden){xp.hidden=true;return;}
    if(k==='?'){keys.hidden=!keys.hidden;return;}
    if(k==='/'&&mode==='grid'){e.preventDefault();find.focus();return;}
    if(k==='Escape'&&!keys.hidden){keys.hidden=true;return;}
    if(k==='Escape'&&edOn&&mode==='single'){setEdit(false);return;}  // テキストを直す状態では、Esc でまずその状態から出る
    if(k==='Tab'&&edOn&&mode==='single'){e.preventDefault();edStep(e.shiftKey?-1:1);return;}
    if(k==='o'||k==='O'||k==='f'||k==='F')go('flow');
    else if(k==='g'||k==='G')go('grid');
    else if(k==='s'||k==='S')go('single');
    else if((k==='n'||k==='N'||k==='r'||k==='R')&&!(mode==='grid'&&list))toggleRole();
    else if((k==='v'||k==='V')&&mode==='single')toggleNarr();
    else if((k==='p'||k==='P')&&mode==='single')playNarr();
    else if((k==='e'||k==='E')&&mode==='single'&&HTTP)setEdit(!edOn);
    else if((k==='l'||k==='L')&&mode==='grid')setList(!list);
    else if(k==='Escape'&&mode==='single')go(prev==='single'?'grid':prev);
    else if(mode==='single'&&(k==='ArrowRight'||k==='PageDown'||k===' ')){go('single',i+1);e.preventDefault();}
    else if(mode==='single'&&(k==='ArrowLeft'||k==='PageUp')){go('single',i-1);e.preventDefault();}
    else if(mode==='grid'&&!list&&(k==='+'||k==='='))setCols(cols+1);
    else if(mode==='grid'&&!list&&k==='-')setCols(cols-1);
    else if(mode==='single'&&(k==='+'||k==='='))stepZoom(1);
    else if(mode==='single'&&k==='-')stepZoom(-1);
    else if(mode==='single'&&k==='0')setZoom(1);
    else if(mode==='single'&&k==='9')setZoom(zoom==='page'?1:'page');
  });
  function setZoom(z){zoom=z;try{store.setItem('slides.zoom',String(z));}catch(e){}layout();}
  function stepZoom(d){
    var cur=zoom==='page'?pageZoom():zoom, n;
    if(d>0)n=ZOOMS.filter(function(x){return x>cur+0.001;})[0]||ZOOMS[ZOOMS.length-1];
    else n=ZOOMS.filter(function(x){return x<cur-0.001;}).pop()||ZOOMS[0];
    setZoom(n);
  }
  function pageZoom(){var aw=view.clientWidth-24,ah=window.innerHeight-140;return Math.min(1,(ah/PH*PW)/aw);}
  window.addEventListener('resize',layout);
  window.addEventListener('hashchange',fromHash);
  fromHash();
  if(GUIDE&&HTTP){  // 開いた印を残す。次からはスライド一覧が開く
    try{sessionStorage.setItem('slides.welcomed','1');}catch(e){}
    fetch('/api/welcomed',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).catch(function(){});
  }

  // 自動で読み直す（スクロール位置は残す）
  // URL の # がページの id のとき、ブラウザは読み込みの終わりにそのページの位置までスクロールし、ページの上端が帯に隠れる。
  // そのため、読み込みが終わってから、残したスクロール位置（なければ一番上）に戻す
  var keepY=0;
  try{history.scrollRestoration='manual';var y=sessionStorage.getItem('slides.y.'+location.pathname);sessionStorage.removeItem('slides.y.'+location.pathname);if(y)keepY=+y;}catch(e){}
  window.scrollTo(0,keepY);
  window.addEventListener('load',function(){setTimeout(function(){window.scrollTo(0,keepY);},0);});
  // 読み込んだときのファイルの時刻（serve.py が <meta name="deck-mtime"> で渡す）。テキストの保存で、外の書き換えと重ならないかを確かめる
  var mt=document.querySelector('meta[name="deck-mtime"]'), seen=mt?parseFloat(mt.content):null;
  function reloadKeep(){try{sessionStorage.setItem('slides.y.'+location.pathname,String(window.scrollY));}catch(e){}location.reload();}
  var TAB=Math.random().toString(36).slice(2);  // 画面が開いていることをサーバーに伝える。閉じたら取り消す
  if(HTTP)window.addEventListener('pagehide',function(){try{navigator.sendBeacon('/api/bye?tab='+TAB);}catch(e){}});
  if(HTTP){
    (function poll(){
      fetch('/api/mtime?tab='+TAB+'&path='+encodeURIComponent(location.pathname)).then(function(r){return r.json();}).then(function(j){
        bar.querySelector('.stale').hidden=!j.stale;
        if(seen===null)seen=j.mtime;
        // 自分の保存で変わった時刻（保存の途中と、保存の前の時刻）では読み直さない。直している途中に外で変わったら、読み直さずに知らせる
        // 保存を断られた後も、直した文字を消さないように、自動では読み直さない（帯の「読み直す」で読み直す）
        else if(j.mtime&&j.mtime!==seen&&!saving&&mine.indexOf(j.mtime)<0){
          if(!edEl&&!held){reloadKeep();return;}
          if(!held)note('画面を開いた後にファイルが更新されたため、この変更は保存できません。再読み込みしてからやり直してください。','err',true);
          held=true;
        }
        setTimeout(poll,1000);
      }).catch(function(){setTimeout(poll,3000);});
    })();
  }

  // テキスト（2026-11-16）。1枚で E（上の帯の「テキスト」）で入り、表示中のページの文字の箱を押すと、その場で直せる。
  // Enter かほかの所を押すと確定して保存、Shift+Enter で改行（<br>）、Esc で取り消し。強調の付け外しはしない（Ctrl+B などは効かない）。
  // 直せる箱: 中が文字と、強調などのインラインの要素だけの要素（タイトル、リード文、本文の中の文字）。ねらい、メモ、ナレーション、部品のメモ、
  // 飾り（data-deco）、アイコンや画像を含む箱は直せない。保存は serve.py の /api/edit に、ページの id、ページの中での位置、元の文字、
  // 新しい中身、読み込んだときのファイルの時刻だけを送る。サーバーはその要素の中身だけを置き換え、直前の版を 版/ に残す
  var INLINE=/^(SPAN|B|STRONG|EM|I|U|S|MARK|SMALL|SUB|SUP|A|CODE|BR|WBR|RUBY|RT|RP|Q|ABBR|TIME|KBD)$/;  // serve.py の INLINE_TAGS と同じ
  var NOEDIT='aside,.aim,.role,.memo,.narr,.note,.draft,.ghost,.pg,style,script,svg,img,[data-deco]';
  // 保存の知らせ。帯の下の右に出す（帯の中に置くと、幅が狭いときにボタンを押し出し、帯を横に送れるようにしたときに切れる）
  var edMsg=mk0('div','');edMsg.id='edmsg';edMsg.setAttribute('role','status');body.appendChild(edMsg);
  var edOn=false, edEl=null, edOrig='', edText='', saving=0, mine=[], held=false, queue=Promise.resolve();
  function okBox(el){
    if(!el||el.nodeType!==1||el.matches('section.slide')||el.closest(NOEDIT)||!el.textContent.trim())return false;
    return ![].some.call(el.querySelectorAll('*'),function(c){return !INLINE.test(c.tagName);});
  }
  // 押した所から、直す箱を探す（強調の span などを押したときは、外の箱までさかのぼる）
  function edBox(t){
    var el=t&&t.nodeType===3?t.parentNode:t, got=null;
    while(el&&okBox(el)){got=el;el=el.parentElement;}
    return got;
  }
  function markBoxes(){
    [].forEach.call(document.querySelectorAll('.vw-ed'),function(e){e.classList.remove('vw-ed');});
    var sec=slides[i];if(!edOn||mode!=='single'||!sec)return;
    [].forEach.call(sec.querySelectorAll('*'),function(e){if(okBox(e)&&!okBox(e.parentElement))e.classList.add('vw-ed');});
  }
  function setEdit(on){
    if(!on)edDone();
    edOn=on;body.classList.toggle('editing',on);
    try{sessionStorage.setItem('slides.edit',on?'1':'0');}catch(e){}
    if(!on)note('');
    sync();markBoxes();
  }
  // ページの中での位置: ページから要素までの、タグの名前と、同じタグの兄弟の中での番号の並び（画面が後から足す要素は末尾に入るので、番号はずれない）
  function stepsOf(el,sec){
    var out=[];
    for(var e=el;e&&e!==sec;e=e.parentElement){
      var k=0;for(var x=e.parentElement.firstElementChild;x!==e;x=x.nextElementSibling)if(x.tagName===e.tagName)k++;
      out.unshift({tag:e.tagName.toLowerCase(),i:k});
    }
    return out;
  }
  function byStep(sec,steps){
    var el=sec;steps.forEach(function(st){
      if(!el)return;var same=[].filter.call(el.children,function(c){return c.tagName.toLowerCase()===st.tag;});el=same[st.i];
    });
    return el;
  }
  // atEnd: カーソルを末尾に置く（Tab で移ったとき。押したときは、押した位置にブラウザが置く）
  // 直している箱を確定する。まだフォーカスが入る前（押した直後や Tab の直後）は blur が起きないので、ここで閉じる
  function edDone(){if(!edEl)return;edEl.blur();if(edEl)edEnd(true);}
  function edStart(el,atEnd){
    edDone();
    edEl=el;edOrig=el.innerHTML;edText=el.textContent;
    el.classList.remove('vw-ed-err');el.classList.add('vw-editing');
    el.contentEditable='plaintext-only';if(el.contentEditable!=='plaintext-only')el.contentEditable='true';
    setTimeout(function(){
      if(edEl!==el)return;
      if(document.activeElement!==el)el.focus();
      if(atEnd){var r=document.createRange(),s=getSelection();r.selectNodeContents(el);r.collapse(false);s.removeAllRanges();s.addRange(r);}
    },0);
  }
  // Tab で次の箱、Shift+Tab で前の箱へ移る（ページの中の並び順。直せる箱どうしが重なって、下の箱を押せないときの逃げ道）
  function edStep(d){
    var list=[].slice.call(slides[i].querySelectorAll('.vw-ed'));if(!list.length)return;
    var k=list.indexOf(edEl);k=k<0?(d>0?0:list.length-1):(k+d+list.length)%list.length;
    edStart(list[k],true);
  }
  function edEnd(save){
    var el=edEl;if(!el)return;edEl=null;
    el.removeAttribute('contenteditable');el.classList.remove('vw-editing');
    var html=save?clean(el,edOrig):edOrig;
    el.innerHTML=html;  // 取り消しと、変わらなかったときは元の中身に戻す（ブラウザが足したタグも消える）
    if(html!==edOrig)saveEdit(el,edText,html);
  }
  // 保存の前に、ブラウザが混ぜるもの（div、font、style 属性、&nbsp;、末尾の <br>）を取り除く。元からある強調の要素と属性は残す
  function clean(el,orig){
    var box=el.cloneNode(true), nb=/\u00a0|&nbsp;/.test(orig);
    (function walk(n){
      [].slice.call(n.childNodes).forEach(function(c){
        if(c.nodeType===3){var t=c.nodeValue.replace(/\u200b/g,'');if(!nb)t=t.replace(/\u00a0/g,' ');c.nodeValue=t;return;}
        if(c.nodeType!==1)return;  // コメントは残す
        walk(c);
        if(!INLINE.test(c.tagName)){while(c.firstChild)n.insertBefore(c.firstChild,c);n.removeChild(c);return;}  // div、font などは中身だけ残す
        [].slice.call(c.attributes).forEach(function(a){
          if(/^on/i.test(a.name)||a.name==='contenteditable'||(a.name==='style'&&orig.indexOf(a.value)<0))c.removeAttribute(a.name);
        });
        if(!/^(BR|WBR)$/.test(c.tagName)&&!c.textContent&&orig.indexOf(c.outerHTML)<0)n.removeChild(c);  // 中身が消えた強調は外す（元から空の飾りは残す）
      });
    })(box);
    var last=box.lastChild;
    if(last&&last.nodeType===1&&last.tagName==='BR'&&!/<br>\s*$/i.test(orig))box.removeChild(last);
    return box.innerHTML;
  }
  function insBr(){
    var s=getSelection();if(!s.rangeCount)return;
    var r=s.getRangeAt(0);r.deleteContents();
    var br=document.createElement('br'), t=document.createTextNode('\u200b');  // 改行の後ろにカーソルを置くための仮の文字（保存の前に消す）
    r.insertNode(br);br.parentNode.insertBefore(t,br.nextSibling);
    r.setStart(t,1);r.collapse(true);s.removeAllRanges();s.addRange(r);
  }
  // 保存は順に1つずつ送る（続けて直したとき、前の保存の後の時刻で次を送る）
  function saveEdit(el,text,html){
    var sec=el.closest('section.slide');
    if(!sec||!sec.id){el.classList.add('vw-ed-err');note('このページの情報が不足しているため保存できません。AI に修正を頼んでください。','err');return;}
    var steps=stepsOf(el,sec);
    saving++;note('保存中…');
    queue=queue.then(function(){
      return fetch('/api/edit',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({path:location.pathname,id:sec.id,steps:steps,old_text:text,new_html:html,mtime:seen})})
      .then(function(r){return r.json().then(function(j){return [r.status,j];});})
      .then(function(a){
        var j=a[1];
        if(a[0]===200){
          if(j.mtime!==seen){mine.push(seen);seen=j.mtime;}
          var th=thumbs[slides.indexOf(sec)], tc=th&&byStep(th.querySelector('section.slide'),steps);if(tc)tc.innerHTML=html;
          note('保存しました'+(j.version?'。直前の版: '+j.version:''),'ok');
        }else{if(a[0]===409)held=true;el.classList.add('vw-ed-err');note(j.error||'保存できませんでした。もう一度お試しください。','err',a[0]===409);}
      });
    }).catch(function(){el.classList.add('vw-ed-err');note('サーバーに接続できないため保存できませんでした。AI に確認を頼んでください。','err');})
      .then(function(){saving--;});
  }
  function note(msg,kind,reload){
    var m=edMsg;m.className=kind||'';m.textContent=msg;
    if(reload){var b=mk0('button','rl','再読み込み');b.addEventListener('click',reloadKeep);m.appendChild(b);}
    if(kind==='ok')setTimeout(function(){if(m.textContent===msg)note('');},4000);  // 保存できた知らせは消す（狭い幅ではページに重なるため）
  }
  if(HTTP){
    // 押した文字の箱を、押した位置にカーソルを置いて直し始める（mousedown のうちに編集できる状態にする）
    document.addEventListener('mousedown',function(e){
      if(!edOn||mode!=='single'||!slides[i].contains(e.target))return;
      var el=edBox(e.target);if(el&&el!==edEl)edStart(el);
    },true);
    document.addEventListener('click',function(e){if(edOn&&mode==='single'&&slides[i].contains(e.target)&&e.target.closest('a'))e.preventDefault();},true);  // 直すときはリンクに飛ばない
    document.addEventListener('keydown',function(e){
      if(!edEl||e.target!==edEl||e.isComposing||e.keyCode===229)return;  // 日本語の変換中の Enter と Esc は、変換に使う
      if(e.key==='Escape'){e.preventDefault();e.stopPropagation();edEnd(false);}
      else if(e.key==='Tab'){e.preventDefault();e.stopPropagation();edStep(e.shiftKey?-1:1);}  // 画面全体のキーの処理に渡さない（2つ進まないように）
      else if(e.key==='Enter'){e.preventDefault();if(e.shiftKey)insBr();else edEl.blur();}
      else if((e.metaKey||e.ctrlKey)&&/^[biu]$/i.test(e.key))e.preventDefault();
    },true);
    document.addEventListener('focusout',function(e){if(edEl&&e.target===edEl)edEnd(true);});
    // 貼り付けと落とし込みは、文字だけを入れる（ほかのページの書式を持ち込まない）
    document.addEventListener('paste',function(e){
      if(!edEl||!edEl.contains(e.target))return;
      e.preventDefault();document.execCommand('insertText',false,(e.clipboardData.getData('text/plain')||'').replace(/\s*\r?\n\s*/g,' '));
    });
    document.addEventListener('drop',function(e){if(edEl&&edEl.contains(e.target))e.preventDefault();});
    try{if(!GUIDE&&sessionStorage.getItem('slides.edit')==='1')setEdit(true);}catch(e){}
  }
})();
