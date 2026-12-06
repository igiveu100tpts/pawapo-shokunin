/* pawapo-shokunin スキルの起動時の画面（スライドの一覧）。serve.py が window.HOME にデータを入れ、ここで組み立てる。
   左のメニュー: スライド（その下に字下げしたプロジェクト）、メッセージング（基本ルール、シーン別ルール）、
   デザイン（基本ルール、テーマ、アイコン）、ストック、スキル本体、ヘルプ。作者の手元（設定.json の edit_skill）では、配らない見本を「開発用」に出す。
   基本ルール、シーン別ルール、テーマ、アイコン、ストックの画面の上には、持ち主の段（すべて、デフォルト、チーム、パーソナル）の切り替えを出す（#kit:content~<段> など）。
   チームは会社のライブラリのもの（全社と、各自の ID のフォルダ）。画面の上のタブ（全社、みんなの共有、自分の共有）で分ける。パーソナルは自分のもの全部で、共有済みか未共有かの札を付ける。自分が共有したものは両方に出る。
   上の帯: 検索、並べ替え、表示（格子／リスト）。狭い画面では、メニューは ☰ で開く引き出しになる。
   場所は URL の # に、並べ替えと表示は localStorage に残す（URL の ?sort=name&layout=list でも指定できる）。/ で検索、Esc で消す。 */
(function(){
  var H=window.HOME||{decks:[],kit:{}}, D=H.decks||[], K=H.kit||{};
  var STAGES=['ページ割り','ラフ','作り込み'];
  function get(k,d){try{return localStorage.getItem('slides.home.'+k)||d;}catch(e){return d;}}
  function set(k,v){try{localStorage.setItem('slides.home.'+k,v);}catch(e){}}
  var st={layout:get('layout','grid'),sort:get('sort','time'),q:''};
  (function(){var u=new URLSearchParams(location.search);if(u.get('layout'))st.layout=u.get('layout');if(u.get('sort'))st.sort=u.get('sort');})();
  var menu=document.getElementById('menu'), bar=document.getElementById('hbar'), view=document.getElementById('hview');

  function el(tag,cls,text){var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e;}
  function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function href(rel){return '/deck/'+rel.split('/').map(encodeURIComponent).join('/');}
  function hashOf(r){return '#'+encodeURIComponent(r).replace(/%3A/g,':');}
  function route(){return decodeURIComponent(location.hash.slice(1))||'all';}
  var ICON={
    grid:'<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="1.5" y="1.5" width="5.5" height="5.5" rx="1"/><rect x="9" y="1.5" width="5.5" height="5.5" rx="1"/><rect x="1.5" y="9" width="5.5" height="5.5" rx="1"/><rect x="9" y="9" width="5.5" height="5.5" rx="1"/></svg>',
    list:'<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="1.5" y="2" width="13" height="2.5" rx="1"/><rect x="1.5" y="6.75" width="13" height="2.5" rx="1"/><rect x="1.5" y="11.5" width="13" height="2.5" rx="1"/></svg>',
    menu:'<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="2" y="3" width="12" height="1.6" rx=".8"/><rect x="2" y="7.2" width="12" height="1.6" rx=".8"/><rect x="2" y="11.4" width="12" height="1.6" rx=".8"/></svg>'
  };

  // ---------- 左のメニュー
  function projects(){
    var m={};D.forEach(function(d){(m[d.project]=m[d.project]||[]).push(d.t);});
    return Object.keys(m).sort(function(a,b){return Math.max.apply(null,m[b])-Math.max.apply(null,m[a]);})
      .map(function(p){return {name:p,n:m[p].length};});
  }
  function item(r,label,n,cur){
    var on=r===cur||(!selCat&&cur.indexOf(r+'/')===0)||r===selCat;
    var a=el('a','mi'+(on?' on':''));a.href=hashOf(r);
    a.appendChild(el('span','l',label));if(n!=null)a.appendChild(el('span','c',String(n)));
    a.addEventListener('click',function(){document.body.classList.remove('menu-open');});
    return a;
  }
  function isIcons(r){return /^icons(~|\/|$)/.test(r);}
  var selCat=null;  // 中の画面を開いているとき、メニューで選んだ状態にする項目
  function buildMenu(cur){
    menu.innerHTML='';
    var km=cur.match(/^(kit:[a-z_]+|cat:[a-z]+|icons|doc:[a-z]+)/);
    selCat=km?km[1]:null;
    if(/^cat:kata/.test(cur))selCat='kit:rules_design';  // 部品は、デザインの基本ルールの中の切り替え
    if(/^doc:(skill|steps|guides)/.test(cur))selCat='doc:skill';
    var g=el('div','mg');
    var g=el('div','mg');
    g.appendChild(item('all','スライド',D.length,cur));
    // プロジェクトは最近更新した順に5件出し、残りはたたむ。開いているプロジェクトは、たたんでいても出す
    var ps=projects(), PLIM=5, popen=get('projects','')==='open', curP=cur.indexOf('p:')===0?cur.slice(2):null;
    var pshown=popen?ps:ps.slice(0,PLIM);
    if(curP&&!pshown.some(function(x){return x.name===curP;}))pshown=pshown.concat(ps.filter(function(x){return x.name===curP;}));
    pshown.forEach(function(p){var a=item('p:'+p.name,p.name,p.n,cur);a.classList.add('sub');g.appendChild(a);});
    if(ps.length>PLIM&&(popen||ps.length>pshown.length)){
      var pm=el('button','mi sub mmore');pm.appendChild(el('span','l',popen?'たたむ':'ほか '+(ps.length-pshown.length)+' 件'));pm.appendChild(el('span','c',popen?'▴':'▾'));
      pm.setAttribute('aria-expanded',popen?'true':'false');
      pm.addEventListener('click',function(){set('projects',popen?'closed':'open');buildMenu(cur);});
      g.appendChild(pm);
    }
    menu.appendChild(g);
    var docs=K.docs||{}, decks=K.decks||{};
    function deckLink(label,d,hash){
      if(!d)return null;var a=el('a','mi');a.href=(d.url||href(d.rel))+(hash||'');a.appendChild(el('span','l',label));a.appendChild(el('span','go','↗'));
      a.title=d.n?'スライドを開く（'+d.n+'枚）':'使い方を開く';return a;
    }
    function cnt(d){return d&&d.pages?d.pages.length:null;}
    function nOf(list){return (list||[]).filter(function(x){return !x.draft&&!isOther(x);}).length;}  // 段を選ばない一覧に出る数
    [['メッセージング',[item('kit:rules_msg','基本ルール',nOf(K.rules_msg),cur),item('kit:content','シーン別ルール',nOf(K.content),cur)]],
     ['デザイン',[item('kit:rules_design','基本ルール',nOf(K.rules_design),cur),item('kit:themes','テーマ',nOf(K.themes),cur),
                 (K.icons||[]).length?item('icons','アイコン',K.icons.filter(function(x){return !x.others;}).length,cur):null]],
     [null,[decks.kpage?item('cat:kpage','ストック',nOf(decks.kpage.pages),cur):null,
            (docs.skill||[]).length?item('doc:skill','スキル本体',null,cur):null,
            decks.help?deckLink('ヘルプ',decks.help,'#1'):item('doc:start','ヘルプ',null,cur)]],  // 使い方のスライド（examples/使い方.html）があれば開く。なければ文書
     ['開発用',K.author?[decks.parts?item('cat:parts','旧部品',cnt(decks.parts),cur):null,decks.pages?item('cat:pages','旧手本',cnt(decks.pages),cur):null,
                        decks.kadv?item('cat:kadv','技法',cnt(decks.kadv),cur):null]:[]]  // 配らない見本。作者の手元だけ
    ].forEach(function(gr){
      var xs=gr[1].filter(Boolean);if(!xs.length)return;  // 中身のない見出しは出さない
      var k=el('div','mg');if(gr[0])k.appendChild(el('div','mh',gr[0]));
      xs.forEach(function(x){k.appendChild(x);});
      menu.appendChild(k);
    });
    // 探しているフォルダ: ふだんは見ないので、たたんでおく（スライドが出ないときに開いて確かめる）
    document.getElementById('roots').innerHTML='<details><summary>表示するフォルダ</summary>'+(H.roots||[]).map(function(r){return '<span>'+esc(r)+'</span>';}).join('')+'</details>';
    // 自分の置き場所（隠しフォルダなので、ここから開けるようにする）
    var mine=(K.library||{}).personal;
    if(mine){
      var mo=el('button','mine','パーソナルフォルダを開く');mo.title=mine;
      mo.addEventListener('click',function(){
        fetch('/api/reveal',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).then(function(r){return r.json();}).then(function(j){
          mo.textContent=j.error?(j.path||mine):'開きました';if(!j.error)setTimeout(function(){mo.textContent='パーソナルフォルダを開く';},1800);
        }).catch(function(){mo.textContent=mine;});
      });
      var rt=document.getElementById('roots');rt.insertBefore(mo,rt.firstChild);
    }
  }
  // 段の札。一覧の全体では「チーム・全社」「パーソナル・未共有」のように、段を選んだ画面では段を省いて出す。デフォルト（スキルに付属）には付けない
  function tierText(x,only){
    var t=x&&x.tier;if(!t||t==='デフォルト')return '';
    var sub=(only==='チーム'||(only!=='パーソナル'&&t==='チーム'))?whoText(x.who):(x.state||'');
    return only?sub:t+(sub?'・'+sub:'');
  }
  function whoText(w){return w&&w===(K.library||{}).id?w+'（自分）':w||'';}
  function tierTag(x,only){var t=tierText(x,only);return t?el('em','tag'+(only==='チーム'||!x.state?'':x.state==='未共有'?' un':' done'),t):null;}
  function inTier(x,t){return tierOf(x)===t||(t==='チーム'&&!!x.who);}  // 自分が共有したものは、チームにも出す
  function isOther(x){return tierOf(x)==='チーム'&&x.who!=='全社';}  // ほかの人が共有したもの
  // 画面の上の、持ち主の段の切り替え（すべて、デフォルト、チーム〔会社のライブラリを使う設定のときだけ〕、パーソナル）。件数を添える。
  // 「すべて」には、ほかの人が共有したものを混ぜない（チームを選ぶと、全社、みんなの共有、自分の共有のタブが出る）
  function tierNames(base){
    if(base==='cat:kpage')return (K.stock_tiers||[]).map(function(t){return t.label;});
    return ['デフォルト'].concat((K.library||{}).uses?['チーム']:[],['パーソナル']);
  }
  function tierChips(base,list,only,count){
    var nav=el('nav','chips tiers');nav.setAttribute('aria-label','持ち主の段');
    [''].concat(tierNames(base)).forEach(function(t){
      var a=el('a','chip'+(t===(only||'')?' on':''),t||'すべて');a.href=hashOf(t?base+'~'+t:base);
      var n=count?count(t):list.filter(function(x){return !x.draft&&(t?inTier(x,t):!isOther(x));}).length;
      a.appendChild(el('span','',String(n)));nav.appendChild(a);
    });
    view.appendChild(nav);
  }
  // チームの画面の上のタブ: 全社、みんなの共有（ほかの人）、自分の共有。人数が増えても高さが変わらないように、人はタブに並べない。
  // ほかの人のものは「みんなの共有」を選んだときだけ出し、下の行の人のボタンか一覧で切り替える（whoRow）。カードの持ち主の札を押しても絞れる。
  // 段を選ばない一覧には、ほかの人のものを出さない。hit は検索に当たるか（タブの件数は、検索に当たる数にする）
  var team={tab:'',owner:''};
  var TABS=[['co','全社',function(x){return x.who==='全社';}],['others','みんなの共有',isOther],['me','自分の共有',function(x){return !!x.who&&tierOf(x)==='パーソナル';}]];
  function teamTabs(list,only,again,hit){
    if(only!=='チーム')return only?list:list.filter(function(x){return !isOther(x);});
    function of(t){return list.filter(t[2]);}
    var now=TABS.filter(function(t){return t[0]===team.tab;})[0]||TABS.filter(function(t){return of(t).length;})[0]||TABS[0];
    var nav=el('nav','chips owners');nav.setAttribute('aria-label','共有した人');
    TABS.forEach(function(t){
      var b=el('button',t===now?'on':'',t[1]);b.setAttribute('aria-pressed',t===now?'true':'false');
      b.appendChild(el('span','',String(of(t).filter(function(x){return !st.q||!hit||hit(x);}).length)));
      b.addEventListener('click',function(){team.tab=t[0];team.owner='';again();});nav.appendChild(b);
    });
    var out=of(now);
    view.appendChild(nav);
    if(now[0]==='others'&&out.length)out=whoRow(out,again,hit);
    return out;
  }
  // みんなの共有の、持ち主の切り替え: 全員、人のボタン（最近見た人、件数の多い人の順に、入る数だけ）、残りは「ほか N 人」の一覧から選ぶ
  function whoRow(list,again,hit){
    var m={};list.forEach(function(x){m[x.who]=m[x.who]||{w:x.who,n:0,k:0};m[x.who].n++;if(!st.q||!hit||hit(x))m[x.who].k++;});
    if(team.owner&&!m[team.owner])team.owner='';
    var rec=get('owners','').split(',').filter(function(w){return m[w];});
    var ws=Object.keys(m).sort(function(a,b){var i=rec.indexOf(a),j=rec.indexOf(b);return (i<0?99:i)-(j<0?99:j)||m[b].n-m[a].n||a.localeCompare(b);});
    var cap=window.innerWidth<700?3:6, top=ws.slice(0,ws.length<=cap+1?ws.length:cap);
    if(team.owner&&top.indexOf(team.owner)<0)top[top.length-1]=team.owner;
    function pick(w){team.owner=w;if(w&&rec.indexOf(w)!==0)set('owners',[w].concat(rec.filter(function(x){return x!==w;})).slice(0,6).join(','));again();}
    var row=el('nav','chips people');row.setAttribute('aria-label','持ち主');
    function chip(w,label,n){var c=el('button',w===team.owner?'on':'',label);c.setAttribute('aria-pressed',w===team.owner?'true':'false');
      c.appendChild(el('span','',String(n)));c.addEventListener('click',function(){pick(w);});row.appendChild(c);}
    chip('','全員',ws.reduce(function(t,w){return t+m[w].k;},0));
    top.slice().sort(function(a,b){return ws.indexOf(a)-ws.indexOf(b);}).forEach(function(w){chip(w,w,m[w].k);});
    var rest=ws.length-top.length;
    if(rest>0){
      var wrap=el('span','pick'), bt=el('button','pickbtn','ほか '+rest+' 人 ▾'), pop=el('div','pop');
      bt.type='button';bt.setAttribute('aria-expanded','false');pop.hidden=true;
      var f=el('input');f.type='search';f.placeholder='名前で絞り込み';f.setAttribute('aria-label','名前で絞り込み');f.autocomplete='off';
      var ul=el('div','plist');
      function draw(){
        ul.innerHTML='';var v=f.value.trim().toLowerCase();
        Object.keys(m).sort().filter(function(w){return w.indexOf(v)>=0;}).forEach(function(w){
          var o=el('button',w===team.owner?'on':'',w);o.type='button';o.appendChild(el('span','',String(m[w].k)));o.addEventListener('click',function(){pick(w);});ul.appendChild(o);});
        if(!ul.children.length)ul.appendChild(el('p','','見つかりません。'));
      }
      function close(){pop.hidden=true;bt.setAttribute('aria-expanded','false');document.removeEventListener('mousedown',out);}
      function out(e){if(!wrap.contains(e.target))close();}
      bt.addEventListener('click',function(){
        if(!pop.hidden)return close();
        f.value='';draw();pop.hidden=false;bt.setAttribute('aria-expanded','true');
        pop.classList.toggle('left',bt.getBoundingClientRect().left+250>window.innerWidth);  // 右に入らないときは、左へ出す
        f.focus();document.addEventListener('mousedown',out);
      });
      f.addEventListener('input',draw);
      pop.addEventListener('keydown',function(e){
        var os=[].slice.call(ul.querySelectorAll('button')), i=os.indexOf(document.activeElement);
        if(e.key==='Escape'){close();bt.focus();}
        else if(e.key==='ArrowDown'&&os.length)os[Math.min(i+1,os.length-1)].focus();
        else if(e.key==='ArrowUp'&&os.length)(i>0?os[i-1]:f).focus();
        else if(e.key==='Enter'&&document.activeElement===f&&os.length&&!e.isComposing)os[0].click();
        else return;
        e.preventDefault();e.stopPropagation();
      });
      pop.appendChild(f);pop.appendChild(ul);wrap.appendChild(bt);wrap.appendChild(pop);row.appendChild(wrap);
    }
    view.appendChild(row);
    return team.owner?list.filter(function(x){return x.who===team.owner;}):list;
  }
  // 持ち主の札: ほかの人のものなら、押すとその人のものだけにする
  function whoTag(x,only,base){
    var t=tierTag(x,only);
    if(t&&isOther(x)&&only==='チーム'){
      t.classList.add('who');t.title=x.who+' が共有したものだけを表示';
      t.addEventListener('click',function(e){e.preventDefault();e.stopPropagation();team.tab='others';team.owner=x.who;renderView();window.scrollTo(0,0);});
    }
    return t;
  }
  function teamEmpty(){return st.q&&team.owner?'「'+team.owner+'」のものには見つかりません。「全員」を押すと、全員から探せます。':st.q?'該当する項目がありません。上のタブの件数で、ほかに当たるものがあるか分かります。':team.tab==='me'?'まだ共有していません。パーソナルのものを開くと、共有の依頼文をコピーできます。':'まだありません。';}
  // カードが多いとき、60件ずつ出す。どこまで出したかは画面ごとに覚える（1件を開いて戻ったときに、元の位置に戻れるように）
  var STEP=60, lims={};
  function paged(arr,box,draw){
    var key=cur+'|'+team.tab+'|'+team.owner+'|'+st.q+'|'+chap, n=0, more=el('button','icmore');
    function fill(to){arr.slice(n,to).forEach(function(x){box.appendChild(draw(x));});n=Math.min(to,arr.length);
      if(n<arr.length){more.textContent='さらに表示（残り '+(arr.length-n)+'）';box.parentNode?box.after(more):setTimeout(function(){if(n<arr.length&&box.parentNode)box.after(more);},0);}else more.remove();}
    more.addEventListener('click',function(){lims[key]=n+STEP;fill(n+STEP);fit();});
    fill(lims[key]||STEP);
  }
  // 会社のライブラリを使う設定なのに見つからないとき: チームの画面には同期の手順、ほかの一覧には1行の知らせを出す。出したら true
  function missingNote(only,route){
    var m=(K.library||{}).missing;if(!m||only==='デフォルト'||only==='パーソナル')return false;
    var n=el('div','libmiss');
    if(only!=='チーム'){
      n.appendChild(el('span','','会社のライブラリが見つからないため、チームのものは表示されていません。'));
      var a=el('a','','つなぎ方を見る');a.href=hashOf(route+'~チーム');n.appendChild(a);view.appendChild(n);return true;
    }
    n.classList.add('full');
    n.appendChild(el('b','','会社のライブラリが見つかりません'));
    n.appendChild(el('p','','「'+m+'」を探しましたが、この PC にありませんでした。パーソナルとデフォルトのものは、そのまま使えます。'));
    var ol=el('ol');
    ['SharePoint で会社のライブラリのフォルダを開き、「同期」を押します。','OneDrive の同期が終わるまで待ちます。','下の「もう一度探す」を押します。出てこないときは、AI に「会社のライブラリをつないで」と頼んでください。'].forEach(function(t){ol.appendChild(el('li','',t));});
    n.appendChild(ol);
    var b=el('button','','もう一度探す');b.type='button';b.addEventListener('click',function(){location.reload();});n.appendChild(b);
    view.appendChild(n);return true;
  }
  // パーソナルのものを、チームに共有する、共有をやめるための依頼文。会社のライブラリにつながっているときだけ
  function shareText(x,kind,what){
    if(!(K.library||{}).root||tierOf(x)!=='パーソナル')return '';
    return x.state==='未共有'?what+'の'+kind+'をチームに共有して。社名、人名、実際の数字が残っていないかを先に点検して'
      :x.state==='共有済み'?what+'の'+kind+'の共有をやめて、未共有に戻して':'';
  }
  function promptBtn(t){
    var b=el('button','sprompt');b.title='クリックしてコピー';b.appendChild(el('span','',t));b.appendChild(el('em','','コピー'));
    b.addEventListener('click',function(){copyText(t,b);});return b;
  }

  // ---------- 上の帯
  var q=el('input');q.type='search';q.placeholder='検索';q.autocomplete='off';q.id='q';
  q.addEventListener('input',function(){st.q=q.value.trim().toLowerCase();renderView();});
  q.addEventListener('keydown',function(e){if(e.key==='Escape'){q.value='';st.q='';renderView();q.blur();}});
  function sortSel(){
    var sel=el('select','sort');sel.title='並べ替え';sel.setAttribute('aria-label','並べ替え');
    [['time','更新日時が新しい順'],['name','名前順']].forEach(function(o){var op=el('option','',o[1]);op.value=o[0];if(o[0]===st.sort)op.selected=true;sel.appendChild(op);});
    sel.addEventListener('change',function(){st.sort=sel.value;set('sort',st.sort);renderView();});
    return sel;
  }
  function buildBar(title,sub,isDeck,sortable){
    bar.innerHTML='';
    var mb=el('button','menubtn');mb.innerHTML=ICON.menu;mb.title='メニュー';mb.setAttribute('aria-label','メニュー');
    mb.addEventListener('click',function(){document.body.classList.toggle('menu-open');});
    bar.appendChild(mb);
    var h=el('div','ttl'+(sub&&sub.length>24?' stack':''));h.appendChild(el('h1','',title));if(sub)h.appendChild(el('span','sub',sub));bar.appendChild(h);  // 長い説明はタイトルの下の行に
    var c=el('div','ctl');
    var sw=el('label','search');sw.appendChild(q);sw.appendChild(el('kbd','','/'));c.appendChild(sw);
    if(isDeck){
      c.appendChild(sortSel());
      var vt=el('span','viewtg');vt.setAttribute('role','group');vt.setAttribute('aria-label','表示');
      [['grid','グリッド表示'],['list','リスト表示']].forEach(function(o){
        var b=el('button',o[0]===st.layout?'on':'');b.innerHTML=ICON[o[0]];b.title=o[1];b.setAttribute('aria-label',o[1]);b.setAttribute('aria-pressed',o[0]===st.layout);
        b.addEventListener('click',function(){st.layout=o[0];set('layout',st.layout);render();});vt.appendChild(b);
      });
      c.appendChild(vt);
    }
    if(sortable)c.appendChild(sortSel());
    bar.appendChild(c);
  }

  // ---------- スライド
  function prog(d){
    var p=el('span','prog');
    STAGES.forEach(function(k){if(d.stages[k]){var i=el('i','s-'+k);i.style.flex=d.stages[k];p.appendChild(i);}});
    return p;
  }
  // 縮小図: サーバーが撮った PNG を出す（/api/thumb。スライドが変わるとサーバーが撮り直す）。撮っている間は空けておき、撮れたら差し替える。
  // 撮れない環境（Chrome がない）や撮れなかったときは、これまでどおり iframe でスライドを描く（2026-11-25）
  function frame(src){var f=el('iframe');f.src=src;f.loading='lazy';f.tabIndex=-1;f.setAttribute('aria-hidden','true');return f;}
  // 撮っている間（202、混んでいれば 503）は fetch だけで2秒ごとに確かめ、撮れたら img に入れる。確かめるのは最大90回（3分）、
  // 撮れたのに画像が読めないときは2回まで。どちらも超えたら iframe にする。画面を移ってカードが消えたら止める
  // 撮り直しの間は、サーバーが前の縮小図を返す（X-Thumb-Stale）。そのまま出しておき、新しいものが撮れたら差し替える。
  // 確かめる間隔は、初めは短く（0.4秒、0.8秒）、あとは2秒
  function shot(t,src,q,mkFrame){
    var url='/api/thumb?src='+encodeURIComponent(src)+q, im=el('img','shot'), n=0, bad=0, shown=false;
    im.alt='';im.loading='lazy';im.decoding='async';
    function fallback(){if(!im.isConnected||shown)return;t.classList.remove('pending');im.replaceWith(mkFrame());fit();}
    function wait(){return n<2?400*(n+1):2000;}
    function check(){
      if(!im.isConnected)return;
      fetch(url,{cache:'no-store'}).then(function(r){
        if(!im.isConnected)return;
        var stale=r.status===200&&r.headers.get('X-Thumb-Stale');
        if(r.status===200&&!stale){if(bad++<2)im.src=url+'&r='+(++n);else fallback();}
        else if((stale||r.status===202||r.status===503)&&n++<90){if(!shown)t.classList.add('pending');setTimeout(check,wait());}
        else fallback();
      },fallback);
    }
    // 出した画像が前の縮小図かどうかは、画像からは分からないので、1回だけ問い合わせて確かめる
    var asked=false;
    im.addEventListener('load',function(){
      shown=true;t.classList.remove('pending');
      if(asked)return;asked=true;
      fetch(url,{cache:'no-store'}).then(function(r){
        if(im.isConnected&&r.status===200&&r.headers.get('X-Thumb-Stale'))setTimeout(check,wait());
      },function(){});
    });
    im.addEventListener('error',check);
    im.src=url;t.insertBefore(im,t.firstChild);
  }
  function thumb(d,cls){
    var t=el('span',cls);
    t.title=STAGES.filter(function(k){return d.stages[k];}).map(function(k){return k+' '+d.stages[k];}).join(' ／ ')||'ページなし';
    var sz=d.size||[1280,720];t.style.aspectRatio=sz[0]+'/'+sz[1];
    if(d.n){shot(t,href(d.rel),'&draft=1',function(){var f=frame(href(d.rel)+'?print&draft');f.style.width=sz[0]+'px';f.style.height=sz[1]+'px';f.setAttribute('data-w',sz[0]);return f;});t.appendChild(prog(d));}
    else t.appendChild(el('span','nopage','ページなし'));
    return t;
  }
  function meta(d){
    var m=[d.n?d.n+'枚':'ページなし'];
    if(d.n&&d.stages['作り込み']<d.n)m.push('作り込み '+d.stages['作り込み']+'/'+d.n);
    m.push(d.when);
    var s=el('span','meta',m.join(' ・ '));
    if(d.open){s.appendChild(document.createTextNode(' ・ '));s.appendChild(el('span','open','未定 '+d.open));}
    return s;
  }
  var showProject=true;
  function card(d,list){
    var a=el('a',list?'lrow':'tile');a.href=href(d.rel);a.title=d.rel;
    a.appendChild(thumb(d,list?'thumb sm':'thumb'));
    var c=list?el('span','lc'):a;
    if(showProject)c.appendChild(el('span','ov',d.project));
    c.appendChild(el('b','',d.name));
    c.appendChild(el('span','purpose',d.purpose||'目的未記入'));
    if(list)a.appendChild(c);
    a.appendChild(meta(d));
    return a;
  }
  function matches(d){return !st.q||(d.name+' '+d.purpose+' '+d.project).toLowerCase().indexOf(st.q)>=0;}
  function renderDecks(arr){
    view.innerHTML='';
    arr=arr.filter(matches).sort(function(a,b){return st.sort==='name'?a.name.localeCompare(b.name,'ja'):b.t-a.t;});
    if(!arr.length){view.appendChild(el('p','none',st.q?'該当するスライドがありません。':'スライドがまだありません。AI に「スライドを作りたい」と頼むと、ここに表示されます。'));return;}
    var box=el('div',st.layout==='list'?'lrows':'tiles');
    arr.forEach(function(d){box.appendChild(card(d,st.layout==='list'));});
    view.appendChild(box);fit();
  }

  // ---------- スキルの持ち物
  // name: 一覧に戻るリンクと共有の依頼文での呼び名、title: 画面の上の名前、desc: 説明
  var KIT={
    rules_msg:{name:'メッセージングの基本ルール',title:'メッセージング ・ 基本ルール',back:'基本ルール',
               desc:'何を、誰に、どの順で、どれだけ伝えるかの決め方と、言葉と文で守ることです。どのシーンでも使います。スライドごとに切り替えられます。'},
    content:{name:'シーン',title:'シーン別ルール',back:'シーン別ルール',desc:'提案・定例・研修など、場面に合わせた書き方です。スライドごとに1つ選び、変更は AI に頼めます。'},
    rules_design:{name:'デザインの基本ルール',title:'デザイン ・ 基本ルール',back:'基本ルール',
               desc:'ページの見た目を何から、どの順に決めるかと、どのテーマでも守ることです。スライドごとに切り替えられます。'},
    themes:{name:'テーマ',title:'テーマ',back:'テーマ',desc:'色やフォント、図形などのデザインです。スライドごとに1つ選び、変更は AI に頼めます。'}
  };
  var DOC={
    start:['ヘルプ','AI への頼み方、5つのステップ、画面の見方をまとめたガイドです。'],
    skill:['スキル本体','AI がスライドを作るときに読む指示です。SKILL.md は最初に読む指示、ステップはそのつど読む指示、文書は必要なときに読む文書です。'],
    steps:['スキル本体','AI がスライドを作るときに読む指示です。SKILL.md は最初に読む指示、ステップはそのつど読む指示、文書は必要なときに読む文書です。'],
    guides:['スキル本体','AI がスライドを作るときに読む指示です。SKILL.md は最初に読む指示、ステップはそのつど読む指示、文書は必要なときに読む文書です。']
  };
  function tierOf(x){return x.tier||'デフォルト';}
  // 一覧の行: 名前、説明、版と最終更新、使っているスライドの数。作成者が2人以上になったら作成者も出す
  // 準備中の枠（draft）は、薄くして「準備中」のタグを付け、使えるものの下にまとめる
  function renderKit(k,only){
    view.innerHTML='';
    if(k==='rules_design')ruleTabs('kit:rules_design');
    tierChips('kit:'+k,K[k]||[],only);
    var all=((K[k])||[]).slice(), miss=missingNote(only,'kit:'+k);
    if(miss&&only)return;
    function hit(x){return !st.q||(x.name+' '+(x.desc||x.purpose||'')+' '+(x.author||'')+' '+(x.who||'')).toLowerCase().indexOf(st.q)>=0;}
    var items=teamTabs(all.filter(function(x){return !only||inTier(x,only);}),only,function(){renderKit(k,only);},hit).filter(hit), authors={};
    items.forEach(function(x){if(x.author)authors[x.author]=1;});
    var many=Object.keys(authors).length>1;  // 作成者が「標準」（スキルに付属）だけなら、作成者の列は出さない
    items.sort(function(a,b){return (a.draft?1:0)-(b.draft?1:0)||(st.sort==='name'?a.name.localeCompare(b.name,'ja'):(b.t||0)-(a.t||0));});
    if(k==='themes')return renderThemeCards(items,only);
    var box=el('div','krows'+(many?' many':''));
    paged(items,box,function(x){
      var r=el('a','krow'+(x.draft?' kdraft':''));r.href=hashOf('kit:'+k+'/'+x.name);
      var n=el('b','',x.name);if(x.default)n.appendChild(el('em','','既定'));if(x.draft)n.appendChild(el('em','tag','準備中'));
      var tt=whoTag(x,only);if(tt)n.appendChild(tt);
      r.appendChild(n);
      r.appendChild(el('span','d',x.desc||x.purpose||''));
      if(many)r.appendChild(el('span','pl',x.author==='標準'?'デフォルト':(x.author||'—')));
      r.appendChild(el('span','pl',[x.ver,x.when&&x.when.slice(5).replace('-','/')+' 更新',x.draft?'未使用':x.used+' 件で使用'].filter(Boolean).join(' ・ ')));
      if(x.path)r.title=x.path;
      return r;
    });
    if(!box.children.length)box.appendChild(el('p','none',only==='チーム'?teamEmpty():only&&!st.q?'まだありません。AI に頼むと、ここに追加されます。':'該当する項目がありません。'));
    view.appendChild(box);
  }
  // テーマの一覧: カードに、見本の表紙と本文2枚の画像（scripts/theme_preview.py が作る）、名前、説明を出す
  function renderThemeCards(items,only){
    var g=el('div','tcards');
    paged(items,g,function(x){
      var a=el('a','tcard');a.href=hashOf('kit:themes/'+x.name);
      var th=el('div','tthumbs');
      if((x.card||[]).length)x.card.slice(0,3).forEach(function(s,i){var im=el('img',i?'s':'m');im.src=s;im.alt='';im.loading='lazy';th.appendChild(im);});
      else th.appendChild(el('span','nop','プレビュー画像がありません。'));
      a.appendChild(th);
      var n=el('b','',x.name);if(x.default)n.appendChild(el('em','','既定'));var tt=whoTag(x,only);if(tt)n.appendChild(tt);
      a.appendChild(n);a.appendChild(el('span','d',x.desc||''));
      a.appendChild(el('span','pl',[x.ver,x.when&&x.when.slice(5).replace('-','/')+' 更新',x.used+' 件で使用'].filter(Boolean).join(' ・ ')));
      return a;
    });
    if(!g.children.length)g.appendChild(el('p','none',only==='チーム'?teamEmpty():only&&!st.q?'まだありません。AI に頼むと、ここに追加されます。':'該当するテーマがありません。'));
    view.appendChild(g);
  }
  // 中身の画面の上: 版、作成、最終更新の1行と、たたんだ変更履歴
  function kitHead(x){
    var h=el('div','khead');
    var line=[x.draft&&'準備中（スライドでは使わない）',x.ver,x.author&&(x.author==='標準'?'デフォルト（スキルに付属）':'作成 '+x.author+(x.created?'（'+x.created+'）':'')),
              x.when&&'最終更新 '+(x.by&&x.author!=='標準'?x.by+'（'+x.when+'）':x.when)].filter(Boolean);
    h.appendChild(el('div','kmeta',line.join(' ・ ')));
    if(x.log&&x.log.length){
      var d=el('details','klog');d.appendChild(el('summary','','変更履歴（'+x.log.length+'）'));
      var ul=el('ul');x.log.forEach(function(t){var li=el('li');li.innerHTML=inline(t);ul.appendChild(li);});
      d.appendChild(ul);h.appendChild(d);
    }
    return h;
  }

  // スキルに付属のシーン: どんな場面に向くか、Claude への頼み方、本文を見せる
  function renderSceneCard(x){
    var w=el('div','scene');
    function block(title){var s=el('section','sblock');s.appendChild(el('h3','',title));w.appendChild(s);return s;}
    if((x.facts||[]).length){
      var f=block('向いている場面'), dl=el('dl');
      x.facts.forEach(function(r){dl.appendChild(el('dt','',r[0]));dl.appendChild(el('dd','',r[1]));});f.appendChild(dl);
    }
    if((x.covers||[]).length){
      var c=block('このシーンで AI が調整すること'), tg=el('div','stags');
      x.covers.forEach(function(n){tg.appendChild(el('span','',n));});c.appendChild(tg);
    }
    var p=block('AI への頼み方');
    ['「'+x.name+'」のシーンでスライドを作りたい','このスライドのシーンを「'+x.name+'」に変えて','「'+x.name+'」のシーンをコピーして、自分の会社に合わせて直して'].forEach(function(t){
      var b=el('button','sprompt');b.title='クリックしてコピー';b.appendChild(el('span','',t));b.appendChild(el('em','','コピー'));
      b.addEventListener('click',function(){copyText(t,b);});p.appendChild(b);
    });
    view.appendChild(w);
    if(x.path){view.appendChild(el('h3','tsec','本文'));renderFiles([x.path],[x.tier==='デフォルト'?'skill/'+x.path+'（デフォルト）':x.path]);}
  }

  // テーマの見本の画像: クリックで同じ画面の上に大きく出し、左右のボタンと矢印キーで同じ並びの前後に移る。
  // Esc、×、外側のクリックで閉じる。⌘ や Ctrl を押したクリックは、これまでどおり画像を新しいタブで開く
  function shots(box,list){
    list.forEach(function(p,i){var f=el('a','tshot');f.href=p.src;f.target='_blank';f.title=p.title||'';
      var im=el('img');im.src=p.src;im.alt=p.title||'';im.loading='lazy';f.appendChild(im);box.appendChild(f);
      f.addEventListener('click',function(e){if(e.metaKey||e.ctrlKey||e.shiftKey||e.button)return;e.preventDefault();lbOpen(list,i);});
    });
  }
  var LB=null;
  function lbOpen(list,i){
    if(!LB){
      var o=el('div','lbox'), fig=el('div','lfig'), im=el('img'), cap=el('div','lcap');
      var pv=el('button','lnav prev','‹'), nx=el('button','lnav next','›'), x=el('button','lclose','×');
      pv.title='前へ（←）';nx.title='次へ（→）';x.title='閉じる（Esc）';
      fig.appendChild(im);o.appendChild(fig);o.appendChild(cap);o.appendChild(pv);o.appendChild(nx);o.appendChild(x);
      o.addEventListener('click',function(e){if(e.target===o||e.target===fig)lbClose();});
      pv.addEventListener('click',function(){lbGo(-1);});nx.addEventListener('click',function(){lbGo(1);});x.addEventListener('click',lbClose);
      document.body.appendChild(o);LB={o:o,im:im,cap:cap,pv:pv,nx:nx};
    }
    LB.list=list;LB.i=i;lbShow();LB.o.classList.add('on');document.body.classList.add('lb-open');
  }
  function lbShow(){
    var p=LB.list[LB.i];LB.im.src=p.src;LB.im.alt=p.title||'';
    LB.cap.textContent=(LB.i+1)+' / '+LB.list.length+(p.title?'　'+p.title:'');
    LB.pv.disabled=LB.i===0;LB.nx.disabled=LB.i===LB.list.length-1;
    [LB.i-1,LB.i+1].forEach(function(j){if(LB.list[j])(new Image()).src=LB.list[j].src;});  // 前後を先に読んでおく
  }
  function lbGo(d){var j=LB.i+d;if(j<0||j>=LB.list.length)return;LB.i=j;lbShow();}
  function lbClose(){if(LB){LB.o.classList.remove('on');document.body.classList.remove('lb-open');}}
  function lbIsOpen(){return LB&&LB.o.classList.contains('on');}

  // 1つの中身: シーンは本文、テーマは色見本と README
  function renderKitItem(k,name){
    view.innerHTML='';
    var x=((K[k])||[]).filter(function(y){return y.name===name;})[0];
    if(!x){view.appendChild(el('p','none','指定された項目が見つかりません。'));return;}
    var nav=el('div','pnav');var back=el('a','back','← '+KIT[k].back+'の一覧');back.href=hashOf('kit:'+k);nav.appendChild(back);view.appendChild(nav);
    view.appendChild(kitHead(x));
    var sh=shareText(x,KIT[k].name,'「'+name+'」');if(sh){var sb=el('div','pprompts');sb.appendChild(promptBtn(sh));view.appendChild(sb);}
    if(k==='content'){
      if((x.facts||[]).length||(x.covers||[]).length)return renderSceneCard(x);
      return renderFiles([x.path]);
    }
    if(k==='rules_msg'||k==='rules_design')return renderRuleFiles(k,x);
    if(x.sample){var sa=el('a','back','スタイル見本を開く ↗');sa.href=href(x.sample.rel);nav.appendChild(sa);}
    var tn=K.author?themeParts(name).length:0;  // このテーマのタグが付いた部品（テーマの部品見本のページと、library で data-themes に名前を書いたもの）
    if(tn){var tp=el('a','back','このテーマの部品（'+tn+'） →');tp.href=hashOf('cat:parts~'+name);nav.appendChild(tp);}
    if(x.model){var mo=el('a','back','見本を開く ↗');mo.href=x.model;mo.target='_blank';nav.appendChild(mo);}
    if((x.previews||[]).length){
      view.appendChild(el('h3','tsec','見本（'+x.previews.length+'ページ）'));
      var gl=el('div','tgallery');
      shots(gl,x.previews);
      view.appendChild(gl);
      if((x.parts||[]).length){  // 部品（library/部品/部品.html）をこのテーマで描いたもの
        view.appendChild(el('h3','tsec',(x.parts_own?'部品（テーマ専用・':'部品（標準部品の適用例・')+x.parts.length+'ページ）'));
        var pg=el('div','tgallery');
        shots(pg,x.parts);
        view.appendChild(pg);
      }
      view.appendChild(el('h3','tsec','色'));
    }
    var sw=el('div','swatches');view.appendChild(sw);
    var base='/_themes/'+encodeURIComponent(name)+'/';
    fetch(base+'tokens.css').then(function(r){return r.ok?r.text():'';}).then(function(css){
      // 同じ変数を後ろで上書きするテーマがあるので、値は最後に書いたもの、説明はコメントのあるものを使う
      var re=/--([\w-]+):\s*(#[0-9A-Fa-f]{3,8})\s*;?[ \t]*(?:\/\*\s*(.*?)\s*\*\/)?/g, m, vals={}, order=[], chart=[];
      while((m=re.exec(css))){
        if(!vals[m[1]]){vals[m[1]]={};order.push(m[1]);}
        vals[m[1]].hex=m[2];if(m[3])vals[m[1]].note=m[3];
      }
      order.forEach(function(k){
        m=[null,k,vals[k].hex,vals[k].note];
        if(!K.author){  // 利用者には変数の名前を出さず、色の役割で見せる。グラフの色は1本にまとめる
          if(/^chart-accent-/.test(m[1])){chart.push(m[2]);return;}
          if(!m[3])return;
        }
        var c=el('div','sw');var chip=el('span','chip');chip.style.background=m[2];c.appendChild(chip);
        var t=el('span','t');
        if(K.author)t.appendChild(el('code','','--'+m[1]));
        if(!K.author&&m[3])t.appendChild(el('b','',m[3].replace(/。.*$/,'').replace(/（[^）]*）$/,'')));
        t.appendChild(el('span','hex',m[2].toUpperCase()));
        if(K.author&&m[3])t.appendChild(el('span','note',m[3].replace(/。.*$/,'')));
        c.appendChild(t);sw.appendChild(c);
      });
      if(chart.length){
        var cc=el('div','sw'), bar=el('span','chip wide'), step=100/chart.length;
        bar.style.background='linear-gradient(90deg,'+chart.map(function(h,i){return h+' '+(i*step)+'% '+((i+1)*step)+'%';}).join(',')+')';
        cc.appendChild(bar);var ct=el('span','t');ct.appendChild(el('b','','グラフの色'));ct.appendChild(el('span','hex',chart.length+'色'));cc.appendChild(ct);sw.appendChild(cc);
      }
      if(!sw.children.length)sw.remove();
    });
    renderFiles([x.readme],[x.path+'README.md']);
  }

  // 基本ルールの組の中身: AI への頼み方と、組のファイル（方法、制約、点検する語）。ファイルは上の切り替えで1つずつ読む。
  // 組に置いていないファイルは、デフォルト（skill/core/）のものを「デフォルトを継承」として出す
  var ruleFile={};
  function renderRuleFiles(k,x){
    var what=k==='rules_msg'?'メッセージングの基本ルール':'デザインの基本ルール';
    var p=el('section','sblock');p.appendChild(el('h3','','AI への頼み方'));
    ['「'+x.name+'」の'+what+'でスライドを作りたい','このスライドの'+what+'を「'+x.name+'」に変えて','「'+x.name+'」の'+what+'をコピーして、自分用に調整して'].forEach(function(t){p.appendChild(promptBtn(t));});
    var w=el('div','scene');w.appendChild(p);view.appendChild(w);
    var fs=x.files||[];if(!fs.length)return;
    var key=k+'/'+x.name, on=fs.filter(function(f){return f.label===ruleFile[key];})[0]||fs.filter(function(f){return !/^README/.test(f.label);})[0]||fs[0];
    var nav=el('nav','chips');nav.setAttribute('aria-label','ファイル');
    fs.forEach(function(f){
      var b=el('button',f===on?'on':'',f.label);b.setAttribute('aria-pressed',f===on?'true':'false');b.title=f.path;
      b.addEventListener('click',function(){ruleFile[key]=f.label;renderKitItem(k,x.name);});nav.appendChild(b);
    });
    view.appendChild(nav);
    renderFiles([on.url],[on.path+(on.inherited?'（デフォルトを継承）':'')]);
  }

  // ---------- 文書（Markdown と TSV を、読める程度に組み立てる）
  function inline(s){
    return esc(s).replace(/`([^`]+)`/g,'<code>$1</code>').replace(/\*\*([^*]+)\*\*/g,'<b>$1</b>')
      .replace(/\[([^\]]+)\]\(([^)]+)\)/g,'$1');
  }
  function md(src){
    var lines=src.replace(/\r/g,'').replace(/<!-- (?:\/?dev|ship:[^]*?) -->/g,'').split('\n'), out=[], i=0, stack=[];
    function closeLists(to){while(stack.length>to){out.push('</'+stack.pop()+'>');}}
    while(i<lines.length){
      var l=lines[i];
      if(/^\s*$/.test(l)){closeLists(0);i++;continue;}
      var h=l.match(/^(#{1,4})\s+(.*)$/);
      if(h){closeLists(0);var lv=Math.min(h[1].length+1,5);out.push('<h'+lv+'>'+inline(h[2])+'</h'+lv+'>');i++;continue;}
      if(/^\s*\|/.test(l)){
        closeLists(0);var rows=[];while(i<lines.length&&/^\s*\|/.test(lines[i])){rows.push(lines[i]);i++;}
        var cells=function(r){return r.trim().replace(/^\||\|$/g,'').split('|').map(function(c){return c.trim();});};
        var html='<table>';rows.forEach(function(r,k){if(k===1&&/^[\s|:-]+$/.test(r))return;var tag=k===0?'th':'td';
          html+='<tr>'+cells(r).map(function(c){return '<'+tag+'>'+inline(c)+'</'+tag+'>';}).join('')+'</tr>';});
        out.push(html+'</table>');continue;
      }
      if(/^>\s?/.test(l)){closeLists(0);var q=[];while(i<lines.length&&/^>\s?/.test(lines[i])){q.push(lines[i].replace(/^>\s?/,''));i++;}
        out.push('<blockquote>'+md(q.join('\n'))+'</blockquote>');continue;}
      if(/^```/.test(l)){closeLists(0);var c=[];i++;while(i<lines.length&&!/^```/.test(lines[i])){c.push(lines[i]);i++;}i++;
        out.push('<pre>'+esc(c.join('\n'))+'</pre>');continue;}
      var li=l.match(/^(\s*)([-*]|\d+\.)\s+(.*)$/);
      if(li){
        var depth=Math.floor(li[1].length/2)+1, tag=/\d/.test(li[2])?'ol':'ul';
        if(stack.length<depth){while(stack.length<depth){out.push('<'+tag+'>');stack.push(tag);}}else closeLists(depth);
        out.push('<li>'+inline(li[3])+'</li>');i++;continue;
      }
      closeLists(0);var para=[l];i++;
      while(i<lines.length&&lines[i].trim()&&!/^(#|\s*\||>|```|\s*([-*]|\d+\.)\s)/.test(lines[i])){para.push(lines[i]);i++;}
      out.push('<p>'+inline(para.join(''))+'</p>');
    }
    closeLists(0);return out.join('\n');
  }
  function tsv(src,path){
    var rows=src.replace(/\r/g,'').split('\n'), notes=[], body=[];
    rows.forEach(function(r){if(!r.trim())return;if(r.charAt(0)==='#')notes.push(r.replace(/^#\s?/,''));else body.push(r.split('\t'));});
    var fn=path.split('/').pop();try{fn=decodeURIComponent(fn);}catch(e){}
    var h='<h2>'+esc(fn.replace(/\.tsv$/,''))+'</h2>'+notes.map(function(n){return '<p class="note">'+inline(n)+'</p>';}).join('');
    h+='<table><tr><th>パターン</th><th>理由</th><th>言い換えの例</th></tr>'+body.map(function(c){
      return '<tr>'+[0,1,2].map(function(k){return '<td>'+(k===0?'<code>'+esc(c[k]||'')+'</code>':inline(c[k]||''))+'</td>';}).join('')+'</tr>';}).join('')+'</table>';
    return h;
  }
  // 画面の上のタブ（下線の形）。tabs は [行き先の #, 名前, 件数か null]、on は選んでいる行き先
  function pageTabs(tabs,on,label){
    var nav=el('nav','chips tabs');nav.setAttribute('aria-label',label);
    tabs.forEach(function(x){
      var a=el('a','chip'+(x[0]===on?' on':''),x[1]);a.href=hashOf(x[0]);if(x[2]!=null)a.appendChild(el('span','',String(x[2])));
      if(x[0]===on)a.setAttribute('aria-current','page');nav.appendChild(a);
    });
    view.appendChild(nav);
  }
  // デザインの基本ルールは、ルールの組と部品（図の組み方の見本）を、上のタブで行き来する
  function ruleTabs(on){
    var kd=(K.decks||{}).kata;if(!kd)return;
    pageTabs([['kit:rules_design','基本ルール',(K.rules_design||[]).filter(function(x){return !x.draft&&!isOther(x);}).length],['cat:kata','部品',(kd.pages||[]).length]],on,'デザインの基本ルール');
  }
  // スキル本体: SKILL.md、ステップ、文書を上のタブで切り替え、ステップと文書はファイルを1つずつ選んで読む
  function skillTabs(on){
    var d=K.docs||{};
    pageTabs([['doc:skill','SKILL.md',null],['doc:steps','ステップ',(d.steps||[]).length],['doc:guides','文書',(d.guides||[]).length]],on,'スキル本体');
  }
  function renderDoc(key){
    view.innerHTML='';
    var kp=key.split('~'), fs=(K.docs||{})[kp[0]]||[];
    if(kp[0]==='skill'||kp[0]==='steps'||kp[0]==='guides')skillTabs('doc:'+kp[0]);
    if(kp[0]==='steps'||kp[0]==='guides'){  // 文書を1つずつ切り替えて読む
      var on=fs.indexOf(kp[1])>=0?kp[1]:fs[0], nav=el('nav','chips');
      fs.forEach(function(f){var a=el('a','chip'+(f===on?' on':''),/README\.md$/.test(f)?f.split('/').slice(-2,-1)[0]+' の README':f.split('/').pop().replace(/\.md$/,''));a.href=hashOf('doc:'+kp[0]+'~'+f);nav.appendChild(a);});
      view.appendChild(nav);fs=on?[on]:[];
    }
    renderFiles(fs);
  }
  function renderFiles(files,labels){  // files はスキルの中のパス（/_doc/ で読む）か、/ で始まる URL。labels は画面に出す置き場所
    var box=el('div','doc');view.appendChild(box);
    files.forEach(function(path,k){
      var sec=el('section','docsec');var src=el('div','src',(labels&&labels[k])||path);sec.appendChild(src);box.appendChild(sec);
      fetch(path.charAt(0)==='/'?path:'/_doc/'+path.split('/').map(encodeURIComponent).join('/')).then(function(r){return r.ok?r.text():'ファイルを読み込めませんでした。画面を再読み込みしてください。';}).then(function(text){
        var fm=path==='SKILL.md'&&text.match(/^---\n([\s\S]*?)\n---\n/);  // スキル本体は、Claude が呼ぶかを決める name と description も見せる
        text=(fm?'```\n'+fm[1]+'\n```\n\n':'')+text.replace(/^---\n[\s\S]*?\n---\n/,'').replace(/^## 変更履歴\s*\n[\s\S]*?(?=^## |(?![\s\S]))/m,'');  // 冒頭の欄と変更履歴は、上の1行とたたんだ履歴で出す
        var div=el('div','md');div.innerHTML=/\.tsv$/.test(path)?tsv(text,path):md(text);sec.appendChild(div);
        if(fm&&div.querySelector('pre'))div.querySelector('pre').style.whiteSpace='pre-wrap';  // 長い description を折り返す
        if(st.q)[].forEach.call(div.querySelectorAll('p,li,tr,h2,h3,h4'),function(n){if(n.textContent.toLowerCase().indexOf(st.q)<0&&!/^H/.test(n.tagName))n.style.display='none';});
      });
    });
  }

  // ---------- 部品とページの手本: ページを1枚ずつ縮小図で並べ、分類で絞る。クリックでそのページを開く
  var CAT={
    kpage:['ストック','よく使うページの見本です。用途で絞り込み、「このストックで」と AI に頼むと同じ形で作れます。',
           'ストックはまだありません。'],
    kata:['部品','図の組み方の見本（並列、順序、枝分かれ、集約と分岐、循環、囲みと区切り、グラフ）です。主に AI が読み、スライドの作り（見出しを塗りにするか下線にするか、など）を決めるときに使います。',
          '部品はまだない'],
    kadv:['技法','込み入った図の例。架空の題材で描いたもの。参考として置いてあり、Claude はふだん読まない。使いたい形があれば、「技法のこの形で」と指して頼む。カードの「使うとき」に、どんな情報をどう整理する形かを書いてある',
          '技法はまだない'],
    parts:['旧部品','退避した部品の見本。新しいスライドでは使わない（部品とストックに作り直した）。前に作ったスライドの見た目のために残している',
           '部品はまだない'],
    pages:['旧手本','旧部品で描いたページの手本。新しいスライドの手本にはしない（部品とストックに作り直した）。前に作ったスライドのために残している',
           'まだない。良いページができたら、Claude に「手本に入れて」と頼む']
  };
  var chap='', form='';
  // 部品のテーマのタグ: themes が空なら「全テーマ」（どのテーマでも使える）。同じ役割（data-form）の部品を「型」と呼ぶ
  var COMMON='全テーマ';
  function keyOf(p){return p.key||p.id;}  // 一覧の画面での名前（テーマの部品は「<テーマ>:<id>」）
  function srcOf(d,p){return p.src||href(d.rel);}  // 開くスライドの URL（テーマの部品は、そのテーマの部品見本）
  function tagsOf(p){return p.themes&&p.themes.length?p.themes:[COMMON];}
  function themeParts(name){return ((((K.decks||{}).parts||{}).pages)||[]).filter(function(p){return (p.themes||[]).indexOf(name)>=0;});}
  function tagEls(p){return tagsOf(p).map(function(t){return el('span','ttag'+(t===COMMON?'':' th'),t);});}
  function formsOf(p){return (p.form||'').split('、').map(function(s){return s.trim();}).filter(Boolean);}  // 手本ページの図の形（data-form）
  function renderCat(k,only){
    view.innerHTML='';var d=(K.decks||{})[k], ps=(d&&d.pages)||[];
    function hit(p){return !st.q||(p.title+' '+p.aim+' '+p.cls+' '+p.chapter+' '+(p.form||'')+' '+(p.who||'')+(k==='parts'?' '+tagsOf(p).join(' '):'')).toLowerCase().indexOf(st.q)>=0;}
    if(k==='kata')ruleTabs('cat:kata');
    if(k==='kpage'){  // ストックは、持ち主の段で絞る（用途は下の絞り込み）
      tierChips('cat:kpage',ps,only);
      var miss=missingNote(only,'cat:kpage');
      if(miss&&only)return;
      if(only)ps=ps.filter(function(p){return inTier(p,only);});
      ps=teamTabs(ps,only,function(){renderCat(k,only);},hit);
      if(only==='チーム'&&!ps.length){view.appendChild(el('p','none',teamEmpty()));return;}
    }
    else if(only&&k!=='parts')ps=ps.filter(function(p){return (p.chapter||'未分類')===only;});
    if(!ps.length){view.appendChild(el('p','none',k==='kpage'&&only&&only!=='デフォルト'?'まだありません。スライドのページを AI に「ストックに入れて」と頼むと追加できます。':CAT[k][2]));return;}
    // 部品は、テーマのタグで絞れる（すべて／全テーマ／テーマの名前。テーマの部品が1つもなければ、この行は出さない）。絞り込みは URL に残す（#cat:parts~<テーマ>）
    if(k==='parts'){
      var ts=[];ps.forEach(function(p){(p.themes||[]).forEach(function(t){if(ts.indexOf(t)<0)ts.push(t);});});
      if(only&&only!==COMMON&&ts.indexOf(only)<0)only='';
      if(ts.length){
        var all=ps, tnav=el('nav','chips');
        [''].concat([COMMON],ts).forEach(function(t){
          var a=el('a','chip'+(t===(only||'')?' on':''),t||'テーマ：すべて');a.href=hashOf(t?'cat:parts~'+t:'cat:parts');
          a.appendChild(el('span','',String(all.filter(function(p){return !t||tagsOf(p).indexOf(t)>=0;}).length)));tnav.appendChild(a);
        });
        view.appendChild(tnav);
      }
      if(only)ps=ps.filter(function(p){return tagsOf(p).indexOf(only)>=0;});
    }
    var cs=[];ps.forEach(function(p){if(p.chapter&&cs.indexOf(p.chapter)<0)cs.push(p.chapter);});
    if(chap&&cs.indexOf(chap)<0)chap='';
    if(cs.length>1&&k!=='pages'){
      var nav=el('nav','chips');
      [''].concat(cs).forEach(function(c){
        var b=el('button',c===chap?'on':'',c||'すべて');
        var n=ps.filter(function(p){return !c||p.chapter===c;}).length;b.appendChild(el('span','',String(n)));
        b.addEventListener('click',function(){chap=c;renderCat(k,only);});nav.appendChild(b);
      });
      view.appendChild(nav);
    }
    // 旧手本は、図の形の記号でも絞れる
    var fs=[];if(k==='pages')ps.forEach(function(p){formsOf(p).forEach(function(x){if(fs.indexOf(x)<0)fs.push(x);});});
    fs.sort();if(form&&fs.indexOf(form)<0)form='';
    if(fs.length>1){
      var fnav=el('nav','chips');
      [''].concat(fs).forEach(function(c){
        var b=el('button',c===form?'on':'',c||'図の形：すべて');
        var n=ps.filter(function(p){return !c||formsOf(p).indexOf(c)>=0;}).length;b.appendChild(el('span','',String(n)));
        b.addEventListener('click',function(){form=c;renderCat(k,only);});fnav.appendChild(b);
      });
      view.appendChild(fnav);
    }
    var box=el('div','pages');
    paged(ps.filter(function(p){return (!chap||p.chapter===chap)&&(k!=='pages'||!form||formsOf(p).indexOf(form)>=0)&&hit(p);}),box,function(p){
      var a=el('a','pcard');a.href=hashOf('cat:'+k+'/'+keyOf(p));a.title=keyOf(p);
      var th=el('span','thumb');shot(th,srcOf(d,p),'&only='+encodeURIComponent(p.id),frame.bind(null,srcOf(d,p)+'?print&only='+encodeURIComponent(p.id)));
      a.appendChild(th);
      if(k==='kpage')th.appendChild(useBtn(d,p,'use sm'));  // 一覧からも、開かずに頼む文をコピーできる
      var ov=[];var tg=k==='kpage'?whoTag(p,only):null;if(!tg&&tierText(p,''))ov.push(tierText(p,''));if(p.chapter&&(!only||k==='parts'||k==='kpage'))ov.push(p.chapter);if(p.form)ov.push(p.form);
      if(k==='parts'){var ovr=el('span','ovr');tagEls(p).forEach(function(t){ovr.appendChild(t);});ovr.appendChild(el('span','ov',ov.join(' ・ ')));a.appendChild(ovr);}  // テーマのタグ（全テーマか、テーマの名前）
      else if(ov.length||tg){var ol=el('span','ov'+(tg?' tagged':''),ov.join(' ・ '));if(tg)ol.insertBefore(tg,ol.firstChild);a.appendChild(ol);}
      a.appendChild(el('b','',p.title||p.aim));
      if(p.title&&p.aim)a.appendChild(el('span','purpose',p.aim));
      return a;  // 使うクラスはカードに出さず、1ページの画面だけに出す（一覧では読む人に要らない）
    });
    if(!box.children.length){view.appendChild(el('p','none',only==='チーム'?teamEmpty():'該当するページがありません。'));return;}
    view.appendChild(box);fit();
  }

  // 1ページの詳しい表示: 大きな縮小図、分類・ねらい・使うクラス・メモ、写す HTML（コピー）、前後への移動
  function renderCatPage(k,id){
    view.innerHTML='';var d=(K.decks||{})[k], ps=(d&&d.pages)||[], i=-1;
    ps.forEach(function(p,n){if(keyOf(p)===id)i=n;});
    if(i<0){view.appendChild(el('p','none','ページが見つかりません。'));return;}
    var p0=ps[i], p=p0, w=el('div','pdetail'), allp=ps;
    var nav=el('div','pnav');
    var back=el('a','back','← '+CAT[k][0]+'の一覧');back.href=hashOf('cat:'+k);nav.appendChild(back);
    if(k==='kpage'&&p0.tier){ps=ps.filter(function(x){return inTier(x,p0.tier)&&(p0.tier!=='チーム'||x.who===p0.who);});i=ps.indexOf(p0);back.textContent='← ストック（'+p0.tier+'）';back.href=hashOf('cat:kpage~'+p0.tier);}
    if(k==='pages'){ps=ps.filter(function(x){return (x.chapter||'未分類')===(p0.chapter||'未分類');});i=ps.indexOf(p0);back.textContent='← '+(p0.chapter||'未分類');back.href=hashOf('cat:pages~'+(p0.chapter||'未分類'));}
    var sp=el('span','sp');nav.appendChild(sp);
    var prev=el('a','pn','← 前');var next=el('a','pn','次 →');prev.title='前のページ（← キー）';next.title='次のページ（→ キー）';
    if(i>0)prev.href=hashOf('cat:'+k+'/'+keyOf(ps[i-1]));else prev.classList.add('off');
    if(i<ps.length-1)next.href=hashOf('cat:'+k+'/'+keyOf(ps[i+1]));else next.classList.add('off');
    nav.appendChild(prev);nav.appendChild(el('span','pos',(i+1)+' / '+ps.length));nav.appendChild(next);
    w.appendChild(nav);
    var th=el('div','thumb big');var f=el('iframe');f.src=srcOf(d,p)+'?print&only='+encodeURIComponent(p.id);f.tabIndex=-1;th.appendChild(f);w.appendChild(th);
    if(k==='kpage'){var ub=el('div','puse');ub.appendChild(useBtn(d,p,'use'));ub.appendChild(el('span','hint','クリックすると依頼文をコピーします。AI のチャットに貼り付けて送信してください。'));w.appendChild(ub);}
    var info=el('div','pinfo');
    function rowOf(label,node){var r=el('div','pr');r.appendChild(el('span','pl',label));r.appendChild(node);info.appendChild(r);}
    rowOf('ねらい',el('span','',p.aim||'—'));
    if(p.form)rowOf('図の形',el('span','',p.form));
    if((p.tips||[]).length){var tu=el('ul','ptips');p.tips.forEach(function(x){tu.appendChild(el('li','',x));});rowOf('使うとき',tu);}
    if(k==='kpage'&&!K.author){
      var pw=el('div','pprompts');
      pw.appendChild(promptBtn('このストックの、変えてよい所と外してよいものを教えて'));
      rowOf('頼み方',pw);
    }
    if(k==='kpage'){
      if(p.tier&&p.tier!=='デフォルト')rowOf('持ち主',el('span','',tierText(p,'')));
      var sht=shareText(p,'ストック','「'+(p.title||p.id)+'」（'+(p.file||'')+' の '+p.id+'）');
      if(sht){var sw=el('div','pprompts');sw.appendChild(promptBtn(sht));rowOf('共有',sw);}
    }
    if(p.shared)rowOf('保存場所',el('span','',p.file+'（'+(p.tier||'パーソナル')+'）'));
    if(k==='parts'){
      // テーマ: 全テーマ（どのテーマでも使える）か、使えるテーマの名前（押すとそのテーマの画面）
      var tr=el('span','ptheme');
      if(!(p.themes||[]).length){tr.appendChild(el('span','ttag',COMMON));tr.appendChild(el('span','tnote','どのテーマのスライドでも使える'));}
      else{
        p.themes.forEach(function(t){var ta=el('a','ttag th',t);ta.href=hashOf('kit:themes/'+t);ta.title='テーマ「'+t+'」を開く';tr.appendChild(ta);});
        tr.appendChild(el('span','tnote',p.own?'スライドのテーマが「'+p.own+'」のときに使える'
          :'スライドのテーマが'+p.themes.map(function(t){return '「'+t+'」';}).join('か')+'のときに使う'));
      }
      rowOf('テーマ',tr);
      // 同じ役割の型: 図の形（data-form）が1つでも同じ、ほかの部品
      var fs0=formsOf(p), sib=fs0.length?allp.filter(function(x){return x!==p&&formsOf(x).some(function(c){return fs0.indexOf(c)>=0;});}):[];
      if(sib.length){
        var sr=el('span','psib');
        sib.forEach(function(x){var sa=el('a','');sa.href=hashOf('cat:parts/'+keyOf(x));sa.appendChild(el('span','',x.title||x.aim));tagEls(x).forEach(function(t){sa.appendChild(t);});sr.appendChild(sa);});
        rowOf('同じ役割の型',sr);
      }
    }
    if(p.cls){var c=el('code','',p.cls);rowOf('使うクラス',c);}
    if(p.memo){var m=el('div','pmemo');m.innerHTML=p.memo;
      [].forEach.call(m.querySelectorAll('li'),function(li){var b=li.querySelector('b');if(b&&b.textContent.trim()==='クラス'&&!li.parentNode.closest('li'))li.remove();});  // 上の「使うクラス」と重ねない
      if(m.textContent.trim())rowOf('メモ',m);}
    var open=el('a','',(p.file||d.rel.split('/').pop())+' の '+p.id);open.href=srcOf(d,p)+'#'+encodeURIComponent(p.id);rowOf('スライドで開く',open);
    w.appendChild(info);
    var code=el('div','pcode');var hd=el('div','ch');hd.appendChild(el('span','','HTML'));
    var cp=el('button','copy','コピー');cp.addEventListener('click',function(){
      (navigator.clipboard?navigator.clipboard.writeText(p.html):Promise.reject()).then(function(){cp.textContent='コピーしました';setTimeout(function(){cp.textContent='コピー';},1500);},
        function(){var ta=el('textarea');ta.value=p.html;document.body.appendChild(ta);ta.select();document.execCommand('copy');ta.remove();cp.textContent='コピーしました';});
    });
    hd.appendChild(cp);code.appendChild(hd);code.appendChild(el('pre','',p.html));w.appendChild(code);
    view.appendChild(w);fit();
  }

  // ---------- アイコン: アイコン集（同梱の Fluent、各段の アイコン/ と icons/、~/icons/ のフォルダ）ごとに並べ、名前と日本語の呼び名で探す。押すと HTML をコピーする。
  // チームとパーソナルのアイコンには段の札を付け、先に並べる
  var ICN={names:{},style:get('icstyle','filled'),limit:300};
  var IC_SUB='クリックするとアイコンをコピーできます。';
  function renderIcons(lib,tier){
    view.innerHTML='';
    tierChips('icons',[],tier,function(t){return (K.icons||[]).filter(function(x){return t?(x.family_tiers||[]).indexOf(t)>=0:!x.others;}).length;});
    if(missingNote(tier,'icons')&&tier)return;
    var base='icons'+(tier?'~'+tier:''), libs=(K.icons||[]).filter(function(x){return tier?(x.family_tiers||[]).indexOf(tier)>=0:!x.others;});
    if(tier==='チーム')libs=teamTabs(libs.map(function(x){var ws=x.whos||[], me=(K.library||{}).id;return Object.assign({},x,{tier:ws.indexOf('全社')<0&&ws.indexOf(me)>=0?'パーソナル':'チーム',who:ws.indexOf('全社')>=0?'全社':ws.indexOf(me)>=0?me:ws[0]||''});}),tier,function(){renderIcons('',tier);});
    var L=libs.filter(function(x){return x.id===lib;})[0]||libs[0];
    if(!L){view.appendChild(el('p','none',tier==='チーム'?teamEmpty():tier?'まだありません。SVG ファイルを渡して、AI に「'+tier+'のアイコンに入れて」と頼むと、ここに追加されます。':'アイコンが見つかりません。AI に確認を頼んでください。'));return;}
    var nav=el('nav','chips');
    libs.forEach(function(x){
      var b=el('a','chip'+(x.id===L.id?' on':''),x.name);b.href=hashOf(base+'/'+x.id);b.appendChild(el('span','',String(tier?((x.by_tier||{})[tier]||0):x.n)));
      if(!tier)(x.family_tiers||[]).forEach(function(t){if(t!=='デフォルト')b.appendChild(el('em','tag',t));});nav.appendChild(b);
    });
    view.appendChild(nav);
    var info=el('div','icinfo');
    if(L.license)info.appendChild(el('span','',L.license));
    if(L.url){var u=el('a','',L.url);u.href=L.url;u.target='_blank';u.rel='noopener';info.appendChild(u);}
    if(L.id==='fluent'){
      var tg=el('span','ictg');
      [['filled','塗り'],['regular','線画']].forEach(function(o){
        var b=el('button',o[0]===ICN.style?'on':'',o[1]);
        b.addEventListener('click',function(){ICN.style=o[0];set('icstyle',o[0]);renderIcons(L.id,tier);});tg.appendChild(b);
      });
      info.appendChild(tg);
    }
    view.appendChild(info);
    var box=el('div','icgrid');view.appendChild(box);
    function draw(names){
      var al=H.iconAlias||{}, rev={};
      if(L.id==='fluent')Object.keys(al).forEach(function(j){(rev[al[j]]=rev[al[j]]||[]).push(j);});
      var arr=names.filter(function(x){
        if(tier&&(x[2]||'デフォルト')!==tier&&!(tier==='チーム'&&x[4]))return false;
        if(L.id==='fluent'&&x[1].indexOf(ICN.style[0])<0)return false;
        return !st.q||(x[0]+' '+(rev[x[0]]||[]).join(' ')).toLowerCase().indexOf(st.q)>=0;
      });
      if(!st.q)arr.sort(function(a,b){return (b[2]?1:0)-(a[2]?1:0)||(rev[b[0]]?1:0)-(rev[a[0]]?1:0);});  // 段の札があるもの、日本語の呼び名があるものを先に
      box.innerHTML='';
      if(!arr.length){box.appendChild(el('p','none',names.length?'該当するアイコンがありません。':
        'まだありません。AI に「'+L.name+' から〇〇のアイコンを取って」と頼むと、ここに追加されます。'));return;}
      arr.slice(0,ICN.limit).forEach(function(x){
        var n=x[0], code=L.id==='fluent'?'<svg class="ic" data-icon="'+n+'"'+(ICN.style==='regular'?' data-icon-style="regular"':'')+'></svg>'
                                        :'<svg class="ic" data-icon="'+L.id+':'+n+'"></svg>';
        var c=el('button','iccard');c.title=code+'（クリックしてコピー）';
        var im=el('img');im.loading='lazy';im.alt='';
        im.src=L.id==='fluent'?'/_icons/fluent/'+encodeURIComponent(n)+'.svg?style='+ICN.style:'/_icons/'+encodeURIComponent(L.id)+'/'+encodeURIComponent(n)+'.svg';
        c.appendChild(el('span','icimg')).appendChild(im);
        c.appendChild(el('span','icn',n));
        var it=tierTag({tier:x[2],state:x[3],who:x[4]},tier);if(it)c.appendChild(it);
        if(rev[n])c.appendChild(el('span','ica',rev[n].join('、')));
        c.addEventListener('click',function(){copyText(code,c);});
        box.appendChild(c);
      });
      if(arr.length>ICN.limit){var more=el('button','icmore','さらに表示（残り '+(arr.length-ICN.limit)+'）');
        more.addEventListener('click',function(){ICN.limit+=300;draw(names);});box.appendChild(more);}
    }
    if(ICN.names[L.id])draw(ICN.names[L.id]);
    else{box.appendChild(el('p','none','読み込み中…'));
      fetch('/api/icons?lib='+encodeURIComponent(L.id)).then(function(r){return r.json();}).then(function(j){ICN.names[L.id]=j.names||[];if(cur.indexOf('icons')===0)draw(ICN.names[L.id]);});}
  }
  // ストックの「このページを使う」: Claude に頼む文をコピーする。ファイルとページの id も添えて、どのストックか取り違えないようにする
  function useText(d,p){return '「'+(p.title||p.id)+'」のストックを使ってページを作って（'+(p.file||d.rel.split('/').pop())+' の '+p.id+'）';}
  function useBtn(d,p,cls){
    var b=el('button',cls),lb=el('span','','このページを使う');b.type='button';b.title='依頼文をコピーします';b.appendChild(lb);
    b.addEventListener('click',function(e){
      e.preventDefault();e.stopPropagation();  // 一覧のカードはリンクなので、ページを開かずにコピーだけする
      copyText(useText(d,p),b);lb.textContent='コピーしました';clearTimeout(b._t);b._t=setTimeout(function(){lb.textContent='このページを使う';},1200);
    });
    return b;
  }
  function copyText(t,btn){
    function done(){btn.classList.add('copied');setTimeout(function(){btn.classList.remove('copied');},1200);}
    (navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(done,function(){var ta=el('textarea');ta.value=t;document.body.appendChild(ta);ta.select();document.execCommand('copy');ta.remove();done();});
  }

  // ---------- 組み立て
  var cur='all';
  function renderView(){
    if(isIcons(cur)){var im=cur.match(/^icons(?:~([^\/]+))?(?:\/(.+))?$/);ICN.limit=300;return renderIcons(im[2]||'',im[1]);}
    if(cur.indexOf('kit:')===0){var kp=cur.slice(4).split('/'), kk0=kp[0].split('~');return kp[1]?renderKitItem(kk0[0],kp.slice(1).join('/')):renderKit(kk0[0],kk0[1]);}
    if(cur.indexOf('doc:')===0)return renderDoc(cur.slice(4));
    if(cur==='examples'){showProject=false;return renderDecks(K.examples||[]);}
    if(cur.indexOf('cat:')===0){var cp=cur.slice(4).split('/'), kk=cp[0].split('~');
      return cp[1]?renderCatPage(kk[0],cp.slice(1).join('/')):renderCat(kk[0],kk[1]);}
    var arr=D;
    if(cur.indexOf('p:')===0){var p=cur.slice(2);arr=D.filter(function(d){return d.project===p;});}
    renderDecks(arr);
  }
  // スクロールの位置を画面（# の行き先）ごとに覚える。別の画面に移ったら、覚えた位置か一番上から見せる。
  // 一覧を下までスクロールしてから部品を開くと、一覧の位置のまま詳しい画面が描かれ、下のほうから始まっていた（2026-11-15）
  var ys={}, shown=null;
  function render(){
    if(H.welcome&&!location.hash){  // 初めて開いたときは、使い方のスライドを見せる
      var seenG=false;try{seenG=sessionStorage.getItem('slides.welcomed')==='1';}catch(e){}
      if(!seenG&&(K.decks||{}).help){location.replace(K.decks.help.url+'#1');return;}
    }
    if(shown!==null)ys[shown]=window.scrollY;
    cur=route();
    if(cur==='help'){  // スライドの画面の「使い方を見る」から来たとき。使い方のスライドがあれば開く
      var hd=(K.decks||{}).help;if(hd){location.replace((hd.url||href(hd.rel))+'#1');return;}
      history.replaceState(null,'','#doc:start');cur='doc:start';
    }
    // 前の画面の場所（各種プロンプト、開発用のメニュー）は、いまの場所に読み替える
    var OLD={'doc:dev-skill':'doc:skill','doc:dev-steps':'doc:steps','doc:dev-guides':'doc:guides','doc:rules-content':'kit:rules_msg','doc:rules-design':'kit:rules_design'};
    var om=cur.match(/^(doc:[a-z-]+)(.*)$/);
    if(om&&OLD[om[1]]){cur=OLD[om[1]]+(/^doc:/.test(OLD[om[1]])?om[2]:'');history.replaceState(null,'',hashOf(cur));}
    if(!K.author&&/^cat:(kadv|parts|pages)/.test(cur)){history.replaceState(null,'','#all');cur='all';}  // 配らない見本（作者の手元だけ）
    buildMenu(cur);
    document.getElementById('stale').innerHTML=H.stale?'<p class="stale">サーバーが古い状態のため、最新の表示にならないことがあります。AI に「サーバーを再起動して」と頼んでください。</p>':'';
    if(isIcons(cur))buildBar('アイコン',IC_SUB,false);
    else if(cur.indexOf('kit:')===0){var kq=cur.slice(4).split('/'), kq0=kq[0].split('~')[0], m=KIT[kq0]||KIT.content;
      if(kq[1]){var ki=((K[kq0])||[]).filter(function(y){return y.name===kq[1];})[0];buildBar(kq[1],ki?(ki.desc||m.title):m.title,false);}
      else buildBar(m.title,m.desc,false,true);}
    else if(cur==='examples')buildBar('作例','あらかじめ用意された見本スライドです。シーンを選ぶときの参考にできます。',true);
    else if(cur.indexOf('doc:')===0){var dm=DOC[cur.slice(4).split('~')[0]]||DOC.skill;buildBar(dm[0],dm[1],false);}
    else if(cur.indexOf('cat:')===0){
      var cq=cur.slice(4).split('/'), ck=cq[0].split('~'), cm=CAT[ck[0]]||CAT.parts;
      if(cq[1]){var cid=cq.slice(1).join('/'), pd=((K.decks||{})[ck[0]]||{}).pages||[], pg=pd.filter(function(x){return keyOf(x)===cid;})[0];
        buildBar(pg?(pg.title||pg.aim):cm[0],pg&&pg.chapter?cm[0]+' ・ '+pg.chapter:cm[0],false);}
      else if(ck[1]&&ck[0]==='kpage')buildBar('ストック（'+ck[1]+'）',cm[1],false);
      else if(ck[0]==='kata')buildBar(KIT.rules_design.title,'部品: '+cm[1],false);  // デザインの基本ルールの中の「部品」のタブ
      else if(ck[1]&&ck[0]!=='parts')buildBar(ck[1],cm[0]+'のうち、「'+ck[1]+'」に分類されたページです。',false);
      else buildBar(cm[0],cm[1],false);
    }
    else if(cur.indexOf('p:')===0){var p=cur.slice(2),n=D.filter(function(d){return d.project===p;}).length;showProject=false;buildBar(p,n+' 件',true);}
    else{showProject=true;buildBar('スライド',D.length+' 件',true);}
    renderView();
    if(cur!==shown){window.scrollTo(0,ys[cur]||0);shown=cur;}
  }
  function fit(){[].forEach.call(document.querySelectorAll('.thumb iframe'),function(f){f.style.transform='scale('+(f.parentNode.clientWidth/(+f.getAttribute('data-w')||1280))+')';});}

  document.querySelector('.scrim').addEventListener('click',function(){document.body.classList.remove('menu-open');});
  document.addEventListener('keydown',function(e){
    var t=e.target, typing=t&&(t.isContentEditable||/INPUT|TEXTAREA|SELECT/.test(t.tagName));
    if(lbIsOpen()){
      if(e.key==='Escape')lbClose();else if(e.key==='ArrowLeft')lbGo(-1);else if(e.key==='ArrowRight')lbGo(1);else return;
      e.preventDefault();return;
    }
    if(e.key==='/'&&document.activeElement!==q){e.preventDefault();q.focus();}
    else if(e.key==='Escape')document.body.classList.remove('menu-open');
    // 部品やページの手本の1ページの画面では、左右の矢印キーで前後のページに移る（スライドの1枚表示と同じ。2026-11-15）
    else if((e.key==='ArrowLeft'||e.key==='ArrowRight')&&!typing&&!e.metaKey&&!e.ctrlKey&&!e.altKey&&!e.shiftKey){
      var pn=document.querySelectorAll('.pdetail .pnav a.pn');
      var a=pn[e.key==='ArrowLeft'?0:1];
      if(a&&!a.classList.contains('off')&&a.getAttribute('href')){e.preventDefault();location.hash=a.getAttribute('href').replace(/^[^#]*/,'');}
    }
  });
  window.addEventListener('hashchange',function(){lbClose();render();});
  window.addEventListener('resize',fit);
  render();
  // 画面が開いていることをサーバーに伝える。閉じたら取り消す（open_viewer.py がタブを増やさないように）
  var TAB=Math.random().toString(36).slice(2);
  (function ping(){fetch('/api/mtime?tab='+TAB+'&path=/').catch(function(){}).then(function(){setTimeout(ping,5000);});})();
  window.addEventListener('pagehide',function(){try{navigator.sendBeacon('/api/bye?tab='+TAB);}catch(e){}});
})();
