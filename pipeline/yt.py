"""Minimal YouTube Data API v3 client with a quota ledger.

Costs (units): channels.list 1, playlistItems.list 1, videos.list 1 (50 ids).
Default project quota is 10,000 units/day for those. search.list has its OWN
bucket of 100 calls/day (1 per call); we use at most 80. The ledger in
data/state/quota.json stops us before either limit.
"""
import json, os, re, datetime as dt
from pathlib import Path
import net

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "data" / "state" / "quota.json"
API = "https://www.googleapis.com/youtube/v3/"
DAILY_UNIT_BUDGET = int(os.environ.get("YT_UNIT_BUDGET", 9000))
DAILY_SEARCH_BUDGET = int(os.environ.get("YT_SEARCH_BUDGET", 80))


def _key():
    k = os.environ.get("YOUTUBE_API_KEY")
    if not k and (ROOT / ".env").exists():
        for line in (ROOT / ".env").read_text().splitlines():
            if line.startswith("YOUTUBE_API_KEY="):
                k = line.split("=", 1)[1].strip()
    if not k:
        raise SystemExit("YOUTUBE_API_KEY not set")
    return k


class QuotaExceeded(Exception):
    pass


def _today():
    # YouTube quota resets at midnight Pacific; UTC-8 is close enough for a ledger.
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=8)).date().isoformat()


def _ledger():
    if LEDGER.exists():
        d = json.loads(LEDGER.read_text())
        if d.get("day") == _today():
            return d
    return {"day": _today(), "units": 0, "searches": 0}


def _spend(units, search=False):
    d = _ledger()
    if d["units"] + units > DAILY_UNIT_BUDGET:
        raise QuotaExceeded(f"unit budget reached ({d['units']})")
    if search and d["searches"] + 1 > DAILY_SEARCH_BUDGET:
        raise QuotaExceeded(f"search budget reached ({d['searches']})")
    d["units"] += units
    d["searches"] += 1 if search else 0
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(d))


def usage():
    return _ledger()


def call(endpoint, units=1, search=False, **params):
    _spend(units, search)
    params["key"] = _key()
    r = net.get(API + endpoint, params=params)
    if r.status_code == 403 and "quota" in r.text.lower():
        raise QuotaExceeded(r.text[:200])
    if r.status_code == 404:
        return {"items": []}
    r.raise_for_status()
    return r.json()


def channel_by_handle(handle):
    d = call("channels", part="snippet,contentDetails,statistics", forHandle=handle)
    return d["items"][0] if d.get("items") else None


def channels(ids):
    out = []
    ids = list(ids)
    for i in range(0, len(ids), 50):
        out += call("channels", part="snippet,contentDetails,statistics", id=",".join(ids[i:i + 50]), maxResults=50).get("items", [])
    return out


def playlist_items(playlist_id, max_pages=1, stop_before=None, start_token=None, cursor=None):
    """Yield snippet dicts from an uploads playlist (newest first).
    start_token resumes an earlier scan; cursor (a dict) receives the next page token ("" when finished)."""
    token = start_token
    for _ in range(max_pages):
        kw = {"pageToken": token} if token else {}
        d = call("playlistItems", part="snippet,contentDetails", playlistId=playlist_id, maxResults=50, **kw)
        older = False
        for it in d.get("items", []):
            s = it["snippet"]
            pub = it.get("contentDetails", {}).get("videoPublishedAt") or s.get("publishedAt")
            if stop_before and pub and pub < stop_before:
                older = True   # finish the page (uploads lists are not perfectly ordered), then stop
                continue
            yield {"id": it["contentDetails"]["videoId"], "title": s.get("title", ""),
                   "description": s.get("description", ""), "published": pub,
                   "channel_id": s.get("channelId"), "channel": s.get("channelTitle")}
        token = d.get("nextPageToken")
        if cursor is not None:
            cursor["next"] = token or ""
        if not token or older:
            return


def videos(ids):
    """Full metadata for up to N ids (50 per unit). Missing ids = removed/private."""
    out = {}
    ids = list(dict.fromkeys(ids))
    for i in range(0, len(ids), 50):
        d = call("videos", part="snippet,contentDetails,statistics,status,liveStreamingDetails",
                 id=",".join(ids[i:i + 50]), maxResults=50)
        for v in d.get("items", []):
            out[v["id"]] = v
    return out


def search(q, published_after=None, duration=None, max_results=50, region=None, lang=None):
    kw = {}
    if published_after: kw["publishedAfter"] = published_after
    if duration: kw["videoDuration"] = duration
    if region: kw["regionCode"] = region
    if lang: kw["relevanceLanguage"] = lang
    d = call("search", units=0, search=True, part="snippet", q=q, type="video",
             maxResults=max_results, order="relevance", safeSearch="none", **kw)
    return [{"id": it["id"]["videoId"], "title": it["snippet"]["title"],
             "description": it["snippet"]["description"], "published": it["snippet"]["publishedAt"],
             "channel_id": it["snippet"]["channelId"], "channel": it["snippet"]["channelTitle"]}
            for it in d.get("items", [])]


ISO_DUR = re.compile(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


def seconds(iso):
    m = ISO_DUR.fullmatch(iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s
