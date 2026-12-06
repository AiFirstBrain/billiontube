"""Build the billionaire CANDIDATE pool from Wikipedia net-worth lists + Wikidata.

Output: data/candidates.json  (every person who was a USD billionaire per
Wikipedia lists or Wikidata P2218). The public roster (roster/roster.yaml) is
the subset that actually appears on video; see roster_finalize.py.

Never touches Forbes or Bloomberg sites: only wikipedia.org and wikidata.org.
"""
import json, re, sys, time, datetime as dt
from pathlib import Path
from bs4 import BeautifulSoup
sys.path.insert(0, str(Path(__file__).parent))
import net

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "candidates.json"

HUB = "Lists of people by net worth"
EXTRA = ["List of centibillionaires", "List of female billionaires", "Black billionaires",
         "List of richest Americans in history", "List of celebrities by net worth",
         "List of billionaire spacetravellers"]
SKIP = {"List of royalty by net worth", "List of music artists by net worth",
        "List of wealthiest families", "List of wealthiest charitable foundations",
        "List of wealthiest religious organizations", "List of countries by total wealth",
        "List of cities by number of billionaires", "List of countries by number of billionaires",
        "List of countries by the number of billionaires", "List of universities by number of billionaire alumni",
        "List of U.S. states by the number of billionaires"}

# currencies worth >= 1 USD (so a value >= 1e9 in them is >= $1B)
STRONG_CCY = {"Q4917": "USD", "Q4916": "EUR", "Q25224": "GBP", "Q25344": "CHF", "Q4730": "KWD"}

# rough USD conversion for display/tiering only (the original amount + currency is kept)
FX = {"Q4917": 1.0, "Q4916": 1.08, "Q25224": 1.27, "Q25344": 1.12, "Q4730": 3.25}

MONEY = re.compile(r"(?:US)?\$?\s*([0-9]{1,4}(?:[.,][0-9]{1,3})?)\s*(billion|bn|B\b)?", re.I)


def list_pages():
    d = net.wiki_api({"action": "query", "prop": "links", "titles": HUB, "pllimit": 500, "plnamespace": 0})
    titles = [l["title"] for p in d["query"]["pages"] for l in p.get("links", [])]
    keep = [t for t in titles if t not in SKIP and (
        (t.startswith("List of") and ("net worth" in t or "billionaire" in t)) or t.startswith("The World's Billionaires"))]
    return sorted(set(keep + EXTRA) - SKIP)


def parse_money(text, header_says_billions):
    text = text.replace("\xa0", " ")
    m = MONEY.search(text)
    if not m:
        return None
    v = float(m.group(1).replace(",", "."))
    if m.group(2) or header_says_billions:
        return v * 1e9
    if "million" in text.lower() or "mn" in text.lower():
        return v * 1e6
    return None


def parse_page(title):
    d = net.wiki_api({"action": "parse", "page": title, "prop": "text|revid", "redirects": 1})
    if "parse" not in d:
        return []
    revid = d["parse"].get("revid")
    soup = BeautifulSoup(d["parse"]["text"], "lxml")
    rows_out = []
    for table in soup.select("table.wikitable"):
        headers = [th.get_text(" ", strip=True).lower() for th in table.select("tr")[0].find_all(["th", "td"])] if table.select("tr") else []
        if not headers:
            continue
        nw_idx = next((i for i, h in enumerate(headers) if "worth" in h or "wealth" in h or "fortune" in h), None)
        if nw_idx is None:
            continue
        hdr = headers[nw_idx]
        billions = "billion" in hdr or "bn" in hdr
        year = None
        cap = table.find("caption")
        ctx = (cap.get_text(" ", strip=True) if cap else "")
        for prev in table.find_all_previous(["h2", "h3", "h4"], limit=1):
            ctx += " " + prev.get_text(" ", strip=True)
        ym = re.search(r"(19|20)\d\d", ctx)
        if ym:
            year = int(ym.group(0))
        name_idx = next((i for i, h in enumerate(headers) if h.startswith("name") or "person" in h or h == "billionaire"), None)
        for tr in table.select("tr")[1:]:
            cells = tr.find_all(["td", "th"])
            if len(cells) <= nw_idx:
                continue
            link = None
            search_cells = [cells[name_idx]] if name_idx is not None and name_idx < len(cells) else cells[:4]
            for c in search_cells:
                for a in c.find_all("a", href=True):
                    h = a["href"]
                    if h.startswith("/wiki/") and ":" not in h[6:] and not a.find_parent("sup"):
                        link = h[6:]
                        break
                if link:
                    break
            if not link:
                continue
            nw = parse_money(cells[nw_idx].get_text(" ", strip=True), billions)
            rows_out.append({"title": link.replace("_", " "), "net_worth": nw, "list": title,
                             "revid": revid, "year": year})
    return rows_out


def titles_to_qids(titles):
    from urllib.parse import unquote
    out = {}
    tl = [unquote(t) for t in titles]
    for i in range(0, len(tl), 50):
        chunk = tl[i:i + 50]
        d = net.wiki_api({"action": "query", "prop": "pageprops", "ppprop": "wikibase_item",
                          "titles": "|".join(chunk), "redirects": 1})
        q = d.get("query", {})
        norm = {n["from"]: n["to"] for n in q.get("normalized", [])}
        redir = {n["from"]: n["to"] for n in q.get("redirects", [])}
        bytitle = {p["title"]: p.get("pageprops", {}).get("wikibase_item") for p in q.get("pages", [])}
        for t in chunk:
            t2 = norm.get(t, t)
            t3 = redir.get(t2, t2)
            if bytitle.get(t3):
                out[t] = (bytitle[t3], t3)
        time.sleep(0.2)
    return out


WD_DETAILS = """
SELECT ?p ?pLabel ?label ?desc ?dob ?dod ?links ?yt ?occLabel ?alt ?enwiki ?genderLabel WHERE {
  VALUES ?p { %s }
  ?p wdt:P31 wd:Q5.
  OPTIONAL { ?p rdfs:label ?label FILTER(lang(?label)="en") }
  OPTIONAL { ?p schema:description ?desc FILTER(lang(?desc)="en") }
  OPTIONAL { ?p wdt:P569 ?dob } OPTIONAL { ?p wdt:P570 ?dod }
  OPTIONAL { ?p wdt:P2397 ?yt }
  OPTIONAL { ?p wdt:P106 ?occ }
  OPTIONAL { ?p wdt:P21 ?gender }
  OPTIONAL { ?p skos:altLabel ?alt FILTER(lang(?alt)="en") }
  OPTIONAL { ?enwiki schema:about ?p; schema:isPartOf <https://en.wikipedia.org/> }
  ?p wikibase:sitelinks ?links.
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}"""

WD_NETWORTH = """
SELECT ?p ?nw ?unit ?date ?ref ?statedLabel WHERE {
  ?p wdt:P31 wd:Q5; p:P2218 ?st.
  ?st psv:P2218 [wikibase:quantityAmount ?nw; wikibase:quantityUnit ?unit].
  FILTER(?nw >= 1000000000)
  OPTIONAL { ?st pq:P585 ?date }
  OPTIONAL { ?st prov:wasDerivedFrom ?r. OPTIONAL{?r pr:P854 ?ref} OPTIONAL{?r pr:P248 ?stated} }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}"""


def main():
    today = dt.date.today().isoformat()
    people = {}

    # 1. Wikidata net worth statements
    for b in net.sparql(WD_NETWORTH):
        unit = b["unit"]["value"].rsplit("/", 1)[-1]
        if unit not in STRONG_CCY:
            continue
        q = b["p"]["value"].rsplit("/", 1)[-1]
        nw = float(b["nw"]["value"])
        date = b.get("date", {}).get("value", "")[:10]
        ref = b.get("ref", {}).get("value", "")
        stated = b.get("statedLabel", {}).get("value", "")
        e = people.setdefault(q, {"qid": q, "nw_obs": []})
        e["nw_obs"].append({"usd": nw * FX[unit], "amount": nw, "ccy": STRONG_CCY[unit],
                            "date": date, "source": "Wikidata P2218" + (f" (stated in: {stated})" if stated else ""),
                            "ref": ref, "url": f"https://www.wikidata.org/wiki/{q}#P2218"})
    print("wikidata net-worth people:", len(people), file=sys.stderr)

    # 2. Wikipedia lists (cached: parsing ~130 pages is slow and rate-limited)
    cache = ROOT / "scratch" / "list_rows.json"
    if cache.exists() and "--fresh" not in sys.argv:
        rows = json.loads(cache.read_text()); pages = []
    else:
        rows = None; pages = list_pages()
    print("list pages:", len(pages), file=sys.stderr)
    rows = rows if rows is not None else []
    for t in pages:
        try:
            r = parse_page(t)
        except Exception as ex:  # keep going
            print("  fail", t, ex, file=sys.stderr); r = []
        print(f"  {t}: {len(r)} rows", file=sys.stderr)
        rows += r
        time.sleep(0.5)
    if pages:
        cache.parent.mkdir(exist_ok=True); cache.write_text(json.dumps(rows))
    rows = [r for r in rows if r["net_worth"] and r["net_worth"] >= 1e9]
    qmap = titles_to_qids({r["title"] for r in rows})
    for r in rows:
        if r["title"] not in qmap:
            continue
        q, canon = qmap[r["title"]]
        e = people.setdefault(q, {"qid": q, "nw_obs": []})
        e["nw_obs"].append({"usd": r["net_worth"], "amount": r["net_worth"], "ccy": "USD",
                            "date": str(r["year"]) if r["year"] else "", "source": f"Wikipedia: {r['list']}",
                            "url": f"https://en.wikipedia.org/w/index.php?title={r['list'].replace(' ', '_')}&oldid={r['revid']}"})

    # 3. details for everyone
    qids = list(people)
    for i in range(0, len(qids), 200):
        vals = " ".join(f"wd:{q}" for q in qids[i:i + 200])
        for b in net.sparql(WD_DETAILS % vals):
            q = b["p"]["value"].rsplit("/", 1)[-1]
            e = people[q]
            e["human"] = True
            g = lambda k: b.get(k, {}).get("value")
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
            if g("genderLabel"): e["gender"] = g("genderLabel")
        time.sleep(1)

    out = []
    for q, e in people.items():
        if not e.get("human") or not e.get("name"):
            continue
        for k in ("yt_channels", "occupations", "aliases"):
            if k in e: e[k] = sorted(e[k])
        e["living"] = "died" not in e
        out.append(e)
    out.sort(key=lambda e: -e.get("sitelinks", 0))
    OUT.write_text(json.dumps({"generated": today, "people": out}, indent=1, ensure_ascii=False))
    print("candidates:", len(out), file=sys.stderr)


if __name__ == "__main__":
    main()
