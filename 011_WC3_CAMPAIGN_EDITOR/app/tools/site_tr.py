"""Translation switch, voice-line players and two-column layout shared by the campaign sites (csw_site.py: RoA,
fk_site.py: Forsaken Kingdom), and their light-theme colours.

A page gets: TR_CSS + light_css() (+ speaker_css() for per-speaker name colours), TR_JS after its own script, and
inject(page, langs) for the language bar. <body data-ls-key="fk" data-l10n="l10n/prequel/"> sets the localStorage key
prefix (default "roa") and where l10n/<CODE>.json are fetched from (default "l10n/").
l10n/<CODE>.json = {"<view slug>": {string id: text}, "campaign": {...}, "names": {English speaker name: translated}}.
"""
import base64, json, os, re, sys

LANG_NAMES = {"UK": "Українська", "IT": "Italiano", "PL": "Polski", "DE": "Deutsch", "FR": "Français", "ES": "Español",
              "PT": "Português", "CZ": "Čeština", "KR": "한국어", "RU": "Русский", "CN": "中文", "MX": "Español (México)",
              "TW": "中文（台灣）", "BR": "Português (Brasil)"}
BADGE_CODE = {"UK": "uk", "IT": "it", "PL": "pl", "DE": "de", "FR": "fr", "ES": "es", "PT": "pt", "CZ": "cs", "KR": "ko",
              "RU": "ru", "CN": "zh", "MX": "es", "TW": "zh", "BR": "pt"}

TR_CSS = """
.lang-switch{position:fixed;right:16px;bottom:16px;z-index:50;display:flex;flex-wrap:wrap;align-items:center;gap:4px;
max-width:calc(100vw - 32px);padding:6px 8px;border:1px solid #6b5a2e;border-radius:8px;background:rgba(20,18,15,.96);
box-shadow:0 6px 20px rgba(0,0,0,.5)}
.ls-label{font:600 11px/1 "Alegreya Sans",system-ui,sans-serif;letter-spacing:.1em;text-transform:uppercase;color:#a8987a;
margin-right:4px}
.ls-btn{min-width:34px;padding:5px 7px;border:1px solid #4a3f26;border-radius:5px;background:#1d1a14;color:#cdb98a;
font:700 12px/1 "Alegreya Sans",system-ui,sans-serif;cursor:pointer}
.ls-btn:hover{border-color:#c9a447}
.ls-btn[aria-pressed="true"]{border-color:#f0c65a;background:#3a2f17;color:#ffe7a3}
.ls-btn:focus-visible{outline:2px solid #f0c65a;outline-offset:2px}
.tr-line{margin:4px 0 0;padding:4px 0 2px 10px;border-left:2px solid #c9a447;color:#e9dcb6;font-size:.95em}
.tr-line .tl{display:inline-block;margin-right:6px;font:700 10px/1 "Alegreya Sans",system-ui,sans-serif;letter-spacing:.08em;
color:#c9a447;vertical-align:1px}
.tr-name{color:#c9a447;font-weight:600;margin-left:6px}
.tr-name::before{content:"· "}
.line .tr-row{grid-column:1/-1;display:grid;grid-template-columns:56px minmax(0,1fr);gap:14px;margin-top:10px;padding-top:10px;
border-top:1px dashed rgba(201,164,71,.25)}
.lang-badge{display:grid;place-items:center;width:56px;height:56px;border-radius:5px;background:#000;
box-shadow:0 0 0 1px #000,0 0 0 2px #4a3f26}
.lang-badge{grid-template-rows:auto auto;align-content:center;gap:4px;overflow:hidden;position:relative}
.lang-badge::before{content:"";position:absolute;inset:-32px 0 0 -32px;background:0 0/32px 32px repeat;
animation:lbcrest 9s linear infinite;pointer-events:none}
.lang-badge b,.lang-badge i{position:relative}
@keyframes lbcrest{to{transform:translate(32px,32px)}}
.lang-badge b,.lang-badge i{display:block;text-align:center;color:transparent;-webkit-background-clip:text;background-clip:text;
background-image:linear-gradient(90deg,#ddd,#999);background-size:200% 100%;animation:lbmove 7s linear infinite}
.lang-badge b{font:800 24px/1 "Open Sans","Segoe UI",Arial,sans-serif;letter-spacing:-.5px}
.lang-badge i{font:700 8px/1.1 "Open Sans","Noto Sans","Malgun Gothic","Yu Gothic","Segoe UI",Tahoma,sans-serif;
font-style:normal;letter-spacing:-.1px;white-space:nowrap;max-width:52px;font-size:var(--lbs,8px)}
@keyframes lbmove{to{background-position:-200% 0}}
@media (prefers-reduced-motion:reduce){.lang-badge b,.lang-badge i,.lang-badge::before{animation:none}}
.tr-who{color:#e6bd55}
.narr .lines{border-style:dashed}
.narr-name{color:#a8987a;font-style:italic}
.narr .text{font-style:italic;color:#d8cfb8}
.tr-text{color:#efe6cf}
.ls-layout{margin-left:6px;padding:5px 9px}
@media (min-width:701px){
body.tr-cols .wrap{max-width:1240px}
body.tr-cols .line:has(.tr-row){grid-template-columns:56px minmax(0,1fr) 4px 56px minmax(0,1fr);column-gap:14px}
body.tr-cols .line .tr-row{grid-column:4/6;grid-row:1;grid-template-columns:56px minmax(0,1fr);gap:14px;margin:0;padding:0;
border-top:0;position:relative}
body.tr-cols .line .tr-row::before{content:"";position:absolute;left:-16px;top:0;bottom:0;border-left:1px dashed rgba(201,164,71,.35)}
body.tr-cols .line .tr-row .tr-who{line-height:28px;margin:2px 0 3px}
body.tr-cols .narr .line .tr-row .tr-who{line-height:inherit}
body.tr-cols .line .tr-row .tr-text{margin:0}
body.tr-cols .step:has(> .tr-step){grid-template-columns:minmax(0,1fr) minmax(0,1fr);column-gap:32px;row-gap:6px}
body.tr-cols .step:has(> .tr-step) > .step-label{grid-column:1/-1;grid-row:1;text-align:center;padding:0}
body.tr-cols .step:has(> .tr-step) > div:not(.step-label):not(.tr-step){grid-column:1;grid-row:2}
body.tr-cols .step > .tr-step{grid-column:2;grid-row:2;margin:0;padding:0;border-top:0;position:relative}
body.tr-cols .step > .tr-step::before{content:"";position:absolute;left:-16px;top:0;bottom:0;border-left:1px dashed rgba(201,164,71,.35)}
body.tr-cols .quest-head:has(> .tr-head){grid-template-columns:1fr;justify-items:center;text-align:center;row-gap:8px}
body.tr-cols .quest-head:has(> .tr-head) > div:not(.tr-head){display:contents}
body.tr-cols .quest-head:has(> .tr-head) .badge{order:1}
body.tr-cols .quest-head:has(> .tr-head) > .icon{order:2}
body.tr-cols .quest-head:has(> .tr-head) h3{order:3;margin:0}
body.tr-cols .quest-head:has(> .tr-head) > div > :not(.badge):not(h3){order:4}}
/* language tags in the label row: EN over the original, the language code over the translation */
.step > .tr-tag{grid-row:1;align-self:center;justify-self:center;display:none}
.step > .tr-tag{padding:5px 9px;border:1px solid #6b5a2e;border-radius:5px;background:#000;box-shadow:inset 0 1px 0 rgba(255,220,140,.08)}
.step > .tr-tag.tr-en{grid-column:1}
.step > .tr-tag:not(.tr-en){grid-column:2}
.tr-tag b{display:block;font:800 13px/1 "Open Sans","Segoe UI",Arial,sans-serif;letter-spacing:.04em;color:transparent;
-webkit-background-clip:text;background-clip:text;background-size:200% 100%;animation:lbmove 7s linear infinite}
.tr-en b{background-image:linear-gradient(90deg,#f4f6f8,#d9dee5,#bec6d1,#a4afbe,#8b98aa,#a4afbe,#bec6d1,#d9dee5,#f4f6f8)}
@media (prefers-reduced-motion:reduce){.tr-tag b{animation:none}}
/* quest rows: the translation under the English, in the text column */
.step > .tr-step{grid-column:2;margin-top:6px;padding-top:6px;border-top:1px dashed rgba(201,164,71,.25)}
.quest-head > .tr-head{display:none}
.tr-head h3{color:#efe6cf}
.tr-step .tr-text{margin:0;color:#efe6cf}
@media (max-width:560px){.line .tr-row,.step > .tr-step{grid-template-columns:44px minmax(0,1fr);gap:12px}.lang-badge{width:44px;height:44px}
.lang-badge b{font-size:16px}.lang-badge i{font-size:calc(var(--lbs,8px) * .76);max-width:40px}}
@media (max-width:700px){.ls-layout{display:none}}
@media (max-width:560px){.step > .tr-step{grid-column:1/-1}}   /* one-column quest rows on phones */
@media (max-width:560px){.lang-switch{right:8px;bottom:8px}}
.vo{display:inline-flex;align-items:center;gap:6px;margin-left:10px;padding:2px 8px 2px 2px;vertical-align:middle;
border:1px solid #6b5a2e;border-radius:6px;background:linear-gradient(180deg,#1d1a14,#141210)}
.vo-play{flex:0 0 auto;width:22px;height:22px;border:1px solid #c9a447;border-radius:4px;cursor:pointer;position:relative;
background:linear-gradient(180deg,#3a2f17,#211a0d)}
.vo-play:hover{border-color:#f0cf6a}
.vo-play::before{content:"";position:absolute;left:7px;top:5px;border-left:8px solid #f0c65a;border-top:5px solid transparent;
border-bottom:5px solid transparent}
.vo.playing{border-color:#c9a447}
.vo.playing .vo-play::before{left:6px;top:5px;width:3px;height:10px;border:0;background:#f0c65a;box-shadow:5px 0 0 #f0c65a}
.vo-play:focus-visible{outline:2px solid #f0c65a;outline-offset:2px}
.vo-t{font:600 12px/1 "Alegreya Sans",system-ui,sans-serif;color:#cdb98a;min-width:26px}
"""

TR_JS = """
(function(){
  var body=document.body,KEY=body.dataset.lsKey||'roa',BASE=body.dataset.l10n||'l10n/';
  var au=new Audio(),cur=null;au.preload='none';
  function fmt(t){t=Math.max(0,Math.round(t));return Math.floor(t/60)+':'+('0'+t%60).slice(-2)}
  function paint(){if(!cur)return;var d=au.duration||1,p=au.currentTime/d,bars=cur.querySelectorAll('.vo-wave i'),k=Math.round(p*bars.length);
    for(var i=0;i<bars.length;i++)bars[i].classList.toggle('on',i<k);cur.querySelector('.vo-t').textContent=fmt(au.currentTime)}
  function stop(){if(cur){cur.classList.remove('playing');cur.querySelector('.vo-play').setAttribute('aria-label','Play line');if(au.ended||cur!==null&&au.paused&&au.currentTime===0)cur.querySelector('.vo-t').textContent=cur.dataset.len}}
  au.addEventListener('timeupdate',paint);
  au.addEventListener('ended',function(){paint();stop();if(cur)cur.querySelector('.vo-t').textContent=fmt(au.duration);cur=null});
  function start(v,at){if(cur!==v){stop();if(cur)cur.querySelector('.vo-t').textContent=cur.dataset.len;if(cur)cur.querySelectorAll('.vo-wave i').forEach(function(b){b.classList.remove('on')});
      cur=v;au.src=v.dataset.src}
    if(at!=null){var go=function(){au.currentTime=at*(au.duration||0)};if(au.readyState>0)go();else au.addEventListener('loadedmetadata',go,{once:true})}
    au.play();v.classList.add('playing');v.querySelector('.vo-play').setAttribute('aria-label','Pause line')}
  document.addEventListener('click',function(e){var b=e.target.closest('.vo-play'),w=e.target.closest('.vo-wave');
    if(b){var v=b.closest('.vo');if(cur===v&&!au.paused){au.pause();stop()}else start(v)}
    else if(w){var r=w.getBoundingClientRect();start(w.closest('.vo'),(e.clientX-r.left)/r.width)}});
  var lsBtns=document.querySelectorAll('.ls-btn'),lsCache={},lsOn=null;
  function wc(t){var e=document.createElement('div');e.textContent=t;var h=e.innerHTML.replace(/\\|n|\\r?\\n/g,'<br>');
    h=h.replace(/\|c[0-9a-fA-F]{2}([0-9a-fA-F]{6})(.*?)(\|r|$)/g,function(m,c,x){
      var r=parseInt(c.slice(0,2),16),g=parseInt(c.slice(2,4),16),b=parseInt(c.slice(4,6),16),mx=Math.max(r,g,b),mn=Math.min(r,g,b),k='';
      if(mx-mn<40)k=' m';else if(g>r&&g>=b)k=' g';else if(r>g*1.6&&r>b)k=' r';   /* the page's own colour classes, as in English */
      return '<span class="wc'+k+'">'+x+'</span>'});
    return h.replace(/\|r/g,'')}
  function lsClear(){document.querySelectorAll('.tr-line,.tr-name,.tr-row,.tr-step,.tr-head,.tr-tag').forEach(function(n){n.remove()})}
  function esc(t){var e=document.createElement('div');e.textContent=t;return e.innerHTML}
  function lsApply(code,d){lsClear();
    document.querySelectorAll('.ids').forEach(function(ids){var m=/strings? (\d+)/.exec(ids.textContent);if(!m)return;
      var v=ids.closest('.view'),slug=v&&v.dataset.slug||'',part=d[slug]||d.campaign||{};if(!d[slug])part=d.campaign||{};
      var t=part[m[1]];if(!t)return;var line=ids.closest('.line');
      if(line){var nb=line.querySelector('.name'),en=nb?(nb.childNodes[0]&&nb.childNodes[0].nodeType===3?nb.childNodes[0].textContent:nb.textContent).trim():'';
        var who=line.dataset.s==='narr'?' ':(d.names&&d.names[en])||en,row=document.createElement('div');row.className='tr-row';row.lang=code.toLowerCase();
        row.innerHTML='<span class="lang-badge lb-'+code+'" title="'+code+'"><b>'+code+'</b><i></i></span><div><div class="name tr-who">'+esc(who)+
          '</div><p class="text tr-text">'+wc(t)+'</p></div>';line.appendChild(row);return}
      var step=ids.closest('.step');
      if(step&&step.querySelector(':scope > div > .msg')){var tr=document.createElement('div');tr.className='tr-step';tr.lang=code.toLowerCase();
        tr.innerHTML='<p class="msg tr-text">'+wc(t)+'</p>';
        step.appendChild(tr);
        step.insertAdjacentHTML('beforeend','<span class="tr-tag tr-en"><b>EN</b></span><span class="tr-tag lb-'+code+'"><b>'+code+'</b></span>');return}
      var box=ids.parentNode,txt=box.querySelector('.msg,.text')||box.querySelector('h3');if(!txt)return;
      var p=document.createElement('p');p.className='tr-line';p.lang=code.toLowerCase();
      p.innerHTML='<span class="tl">'+code+'</span>'+wc(t);txt.after(p)});
    document.querySelectorAll('.quest').forEach(function(q){var st=[].filter.call(q.querySelectorAll('.step'),function(x){
      var l=x.querySelector('.step-label');return l&&l.textContent.trim().toLowerCase()==='title'})[0],tt=st&&st.querySelector('.tr-step .tr-text');
      var head=q.querySelector('.quest-head');if(!tt||!head)return;var hd=document.createElement('div');hd.className='tr-head';
      hd.innerHTML='<h3>'+tt.innerHTML+'</h3>';head.appendChild(hd)});
    document.querySelectorAll('.chip').forEach(function(n){var nm=(n.childNodes[0]&&n.childNodes[0].nodeType===3?
      n.childNodes[0].textContent:n.textContent).trim();if(n.classList.contains('chip'))nm=nm.replace(/\s*\d+$/,'');
      var t=d.names&&d.names[nm];if(!t||t===nm)return;var s=document.createElement('span');s.className='tr-name';s.textContent=t;
      var vo=n.querySelector('.vo,small');if(vo)n.insertBefore(s,vo);else n.appendChild(s)})}
  var lsSel=document.querySelector('.ls-select');
  function lsSet(code){lsOn=code;lsBtns.forEach(function(b){b.setAttribute('aria-pressed',String(b.dataset.lang===code))});
    if(lsSel)lsSel.value=code||'';
    try{localStorage.setItem(KEY+'-lang',code||'')}catch(e){}
    if(!code){lsClear();return}
    if(lsCache[code]){lsApply(code,lsCache[code]);return}
    fetch(BASE+code+'.json').then(function(r){return r.json()}).then(function(d){lsCache[code]=d;if(lsOn===code)lsApply(code,d)})}
  lsBtns=[].filter.call(lsBtns,function(b){return b.dataset.lang});
  lsBtns.forEach(function(b){b.addEventListener('click',function(){lsSet(lsOn===b.dataset.lang?null:b.dataset.lang)})});
  if(lsSel)lsSel.addEventListener('change',function(){lsSet(lsSel.value||null)});
  var lay=document.querySelector('.ls-layout');
  function setCols(on){body.classList.toggle('tr-cols',on);if(lay)lay.setAttribute('aria-pressed',String(on));
    try{localStorage.setItem(KEY+'-cols',on?'1':'')}catch(e){}}
  if(lay)lay.addEventListener('click',function(){setCols(!body.classList.contains('tr-cols'))});
  try{if(localStorage.getItem(KEY+'-cols'))setCols(true)}catch(e){}
  try{var saved=localStorage.getItem(KEY+'-lang');if(saved&&document.querySelector('.ls-btn[data-lang="'+saved+'"],.ls-select option[value="'+saved+'"]'))lsSet(saved)}catch(e){}
})();
"""


def lang_badge_css(codes):
    """.lb-<CODE>: the language badge gradient of archive/lang_indication/make_badges.py on the code letters."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "archive", "lang_indication"))
    try:
        import make_badges
    except ImportError:
        return ""
    out = []
    for c in codes:
        pal = make_badges.PALETTE.get(BADGE_CODE.get(c, c.lower()))
        if pal:
            stops = pal[2] + pal[2][-2::-1]          # there and back: the moving gradient loops without a seam
            name = pal[1]
            size = max(7.0, min(11.0, 50.0 / (len(name) * (0.95 if re.search(r"[\u1100-\uffff]", name) else 0.66))))
            # moving pattern behind the letters (like the crests of the faction sections): the code, small, in its colour
            tile = ("<svg xmlns='http://www.w3.org/2000/svg' width='32' height='32'><g fill='%s' opacity='.28' "
                    "font-family='Arial' font-weight='700' font-size='8' transform='rotate(-14 16 16)'>"
                    "<text x='1' y='11'>%s</text><text x='17' y='27'>%s</text></g></svg>" % (pal[2][2], c, c))
            uri = "data:image/svg+xml;base64," + base64.b64encode(tile.encode()).decode()
            out.append(".lb-%s b,.lb-%s i{background-image:linear-gradient(90deg,%s)}.lb-%s i::before{content:%s}"
                       ".lb-%s{--lbs:%.1fpx}.lb-%s::before{background-image:url(%s)}" % (
                           c, c, ",".join(stops), c, json.dumps(name, ensure_ascii=False), c, size, c, uri))
    return "".join(out)


def switch_html(langs):
    """The fixed language bar: one button per (code, number of strings), then the rows / two columns toggle."""
    return ('<div class="lang-switch" role="group" aria-label="Show a translation next to the English">'
            '<span class="ls-label">Translation</span>%s<button type="button" class="ls-btn ls-layout" aria-pressed="false" '
            'title="Rows or two columns (English left, translation right)">⇆ 2 col</button></div>' % "".join(
                '<button type="button" class="ls-btn" data-lang="%s" aria-pressed="false" title="%s · %d strings">%s'
                '</button>' % (c, LANG_NAMES.get(c, c), n, c) for c, n in langs))


def select_html(langs):
    """Language switch as a drop-down (code · name in its own language) and the two-column toggle, for a top bar."""
    return ('<select class="ls-select" aria-label="Show a translation next to the English"><option value="">EN · English only'
            '</option>%s</select><button type="button" class="ls-layout" aria-pressed="false" title="Rows or two columns '
            '(English left, translation right)">⇆ 2 col</button>' % "".join(
                '<option value="%s">%s · %s</option>' % (c, c, LANG_NAMES.get(c, c)) for c, _ in langs))


def inject(page, langs):
    """Language bar before the first <script>, badge colours into <head>."""
    page = page.replace("</head>", "<style>%s</style>\n</head>" % lang_badge_css([c for c, _ in langs]), 1)
    return page.replace("<script>", switch_html(langs) + "\n<script>", 1)


def light_css(rules):
    """[(selector, declarations)] -> CSS that applies them in the light theme: the system light scheme unless the page
    is forced dark (<html data-theme="dark">), or <html data-theme="light">. Same switch as dialogue_page.CSS."""
    def scoped(prefix):
        return "".join("%s{%s}" % (",".join(prefix + s.strip() for s in sel.split(",")), decl) for sel, decl in rules)
    return ('@media (prefers-color-scheme:light){%s}\n%s' % (
        scoped(':root:not([data-theme="dark"]) '), scoped(':root[data-theme="light"] ')))


# The switch, translation rows and voice players were drawn for the dark page only: light-ink text on the light page
# was close to invisible. Light theme: page ink for translations, dark gold for labels, a light bar and players.
LIGHT_RULES = [
    (".lang-switch", "border-color:#cdb98a;background:rgba(255,250,240,.97);box-shadow:0 6px 20px rgba(80,55,15,.18)"),
    (".ls-label", "color:#6e5f43"),
    (".ls-btn", "border-color:#d9c9a3;background:#fffaf0;color:#6b4e12"),
    (".ls-btn:hover", "border-color:#8a6414"),
    ('.ls-btn[aria-pressed="true"]', "border-color:#8a6414;background:#f1deb2;color:#3f2d05"),
    (".ls-btn:focus-visible,.vo-play:focus-visible", "outline-color:#8a6414"),
    (".tr-line", "color:#3a3122;border-left-color:#a37a24"),
    (".tr-line .tl,.tr-name,.tr-who", "color:#7d5a10"),
    (".narr-name", "color:#6e5f43"),
    (".narr .text", "color:#4a4130"),
    (".tr-text,.tr-head h3,.tr-step .tr-text", "color:var(--ink)"),
    (".line .tr-row,.step > .tr-step", "border-top-color:rgba(138,100,20,.28)"),
    ("body.tr-cols .line .tr-row::before,body.tr-cols .step > .tr-step::before", "border-left-color:rgba(138,100,20,.4)"),
    (".lang-badge", "box-shadow:0 0 0 1px #000,0 0 0 2px #8a6d3b"),
    (".vo", "border-color:#d3c196;background:linear-gradient(180deg,#fffaf0,#f2e6cb)"),
    (".vo.playing", "border-color:#a37a24"),
    (".vo-play", "border-color:#a37a24;background:linear-gradient(180deg,#f7e8c3,#e9d29b)"),
    (".vo-play:hover", "border-color:#6b4e12"),
    (".vo-play::before", "border-left-color:#5e430c"),
    (".vo.playing .vo-play::before", "background:#5e430c;box-shadow:5px 0 0 #5e430c"),
    (".vo-t", "color:#6b4e12"),
]


def contrast(a, b):
    """WCAG contrast ratio of two sRGB colours given as 0-1 tuples."""
    def lum(c):
        c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def speaker_css(registry):
    """Per-speaker name colours (.line[data-s] .name, its translation row and its chip): golden-angle hues, light
    pastels on the dark page, the same hues dark on the light page."""
    import colorsys
    dark, light = [], []
    for i, p_ in enumerate(sorted(registry.values(), key=lambda x: int(x["slug"][1:]))):
        deg = (i * 137.508) % 360                         # golden angle: neighbours never get close hues
        if 25 <= deg <= 60:                               # skip the page's own gold, names must stand apart from it
            deg = (deg + 45) % 360
        sel = '.line[data-s="%s"] .name,.line[data-s="%s"] .tr-who,.chip[data-s="%s"]' % ((p_["slug"],) * 3)
        r_, g_, b_ = colorsys.hls_to_rgb(deg / 360.0, (0.72, 0.64, 0.80)[i % 3], 0.62)
        dark.append((sel, "color:#%02x%02x%02x" % (int(r_ * 255), int(g_ * 255), int(b_ * 255))))
        lightness = (0.38, 0.30, 0.44)[i % 3]           # light page: darken until 4.5:1 on the card colour #fffaf0
        while True:
            rgb = colorsys.hls_to_rgb(deg / 360.0, lightness, 0.75)
            if contrast(rgb, (1.0, 250 / 255, 240 / 255)) >= 4.5 or lightness < 0.1:
                break
            lightness -= 0.02
        light.append((sel, "color:#%02x%02x%02x" % tuple(int(x * 255) for x in rgb)))
    return "\n".join("%s{%s}" % r for r in dark) + "\n" + light_css(light)
