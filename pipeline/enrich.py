"""For roster people (>=1 approved video) whose only evidence is a Wikipedia category
(no figure), read their Wikipedia article once and record the stated net worth.
Cheap: only new roster people, 50 articles per request. Marks tried people so it never repeats."""
import json, sys
from pathlib import Path
from urllib.parse import unquote
sys.path.insert(0, str(Path(__file__).parent))
import net, store
from roster_categories import parse_article, OUT


def main():
    cand = json.loads(OUT.read_text())
    by = {p["qid"]: p for p in cand["people"]}
    on_video = {q for v in store.load("videos.json", []) for q in v["people"]}
    todo = [by[q] for q in on_video if q in by and not by[q].get("enriched")
            and not any(o.get("usd") for o in by[q]["nw_obs"]) and by[q].get("enwiki")]
    titles = {unquote(p["enwiki"].rsplit("/", 1)[-1]).replace("_", " "): p for p in todo}
    tl = list(titles)
    n = 0
    for i in range(0, len(tl), 50):
        d = net.wiki_api({"action": "query", "prop": "revisions", "rvprop": "content|ids", "rvslots": "main",
                          "titles": "|".join(tl[i:i + 50]), "redirects": 1})
        q = d.get("query", {})
        back = {r["to"]: r["from"] for r in q.get("redirects", [])}
        back.update({r["to"]: r["from"] for r in q.get("normalized", [])})
        for pg in q.get("pages", []):
            p = titles.get(pg["title"]) or titles.get(back.get(pg["title"], ""))
            if not p:
                continue
            p["enriched"] = True
            rev = (pg.get("revisions") or [{}])[0]
            nw = parse_article(rev.get("slots", {}).get("main", {}).get("content", ""))
            if nw and nw["usd"] >= 1e9 and not nw.get("floor"):
                p["nw_obs"].append({"usd": nw["usd"], "amount": nw["usd"], "ccy": "USD", "date": nw["year"],
                                    "source": "Wikipedia article",
                                    "url": f"https://en.wikipedia.org/w/index.php?title={pg['title'].replace(' ', '_')}&oldid={rev.get('revid')}"})
                n += 1
    OUT.write_text(json.dumps(cand, indent=1, ensure_ascii=False))
    print(f"enriched {n} of {len(todo)} roster people with an article net-worth figure", file=sys.stderr)


if __name__ == "__main__":
    main()
