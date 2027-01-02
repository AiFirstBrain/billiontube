/* BillionTube front end: one static page, no framework, no tracking.
   Data: /data/catalog.json, rebuilt several times a day and holding only the last 30 days.
   What you save, follow and watch lives in localStorage only. */
(() => {
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const CFG = window.BT_CONFIG || {};
const DAY = 864e5;
const main = $("#main");
const plural = (n, w) => `${n.toLocaleString()} ${w}${n === 1 ? "" : "s"}`;

/* ---------- icons ---------- */
const icon = d => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const I = {
  latest: icon('<path d="M4 20v-7M9.3 20v-4M14.7 20V9M20 20V4"/>'),
  shorts: icon('<rect x="6" y="3" width="12" height="18" rx="2.5"/><path d="M10.5 9.2l4 2.8-4 2.8z" fill="currentColor"/>'),
  find: icon('<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/>'),
  people: icon('<circle cx="9" cy="8" r="3.6"/><path d="M2.5 20c.6-4 3.1-6 6.500-6s5.900 2 6.500 6M16 4.700a3.600 3.600 0 010 6.600M18 14.300c2 .8 3.200 2.700 3.500 5.700"/>'),
  save: icon('<path d="M6 3.500h12v17l-6-4.600-6 4.600z"/>'),
  back: icon('<path d="M15 4l-8 8 8 8"/>'),
  close: icon('<path d="M5 5l14 14M19 5L5 19"/>'),
  share: icon('<path d="M12 15V3.500M7.500 7.500L12 3l4.500 4.500M5 12.500V20h14v-7.500"/>'),
  out: icon('<path d="M9 5H5v14h14v-4M13 4h7v7M20 4l-9 9"/>'),
  sound: icon('<path d="M4 9.500v5h3.500L12 18.500v-13L7.500 9.500zM15.500 9a4.200 4.200 0 010 6M18 6.500a7.800 7.800 0 010 11"/>'),
  mute: icon('<path d="M4 9.500v5h3.500L12 18.500v-13L7.500 9.500zM16 9.500l5 5M21 9.500l-5 5"/>'),
  up: icon('<path d="M5 15l7-7 7 7"/>'), down: icon('<path d="M5 9l7 7 7-7"/>'),
  pause: icon('<path d="M8.500 5v14M15.500 5v14" stroke-width="4"/>'),
};

/* ---------- local storage (never leaves the browser) ---------- */
const LS = {
  get(k, d) { try { const v = localStorage.getItem("bt:" + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem("bt:" + k, JSON.stringify(v)); } catch {} },
};
// Saved items keep their own title, because the catalog forgets a video after 30 days: {id: {t, c, n, d, s}}
let saved = LS.get("saved", null);
if (!saved) { saved = {}; for (const id of [...LS.get("later", []), ...LS.get("liked", [])]) saved[id] = {}; }   // from the old Like / Watch later lists
let watched = new Map(LS.get("history", []));          // id -> time
const follow = new Set(LS.get("follow", []));
const settings = Object.assign({ theme2: "auto", hideWatched: false, sort: "new" }, LS.get("settings", {}));
if (!["new", "top", "trend"].includes(settings.sort)) settings.sort = "new";
const keepSaved = () => LS.set("saved", saved), keepFollow = () => LS.set("follow", [...follow]), keepSettings = () => LS.set("settings", settings);
function markWatched(id) {
  watched.delete(id); watched.set(id, Date.now());
  if (watched.size > 500) watched = new Map([...watched].slice(-500));
  LS.set("history", [...watched]);
}
const applyTheme = () => {
  document.documentElement.dataset.theme = settings.theme2;
  const dark = settings.theme2 === "dark" || (settings.theme2 === "auto" && matchMedia("(prefers-color-scheme:dark)").matches);
  $('meta[name="theme-color"]').content = dark ? "#0c1915" : "#edf3ec";
};
applyTheme();
matchMedia("(prefers-color-scheme:dark)").addEventListener?.("change", applyTheme);

/* ---------- data ---------- */
let C = null, V = [], P = {}, S = [], byId = new Map(), bySlug = new Map(), shortById = new Map();
async function fetchCatalog() {
  const r = await fetch("/data/catalog.json", { cache: "no-cache" });
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}
const strip = s => " " + s.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^\p{L}\p{M}\p{N}]+/gu, " ");   // " word word", so " ai" only matches the start of a word
function useCatalog(c) {
  C = c; P = c.people;
  // the 30-day rule also runs here, so a page left open or a late update can never show anything older
  const oldest = Date.now() - (c.window || 30) * DAY;
  const fresh = x => { x._ts = Date.parse(x.u); x.p = x.p.filter(q => P[q]); return x._ts >= oldest && x.p.length; };
  V = c.videos.filter(fresh); S = (c.shorts || []).filter(fresh);
  byId = new Map(V.map(v => [v.i, v])); shortById = new Map(S.map(x => [x.i, x]));
  bySlug = new Map();
  for (const [q, p] of Object.entries(P)) { p.q = q; p.vs = []; p.ss = []; p._k = strip(p.n); bySlug.set(p.s, p); }
  for (const v of V) { v.p.forEach(q => P[q].vs.push(v)); v._k = strip([v.t, v.c, ...v.p.map(q => P[q].n)].join(" ")); v._x = strip(v.x || "") + " " + strip(v.p.map(q => P[q].d + " " + P[q].ind).join(" ")); }
  for (const x of S) { x.p.forEach(q => P[q].ss.push(x)); x._k = strip([x.t, x.c, ...x.p.map(q => P[q].n)].join(" ")); }
}
const active = () => Object.values(P).filter(p => p.vs.length || p.ss.length);
const lastSeen = p => Math.max(0, ...p.vs.map(v => v._ts), ...p.ss.map(x => x._ts));

/* ---------- formatting ---------- */
const fmtClock = s => { const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = String(s % 60).padStart(2, "0"); return h ? `${h}:${String(m).padStart(2, "0")}:${x}` : `${m}:${x}`; };
const short = (n, d) => (n / d).toFixed(n / d < 10 ? 1 : 0).replace(/\.0$/, "");
const fmtN = n => n >= 1e9 ? short(n, 1e9) + "B" : n >= 1e6 ? short(n, 1e6) + "M" : n >= 1e3 ? short(n, 1e3) + "K" : String(n);
const views = n => `${fmtN(n)} ${n === 1 ? "view" : "views"}`;
const worth = n => n ? "$" + (n >= 1e9 ? short(n, 1e9) + "B" : fmtN(n)) : "";
function ago(t) {
  const m = Math.max(0, (Date.now() - t) / 6e4);
  if (m < 1) return "just now";
  if (m < 60) return plural(Math.floor(m), "minute") + " ago";
  if (m < 1440) return plural(Math.floor(m / 60), "hour") + " ago";
  return plural(Math.floor(m / 1440), "day") + " ago";
}
const startOfDay = t => { const d = new Date(t); d.setHours(0, 0, 0, 0); return d.getTime(); };
const daysBack = t => Math.round((startOfDay(Date.now()) - startOfDay(t)) / DAY);
const MONTHS = ["January","February","March","April","May","June","July","August","September","October","November","December"];
const WEEK = ["Sunday","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"];
const dateOf = t => { const d = new Date(t); return `${d.getDate()} ${MONTHS[d.getMonth()]}`; };
const dayName = t => { const b = daysBack(t); return b <= 0 ? "Today" : b === 1 ? "Yesterday" : WEEK[new Date(t).getDay()]; };
const names = ps => ps.length < 2 ? ps.join("") : ps.slice(0, -1).join(", ") + " and " + ps[ps.length - 1];
const TYPES = { podcast:"Podcasts", interview:"Interviews", keynote:"Keynotes", lecture:"Talks", panel:"Panels", shareholder:"Shareholder meetings", testimony:"Testimony" };

/* ---------- pictures: YouTube answers a missing size with a small grey tile, not an error, so check the size ---------- */
const pic = (id, sizes, eager) => `<img src="https://i.ytimg.com/vi/${id}/${sizes[0]}.jpg" data-alt="${sizes.slice(1).join(" ")}" data-vid="${id}" alt="" ${eager ? 'fetchpriority="high"' : 'loading="lazy"'} decoding="async">`;
const WIDE = ["hq720", "mqdefault"], TALL = ["oar2", "oardefault", "hqdefault"];
function nextSize(im) { const a = (im.dataset.alt || "").split(" ").filter(Boolean); if (!a.length) return; im.dataset.alt = a.slice(1).join(" "); im.src = `https://i.ytimg.com/vi/${im.dataset.vid}/${a[0]}.jpg`; }
document.addEventListener("load", e => { const im = e.target; if (im.tagName === "IMG" && im.dataset.vid && im.naturalWidth <= 120) nextSize(im); }, true);
document.addEventListener("error", e => { if (e.target.tagName === "IMG" && e.target.dataset.vid) nextSize(e.target); }, true);

/* ---------- rosette: an engraved pattern for each person, like the ones on banknotes (drawn from their ID) ---------- */
function rosette(p) {
  const n = parseInt(p.q.slice(1), 10) || 7, k = 5 + n % 7, k2 = 9 + (n >> 3) % 8, a = .1 + (n >> 5) % 5 * .022, out = [];
  for (let r = 0; r < 3; r++) {
    let d = "";
    for (let i = 0; i <= 120; i++) {
      const t = i / 120 * Math.PI * 2, R = 38 * (1 + a * Math.sin(k * t + r * 2.1) + .06 * Math.cos(k2 * t - r * 2.1));
      d += (i ? "L" : "M") + (50 + R * Math.cos(t)).toFixed(1) + " " + (50 + R * Math.sin(t)).toFixed(1);
    }
    out.push(d + "Z");
  }
  const ini = p.n.split(/\s+/).filter(Boolean); 
  return `<span class="ros" aria-hidden="true"><svg viewBox="0 0 100 100" fill="none" stroke="currentColor" stroke-width="1.300">${out.map(d => `<path d="${d}"/>`).join("")}</svg><span>${esc((ini[0][0] + (ini.length > 1 ? ini[ini.length - 1][0] : "")).toUpperCase())}</span></span>`;
}

/* ---------- search: instant, on the device ---------- */
function find(q) {
  const terms = strip(q).split(/\s+/).filter(Boolean);
  if (!terms.length) return { people: [], videos: [], shorts: [] };
  const all = k => terms.every(t => k.includes(" " + t));
  const people = active().filter(p => all(p._k)).sort((a, b) => lastSeen(b) - lastSeen(a));
  const videos = V.map(v => [v, all(v._k) ? 2 : all(v._k + " " + v._x) ? 1 : 0]).filter(x => x[1]).sort((a, b) => b[1] - a[1] || b[0]._ts - a[0]._ts).map(x => x[0]);
  return { people, videos, shorts: S.filter(x => all(x._k)) };
}
/* Search by meaning: the same MiniLM model the pipeline used, run in the browser. ~23 MB, so only when asked for. */
let meaning = null;
async function byMeaning(q) {
  meaning = meaning || (async () => {
    const [b, ids] = await Promise.all([fetch("/data/emb.bin").then(r => r.arrayBuffer()), fetch("/data/emb_ids.json").then(r => r.json())]);
    const { pipeline, env } = await import("https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.3.3");
    env.allowLocalModels = false;
    return { emb: new Int8Array(b), ids, run: await pipeline("feature-extraction", C.model, { dtype: "q8" }) };
  })();
  const m = await meaning.catch(e => { meaning = null; throw e; });
  const qv = (await m.run(q, { pooling: "mean", normalize: true })).data, D = qv.length;
  return m.ids.map((id, i) => { let d = 0; for (let j = 0; j < D; j++) d += qv[j] * m.emb[i * D + j]; return [byId.get(id), d / 127]; })
    .filter(x => x[0] && x[1] > .18).sort((a, b) => b[1] - a[1]).slice(0, 12).map(x => x[0]);
}

/* ---------- pieces ---------- */
const who = (v, link = true) => names(v.p.map(q => link ? `<a href="/p/${P[q].s}/" data-link>${esc(P[q].n)}</a>` : esc(P[q].n)));
const saveBtn = id => `<button class="keep ${saved[id] ? "on" : ""}" data-save="${id}" aria-pressed="${!!saved[id]}" aria-label="Save">${I.save}</button>`;
function card(v, lead = false, eager = false) {
  const isNew = Date.now() - v._ts < DAY;
  return `<article class="v ${lead ? "lead" : ""} ${watched.has(v.i) ? "seen" : ""}" data-id="${v.i}">
    <a class="pic" href="/watch/${v.i}/" data-link tabindex="-1" aria-hidden="true">${pic(v.i, WIDE, eager)}<span class="len">${fmtClock(v.d)}</span></a>
    <div class="txt"><p class="by">${who(v)}</p><h3><a href="/watch/${v.i}/" data-link>${esc(v.t)}</a></h3>
      <p class="meta"><span>${esc(v.c)}</span>${v.v ? `<span>${views(v.v)}</span>` : ""}<span class="${isNew ? "new" : ""}">${ago(v._ts)}</span></p>${v.x ? `<p class="more">${esc(v.x)}</p>` : ""}${saveBtn(v.i)}</div></article>`;
}
const scard = x => `<a class="s" href="/shorts?s=${x.i}" data-link><span class="pic">${pic(x.i, TALL)}<span class="len">${fmtClock(x.d)}</span></span><b>${who(x, false)}</b><span class="t">${esc(x.t)}</span></a>`;
const shelf = (list, title, more) => list.length ? `<section class="shelf"><div class="shelf-h"><h2>${title}</h2><a href="${more}" data-link>Watch all</a></div><div class="row">${list.map(scard).join("")}</div></section>` : "";
const list = (vs, lead = false) => `<div class="list">${vs.map((v, i) => card(v, lead && i === 0)).join("")}</div>`;
const empty = (title, text, btn = "") => `<div class="none-yet"><b>${title}</b>${text}${btn ? `<br>${btn}` : ""}</div>`;
const footer = () => `<footer><nav><a href="/about" data-link>About</a><a href="/digests/">Weekly digests</a><a href="https://github.com/AiFirstBrain/billiontube" target="_blank" rel="noopener">Code and data</a></nav>
  BillionTube lists public YouTube videos in which current or former US-dollar billionaires speak. It is not affiliated with YouTube or anyone shown. Net worth figures are estimates from the sources cited.</footer>`;
const signup = () => CFG.newsletterEmbed ? `<section class="signup"><iframe src="${esc(CFG.newsletterEmbed)}" title="Newsletter signup" loading="lazy"></iframe></section>` : "";
function folk(ps) {
  return `<div class="folk">${ps.map(p => `<a href="/p/${p.s}/" data-link>${rosette(p)}<span><b>${esc(p.n)}</b><span class="d">${esc(p.d || p.ind || "")}</span></span>
    <span class="k"><strong>${worth(p.nw)}</strong>${[p.vs.length ? plural(p.vs.length, "video") : "", p.ss.length ? plural(p.ss.length, "Short") : ""].filter(Boolean)[0]}</span></a>`).join("")}</div>`;
}

/* ---------- home ---------- */
const readQ = () => new URLSearchParams(location.search);
const FILTERS = {
  follow: ["Following", v => v.p.some(q => follow.has(q))],
  ...Object.fromEntries(Object.entries(TYPES).map(([k, n]) => [k, [n, v => v.ty === k]])),
  hi: ["Hindi", v => v.la === "hi"],
  long: ["Over an hour", v => v.d >= 3600],
  quick: ["Under 15 min", v => v.d < 900],
};
function opening() {
  const ps = active().filter(p => p.vs.length).sort((a, b) => Math.max(...b.vs.map(v => v.b)) - Math.max(...a.vs.map(v => v.b)));
  const top = ps.slice(0, 3).map(p => `<a href="/p/${p.s}/" data-link>${esc(p.n)}</a>`), rest = ps.length - top.length;
  if (!ps.length) return "";
  return `<h1 class="said">${names(rest > 0 ? [...top, `<a href="/people" data-link>${rest} other billionaire${rest > 1 ? "s" : ""}</a>`] : top)} spoke in the last 30 days.</h1>`;
}
function updatedLine() {
  const t = Date.parse(C.gen), late = Date.now() - t > 12 * 36e5;
  return `<span class="${late ? "late" : ""}">Updated ${ago(t)}${late ? ", later than usual" : ""}.</span>`;
}
let days = [];       // [{t, el, n}] oldest first
function home() {
  const q = readQ(), f = FILTERS[q.get("show")] ? q.get("show") : "", sort = q.get("sort") || settings.sort;
  let vs = V.filter(v => (!f || FILTERS[f][1](v)) && !(settings.hideWatched && watched.has(v.i)));
  const chips = Object.entries(FILTERS).map(([k, [n, ok]]) => [k, n, V.filter(ok).length]).filter(x => x[2] || x[0] === f);
  const head = `${opening()}<p class="fact">${plural(V.length, "video")} and ${plural(S.length, "Short")}, each gone 30 days after it came out. ${updatedLine()}</p>`;
  const tools = `<div class="tools"><select class="pick" data-sort aria-label="Order">${[["new", "Newest"], ["top", "Top"], ["trend", "Trending"]].map(([a, b]) => `<option value="${a}" ${a === sort ? "selected" : ""}>${b}</option>`).join("")}</select>
    <button class="chip ${f ? "" : "on"}" data-show="">All</button>${chips.map(([k, n, c]) => `<button class="chip ${f === k ? "on" : ""}" data-show="${k}">${n}<small>${c}</small></button>`).join("")}</div>`;
  const shorts = f ? "" : shelf(S.slice(0, 14), "Shorts", "/shorts");
  let body;
  if (!vs.length) body = empty(f === "follow" ? "Nobody you follow has spoken yet" : "No videos here right now", f === "follow" ? "Follow people from their page and their new videos collect here." : settings.hideWatched ? "You have watched everything in this view." : "New ones are added several times a day.", `<button class="btn" data-show="">Show all videos</button>`);
  else if (sort === "new") {
    const groups = new Map();
    vs.slice().sort((a, b) => b._ts - a._ts).forEach(v => { const k = startOfDay(v._ts); groups.has(k) ? groups.get(k).push(v) : groups.set(k, [v]); });
    let i = 0;
    body = [...groups].map(([t, g]) => {
      g.sort((a, b) => b.b - a.b);
      return `<section class="day" data-day="${t}"><h2>${dayName(t)}<span>${dateOf(t)}</span></h2><div class="list">${g.map((v, j) => card(v, j === 0, i === 0 && j === 0)).join("")}</div></section>${i++ === 1 ? shorts : ""}`;
    }).join("") + (groups.size < 2 ? shorts : "");
  } else {
    vs.sort(sort === "trend" ? (a, b) => b.tr - a.tr : (a, b) => b.b - a.b);
    body = `<section class="day flat" style="display:block"><div class="list">${vs.map((v, i) => card(v, i === 0, i === 0)).join("")}</div></section>${shorts}`;
  }
  main.innerHTML = `${head}${sort === "new" && vs.length ? stripHtml(vs) : ""}${tools}<div id="feed">${body}</div>${vs.length ? `<p class="end">That's everything. Older videos drop off after 30 days, and new ones arrive several times a day.</p>` : ""}${signup()}${footer()}`;
  document.title = "BillionTube: what billionaires said in the last 30 days";
  days = $$(".day[data-day]").map(el => ({ t: +el.dataset.day, el })).reverse();
  if ($("#strip")) bindStrip();
}

/* ---------- the 30-day slider ---------- */
const bar = t => Math.max(0, Math.min(29, daysBack(t)));     // which bar a time belongs to; 0 = today
function stripHtml(vs) {
  const today = startOfDay(Date.now()), n = Array(30).fill(0);
  vs.forEach(v => { n[29 - bar(v._ts)]++; });
  const max = Math.max(...n, 1);
  return `<div class="strip" id="strip" role="slider" tabindex="0" aria-label="Jump to a day" aria-valuemin="0" aria-valuemax="29" aria-valuenow="29">
    <div class="bars">${n.map((c, i) => `<i class="${c ? "" : "none"}" data-b="${29 - i}" style="height:${c ? Math.round(22 + 78 * c / max) : 8}%"></i>`).join("")}</div>
    <div class="scale"><span>${dateOf(today - 29 * DAY)}</span><span>Today</span><b hidden></b></div></div>`;
}
let stripOff = null;
function bindStrip() {
  stripOff?.();
  const el = $("#strip"), bars = $$(".bars i", el), tip = $(".scale b", el);
  let drag = false, cur = -1;
  const count = b => days.filter(d => bar(d.t) === b).reduce((n, d) => n + d.el.querySelectorAll(".v").length, 0);
  const show = b => {
    if (b === cur) return; cur = b;
    bars.forEach(x => x.classList.toggle("at", +x.dataset.b === b));
    const t = startOfDay(Date.now()) - b * DAY + DAY / 2, text = `${dayName(t)}, ${dateOf(t)}: ${plural(count(b), "video")}`;
    tip.hidden = false; tip.textContent = text;
    const w = $(".scale", el).clientWidth, x = (29 - b + .5) / 30 * w, half = tip.offsetWidth / 2;
    const left = Math.max(0, Math.min(w - half * 2, x - half)), [from, to] = $$(".scale span", el);
    tip.style.transform = `translateX(${left}px)`;
    from.style.opacity = left < from.offsetWidth + 8 ? 0 : 1; to.style.opacity = left + half * 2 > w - to.offsetWidth - 8 ? 0 : 1;
    el.setAttribute("aria-valuenow", 29 - b); el.setAttribute("aria-valuetext", text);
  };
  const near = b => days.reduce((a, d) => Math.abs(bar(d.t) - b) < Math.abs(bar(a.t) - b) ? d : a, days[0]);
  const jump = b => { const d = near(b); if (!d) return; show(bar(d.t)); window.scrollTo({ top: d.el.getBoundingClientRect().top + scrollY - el.offsetHeight, behavior: "instant" }); };
  const at = e => { const r = $(".bars", el).getBoundingClientRect(); return 29 - Math.max(0, Math.min(29, Math.floor((e.clientX - r.left) / r.width * 30))); };
  el.addEventListener("pointerdown", e => { drag = true; el.setPointerCapture?.(e.pointerId); jump(at(e)); });
  el.addEventListener("pointermove", e => { if (drag) jump(at(e)); });
  ["pointerup", "pointercancel"].forEach(n => el.addEventListener(n, () => { drag = false; }));
  el.addEventListener("keydown", e => {
    const d = { ArrowLeft: 1, ArrowDown: 1, ArrowRight: -1, ArrowUp: -1 }[e.key]; if (!d) return;
    e.preventDefault(); e.stopPropagation();
    const i = days.findIndex(x => bar(x.t) === bar(near(cur).t)) - d;
    if (days[i]) jump(bar(days[i].t));
  });
  const onScroll = () => {
    if (drag || !el.isConnected) return;
    if (el.getBoundingClientRect().top > 1) { bars.forEach(x => x.classList.remove("at")); tip.hidden = true; $$(".scale span", el).forEach(x => { x.style.opacity = 1; }); cur = -1; return; }
    const line = el.offsetHeight + 90, d = days.slice().reverse().filter(x => x.el.getBoundingClientRect().top <= line).pop() || days[days.length - 1];
    if (d) show(bar(d.t));
  };
  window.addEventListener("scroll", onScroll, { passive: true });
  stripOff = () => window.removeEventListener("scroll", onScroll);
}

/* ---------- Shorts viewer: built like a Reels/Shorts app.
   - Full-screen layer (position:fixed), so page scrolling can never interfere.
   - ONE persistent YouTube player. Swiping swaps the video inside it (loadVideoById), so once sound is
     allowed it stays on for every next short.
   - The player never receives touches: a transparent gesture layer on top handles drag-to-swipe
     (the card follows the finger, then snaps), taps (pause/play, or unmute), wheel and arrow keys.
   - Sound is on by default. Browsers block sound until the page has been touched once; arriving by a
     tap inside the site counts. If a browser still starts muted, the first tap anywhere unmutes. */
let ytPlayer = null, ytReady = null, SV = null;
let soundWanted = LS.get("sound", true);
const isMuted = () => { try { return !ytPlayer || !ytPlayer.isMuted || ytPlayer.isMuted(); } catch { return true; } };
function loadYT() {
  if (ytReady) return ytReady;
  ytReady = new Promise(res => {
    if (window.YT && YT.Player) return res();
    const prev = window.onYouTubeIframeAPIReady;
    window.onYouTubeIframeAPIReady = () => { prev && prev(); res(); };
    const sc = document.createElement("script"); sc.src = "https://www.youtube.com/iframe_api"; document.head.appendChild(sc);
  });
  return ytReady;
}
function syncSoundUI() {
  if (!SV) return;
  const muted = isMuted();
  $("#svSound").innerHTML = muted ? I.mute : I.sound;
  $("#svSound").setAttribute("aria-label", muted ? "Turn sound on" : "Turn sound off");
  $("#svUnmute").classList.toggle("on", muted);
}
function unmuteNow() {
  soundWanted = true; LS.set("sound", true);
  if (ytPlayer && ytPlayer.unMute) { ytPlayer.unMute(); ytPlayer.setVolume(100); if (ytPlayer.getPlayerState() !== 1) ytPlayer.playVideo(); }
  setTimeout(syncSoundUI, 200);
}
function muteNow() { soundWanted = false; LS.set("sound", false); ytPlayer?.mute?.(); setTimeout(syncSoundUI, 200); }
function svCard(x, cls) {
  const full = x.f && byId.get(x.f);
  return `<div class="svcard ${cls}" data-id="${x.i}">${pic(x.i, TALL, true).replace("<img", '<img class="svimg"')}
    <div class="svinfo"><div class="wh">${who(x)}</div><div class="stitle">${esc(x.t)}</div><div class="meta"><span>${esc(x.c)}</span><span>${views(x.v)}</span><span>${ago(x._ts)}</span></div>
      ${full ? `<a class="btn" href="/watch/${full.i}/" data-link>Watch the full ${Math.round(full.d / 60)} minutes</a>` : ""}</div></div>`;
}
function svRender() {
  const { list, k } = SV, track = $("#svTrack");
  const at = i => list[(i + list.length) % list.length];
  track.innerHTML = svCard(at(k - 1), "prev") + svCard(at(k), "cur") + svCard(at(k + 1), "next");
  track.style.transition = "none"; track.style.transform = "translateY(0)";
  const x = at(k);
  $("#svInfo").innerHTML = $(".svcard.cur .svinfo", track).innerHTML;   // clickable copy above the gesture layer
  const sb = $("#svSave"); sb.dataset.save = x.i; sb.classList.toggle("on", !!saved[x.i]); sb.setAttribute("aria-pressed", !!saved[x.i]);
  $("#svYT").href = `https://www.youtube.com/shorts/${x.i}`;
  [2, 3].forEach(d => { const im = new Image(); im.src = `https://i.ytimg.com/vi/${at(k + d).i}/${TALL[0]}.jpg`; });   // preload ahead
  const who_ = readQ().get("person");
  history.replaceState(history.state, "", "/shorts?" + new URLSearchParams(Object.assign({}, who_ ? { person: who_ } : {}, { s: x.i })).toString());
  markWatched(x.i);
  svPlay(x.i);
}
async function svPlay(id) {
  $("#svStage").classList.remove("ready");
  await loadYT();
  if (!SV || SV.list[SV.k].i !== id) return;
  if (ytPlayer && ytPlayer.loadVideoById && document.getElementById("svPlayer")) {
    ytPlayer.loadVideoById(id);
    if (soundWanted) { ytPlayer.unMute(); ytPlayer.setVolume(100); } else ytPlayer.mute();
    return;
  }
  $("#svStage").innerHTML = `<div id="svPlayer"></div>`;
  ytPlayer = new YT.Player("svPlayer", {
    host: "https://www.youtube-nocookie.com", videoId: id, width: "100%", height: "100%",
    playerVars: { autoplay: 1, mute: 0, playsinline: 1, rel: 0, modestbranding: 1, controls: 0, disablekb: 1, fs: 0, iv_load_policy: 3, cc_load_policy: 0, origin: location.origin },
    events: {
      onReady: e => { if (soundWanted) { e.target.unMute(); e.target.setVolume(100); } else e.target.mute(); e.target.playVideo(); },
      onStateChange: e => {
        const st = e.data, vid = SV && SV.list[SV.k].i;
        if (st === 1) { if (SV) SV.bad = 0; $("#svStage").classList.add("ready"); $("#svPaused").classList.remove("on"); syncSoundUI(); }
        if (st === 2) $("#svPaused").classList.add("on");
        if (st === 0) { e.target.seekTo(0); e.target.playVideo(); }            // loop like Reels
        if (st === -1 || st === 5) {                                           // not starting: the browser blocked sound
          setTimeout(() => { if (SV && SV.list[SV.k].i === vid && [-1, 5].includes(ytPlayer.getPlayerState())) { ytPlayer.mute(); ytPlayer.playVideo(); setTimeout(syncSoundUI, 300); } }, 1200);
        }
      },
      onError: e => { if ([2, 5, 100, 101, 150, 153].includes(e.data) && SV && ++SV.bad <= SV.list.length) { const vid = SV && SV.list[SV.k].i; setTimeout(() => { if (SV && SV.list[SV.k].i === vid) svGo(1); }, 700); } },   // removed / not embeddable: skip
    },
  });
}
function svGo(d) {
  if (!SV || SV.busy) return;
  SV.busy = true;
  const track = $("#svTrack"), h = $("#svView").clientHeight;
  $("#sv").classList.add("dragging");
  track.style.transition = "transform .28s cubic-bezier(.2,.8,.2,1)";
  track.style.transform = `translateY(${-d * h}px)`;
  setTimeout(() => { if (!SV) return; SV.k = (SV.k + d + SV.list.length) % SV.list.length; SV.busy = false; $("#sv").classList.remove("dragging"); svRender(); }, 290);
}
function svTap() {
  if (!ytPlayer || !ytPlayer.getPlayerState) return;
  if (isMuted()) return unmuteNow();
  ytPlayer.getPlayerState() === 1 ? ytPlayer.pauseVideo() : ytPlayer.playVideo();
}
function shortsPage() {
  const q = readQ(), person = P[q.get("person")]?.ss.length ? q.get("person") : "", start = q.get("s");
  const list = S.filter(x => !person || x.p.includes(person));
  if (start && shortById.has(start) && !list.some(x => x.i === start)) list.unshift(shortById.get(start));
  if (!list.length) { main.innerHTML = `${empty("No Shorts right now", "New ones are added several times a day.", `<a class="btn main" href="/" data-link>See the latest videos</a>`)}${footer()}`; return; }
  const top = active().filter(p => p.ss.length).sort((a, b) => b.ss.length - a.ss.length).slice(0, 16);
  SV = { list, k: Math.max(0, list.findIndex(x => x.i === start)), busy: false, bad: 0 };
  ytPlayer = null;
  document.body.classList.add("svmode");
  main.innerHTML = `<div class="sv" id="sv">
    <div class="svtop"><button class="svback" data-svback aria-label="Back">${I.back}</button>
      <div class="svchips"><button class="chip ${person ? "" : "on"}" data-sperson="">All</button>${top.map(p => `<button class="chip ${person === p.q ? "on" : ""}" data-sperson="${p.q}">${esc(p.n)}</button>`).join("")}</div></div>
    <div class="svview" id="svView">
      <div class="svtrack" id="svTrack"></div>
      <div class="svstage" id="svStage"></div>
      <div class="svgest" id="svGest"></div>
      <div class="svinfo svlive" id="svInfo"></div>
      <button class="svunmute" id="svUnmute" data-svunmute>Tap for sound</button>
      <div class="svpaused" id="svPaused">${I.pause}</div>
      <div class="svside">
        <button class="svbtn" id="svSound" data-svsound aria-label="Sound">${I.sound}</button>
        <button class="svbtn" id="svSave" data-save="" aria-label="Save">${I.save}</button>
        <a class="svbtn" id="svYT" target="_blank" rel="noopener" aria-label="Open on YouTube">${I.out}</a>
        <button class="svbtn arrow" data-svgo="-1" aria-label="Previous">${I.up}</button>
        <button class="svbtn arrow" data-svgo="1" aria-label="Next">${I.down}</button>
      </div>
    </div></div>`;
  document.title = "Shorts · BillionTube";
  svRender();
  // gestures: the card follows the finger, release past 18% of the height (or a quick flick) = next/previous
  const g = $("#svGest"), track = $("#svTrack"), view = $("#svView");
  let y0 = null, t0 = 0, dy = 0;
  g.addEventListener("pointerdown", e => { if (!SV || SV.busy) return; y0 = e.clientY; t0 = Date.now(); dy = 0; g.setPointerCapture?.(e.pointerId); track.style.transition = "none"; });
  g.addEventListener("pointermove", e => { if (y0 === null) return; dy = e.clientY - y0; track.style.transform = `translateY(${dy}px)`; if (Math.abs(dy) > 8) $("#sv").classList.add("dragging"); });
  const end = () => {
    if (y0 === null) return;
    const dt = Date.now() - t0, h = view.clientHeight, fast = Math.abs(dy) > 40 && dt < 250;
    y0 = null; $("#sv").classList.remove("dragging");
    if (Math.abs(dy) > h * 0.18 || fast) return svGo(dy < 0 ? 1 : -1);
    track.style.transition = "transform .2s"; track.style.transform = "translateY(0)";
    if (Math.abs(dy) < 8 && dt < 400) svTap();
  };
  g.addEventListener("pointerup", end);
  g.addEventListener("pointercancel", end);
  let wheelAt = 0;
  view.addEventListener("wheel", e => { e.preventDefault(); if (Math.abs(e.deltaY) < 8 || Date.now() - wheelAt < 500) return; wheelAt = Date.now(); svGo(e.deltaY > 0 ? 1 : -1); }, { passive: false });
}
// first touch anywhere unmutes when the viewer wants sound (browsers need one tap before sound)
document.addEventListener("pointerdown", () => { if (SV && soundWanted && ytPlayer && isMuted()) unmuteNow(); }, true);

/* ---------- views ---------- */
const byTop = (a, b) => b.b - a.b, byNew = (a, b) => b._ts - a._ts;
const ytLink = id => `https://www.youtube.com/watch?v=${id}`;
function watch(id) {
  const v = byId.get(id);
  if (!v) {
    main.innerHTML = `${empty("This video is no longer here", "BillionTube only keeps the last 30 days. It may still be on YouTube.", `<a class="btn main" href="${ytLink(id)}" target="_blank" rel="noopener">${I.out}Open on YouTube</a>`)}
      <h2 class="sec">New this week</h2><div class="day flat" style="display:block;padding:0">${list(V.slice().sort(byNew).slice(0, 6))}</div>${footer()}`;
    document.title = "No longer here · BillionTube"; return;
  }
  markWatched(id);
  const same = V.filter(x => x !== v && x.p.some(q => v.p.includes(q))).sort(byNew).slice(0, 6), got = new Set([v, ...same]);
  const other = V.filter(x => !got.has(x)).sort(byTop).sort((a, b) => watched.has(a.i) - watched.has(b.i)).slice(0, same.length > 3 ? 6 : 10);
  const clips = S.filter(x => x.f === id);
  main.innerHTML = `<div class="watch"><div>
      <div class="player"><iframe src="https://www.youtube-nocookie.com/embed/${id}?rel=0&playsinline=1${tapped ? "&autoplay=1" : ""}" title="${esc(v.t)}" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe></div>
      <div class="w-h"><h1>${esc(v.t)}</h1><p class="meta"><span>${esc(v.c)}</span><span>${views(v.v)}</span><span>${ago(v._ts)}</span></p></div>
      <div class="acts"><button class="btn ${saved[id] ? "on" : ""}" data-save="${id}" aria-pressed="${!!saved[id]}">${I.save}<span>${saved[id] ? "Saved" : "Save"}</span></button>
        <button class="btn" data-share>${I.share}Share</button><a class="btn" href="${ytLink(id)}" target="_blank" rel="noopener">${I.out}YouTube</a></div>
      ${v.p.map(q => P[q]).map(p => `<div class="who"><a href="/p/${p.s}/" data-link tabindex="-1">${rosette(p)}</a><a href="/p/${p.s}/" data-link><b>${esc(p.n)}</b><span>${[p.d, p.nw ? worth(p.nw) : ""].filter(Boolean).map(esc).join(", ")}</span></a>${followBtn(p)}</div>`).join("")}
      <div class="about-v">${v.x ? `<p>${esc(v.x)}</p>` : ""}<small>Why it's here: ${esc(v.r.replace(/ · /g, ", "))}</small>
        ${(v.dup || []).length ? `<small>Also uploaded by ${names(v.dup.map(d => `<a href="${ytLink(d.i)}" target="_blank" rel="noopener" style="text-decoration:underline">${esc(d.c)}</a>`))}</small>` : ""}</div>
      ${clips.length ? shelf(clips, "Clips from this", `/shorts?s=${clips[0].i}`) : ""}
    </div><aside class="next">${same.length ? `<h2>More from ${esc(P[v.p[0]].n)}</h2>${list(same)}<div style="height:26px"></div>` : ""}<h2>${same.length ? "Others worth your time" : "Watch next"}</h2>${list(other)}</aside></div>${footer()}`;
  document.title = `${v.t} · BillionTube`;
}
const followBtn = p => `<button class="btn ${follow.has(p.q) ? "on" : ""}" data-follow="${p.q}" aria-pressed="${follow.has(p.q)}">${follow.has(p.q) ? "Following" : "Follow"}</button>`;
function person(slug) {
  const p = bySlug.get(slug);
  if (!p || !(p.vs.length || p.ss.length)) {
    main.innerHTML = `${empty(p ? `${esc(p.n)} hasn't spoken lately` : "Nothing from them in the last 30 days", "BillionTube only shows people with a video from the last 30 days. They'll be back when a new one comes out.", `<a class="btn main" href="/people" data-link>See who has spoken</a>`)}${footer()}`;
    document.title = "People · BillionTube"; return;
  }
  const vs = p.vs.slice().sort(byNew);
  main.innerHTML = `<div class="p-h">${rosette(p)}<div><h1>${esc(p.n)}</h1><p>${esc(p.d || p.ind || "")}</p></div></div>
    ${p.nw ? `<p class="worth">Worth about <strong>${worth(p.nw)}</strong> (<a href="${esc(p.nwu)}" target="_blank" rel="noopener">${esc(p.nws.replace(" P2218", ""))}${p.nwd ? ", " + esc(p.nwd.slice(0, 4)) : ""}</a>)</p>` : ""}
    <div class="acts" style="margin-top:0">${followBtn(p)}<button class="btn" data-share>${I.share}Share</button>${vs.length > 1 ? `<a class="btn" target="_blank" rel="noopener" href="https://www.youtube.com/watch_videos?video_ids=${vs.slice(0, 50).map(v => v.i).join(",")}">${I.out}Play all</a>` : ""}</div>
    ${vs.length ? `<div class="day" style="display:block"><h2 style="position:static">In the last 30 days</h2>${list(vs, true)}</div>` : ""}
    ${shelf(p.ss.slice().sort(byNew).slice(0, 20), "Shorts", `/shorts?person=${p.q}`)}
    ${p.bio ? `<details ${vs.length > 3 ? "" : "open"}><summary>About ${esc(p.n)}</summary>${p.bio.split(/\n\n+/).map(x => `<p>${esc(x)}</p>`).join("")}${p.wp ? `<p><a href="${esc(p.wp)}" target="_blank" rel="noopener" style="text-decoration:underline">Wikipedia</a></p>` : ""}</details>` : ""}${footer()}`;
  document.title = `${p.n} · BillionTube`;
}
function people() {
  const s = readQ().get("sort") || "recent", ps = active();
  ps.sort(s === "worth" ? (a, b) => (b.nw || 0) - (a.nw || 0) : s === "most" ? (a, b) => b.vs.length - a.vs.length || b.ss.length - a.ss.length : s === "name" ? (a, b) => a.n.localeCompare(b.n) : (a, b) => lastSeen(b) - lastSeen(a));
  main.innerHTML = `<h1 class="h">People</h1><p class="sub">${ps.length} billionaires have spoken on camera in the last 30 days.</p>
    <div class="tools">${[["recent", "Spoke last"], ["most", "Most videos"], ["worth", "Net worth"], ["name", "A to Z"]].map(([k, n]) => `<button class="chip ${s === k ? "on" : ""}" data-psort="${k}">${n}</button>`).join("")}</div>${folk(ps)}${footer()}`;
  document.title = "People · BillionTube";
}
function savedRow([id, m]) {
  const v = byId.get(id), x = shortById.get(id);
  if (v) return card(v);
  const t = x ? x.t : m.t, who_ = x ? who(x, false) : esc(m.n || ""), href = x ? `/shorts?s=${id}` : ytLink(id);
  return `<article class="v" data-id="${id}"><a class="pic" href="${href}" ${x ? "data-link" : 'target="_blank" rel="noopener"'} tabindex="-1" aria-hidden="true">${pic(id, ["mqdefault"])}${x || m.d ? `<span class="len">${fmtClock(x ? x.d : m.d)}</span>` : ""}</a>
    <div class="txt"><p class="by">${who_}</p><h3><a href="${href}" ${x ? "data-link" : 'target="_blank" rel="noopener"'}>${esc(t || "Saved video")}</a></h3><p class="meta"><span>${x ? "Short" : "Older than 30 days, opens on YouTube"}</span></p>${saveBtn(id)}</div></article>`;
}
function savedPage() {
  const tab = readQ().get("tab") || "saved", items = Object.entries(saved).reverse(), fol = [...follow].map(q => P[q]).filter(Boolean);
  const hist = [...watched.keys()].reverse().map(id => byId.get(id)).filter(Boolean);
  const body = tab === "following" ? (fol.length ? folkFollow(fol) : empty("You don't follow anyone yet", "Open a person and tap Follow. Their new videos get their own filter on Latest.", `<a class="btn main" href="/people" data-link>See people</a>`))
    : tab === "history" ? (hist.length ? `${list(hist)}<button class="btn" style="margin-top:22px" data-clear>Clear history</button>` : empty("Nothing watched yet", "Videos you open show up here."))
    : items.length ? `<div class="list">${items.map(savedRow).join("")}</div>` : empty("Nothing saved yet", "Tap the bookmark on any video to keep it here, even after it drops off the site.");
  main.innerHTML = `<h1 class="h">Saved</h1><div class="seg" role="tablist">${[["saved", "Saved"], ["following", "Following"], ["history", "History"]].map(([k, n]) => `<button role="tab" aria-selected="${tab === k}" class="${tab === k ? "on" : ""}" data-tab="${k}">${n}</button>`).join("")}</div>${body}
    <section class="set"><h2 class="sec" style="padding:0">Settings</h2>
      <label>Appearance <select class="pick" data-theme-pick>${[["auto", "Match my phone"], ["light", "Light"], ["dark", "Dark"]].map(([a, b]) => `<option value="${a}" ${settings.theme2 === a ? "selected" : ""}>${b}</option>`).join("")}</select></label>
      <label><input type="checkbox" data-hide ${settings.hideWatched ? "checked" : ""}> Hide watched videos on Latest</label>
      <p class="sub" style="padding:0">Everything on this page is stored only in this browser.</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn" data-export>Download my lists</button><button class="btn" data-wipe>Delete my lists</button></div></section>${footer()}`;
  document.title = "Saved · BillionTube";
}
const folkFollow = ps => `<div class="folk">${ps.map(p => { const n = p.vs.length + p.ss.length; return `<a ${n ? "" : 'aria-disabled="true"'} href="/p/${p.s}/" data-link>${rosette(p)}<span><b>${esc(p.n)}</b><span class="d">${n ? "Last spoke " + ago(lastSeen(p)) : "Nothing in the last 30 days"}</span></span><span class="k">${n ? plural(n, "video") : ""}</span></a>`; }).join("")}</div>`;
function about() {
  const s = [plural(V.length, "video"), plural(S.length, "Short"), `${active().length} people`, `${Math.round(V.reduce((a, v) => a + v.d, 0) / 3600)} hours of talk`];
  main.innerHTML = `<div class="prose"><h1>About BillionTube</h1><p>Right now: ${names(s)}. ${updatedLine()}</p>${C.about_html}
    <h2>Keyboard</h2><p>/ searches, j and k move between videos, Enter opens, s saves, Esc closes.</p></div>${signup()}${footer()}`;
  document.title = "About · BillionTube";
}
function notFound() { main.innerHTML = `${empty("There's no page here", "The link may be from an older version of the site.", `<a class="btn main" href="/" data-link>See the latest videos</a>`)}${footer()}`; document.title = "Not found · BillionTube"; }

/* ---------- search overlay ---------- */
let finderFrom = null;
function openFinder(q = "") {
  const f = $("#finder"); finderFrom = document.activeElement;
  f.innerHTML = `<form role="search"><input id="q" type="search" enterkeyhint="search" placeholder="A person, company or topic" aria-label="Search" autocomplete="off" value="${esc(q)}"><button type="button" class="btn quiet" data-close>Close</button></form><div id="hits" aria-live="polite"></div>`;
  f.hidden = false; document.body.classList.add("finding"); hits(); $("#q").focus();
  $("form", f).addEventListener("submit", e => { e.preventDefault(); $("#q").blur(); });
  $("#q").addEventListener("input", hits);
}
function closeFinder() { const f = $("#finder"); if (f.hidden) return; f.hidden = true; f.innerHTML = ""; document.body.classList.remove("finding"); finderFrom?.focus?.({ preventScroll: true }); }
function hits() {
  const q = $("#q").value.trim(), el = $("#hits");
  const chip = p => `<a class="chip" href="/p/${p.s}/" data-link>${esc(p.n)}</a>`;
  if (!q) { el.innerHTML = `<h2>Spoke recently</h2><div class="names">${active().sort((a, b) => lastSeen(b) - lastSeen(a)).slice(0, 16).map(chip).join("")}</div>`; return; }
  const r = find(q), deep = q.length > 2 ? `<div style="padding-top:26px"><button class="btn" data-meaning>${I.find}Search by meaning</button><p class="sub" style="font-size:14px;padding-top:8px">Finds related talks even when the words differ. Downloads about 23 MB the first time.</p></div>` : "";
  el.innerHTML = (r.people.length ? `<h2>People</h2><div class="names">${r.people.slice(0, 12).map(chip).join("")}</div>` : "")
    + (r.videos.length ? `<h2>${plural(r.videos.length, "video")}</h2>${list(r.videos.slice(0, 40))}` : "") + (r.shorts.length ? `<h2>Shorts</h2><div class="row">${r.shorts.slice(0, 20).map(scard).join("")}</div>` : "")
    + (r.people.length || r.videos.length || r.shorts.length ? "" : empty("No matches in the last 30 days", "Try a surname, a company or a shorter word.")) + deep;
}

/* ---------- router ---------- */
const NAV = [["/", "latest", "Latest"], ["/shorts", "shorts", "Shorts"], ["find", "find", "Search"], ["/people", "people", "People"], ["/saved", "save", "Saved"]];
const MOVED = { "/legends": "/", "/longs": "/?show=long", "/trending": "/?sort=trend", "/rising": "/people", "/categories": "/", "/playlists": "/", "/liked": "/saved", "/later": "/saved", "/history": "/saved?tab=history", "/settings": "/saved" };
function nav() {
  $("#nav").innerHTML = NAV.map(([h, i, n]) => h === "find" ? `<button data-find>${I[i]}<span>${n}</span></button>` : `<a href="${h}" data-link class="${location.pathname === h ? "on" : ""}" ${location.pathname === h ? 'aria-current="page"' : ""}>${I[i]}<span>${n}</span></a>`).join("");
}
let tapped = false;      // true when the visitor got here by tapping inside the site, so a video may start playing
function leaveShorts() { if (!SV) return; SV = null; try { ytPlayer?.destroy?.(); } catch {} ytPlayer = null; document.body.classList.remove("svmode"); }
function route() {
  stripOff?.(); stripOff = null; days = []; sel = -1;
  closeFinder();
  let path = location.pathname.replace(/\/+$/, "") || "/", m;
  if (path === "/search") { const q = readQ().get("q") || ""; history.replaceState(history.state, "", "/"); leaveShorts(); home(); nav(); openFinder(q); return; }
  if (MOVED[path] || /^\/(c|pl)\//.test(path)) { history.replaceState(history.state, "", MOVED[path] || "/"); path = location.pathname; }
  if (path !== "/shorts") leaveShorts();
  if (path === "/") home();
  else if (path === "/shorts") shortsPage();
  else if ((m = path.match(/^\/watch\/([\w-]{11})$/))) watch(m[1]);
  else if ((m = path.match(/^\/p\/([\w-]+)$/))) person(m[1]);
  else if (path === "/people") people();
  else if (path === "/saved") savedPage();
  else if (path === "/about") about();
  else if (path.startsWith("/digests")) { $(".pre")?.style.setProperty("display", "block"); $(".boot")?.remove(); if (!$("footer")) main.insertAdjacentHTML("beforeend", footer()); }   // the page itself holds the digest
  else notFound();
  nav();
}
history.scrollRestoration = "manual";
let scrollT;
window.addEventListener("scroll", () => { clearTimeout(scrollT); scrollT = setTimeout(() => { if (!SV) history.replaceState({ y: scrollY }, ""); }, 120); }, { passive: true });
function go(href) { clearTimeout(scrollT); if (!SV) history.replaceState({ y: scrollY }, ""); history.pushState({ y: 0 }, "", href); tapped = true; route(); tapped = false; window.scrollTo(0, 0); }
/** change a filter without losing the place in the page */
function setQuery(k, v) { const q = readQ(); v ? q.set(k, v) : q.delete(k); const s = q.toString(), x = $(".tools")?.scrollLeft || 0; history.replaceState({ y: 0 }, "", location.pathname + (s ? "?" + s : "")); route(); const t = $(".tools"); if (t) { t.scrollLeft = x; const top = ($("#strip") || t).getBoundingClientRect().top + scrollY; if (scrollY > top) window.scrollTo(0, top); } }
window.addEventListener("popstate", e => { clearTimeout(scrollT); const y = e.state?.y || 0; route(); window.scrollTo(0, y); });

/* ---------- new videos while the page is open ---------- */
let waiting = null;
async function checkFresh() {
  if (document.hidden || !C) return;
  try {
    const { gen } = await (await fetch("/data/version.json", { cache: "no-store" })).json();
    if (gen <= (waiting || C).gen) return;
    waiting = await fetchCatalog();
    const n = waiting.videos.filter(v => !byId.has(v.i)).length + (waiting.shorts || []).filter(x => !shortById.has(x.i)).length;
    if (!n) { if (location.pathname === "/" && scrollY < 200 && $("#finder").hidden) { useCatalog(waiting); waiting = null; route(); } return; }
    $("#fresh").textContent = `Show ${plural(n, "new video")}`; $("#fresh").hidden = !!SV;
  } catch {}
}
setInterval(checkFresh, 5 * 6e4);
document.addEventListener("visibilitychange", checkFresh);
window.addEventListener("online", checkFresh);

/* ---------- actions ---------- */
let toastT;
function toast(t) { const el = $("#toast"); el.textContent = t; el.classList.add("on"); clearTimeout(toastT); toastT = setTimeout(() => el.classList.remove("on"), 1800); }
function toggleSave(id) {
  if (saved[id]) delete saved[id];
  else { const v = byId.get(id) || shortById.get(id); saved[id] = v ? { t: v.t, c: v.c, d: v.d, n: names(v.p.map(q => P[q].n)) } : {}; }
  keepSaved(); const on = !!saved[id];
  $$(`[data-save="${id}"]`).forEach(b => { b.classList.toggle("on", on); b.setAttribute("aria-pressed", on); const s = $("span", b); if (s) s.textContent = on ? "Saved" : "Save"; });
  toast(on ? "Saved" : "Removed from Saved");
}
async function share() {
  const url = location.origin + location.pathname, title = document.title.replace(" · BillionTube", "");
  try { if (navigator.share) return await navigator.share({ title, url }); await navigator.clipboard.writeText(url); toast("Link copied"); } catch (e) { if (e.name !== "AbortError") toast("Couldn't share. Copy the address instead."); }
}
document.addEventListener("click", async e => {
  const a = e.target.closest("a[data-link]");
  if (a && !e.metaKey && !e.ctrlKey && !e.shiftKey && a.origin === location.origin) { e.preventDefault(); const same = a.getAttribute("href") === location.pathname && !location.search; same && !SV ? (closeFinder(), window.scrollTo({ top: 0, behavior: "smooth" })) : go(a.getAttribute("href")); return; }
  const t = e.target.closest("button"); if (!t) return;
  const d = t.dataset;
  if (d.save) toggleSave(d.save);
  else if (d.show !== undefined) setQuery("show", d.show);
  else if (d.psort) setQuery("sort", d.psort);
  else if (d.tab) setQuery("tab", d.tab);
  else if (d.follow) { const q = d.follow, on = !follow.has(q); on ? follow.add(q) : follow.delete(q); keepFollow(); $$(`[data-follow="${q}"]`).forEach(b => { b.classList.toggle("on", on); b.textContent = on ? "Following" : "Follow"; b.setAttribute("aria-pressed", on); }); toast(on ? `Following ${P[q].n}` : `Unfollowed ${P[q].n}`); }
  else if ("share" in d) share();
  else if ("find" in d) openFinder();
  else if ("close" in d) closeFinder();
  else if ("meaning" in d) {
    t.disabled = true; t.textContent = meaning ? "Searching…" : "Downloading the search model…";
    try { const r = await byMeaning($("#q").value.trim()); $("#hits").innerHTML = `<h2>Closest in meaning</h2>${r.length ? list(r) : empty("Nothing close in the last 30 days", "Try describing the idea in a few words.")}`; }
    catch { t.disabled = false; t.textContent = "Couldn't load the model. Try again"; }
  }
  else if (t.id === "fresh") { if (waiting) { useCatalog(waiting); waiting = null; } t.hidden = true; if (location.pathname === "/") { history.replaceState({ y: 0 }, "", "/"); route(); window.scrollTo(0, 0); } else go("/"); }
  else if ("svsound" in d) { isMuted() ? unmuteNow() : muteNow(); }
  else if ("svunmute" in d) unmuteNow();
  else if (d.svgo) svGo(+d.svgo);
  else if (d.sperson !== undefined) { history.replaceState(null, "", "/shorts" + (d.sperson ? "?person=" + d.sperson : "")); leaveShorts(); route(); }
  else if ("svback" in d) { history.length > 1 && cameFromSite ? history.back() : go("/"); }
  else if ("clear" in d) { watched.clear(); LS.set("history", []); route(); toast("History cleared"); }
  else if ("export" in d) { const u = URL.createObjectURL(new Blob([JSON.stringify({ saved, following: [...follow].map(q => P[q]?.n || q), history: [...watched] }, null, 1)], { type: "application/json" })); const x = document.createElement("a"); x.href = u; x.download = "billiontube-lists.json"; x.click(); setTimeout(() => URL.revokeObjectURL(u), 1000); }
  else if ("wipe" in d && confirm("Delete everything you saved, followed and watched from this browser?")) { saved = {}; watched.clear(); follow.clear(); keepSaved(); keepFollow(); LS.set("history", []); LS.set("liked", []); LS.set("later", []); route(); toast("Lists deleted"); }
});
let cameFromSite = false;
document.addEventListener("click", e => { if (e.target.closest("a[data-link]")) cameFromSite = true; }, true);
document.addEventListener("change", e => {
  const t = e.target;
  if ("sort" in t.dataset) { settings.sort = t.value; keepSettings(); setQuery("sort", ""); }
  else if ("themePick" in t.dataset) { settings.theme2 = t.value; keepSettings(); applyTheme(); }
  else if ("hide" in t.dataset) { settings.hideWatched = t.checked; keepSettings(); }
});

/* keyboard */
let sel = -1;
function select(d) { const c = $$(".v"); if (!c.length) return; sel = Math.max(0, Math.min(c.length - 1, sel + d)); c.forEach((x, i) => x.classList.toggle("sel", i === sel)); c[sel].scrollIntoView({ block: "center" }); }
document.addEventListener("keydown", e => {
  if (e.key === "Escape") { if (!$("#finder").hidden) closeFinder(); else if (SV) $("[data-svback]").click(); return; }
  if (e.target.matches("input,select,textarea") || e.metaKey || e.ctrlKey || e.altKey || !C) return;
  if (!$("#finder").hidden) { if (e.key === "Tab") return; return; }
  const cur = $$(".v")[sel], wid = location.pathname.match(/^\/watch\/([\w-]{11})/)?.[1];
  if (e.key === "/") { e.preventDefault(); openFinder(); }
  else if (SV) {
    if (["j", "ArrowDown"].includes(e.key)) { e.preventDefault(); svGo(1); } else if (["k", "ArrowUp"].includes(e.key)) { e.preventDefault(); svGo(-1); }
    else if (e.key === " " && !e.target.closest("button,a")) { e.preventDefault(); svTap(); } else if (e.key === "m") isMuted() ? unmuteNow() : muteNow();
    else if (e.key === "s") toggleSave(SV.list[SV.k].i);
  }
  else if (e.key === "j") select(1); else if (e.key === "k") select(-1);
  else if (e.key === "Enter" && cur && !e.target.closest("a,button")) go(`/watch/${cur.dataset.id}/`);
  else if (e.key === "s" && (cur || wid)) toggleSave(cur ? cur.dataset.id : wid);
});
// keep Tab inside the search layer while it is open
$("#finder").addEventListener("keydown", e => { if (e.key !== "Tab") return; const f = $$("a[href]:not([tabindex='-1']),button,input", e.currentTarget), a = f[0], z = f[f.length - 1]; if (e.shiftKey && document.activeElement === a) { e.preventDefault(); z.focus(); } else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus(); } });

/* ---------- start ---------- */
nav();
async function start() {
  try { useCatalog(await fetchCatalog()); }
  catch (err) {
    if (location.pathname.startsWith("/digests")) return document.documentElement.classList.remove("js");
    main.innerHTML = empty("The videos didn't load", "Check your connection, then try again.", `<button class="btn main" id="again">Try again</button>`);
    $("#again").addEventListener("click", () => { $("#again").textContent = "Loading…"; start(); }); return;
  }
  // older saves from before titles were kept: fill in what the catalog still knows
  let n = 0; for (const id in saved) if (!saved[id].t) { const v = byId.get(id) || shortById.get(id); if (v) { saved[id] = { t: v.t, c: v.c, d: v.d, n: names(v.p.map(q => P[q].n)) }; n++; } } if (n) keepSaved();
  const y = history.state?.y || 0; route(); if (y) window.scrollTo(0, y);
}
start();
})();
