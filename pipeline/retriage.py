"""Re-check auto-approved videos against the current rules (after a rules change).
Reviewed videos (human/AI-checked) are left alone. Usage: python pipeline/retriage.py"""
import sys, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import store, rules
from match import Matcher


def main():
    pool, by = store.people_pool()
    m = Matcher(pool)
    from update import channels_all
    chans = channels_all(by)
    own = {}
    videos, rej, review = store.load("videos.json", []), store.load("rejected.json", {}), store.load("review_queue.json", [])
    keep, n = [], {"kept": 0, "review": 0, "reject": 0}
    for v in videos:
        if v.get("reviewed") and not (v["tier"] == "news" and "--news" in sys.argv):
            keep.append(v); n["kept"] += 1; continue
        c = chans.get(v["channel_id"]) or own.get(v["channel_id"]) or {}
        v["raw_channel"] = bool(c.get("raw"))
        th, mentions, head_other = m.roles(v["title"])
        legend = any(by.get(q, {}).get("legend") for q, _ in th)
        hosts = [h for h in c.get("hosts", []) if h in by]
        status, people, reason = rules.triage(v, th, [], v["tier"], hosts, legend, mentions, head_other,
                                              rules.died_cutoff([q for q, _ in th] or v["people"], by))
        if status == "approve" and v["tier"] != "official" and any(q in m.obscure for q in people):
            status = "review"
        if status == "approve":
            keep.append(v); n["kept"] += 1
        elif status == "review":
            v["reason"] = reason; v["title_hits"] = [q for q, _ in th]; review.append(v); n["review"] += 1
        else:
            rej[v["id"]] = {"t": v["title"][:120], "c": v["channel"], "r": "retriage: " + reason, "d": dt.date.today().isoformat()}
            n["reject"] += 1
    store.save("videos.json", keep); store.save("review_queue.json", review); store.save("rejected.json", rej, compact=True)
    print(n, file=sys.stderr)


if __name__ == "__main__":
    main()
