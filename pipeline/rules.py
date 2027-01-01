"""Rule-based triage: approve / review / reject, with a human-readable reason.

Auto-approve needs ALL of: a trusted channel (official or known show, or a
major-news channel with an interview signal), one to three roster people named
as SPEAKERS in the title (or the channel's known billionaire host), and no
commentary/compilation/scam signal. Nobody has to clear a queue for the site to
stay fresh: review_queue.json only holds optional extras, and they expire with
the 30-day window.
"""
import re

REJECT_TITLE = re.compile(r"""(
  \breact(s|ion|ing)?\b | \bcompilation\b | \bmotivat(ion|ional)\b | \bbest\ moments\b | \bbest\ of\b |
  \btop\ \d+\b | \bai\ (voice|generated)\b | \bdeepfake\b | \bexplained\b | \bdocumentary\b |
  \bthe\ (rise|story|truth)\b | \brise\ and\ fall\b | \bhow\ .{1,40}\ (became|built|lost)\b | \bwhy\ .{1,60}\ (is|are|did|does|will|just)\b |
  \bbreakdown\b | \banalysis\b | \bgiveaway\b | \bfree\ (btc|bitcoin|eth|crypto)\b | \bdouble\ your\b | \bqr\ code\b |
  \#shorts | \bsigma\b | \bmindset\ (edit|speech)\b | \bspeech\ that\b | \bwill\ change\ your\ life\b |
  \blessons\ from\b | \brules\ for\ success\b | \bnet\ worth\b | \blifestyle\b | \bmansion\b | \bcars?\ collection\b |
  \bstock\ (price|forecast)\b | \bpredicts?\b.*\bcrash\b | \bshorts?\b\s*$ | \btrailer\b | \bteaser\b |
  \bclip\ ?\#?\d+\b | \bpart\ \d+\ of\ \d+\b | \bfunny\b | \broast(ed|s)?\b | \bmeme\b | \bimpersonat |
  \bexposed\b | \bcouldn.?t\ believe\b | \bdestroy(s|ed)\b | \bshocking\b | \btruth\ about\b | \byou\ won.?t\ believe\b |
  \bis\ finished\b | \bjust\ (did|said|revealed|admitted)\b | \bleaked\b | ,\s*more\s*(\||$) | \bthe\ takeout\b | \bthis\ panel\b | \bpanel\ says\b | \banalysts?\b | \bmarket\ reacts\b | \bstocks?\ (falls?|jumps?|soars?|slides?|plunges?|tanks?)\b | \bwhat\ .{1,30}\ means\b | \bwhat\ to\ know\b | \bprepares?\ (for|to)\b | \bahead\ of\b | \bpreview\b | \bexplainer\b | \brecap\b | \bhere.?s\ (what|why|how)\b | \bwhat\ (he|she)\ said\b | \btakeaways?\b | \bbreaks?\ silence\b | \bwhat\ happened\ to\b |
  \bदेखिए\b | \bकहानी\b
)""", re.I | re.X)

STRONG_INTERVIEW = re.compile(r"""(
  \binterview(s|ed)?\b | \bsits?\ down\b | \bin\ conversation\b | \bconversation\ with\b | \bfireside\b |
  \bkeynote\b | \bq\s?&\s?a\b | \btestif(y|ies|ied)\b | \btestimony\b | \bhearing\b | \bfull\ (speech|remarks|interview|episode|conversation)\b |
  \bannual\ (meeting|shareholders?)\b | \bshareholder(s)?\ meeting\b | \bpodcast\b | \bspeaks\b | \bspeech\b | \blecture\b |
  \bpanel\b | \btalks?\ (with|to|about)\b | \bjoins\b | \bin\ his\ own\ words\b | \bin\ her\ own\ words\b | \bexclusive\b |
  \bcommencement\b | \baddress(es)?\b | \bremarks\b | \bदिल\ की\ बात\b | \bबातचीत\b
)""", re.I | re.X)

LIVE_SCAM = re.compile(r"\b(live|livestream)\b.*\b(btc|bitcoin|eth|crypto|giveaway|xrp|doge)\b", re.I)


MIN_SEC = 181          # anything shorter is a Short (pipeline/shorts.py); no gap in between
SHOW_MIN = 300

# A title that is about the person, not them talking.
ABOUT_THEM = re.compile(r"\b(impersonat\w*|deal dies|richest|worth \$|red carpet|speculation|rumou?rs?|reportedly|to (testify|speak|step down|face)|"
                        r"dies|dead|death of|obituary|tribute|grill(s|ed|ing)?|slam(s|med)?|sues?|arrest\w*|wedding|divorce|bombed|scandals?|"
                        r"contradict\w*|faces?|under fire|closed[- ]door|meltdown|heated|showdown|gala)\b|नहीं रहे|विरासत", re.I)
# What may stand in front of a name that opens a title: "WATCH:", "Nvidia CEO", "Palantir's"
OPENER = re.compile(r"^(?!.*\b(?i:meets?|questions?|asks?|warns?|accuses?|urges?|defends?|presses|praises|calls|sen|rep|senator|pm)\b)[\W_]*(?:(?i:must watch|watch|full interview|full|live|replay|exclusive|in full|breaking)\b[\W_]*)*"
                    r"(?:(?:[A-Z][\w&.']*\s+(?:&\s+)?){0,4}(?i:co-?founder|founder|ceo|chairman|chairperson|chair|chief|president|billionaire|boss|owner|promoter|md|investor)\s+"
                    r"(?:(?:and|&)\s+\w+\s+)?|[A-Z][\w&.]*(?:\s[A-Z][\w&.]*)?['’]s\s+)?$")
# What follows the name when the person is the one talking
TALKS = re.compile(r"^\W*(?:(?:&|and|,)\s+[A-Z][\w.'-]+\s+[A-Z][\w.'-]+)?\s*(?:[:|]|(?:on|weighs in|remembers|discusses|explains|tells|talks|reflects|"
                   r"speaks|goes one-on-one|sits? down|delivers|makes (?:an )?opening|gives|joins (?:us|the show|cnbc|bloomberg|squawk|mad money|yahoo|fox)|in conversation|"
                   r"(?:full |exclusive )?(?:interview|speech|remarks|keynote|testimony|opening (?:statement|remarks)))\b)", re.I)
WITH_THEM = re.compile(r"\b(interview|conversation|one[- ]on[- ]one|fireside|q\s?&\s?a|sit[- ]?down|sits down|talks|speaks|chat)\b[^|]{0,25}\bwith\b[^|]{0,30}$", re.I)


def is_the_voice(title, people, matcher, dur=0):
    """News channels name people constantly. Keep a clip only when the title says this person is the one talking:
    it opens with them ("Palantir's Alex Karp: ..."), is an interview with them, or ends by attributing a quote to them."""
    flat = __import__("match").strip_accents(__import__("match").norm(title))
    for q, how, start, end in matcher.find(title, with_pos=True):
        if how != "full" or q not in people:
            continue
        pre, post = flat[:start], flat[end:]
        if OPENER.match(pre) and TALKS.match(post):
            if re.search(r"\b(him|his|her)\b", post, re.I) and not re.search(r"[\"'\u2018\u201c]", post):
                return False      # "Warren Buffett: Harvard rejected him" is a story told by someone else
            return not (re.search("audio only", title, re.I) and not re.match(r"\W*(?:(?:&|and)\s+\S+\s+\S+)?\s*:", post))
        if WITH_THEM.search(pre):
            return True
        if OPENER.match(pre) and re.match(r"\s+testifies (before|to)\b", post, re.I) and dur >= 1200:
            return True           # the testimony itself, not a report about it
        if dur >= 300 and re.search(r"\w+\s+\w+\s+\w+.*:\s+(?:[\w.'&-]+\s+){0,4}$", pre) and re.fullmatch(r"[\W\d]*(?:\|.*)?", post):
            return True
        return False      # only the first billionaire named in the title can be its voice
    return False


REUPLOAD = re.compile(r"fair use|copyright|credits?\s*(to|:)|original (video|interview|source)|source\s*:|no infringement|all rights|motivat|"
                      r"clips? (from|of)|taken from|watch the full|full (video|interview) (here|at|on)|ai[- ]generated|dubbed|fan (page|channel)", re.I)
HOSTING = re.compile(r"\b(joins? (us|me|our)|joined (us|me|our|\w+,? (and|to))|(sits?|sat|sitting) down with|speaks? (to|with) (us|our|me)|we (speak|spoke|talk|talked|sit|sat|interview|interviewed|welcome|discuss|are joined)|"
                     r"(our|my|this week'?s|today'?s) (guest|conversation|interview|host)|(i|we) (am|are|'m|'re) joined|i (sit|sat|speak|spoke|talk|talked|interview|interviewed)|in conversation with|"
                     r"welcom(e|es|ed|ing)|hosted|delivers? (the|a|his|her) (keynote|lecture|address|speech|commencement))\b", re.I)


def hosted_them(v, qid, matcher):
    """Does the description say, in the uploader's own voice, that this person was their guest or speaker?"""
    d = v.get("description") or ""
    if REUPLOAD.search(d) or REUPLOAD.search(v["title"]) or not STRONG_INTERVIEW.search(v["title"] + " " + d[:200]):
        return False
    t = __import__("match").strip_accents(__import__("match").norm(v["title"]))
    placed = any(q == qid and (re.search(r"\b(with|featuring|feat|ft|interview|by|meet|meets)\b[^|]{0,40}$", t[:s], re.I) or OPENER.match(t[:s])
                               or re.match(r"[^|]{0,25}\b(interview|keynote|speech|talks?|in conversation)\b", t[e:], re.I))
                 for q, _, s, e in matcher.find(v["title"], with_pos=True))
    return placed and any(q == qid and how == "full" and HOSTING.search(d[max(0, s - 170):e + 170]) for q, how, s, e in matcher.find(d, with_pos=True))


def old_recording(title, grace_year):
    """A fresh upload of an old event ("... 2014 interview") is not recent. grace_year is the year ~4 months ago."""
    yrs = [int(y) for y in re.findall(r"(?<![\d$₹€£.,])\b(19[5-9]\d|20[0-4]\d)\b(?!\s*(?:%|people|employees|jobs))", title)]
    return bool(yrs) and max(yrs) < grace_year


def fmt_dur(sec):
    h, m = divmod(sec // 60, 60)
    return f"{h}h {m:02d}m" if h else f"{m} min"


PERFORMANCE = re.compile(r"official (music )?video|lyric|\blive (at|from|in)\b|\bconcert\b|\btour\b|\bperformance\b|\bft\.|\bfeat\.|\(audio\)|\bremix\b|\bmusic\b|\bsong\b|\balbum\b|\bchallenge\b|\bprank\b|\$\d+,?\d* vs|\bsurvive\b|\blast to\b", re.I)
NEWS_LIVE = re.compile(r"\U0001F534|\U0001F7E1|\U0001F535|\bLIVE\b|\blivestream|\bstreaming now\b")
CONTROVERSY = re.compile(r"\b(apologi[sz]e[sd]?|denies|denied|accused|allegations?|alleged|scandal|affairs?|controvers\w*|probe|lawsuit|sued|fired|ousted|resigns?|spy|investigat\w*|refuses?|closed\ doors|indicted|charged|subpoena\w*)\b", re.I)

CLIP = re.compile(r"\bclips?\b|\bhighlights?\b|\bshorts?\b", re.I)


ARCHIVAL = re.compile(r"\barchiv|\brare\b|\bfootage\b|\blost interview\b|\bvintage\b|\bnewsreel\b|\bclassic\b|\b(19\d\d|200\d|201\d)\b", re.I)


def triage(v, title_hits, desc_hits, tier, host_qids, is_legend, mentions=(), head_other=False, died=None, matcher=None, grace_year=None):
    """v: dict with title, duration(sec), live (bool).
    title_hits/desc_hits: [(qid, how)].
    Returns (status, people[qid], reason)."""
    t = v["title"]
    dur = v["duration"]
    full_title = [q for q, how in title_hits if how == "full"]
    sur_title = [q for q, how in title_hits if how == "surname"]
    hosts_here = [q for q in host_qids]
    tier_label = {"official": "Official channel", "show": "Known show", "news": "Major news",
                  "archive": "Archive footage", "unknown": "Unknown channel"}[tier]

    if v.get("upcoming"):
        return "skip", [], "upcoming stream"
    if LIVE_SCAM.search(t):
        return "reject", [], "crypto/giveaway stream pattern"
    if not (title_hits or desc_hits or hosts_here):
        return "reject", [], "no roster person named"
    if dur < MIN_SEC:
        return "reject", [], f"under 3 min ({dur}s)"
    if tier == "archive" or is_legend or (grace_year and old_recording(t, grace_year)):
        return "reject", [], "old footage uploaded again, not something said this month"
    if died and v["published"][:10] > died:
        return "reject", [], "uploaded after their death: old footage or a video about them"
    if not title_hits and mentions and not host_qids:
        return "reject", [], "billionaire is mentioned in the title, not speaking"
    if CLIP.search(t) and dur < 1200:
        return "reject", [], "clip/highlights of a longer video"
    if REJECT_TITLE.search(t):
        bad = REJECT_TITLE.search(t).group(0).strip()
        if tier in ("official", "show") and full_title:
            return "review", full_title, f"{tier_label}, but title looks like commentary/edit ('{bad}')"
        return "reject", [], f"commentary/edit/scam signal in title ('{bad}')"

    people = full_title or sur_title or hosts_here or [q for q, _ in desc_hits]
    people = list(dict.fromkeys(people))
    strong = bool(STRONG_INTERVIEW.search(t))
    base = f"{tier_label} · {fmt_dur(dur)}"

    if tier in ("official", "show"):
        if full_title and tier == "show" and ABOUT_THEM.search(t):
            return "review", people, f"{base} · may be about them"
        if 1 <= len(full_title) <= 3 and dur >= (MIN_SEC if tier == "official" else SHOW_MIN):
            return "approve", full_title, f"{base} · named in title"
        if not full_title and hosts_here and PERFORMANCE.search(t):
            return "reject", [], "music/performance video, not them speaking"
        if not full_title and hosts_here and dur >= 1200 and not desc_hits:
            return "approve", hosts_here, f"{base} · channel host is a billionaire"
        if not full_title and hosts_here and dur >= 600:
            return "review", list(dict.fromkeys(hosts_here + [q for q, _ in desc_hits])), f"{base} · host channel, others named in description"
        if full_title:
            return "review", people, f"{base} · {'many names' if len(full_title) > 3 else 'very short'}"
        if sur_title:
            return "review", people, f"{base} · surname-only match"
        return "review", people, f"{base} · named only in description"

    if tier == "news":
        # News channels: live coverage and multi-hour shows are mostly anchors talking around the person.
        # Unedited feeds (C-SPAN, marked raw in channels.yaml) are exempt.
        # exception: full shareholder/annual meetings ARE the person talking for hours (e.g. Berkshire on Yahoo/CNBC)
        meeting = re.search(r"\b(annual (shareholders? )?meeting|shareholders? meeting|\bagm\b)", t, re.I)
        if not v.get("raw_channel") and not meeting:
            if dur > 6000:
                return "reject", [], "long news broadcast: mostly anchors and filler"
            if NEWS_LIVE.search(t):
                return "reject", [], "news live coverage: anchors talk around the event"
            if CONTROVERSY.search(t) and not re.search(r"\binterview\b|\bsits? down|\bone-on-one|\bin conversation|\bopening (statement|remarks)|\btestifies\b", t, re.I):
                return "reject", [], "news item about a controversy, not their own words"
        if 1 <= len(full_title) <= 2 and not ABOUT_THEM.search(t) and (meeting or is_the_voice(t, full_title, matcher, dur)):
            return "approve", full_title, f"{base} · named as the one speaking"
        if full_title and strong:
            return "review", people, f"{base} · interview signal, needs check"
        if full_title and dur >= 900:
            return "review", people, f"{base} · long segment naming them"
        return "reject", [], "news item without interview signal"

    # A channel we don't know, usually found by search: the title must present them as the speaker and the
    # uploader's own description must say they hosted the conversation. Everything else waits in the review queue.
    if len(full_title) == 1 and dur >= 600 and not ABOUT_THEM.search(t) and not CONTROVERSY.search(t) and \
            v.get("channel_subs", 0) >= 5000 and matcher is not None and hosted_them(v, full_title[0], matcher):
        return "approve", full_title, f"{fmt_dur(dur)} · the channel's own interview, per its description"
    if full_title and strong and dur >= 600:
        return "review", people, f"{base} · needs corroboration"
    return "reject", [], "unknown channel without strong interview signal"


def died_cutoff(people_q, by):
    """Latest death date + 30 days if EVERY person died, else None (ISO date string)."""
    import datetime as _dt
    ds = [by.get(q, {}).get("died") or "" for q in people_q]
    if not ds or not all(len(d) >= 10 and d[:4].isdigit() for d in ds):
        return None
    return (_dt.date.fromisoformat(max(ds)[:10]) + _dt.timedelta(days=30)).isoformat()
