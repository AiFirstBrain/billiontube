/* BillionTube front end: one static page, no framework, no tracking.
   Data: /data/catalog.json (built daily). Local lists live in localStorage only. */
(() => {
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const CFG = window.BT_CONFIG || {};
const PAGE = 36;

/* ---------- local storage (never leaves the browser) ---------- */
const LS = {
  get(k, d) { try { const v = localStorage.getItem("bt:" + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem("bt:" + k, JSON.stringify(v)); } catch {} },
};
const lists = {
  liked: new Set(LS.get("liked", [])), later: new Set(LS.get("later", [])),
  follow: new Set(LS.get("follow", [])), history: LS.get("history", []), // [[id, ts]]
};
const saveList = k => LS.set(k, k === "history" ? lists.history : [...lists[k]]);
const settings = Object.assign({ theme: "dark", hideWatched: false, sort: "best", lang: "" }, LS.get("settings", {}));
const applyTheme = () => document.documentElement.classList.toggle("light", settings.theme === "light");
applyTheme();

/* ---------- data ---------- */
let C = null, V = [], P = {}, S = [], byId = new Map(), bySlug = new Map(), shortById = new Map();
async function load() {
  const r = await fetch("/data/catalog.json", { cache: "no-cache" });
  C = await r.json();
  V = C.videos; P = C.people; S = C.shorts || [];
  S.forEach(x => { x._ts = Date.parse(x.u); shortById.set(x.i, x); });
  V.forEach((v, i) => { v._i = i; byId.set(v.i, v); v._ts = Date.parse(v.u); v._lt = (v.t + " " + v.p.map(q => P[q]?.n || "").join(" ") + " " + v.c).toLowerCase(); });
  for (const [q, p] of Object.entries(P)) { p.q = q; bySlug.set(p.s, p); }
}

/* ---------- formatting ---------- */
const fmtDur = s => { const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60; return h ? `${h}:${String(m).padStart(2,"0")}:${String(x).padStart(2,"0")}` : `${m}:${String(x).padStart(2,"0")}`; };
const fmtN = n => n >= 1e9 ? (n/1e9).toFixed(1).replace(/\.0$/,"") + "B" : n >= 1e6 ? (n/1e6).toFixed(1).replace(/\.0$/,"") + "M" : n >= 1e3 ? (n/1e3).toFixed(n >= 1e4 ? 0 : 1).replace(/\.0$/,"") + "K" : String(n);
const fmtUSD = n => n ? "$" + (n >= 1e9 ? (n/1e9).toFixed(n >= 1e11 ? 0 : 1).replace(/\.0$/,"") + "B" : fmtN(n)) : "";
const ago = t => { const d = (Date.now() - t) / 864e5; if (d < 1) return "today"; if (d < 2) return "yesterday"; if (d < 30) return Math.floor(d) + " days ago"; if (d < 365) { const m = Math.floor(d/30); return m + (m>1?" months":" month") + " ago"; } const y = Math.floor(d/365); return y + (y>1?" years":" year") + " ago"; };
const initials = n => n.split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join("").toUpperCase();
const thumb = id => `https://i.ytimg.com/vi/${id}/hq2.jpg`; // auto-generated mid-video frame, not the creator thumbnail
const TYPES = { podcast:"Podcast", interview:"Interview", keynote:"Keynote", lecture:"Lecture", panel:"Panel", shareholder:"Shareholder Q&A", testimony:"Testimony", archival:"Archival" };
const LANGS = { en:"English", hi:"Hindi", zh:"Chinese", ja:"Japanese", es:"Spanish", fr:"French", de:"German", pt:"Portuguese", ru:"Russian", ko:"Korean", ar:"Arabic", it:"Italian" };

/* ---------- filters ---------- */
const DATE_F = { week:[7], month:[30], year:[365], "2020s":["2020","2030"], "2010s":["2010","2020"], "2000s":["2000","2010"], older:["1800","2000"] };
const DUR_F = { "<4":[0,240], "4-20":[240,1200], "20-60":[1200,3600], ">1h":[3600,1e9] };
const SORTS = { best:"Best first", trending:"Trending", new:"Upload date", old:"Oldest", views:"View count", ratio:"Like ratio" };
function readFilters() { const q = new URLSearchParams(location.search); const f = {}; for (const k of ["date","type","dur","person","alive","nw","lang","gem","ever","sort","q","chip"]) if (q.get(k)) f[k] = q.get(k); return f; }
function writeFilters(f) { const q = new URLSearchParams(); for (const [k, v] of Object.entries(f)) if (v) q.set(k, v); const s = q.toString(); history.replaceState(null, "", location.pathname + (s ? "?" + s : "")); }
function applyFilters(list, f) {
  const now = Date.now();
  return list.filter(v => {
    if (f.date) { const d = DATE_F[f.date]; if (d.length === 1) { if (now - v._ts > d[0] * 864e5) return false; } else { const y = v.u.slice(0, 4); if (y < d[0] || y >= d[1]) return false; } }
    if (f.type && v.ty !== f.type) return false;
    if (f.dur) { const [a, b] = DUR_F[f.dur]; if (v.d < a || v.d >= b) return false; }
    if (f.person && !v.p.includes(f.person)) return false;
    if (f.alive) { const want = f.alive === "living"; if (!v.p.some(q => !!P[q]?.liv === want)) return false; }
    if (f.nw) { const t = +f.nw * 1e9; if (!v.p.some(q => (P[q]?.nw || 0) >= t)) return false; }
    if (f.lang && v.la !== f.lang) return false;
    if (f.gem && !v.g) return false;
    if (f.ever && !v.e) return false;
    if (settings.hideWatched && lists.history.some(h => h[0] === v.i)) return false;
    return true;
  });
}
function sortList(list, s) {
  const k = { best: v => -v.b, trending: v => -v.tr, new: v => -v._ts, old: v => v._ts, views: v => -v.v, ratio: v => -(v.v > 500 ? v.l / v.v : 0) }[s] || (v => -v.b);
  return list.slice().sort((a, b) => k(a) - k(b));
}

/* ---------- semantic + keyword search ---------- */
let emb = null, embIds = null, embedder = null, embLoading = null;
async function loadEmb() {
  if (embLoading) return embLoading;
  embLoading = (async () => {
    const [b, ids] = await Promise.all([fetch("/data/emb.bin").then(r => r.arrayBuffer()), fetch("/data/emb_ids.json").then(r => r.json())]);
    emb = new Int8Array(b); embIds = ids;
    const { pipeline, env } = await import("https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.3.3");
    env.allowLocalModels = false;
    embedder = await pipeline("feature-extraction", C.model || "Xenova/all-MiniLM-L6-v2", { dtype: "q8" });
  })().catch(e => { console.warn("semantic search unavailable", e); embLoading = null; });
  return embLoading;
}
function kwScore(v, terms) { let s = 0; for (const t of terms) if (v._lt.includes(t)) s += 1; return s / terms.length; }
async function search(q) {
  const terms = q.toLowerCase().split(/\s+/).filter(t => t.length > 1);
  const kw = new Map(V.map(v => [v.i, terms.length ? kwScore(v, terms) : 0]));
  let sem = null;
  if (q.length > 2) {
    $("#smode").textContent = "loading model…";
    await loadEmb();
    if (embedder) {
      const out = await embedder(q, { pooling: "mean", normalize: true });
      const qv = out.data, D = qv.length; sem = new Map();
      for (let i = 0; i < embIds.length; i++) { let d = 0; const o = i * D; for (let j = 0; j < D; j++) d += qv[j] * emb[o + j]; sem.set(embIds[i], d / 127); }
    }
    $("#smode").textContent = sem ? "semantic" : "keyword";
  }
  return V.map(v => ({ v, s: 0.55 * (kw.get(v.i) || 0) + (sem ? 0.45 * Math.max(0, sem.get(v.i) || 0) * 2 : 0) + 0.02 * v.b }))
          .filter(x => (kw.get(x.v.i) || 0) > 0 || (sem && (sem.get(x.v.i) || 0) > 0.3))
          .sort((a, b) => b.s - a.s).map(x => x.v);
}

/* ---------- For You (from local likes; computed in-browser) ---------- */
function forYou() {
  const liked = [...lists.liked].map(id => byId.get(id)).filter(Boolean);
  if (!liked.length) return [];
  const ppl = new Map(), ch = new Map(), ty = new Map();
  for (const v of liked) { v.p.forEach(q => ppl.set(q, (ppl.get(q) || 0) + 1)); ch.set(v.ci, (ch.get(v.ci) || 0) + 1); ty.set(v.ty, (ty.get(v.ty) || 0) + 1); }
  for (const q of lists.follow) ppl.set(q, (ppl.get(q) || 0) + 2);
  const seen = new Set(lists.history.map(h => h[0]));
  return V.filter(v => !lists.liked.has(v.i)).map(v => {
    let s = v.p.reduce((a, q) => a + (ppl.get(q) || 0), 0) * 1.0 + (ch.get(v.ci) || 0) * 0.4 + (ty.get(v.ty) || 0) * 0.15 + v.b * 2;
    if (seen.has(v.i)) s *= 0.3;
    return [v, s];
  }).filter(x => x[1] > v0(x[0])).sort((a, b) => b[1] - a[1]).map(x => x[0]);
  function v0(v) { return v.b * 2 + 0.01; }
}

/* ---------- shorts ---------- */
const sthumb = id => `https://i.ytimg.com/vi/${id}/oar2.jpg`;   // vertical auto frame
function scard(x) {
  const p = P[x.p[0]];
  return `<a class="scard" href="/shorts?s=${x.i}" data-link><span class="sthumb"><img loading="lazy" src="${sthumb(x.i)}" alt="" onerror="this.onerror=null;this.src='${thumb(x.i)}'"><span class="dur">${fmtDur(x.d)}</span></span>
    <span class="st">${esc(x.t)}</span><span class="sp">${p ? esc(p.n) : ""} · ${fmtN(x.v)} views</span></a>`;
}
function shelf(list, title, more) {
  if (!list.length) return "";
  return `<section class="shelf"><div class="shelf-h"><h2>▮ ${title}</h2>${more ? `<a href="${more}" data-link>See all ›</a>` : ""}</div>
    <div class="shelf-row">${list.map(scard).join("")}</div></section>`;
}
let shortObs = null, ytPlayer = null, ytReady = null, curShort = null;
// Sound. "soundWanted" is the viewer's preference (default ON, remembered across visits). Browsers only
// allow sound after the page has been tapped; arriving from a shelf tap counts. If the browser still starts
// a short muted, the first tap anywhere on the feed unmutes it, and every next short then plays with sound
// because we keep ONE player and swap videos in it.
let soundWanted = LS.get("sound", true);
const isMuted = () => { try { return !ytPlayer || !ytPlayer.isMuted || ytPlayer.isMuted(); } catch { return true; } };
function syncSoundUI() {
  const muted = isMuted();
  $$(".ssound").forEach(b => b.textContent = muted ? "🔇 Tap to unmute" : "🔊 Sound on");
  $("#sunmute")?.classList.toggle("on", muted && soundWanted);
}
function unmuteNow() { if (ytPlayer && ytPlayer.unMute) { ytPlayer.unMute(); ytPlayer.setVolume(100); ytPlayer.playVideo(); } soundWanted = true; LS.set("sound", true); setTimeout(syncSoundUI, 150); }
function muteNow() { ytPlayer?.mute?.(); soundWanted = false; LS.set("sound", false); setTimeout(syncSoundUI, 150); }
function loadYT() {
  if (ytReady) return ytReady;
  ytReady = new Promise(res => {
    if (window.YT && YT.Player) return res();
    window.onYouTubeIframeAPIReady = () => res();
    const sc = document.createElement("script"); sc.src = "https://www.youtube.com/iframe_api"; document.head.appendChild(sc);
  });
  return ytReady;
}
function placeStage(slide) {
  const stage = $("#sstage"), box = slide && $(".splayer", slide), wrap = $("#swrap");
  if (!stage || !box || !wrap) return;
  const r = box.getBoundingClientRect(), w = wrap.getBoundingClientRect();
  const pos = { left: (r.left - w.left) + "px", top: (r.top - w.top) + "px", width: r.width + "px", height: r.height + "px" };
  Object.assign(stage.style, pos);
  const sh = $("#sshield"); if (sh) Object.assign(sh.style, pos);
}
async function playShort(slide) {
  const id = slide.dataset.id; if (curShort === id) return; curShort = id;
  placeStage(slide);
  lists.history = lists.history.filter(h => h[0] !== id); lists.history.push([id, Date.now()]); saveList("history");
  const f = readFilters();
  history.replaceState(null, "", "/shorts?" + new URLSearchParams(Object.assign({}, f.person ? { person: f.person } : {}, { s: id })).toString());
  await loadYT();
  if (curShort !== id) return;
  if (ytPlayer && ytPlayer.loadVideoById) {
    ytPlayer.loadVideoById(id);
    if (soundWanted) { ytPlayer.unMute(); ytPlayer.setVolume(100); } else ytPlayer.mute();
    setTimeout(syncSoundUI, 600);
    return;
  }
  $("#sstage").innerHTML = `<div id="ytshort"></div>`;
  ytPlayer = new YT.Player("ytshort", {
    host: "https://www.youtube-nocookie.com", videoId: id, width: "100%", height: "100%",
    playerVars: { autoplay: 1, mute: 0, playsinline: 1, rel: 0, modestbranding: 1, controls: 0, disablekb: 1, fs: 0, iv_load_policy: 3, origin: location.origin },
    events: {
      onReady: e => { if (soundWanted) { e.target.unMute(); e.target.setVolume(100); } else e.target.mute(); e.target.playVideo(); setTimeout(syncSoundUI, 600); },
      onStateChange: e => {
        if (e.data === YT.PlayerState.ENDED) { e.target.seekTo(0); e.target.playVideo(); }   // loop like Reels
        if (e.data === YT.PlayerState.PLAYING) syncSoundUI();
        // the browser refused to start with sound: start muted now, the next tap unmutes
        if (e.data === YT.PlayerState.UNSTARTED || e.data === YT.PlayerState.CUED) {
          const vid = curShort;
          setTimeout(() => { const st = ytPlayer.getPlayerState(); if (vid === curShort && (st === YT.PlayerState.UNSTARTED || st === YT.PlayerState.CUED)) { ytPlayer.mute(); ytPlayer.playVideo(); setTimeout(syncSoundUI, 300); } }, 1200);
        }
      },
    },
  });
}
function shortsFeed(list, start) {
  if (!list.length) { main.innerHTML = `<p class="empty">No shorts yet.</p>`; return; }
  const top = Object.values(P).filter(p => p.sh).sort((a, b) => b.sh - a.sh).slice(0, 14);
  const f = readFilters();
  ytPlayer = null; curShort = null;
  main.innerHTML = `<div class="chips schips"><button class="chip ${!f.person ? "on" : ""}" data-sperson="">All</button>${top.map(p => `<button class="chip ${f.person === p.q ? "on" : ""}" data-sperson="${p.q}">${esc(p.n)}</button>`).join("")}</div>
    <div class="swrap" id="swrap"><div class="sstage" id="sstage"></div><div class="sshield" id="sshield" aria-label="Swipe up or down for the next short, tap to pause"></div><button class="sunmute" id="sunmute" data-sound>🔇 Tap to unmute</button><div class="sfeed" id="sfeed">${list.map((x, k) => {
      const p = x.p.map(q => P[q]).filter(Boolean);
      const full = x.f && byId.get(x.f);
      return `<section class="slide" data-id="${x.i}" data-k="${k}"><div class="sbox">
        <div class="splayer" data-vid="${x.i}"><img src="${sthumb(x.i)}" alt="" onerror="this.onerror=null;this.src='${thumb(x.i)}'"></div>
        <div class="sinfo"><div class="who">${p.map(pp => `<a href="/p/${pp.s}/" data-link>${esc(pp.n)}</a>${pp.nw ? ` <span class="nw">${fmtUSD(pp.nw)}</span>` : ""}`).join(" · ")}</div>
          <div class="stitle">${esc(x.t)}</div><div class="smeta">${esc(x.c)} · ${fmtN(x.v)} views · ${ago(x._ts)}</div>
          ${full ? `<a class="pill sfull" href="/watch/${full.i}" data-link>▶ Watch the full conversation (${fmtDur(full.d)})</a>` : ""}
          <div class="sacts"><button class="pill ssound" data-sound>🔊 Sound</button><button class="pill ${lists.liked.has(x.i) ? "on" : ""}" data-act="liked" data-id="${x.i}">♥</button>
          <a class="pill" href="https://www.youtube.com/shorts/${x.i}" target="_blank" rel="noopener">YouTube ↗</a></div>
          <div class="srsn">${esc(x.r)}</div></div></div></section>`;
    }).join("")}</div></div>`;
  document.title = "Shorts · BillionTube";
  const feed = $("#sfeed");
  // The video sits under a non-interactive layer so swipes always scroll the feed. Our own controls:
  // tap the video = unmute (if muted) or pause/play.
  const tapVideo = () => {
    if (!ytPlayer || !ytPlayer.getPlayerState) return;
    if (isMuted()) return unmuteNow();
    ytPlayer.getPlayerState() === YT.PlayerState.PLAYING ? ytPlayer.pauseVideo() : ytPlayer.playVideo();
  };
  const step = d => {
    const k = Math.round(feed.scrollTop / feed.clientHeight) + d;
    feed.scrollTo({ top: Math.max(0, k) * feed.clientHeight, behavior: "smooth" });
  };
  feed.addEventListener("click", e => { if (!e.target.closest("a,button")) tapVideo(); });
  // A transparent shield sits over the video and handles gestures itself, because a YouTube iframe
  // swallows touches on phones. Swipe = next/previous short, tap = unmute or pause/play.
  const shield = $("#sshield");
  let y0 = null, t0 = 0;
  shield.addEventListener("pointerdown", e => { y0 = e.clientY; t0 = Date.now(); shield.setPointerCapture?.(e.pointerId); });
  shield.addEventListener("pointerup", e => {
    if (y0 === null) return;
    const dy = e.clientY - y0; y0 = null;
    if (Math.abs(dy) > 35) step(dy < 0 ? 1 : -1);
    else if (Date.now() - t0 < 500) tapVideo();
  });
  shield.addEventListener("pointercancel", () => { y0 = null; });
  let wheelLock = 0;
  shield.addEventListener("wheel", e => { e.preventDefault(); if (Date.now() - wheelLock < 450) return; wheelLock = Date.now(); step(e.deltaY > 0 ? 1 : -1); }, { passive: false });
  let t;
  feed.addEventListener("scroll", () => { $("#sstage").classList.add("moving"); clearTimeout(t); t = setTimeout(() => $("#sstage")?.classList.remove("moving"), 160); }, { passive: true });
  shortObs?.disconnect();
  shortObs = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting && e.intersectionRatio > 0.6) playShort(e.target); }), { root: feed, threshold: [0.6] });
  $$(".slide", feed).forEach(sl => shortObs.observe(sl));
  window.addEventListener("resize", () => { const s = $(`.slide[data-id="${curShort}"]`); if (s) placeStage(s); });
  const first = start ? $(`.slide[data-id="${start}"]`, feed) : null;
  if (first) first.scrollIntoView({ block: "start" });
}

/* ---------- rendering helpers ---------- */
function personBadge(v) {
  const p = P[v.p[0]]; if (!p) return "";
  const extra = v.p.length > 1 ? ` +${v.p.length - 1}` : "";
  return `<span class="badge"><span class="av">${esc(initials(p.n))}</span><span>${esc(p.n)}${extra}${p.nw ? " · " + fmtUSD(p.nw) : ""}</span></span>`;
}
function card(v, i) {
  const ppl = v.p.map(q => P[q]).filter(Boolean);
  const isNew = Date.now() - v._ts < 3 * 864e5;
  return `<article class="card" data-id="${v.i}" data-k="${i}">
    <a class="thumb" href="/watch/${v.i}" data-link><img loading="lazy" src="${thumb(v.i)}" alt="" onerror="this.style.visibility='hidden'">
      ${isNew ? '<span class="tag">NEW</span>' : v.g ? '<span class="tag">GEM</span>' : ""}
      ${personBadge(v)}<span class="dur">${fmtDur(v.d)}</span></a>
    <div class="meta"><div style="min-width:0">
      <a href="/watch/${v.i}" data-link><h3>${esc(v.t)}</h3></a>
      <div class="sub">${ppl.map(p => `<a href="/p/${p.s}/" data-link>${esc(p.n)}</a>`).join(", ")}${ppl.some(p => p.n === v.c) ? "" : " · " + esc(v.c)}</div>
      <div class="sub">${fmtN(v.v)} views · ${ago(v._ts)} · ${TYPES[v.ty] || ""}</div>
      <button class="why" data-why>Why it's here ▾</button><div class="whybox">${esc(v.r)}</div>
    </div><div class="acts">
      <button title="Like (l)" data-act="liked" class="${lists.liked.has(v.i) ? "on" : ""}">♥</button>
      <button title="Watch later (w)" data-act="later" class="${lists.later.has(v.i) ? "on" : ""}">⏱</button>
    </div></div></article>`;
}
function filterBar(f, opts = {}) {
  const sel = (k, label, o) => `<select data-f="${k}" aria-label="${label}"><option value="">${label}</option>${Object.entries(o).map(([a, b]) => `<option value="${a}" ${f[k] === a ? "selected" : ""}>${b}</option>`).join("")}</select>`;
  const people = Object.values(P).filter(p => p.cnt).sort((a, b) => a.n.localeCompare(b.n));
  const langs = {}; V.forEach(v => { langs[v.la] = LANGS[v.la] || v.la; });
  const active = ["date","type","dur","person","alive","nw","lang","gem","ever"].filter(k => f[k]).length;
  return `<button class="ftoggle" data-ftoggle>Filters${active ? " (" + active + ")" : ""} ▾</button><div class="filters${active ? " open" : ""}">
    ${sel("date", "Upload date", { week:"Past week", month:"Past month", year:"Past year", "2020s":"2020s", "2010s":"2010s", "2000s":"2000s", older:"Older" })}
    ${sel("type", "Type", TYPES)}
    ${sel("dur", "Duration", { "<4":"Under 4 min", "4-20":"4–20 min", "20-60":"20–60 min", ">1h":"Over 1 hour" })}
    ${opts.noPerson ? "" : `<select data-f="person" aria-label="Person"><option value="">Person</option>${people.map(p => `<option value="${p.q}" ${f.person === p.q ? "selected" : ""}>${esc(p.n)}</option>`).join("")}</select>`}
    ${sel("alive", "Living/deceased", { living:"Living", deceased:"Deceased" })}
    ${sel("nw", "Net worth", { 1:"$1B+", 10:"$10B+", 100:"$100B+" })}
    ${sel("lang", "Language", langs)}
    ${sel("gem", "Hidden gems", { 1:"Hidden gems only" })}
    ${sel("ever", "Evergreen", { 1:"Evergreen only" })}
    ${opts.noSort ? "" : `<select data-f="sort" aria-label="Sort">${Object.entries(SORTS).map(([a, b]) => `<option value="${a}" ${(f.sort || opts.sort || settings.sort) === a ? "selected" : ""}>${b}</option>`).join("")}</select>`}
    <button class="reset" data-reset>Reset</button><span class="count" id="count"></span></div>`;
}
function signup() {
  const url = CFG.newsletterEmbed;
  return `<section class="signup"><h3>What billionaires said this week</h3>
    <p>A free weekly email: the new videos worth your time, with a one-line summary each. No spam, unsubscribe any time.</p>
    ${url ? `<iframe src="${esc(url)}" title="Newsletter signup" loading="lazy"></iframe>`
          : `<form onsubmit="event.preventDefault();this.innerHTML='<p>Signup opens soon. Thanks for your interest!</p>'"><input type="email" required placeholder="you@example.com" aria-label="Email"><button>Subscribe</button></form>`}
  </section>`;
}
const footer = () => `<footer class="site">BillionTube lists public YouTube videos where people who have been USD billionaires (per Wikipedia and Wikidata) speak. Not affiliated with YouTube or anyone shown. Net worth figures are third-party estimates as cited. <a href="/about" data-link>About & methodology</a> · <a href="/digests/" >Weekly digests</a> · Updated ${C ? esc(C.gen) : ""}.</footer>`;

/* ---------- grid page with infinite "more" ---------- */
let gridState = null;
function renderGrid(title, lede, list, opts = {}) {
  const f = readFilters();
  let items = applyFilters(list, f);
  if (!opts.keepOrder || f.sort) items = sortList(items, f.sort || opts.sort || settings.sort);
  gridState = { items, shown: 0 };
  const chips = opts.chips ? `<div class="chips">${opts.chips.map(([k, n]) => `<button class="chip ${((f.chip || "") === k) ? "on" : ""}" data-chip="${k}">${n}</button>`).join("")}</div>` : "";
  main.innerHTML = `${title ? `<h1 class="page">${title}</h1>` : ""}${lede ? `<p class="lede">${lede}</p>` : ""}${chips}${opts.noFilters ? "" : filterBar(f, opts)}
    ${opts.top || ""}<div class="grid" id="grid"></div><div id="moreWrap"></div>${opts.empty && !items.length ? `<p class="empty">${opts.empty}</p>` : ""}${signup()}${footer()}`;
  const c = $("#count"); if (c) c.textContent = `${items.length.toLocaleString()} videos`;
  more();
}
function more() {
  const g = $("#grid"); if (!g || !gridState) return;
  const { items } = gridState, next = items.slice(gridState.shown, gridState.shown + PAGE);
  g.insertAdjacentHTML("beforeend", next.map((v, i) => card(v, gridState.shown + i)).join(""));
  gridState.shown += next.length;
  $("#moreWrap").innerHTML = gridState.shown < items.length ? `<button class="more" data-more>Show more</button>` : "";
}

/* ---------- views ---------- */
const main = $("#main");
const homeChips = () => [["", "All"], ...(lists.liked.size || lists.follow.size ? [["foryou", "For you"]] : []), ["podcast", "Podcasts"], ["interview", "Interviews"], ["keynote", "Keynotes"], ["lecture", "Lectures"], ["panel", "Panels"], ["shareholder", "Shareholder Q&A"], ["testimony", "Testimony"], ["hi", "Hindi"], ["new", "New this week"]];
const notLegendOnly = v => !v.p.every(q => P[q]?.leg);
const views = {
  home() {
    const f = readFilters(); let list = V.filter(notLegendOnly), keep = false;
    if (f.chip === "foryou") { list = forYou(); keep = true; }
    else if (f.chip === "hi") list = list.filter(v => v.la === "hi");
    else if (f.chip === "new") list = list.filter(v => Date.now() - v._ts < 7 * 864e5);
    else if (f.chip) list = list.filter(v => v.ty === f.chip);
    const plain = !f.chip && !["date","type","dur","person","alive","nw","lang","gem","ever"].some(k => f[k]);
    renderGrid("", "", list, { chips: homeChips(), keepOrder: keep, top: plain ? shelf(S.slice(0, 16), "Shorts", "/shorts") : "", empty: f.chip === "foryou" ? "Like a few videos and this fills with more like them." : "Nothing matches these filters." });
    document.title = "BillionTube: billionaires, in their own words";
  },
  shorts() {
    const f = readFilters(), q = new URLSearchParams(location.search);
    let list = f.person ? S.filter(x => x.p.includes(f.person)) : S.slice();
    const start = q.get("s");
    if (start && shortById.get(start) && !list.some(x => x.i === start)) list.unshift(shortById.get(start));
    if (start) { const k = list.findIndex(x => x.i === start); if (k > 0) list = list.slice(k).concat(list.slice(0, k)); }
    shortsFeed(list, start);
  },
  trending() { renderGrid("Trending", "Views gained over the last 7 days, per day. Videos from the last month only.", V.filter(v => Date.now() - v._ts < 30 * 864e5), { sort: "trending" }); },
  rising() {
    const rs = Object.values(P).filter(p => p.rsn).sort((a, b) => b.rs - a.rs);
    const top = `<div class="pgrid" style="margin-bottom:22px">${rs.slice(0, 12).map(p => `<a class="pcard" href="/p/${p.s}/" data-link><span class="n">☀ ${esc(p.n)}</span><span class="d">${esc(p.d || "")}</span><span class="k">${fmtUSD(p.nw)} · ${p.cnt} videos · score ${Math.round(p.rs * 100)}</span></a>`).join("")}</div>`;
    const set = new Set(rs.map(p => p.q));
    renderGrid("Rising Suns", "Newer and fast-rising billionaires: lots of recent appearances, fast-growing views, newly minted fortunes. How we score this is on the About page.", V.filter(v => v.p.some(q => set.has(q))), { top, sort: "new" });
  },
  legends() { renderGrid("Legends", "Billionaires who have died. Archival footage of historical titans appears only here.", V.filter(v => v.p.some(q => P[q] && !P[q].liv)), { sort: "views" }); },
  longs() { renderGrid("Longs", "Over an hour. Long-form conversations, full keynotes, complete shareholder meetings.", V.filter(v => v.d >= 3600 && notLegendOnly(v))); },
  liked() { renderGrid("Liked", "Stored only in this browser.", [...lists.liked].map(id => byId.get(id)).filter(Boolean).reverse(), { keepOrder: true, empty: "Tap ♥ on any video to keep it here." }); },
  later() { renderGrid("Watch later", "Stored only in this browser.", [...lists.later].map(id => byId.get(id)).filter(Boolean).reverse(), { keepOrder: true, empty: "Tap ⏱ on any video to save it for later." }); },
  history() {
    const list = lists.history.slice().reverse().map(h => byId.get(h[0])).filter(Boolean);
    renderGrid("History", `Stored only in this browser. <button class="reset" data-clear-history>Clear history</button>`, list, { keepOrder: true, empty: "Videos you open appear here." });
  },
  people() {
    const f = readFilters(); const q = (f.q || "").toLowerCase();
    let ps = Object.values(P).filter(p => p.cnt && (!q || p.n.toLowerCase().includes(q)));
    const s = f.sort || "videos";
    ps.sort(s === "worth" ? (a, b) => (b.nw || 0) - (a.nw || 0) : s === "name" ? (a, b) => a.n.localeCompare(b.n) : s === "rising" ? (a, b) => b.rs - a.rs : (a, b) => b.cnt - a.cnt);
    main.innerHTML = `<h1 class="page">People</h1><p class="lede">${ps.length} billionaires who speak on video in this catalog.</p>
      <div class="filters"><input data-pq placeholder="Filter by name" value="${esc(f.q || "")}" style="background:var(--bg2);border:1px solid var(--line);border-radius:8px;padding:6px 10px">
      <select data-psort><option value="videos">Most videos</option><option value="worth" ${s === "worth" ? "selected" : ""}>Net worth</option><option value="rising" ${s === "rising" ? "selected" : ""}>Rising</option><option value="name" ${s === "name" ? "selected" : ""}>Name</option></select></div>
      <div class="pgrid">${ps.map(p => `<a class="pcard" href="/p/${p.s}/" data-link><span class="n">${p.rsn ? "☀ " : ""}${esc(p.n)}${lists.follow.has(p.q) ? " ★" : ""}</span><span class="d">${esc(p.d || "")}</span><span class="k">${fmtUSD(p.nw)}${p.nwd ? " (" + esc(p.nwd.slice(0, 4)) + ")" : ""} · ${p.cnt} video${p.cnt > 1 ? "s" : ""}${p.liv ? "" : " · deceased"}</span></a>`).join("")}</div>${footer()}`;
    document.title = "People · BillionTube";
  },
  person(slug) {
    const p = bySlug.get(slug); if (!p) return views.notfound();
    const vs = V.filter(v => v.p.includes(p.q)).sort((a, b) => b._ts - a._ts);
    if (!vs.length && !p.sh) return views.notfound();
    const yrs = {}; vs.forEach(v => (yrs[v.u.slice(0, 4)] ||= []).push(v));
    const f = lists.follow.has(p.q);
    main.innerHTML = `<div class="person-head"><div class="av">${esc(initials(p.n))}</div><div style="flex:1;min-width:240px">
      <h1>${esc(p.n)}</h1><div class="facts">${[p.d, p.by ? "born " + p.by : "", p.liv ? "" : "deceased", p.ind, p.self === true ? "self-made" : p.self === false ? "inherited wealth" : ""].filter(Boolean).map(esc).join(" · ")}</div>
      <div class="facts" style="margin-top:4px">${p.nw ? `<span class="nw" style="background:var(--acc);color:var(--accfg);padding:1px 8px;border-radius:9px;font-weight:700">${fmtUSD(p.nw)}</span> <a href="${esc(p.nwu)}" target="_blank" rel="noopener" style="color:var(--fg3)">${esc(p.nws)}${p.nwd ? ", " + esc(p.nwd) : ""}</a>` : ""}</div>
      <div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap"><button class="pill ${f ? "on" : ""}" data-follow="${p.q}">${f ? "★ Following" : "☆ Follow"}</button>
      <a class="pill" target="_blank" rel="noopener" href="https://www.youtube.com/watch_videos?video_ids=${vs.slice(0, 50).map(v => v.i).join(",")}">▶ Play all on YouTube</a>
      ${p.wp ? `<a class="pill" href="${esc(p.wp)}" target="_blank" rel="noopener">Wikipedia</a>` : ""}</div></div></div>
      <div class="bio">${(p.bio || "").split(/\n\n+/).map(x => `<p>${esc(x)}</p>`).join("")}</div>
      ${shelf(S.filter(x => x.p.includes(p.q)).slice(0, 20), "Shorts", `/shorts?person=${p.q}`)}
      <h2 style="font-size:18px;margin-top:26px">Every appearance (${vs.length})</h2>
      <div class="timeline">${Object.keys(yrs).sort().reverse().map(y => `<div class="yr">${y}</div><div class="grid">${yrs[y].map(card).join("")}</div>`).join("")}</div>
      ${signup()}${footer()}`;
    document.title = `${p.n}: every video where they speak · BillionTube`;
  },
  watch(id) {
    const v = byId.get(id); if (!v) return views.notfound();
    lists.history = lists.history.filter(h => h[0] !== id); lists.history.push([id, Date.now()]); if (lists.history.length > 500) lists.history.shift(); saveList("history");
    const ppl = v.p.map(q => P[q]).filter(Boolean);
    const moreFrom = V.filter(x => x.i !== id && x.p.some(q => v.p.includes(q))).sort((a, b) => b.b - a.b).slice(0, 12);
    const same = (v.dup || []).map(d => d);
    main.innerHTML = `<div class="watch"><div>
      <div class="player"><iframe src="https://www.youtube-nocookie.com/embed/${v.i}?rel=0&modestbranding=1" title="${esc(v.t)}" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe></div>
      <h1>${esc(v.t)}</h1>
      <div class="wbar"><span>${esc(v.c)}</span><span>· ${fmtN(v.v)} views · ${esc(v.u)} · ${fmtDur(v.d)}</span><span class="sp"></span>
        <button class="pill ${lists.liked.has(id) ? "on" : ""}" data-act="liked" data-id="${id}">♥ Like</button>
        <button class="pill ${lists.later.has(id) ? "on" : ""}" data-act="later" data-id="${id}">⏱ Later</button>
        <a class="pill" href="https://www.youtube.com/watch?v=${id}" target="_blank" rel="noopener">Open on YouTube ↗</a></div>
      <div class="bb">${ppl.map(p => `<div class="who"><a href="/p/${p.s}/" data-link>${esc(p.n)}</a>${p.nw ? `<span class="nw">${fmtUSD(p.nw)}</span>` : ""}<span class="src">${p.nws ? `<a href="${esc(p.nwu)}" target="_blank" rel="noopener">${esc(p.nws)}</a>` : ""}${p.nwd ? ", " + esc(p.nwd) : ""}${p.liv ? "" : " · deceased"}</span></div>`).join("")}
        ${v.s ? `<p class="sum">${esc(v.s)}</p>` : ""}<p class="rsn">Why it's here: ${esc(v.r)}</p></div>
      ${same.length ? `<div class="side-list"><h3>Same event elsewhere</h3>${same.map(d => `<div class="mini"><a class="thumb" href="https://www.youtube.com/watch?v=${d.i}" target="_blank" rel="noopener"><img loading="lazy" src="${thumb(d.i)}" alt=""></a><div><h4>${esc(d.t)}</h4><div class="sub">${esc(d.c)} · reupload/alternate</div></div></div>`).join("")}</div>` : ""}
      </div><aside class="side-list"><h3>More from ${esc(ppl.map(p => p.n).join(" & "))}</h3>
      ${moreFrom.map(x => `<div class="mini"><a class="thumb" href="/watch/${x.i}" data-link><img loading="lazy" src="${thumb(x.i)}" alt=""><span class="dur">${fmtDur(x.d)}</span></a><div><a href="/watch/${x.i}" data-link><h4>${esc(x.t)}</h4></a><div class="sub">${esc(x.c)} · ${fmtN(x.v)} views · ${ago(x._ts)}</div></div></div>`).join("") || '<p class="empty">No other videos yet.</p>'}
      </aside></div>${signup()}${footer()}`;
    document.title = `${v.t} · BillionTube`;
    window.scrollTo(0, 0);
  },
  categories() {
    main.innerHTML = `<h1 class="page">Categories</h1><p class="lede">By industry and by format.</p>
      <h2 style="font-size:16px">Industry</h2><div class="cat">${C.cats.filter(c => c.kind === "industry").map(c => `<a href="/c/${c.k}" data-link><b>${esc(c.n)}</b><span>${c.count} videos</span></a>`).join("")}</div>
      <h2 style="font-size:16px;margin-top:22px">Format</h2><div class="cat">${C.cats.filter(c => c.kind === "type").map(c => `<a href="/c/${c.k}" data-link><b>${esc(c.n)}</b><span>${c.count} videos</span></a>`).join("")}</div>${footer()}`;
    document.title = "Categories · BillionTube";
  },
  category(k) {
    const c = C.cats.find(c => c.k === k); if (!c) return views.notfound();
    const ids = new Set(c.ids); renderGrid(esc(c.n), "", V.filter(v => ids.has(v.i)));
  },
  playlists() {
    main.innerHTML = `<h1 class="page">Playlists</h1><p class="lede">Rebuilt every day from the catalog.</p><div class="cat">${C.playlists.map(p => `<a href="/pl/${p.k}" data-link><b>${esc(p.n)}</b><span>${esc(p.d)} · ${p.ids.length} videos</span></a>`).join("")}</div>${footer()}`;
    document.title = "Playlists · BillionTube";
  },
  playlist(k) {
    const p = C.playlists.find(p => p.k === k); if (!p) return views.notfound();
    const list = p.ids.map(id => byId.get(id)).filter(Boolean);
    renderGrid(esc(p.n), `${esc(p.d)} <a class="pill" style="margin-left:8px" target="_blank" rel="noopener" href="https://www.youtube.com/watch_videos?video_ids=${list.slice(0, 50).map(v => v.i).join(",")}">▶ Play all on YouTube</a>`, list, { keepOrder: true });
  },
  settings() {
    main.innerHTML = `<h1 class="page">Settings</h1><div class="settings">
      <label><input type="checkbox" data-set="light" ${settings.theme === "light" ? "checked" : ""}> Light theme</label>
      <label><input type="checkbox" data-set="hideWatched" ${settings.hideWatched ? "checked" : ""}> Hide videos I've already opened</label>
      <label>Default sort <select data-set="sort">${Object.entries(SORTS).map(([a, b]) => `<option value="${a}" ${settings.sort === a ? "selected" : ""}>${b}</option>`).join("")}</select></label>
      <p class="lede" style="margin-top:20px">Likes, history, watch later and follows are stored only in this browser. Nothing is sent anywhere.</p>
      <button class="pill" data-export>Export my lists</button> <button class="pill" data-wipe>Delete all my local data</button></div>${footer()}`;
    document.title = "Settings · BillionTube";
  },
  about() {
    const s = C.stats;
    main.innerHTML = `<div class="prose"><h1 class="page">About BillionTube</h1>
      <div class="stats">${[["videos", "videos"], ["people", "billionaires"], ["hours", "hours of talk"], ["channels", "channels"], ["new7", "added this week"], ["langs", "languages"]].map(([k, l]) => `<div class="stat"><b>${(s[k] || 0).toLocaleString()}</b><span>${l}</span></div>`).join("")}</div>
      ${C.about_html}</div>${signup()}${footer()}`;
    document.title = "About · BillionTube";
  },
  notfound() { main.innerHTML = `<h1 class="page">Not found</h1><p class="lede">That page or video isn't in the catalog (it may have been removed from YouTube). <a href="/" data-link>Go home</a>.</p>`; },
  async search(q) {
    main.innerHTML = `<p class="lede">Searching…</p>`;
    const res = await search(q);
    renderGrid(`Results for “${esc(q)}”`, "", res, { keepOrder: true, empty: "No matches. Try a person, a company or a topic." });
    document.title = `${q} · BillionTube`;
  },
};

/* ---------- router ---------- */
const NAV = [["/", "⌂", "Home"], ["/shorts", "▮", "Shorts"], ["/trending", "↗", "Trending"], ["/rising", "☀", "Rising Suns"], ["/legends", "◷", "Legends"], ["/people", "☺", "People"], ["/longs", "≡", "Longs (>1h)"], ["-"], ["/liked", "♥", "Liked"], ["/history", "↺", "History"], ["/later", "⏱", "Watch later"], ["-"], ["/categories", "▦", "Categories"], ["/playlists", "▶", "Playlists"], ["/settings", "⚙", "Settings"], ["/about", "ⓘ", "About"]];
function sidebar() {
  const fol = [...lists.follow].map(q => P[q]).filter(Boolean);
  $("#side").innerHTML = NAV.map(n => n[0] === "-" ? "<hr>" : `<a href="${n[0]}" data-link class="${location.pathname === n[0] ? "on" : ""}"><span class="ic">${n[1]}</span>${n[2]}</a>`).join("")
    + (fol.length ? `<h4>Following</h4><div class="follow">${fol.map(p => `<a href="/p/${p.s}/" data-link>${esc(p.n)}</a>`).join("")}</div>` : "");
}
function route() {
  document.body.classList.remove("nav");
  const path = location.pathname.replace(/\/+$/, "") || "/";
  const q = readFilters().q;
  let m;
  if (path === "/search" && q) views.search(q);
  else if ((m = path.match(/^\/watch\/([\w-]{11})$/))) views.watch(m[1]);
  else if ((m = path.match(/^\/p\/([\w-]+)$/))) views.person(m[1]);
  else if ((m = path.match(/^\/c\/([\w-]+)$/))) views.category(m[1]);
  else if ((m = path.match(/^\/pl\/([\w-]+)$/))) views.playlist(m[1]);
  else { const k = { "/": "home", "/shorts": "shorts", "/trending": "trending", "/rising": "rising", "/legends": "legends", "/people": "people", "/longs": "longs", "/liked": "liked", "/history": "history", "/later": "later", "/categories": "categories", "/playlists": "playlists", "/settings": "settings", "/about": "about" }[path]; (views[k] || views.notfound)(); }
  sidebar(); sel = -1;
  if (!/^\/watch\//.test(path)) window.scrollTo(0, 0);
}
function go(href) { history.pushState(null, "", href); route(); }

/* ---------- interactions ---------- */
let toastT;
function toast(t) { const el = $("#toast"); el.textContent = t; el.classList.add("on"); clearTimeout(toastT); toastT = setTimeout(() => el.classList.remove("on"), 1400); }
function toggle(k, id) { const s = lists[k]; s.has(id) ? s.delete(id) : s.add(id); saveList(k); $$(`[data-id="${id}"] [data-act="${k}"], [data-act="${k}"][data-id="${id}"]`).forEach(b => b.classList.toggle("on", s.has(id))); toast(s.has(id) ? (k === "liked" ? "Liked" : "Saved to Watch later") : "Removed"); }
document.addEventListener("click", e => {
  const a = e.target.closest("a[data-link]");
  if (a && !e.metaKey && !e.ctrlKey && !e.shiftKey && a.origin === location.origin) { e.preventDefault(); go(a.getAttribute("href")); return; }
  const t = e.target.closest("button,[data-chip]"); if (!t) return;
  if (t.dataset.act) { const id = t.dataset.id || t.closest("[data-id]")?.dataset.id; toggle(t.dataset.act, id); }
  else if ("why" in t.dataset) t.closest(".card").classList.toggle("showwhy");
  else if ("more" in t.dataset) more();
  else if ("sound" in t.dataset) { isMuted() ? unmuteNow() : muteNow(); }
  else if (t.dataset.sperson !== undefined) { history.replaceState(null, "", "/shorts" + (t.dataset.sperson ? "?person=" + t.dataset.sperson : "")); route(); }
  else if (t.dataset.chip !== undefined) { const f = readFilters(); f.chip = t.dataset.chip; writeFilters(f); route(); }
  else if ("reset" in t.dataset) { history.replaceState(null, "", location.pathname); route(); }
  else if (t.dataset.follow) { const q = t.dataset.follow; lists.follow.has(q) ? lists.follow.delete(q) : lists.follow.add(q); saveList("follow"); route(); }
  else if ("clearHistory" in t.dataset) { lists.history = []; saveList("history"); route(); }
  else if ("export" in t.dataset) { const b = new Blob([JSON.stringify({ liked: [...lists.liked], later: [...lists.later], follow: [...lists.follow], history: lists.history }, null, 1)], { type: "application/json" }); const u = URL.createObjectURL(b); const x = document.createElement("a"); x.href = u; x.download = "billiontube-lists.json"; x.click(); }
  else if ("wipe" in t.dataset) { if (confirm("Delete likes, history, watch later and follows from this browser?")) { ["liked", "later", "follow"].forEach(k => lists[k].clear()); lists.history = []; ["liked", "later", "follow", "history"].forEach(saveList); route(); } }
  else if ("ftoggle" in t.dataset) $(".filters")?.classList.toggle("open");
  else if (t.id === "burger") document.body.classList.toggle("nav");
  else if (t.id === "themeBtn") { settings.theme = settings.theme === "light" ? "dark" : "light"; LS.set("settings", settings); applyTheme(); }
});
document.addEventListener("change", e => {
  const t = e.target;
  if (t.dataset.f) { const f = readFilters(); f[t.dataset.f] = t.value; writeFilters(f); route(); }
  else if (t.dataset.psort !== undefined) { const f = readFilters(); f.sort = t.value; writeFilters(f); route(); }
  else if (t.dataset.set) { if (t.dataset.set === "light") settings.theme = t.checked ? "light" : "dark"; else settings[t.dataset.set] = t.type === "checkbox" ? t.checked : t.value; LS.set("settings", settings); applyTheme(); }
});
document.addEventListener("input", e => { if (e.target.dataset.pq !== undefined) { const f = readFilters(); f.q = e.target.value; writeFilters(f); const pos = e.target.selectionStart; views.people(); const i = $("[data-pq]"); i.focus(); i.setSelectionRange(pos, pos); } });
$("#scrim").addEventListener("click", () => document.body.classList.remove("nav"));
$("#sform").addEventListener("submit", e => { e.preventDefault(); const q = $("#q").value.trim(); if (q) go("/search?q=" + encodeURIComponent(q)); });
$("#q").addEventListener("focus", () => { if (C && !embLoading) loadEmb(); }, { once: true });
window.addEventListener("popstate", route);

/* keyboard: ? help, / search, j/k move, enter/o open, l like, w later, esc */
let sel = -1;
function select(d) { const cards = $$(".card"); if (!cards.length) return; sel = Math.max(0, Math.min(cards.length - 1, sel + d)); cards.forEach(c => c.classList.remove("sel")); cards[sel].classList.add("sel"); cards[sel].scrollIntoView({ block: "nearest", behavior: "smooth" }); if (sel >= cards.length - 3 && $("[data-more]")) more(); }
document.addEventListener("keydown", e => {
  if (e.target.matches("input,select,textarea")) { if (e.key === "Escape") e.target.blur(); return; }
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const cur = $$(".card")[sel];
  switch (e.key) {
    case "/": e.preventDefault(); $("#q").focus(); break;
    case "?": $("#help").classList.toggle("on"); break;
    case "Escape": $("#help").classList.remove("on"); document.body.classList.remove("nav"); break;
    case "j": case "k": {
      const feed = $("#sfeed");
      if (feed) { feed.scrollBy({ top: (e.key === "j" ? 1 : -1) * feed.clientHeight, behavior: "smooth" }); break; }
      select(e.key === "j" ? 1 : -1); break; }
    case "Enter": case "o": if (cur) go("/watch/" + cur.dataset.id); break;
    case "l": if (cur) toggle("liked", cur.dataset.id); else if (/^\/watch\//.test(location.pathname)) toggle("liked", location.pathname.split("/")[2]); break;
    case "w": if (cur) toggle("later", cur.dataset.id); else if (/^\/watch\//.test(location.pathname)) toggle("later", location.pathname.split("/")[2]); break;
    case "g": go("/"); break;
  }
});
$("#help").addEventListener("click", e => { if (e.target.id === "help") e.currentTarget.classList.remove("on"); });

load().then(() => { const q = readFilters().q; if (q && location.pathname === "/search") $("#q").value = q; route(); })
      .catch(e => { main.innerHTML = `<p class="empty">Couldn't load the catalog. ${esc(e.message)}</p>`; });
})();
