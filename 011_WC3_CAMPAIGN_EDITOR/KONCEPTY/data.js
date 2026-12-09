// one invented custom campaign for all ten concepts, so they differ only in layout
const CAMP = {
  name: 'Тіні Півночі', en: 'Shadows of the North', letter: 'Т',
  file: 'ShadowsOfTheNorth.w3n', path: 'D:\\Games\\Warcraft III\\Campaigns\\ShadowsOfTheNorth.w3n',
  lang: 'English → Українська', strings: 1776, done: 742,
  own: { title: 'Сама кампанія', file: 'war3campaign.wts', strings: 24, done: 24 },
  maps: [
    { n: 'П', title: 'Пролог: Попіл над перевалом', file: 'Prologue.w3x', strings: 142, done: 142 },
    { n: 'I', title: 'Глава 1: Сніги Дарголу', file: 'Chapter01.w3x', strings: 386, done: 278 },
    { n: 'II', title: 'Глава 2: Залізний брід', file: 'Chapter02.w3x', strings: 412, done: 165, sel: true },
    { n: '♫', title: 'Інтерлюдія: Вогні на пагорбах', file: 'Interlude.w3x', strings: 38, done: 38 },
    { n: 'III', title: 'Глава 3: Голос із криги', file: 'Chapter03.w3x', strings: 298, done: 95 },
    { n: 'IV', title: 'Глава 4: Остання варта', file: 'Chapter04.w3x', strings: 455, done: 0 },
    { n: 'Е', title: 'Епілог', file: 'Epilogue.w3x', strings: 21, done: 0 },
  ],
};
const MAP = CAMP.maps[2];
const pct = m => Math.round(m.done / m.strings * 100);

const KIND = { map: 'Карта', quest: 'Завдання', dlg: 'Діалог', unit: 'Юніт', abil: 'Здібність', hint: 'Підказка' };
// [id, kind, where, original, translation, status]
const STR = [
  [1, 'map', 'Назва карти', 'Chapter Two: The Iron Ford', 'Глава друга: Залізний брід', 'done'],
  [2, 'map', 'Опис карти', 'Hold the ford until the |cffffcc00Thane|r arrives.', 'Утримайте брід, доки не прибуде |cffffcc00тан|r.', 'done'],
  [14, 'quest', 'Завдання: головне', 'Defend the Ford', 'Оборонити брід', 'done'],
  [15, 'quest', 'Завдання: опис', '- Survive for 15 minutes|n- Keep |cffffcc00Captain Haldrin|r alive', '- Протримайтеся 15 хвилин|n- Збережіть життя |cffffcc00капітанові Гальдріну|r', 'done'],
  [16, 'quest', 'Завдання: додаткове', 'Optional: The Lost Scouts', 'Додатково: Зниклі розвідники', 'done'],
  [17, 'quest', 'Завдання: опис', 'Find the three scouts hidden in the |cff00ff00Whispering Woods|r.', '', 'todo'],
  [31, 'dlg', 'Тригер «Intro Cinematic»', 'The river is our wall tonight. If it falls, Dun Varrok falls with it.', 'Сьогодні ріка є нашою стіною. Якщо впаде вона, впаде й Дун-Варрок.', 'done'],
  [32, 'dlg', 'Ім\'я мовця', 'Captain Haldrin', 'Капітан Гальдрін', 'done'],
  [33, 'dlg', 'Тригер «Intro Cinematic»', 'Riders on the north bank! Dozens of them, |cffffcc00Captain|r!', 'Вершники на північному березі! Їх десятки, |cffffcc00капітане|r!', 'draft'],
  [34, 'dlg', 'Тригер «Intro Cinematic»', 'Then we light the beacons. Every last one.', '', 'todo'],
  [35, 'dlg', 'Ім\'я мовця', 'Scout Mira', 'Розвідниця Міра', 'done'],
  [58, 'unit', 'Юніт h001: назва', 'Ford Defender', 'Захисник броду', 'done'],
  [59, 'unit', 'Юніт h001: підказка', 'Train a |cffffcc00Ford Defender|r [|cffffcc00D|r]', 'Навчити |cffffcc00захисника броду|r [|cffffcc00З|r]', 'warn'],
  [60, 'unit', 'Юніт h001: опис', 'Sturdy infantry trained to hold river crossings.|n|cffffcc00Can learn:|r Shield Wall.', '', 'todo'],
  [77, 'abil', 'Здібність A00Q: назва', 'Shield Wall', 'Стіна щитів', 'done'],
  [78, 'abil', 'Здібність A00Q: опис', 'Increases armor of nearby allies by |cff00ff003|r.', 'Збільшує броню союзників поряд на |cff00ff003|r.', 'done'],
  [90, 'hint', 'Тригер «Hints»', '|cff999999Hint:|r Beacons reveal the area around them.', '', 'todo'],
  [91, 'hint', 'Тригер «Hints»', '|cff999999Hint:|r Rangers deal bonus damage to riders.', '', 'todo'],
];
const SEL = 33;
const selStr = () => STR.find(s => s[0] === SEL);

/** Warcraft III text: |cAARRGGBB ... |r colours, |n new line */
function wc3(s) {
  const esc = s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
  return esc.replace(/\|c[0-9a-fA-F]{2}([0-9a-fA-F]{6})(.*?)(\|r|$)/g, '<span style="color:#$1">$2</span>').replace(/\|n/g, '<br>');
}
/** the same text with the codes visible but dimmed (for the editor field) */
function wc3raw(s) {
  const esc = s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
  return esc.replace(/(\|c[0-9a-fA-F]{2}([0-9a-fA-F]{6}))(.*?)(\|r)/g, '<span class="dim code">$1</span><span style="color:#$2">$3</span><span class="dim code">$4</span>')
    .replace(/\|n/g, '<span class="dim code">|n</span>');
}
const plain = s => s.replace(/\|c[0-9a-fA-F]{8}|\|r/g, '').replace(/\|n/g, ' ');

function missionHTML(m, o = {}) {
  const p = pct(m);
  return `<div class="mission${m.sel ? ' sel' : ''}"><div class="num">${m.n}</div>
    <div class="col grow"><div class="t">${m.title}</div>${o.file === false ? '' : `<div class="f mono">${m.file} · ${m.strings} рядків</div>`}
    ${o.bar === false ? '' : `<div class="bar" style="margin-top:5px"><i style="width:${p}%"></i></div>`}</div>
    ${o.pct === false ? '' : `<div class="pct">${p}%</div>`}</div>`;
}
function missionsHTML(o = {}) {
  const own = { ...CAMP.own, n: '★' };
  return (o.own === false ? '' : missionHTML(own, o)) + CAMP.maps.map(m => missionHTML(m, o)).join('');
}
function strRowHTML(s, o = {}) {
  const [id, kind, , en, uk, st] = s;
  return `<div class="srow${id === SEL ? ' sel' : ''}"><span class="dot ${st === 'warn' ? 'warn' : st}"></span>
    <span class="id">STRING ${id}</span>${o.kind === false ? '' : `<span class="badge ${kind}">${KIND[kind]}</span>`}
    <span class="txt">${plain(en)}</span>${o.tr === false ? '' : `<span class="tr${uk ? '' : ' empty'}">${uk ? plain(uk) : 'не перекладено'}</span>`}</div>`;
}
const stringsHTML = (o = {}) => STR.map(s => strRowHTML(s, o)).join('');

function editorHTML(o = {}) {
  const s = selStr();
  return `<div class="lbl"><span class="badge dlg">Діалог</span><span>${s[2]}</span><span class="grow"></span>
      <span class="mono" style="color:var(--blue)">STRING ${s[0]}</span></div>
    <div class="lbl">Оригінал (English)</div><div class="field src">${wc3raw(s[3])}</div>
    <div class="lbl">Переклад <span class="grow"></span><span class="dim">|c колір ▾</span><span class="dim">|n рядок</span></div>
    <div class="field edit">${wc3raw(s[4])}<span class="caret"></span></div>
    ${o.preview === false ? '' : `<div class="lbl">Як у грі</div>${dialoguePreview()}`}`;
}
function dialoguePreview() {
  const s = selStr();
  return `<div class="preview cine" style="padding:26px 14px"><div class="row" style="align-items:flex-start;gap:12px">
    <div class="portrait">♞</div><div><div style="color:var(--gold);font-weight:700;margin-bottom:4px">Розвідниця Міра</div>
    <div>${wc3(s[4])}</div></div></div></div>`;
}
function questPreview() {
  return `<div class="questlog"><div class="qt">Оборонити брід</div><div style="color:#ddd;font-size:13px;line-height:1.5">${wc3(STR[3][4])}</div></div>`;
}
function tooltipPreview() {
  return `<div class="tooltip">${wc3(STR[12][4])}<div style="color:#ccc;margin-top:4px;font-size:12px">${wc3(STR[13][3])}</div></div>`;
}
const counts = () => ({ done: STR.filter(s => s[5] === 'done').length, todo: STR.filter(s => s[5] === 'todo').length });

const TITLE = `<div class="titlebar"><div class="logo">W3</div><span>${CAMP.path} › ${MAP.file} — WC3 Campaign Translator</span></div>`;
const MENU = `<div class="menubar"><span>Файл</span><span>Правка</span><span>Вигляд</span><span>Кампанія</span><span>Про програму</span>
  <span class="right">English → Українська · Темна тема ▾</span></div>`;
function label(n, name) { document.body.insertAdjacentHTML('beforeend', `<div class="vlabel">Варіант ${n}: ${name}</div>`); }
