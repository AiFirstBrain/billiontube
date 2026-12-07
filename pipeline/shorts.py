"""Shorts: vertical clips (<= 3 min) where a billionaire speaks, kept apart from the main grid.

Stricter than the main catalog, because short clips are where fan edits, AI voices and
"motivation" reposts live:
  * only trusted channels: official (incl. a business billionaire's own channel), known shows, major news
  * the billionaire is the SPEAKER named in the title, or the channel's billionaire host
  * no commentary / motivation / music / reaction / scam signals
  * per-channel cap (most viewed first) so one channel can't take over the feed
Each short is linked to its full-length source when the catalog has it (same person + channel,
close upload dates or shared title words).

  python pipeline/shorts.py backfill    # re-examine short videos previously set aside
"""
import re, sys, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import store, rules, yt

MAX_SEC = 180
CAP_PER_CHANNEL = 150
SHORT_REJECT = re.compile(r"motivat|sigma|mindset|success (rules|tips)|\bedit\b|\bai voice|\breact|\bmeme\b|\bfunny\b|"
                          r"\bprank\b|\bchallenge\b|giveaway|\bwarns?\b|\bshocking\b|\bexposed\b|\bnet worth\b|"
                          r"\blifestyle\b|\bmansion\b|\btrailer\b|\bteaser\b|\bpromo\b|\bad\b|\bcommercial\b|"
                          r"\bvs\.?\b|\bbeef\b|confirmed|\bdeserve|grilling|to face\b|sworn in|vote of thanks|"
                          r"\bto speak\b|\bwill speak\b|\bannounc|\bwhy (is|did|does)\b|\bhow (did|does)\b|\bhighlights? of\b|\brecap\b", re.I)
LEAD = re.compile(r"^\W{0,3}(?P<name>[^:|\-\u2013\u2014]{3,40}?)(?:\s*[:\-\u2013\u2014|]\s|\s+(on|says|explains|shares|talks|reveals|reflects|recalls|describes|answers|asks|tells)\b)")


def triage_short(v, speakers, mentions, tier, hosts, chan, matcher=None, full_match=None):
    """chan must be a CURATED channel (channels.yaml), not a personal channel found on Wikidata."""
    t = v["title"]
    if v["duration"] > MAX_SEC or v["duration"] < 8:
        return None, "not a short"
    if tier not in ("official", "show") or chan.get("own"):
        return None, "shorts only from curated official channels and known shows"
    if rules.PERFORMANCE.search(t) or SHORT_REJECT.search(t) or rules.LIVE_SCAM.search(t) or rules.REJECT_TITLE.search(t):
        return None, "edit/performance/commentary signal"
    full = [q for q, how in speakers if how == "full"]
    # "A x B" / "ft." titles are collaborations: we can't tell who is talking in a 40-second cut
    if re.search(r"\s[x×]\s|\bft\.?\s|\bfeat\.?\s", t, re.I):
        return None, "collaboration title: speaker unclear"
    # Host credit only on SOLO channels (the billionaire is the voice of the channel: Gates, Dalio, Branson).
    # On interview shows (Nikhil Kamath, Cheeky Pint, All-In) a short is usually the GUEST talking.
    if not speakers and not mentions and hosts and chan.get("solo") and not re.search(r"\bwith\b|\bft\.?|\bfeat|\bx\b|&", t, re.I):
        return hosts, "the billionaire's own channel"
    if len(full) == 1:
        lead = LEAD.match(t)
        name = lead.group("name").rstrip() if lead else ""
        hits = matcher.find(name, with_pos=True) if (lead and matcher) else []
        # the speaker's name must END the lead ("Nvidia CEO Jensen Huang on ..."), not be a company in front of
        # someone else's name ("Ralph Lauren CEO Patrice Louvet explains ...")
        if len(hits) == 1 and hits[0][0] == full[0] and hits[0][3] >= len(__import__("match").strip_accents(name)) - 2:
            return full, "named as the speaker in the title"
        # on interview shows, a clip "of a full episode" is usually the guest speaking, so the host
        # only counts when the title leads with the host's name ("Nikhil Kamath On His Tattoos")
        if full_match and not (full[0] in (hosts or []) and not chan.get("solo")):
            return full, "clip of a full conversation in the catalog"
    return None, "speaker not clear"


def match_full(short, videos_by_person):
    """Best long-form source for a short: same person, same channel, title overlap or nearby date."""
    best, score = None, 0
    tw = set(re.findall(r"[a-z]{4,}", short["title"].lower()))
    sd = dt.date.fromisoformat(short["published"][:10])
    for v in videos_by_person.get(short["people"][0], []):
        if v["channel_id"] != short["channel_id"]:
            continue
        s = len(tw & set(re.findall(r"[a-z]{4,}", v["title"].lower())))
        days = abs((dt.date.fromisoformat(v["published"][:10]) - sd).days)
        s += 3 if days <= 14 else 1 if days <= 60 else 0
        if s > score:
            best, score = v["id"], s
    return best if score >= 3 else None


def cap(shorts):
    per = {}
    for s in shorts.values():
        per.setdefault(s["channel_id"], []).append(s)
    keep = {}
    for vs in per.values():
        for s in sorted(vs, key=lambda s: -s["views"])[:CAP_PER_CHANNEL]:
            keep[s["id"]] = s
    return keep


def backfill():
    from match import Matcher
    from update import channels_all, video_record
    pool, by = store.people_pool()
    m = Matcher(pool)
    chans = channels_all(by)
    rej = store.load("rejected.json", {})
    shorts = {} if "--fresh" in sys.argv else {s["id"]: s for s in store.load("shorts.json", [])}
    vbp = {}
    for v in store.load("videos.json", []):
        for q in v["people"]:
            vbp.setdefault(q, []).append(v)
    names = {c.get("title"): cid for cid, c in chans.items()}
    ids = [k for k, r in rej.items() if r["r"].startswith(("under 4 min", "clip/highlights")) and r["c"] in names and k not in shorts]
    print(f"{len(ids)} set-aside short candidates from trusted channels", file=sys.stderr)
    meta = yt.videos(ids)
    n = 0
    for vid, mv in meta.items():
        c = chans.get(mv["snippet"]["channelId"])
        if not c:
            continue
        rec = video_record(mv, {}, c["tier"], c)
        sp, mn, _ = m.roles(rec["title"])
        fm = None
        full = [q for q, how in sp if how == "full"]
        if len(full) == 1:
            fm = match_full(dict(rec, people=full), vbp)
        people, why = triage_short(rec, sp, mn, c["tier"], c.get("hosts", []), c, m, fm)
        if people and rec["embeddable"]:
            rec["people"], rec["reason"] = people, f"Short · {why}"
            rec["full"] = fm
            shorts[vid] = rec
            n += 1
    shorts = cap(shorts)
    store.save("shorts.json", list(shorts.values()))
    print(f"kept {len(shorts)} shorts ({n} passed before the per-channel cap) · {yt.usage()}", file=sys.stderr)


if __name__ == "__main__":
    if sys.argv[1:2] == ["backfill"]:
        backfill()
