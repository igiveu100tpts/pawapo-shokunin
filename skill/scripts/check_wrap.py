"""スライドを実際にブラウザで描いて、文字の崩れを探す（2026-11-15）。

    python3 check_wrap.py <スライド.html> [...]      # 見つかれば一覧を出し、終了コード 1

- 英数字の並び（01、AI、100% など）の途中の改行
- 短いラベル（空白のない6字以内）の折り返し
- 隠れる設定の箱からの、文字のはみ出し
check_deck.py はファイルを読むだけなので、書体やテーマで変わる折り返しはこちらで見る。テーマや書体を変えたとき、
部品の幅を変えたときに、部品見本と作例にかける。ねらい、メモ、ナレーションは見ない。
"""
import html as H
import json
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlparse
sys.path.insert(0, str(Path(__file__).resolve().parent))
from serve import deck_size, make_handler, root_for  # noqa
from export_pdf import browser  # noqa

JS = r"""
<script>
(function(){
function run(){
  var out=[];
  document.querySelectorAll('section.slide').forEach(function(sec){
    var tw=document.createTreeWalker(sec,NodeFilter.SHOW_TEXT,null);
    var n;
    while((n=tw.nextNode())){
      var el=n.parentElement; if(!el||el.closest('aside,.aim,.memo,.narr,.role,.draft,.ghost,script,style'))continue;
      var cs=getComputedStyle(el); if(cs.display==='none'||cs.visibility==='hidden')continue;
      var t=n.textContent; var fs=parseFloat(cs.fontSize)||16;
      function lines(a,b){var r=document.createRange();r.setStart(n,a);r.setEnd(n,b);
        var tops=[];[].forEach.call(r.getClientRects(),function(x){if(x.width<1)return;if(!tops.some(function(y){return Math.abs(y-x.top)<fs*0.5}))tops.push(x.top)});return tops.length;}
      // 英数字の並びの途中の改行
      var re=/[A-Za-z0-9０-９%％.,:]{2,}/g,m;
      while((m=re.exec(t))){ if(lines(m.index,m.index+m[0].length)>1) out.push([sec.id,'英数字の途中で改行',m[0],el.className||el.tagName]); }
      // 短いラベル（空白なし、6字以内）が折り返す
      var s=t.trim(); if(s && s.length<=6 && !/\s/.test(s)){ var i=t.indexOf(s); if(lines(i,i+s.length)>1) out.push([sec.id,'短いラベルが折り返す',s,el.className||el.tagName]); }
    }
    sec.querySelectorAll('*').forEach(function(el){
      if(el.closest('aside,.aim,.memo,.narr,.role,.draft,.ghost'))return;
      var cs=getComputedStyle(el); if(cs.display==='none')return;
      if((cs.overflow==='hidden'||cs.overflowX==='hidden') && el.scrollWidth>el.clientWidth+2 && el.textContent.trim())
        out.push([sec.id,'はみ出し（隠れている）',el.textContent.trim().slice(0,20),el.className||el.tagName]);
    });
  });
  var pre=document.createElement('pre');pre.id='__wrap';pre.textContent=JSON.stringify(out);document.body.appendChild(pre);
}
(document.fonts?document.fonts.ready:Promise.resolve()).then(function(){setTimeout(run,1500)});
})();
</script>
"""

def check(deck):
    deck = Path(deck).resolve(); root = root_for(deck); rel = deck.relative_to(root).as_posix()
    base = make_handler(root)
    class Handler(base):
        def send(self, code, body, ctype):
            if urlparse(self.path).path == "/deck/" + quote(rel) and ctype.startswith("text/html"):
                text = body.decode("utf-8") if isinstance(body, bytes) else body
                body = text.replace("</body>", JS + "</body>", 1)
            return super().send(code, body, ctype)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/deck/{quote(rel)}?print&material"
    tmp = tempfile.mkdtemp()
    try:
        r = subprocess.run([browser(), "--headless=new", "--use-mock-keychain", "--password-store=basic", "--disable-gpu", f"--user-data-dir={tmp}", "--window-size={},{}".format(*deck_size(deck)),
                            "--virtual-time-budget=15000", "--dump-dom", url], capture_output=True, timeout=180, text=True)
    finally:
        srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)
    i = r.stdout.find('<pre id="__wrap">')
    if i < 0:
        print(deck.name, "結果が取れなかった"); return 1
    data = json.loads(H.unescape(r.stdout[i + 17:r.stdout.find("</pre>", i)]))
    seen = set()
    print(f"== {deck.name}: {len(data)} 件")
    for row in data:
        k = tuple(row)
        if k in seen: continue
        seen.add(k); print("  ", " | ".join(row))
    return bool(data)

if __name__ == "__main__":
    bad = 0
    for d in sys.argv[1:]:
        bad += check(d)
    sys.exit(1 if bad else 0)
