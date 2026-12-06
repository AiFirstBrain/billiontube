"""Widen the candidate pool with Wikipedia's per-country billionaire categories
(e.g. "Category:Indian billionaires"), taking the net-worth figure from each
article's infobox. Run after roster_candidates.py; merges into data/candidates.json.
"""
import json, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import net
from roster_candidates import WD_DETAILS, OUT

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "scratch" / "cat_rows.json"


MW = """SELECT ?title ?item WHERE { SERVICE wikibase:mwapi {
  bd:serviceParam wikibase:endpoint "en.wikipedia.org"; wikibase:api "Generator";
  mwapi:generator "categorymembers"; mwapi:gcmtitle "%s"; mwapi:gcmtype "%s"; mwapi:gcmlimit "max".
  ?title wikibase:apiOutput mwapi:title. ?item wikibase:apiOutputItem mwapi:item. } }"""


def cat_members(cat, kind="page"):
    """Category listing through Wikidata Query Service's MWAPI bridge (fast, not rate-limited like the API)."""
    rows = net.sparql(MW % (cat.replace('"', '\\"'), kind))
    return [(r["title"]["value"], r.get("item", {}).get("value", "").rsplit("/", 1)[-1]) for r in rows]


LEGENDS = [("John D. Rockefeller", "List of richest Americans in history"),
           ("Henry Ford", "List of richest Americans in history"),
           ("J. Paul Getty", "List of richest Americans in history"),
           ("Howard Hughes", "List of richest Americans in history"),
           ("H. L. Hunt", "List of richest Americans in history"),
           ("Andrew Mellon", "List of richest Americans in history")]

NW = re.compile(r"\|\s*net_?worth\s*=\s*(.+)", re.I)
AMT = re.compile(r"(?:US\$|\$|USD\s?)\s*([0-9]+(?:\.[0-9]+)?)\s*(billion|million|bn)", re.I)


def parse_infobox(text):
    m = NW.search(text or "")
    if not m:
        return None
    line = m.group(1).split("\n")[0]
    line = re.sub(r"<ref[^>]*/>|<ref.*?</ref>|<ref.*", "", line)
    a = AMT.search(line.replace("&nbsp;", " ").replace("{{nbsp}}", " "))
    if not a:
        return None
    v = float(a.group(1)) * (1e9 if a.group(2).lower() in ("billion", "bn") else 1e6)
    y = re.search(r"\b(19|20)\d\d\b", line[a.end():a.end() + 120] + " " + line)
    return {"usd": v, "year": y.group(0) if y else ""}


LEAD_NW = re.compile(r"net worth\]*\s*(?:of|at|was|is|to be)\s*(?:an estimated\s*|approximately\s*|about\s*|around\s*)?(?:US)?\$\s*([0-9]+(?:\.[0-9]+)?)(?:&nbsp;|\s)*(billion|million)", re.I)


def parse_article(text):
    """Infobox net_worth, else a net-worth sentence in the article, else 'billionaire' in the lead."""
    r = parse_infobox(text)
    if r:
        return r
    m = LEAD_NW.search(text or "")
    if m:
        v = float(m.group(1)) * (1e9 if m.group(2).lower() == "billion" else 1e6)
        y = re.search(r"\b(?:as of|in)\s+(?:\w+\s+)?((?:19|20)\d\d)", text[max(0, m.start() - 120):m.end() + 60], re.I)
        return {"usd": v, "year": y.group(1) if y else "", "how": "article text"}
    body = re.sub(r"\{\{[^{}]*\}\}", "", text or "")
    body = re.sub(r"\{\{[^{}]*\}\}", "", body)
    lead = body.split("\n==")[0]
    if re.search(r"\bbillionaire\b", lead[-4000:], re.I):
        return {"usd": 1e9, "year": "", "how": "described as a billionaire", "floor": True}
    return None


def main():
    if CACHE.exists() and "--fresh" not in sys.argv:
        rows = json.loads(CACHE.read_text())
    else:
        subcats = [t for t, _ in cat_members("Category:Billionaires by nationality", "subcat")]
        extra = []
        for c in subcats:  # one level deeper (e.g. "American women billionaires")
            extra += [t for t, _ in cat_members(c, "subcat") if "billionaire" in t.lower()]
        cats = sorted(set(subcats + extra))
        print(len(cats), "billionaire categories", file=sys.stderr)
        rows = {}
        for c in cats:
            mem = cat_members(c)
            for t, q in mem:
                if q and not t.startswith(("List of", "Category:")):
                    rows.setdefault(q, {"title": t, "cat": c, "nw": None})
            time.sleep(0.2)
        CACHE.parent.mkdir(exist_ok=True)
        CACHE.write_text(json.dumps(rows))
    cand = json.loads(OUT.read_text())
    people = {p["qid"]: p for p in cand["people"]}
    new = []
    for q, r in rows.items():
        title = r["title"]
        url = "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")
        if r.get("nw") and r["nw"]["usd"] >= 1e9:
            obs = {"usd": r["nw"]["usd"], "amount": r["nw"]["usd"], "ccy": "USD", "date": r["nw"]["year"],
                   "source": "Wikipedia infobox", "url": url}
        else:
            obs = {"usd": None, "amount": None, "ccy": "USD", "date": "", "source": f"Wikipedia: {r.get('cat', 'billionaire category')}",
                   "url": "https://en.wikipedia.org/wiki/" + r.get("cat", "").replace(" ", "_")}
        if q in people:
            if obs["usd"] and not any(o.get("source") == "Wikipedia infobox" for o in people[q]["nw_obs"]):
                people[q]["nw_obs"].append(obs)
            continue
        people[q] = {"qid": q, "nw_obs": [obs]}
        new.append(q)
    # historical titans (the spec's "Legends"): nominal billionaires before the modern lists existed
    for name, src in LEGENDS:
        r = net.get("https://www.wikidata.org/w/api.php", {"action": "wbsearchentities", "search": name, "language": "en",
                                                           "type": "item", "limit": 1, "format": "json"}).json()
        if not r.get("search"):
            continue
        q = r["search"][0]["id"]
        obs = {"usd": None, "amount": None, "ccy": "USD", "date": "", "source": f"Wikipedia: {src}",
               "url": "https://en.wikipedia.org/wiki/" + src.replace(" ", "_")}
        if q not in people:
            people[q] = {"qid": q, "nw_obs": [obs]}; new.append(q)
        people[q]["legend"] = True
    # manual additions (roster/overrides.yaml `add:` Wikipedia titles): admitted only if the article's
    # infobox states a net worth >= US$1 billion, so the Wikipedia-only rule still holds.
    import yaml
    ovp = ROOT / "roster" / "overrides.yaml"
    adds = (yaml.safe_load(ovp.read_text()) or {}).get("add", []) if ovp.exists() else []
    for i in range(0, len(adds), 50):
        d = net.wiki_api({"action": "query", "prop": "revisions|pageprops", "rvprop": "content|ids", "rvslots": "main",
                          "ppprop": "wikibase_item", "titles": "|".join(adds[i:i + 50]), "redirects": 1})
        for pg in d.get("query", {}).get("pages", []):
            q = pg.get("pageprops", {}).get("wikibase_item")
            rev = (pg.get("revisions") or [{}])[0]
            nw = parse_article(rev.get("slots", {}).get("main", {}).get("content", ""))
            ok = nw and nw["usd"] >= 1e9
            print(f"  add {pg['title']}: {'OK' if ok else 'not admitted'} {nw}", file=sys.stderr)
            if not (q and ok):
                continue
            obs = {"usd": None if nw.get("floor") else nw["usd"], "amount": nw["usd"], "ccy": "USD", "date": nw["year"],
                   "source": "Wikipedia article" + (" (described as a billionaire)" if nw.get("floor") else ""),
                   "url": f"https://en.wikipedia.org/w/index.php?title={pg['title'].replace(' ', '_')}&oldid={rev.get('revid')}"}
            if q not in people:
                people[q] = {"qid": q, "nw_obs": [obs]}; new.append(q)
            elif not any(o.get("source") == "Wikipedia infobox" for o in people[q]["nw_obs"]):
                people[q]["nw_obs"].append(obs)
    print(len(new), "new people from categories", file=sys.stderr)
    for i in range(0, len(new), 40):
        vals = " ".join(f"wd:{q}" for q in new[i:i + 40])
        res = net.sparql(WD_DETAILS % vals)
        print(f"  details batch {i}: {len(res)} rows", file=sys.stderr)
        for b in res:
            q = b["p"]["value"].rsplit("/", 1)[-1]
            e = people[q]
            g = lambda k: b.get(k, {}).get("value")
            e["human"] = True
            nm = g("label") or (g("pLabel") if not re.fullmatch(r"Q\d+", g("pLabel") or "Q0") else None)
            if not nm and g("enwiki"):
                from urllib.parse import unquote
                nm = re.sub(r"\s*\([^)]*\)$", "", unquote(g("enwiki").rsplit("/", 1)[-1]).replace("_", " "))
            if nm: e["name"] = nm
            if g("desc"): e["desc"] = g("desc")
            m = re.match(r"^(\d{4})-", g("dob") or "")
            if m: e["birth_year"] = int(m.group(1))
            if g("dod"): e["died"] = g("dod")[:10] if re.match(r"^\d{4}-", g("dod")) else "unknown"
            e["sitelinks"] = int(g("links"))
            if g("yt"): e.setdefault("yt_channels", set()).add(g("yt"))
            if g("occLabel"): e.setdefault("occupations", set()).add(g("occLabel"))
            if g("alt"): e.setdefault("aliases", set()).add(g("alt"))
            if g("enwiki"): e["enwiki"] = g("enwiki")
        time.sleep(1)
    out = []
    for q, e in people.items():
        if q in new:
            if not e.get("human") or not e.get("name"):
                continue
            for k in ("yt_channels", "occupations", "aliases"):
                if k in e: e[k] = sorted(e[k])
            e["living"] = "died" not in e
        out.append(e)
    # Hindi labels so Devanagari titles match too
    qs = [e["qid"] for e in out]
    hi = {}
    for i in range(0, len(qs), 300):
        for b in net.sparql('SELECT ?p ?l WHERE { VALUES ?p {%s} ?p rdfs:label ?l FILTER(lang(?l)="hi") }' % " ".join("wd:" + q for q in qs[i:i + 300])):
            hi[b["p"]["value"].rsplit("/", 1)[-1]] = b["l"]["value"]
    for e in out:
        if e["qid"] in hi:
            e["labels_other"] = [hi[e["qid"]]]
    out.sort(key=lambda e: -e.get("sitelinks", 0))
    cand["people"] = out
    OUT.write_text(json.dumps(cand, indent=1, ensure_ascii=False))
    print("candidates:", len(out), file=sys.stderr)


if __name__ == "__main__":
    main()
