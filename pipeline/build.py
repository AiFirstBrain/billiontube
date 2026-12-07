"""Build the static site from data/: ranking, Rising Suns, dedupe, pages, digest, zip.

python pipeline/build.py            # writes site/data/*, site/p/*, site/digests/*, roster/roster.yaml
"""
import json, math, re, sys, shutil, zipfile, datetime as dt, html
from collections import defaultdict, Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import store, yaml

ROOT = store.ROOT
SITE = ROOT / "site"
NOW = dt.datetime.now(dt.timezone.utc)
TODAY = NOW.date()
import hashlib as _h
# asset version = hash of the actual files, so every change to app.js/style.css busts browser caches
VER = _h.sha1(b"".join((Path(__file__).resolve().parents[1] / "site" / f).read_bytes()
                      for f in ("app.js", "style.css", "config.js"))).hexdigest()[:10]
E = html.escape

# ---------------------------------------------------------------- helpers
def slugify(s):
    s = re.sub(r"[^\w\s-]", "", re.sub(r"[̀-ͯ]", "", __import__("unicodedata").normalize("NFKD", s))).strip().lower()
    return re.sub(r"[\s_-]+", "-", s) or "x"


def age_days(v):
    return max((NOW - dt.datetime.fromisoformat(v["published"].replace("Z", "+00:00"))).total_seconds() / 86400, 0.5)


TYPE_RX = [
    ("testimony", r"\btestif|\btestimony\b|\bhearing\b|\bsenate\b|\bcongress(ional)?\b|\bparliament"),
    ("shareholder", r"\bshareholder|\bannual meeting\b|\bagm\b|\bearnings call\b|\binvestor day\b"),
    ("keynote", r"\bkeynote\b|\bunveil|\blaunch event\b|\bgtc\b|\bcomputex\b|\bconnect 20\d\d\b|\bdev ?day\b|\bai day\b|\bevent\b"),
    ("lecture", r"\blecture\b|\bcommencement\b|\bclass\b|\bcourse\b|\buniversity\b|\bschool of\b|\bstanford\b|\bharvard\b|\bwharton\b|\bmit\b|\bted\b|\btedx\b|\bunion\b"),
    ("panel", r"\bpanel\b|\bdebate\b|\bsummit\b|\bdavos\b|\bforum\b|\bconference\b"),
    ("podcast", r"\bpodcast\b|\bep\.?\s?\d+|\bepisode\b|#\d+|\bshow\b"),
    ("interview", r"\binterview|\bsits down\b|\bconversation\b|\bfireside\b|\bq&a\b|\bexclusive\b|\bspeaks\b|\btalks\b"),
]
PODCAST_CHANNELS = {"Lex Fridman", "All-In Podcast", "Acquired", "Tim Ferriss", "The Diary Of A CEO", "20VC with Harry Stebbings",
                    "Dwarkesh Patel", "The Logan Bartlett Show", "Lenny's Podcast", "PowerfulJRE", "Bg2 Pod", "TBPN",
                    "The Knowledge Project Podcast", "My First Million", "Raj Shamani", "BeerBiceps", "Nikhil Kamath",
                    "Cheeky Pint", "Peter H. Diamandis", "Valuetainment", "Tom Bilyeu", "Business Breakdowns"}


def vtype(v, legend):
    t = v["title"].lower()
    if legend and (v.get("tier") == "archive" or v["published"][:4] < "2000" or "archive" in t or "footage" in t):
        return "archival"
    for k, rx in TYPE_RX:
        if re.search(rx, t):
            if k in ("podcast",) and v["channel"] not in PODCAST_CHANNELS and "podcast" not in t:
                continue
            return k
    if v["channel"] in PODCAST_CHANNELS:
        return "podcast"
    if v.get("tier") == "news":
        return "interview"
    if v["channel"] in ("TED", "TEDx Talks"):
        return "lecture"
    return "interview"


def fmt_dur(sec):
    h, m = divmod(round(sec / 60), 60)
    return f"{h} h {m} min" if h else f"{m} min"


def topic(v, names):
    t = v["title"]
    t = re.sub(r"\s*[|｜]\s*.*$", "", t) if len(re.sub(r"\s*[|｜]\s*.*$", "", t)) > 12 else t
    for n in names:
        t = re.sub(re.escape(n) + r"('s)?\s*[:\-–—]?\s*", "", t, flags=re.I)
    t = re.sub(r"^(on|with|interview|full interview|exclusive)\s*[:\-–—]?\s*", "", t.strip(" -–—:|"), flags=re.I)
    t = re.sub(r"\s*\(?(full|official)\)?\s*(video|interview|episode)?\s*$", "", t, flags=re.I).strip(" -–—:|\"'")
    return t


def summary(v, people, ty):
    """Template summary (factual, no generation). Weekly review may overwrite with data/summaries.json."""
    names = [p["name"] for p in people]
    who = " and ".join(names) if len(names) < 3 else ", ".join(names[:-1]) + " and " + names[-1]
    tp = topic(v, names)
    kind = {"podcast": "podcast conversation", "interview": "interview", "keynote": "keynote", "lecture": "talk",
            "panel": "panel discussion", "shareholder": "shareholder meeting Q&A", "testimony": "testimony",
            "archival": "archival footage"}[ty]
    where = "their own channel" if v["channel"] in names else v["channel"]
    s = f"{who} in a {fmt_dur(v['duration'])} {kind} on {where}, {dt.date.fromisoformat(v['published'][:10]).strftime('%B %Y')}"
    tp = tp[:140].rstrip(" .?!,;:")
    if tp and len(tp) > 8 and tp.lower() not in who.lower():
        s += f". Title topics: {tp}"
    return s + "."


def pct_rank(vals):
    s = sorted(vals)
    n = len(s)
    import bisect
    return [bisect.bisect_left(s, x) / max(n - 1, 1) for x in vals]


# ---------------------------------------------------------------- dedupe
def tokens(t):
    return set(w for w in re.findall(r"[a-z0-9]+", t.lower()) if len(w) > 2 and w not in {"the", "and", "with", "full", "interview", "podcast", "video"})


TIER_RANK = {"official": 0, "show": 1, "news": 2, "archive": 3, "unknown": 4}


def dedupe(videos):
    """Group reuploads of the same event: same person, duration within 3% (or 20s), similar title.
    Keep the original: best trust tier, then earliest upload."""
    by_person = defaultdict(list)
    for v in videos:
        for q in v["people"][:1]:
            by_person[q].append(v)
    parent = {v["id"]: v["id"] for v in videos}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for q, vs in by_person.items():
        vs.sort(key=lambda v: v["duration"])
        for i, a in enumerate(vs):
            for b in vs[i + 1:]:
                if b["duration"] - a["duration"] > max(20, 0.03 * a["duration"]):
                    break
                ta, tb = tokens(a["title"]), tokens(b["title"])
                jac = len(ta & tb) / max(len(ta | tb), 1)
                ya, yb = set(re.findall(r"\b(?:19|20)\d\d\b", a["title"])), set(re.findall(r"\b(?:19|20)\d\d\b", b["title"]))
                if ya and yb and not (ya & yb):
                    continue  # "GTC 2022" vs "GTC 2025": different events
                dd = abs(a["duration"] - b["duration"]) / max(a["duration"], 1)
                days = abs((dt.date.fromisoformat(a["published"][:10]) - dt.date.fromisoformat(b["published"][:10])).days)
                same = (dd <= 0.03 and jac >= 0.5) or (dd <= 0.01 and jac >= 0.3)
                if days > 14:
                    same = dd <= 0.01 and jac >= 0.6 or (a["channel"] == b["channel"] and dd <= 0.005)
                if same:
                    parent[find(a["id"])] = find(b["id"])
    groups = defaultdict(list)
    for v in videos:
        groups[find(v["id"])].append(v)
    keep, dups = [], {}
    for g in groups.values():
        g.sort(key=lambda v: (TIER_RANK.get(v["tier"], 4), v["published"]))
        keep.append(g[0])
        dups[g[0]["id"]] = g[1:]
    return keep, dups


# ---------------------------------------------------------------- scoring
def score(videos, people):
    hist = store.load("state/views_history.json", {})
    for v in videos:
        a = age_days(v)
        v["_age"] = a
        v["_vel"] = v["views"] / a
        h = hist.get(v["id"], [])
        week = [x for x in h if (TODAY - dt.date.fromisoformat(x[0])).days >= 6]
        if week:
            d0, v0 = week[-1]
            v["_trend"] = max(v["views"] - v0, 0) / max((TODAY - dt.date.fromisoformat(d0)).days, 1)
        else:
            v["_trend"] = v["_vel"] * (1 if a < 30 else 0.2)
        v["_perf"] = math.log10(1 + v["_vel"]) - 0.5 * math.log10(1 + v.get("channel_subs", 0))
        v["_ratio"] = v["likes"] / v["views"] if v["views"] > 300 else 0
    perf = pct_rank([v["_perf"] for v in videos]) if videos else []
    vel = pct_rank([v["_vel"] for v in videos]) if videos else []
    ratio = pct_rank([v["_ratio"] for v in videos]) if videos else []
    views_p = pct_rank([v["views"] for v in videos]) if videos else []
    for i, v in enumerate(videos):
        v["_perfp"], v["_velp"], v["_ratiop"], v["_viewsp"] = perf[i], vel[i], ratio[i], views_p[i]
    return videos


def rising_suns(videos, people):
    """score = new appearances (90d) + view velocity of their videos + newly-minted + youth; manual overrides."""
    manual = yaml.safe_load((ROOT / "rising_suns.yaml").read_text()) if (ROOT / "rising_suns.yaml").exists() else {}
    manual = manual or {}
    boost, block = set(manual.get("boost", []) or []), set(manual.get("exclude", []) or [])
    per = defaultdict(list)
    for v in videos:
        for q in v["people"]:
            per[q].append(v)
    raw = {}
    for q, vs in per.items():
        p = people.get(q)
        if not p or not p.get("living", True):
            continue
        recent = [v for v in vs if v["_age"] <= 90]
        n_recent = min(len(recent), 10) / 10
        vel = sum(v["_perfp"] for v in recent) / len(recent) if recent else 0
        first = min((o.get("date") or "9999")[:4] for o in p.get("nw_obs", [])) if p.get("nw_obs") else "9999"
        minted = 1.0 if first != "9999" and int(first) >= TODAY.year - 2 else 0.0
        age = TODAY.year - p["birth_year"] if p.get("birth_year") else 60
        youth = max(0.0, min(1.0, (60 - age) / 30))
        raw[q] = 0.4 * n_recent + 0.25 * vel + 0.2 * minted + 0.15 * youth
    out = {}
    ranked = sorted(raw, key=lambda q: -raw[q])
    top = set(ranked[:40])
    for q in raw:
        s = raw[q] + (0.5 if q in boost else 0)
        out[q] = {"score": round(min(s, 1.0), 3), "rising": (q in top or q in boost) and q not in block and raw[q] > 0.25}
    store.save("rising_suns_scores.json", out)
    return out


def best_first(v, rs):
    rec = math.exp(-v["_age"] / 180)
    rboost = max((rs.get(q, {}).get("score", 0) for q in v["people"] if rs.get(q, {}).get("rising")), default=0)
    m = v["duration"] / 60
    subst = 1.0 if 20 <= m <= 180 else 0.6 if 10 <= m < 20 or 180 < m <= 240 else 0.2
    ever = 1.0 if v["_age"] > 730 and v["_velp"] > 0.8 else 0.0
    return 0.35 * rec + 0.30 * v["_perfp"] + 0.15 * rboost + 0.12 * subst + 0.08 * ever


ABOUT = """
<h2>Why this exists</h2>
<p>People who built (or inherited) billion-dollar fortunes talk a lot on camera: on podcasts, in keynotes, at shareholder
meetings, in front of Congress. Most of what YouTube surfaces about them is commentary, reaction videos and motivational
edits. BillionTube keeps only the source: videos where the billionaire is actually speaking.</p>
<h2>Who counts as a billionaire</h2>
<p>Anyone who was a US-dollar billionaire at any point, according to Wikipedia's per-country net-worth lists and Wikidata's
net-worth statements. Every badge shows the figure, its source and its date. People who have died are in <a href="/legends" data-link>Legends</a>;
historical titans appear only there, and only in real archival footage.</p>
<h2>What gets in</h2>
<ul><li>The billionaire speaks, as a guest or as the host.</li>
<li>No commentary, reactions, compilations, motivational edits, AI voices or deepfakes, and no crypto "giveaway" streams.</li>
<li>No clips under 4 minutes, except rare archival footage.</li>
<li>No news-channel live coverage or multi-hour news shows, where anchors mostly talk around the person. Hearings come from unedited feeds such as C-SPAN.</li>
<li>The original upload is kept. Reuploads of the same event are listed under "Same event elsewhere".</li></ul>
<p>Every video carries a "why it's here" line. Videos come from a curated list of official channels, known shows and major
news outlets, plus a small number of searches each day. A video is added automatically only when it comes from a trusted
channel, names exactly one billionaire in its title and runs at least 10 minutes. Everything else goes to a human review
queue that is cleared weekly. Transcripts are never scraped.</p>
<h2>Shorts</h2>
<p>Short clips (up to 3 minutes) live in their own vertical feed, never in the main grid. The rules are stricter, because short
clips are where fan edits, AI voices and "motivation" reposts live. A short comes only from a curated official channel or known
show, never from news channels or unknown uploaders. The billionaire must be the speaker named at the start of the title, the
channel's billionaire host, or the short must be a clip of a full conversation already in the catalog. When it is, a "Watch the
full conversation" button takes you there. Each channel can contribute at most 30 shorts, and the feed never shows the same
person or channel twice in a row.</p>
<h2>How "Best first" ranks videos</h2>
<pre>best = 0.35 × recency          (e^(−age_days / 180))
     + 0.30 × performance      (percentile of log10(views/day) − ½·log10(channel subscribers))
     + 0.15 × Rising Sun boost (the person's Rising Sun score, if they are one)
     + 0.12 × substance        (1.0 for 20–180 min, 0.6 for 10–20 or 180–240 min, else 0.2)
     + 0.08 × evergreen        (older than 2 years and still in the top 20% for views/day)</pre>
<p>Dividing by channel size means a strong video on a small podcast can outrank an average one on a giant news channel.</p>
<h2>Rising Suns</h2>
<pre>rising = 0.40 × new appearances in the last 90 days (capped at 10)
       + 0.25 × average performance of those recent videos
       + 0.20 × newly minted (first recorded as a billionaire within the last 2 years)
       + 0.15 × youth (younger is higher, from age 60 down to 30)</pre>
<p>The top 40 living people are Rising Suns, plus manual additions and removals in <code>rising_suns.yaml</code>.</p>
<h2>Other sorts and filters</h2>
<p><b>Trending</b> is views gained per day over the last 7 days (videos from the last 30 days). <b>Hidden gems</b> are in the top
quarter for likes per view but the bottom half for views. <b>Evergreen</b> is older than 3 years and still in the top 20% for views/day.
<b>Like ratio</b> is likes per view. YouTube no longer publishes dislikes.</p>
<h2>Update schedule</h2>
<p>A GitHub Actions job runs every day at 08:10 UTC (13:40 IST). It checks every curated channel's feed, runs up to 80 searches (Rising Suns first),
refreshes the statistics of every stored video (each figure is never more than 30 days old) and removes videos that have
disappeared from YouTube. A weekly digest is written every Monday.</p>
<h2>Privacy</h2>
<p>No accounts and no ads. Likes, history, Watch later and Follow are stored only in your browser. Videos play through
youtube-nocookie.com. Visits are counted with Cloudflare Web Analytics, which uses no cookies.</p>
<h2>Fork it</h2>
<p>Everything is open. Download <a href="/billiontube-data.zip">billiontube-data.zip</a>: the catalog, roster and channel list, plus
<code>DATA.md</code>, which explains the format for people and AI agents. The code is on
<a href="https://github.com/AiFirstBrain/billiontube">GitHub</a>.</p>
"""


# ---------------------------------------------------------------- main
def main():
    pool, by = store.people_pool()
    videos = store.load("videos.json", [])
    videos = [v for v in videos if not v.get("removed")]
    summaries = store.load("summaries.json", {})
    bios = store.load("bios.json", {})
    videos = score(videos, by)
    rs = rising_suns(videos, by)
    keep, dups = dedupe(videos)

    # roster = people with at least one approved video
    counts = Counter(q for v in keep for q in v["people"])
    legend_q = {q for q in counts if by.get(q, {}).get("legend")}
    people_out, roster = {}, []
    slugs = set()
    for q in sorted(counts, key=lambda q: -counts[q]):
        p = by.get(q)
        if not p:
            continue
        obs = sorted(p.get("nw_obs", []), key=lambda o: (o.get("usd") or 0))
        best = max(obs, key=lambda o: (o.get("date") or "", o.get("usd") or 0)) if obs else {}
        peak = max((o.get("usd") or 0) for o in obs) if obs else 0
        s = slugify(p["name"])
        while s in slugs:
            s += "-" + q.lower()
        slugs.add(s)
        b = bios.get(q, {})
        people_out[q] = {"n": p["name"], "s": s, "nw": best.get("usd") or peak, "nws": best.get("source", ""), "nwu": best.get("url", ""),
                         "nwd": best.get("date", ""), "liv": p.get("living", True), "leg": bool(p.get("legend")),
                         "ind": b.get("industry") or p.get("industry", ""), "self": b.get("self_made", p.get("self_made")),
                         "by": p.get("birth_year"), "d": b.get("tagline") or (p.get("desc") or "")[:90],
                         "bio": b.get("bio") or auto_bio(p, best, counts[q]), "wp": p.get("enwiki", ""),
                         "rs": rs.get(q, {}).get("score", 0), "rsn": rs.get(q, {}).get("rising", False), "cnt": counts[q]}
        roster.append({"qid": q, "name": p["name"], "aliases": p.get("aliases", [])[:8],
                       "status": "living" if p.get("living", True) else "deceased", "died": p.get("died"),
                       "net_worth_usd": people_out[q]["nw"], "net_worth_source": people_out[q]["nws"],
                       "net_worth_url": people_out[q]["nwu"], "net_worth_date": people_out[q]["nwd"],
                       "peak_net_worth_usd": peak, "industry": people_out[q]["ind"], "self_made": people_out[q]["self"],
                       "birth_year": p.get("birth_year"), "legend": bool(p.get("legend")), "videos": counts[q],
                       "wikidata": f"https://www.wikidata.org/wiki/{q}", "wikipedia": p.get("enwiki", "")})

    # gem / evergreen
    med_views = sorted(v["views"] for v in keep)[len(keep) // 2] if keep else 0
    out_v = []
    for v in keep:
        ppl = [by[q] for q in v["people"] if q in by]
        legend = any(p.get("legend") for p in ppl)
        ty = vtype(v, legend)
        v["_b"] = best_first(v, rs)
        out_v.append({"i": v["id"], "t": v["title"], "c": v["channel"], "ci": v["channel_id"], "ct": v["tier"],
                      "p": v["people"], "d": v["duration"], "u": v["published"][:10], "v": v["views"], "l": v["likes"],
                      "la": v.get("lang", "en"), "ty": ty, "r": v["reason"],
                      "s": summaries.get(v["id"]) or summary(v, ppl, ty), "b": round(v["_b"], 4), "tr": round(v["_trend"], 1),
                      "g": int(v["_ratiop"] >= 0.75 and v["views"] <= med_views and v["duration"] >= 600),
                      "e": int(v["_age"] > 1095 and v["_velp"] >= 0.8),
                      "dup": [{"i": d["id"], "t": d["title"], "c": d["channel"]} for d in dups.get(v["id"], [])]})
    out_v.sort(key=lambda x: -x["b"])

    # categories
    cats = []
    ind = defaultdict(list)
    for v in out_v:
        for q in v["p"]:
            i = people_out.get(q, {}).get("ind")
            if i:
                ind[i].append(v["i"])
    for i, ids in sorted(ind.items(), key=lambda x: -len(x[1])):
        ids = list(dict.fromkeys(ids))
        cats.append({"k": "ind-" + slugify(i), "n": i, "kind": "industry", "count": len(ids), "ids": ids})
    tys = defaultdict(list)
    for v in out_v:
        tys[v["ty"]].append(v["i"])
    names = {"podcast": "Podcasts", "interview": "Interviews", "keynote": "Keynotes", "lecture": "Lectures & talks", "panel": "Panels",
             "shareholder": "Shareholder Q&As", "testimony": "Testimony", "archival": "Archival footage"}
    for t, ids in tys.items():
        cats.append({"k": "type-" + t, "n": names[t], "kind": "type", "count": len(ids), "ids": ids})

    # playlists
    def pl(k, n, d, pred, key=lambda v: -v["b"], limit=60):
        ids = [v["i"] for v in sorted([v for v in out_v if pred(v)], key=key)][:limit]
        return {"k": k, "n": n, "d": d, "ids": ids} if len(ids) >= 3 else None
    pr = lambda v, f: any(f(people_out.get(q, {})) for q in v["p"])
    playlists = [x for x in [
        pl("this-week", "This week", "Everything added in the last 7 days", lambda v: (TODAY - dt.date.fromisoformat(v["u"])).days <= 7, key=lambda v: v["u"], limit=100),
        pl("start-here", "Start here", "The highest-ranked conversation for each of the 30 most-watched billionaires",
           lambda v: True, limit=30),
        pl("ai", "AI builders", "Founders and CEOs building AI", lambda v: re.search(r"\bAI\b|artificial intelligence|AGI|LLM", v["t"]) is not None),
        pl("investing", "On investing", "Investors explaining how they think", lambda v: pr(v, lambda p: "financ" in (p.get("ind") or "").lower() or "invest" in (p.get("ind") or "").lower())),
        pl("shareholder", "Shareholder meetings", "Annual meetings and investor Q&As", lambda v: v["ty"] == "shareholder", key=lambda v: v["u"]),
        pl("testimony", "Under oath", "Testimony before legislatures", lambda v: v["ty"] == "testimony", key=lambda v: v["u"]),
        pl("india", "India", "Indian billionaires and Hindi-language conversations", lambda v: v["la"] == "hi" or any("india" in (by.get(q, {}).get("desc") or "").lower() for q in v["p"])),
        pl("self-made-young", "Young and self-made", "Self-made billionaires under 45", lambda v: pr(v, lambda p: p.get("self") is True and p.get("by") and TODAY.year - p["by"] < 45)),
        pl("long", "The long ones", "Conversations over two hours", lambda v: v["d"] >= 7200),
        pl("gems", "Hidden gems", "Loved by viewers, seen by few", lambda v: v["g"]),
    ] if x]
    # start-here: one per person
    seen, sh = set(), []
    for v in out_v:
        if v["p"] and v["p"][0] not in seen and not people_out[v["p"][0]]["leg"]:
            seen.add(v["p"][0]); sh.append(v["i"])
        if len(sh) >= 30:
            break
    for x in playlists:
        if x["k"] == "start-here":
            x["ids"] = sh

    stats = {"videos": len(out_v), "people": len(people_out), "hours": round(sum(v["d"] for v in out_v) / 3600),
             "channels": len({v["ci"] for v in out_v}), "new7": sum(1 for v in out_v if (TODAY - dt.date.fromisoformat(v["u"])).days <= 7),
             "langs": len({v["la"] for v in out_v})}
    # shorts: separate vertical feed; ranked by recency + views/day, Rising Suns boosted
    shorts_out = []
    live_ids = {v["i"] for v in out_v}
    for sh in store.load("shorts.json", []):
        if not any(q in people_out or q in by for q in sh["people"]):
            continue
        a = age_days(sh)
        rs_b = max((rs.get(q, {}).get("score", 0) for q in sh["people"] if rs.get(q, {}).get("rising")), default=0)
        sc = 0.5 * math.exp(-a / 120) + 0.4 * min(math.log10(1 + sh["views"] / a) / 5, 1) + 0.1 * rs_b
        shorts_out.append({"i": sh["id"], "t": sh["title"], "c": sh["channel"], "p": sh["people"], "d": sh["duration"],
                           "u": sh["published"][:10], "v": sh["views"], "r": sh["reason"],
                           "f": sh.get("full") if sh.get("full") in live_ids else None, "b": round(sc, 4)})
    shorts_out.sort(key=lambda x: -x["b"])
    # variety: never the same person or channel within 4 slots of each other (feed feels like a feed, not a channel)
    pool_s, mixed = shorts_out[:], []
    while pool_s:
        recent = mixed[-4:]
        pick = next((x for x in pool_s if all(x["p"][0] != r["p"][0] and x["c"] != r["c"] for r in recent)), pool_s[0])
        pool_s.remove(pick); mixed.append(pick)
    shorts_out = mixed
    # people who only appear in shorts still need a person entry for badges
    for sh in shorts_out:
        for q in sh["p"]:
            if q not in people_out and q in by:
                p = by[q]
                obs = p.get("nw_obs", [])
                best = max(obs, key=lambda o: (o.get("date") or "", o.get("usd") or 0)) if obs else {}
                sl = slugify(p["name"])
                while sl in slugs:
                    sl += "-" + q.lower()
                slugs.add(sl)
                people_out[q] = {"n": p["name"], "s": sl, "nw": best.get("usd") or 0, "nws": best.get("source", ""), "nwu": best.get("url", ""),
                                 "nwd": best.get("date", ""), "liv": p.get("living", True), "leg": bool(p.get("legend")),
                                 "ind": bios.get(q, {}).get("industry", ""), "self": bios.get(q, {}).get("self_made"), "by": p.get("birth_year"),
                                 "d": bios.get(q, {}).get("tagline") or (p.get("desc") or "")[:90], "bio": bios.get(q, {}).get("bio") or auto_bio(p, best, 0),
                                 "wp": p.get("enwiki", ""), "rs": 0, "rsn": False, "cnt": 0}
    for q, p in people_out.items():
        p["sh"] = sum(1 for sh in shorts_out if q in sh["p"])
    stats["shorts"] = len(shorts_out)
    catalog = {"gen": TODAY.isoformat(), "shorts": shorts_out, "model": "Xenova/all-MiniLM-L6-v2", "people": people_out, "videos": out_v,
               "cats": cats, "playlists": playlists, "stats": stats, "about_html": ABOUT}
    (SITE / "data").mkdir(parents=True, exist_ok=True)
    (SITE / "data" / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, separators=(",", ":")))

    # roster.yaml (public, human-readable)
    (ROOT / "roster").mkdir(exist_ok=True)
    (ROOT / "roster" / "roster.yaml").write_text(
        "# Generated by pipeline/build.py from data/candidates.json + data/bios.json.\n"
        "# Edit roster/overrides.yaml instead (aliases_add, exclude, legend, industry, self_made).\n"
        + yaml.safe_dump(roster, sort_keys=False, allow_unicode=True, width=120))

    # pages
    shell = (ROOT / "pipeline" / "shell.html").read_text()
    def page(path, title, desc, main):
        p = SITE / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(shell.replace("{{TITLE}}", E(title)).replace("{{DESC}}", E(desc)).replace("{{MAIN}}", main).replace("{{VER}}", VER))
    page("index.html", "BillionTube: billionaires, in their own words",
         "Every YouTube video where a verified billionaire actually speaks: podcasts, interviews, keynotes, shareholder Q&As, testimony. No commentary.", "")
    shutil.rmtree(SITE / "p", ignore_errors=True)
    for q, p in people_out.items():
        vs = sorted([v for v in out_v if q in v["p"]], key=lambda v: v["u"], reverse=True)
        body = (f"<h1>{E(p['n'])}</h1><p>{E(p['d'])}</p>" + "".join(f"<p>{E(x)}</p>" for x in p["bio"].split("\n\n")) +
                "<h2>Videos</h2><ul>" + "".join(f'<li><a href="/watch/{v["i"]}">{E(v["t"])}</a> ({v["u"]}, {E(v["c"])})</li>' for v in vs) + "</ul>")
        page(f"p/{p['s']}/index.html", f"{p['n']}: every video where they speak · BillionTube",
             f"{p['n']} in their own words: {len(vs)} interviews, podcasts and talks. {p['d']}", body)

    write_digest(out_v, people_out, shell, page)
    write_zip()
    print(json.dumps(stats), file=sys.stderr)


def auto_bio(p, best, n):
    """Fallback bio from structured facts only (replaced by an original written bio in data/bios.json)."""
    bits = [f"{p['name']}"]
    if p.get("desc"):
        bits.append(f"is listed on Wikidata as: {p['desc']}.")
    else:
        bits.append("appears on Wikipedia's lists of billionaires.")
    s = " ".join(bits)
    if best.get("usd"):
        s += f" Net worth: about ${best['usd'] / 1e9:.1f} billion ({best.get('source', '')}{', ' + best['date'] if best.get('date') else ''})."
    if p.get("birth_year"):
        s += f" Born {p['birth_year']}."
    if not p.get("living", True) and p.get("died"):
        s += f" Died {p['died'][:4]}."
    s += f" BillionTube has {n} video{'s' if n != 1 else ''} where they speak."
    return s


def write_digest(out_v, people, shell, page):
    """Markdown digest for the newsletter + an HTML page. Covers the 7 days before today (Mon-run)."""
    ddir = ROOT / "digests"
    ddir.mkdir(exist_ok=True)
    start = TODAY - dt.timedelta(days=7)
    wk = [v for v in out_v if start <= dt.date.fromisoformat(v["u"]) < TODAY]
    wk.sort(key=lambda v: -v["b"])
    fname = ddir / f"{TODAY.isoformat()}.md"
    if TODAY.weekday() == 0 or "--digest" in sys.argv:
        lines = [f"# What billionaires said this week", f"*{start.strftime('%B %d')} to {(TODAY - dt.timedelta(days=1)).strftime('%B %d, %Y')}*", "",
                 f"{len(wk)} new videos where billionaires speak, from {len({q for v in wk for q in v['p']})} people. The best of them:", ""]
        for v in wk[:15]:
            names = ", ".join(people[q]["n"] for q in v["p"] if q in people)
            lines += [f"## {names}: {v['t']}", f"{v['s']}", "",
                      f"▶ [Watch on BillionTube](https://billiontube.pages.dev/watch/{v['i']}) · {fmt_dur(v['d'])} · {v['c']}", ""]
        rs = sorted([p for p in people.values() if p["rsn"]], key=lambda p: -p["rs"])[:5]
        if rs:
            lines += ["## Rising Suns to watch", ""] + [f"- **{p['n']}**: {p['d']} ([all videos](https://billiontube.pages.dev/p/{p['s']}/))" for p in rs] + [""]
        lines += ["---", "Every video on BillionTube is the billionaire speaking: no commentary, no edits. Full list at https://billiontube.pages.dev"]
        fname.write_text("\n".join(lines))
    # html pages for all digests + rss feed
    import markdown_lite as md
    items = sorted(ddir.glob("*.md"), reverse=True)
    idx = "<h1 class='page'>Weekly digests</h1><p class='lede'>What billionaires said each week. Also as an <a href='/digests/feed.xml'>RSS feed</a>.</p><ul>"
    rss_items = []
    for f in items:
        body = md.render(f.read_text())
        page(f"digests/{f.stem}/index.html", f"What billionaires said: week of {f.stem} · BillionTube", "Weekly digest of new videos where billionaires speak.",
             f"<div class='prose'>{body}</div>")
        idx += f"<li><a href='/digests/{f.stem}/'>Week ending {f.stem}</a></li>"
        rss_items.append(f"<item><title>Week of {f.stem}</title><link>https://billiontube.pages.dev/digests/{f.stem}/</link><guid>https://billiontube.pages.dev/digests/{f.stem}/</guid><pubDate>{dt.datetime.fromisoformat(f.stem).strftime('%a, %d %b %Y 06:00:00 +0000')}</pubDate><description>{E(body[:2000])}</description></item>")
    page("digests/index.html", "Weekly digests · BillionTube", "What billionaires said each week.", idx + "</ul>")
    (SITE / "digests" / "feed.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>BillionTube weekly digest</title><link>https://billiontube.pages.dev/digests/</link><description>What billionaires said this week</description>{"".join(rss_items[:20])}</channel></rss>')


def write_zip():
    z = SITE / "billiontube-data.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        for rel in ["DATA.md", "roster/roster.yaml", "data/videos.json", "data/channels.yaml", "data/channels_resolved.json",
                    "data/review_queue.json", "rising_suns.yaml", "data/rising_suns_scores.json", "site/data/catalog.json"]:
            p = ROOT / rel
            if p.exists():
                f.write(p, rel)


if __name__ == "__main__":
    main()
