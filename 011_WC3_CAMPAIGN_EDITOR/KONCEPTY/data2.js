// data2.js — enriched data + helpers for concepts v11..v20 (loaded AFTER data.js, reuses CAMP, wc3, pct, plain).
// Reflects the locked decisions: trigger-first anchor, in-game icons + "?" fallback, audio, two save modes,
// sync, protected JSON, loading screen, day/night + interface language.

const PROD = 'Easy WC3 Localizations';

// the wts the user picks (decision §7: GLOBAL or one level, never one merged list)
const WTS = [
  { key: 'GLOBAL', nm: 'GLOBAL + сама кампанія', fn: 'GLOBAL.wts', global: true, strings: 164, done: 120 },
  ...CAMP.maps.map(m => ({ key: m.file, nm: m.title, fn: m.file.replace('.w3x', '.wts'), strings: m.strings, done: m.done, sel: m.sel })),
];

// speakers -> in-game icon stand-in (no real game art in mockups); `found:false` => red "?" fallback (decision §14)
const CAST = {
  'Капітан Гальдрін': { e: '🛡️', c: 'unit', found: true },
  'Розвідниця Міра': { e: '🏹', c: 'unit', found: true },
  'Тан Дарелл': { e: '⚔️', c: 'unit', found: true },
};

// trigger-first script (decision §10): fragments named by their trigger; a line with who=null is Narration (red "?")
const TRIG = [
  { trigger: 'Intro Cinematic', frag: 'Залізний брід · присмерк', lines: [
    { who: null, audio: '0:04', st: 'done', en: 'The Iron Ford, on the third night of the siege.', uk: 'Залізний брід, третя ніч облоги.' },
    { who: 'Капітан Гальдрін', audio: '0:08', st: 'done', en: 'The river is our wall tonight. If it falls, |cffffcc00Dun Varrok|r falls with it.', uk: 'Сьогодні ріка — наша стіна. Якщо впаде вона, впаде й |cffffcc00Дун-Варрок|r.' },
    { who: 'Розвідниця Міра', audio: '0:05', st: 'draft', sel: true, en: 'Riders on the north bank! Dozens of them, |cffffcc00Captain|r!', uk: 'Вершники на північному березі! Їх десятки, |cffffcc00капітане|r!' },
    { who: 'Капітан Гальдрін', audio: '0:03', st: 'todo', en: 'Then we light the beacons. Every last one.', uk: '' },
  ] },
  { trigger: 'Reinforcements', frag: 'Брід · штурм', lines: [
    { who: 'Капітан Гальдрін', audio: '0:04', st: 'done', en: 'Hold the line! Help is close.', uk: 'Тримати стрій! Поміч близько.' },
    { who: 'Розвідниця Міра', audio: '0:04', st: 'todo', en: 'The scouts are safe. We can fall back.', uk: '' },
  ] },
];

// GLOBAL objects with icons (decision §14) — one has NO icon in the files => red "?" + it is STALE (English changed)
const OBJ = [
  { kind: 'unit', e: '🛡️', c: 'unit', found: true, st: 'done', en: 'Ford Defender', uk: 'Захисник броду' },
  { kind: 'abil', e: '✴️', c: 'abil', found: true, st: 'done', en: 'Shield Wall', uk: 'Стіна щитів' },
  { kind: 'bldg', e: '🏰', c: 'bldg', found: true, st: 'todo', en: 'Watchtower', uk: '' },
  { kind: 'unit', e: '', c: 'unit', found: false, st: 'stale', en: 'Frostbound Revenant', uk: 'Крижаний поворітень' },
];

// sync (decision §11): bring a finished translation into a new campaign version
const SYNC = [
  { state: 'keep', badge: '', old: 'Defend the Ford', neu: 'Defend the Ford' },
  { state: 'changed', badge: 'stale', old: 'Survive for 15 minutes', neu: 'Survive for 20 minutes' },
  { state: 'new', badge: 'new', old: '', neu: 'Hold the eastern gate until dawn.' },
  { state: 'rem', badge: 'rem', old: 'Find the lost caravan.', neu: '' },
];

const KINDUA = { unit: 'Юніт', abil: 'Здібність', bldg: 'Будівля' };

/* ---------- small render helpers ---------- */
const theme = () => document.body.classList.contains('day') ? 'day' : 'night';
function topbar(ui = 'uk') {
  const t = theme();
  const L = ui === 'en'
    ? { file: 'File', edit: 'Edit', view: 'View', camp: 'Campaign', help: 'Help', save: 'Save campaign' }
    : { file: 'Файл', edit: 'Правка', view: 'Вигляд', camp: 'Кампанія', help: 'Довідка', save: 'Зберегти кампанію' };
  return `<div class="titlebar"><div class="logo">W3</div><span>${PROD} — ${CAMP.file}</span>
    <span class="wc">⚑</span></div>
    <div class="menubar"><span>${L.file}</span><span>${L.edit}</span><span>${L.view}</span><span>${L.camp}</span><span>${L.help}</span>
      <span class="right"><span class="tgls">
        <span class="langsel"><span class="flag" style="background:linear-gradient(#0057b7 50%,#ffd700 50%)"></span>${ui === 'en' ? 'Interface: English' : 'Інтерфейс: Українська'} ▾</span>
        <span class="tgl">${t === 'day' ? '<span class="sun">☀</span> <b>День</b>' : '<span class="moon">☾</span> <b>Ніч</b>'} ▾</span>
      </span></span></div>`;
}
function gameIcon(found, cls, emoji, big) {
  const sz = big ? '' : ' sm';
  if (!found) return `<span class="gic${sz} q" title="іконку не знайдено → знак питання">?</span>`;
  return `<span class="gic${sz} ${cls || ''}">${emoji || ''}</span>`;
}
const speakerIc = (l, big) => l.who ? gameIcon(true, (CAST[l.who] || {}).c, (CAST[l.who] || {}).e, big)
  : `<span class="gic${big ? '' : ' sm'} q" title="нарація без мовця → знак питання">?</span>`;
const audioBtn = a => `<span class="audio"><span class="pl">▶</span>${a}</span>`;

function tlineHTML(l) {
  return `<div class="tline${l.sel ? ' sel' : ''}">
    <div class="who">${speakerIc(l)}<span class="nm">${l.who || '<i>Нарація</i>'}</span></div>
    <div class="col grow"><div class="en">${wc3(l.en)}</div>
      <div class="uk${l.uk ? '' : ' empty'}">${l.uk ? wc3(l.uk) : 'не перекладено'}</div></div>
    ${audioBtn(l.audio)}</div>`;
}
const trigHTML = t => `<div class="trig"><span class="lab">⟐ ${t.trigger}</span><span class="ln"></span><span class="frag">${t.frag}</span></div>`
  + t.lines.map(tlineHTML).join('');
const scriptHTML = () => TRIG.map(trigHTML).join('');

function wtsPickHTML() {
  return `<div class="wtspick">` + WTS.map(w => {
    const p = Math.round(w.done / w.strings * 100);
    return `<div class="wts${w.global ? ' global' : ''}${w.sel ? ' sel' : ''}">
      <span class="ic">${w.global ? '★' : (CAMP.maps.find(m => m.file === w.key) || {}).n || '•'}</span>
      <div class="col grow"><div class="nm">${w.nm}</div><div class="fn mono">${w.fn} · ${w.done}/${w.strings}</div></div>
      <span class="pct">${p}%</span></div>`;
  }).join('') + `</div>`;
}

function objCardHTML(o) {
  const st = { done: 'done', todo: 'todo', stale: 'stale' }[o.st];
  const lab = { done: 'готово', todo: 'нема', stale: 'застаріло' }[o.st];
  return `<div class="ins row" style="gap:12px;align-items:flex-start;margin-bottom:8px">
    ${gameIcon(o.found, o.c, o.e, true)}
    <div class="col grow"><div class="row"><b>${o.uk || o.en}</b><span class="badge ${o.kind}">${KINDUA[o.kind]}</span>
      <span class="grow"></span><span class="badge ${st}">${lab}</span></div>
      <div class="dim" style="font-size:12px;margin-top:2px">${o.en}</div>
      ${o.found ? '' : '<div class="dim" style="font-size:11.5px;color:var(--orange);margin-top:3px">іконку в кампанії не знайдено — показано знак питання</div>'}</div></div>`;
}

function saveModalHTML(on = 0) {
  return `<div class="modal"><div class="sheet">
    <h2>Зберегти переклад</h2><p class="sub">Переклад готовий. Як зберегти італійську версію?</p>
    <div class="omode${on === 0 ? ' on' : ''}"><div class="oi">📦</div><div class="col">
      <div class="ot">Окрема версія — працює на будь-якій локалізації</div>
      <div class="od">Створити окремий файл <b class="mono">ShadowsOfTheNorth_itIT.w3n</b>, англійську всередині замінено. Побачать усі гравці.</div></div></div>
    <div class="omode${on === 1 ? ' on' : ''}"><div class="oi">➕</div><div class="col">
      <div class="ot">Додати локалізацію в наявний файл</div>
      <div class="od">Покласти в <b class="mono">_Locales\\itIT.w3mod\\war3map.wts</b>. <span class="warn">Побачать лише ті, у кого клієнт гри італійською.</span></div></div></div>
    <div class="row" style="margin-top:18px"><span class="dim" style="font-size:12px">✔ перевірки пройдено · атомарний запис</span>
      <span class="grow"></span><button class="btn">Скасувати</button><button class="btn primary">Зберегти</button></div>
  </div></div>`;
}

function lsEditHTML() {
  return `<div class="row" style="gap:16px;align-items:flex-start">
    <div class="col" style="width:420px"><div class="lbl">Загрузочний екран — як у грі</div>
      <div class="ls"><div class="lsimg">🖼</div><div class="lstext">
        <div class="t">${wc3(STR[0][4])}</div><div class="s">Залізний брід, третя ніч облоги.</div></div></div>
      <div class="row" style="margin-top:8px"><button class="btn">Замінити картинку…</button><span class="dim" style="font-size:12px">BLP / TGA / DDS</span></div></div>
    <div class="col grow"><div class="lbl">Заголовок</div><div class="field edit">${wc3raw('Глава друга: Залізний брід')}</div>
      <div class="lbl">Підзаголовок</div><div class="field edit">Залізний брід, третя ніч облоги.<span class="caret"></span></div>
      <div class="lbl">Текст завантаження</div><div class="field src">${wc3raw('Утримайте брід, доки не прибуде |cffffcc00тан|r.')}</div>
      <div class="valid ok" style="margin-top:10px">✔ коди збалансовано · стандартний екран (war3map.w3i)</div></div></div>`;
}

const syncRowsHTML = () => SYNC.map(s => {
  const lab = { stale: 'змінився оригінал', 'new': 'нова', rem: 'видалено' }[s.state] || 'без змін';
  const b = s.badge ? `<span class="badge ${s.badge}">${lab}</span>` : `<span class="badge">без змін</span>`;
  return `<div class="syncrow ${s.state}">${b}<span class="old">${s.old ? plain(s.old) : '—'}</span>
    <span class="arw">→</span><span class="neu">${s.neu ? plain(s.neu) : '<span class="dim">рядок зник</span>'}</span></div>`;
}).join('');

function jsonPanelHTML() {
  return `<div class="jsonbox"><span class="k">"Intro_003"</span>: {
  <span class="k">"trigger"</span>: <span class="s">"Intro Cinematic"</span>,
  <span class="k">"speaker"</span>: <span class="s">"Scout Mira"</span>,
  <span class="k">"en"</span>: <span class="s">"Riders on the north bank! Dozens of them, <span class="ph">{1}</span>Captain<span class="ph">{/1}</span>!"</span>,
  <span class="k">"tr"</span>: <span class="s">"Вершники на північному березі! Їх десятки, <span class="ph">{1}</span>капітане<span class="ph">{/1}</span>!"</span>,
  <span class="k">"hash"</span>: <span class="s">"a4f9…"</span>
}</div>`;
}

function editor2HTML(l) {
  l = l || TRIG[0].lines[2];
  return `<div class="lbl"><span class="badge dlg">Діалог</span><span>⟐ Intro Cinematic</span><span class="grow"></span>
      <span class="dim" style="font-size:12px">прив'язка: тригер (не номер рядка)</span></div>
    <div class="row" style="gap:10px;margin-bottom:8px">${speakerIc(l, true)}<div class="col"><b>${l.who}</b>${audioBtn(l.audio)}</div></div>
    <div class="lbl">Оригінал (English)</div><div class="field src">${wc3raw(l.en)}</div>
    <div class="lbl">Переклад</div><div class="field edit">${wc3raw(l.uk)}<span class="caret"></span></div>
    <div class="lbl">Як у грі</div><div class="preview cine" style="padding:20px 14px"><div class="row" style="align-items:flex-start;gap:12px">
      ${speakerIc(l, true)}<div><div style="color:var(--gold);font-weight:700;margin-bottom:4px">${l.who}</div><div>${wc3(l.uk)}</div></div></div></div>
    <div class="valid ok" style="margin-top:10px">✔ коди збалансовано (|c…|r, |n) — збереження дозволено</div>`;
}
