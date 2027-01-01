"""Polite HTTP helper: one shared session, User-Agent, retry on 429/5xx."""
import time, requests

UA = "BillionTube/0.1 (https://github.com/AiFirstBrain/billiontube; data pipeline)"
_s = requests.Session()
_s.headers["User-Agent"] = UA


def get(url, params=None, tries=6, timeout=60, **kw):
    r, err = None, None
    for i in range(tries):
        try:
            r = _s.get(url, params=params, timeout=timeout, **kw)
        except requests.RequestException as ex:
            err = ex
            time.sleep(2 ** i); continue
        if r.status_code in (429, 500, 502, 503, 504):
            wait = int(r.headers.get("retry-after", 0) or 0) or 2 ** (i + 1)
            time.sleep(min(wait + 1, 90)); continue
        return r
    if r is None:
        raise err
    r.raise_for_status()
    return r


def wiki_api(params, lang="en"):
    p = {"format": "json", "formatversion": 2, **params}
    return get(f"https://{lang}.wikipedia.org/w/api.php", p).json()


def sparql(query):
    r = get("https://query.wikidata.org/sparql", {"query": query},
            headers={"Accept": "application/sparql-results+json"}, timeout=120)
    return r.json()["results"]["bindings"]
