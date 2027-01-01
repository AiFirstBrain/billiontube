"""Update run: discover -> match -> fetch metadata -> triage -> save. Runs every ~3 hours.

Only videos published in the last store.WINDOW_DAYS days are ever looked at.

Usage:
  python pipeline/update.py run [N]          # every channel since the last run + N searches (default 12)
  python pipeline/update.py rescan           # forget past decisions and re-read the whole 30-day window
  python pipeline/update.py search [N]       # only N searches
"""
import sys, re, time, datetime as dt, xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import net, yt, store, rules
from match import Matcher

NOW = dt.datetime.now(dt.timezone.utc)
TODAY = NOW.date().isoformat()
CUTOFF = store.cutoff()
GRACE_YEAR = (NOW - dt.timedelta(days=120)).year   # a title whose latest year is older than this is an old recording
MAX_PAGES = {"official": 12, "show": 12, "news": 40}   # 50 uploads a page; 40 pages = 30 days of a busy news channel
SEARCHES_PER_RUN = 12


# ---------------------------------------------------------------- discovery
def rss(channel_id):
    try:
        r = net.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}", tries=2, timeout=20)
    except Exception:      # one broken feed must never stop the run; the API fallback covers this channel
        return []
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


def scan_channels(chans):
    """Every upload since this channel was last read. The free RSS feed only holds the 15 newest uploads, which on a
    busy news channel is a few hours, so when the feed doesn't reach back far enough the API fills the gap."""
    cursors = store.load("state/cursors.json", {})
    items, via_api, failed = [], 0, []
    for cid, c in chans.items():
        if not c.get("uploads") or c.get("tier") == "archive":
            continue
        cur = cursors.get(cid, {})
        last = cur.get("read_to")
        # 12 h overlap: uploads can be published with an earlier timestamp (scheduled videos, finished streams)
        since = max(CUTOFF, (dt.datetime.fromisoformat(last) - dt.timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ")) if last else CUTOFF
        got = rss(cid)
        if not got or (len(got) >= 15 and min(g["published"] for g in got) > since):
            try:
                more = list(yt.playlist_items(c["uploads"], MAX_PAGES[c["tier"]], stop_before=since))
                have = {g["id"] for g in got}
                got += [g for g in more if g["id"] not in have]
                via_api += 1
            except yt.QuotaExceeded as ex:
                print("quota:", ex, file=sys.stderr)
                failed.append(c.get("title", cid))
                items += [dict(g, tier=c["tier"]) for g in got]
                continue           # read_to stays put, so the next run picks up the gap
            except Exception as ex:
                print(f"  ! {c.get('title', cid)[:40]}: {type(ex).__name__}", file=sys.stderr)
                failed.append(c.get("title", cid))
                items += [dict(g, tier=c["tier"]) for g in got]
                continue
        cursors[cid] = {"read_to": NOW.strftime("%Y-%m-%dT%H:%M:%S+00:00")}
        items += [dict(g, tier=c["tier"]) for g in got]
    store.save("state/cursors.json", {k: v for k, v in cursors.items() if k in chans and v.get("read_to")})
    print(f"channels: {len(chans)} read, {via_api} needed the API, {len(failed)} failed {failed[:5]}", file=sys.stderr)
    return items, failed


BIZ = ("business", "entrepreneur", "investor", "executive", "financier", "industrialist", "engineer", "banker",
       "chief executive", "founder", "manager", "venture", "computer scientist", "programmer", "inventor")


def is_biz(p):
    occ = " ".join(p.get("occupations") or []).lower() + " " + (p.get("desc") or "").lower()
    return any(b in occ for b in BIZ)


def search_interval(p, have, boost, rising):
    """Days between searches for one person. People who are in the news now come round often; obscure names never."""
    if not p.get("living", True) or p.get("legend"):
        return None
    links, biz = p.get("sitelinks", 0), is_biz(p)
    if p["qid"] in boost or have.get(p["qid"], 0) >= 2 or (biz and links >= 60):
        return 2
    if have.get(p["qid"]) or p["qid"] in rising or (biz and links >= 30):
        return 6
    if biz and links >= 15:
        return 15
    return None


def run_searches(pool, n):
    """Spend the day's searches on whoever is most overdue for a look, recent uploads only."""
    log = store.load("state/search_log.json", {})
    rs = store.load("rising_suns_scores.json", {})
    rising = {q for q, r in rs.items() if r.get("rising")}
    import yaml
    f = store.ROOT / "rising_suns.yaml"
    boost = set(((yaml.safe_load(f.read_text()) if f.exists() else None) or {}).get("boost", []) or [])
    have = {}
    for v in store.load("videos.json", []):
        for q in v["people"]:
            have[q] = have.get(q, 0) + 1

    def overdue(p):
        every = search_interval(p, have, boost, rising)
        if not every:
            return 0
        last = log.get(p["qid"])
        days = (NOW - dt.datetime.fromisoformat(last).replace(tzinfo=dt.timezone.utc)).total_seconds() / 86400 if last else 60
        return days / every
    order = sorted(((overdue(p), p.get("sitelinks", 0), p["qid"], p) for p in pool), key=lambda x: x[:3], reverse=True)
    items = []
    for due, _, _, p in order[:n]:
        if due < 0.9:
            break
        try:
            res = yt.search(f"\"{p['name']}\" interview|podcast|keynote|conversation|speech", published_after=CUTOFF)
        except yt.QuotaExceeded as ex:
            print("search budget:", ex, file=sys.stderr)
            break
        except Exception as ex:
            print(f"  ! search {p['name']}: {type(ex).__name__}", file=sys.stderr)
            continue
        items += [dict(r, tier=None, searched_for=p["qid"]) for r in res]
        log[p["qid"]] = NOW.strftime("%Y-%m-%dT%H:%M:%S")
        print(f"  search {p['name']:30} {len(res)}", file=sys.stderr)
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
            "stats_at": TODAY, "live": s.get("liveBroadcastContent") == "live", "upcoming": s.get("liveBroadcastContent") in ("upcoming", "live")}


ROLE = re.compile(r"\b(ceo|founder|co-?founder|chair(man|woman|person)?|billionaire|president|owner|chief executive|investor|managing director)\b", re.I)


def confirmed(rec, person):
    """Less-known name: accept it when a business role is stated right next to the name (title or description)."""
    for text in (rec["title"], rec.get("description", "")):
        i = text.lower().find(person["name"].lower())
        if i >= 0 and ROLE.search(text[max(0, i - 60):i + len(person["name"]) + 90]):
            return True
    return False


GENERIC = set("""American British Indian Chinese Russian German French Canadian Australian Japanese Israeli Italian Swiss Swedish European States United
University School Business Company Group Corporation Capital Founder Chairman Chief Executive Officer President Forbes Billionaire World First With From Their This That They After Before
Born Since Where When Which Most Often Known Early Later Over Today House Energy Media Sports Real Estate Bank Foundation College America China India Russia London York""".split())


def right_person(rec, person, bio):
    """On a channel we don't know, a matching name isn't enough (there are many Steve Cohens). Accept the very famous,
    or text that also names their company or calls them a billionaire."""
    if person.get("sitelinks", 0) >= 50:
        return True
    text = rec["title"] + " " + rec.get("description", "")
    if re.search(r"\bbillionaire\b", text, re.I):
        return True
    about = f"{bio.get('tagline', '')} {bio.get('bio', '')[:350]} {person.get('desc') or ''}"
    own = {w.lower() for w in re.findall(r"\w+", person["name"])}
    keys = {w for w in re.findall(r"\b[A-Z][\w&-]{3,}\b", about) if w not in GENERIC and w.lower() not in own}
    return any(re.search(rf"\b{re.escape(k)}\b", text) for k in keys)


def process(items, pool, pool_by, chans, fresh=False):
    matcher = Matcher(pool)
    videos = {v["id"]: v for v in store.load("videos.json", [])}
    review = {v["id"]: v for v in store.load("review_queue.json", [])}
    rejected = store.load("rejected.json", {})
    bios = store.load("bios.json", {})
    import shorts as shorts_mod
    shorts = {x["id"]: x for x in store.load("shorts.json", [])}
    if fresh:      # rescan: today's rules decide again; only hand-reviewed videos are kept as they are
        videos = {k: v for k, v in videos.items() if v.get("reviewed")}
        review, rejected, shorts = {}, {}, {}
    vbp = {}
    for x in videos.values():
        for q in x["people"]:
            vbp.setdefault(q, []).append(x)
    seen = set(videos) | set(review) | set(rejected) | set(shorts)
    # streams that were still upcoming or live last time: look again until they finish
    pending = {k: x for k, x in store.load("state/pending.json", {}).items() if (x.get("published") or TODAY) >= CUTOFF}
    items = items + [dict(x, id=k) for k, x in pending.items()]

    import yaml
    other = {q: re.compile(rx, re.I) for q, rx in
             ((yaml.safe_load((store.ROOT / "roster" / "overrides.yaml").read_text()) or {}).get("namesakes") or {}).items()}

    def not_namesake(hits, it):
        text = it["title"] + " " + (it.get("description") or "")
        return [h for h in hits if h[0] not in other or not other[h[0]].search(text)]

    cand = {}
    for it in items:
        if not it.get("id") or it["id"] in seen or it["id"] in cand or (it.get("published") or "9") < CUTOFF:
            continue
        c = chans.get(it.get("channel_id"), {})
        th = not_namesake(matcher.find(it["title"]), it)
        dh = not_namesake(matcher.find((it.get("description") or "")[:1500]), it)
        if th or dh or c.get("hosts"):
            it["_th"], it["_dh"] = th, dh
            cand[it["id"]] = it
    print(f"candidates with a roster name: {len(cand)}", file=sys.stderr)
    meta = yt.videos(cand.keys()) if cand else {}
    # size of channels we don't know yet (1 unit per 50): rules.py doesn't trust tiny ones
    strangers = {m["snippet"]["channelId"] for m in meta.values()} - set(chans)
    try:
        subs = {ch["id"]: int(ch["statistics"].get("subscriberCount", 0) or 0) for ch in yt.channels(sorted(strangers))} if strangers else {}
    except Exception as ex:
        print("channel sizes unavailable:", type(ex).__name__, file=sys.stderr)
        subs = {}
    stats = {"approve": 0, "review": 0, "reject": 0, "skip": 0}
    for vid, it in cand.items():
        if vid not in meta:
            continue
        c = chans.get(meta[vid]["snippet"]["channelId"], {})
        tier = c.get("tier", "unknown")
        rec = video_record(meta[vid], it, tier, c)
        if rec["published"] < CUTOFF:
            continue
        if rec["upcoming"]:
            pending[vid] = {k: it.get(k) for k in ("title", "description", "published", "channel_id", "channel", "tier")}
            stats["skip"] += 1
            continue
        pending.pop(vid, None)
        rec["raw_channel"] = bool(c.get("raw"))
        rec["channel_subs"] = rec["channel_subs"] or subs.get(rec["channel_id"], 0)
        th, mentions, head_other = matcher.roles(rec["title"])
        th = not_namesake(th, rec)
        if rec["duration"] <= shorts_mod.MAX_SEC:   # vertical clips go to the separate Shorts feed (stricter rules)
            full = [q for q, how in th if how == "full"]
            fm = shorts_mod.match_full(dict(rec, people=full), vbp) if len(full) == 1 else None
            sp_people, why = shorts_mod.triage_short(rec, th, mentions, tier, c.get("hosts", []), c, matcher, fm)
            gone = sp_people and rules.died_cutoff(sp_people, pool_by)
            if sp_people and rec["embeddable"] and not gone and not rules.old_recording(rec["title"], GRACE_YEAR):
                rec["people"], rec["reason"], rec["full"], rec["added"] = sp_people, f"Short · {why}", fm, TODAY
                shorts[vid] = rec
                continue
        legend = any(pool_by.get(q, {}).get("legend") for q, _ in th + it["_dh"])
        early = {q for q, _ in matcher.find((it.get("description") or "")[:300])}
        dh = [] if head_other else [x for x in it["_dh"] if x[0] not in mentions and x[0] in early]
        status, people, reason = rules.triage(rec, th, dh, tier, c.get("hosts", []), legend, mentions, head_other,
                                              rules.died_cutoff([q for q, _ in th] or [q for q, _ in dh], pool_by),
                                              matcher=matcher, grace_year=GRACE_YEAR)
        stats[status] += 1
        if c.get("own") and status == "approve" and rec["duration"] < 900 and not set(people) & set(c.get("hosts", [])):
            status, reason = "reject", "someone's own channel talking about another person"
        rec["people"], rec["reason"], rec["added"] = people, reason, TODAY
        if it.get("searched_for"):
            rec["found_by"] = "search"
        if c.get("own") and status == "review":
            status, reason = "reject", "own channel: only clear, titled appearances are kept"
        if status == "approve" and tier != "official" and any(q in matcher.obscure and not confirmed(rec, pool_by[q]) for q in people):
            status, rec["reason"] = "review", reason + " · less-known name: check it is the right person"
        if status == "approve" and tier == "unknown" and not all(right_person(rec, pool_by[q], bios.get(q, {})) for q in people):
            status, rec["reason"] = "review", reason + " · could be someone with the same name"
        if not rec["embeddable"] and status == "approve":
            status, rec["reason"] = "review", reason + " · not embeddable"
        if status == "approve":
            videos[vid] = rec
        elif status == "review":
            rec["title_hits"] = [q for q, _ in th]
            review[vid] = rec
        elif status == "reject":
            rejected[vid] = {"t": rec["title"][:120], "c": rec["channel"], "r": reason, "d": TODAY}
    # One person's own channel can't flood a 30-day feed: keep its most viewed uploads.
    HOST_CAP = 12
    per = {}
    own_ids = {cid for cid, c in chans.items() if c.get("own")}
    for v in videos.values():
        if v["channel_id"] in own_ids and not v.get("reviewed"):
            per.setdefault(v["channel_id"], []).append(v)
    for vs in per.values():
        for v in sorted(vs, key=lambda v: -v["views"])[HOST_CAP:]:
            videos.pop(v["id"], None)
            rejected[v["id"]] = {"t": v["title"][:120], "c": v["channel"], "r": "own channel: over the per-channel limit", "d": TODAY}
            stats["approve"] -= 1
    print("triage:", stats, file=sys.stderr)
    # decisions only matter while a video can still be found again
    keep_from = (NOW - dt.timedelta(days=store.WINDOW_DAYS + 3)).date().isoformat()
    rejected = {k: r for k, r in rejected.items() if r.get("d", "") >= keep_from}
    review = {k: v for k, v in review.items() if v["published"] >= CUTOFF}
    store.save("state/pending.json", pending)
    store.save("videos.json", list(videos.values()))
    store.save("shorts.json", list(shorts_mod.cap(shorts).values()))
    store.save("review_queue.json", list(review.values()))
    store.save("rejected.json", rejected, compact=True)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "run"
    arg = int(sys.argv[2]) if len(sys.argv) > 2 else SEARCHES_PER_RUN
    pool, pool_by = store.people_pool()
    if mode == "rescan":
        store.save("state/cursors.json", {})
    try:
        resolve_own_channels(pool)
    except yt.QuotaExceeded as ex:
        print("quota:", ex, file=sys.stderr)
    chans = channels_all(pool_by)
    items, failed = ([], []) if mode == "search" else scan_channels(chans)
    items += run_searches(pool, arg)
    print(f"discovered {len(items)} recent items", file=sys.stderr)
    # a rescan throws old decisions away, so only do that when every channel could be read
    process(items, pool, pool_by, chans, fresh=mode == "rescan" and len(failed) <= 3)
    print("quota:", yt.usage(), file=sys.stderr)


if __name__ == "__main__":
    main()
