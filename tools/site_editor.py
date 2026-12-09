"""In-page translation editor shared by the campaign sites (fk_site.py now; csw_site.py later).

The pages already render English + reference languages + the main language (UK) under every text that has a string id
(site_tr.py / fk_site.py FK_TR_JS). This module turns the main-language block into something the proofreader edits in
the browser:

* the main-language text becomes editable in place;
* a "вичитано / reviewed" checkbox per string (the base is machine translation, so nothing is reviewed until a human
  ticks it);
* a nickname (who is editing), kept in the browser;
* Export JSON — every string the editor touched (edited or reviewed), each record carrying the static ids needed to
  put it back into war3map.wts and the database: string id, map view, recording label, trigger name, speaker string
  id, the English original and the machine translation, the edited text, the reviewed flag, the editor and the date;
* Import JSON — merge such a file back (resume on another computer, or combine two editors);
* Reset — wipes every change in this browser; asks to type a phrase AND waits out a 10-second countdown first.

Everything lives in localStorage under the page's data-ls-key prefix (fk / roa), so nothing is sent anywhere. The
generator calls editor_css(), editor_js(main_lang) and toolbar_html(main_lang); FK_TR_JS tags each main-language block
with data-sid / data-view / data-en and calls window.__afterTrRender() after it (re)builds the blocks.
"""

EDITOR_CSS = """
.ed-bar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;order:9;flex:1 1 100%;margin-top:4px;padding-top:8px;
border-top:1px dashed var(--line)}
.ed-nick{height:32px;min-width:150px;flex:0 1 200px;padding:0 10px;border:1px solid var(--line);border-radius:6px;
background:var(--panel);color:var(--ink);font:500 14px/1 "Alegreya Sans",system-ui,sans-serif}
.ed-nick:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
.ed-nick:placeholder-shown{border-style:dashed}                     /* empty = still required */
.ed-nick.ed-need{border-color:#c0603a;box-shadow:0 0 0 2px rgba(192,96,58,.35)}
.ed-count{font:600 12px/1.3 "Alegreya Sans",system-ui,sans-serif;color:var(--muted);white-space:nowrap}
.ed-count b{color:var(--ok,#6b9b4a)}
.ed-btn{height:32px;padding:0 12px;border:1px solid var(--line);border-radius:6px;background:var(--panel);
color:var(--ink);font:600 13px/1 "Alegreya Sans",system-ui,sans-serif;cursor:pointer;white-space:nowrap}
.ed-btn:hover{border-color:var(--gold)}
.ed-btn.danger:hover{border-color:#c0504a;color:#e06a62}
.ed-btn:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
.ed-spring{flex:1 1 auto}
/* editable main-language text + its per-string controls */
.tr-main .tr-text.ed-on{outline:1px dashed rgba(201,164,71,.5);outline-offset:3px;border-radius:3px;
min-height:1.2em;cursor:text}
.tr-main .tr-text.ed-on:focus{outline:2px solid var(--gold);background:rgba(201,164,71,.07)}
.tr-main .tr-text.ed-dirty{outline-color:var(--gold)}
/* "Reviewed" toggle — same pill, box, spacing and colours as the voice-line play button (.vo/.vo-play/.vo-t) */
.ed-rev{display:inline-flex;align-items:center;gap:6px;margin-left:10px;padding:2px 8px 2px 2px;vertical-align:middle;
border:1px solid #6b5a2e;border-radius:6px;background:linear-gradient(180deg,#1d1a14,#141210);cursor:pointer}
.ed-rev .ed-box{flex:0 0 auto;width:22px;height:22px;border:1px solid #c9a447;border-radius:4px;position:relative;
background:linear-gradient(180deg,#3a2f17,#211a0d)}
.ed-rev .ed-t{font:600 12px/1 "Alegreya Sans",system-ui,sans-serif;color:#cdb98a}
.ed-rev:hover .ed-box{border-color:#f0cf6a}
.ed-rev:focus-visible{outline:2px solid #f0c65a;outline-offset:2px}
.ed-rev.on{border-color:#c9a447}
.ed-rev.on .ed-box{background:linear-gradient(180deg,#5aa23a,#3f7d28);border-color:#6fb04a}
.ed-rev.on .ed-box::after{content:"";position:absolute;left:8px;top:4px;width:4px;height:9px;border:solid #fff;
border-width:0 2px 2px 0;transform:rotate(45deg)}
.ed-rev.on .ed-t{color:#8fd06a}
/* light theme — mirror the .vo / .vo-play / .vo-t light overrides */
@media (prefers-color-scheme:light){:root:not([data-theme="dark"]) .ed-rev{border-color:#d3c196;background:linear-gradient(180deg,#fffaf0,#f2e6cb)}
:root:not([data-theme="dark"]) .ed-rev .ed-box{border-color:#a37a24;background:linear-gradient(180deg,#f7e8c3,#e9d29b)}
:root:not([data-theme="dark"]) .ed-rev:hover .ed-box{border-color:#6b4e12}
:root:not([data-theme="dark"]) .ed-rev .ed-t{color:#6b4e12}
:root:not([data-theme="dark"]) .ed-rev.on{border-color:#a37a24}
:root:not([data-theme="dark"]) .ed-rev.on .ed-box{border-color:#3f7d28}
:root:not([data-theme="dark"]) .ed-rev.on .ed-t{color:#2f6a16}}
:root[data-theme="light"] .ed-rev{border-color:#d3c196;background:linear-gradient(180deg,#fffaf0,#f2e6cb)}
:root[data-theme="light"] .ed-rev .ed-box{border-color:#a37a24;background:linear-gradient(180deg,#f7e8c3,#e9d29b)}
:root[data-theme="light"] .ed-rev:hover .ed-box{border-color:#6b4e12}
:root[data-theme="light"] .ed-rev .ed-t{color:#6b4e12}
:root[data-theme="light"] .ed-rev.on{border-color:#a37a24}
:root[data-theme="light"] .ed-rev.on .ed-box{border-color:#3f7d28}
:root[data-theme="light"] .ed-rev.on .ed-t{color:#2f6a16}
/* holder for the Reviewed pill on blocks with no speaker name (quest parts, cinematic captions) */
.ed-ctl{display:flex;align-items:center;margin-top:6px}
/* quests: a dashed rule after each translatable string so title / description / each requirement read apart,
   even with several languages stacked */
.quest-head .tr-q.tr-main{margin-bottom:12px;padding-bottom:12px;border-bottom:1px dashed var(--line)}
.quest-head .req li{margin-bottom:10px;padding-bottom:6px;border-bottom:1px dashed var(--line)}
.quest-head .req li:last-child{margin-bottom:0;border-bottom:0}
.quest-head .req li .tr-q.tr-main{margin-bottom:0;padding-bottom:0;border-bottom:0}
/* reset dialog */
.ed-modal{position:fixed;inset:0;z-index:100;display:none;place-items:center;background:rgba(0,0,0,.6);
padding:16px}
.ed-modal.open{display:grid}
.ed-card{width:min(560px,100%);background:var(--panel);border:1px solid var(--line);border-radius:12px;
padding:22px 24px;box-shadow:0 12px 40px rgba(0,0,0,.5);font:400 15px/1.5 "Alegreya Sans",system-ui,sans-serif;
color:var(--ink)}
.ed-card h2{margin:0 0 12px;font:700 22px/1.2 "Alegreya",Georgia,serif;color:var(--ink)}
.ed-card p{margin:0 0 12px;color:var(--muted)}
.ed-card code{background:rgba(201,164,71,.14);color:var(--gold);padding:1px 6px;border-radius:4px;
font:600 14px/1 ui-monospace,monospace}
.ed-card input[type=text]{width:100%;height:40px;margin:4px 0 14px;padding:0 12px;border:1px solid var(--line);
border-radius:7px;background:var(--bg);color:var(--ink);font:500 15px/1 "Alegreya Sans",system-ui,sans-serif}
.ed-card input:focus-visible{outline:2px solid var(--gold);outline-offset:1px}
.ed-row{display:flex;justify-content:flex-end;gap:10px}
.ed-card .ed-btn.go{border-color:#c0504a;color:#e06a62}
.ed-card .ed-btn.go:disabled{opacity:.45;cursor:not-allowed;border-color:var(--line);color:var(--muted)}
@media (max-width:700px){.ed-nick{flex:1 1 100%}}
"""


def editor_js(main="UK"):
    return _EDITOR_JS.replace("__MAIN__", main)


def toolbar_html(main="UK"):
    """The editor controls, placed in the top navigation. The reset dialog lives at the end of <body>."""
    bar = (
        '<div class="ed-bar" role="group" aria-label="Translation editor">'
        '<input class="ed-nick" id="edNick" type="text" autocomplete="off" spellcheck="false" '
        'placeholder="Your name / nickname (required)" aria-label="Your name, saved with every line you edit — required">'
        '<span class="ed-count" id="edCount" aria-live="polite"></span>'
        '<span class="ed-spring"></span>'
        '<button class="ed-btn" id="edExport" type="button">Export JSON</button>'
        '<button class="ed-btn" id="edImport" type="button">Import JSON</button>'
        '<input id="edFile" type="file" accept="application/json,.json" hidden>'
        '<button class="ed-btn danger" id="edReset" type="button">Reset</button>'
        "</div>"
    )
    modal = (
        '<div class="ed-modal" id="edModal" role="dialog" aria-modal="true" aria-labelledby="edModalT">'
        '<div class="ed-card">'
        '<h2 id="edModalT">Reset all my changes</h2>'
        "<p>This deletes <b>every</b> edit and review you made on this site in <b>this browser</b>. "
        "Exported files are not affected — export first if you want to keep your work.</p>"
        "<p>Type <code>RESET</code> to confirm, then wait for the countdown.</p>"
        '<input id="edConfirm" type="text" autocomplete="off" spellcheck="false" '
        'aria-label="Type RESET to confirm">'
        '<div class="ed-row">'
        '<button class="ed-btn" id="edCancel" type="button">Cancel</button>'
        '<button class="ed-btn go" id="edGo" type="button" disabled>Reset</button>'
        "</div></div></div>"
    )
    return bar, modal


_EDITOR_JS = r"""
(function(){
  var body=document.body,KEY=(body.dataset.lsKey||'roa'),MAIN='__MAIN__',
      EDITS=KEY+'-edits',NICK=KEY+'-nick';
  function load(k){try{return JSON.parse(localStorage.getItem(k)||'null')}catch(e){return null}}
  function save(k,v){try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}}
  var edits=load(EDITS)||{},nick=localStorage.getItem(NICK)||'';
  // drop junk left by earlier builds: whitespace-only, un-reviewed "edits" that would otherwise hide the draft
  (function(){var ch=false;for(var k in edits){var r=edits[k];
    if(r&&(r.uk==null||(''+r.uk).trim()==='')&&!r.reviewed){delete edits[k];ch=true}}if(ch)save(EDITS,edits)})();
  function keyOf(view,sid){return view+':'+sid}
  function today(){return new Date().toISOString().slice(0,10)}
  function txtToStore(el){ // contenteditable DOM -> game text: <br> -> \n, strip other tags
    var h=el.innerHTML.replace(/<br\s*\/?>/gi,'\n').replace(/<[^>]+>/g,'');
    var d=document.createElement('div');d.innerHTML=h;return d.textContent.replace(/ /g,' ')}
  // nearest .ids metadata for a main block: label, trigger var, speaker string id
  function metaOf(el){
    var host=el.closest('.line,.step,.quest-head,.req li,.view')||el.parentNode,
        ids=host&&host.querySelector(':scope > .ids, :scope .ids');
    if(!ids){var q=el.closest('.quest-head');ids=q&&q.querySelector('.ids')}
    var t=ids?ids.textContent:'',m={};
    var sp=/name (\d+)/.exec(t);if(sp)m.speaker_string_id=sp[1];
    var tg=/^([A-Za-z_]\w*) /.exec(t.trim());if(tg&&/trigger category/.test(t))m.trigger=tg[1];
    m.label=(t.split(' · ')[0]||'').trim();
    return m}
  // ---- per-string editing ----
  function counts(){var n=0,r=0;for(var k in edits){n++;if(edits[k]&&edits[k].reviewed)r++}return[n,r]}
  function refreshCount(){var c=document.getElementById('edCount');if(!c)return;var a=counts();
    c.innerHTML=a[0]?('edited '+a[0]+' · <b>'+a[1]+' reviewed</b>'):'no local changes yet'}
  // the same string can be shown several times on one page (a line in dialogue AND in a quest flow); they share one
  // record under view:sid, so editing/reviewing one occurrence is mirrored to the others instantly
  var widgets={};
  function syncSiblings(key,src){var a=widgets[key];if(a)a.forEach(function(w){if(w!==src)w.apply()})}
  function enhance(el){
    var sid=el.dataset.sid,view=el.dataset.view;if(!sid||!view)return;
    var tx=el.querySelector('.tr-text');if(!tx||tx.dataset.edReady)return;
    var missing=tx.querySelector('.tr-missing');
    var machine=missing?'':txtToStore(tx);              // l10n text = the machine translation = the draft
    tx.dataset.machine=machine;tx.dataset.edReady='1';
    var key=keyOf(view,sid),rec=edits[key];
    // a real human edit = has visible text and differs from the draft; otherwise always show the machine draft
    var hasEdit=!!(rec&&rec.uk!=null&&(''+rec.uk).trim()!==''&&rec.uk!==machine);
    tx.innerHTML=esc(hasEdit?rec.uk:machine).replace(/\n/g,'<br>');
    tx.contentEditable='true';tx.spellcheck=false;tx.classList.add('ed-on');tx.classList.toggle('ed-dirty',hasEdit);
    // Reviewed pill — next to the speaker name if there is one, else on its own line under the text
    var pill=document.createElement('button');pill.type='button';pill.className='ed-rev';
    pill.setAttribute('aria-pressed','false');pill.title='Mark this line reviewed';
    pill.innerHTML='<span class="ed-box"></span><span class="ed-t">Reviewed</span>';
    var nameEl=el.querySelector('.tr-who');
    if(nameEl)nameEl.appendChild(pill);
    else{var ctl=document.createElement('div');ctl.className='ed-ctl';ctl.appendChild(pill);el.appendChild(ctl)}
    var reviewed=!!(rec&&rec.reviewed);
    function setRev(on){reviewed=on;pill.classList.toggle('on',on);pill.setAttribute('aria-pressed',on?'true':'false')}
    setRev(reviewed);
    // controller: re-read storage and reflect it here (used to mirror edits made on another occurrence)
    var ctrl={apply:function(){var r=edits[key];
      var he=!!(r&&r.uk!=null&&(''+r.uk).trim()!==''&&r.uk!==machine);
      tx.innerHTML=esc(he?r.uk:machine).replace(/\n/g,'<br>');
      tx.classList.toggle('ed-dirty',he);setRev(!!(r&&r.reviewed))}};
    (widgets[key]=widgets[key]||[]).push(ctrl);
    function write(){
      var uk=txtToStore(tx);if(uk.trim()==='')uk='';     // a blank box is "no translation", not a whitespace edit
      var r=edits[key]||{},changed=uk!==machine&&uk!=='';
      if(!changed&&!reviewed){delete edits[key]}
      else{r.uk=uk;r.reviewed=reviewed;r.by=(localStorage.getItem(NICK)||'');r.date=today();
        r.en=el.dataset.en||'';r.machine=machine;var m=metaOf(el);
        r.string_id=sid;r.view=view;r.label=m.label||'';r.trigger=m.trigger||'';
        r.speaker_string_id=m.speaker_string_id||'';edits[key]=r}
      save(EDITS,edits);tx.classList.toggle('ed-dirty',changed);refreshCount();syncSiblings(key,ctrl)}
    tx.addEventListener('input',write);
    // emptying the box and leaving it = drop the edit and bring the machine draft back (replaces the revert link)
    tx.addEventListener('blur',function(){write();if(txtToStore(tx).trim()===''&&machine){
      tx.innerHTML=esc(machine).replace(/\n/g,'<br>');tx.classList.remove('ed-dirty');syncSiblings(key,ctrl)}});
    pill.addEventListener('click',function(){setRev(!reviewed);write()})}  // review needs no nickname; export backfills it
  function esc(t){var e=document.createElement('div');e.textContent=t==null?'':t;return e.innerHTML}
  function enhanceAll(){widgets={};document.querySelectorAll('.tr-main').forEach(enhance);refreshCount()}
  window.__afterTrRender=enhanceAll;                     // FK_TR_JS calls this after it (re)builds the blocks
  // ---- toolbar ----
  var nickIn=document.getElementById('edNick');
  if(nickIn){nickIn.value=nick;nickIn.addEventListener('input',function(){localStorage.setItem(NICK,nickIn.value);
    if(nickIn.value.trim())nickIn.classList.remove('ed-need')})}
  function haveNick(){return (localStorage.getItem(NICK)||'').trim()}
  function nickWarn(){var ni=document.getElementById('edNick');if(ni){ni.classList.add('ed-need');ni.scrollIntoView({block:'nearest'});ni.focus()}
    alert('Enter your name / nickname first.\nIt is saved with every line you review, so we know who did it.')}
  function stamp(){var d=new Date(),p=function(n){return('0'+n).slice(-2)};
    return d.getFullYear()+'-'+p(d.getMonth()+1)+'-'+p(d.getDate())+'_'+p(d.getHours())+'-'+p(d.getMinutes())+'-'+p(d.getSeconds())}
  function safeName(s){return (s||'').trim().replace(/[\\/:*?"<>|]+/g,'').replace(/\s+/g,'_')||'anon'}
  var exp=document.getElementById('edExport');
  if(exp)exp.addEventListener('click',function(){
    var who=haveNick();if(!who){nickWarn();return}                   // a nickname is required so every export is attributed
    var out=[];for(var k in edits){var r=edits[k];if(!r||!r.reviewed)continue;   // only reviewed lines are exported
      out.push({string_id:r.string_id||k.split(':').pop(),view:r.view||k.split(':')[0],label:r.label||'',
        trigger:r.trigger||'',speaker_string_id:r.speaker_string_id||'',en:r.en||'',
        uk:r.uk!=null?r.uk:'',reviewed:true,by:r.by||who,date:r.date||''})}
    if(!out.length){alert('Nothing is marked “Reviewed” yet.\nEdit the lines, press the Reviewed button on each one you have checked, then export.');return}
    out.sort(function(a,b){return (a.view+a.string_id<b.view+b.string_id)?-1:1});
    var doc={meta:{site:KEY,main:MAIN,by:who,exported:new Date().toISOString(),
      count:out.length,reviewed:out.filter(function(x){return x.reviewed}).length},strings:out};
    var blob=new Blob([JSON.stringify(doc,null,1)],{type:'application/json'}),
        a=document.createElement('a');a.href=URL.createObjectURL(blob);
    a.download=KEY+'-uk-'+safeName(who)+'-'+stamp()+'.json';document.body.appendChild(a);a.click();
    setTimeout(function(){URL.revokeObjectURL(a.href);a.remove()},0)});
  var impBtn=document.getElementById('edImport'),impFile=document.getElementById('edFile');
  if(impBtn&&impFile){impBtn.addEventListener('click',function(){impFile.click()});
    impFile.addEventListener('change',function(){var f=impFile.files[0];if(!f)return;var rd=new FileReader();
      rd.onload=function(){try{var d=JSON.parse(rd.result),arr=d.strings||d,add=0;
        arr.forEach(function(r){var view=r.view,sid=r.string_id;if(!view||sid==null)return;
          edits[keyOf(view,sid)]={uk:r.uk,reviewed:!!r.reviewed,by:r.by||'',date:r.date||'',en:r.en||'',
            machine:r.uk_machine||r.machine||'',string_id:''+sid,view:view,label:r.label||'',trigger:r.trigger||'',
            speaker_string_id:r.speaker_string_id||''};add++});
        save(EDITS,edits);alert('Imported '+add+' lines. They are applied now.');
        if(window.__afterTrRender)window.__afterTrRender()}
        catch(e){alert('Could not read this file: '+e.message)}impFile.value=''};rd.readAsText(f)})}
  // ---- reset with typed phrase + 10s countdown ----
  var modal=document.getElementById('edModal'),openB=document.getElementById('edReset'),
      cancel=document.getElementById('edCancel'),go=document.getElementById('edGo'),
      confirm=document.getElementById('edConfirm'),timer=null,left=0;
  function closeModal(){if(timer){clearInterval(timer);timer=null}modal.classList.remove('open');
    confirm.value='';go.disabled=true;go.textContent='Reset'}
  function tick(){left--;if(left<=0){clearInterval(timer);timer=null;gate()}else{go.textContent='Reset ('+left+')';gate()}}
  function gate(){go.disabled=!(confirm.value.trim().toUpperCase()==='RESET'&&left<=0)}
  if(openB)openB.addEventListener('click',function(){modal.classList.add('open');left=10;
    go.textContent='Reset ('+left+')';go.disabled=true;confirm.value='';confirm.focus();
    if(timer)clearInterval(timer);timer=setInterval(tick,1000)});
  if(confirm)confirm.addEventListener('input',gate);
  if(cancel)cancel.addEventListener('click',closeModal);
  if(modal)modal.addEventListener('click',function(e){if(e.target===modal)closeModal()});
  if(go)go.addEventListener('click',function(){if(go.disabled)return;
    edits={};try{localStorage.removeItem(EDITS)}catch(e){}closeModal();
    if(window.__afterTrRender)window.__afterTrRender();refreshCount()});
  document.addEventListener('keydown',function(e){if(e.key==='Escape'&&modal.classList.contains('open'))closeModal()});
  enhanceAll();   // in case FK_TR_JS already rendered (cached l10n); otherwise its render calls __afterTrRender
})();
"""
