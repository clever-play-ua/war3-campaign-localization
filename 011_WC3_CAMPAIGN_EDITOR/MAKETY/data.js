// data.js — Rise of the Alliance sample data + render helpers for the SITE-logic mockups (v01..v20, dark only).
const CAMP = { name: "Rise of the Alliance", file: "CSW_Rise_of_the_Alliance.w3n", total: 8964, lang: "English → Українська" };
const CATS = [["missions", "Missions", 5], ["heroes", "Heroes", 24], ["units", "Units", 110],
  ["structures", "Structures", 63], ["artifacts", "Artifacts", 18], ["objects", "Objects", 8], ["other", "Other", 131]];
const CATICON = { missions: "🗺️", heroes: "⚔️", units: "🛡️", structures: "🏛️", artifacts: "🔱", objects: "📦", other: "≡" };

/* --- Warcraft III markup --- */
function wc3(s) {
  const e = String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
  return e.replace(/\|c[0-9a-fA-F]{2}([0-9a-fA-F]{6})(.*?)(\|r|$)/g, '<span class="wc" style="color:#$1">$2</span>').replace(/\|n/g, "<br>");
}
const plain = s => String(s).replace(/\|c[0-9a-fA-F]{8}|\|r/g, "").replace(/\|n/g, " ");
function wc3raw(s) {
  const e = String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
  return e.replace(/(\|c[0-9a-fA-F]{2})([0-9a-fA-F]{6})(.*?)(\|r)/g,
    '<span class="muted mono">$1$2</span><span class="wc" style="color:#$2">$3</span><span class="muted mono">$4</span>').replace(/\|n/g, '<span class="muted mono">|n</span>');
}

/* --- entities per category (fields carry en/tr/status/id) --- */
const ENT = {
  artifacts: [
    { kind: "item", bk: "item", e: "🔱", found: true, title: "Amulet of the Tidemother", sub: "Name, also Tooltip",
      fields: [
        { label: "Name", id: "A01I_amul_name", st: "done", en: "Amulet of the Tidemother", tr: "Амулет Матері Припливів" },
        { label: "Extended Tooltip", id: "A01I_amul_uber", st: "todo",
          en: "|cffffcc00Artifact|r|nGives a permanent 150 bonus to hit points when worn. Also increases the owner's hit point regeneration.", tr: "" }] },
    { kind: "item", bk: "item", e: "📘", found: true, title: "Book of the Tides", sub: "Name, also Tooltip",
      fields: [{ label: "Name", id: "A01I_book_name", st: "done", en: "Book of the Tides", tr: "Книга Припливів" },
        { label: "Tooltip", id: "A01I_book_tip", st: "draft", en: "Teaches a new spell to a Hero.", tr: "Навчає героя нового закляття." }] },
    { kind: "item", bk: "item", e: "", found: false, title: "Tome of the Deep", sub: "Name, also Tooltip",
      fields: [{ label: "Name", id: "A01I_tome_name", st: "stale", en: "Tome of the Deep", tr: "Фоліант Глибин" }] },
  ],
  heroes: [
    { kind: "hero · human", bk: "hero", cls: "human", e: "⚔️", found: true, title: "Anduin Lothar", sub: "Name · Proper Names · Tooltip",
      fields: [{ label: "Name", id: "Hlo_name", st: "done", en: "Anduin Lothar", tr: "Андуїн Лотар" },
        { label: "Proper Names", id: "Hlo_pro", st: "done", en: "Lothar", tr: "Лотар" },
        { label: "Tooltip Extended", id: "Hlo_uber", st: "stale", en: "The Lion of Azeroth, supreme commander of the Alliance armies.", tr: "Лев Азероту, головнокомандувач армій Альянсу." },
        { label: "Hotkey", id: "Hlo_hot", st: "done", en: "L", tr: "L" }] },
    { kind: "hero · human", bk: "hero", cls: "human", e: "✨", found: true, title: "Khadgar", sub: "Name · Tooltip",
      fields: [{ label: "Name", id: "Hkh_name", st: "done", en: "Khadgar", tr: "Кадгар" },
        { label: "Tooltip Extended", id: "Hkh_uber", st: "todo", en: "Archmage of the Kirin Tor, keeper of Medivh's legacy.", tr: "" }] },
    { kind: "hero · human", bk: "hero", cls: "human", e: "🔨", found: true, title: "Uther the Lightbringer", sub: "Name · Tooltip",
      fields: [{ label: "Name", id: "Hut_name", st: "done", en: "Uther the Lightbringer", tr: "Утер Світоносний" }] },
  ],
  units: [
    { kind: "unit · human", bk: "unit", cls: "human", e: "🛡️", found: true, title: "Footman", sub: "Name · Tooltip · Extended",
      fields: [{ label: "Name", id: "hfoo_name", st: "done", en: "Footman", tr: "Піхотинець" },
        { label: "Tooltip", id: "hfoo_tip", st: "done", en: "Train |cffffcc00Footman|r [|cffffcc00F|r]", tr: "Навчити |cffffcc00піхотинця|r [|cffffcc00F|r]" },
        { label: "Extended Tooltip", id: "hfoo_uber", st: "todo", en: "Versatile melee fighter. |cffffcc00Can learn:|r Defend.", tr: "" }] },
    { kind: "unit · human", bk: "unit", cls: "human", e: "🐎", found: true, title: "Knight", sub: "Name · Tooltip",
      fields: [{ label: "Name", id: "hkni_name", st: "done", en: "Knight", tr: "Лицар" }] },
    { kind: "unit · human", bk: "unit", cls: "human", e: "", found: false, title: "Dalaran Arcanist", sub: "Name · Tooltip",
      fields: [{ label: "Name", id: "hdar_name", st: "stale", en: "Dalaran Arcanist", tr: "Чарівник Далару" }] },
  ],
  structures: [
    { kind: "structure · human", bk: "bldg", cls: "human", e: "🏛️", found: true, title: "Town Hall", sub: "Name · Tooltip",
      fields: [{ label: "Name", id: "htow_name", st: "done", en: "Town Hall", tr: "Ратуша" },
        { label: "Tooltip", id: "htow_tip", st: "done", en: "Produces workers and acts as a drop-off point.", tr: "Виробляє робітників і править за місце здавання ресурсів." }] },
    { kind: "structure · human", bk: "bldg", cls: "human", e: "⚔️", found: true, title: "Barracks", sub: "Name · Tooltip",
      fields: [{ label: "Name", id: "hbar_name", st: "todo", en: "Barracks", tr: "" }] },
  ],
  objects: [
    { kind: "object", bk: "item", e: "🛢️", found: true, title: "Barrel", sub: "Name",
      fields: [{ label: "Name", id: "obj_barrel", st: "todo", en: "Barrel", tr: "" }] },
    { kind: "object", bk: "item", e: "📦", found: true, title: "Supply Crate", sub: "Name",
      fields: [{ label: "Name", id: "obj_crate", st: "done", en: "Supply Crate", tr: "Ящик припасів" }] },
  ],
  other: [
    { kind: "screen text", bk: "item", e: "≡", found: true, title: "Victory", sub: "On-screen message",
      fields: [{ label: "Message", id: "oth_vic", st: "done", en: "Mission accomplished!", tr: "Місію виконано!" }] },
    { kind: "screen text", bk: "item", e: "≡", found: true, title: "Hint", sub: "On-screen message",
      fields: [{ label: "Message", id: "oth_hint", st: "draft", en: "|cff999999Hint:|r Towers reveal the area around them.", tr: "|cff999999Порада:|r Башти відкривають місцевість навколо." }] },
  ],
};

/* --- Missions: dialogue scenes (trigger-anchored) + quests --- */
const SCENES = [
  { trigger: "Intro Cinematic", frag: "Southshore · one month after the fall of Stormwind Keep", lines: [
    { who: null, audio: "0:05", st: "done", en: "Southshore, one month after the fall of Stormwind Keep.", tr: "Південний берег, через місяць після падіння фортеці Штормвінд." },
    { who: "Anduin Lothar", cls: "human", e: "⚔️", audio: "0:04", st: "done", en: "A proper landing site.... Are we in Lordaeron?", tr: "Годяще місце для висадки… Ми в Лордероні?" },
    { who: "Khadgar", cls: "human", e: "✨", audio: "0:05", st: "draft", en: "Indeed. The township of Southshore, between |cffffcc00Dalaran|r and |cffffcc00Alterac|r.", tr: "Саме так. Містечко Південний берег, між |cffffcc00Даларом|r та |cffffcc00Альтераком|r." },
    { who: "Anduin Lothar", cls: "human", e: "⚔️", audio: "0:08", st: "todo", en: "Thank you, Mayor Marcus. I understand you can't spare much, but we are grateful for any aid.", tr: "" },
    { who: "Mayor Marcus", cls: "neutral", e: "🎩", audio: "0:09", st: "todo", en: "Of course, Lord Lothar. We wouldn't let women and children starve.", tr: "" },
  ] },
  { trigger: "Victory", frag: "On defeating the raiders", lines: [
    { who: "Khadgar", cls: "human", e: "✨", audio: "0:04", st: "done", en: "The coast is clear. Southshore is safe — for now.", tr: "Узбережжя вільне. Південний берег у безпеці — наразі." },
  ] },
];
const QUESTS = [
  { main: true, title: "Establish a Base", desc: "Build a |cffffcc00Town Hall|r and train enough workers to gather resources.",
    reqs: ["Build a Town Hall", "Gather 500 gold"], tt: "Заснувати базу", td: "done", tr_reqs: ["Збудувати ратушу", "Зібрати 500 золота"] },
  { main: false, title: "The Lost Caravan", desc: "Find the caravan hidden in the |cff00ff00Eastern Woods|r.",
    reqs: ["Find the caravan"], tt: "", td: "todo", tr_reqs: [""] },
];

/* --- helpers --- */
const ST = { done: ["done", "готово"], draft: ["draft", "чернетка"], todo: ["todo", "нема"], stale: ["stale", "застаріло"] };
const label = (n, name) => document.body.insertAdjacentHTML("beforeend", `<div class="vlabel">Варіант ${n}: ${name}</div>`);

function titlebar() {
  return `<div class="titlebar"><div class="logo">W3</div><span>Easy WC3 Localizations — ${CAMP.file}</span>
    <span class="right"><span class="pill"><span class="flag"></span>${CAMP.lang}</span>
      <span class="pill">☾ Темна</span><button class="btn" id="ids">Show IDs</button></span></div>`;
}
function header(active) {
  return `<header><p class="eyebrow">Custom campaign · ${CAMP.lang}</p><h1>${CAMP.name}</h1>
    <p class="meta">Every string of the campaign sorted by where it appears: the missions with their dialogue, quests and
    on-screen texts, and the campaign's heroes, units, structures, items and objects. ${CAMP.total} strings in total.</p>
    ${tabbar(active)}</header>`;
}
const tabbar = active => `<div class="tabs">` + CATS.map(([k, n, c]) =>
  `<button class="tab${k === active ? " on" : ""}">${n} <b>${c}</b></button>`).join("") + `</div>`;
const catrail = active => `<div class="catrail col">` + CATS.map(([k, n, c]) =>
  `<div class="cat${k === active ? " on" : ""}"><span>${CATICON[k]}</span><span>${n}</span><span class="n">${c}</span></div>`).join("") + `</div>`;
function topCompact(active) {
  return titlebar() + `<div style="padding:12px 24px 0"><div class="row"><h1 style="font-size:24px;margin:0">${CAMP.name}</h1>
    <span class="grow"></span><span class="muted mono" style="font-size:13px">${CAMP.total} strings</span></div>${tabbar(active)}</div>`;
}
const MH = "calc(900px - 34px - 86px)";   // height under the compact top

function iconHTML(e, size) {
  const s = size ? " " + size : "";
  if (!e.found) return `<span class="icon${s} q" title="іконку не знайдено">?</span>`;
  return `<span class="icon${s} ${e.bk || ""}">${e.e || ""}</span>`;
}
const stBadge = st => `<span class="badge st-${st}">${ST[st][1]}</span>`;
const stDot = st => `<span class="dot ${st}"></span>`;

function fieldHTML(f, edit) {
  return `<div class="fld"><div class="flabel">${stDot(f.st)}${f.label}</div>
    <div class="col"><p class="fen">${wc3raw(f.en)}</p>
      <div class="ftr${edit ? " edit" : ""}${f.tr ? "" : " empty"}">${f.tr ? wc3raw(f.tr) : "не перекладено"}${edit ? '<span class="caret"></span>' : ""}</div>
      <div class="ids">id: ${f.id} · anchor: object field</div></div></div>`;
}
function entityCard(e, editIdx) {
  return `<div class="card"><div class="card-head">${iconHTML(e, "lg")}
    <div><span class="badge">${e.kind}</span><h3 class="name ${e.cls || ""}">${e.title}</h3><p class="sub">${e.sub}</p></div></div>
    <div class="texts"><div class="sec-h">Texts</div>${e.fields.map((f, i) => fieldHTML(f, i === editIdx)).join("")}</div></div>`;
}
function entityRow(e, on) {
  const done = e.fields.filter(f => f.st === "done").length, p = Math.round(done / e.fields.length * 100);
  return `<div class="erow${on ? " on" : ""}">${iconHTML(e, "sm")}
    <div class="col grow"><div class="t name ${e.cls || ""}">${e.title}</div><div class="f">${e.fields.length} текст(ів)</div></div>
    <div class="bar" style="width:70px"><i style="width:${p}%"></i></div><span class="pct">${p}%</span></div>`;
}
function gcard(e) {
  const done = e.fields.filter(f => f.st === "done").length, p = Math.round(done / e.fields.length * 100);
  return `<div class="gcard">${iconHTML(e)}<div class="col grow"><div class="name ${e.cls || ""}" style="font-family:'Alegreya SC',Georgia,serif;font-variant-caps:all-small-caps;font-size:19px">${e.title}</div>
    <div class="f muted" style="font-size:12px">${e.kind}</div><div class="bar" style="margin-top:8px"><i style="width:${p}%"></i></div></div></div>`;
}

function lineHTML(l) {
  const ic = l.who ? `<span class="icon ${l.cls === "neutral" ? "" : "hero"}">${l.e}</span>` : `<span class="icon q">?</span>`;
  return `<div class="line">${ic}
    <div class="col"><div class="nm name ${l.cls || "muted"}">${l.who || "Narration"}</div>
      <p class="text" style="margin:0 0 6px">${wc3(l.en)}</p>
      <div class="ftr${l.tr ? "" : " empty"}" style="margin-top:2px">${l.tr ? wc3(l.tr) : "не перекладено"}</div>
      <div class="ids">anchor: trigger «${SCENES[0].trigger}»</div></div>
    <span class="audio"><span class="pl">▶</span>${l.audio}</span></div>`;
}
const sceneHTML = s => `<div class="scene"><div class="scene-head">⟐ ${s.trigger} <code>${s.frag}</code></div>
  <div class="lines">${s.lines.map(lineHTML).join("")}</div></div>`;

function questCard(q) {
  return `<div class="card"><div class="card-head">${iconHTML({ found: true, bk: "", e: "📜" }, "lg")}
    <div><span class="badge ${q.main ? "main" : ""}">${q.main ? "Main Quest" : "Optional Quest"}</span>
      <h3>${q.title}</h3></div></div>
    <div class="texts"><div class="fld"><div class="flabel">${stDot(q.td)}Title</div>
      <div class="col"><p class="fen">${q.title}</p><div class="ftr${q.tt ? "" : " empty"}">${q.tt || "не перекладено"}</div></div></div>
      <div class="fld"><div class="flabel">${stDot(q.td)}Description</div>
      <div class="col"><p class="fen">${wc3(q.desc)}</p><div class="ftr empty">не перекладено</div></div></div>
      <div class="fld"><div class="flabel">Requirements</div><div class="col">${q.reqs.map((r, i) =>
        `<p class="fen" style="margin:0 0 4px">– ${r}</p><div class="ftr${q.tr_reqs[i] ? "" : " empty"}" style="margin-bottom:8px">${q.tr_reqs[i] || "не перекладено"}</div>`).join("")}</div></div></div></div>`;
}
