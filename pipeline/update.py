"""Daily update: discover -> match -> fetch metadata -> triage -> dedupe -> save.

Usage:
  python pipeline/update.py daily            # RSS + first uploads page + <=80 searches
  python pipeline/update.py backfill [N]     # deep uploads scan (N pages per show/official channel)
  python pipeline/update.py search [N]       # only N rotating searches
"""
import sys, re, time, datetime as dt, xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import net, yt, store, rules
from match import Matcher

NOW = dt.datetime.now(dt.timezone.utc)
TODAY = NOW.date().isoformat()
BACKFILL_PAGES = {"official": 60, "show": 80, "news": 10, "archive": 0}
HUGE = 20000  # channels with more uploads than this are only scanned shallowly


# ---------------------------------------------------------------- discovery
def rss(channel_id):
    r = net.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}", tries=3, timeout=30)
    if r.status_code != 200:
        return []
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
          "m": "http://search.yahoo.com/mrss/"}
    out = []
    try:
        root = ET.fromstring(r.content)
    except ET.ParseError:
        return []
    for e in root.findall("a:entry", ns):
        out.append({"id": e.findtext("yt:videoId", namespaces=ns), "title": e.findtext("a:title", namespaces=ns) or "",
                    "description": e.findtext("m:group/m:description", namespaces=ns) or "",
                    "published": e.findtext("a:published", namespaces=ns), "channel_id": channel_id,
                    "channel": root.findtext("a:title", namespaces=ns)})
    return out


def channels_all(pool_by):
    """Curated channels + billionaires' own channels from Wikidata P2397."""
    chans = {c["id"]: dict(c) for c in store.load("channels_resolved.json", {}).values() if c.get("id")}
    by_name = {}
    for q, p in pool_by.items():
        by_name.setdefault(p["name"].lower(), q)
    for c in chans.values():  # hosts may be given by name in channels.yaml
        c["hosts"] = [h if re.fullmatch(r"Q\d+", h) else by_name.get(h.lower()) for h in c.get("hosts", [])]
        c["hosts"] = [h for h in c["hosts"] if h]
    # Channels earn trust: an outside channel with >= 3 human/AI-reviewed approvals is promoted to the
    # "show" tier, so its future uploads are auto-checked like any known show. Logged in state/promoted.json.
    won = {}
    for v in store.load("videos.json", []):
        if v.get("reviewed") and v.get("tier") == "unknown":
            won.setdefault(v["channel_id"], []).append(v)
    promoted = store.load("state/promoted.json", {})
    for cid, vs in won.items():
        if len(vs) >= 3 and cid not in chans:
            promoted.setdefault(cid, {"title": vs[0]["channel"], "since": TODAY, "reviewed_approvals": len(vs)})
    for cid, p in promoted.items():
        if cid not in chans:
            chans[cid] = {"id": cid, "title": p["title"], "tier": "show", "hosts": [], "promoted": True,
                          "uploads": "UU" + cid[2:], "subs": p.get("subs", 0)}
    store.save("state/promoted.json", promoted)
    own = store.load("state/own_channels.json", {})
    import yaml
    ov = yaml.safe_load((store.ROOT / "roster" / "overrides.yaml").read_text()) or {}
    skip_people = set(ov.get("skip_own_channel", []) or [])
    skip_desc = re.compile(r"football|soccer|cricketer|boxer|wrestler|politician|governor|senator|secretary of|minister|singer|musician|rapper|songwriter|\bband\b|youtuber|"
                           r"actor|actress|footballer|athlete|basketball|tennis|golfer|racing driver|model\b", re.I)
    for cid, c in list(own.items()):
        hosts = [h for h in c.get("hosts", []) if h in pool_by]
        # A person's own channel is only useful when they're a business voice; artists' and politicians'
        # channels are performances and campaigns.
        if not hosts or set(hosts) & skip_people or re.search(r"VEVO|- Topic|Governor|Senator", c.get("title", "")) or \
                any(skip_desc.search(pool_by[h].get("desc") or "") for h in hosts):
            continue
        c = dict(c, hosts=hosts, own=True)
        if cid in chans:
            chans[cid]["hosts"] = list(dict.fromkeys(chans[cid].get("hosts", []) + c["hosts"]))
            chans[cid]["tier"] = "official"
        else:
            chans[cid] = c
    return chans


def resolve_own_channels(pool):
    """Fetch metadata for billionaires' own channels listed on Wikidata (1 unit/50)."""
    known = store.load("state/own_channels.json", {})
    want = {}
    for p in pool:
        for cid in p.get("yt_channels", []):
            want.setdefault(cid, []).append(p["qid"])
    new = [c for c in want if c not in known]
    for ch in yt.channels(new) if new else []:
        known[ch["id"]] = {"id": ch["id"], "title": ch["snippet"]["title"], "tier": "official",
                           "uploads": ch["contentDetails"]["relatedPlaylists"]["uploads"],
                           "subs": int(ch["statistics"].get("subscriberCount", 0) or 0),
                           "videos": int(ch["statistics"].get("videoCount", 0) or 0),
                           "hosts": want[ch["id"]], "note": "own channel (Wikidata P2397)"}
    for c in new:
        known.setdefault(c, {"id": c, "dead": True, "hosts": want[c], "tier": "official"})
    known = {k: v for k, v in known.items() if not v.get("dead")}
    store.save("state/own_channels.json", known)
    return known


def scan_channels(chans, mode, pages=None):
    cursors = store.load("state/cursors.json", {})
    items = []
    for cid, c in chans.items():
        if not c.get("uploads"):
            continue
        got = []
        if mode == "daily":
            got = rss(cid)
            if not got:
                try:
                    got = list(yt.playlist_items(c["uploads"], 1))
                except yt.QuotaExceeded:
                    break
        else:
            n = pages if pages is not None else BACKFILL_PAGES[c["tier"]]
            if c.get("videos", 0) > HUGE:
                n = min(n, 6)
            if n == 0 or cursors.get(cid, {}).get("backfilled") and pages is None:
                continue
            try:
                got = list(yt.playlist_items(c["uploads"], n))
            except yt.QuotaExceeded as ex:
                print("quota:", ex, file=sys.stderr)
                break
            cursors.setdefault(cid, {})["backfilled"] = TODAY
        cursors.setdefault(cid, {})["scanned"] = TODAY
        for g in got:
            g["tier"] = c["tier"]
        items += got
        print(f"  {c.get('title', cid)[:40]:40} {len(got):5}", file=sys.stderr)
    store.save("state/cursors.json", cursors)
    return items


def rolling_backfill(chans, unit_budget):
    """Each day, spend spare quota walking deeper into channel archives, resuming where the last run
    stopped (cursor per channel). Over a few weeks this covers every curated channel's full history."""
    cursors = store.load("state/cursors.json", {})
    items, start = [], yt.usage()["units"]
    order = sorted(chans.items(), key=lambda kv: (cursors.get(kv[0], {}).get("deep_done", False), cursors.get(kv[0], {}).get("deep_at", "")))
    for cid, c in order:
        cur = cursors.setdefault(cid, {})
        if cur.get("deep_done") or not c.get("uploads") or c.get("tier") == "archive":
            continue
        if yt.usage()["units"] - start >= unit_budget:
            break
        pages = 40 if c.get("tier") != "news" else 20
        box = {}
        try:
            got = list(yt.playlist_items(c["uploads"], pages, start_token=cur.get("deep_next"), cursor=box))
        except yt.QuotaExceeded:
            break
        for g in got:
            g["tier"] = c["tier"]
        items += got
        cur["deep_next"] = box.get("next", "")
        cur["deep_at"] = TODAY
        if not cur["deep_next"]:
            cur["deep_done"] = True
        print(f"  deep {c.get('title', cid)[:34]:34} +{len(got)}{' (archive complete)' if cur.get('deep_done') else ''}", file=sys.stderr)
    store.save("state/cursors.json", cursors)
    return items


def rising_priority(pool_by):
    rs = store.load("rising_suns_scores.json", {})
    return sorted(pool_by, key=lambda q: -rs.get(q, {}).get("score", 0))


def run_searches(pool, pool_by, n, published_after=None):
    """Rotate through people: rising suns first, then never-searched by fame."""
    log = store.load("state/search_log.json", {})
    rs = store.load("rising_suns_scores.json", {})
    import yaml
    manual = yaml.safe_load((store.ROOT / "rising_suns.yaml").read_text()) if (store.ROOT / "rising_suns.yaml").exists() else {}
    boost = set((manual or {}).get("boost", []) or [])

    have = {}
    for v in store.load("videos.json", []):
        for q in v["people"]:
            have[q] = have.get(q, 0) + 1

    BIZ = ("business", "entrepreneur", "investor", "executive", "financier", "industrialist", "engineer", "banker",
           "chief executive", "founder", "manager", "venture", "computer scientist", "programmer", "inventor")

    def is_biz(p):
        occ = " ".join(p.get("occupations") or []).lower() + " " + (p.get("desc") or "").lower()
        return any(b in occ for b in BIZ)

    def prio(p):
        """Search order: (1) the most famous business names never searched, (2) Rising Suns never searched,
        (3) other business people never searched, thinnest coverage first, (4) everyone else never searched,
        (5) then everyone again, least recently searched first (recent window only)."""
        q = p["qid"]
        last = log.get(q, "")
        biz = is_biz(p)
        r = rs.get(q, {}).get("score", 0) + (5 if q in boost else 0)
        if not last:
            if biz and p.get("sitelinks", 0) >= 80:
                band = 0
            elif q in boost:
                band = 1
            elif biz:
                band = 2
            else:
                band = 3
        else:
            band = 4
        return (band, last, have.get(q, 0) if band == 2 else 0, -r, -p.get("sitelinks", 0))
    order = sorted(pool, key=prio)
    items, used = [], 0
    for p in order:
        if used >= n:
            break
        # never-searched people get a full-history search (backfill); others only the recent window.
        # The most famous get three differently-worded searches the first time (one returns only 50 results).
        after = published_after if log.get(p["qid"]) else None
        famous = not log.get(p["qid"]) and p.get("sitelinks", 0) >= 80 and is_biz(p)
        queries = ([f"\"{p['name']}\" interview", f"\"{p['name']}\" podcast|conversation|fireside",
                    f"\"{p['name']}\" keynote|speech|lecture|commencement"] if famous
                   else [f"\"{p['name']}\" interview|podcast|keynote|conversation|speech|lecture"])
        got = 0
        try:
            for q in queries[:max(1, n - used)]:
                res = yt.search(q, published_after=after)
                used += 1
                for r in res:
                    r["tier"] = None
                    r["searched_for"] = p["qid"]
                items += res
                got += len(res)
        except yt.QuotaExceeded as ex:
            print("search budget:", ex, file=sys.stderr)
            break
        log[p["qid"]] = TODAY
        print(f"  search {p['name']:30} {got} ({len(queries)} queries)", file=sys.stderr)
    store.save("state/search_log.json", log)
    return items


# ---------------------------------------------------------------- processing
def video_record(v, item, tier, chan):
    s, cd, st = v["snippet"], v["contentDetails"], v.get("statistics", {})
    lang = (s.get("defaultAudioLanguage") or s.get("defaultLanguage") or "").split("-")[0].lower()
    if lang in ("zxx", "und", "mul"):
        lang = ""
    if not lang and chan and chan.get("lang"):
        lang = chan["lang"]
    if not lang and re.search(r"[ऀ-ॿ]", s["title"]):
        lang = "hi"
    return {"id": v["id"], "title": s["title"], "channel": s["channelTitle"], "channel_id": s["channelId"],
            "tier": tier, "channel_subs": chan.get("subs", 0) if chan else 0,
            "published": s["publishedAt"], "duration": yt.seconds(cd.get("duration")),
            "views": int(st.get("viewCount", 0) or 0), "likes": int(st.get("likeCount", 0) or 0),
            "comments": int(st.get("commentCount", 0) or 0), "lang": lang or "en",
            "embeddable": v.get("status", {}).get("embeddable", True),
            "description": (s.get("description") or "")[:600],
            "stats_at": TODAY, "upcoming": s.get("liveBroadcastContent") in ("upcoming", "live")}


def process(items, pool, pool_by, chans):
    matcher = Matcher(pool)
    videos = {v["id"]: v for v in store.load("videos.json", [])}
    review = {v["id"]: v for v in store.load("review_queue.json", [])}
    rejected = store.load("rejected.json", {})
    import shorts as shorts_mod
    shorts = {x["id"]: x for x in store.load("shorts.json", [])}
    vbp = {}
    for x in videos.values():
        for q in x["people"]:
            vbp.setdefault(q, []).append(x)
    seen = set(videos) | set(review) | set(rejected) | set(shorts)

    cand = {}
    for it in items:
        if not it.get("id") or it["id"] in seen or it["id"] in cand:
            continue
        c = chans.get(it.get("channel_id"), {})
        th = matcher.find(it["title"])
        dh = matcher.find(it.get("description", "")[:1500])
        if th or dh or c.get("hosts"):
            it["_th"], it["_dh"] = th, dh
            cand[it["id"]] = it
    print(f"candidates with a roster name: {len(cand)}", file=sys.stderr)
    meta = yt.videos(cand.keys()) if cand else {}
    stats = {"approve": 0, "review": 0, "reject": 0, "skip": 0}
    for vid, it in cand.items():
        if vid not in meta:
            continue
        c = chans.get(meta[vid]["snippet"]["channelId"], {})
        tier = c.get("tier", "unknown")
        rec = video_record(meta[vid], it, tier, c)
        rec["raw_channel"] = bool(c.get("raw"))
        th, mentions, head_other = matcher.roles(rec["title"])
        if rec["duration"] <= shorts_mod.MAX_SEC:   # vertical clips go to the separate Shorts feed (stricter rules)
            full = [q for q, how in th if how == "full"]
            fm = shorts_mod.match_full(dict(rec, people=full), vbp) if len(full) == 1 else None
            sp_people, why = shorts_mod.triage_short(rec, th, mentions, tier, c.get("hosts", []), c, matcher, fm)
            if sp_people and rec["embeddable"]:
                rec["people"], rec["reason"], rec["full"], rec["added"] = sp_people, f"Short · {why}", fm, TODAY
                shorts[vid] = rec
                continue
        legend = any(pool_by.get(q, {}).get("legend") for q, _ in th + it["_dh"])
        early = {q for q, _ in matcher.find((it.get("description") or "")[:300])}
        dh = [] if head_other else [x for x in it["_dh"] if x[0] not in mentions and x[0] in early]
        status, people, reason = rules.triage(rec, th, dh, tier, c.get("hosts", []), legend, mentions, head_other,
                                              rules.died_cutoff([q for q, _ in th] or [q for q, _ in dh], pool_by))
        stats[status] += 1
        rec["people"], rec["reason"], rec["added"] = people, reason, TODAY
        if it.get("searched_for"):
            rec["found_by"] = "search"
        if c.get("own") and status == "review":
            status, reason = "reject", "own channel: only clear, titled appearances are kept"
        if status == "approve" and tier != "official" and any(q in matcher.obscure for q in people):
            status, rec["reason"] = "review", reason + " · less-known name: check it is the right person"
        if not rec["embeddable"] and status == "approve":
            status, rec["reason"] = "review", reason + " · not embeddable"
        if status == "approve":
            videos[vid] = rec
        elif status == "review":
            rec["title_hits"] = [q for q, _ in th]
            review[vid] = rec
        elif status == "reject":
            rejected[vid] = {"t": rec["title"][:120], "c": rec["channel"], "r": reason, "d": TODAY}
    # A billionaire's own channel can hold thousands of uploads. Credit at most HOST_CAP host-only
    # approvals per channel (most viewed first) so one person can't flood the site.
    HOST_CAP = 50
    per = {}
    own_ids = {cid for cid, c in chans.items() if c.get("own")}
    for v in videos.values():
        if v["channel_id"] in own_ids and not v.get("reviewed"):
            per.setdefault(v["channel_id"], []).append(v)
    for cid, vs in per.items():
        vs.sort(key=lambda v: -v["views"])
        for v in vs[HOST_CAP:]:
            videos.pop(v["id"], None)
            stats["approve"] -= 1
    print("triage:", stats, file=sys.stderr)
    store.save("videos.json", list(videos.values()))
    store.save("shorts.json", list(shorts_mod.cap(shorts).values()))
    store.save("review_queue.json", list(review.values()))
    store.save("rejected.json", rejected, compact=True)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "daily"
    arg = int(sys.argv[2]) if len(sys.argv) > 2 else None
    pool, pool_by = store.people_pool()
    resolve_own_channels(pool)
    chans = channels_all(pool_by)
    items = []
    backlog = store.ROOT / "scratch" / "backlog.json"
    if mode == "scan":  # deep scan without processing (cached for later)
        import json
        backlog.parent.mkdir(exist_ok=True)
        backlog.write_text(json.dumps(scan_channels(chans, "backfill", arg)))
        print("quota:", yt.usage(), file=sys.stderr); return
    if mode == "backlog":
        import json
        items += json.loads(backlog.read_text())
    if mode in ("daily", "backfill"):
        items += scan_channels(chans, mode, arg)
    if mode == "daily":
        items += rolling_backfill(chans, int(__import__("os").environ.get("YT_DEEP_UNITS", 5000)))
    if mode in ("daily", "search"):
        n = arg if (mode == "search" and arg) else yt.DAILY_SEARCH_BUDGET
        after = None if mode == "search" else (NOW - dt.timedelta(days=45)).strftime("%Y-%m-%dT%H:%M:%SZ")
        items += run_searches(pool, pool_by, n, after)
    print(f"discovered {len(items)} items", file=sys.stderr)
    process(items, pool, pool_by, chans)
    print("quota:", yt.usage(), file=sys.stderr)


if __name__ == "__main__":
    main()
