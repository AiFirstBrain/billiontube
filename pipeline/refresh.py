"""Refresh statistics of every stored video (YouTube API policy III.E.4: stored
statistics must be refreshed within 30 days) and drop videos that disappeared.

Costs 1 unit per 50 videos, so refreshing everything daily is cheap
(10,000 videos = 200 units). Also keeps a short daily views history for Trending.
"""
import sys, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import yt, store

TODAY = dt.date.today().isoformat()
MAX_AGE_DAYS = 30


def main():
    videos = store.load("videos.json", [])
    review = store.load("review_queue.json", [])
    shorts = store.load("shorts.json", [])
    hist = store.load("state/views_history.json", {})
    ids = [v["id"] for v in videos + review + shorts]
    try:
        meta = yt.videos(ids)
    except yt.QuotaExceeded as ex:
        print("quota hit during refresh:", ex, file=sys.stderr)
        meta = None
    removed = []
    if meta is not None:
        for lst in (videos, review, shorts):
            for v in lst:
                m = meta.get(v["id"])
                if not m:
                    removed.append(v)
                    continue
                st = m.get("statistics", {})
                v["views"] = int(st.get("viewCount", 0) or 0)
                v["likes"] = int(st.get("likeCount", 0) or 0)
                v["comments"] = int(st.get("commentCount", 0) or 0)
                v["title"] = m["snippet"]["title"]
                v["embeddable"] = m.get("status", {}).get("embeddable", True)
                v["stats_at"] = TODAY
                h = hist.setdefault(v["id"], [])
                if not h or h[-1][0] != TODAY:
                    h.append([TODAY, v["views"]])
                hist[v["id"]] = h[-15:]
    gone = {v["id"] for v in removed}
    # safety: never trust stats older than 30 days; hide them until refreshed
    stale = {v["id"] for v in videos if (dt.date.today() - dt.date.fromisoformat(v.get("stats_at", "2000-01-01"))).days > MAX_AGE_DAYS}
    if gone:
        log = store.load("removed.json", {})
        for v in removed:
            log[v["id"]] = {"t": v["title"], "c": v["channel"], "d": TODAY}
        store.save("removed.json", log, compact=True)
    videos = [v for v in videos if v["id"] not in gone and v["id"] not in stale]
    review = [v for v in review if v["id"] not in gone]
    shorts = [v for v in shorts if v["id"] not in gone and v.get("embeddable", True)]
    store.save("shorts.json", shorts)
    hist = {k: h for k, h in hist.items() if k not in gone}
    store.save("videos.json", videos)
    store.save("review_queue.json", review)
    store.save("state/views_history.json", hist, compact=True)
    print(f"refreshed {len(ids)} · removed {len(gone)} · dropped stale {len(stale)}", file=sys.stderr)


if __name__ == "__main__":
    main()
