"""Keep the 30-day window honest: refresh the statistics of every stored video, drop videos that
disappeared from YouTube, and delete everything that has aged out (videos, shorts, review items, history).

Costs 1 unit per 50 videos, so doing this on every run is cheap. Also meets YouTube API policy III.E.4
(stored statistics may not be older than 30 days).
"""
import sys, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import yt, store

NOW = dt.datetime.now(dt.timezone.utc)
TODAY = NOW.date().isoformat()


def main():
    lists = {n: [v for v in store.load(n, []) if store.in_window(v)] for n in ("videos.json", "shorts.json", "review_queue.json")}
    hist = store.load("state/views_history.json", {})
    ids = [v["id"] for lst in lists.values() for v in lst]
    gone = set()
    try:
        meta = yt.videos(ids)
        gone = set(ids) - set(meta)
        if len(gone) > max(20, 0.25 * len(ids)):      # an API hiccup, not a mass takedown
            print(f"{len(gone)} of {len(ids)} videos missing at once: keeping them until the next run", file=sys.stderr)
            gone = set()
    except Exception as ex:                           # stats can wait for the next run; ageing out can't
        print("stats refresh skipped:", type(ex).__name__, str(ex)[:120], file=sys.stderr)
        meta = {}
    for lst in lists.values():
        for v in lst:
            m = meta.get(v["id"])
            if not m:
                continue
            st = m.get("statistics", {})
            v["views"] = int(st.get("viewCount", 0) or 0)
            v["likes"] = int(st.get("likeCount", 0) or 0)
            v["comments"] = int(st.get("commentCount", 0) or 0)
            v["title"] = m["snippet"]["title"]
            v["description"] = (m["snippet"].get("description") or "")[:600]
            v["embeddable"] = m.get("status", {}).get("embeddable", True)
            v["stats_at"] = TODAY
            hist[v["id"]] = (hist.get(v["id"], []) + [[NOW.strftime("%Y-%m-%dT%H:%M"), v["views"]]])[-60:]
    log = {k: r for k, r in store.load("removed.json", {}).items()
           if r.get("d", "") >= (NOW - dt.timedelta(days=60)).date().isoformat()}
    for lst in lists.values():
        for v in lst:
            if v["id"] in gone:
                log[v["id"]] = {"t": v["title"], "c": v["channel"], "d": TODAY}
    store.save("removed.json", log, compact=True)
    for name, lst in lists.items():
        store.save(name, [v for v in lst if v["id"] not in gone and (name != "shorts.json" or v.get("embeddable", True))])
    live = set(ids) - gone
    store.save("state/views_history.json", {k: h for k, h in hist.items() if k in live}, compact=True)
    print(f"refreshed {len(meta)} of {len(ids)} · removed {len(gone)}", file=sys.stderr)


if __name__ == "__main__":
    main()
