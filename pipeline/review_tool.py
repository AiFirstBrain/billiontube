"""Helpers for the weekly review session (see REVIEW.md).

  python pipeline/review_tool.py export N        # writes scratch/review_batch_*.json (N items each) for reviewers
  python pipeline/review_tool.py apply FILE...   # applies decision files

Decision file format (JSON list):
  [{"id": "VIDEOID", "decision": "approve"|"reject",
    "people": ["Q317521"],              # billionaires who SPEAK in it (approve only)
    "note": "Guest on show; named in title"}]
"""
import json, sys, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import store

TODAY = dt.date.today().isoformat()


def export(n):
    q = store.load("review_queue.json", [])
    _, by = store.people_pool()
    out = store.ROOT / "scratch"
    out.mkdir(exist_ok=True)
    for f in out.glob("review_batch_*.json"):
        f.unlink()
    for b in range(0, len(q), n):
        items = [{"id": v["id"], "title": v["title"], "channel": v["channel"], "tier": v["tier"],
                  "duration_min": round(v["duration"] / 60, 1), "published": v["published"][:10],
                  "views": v["views"], "lang": v.get("lang"), "description": v.get("description", "")[:600],
                  "rule_reason": v["reason"],
                  "candidates": [{"qid": x, "name": by[x]["name"], "desc": by[x].get("desc", "")}
                                 for x in dict.fromkeys(v["people"] + v.get("title_hits", [])) if x in by]}
                 for v in q[b:b + n]]
        (out / f"review_batch_{b // n:03d}.json").write_text(json.dumps(items, indent=1, ensure_ascii=False))
    print(f"{len(q)} items in {(len(q) + n - 1) // n} batches -> scratch/review_batch_*.json")


def apply(files):
    q = {v["id"]: v for v in store.load("review_queue.json", [])}
    videos = {v["id"]: v for v in store.load("videos.json", [])}
    rejected = store.load("rejected.json", {})
    _, by = store.people_pool()
    n = {"approve": 0, "reject": 0, "missing": 0}
    for f in files:
        for d in json.loads(Path(f).read_text()):
            v = q.pop(d["id"], None)
            if not v:
                n["missing"] += 1; continue
            if d["decision"] == "approve" and [p for p in d.get("people", []) if p in by]:
                v["people"] = [p for p in d["people"] if p in by]
                base = v["reason"].split(" · ")[0:2]
                v["reason"] = " · ".join(base + ["reviewed: " + d.get("note", "speaker confirmed")])[:220]
                v["reviewed"] = TODAY
                v.pop("title_hits", None)
                videos[v["id"]] = v
                n["approve"] += 1
            else:
                rejected[v["id"]] = {"t": v["title"][:120], "c": v["channel"], "r": "review: " + d.get("note", "rejected"), "d": TODAY}
                n["reject"] += 1
    store.save("review_queue.json", list(q.values()))
    store.save("videos.json", list(videos.values()))
    store.save("rejected.json", rejected, compact=True)
    print(n, "queue left:", len(q))


if __name__ == "__main__":
    if sys.argv[1] == "export":
        export(int(sys.argv[2]) if len(sys.argv) > 2 else 60)
    else:
        apply(sys.argv[2:])
