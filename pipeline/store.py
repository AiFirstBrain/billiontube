"""Tiny JSON store for the pipeline. Everything lives in data/ and is committed."""
import json, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
STATE = DATA / "state"

# The whole site is a rolling window: nothing published more than this many days ago is found, stored or shown.
WINDOW_DAYS = 30


def cutoff():
    """Oldest allowed publish time, as an ISO string comparable with YouTube's publishedAt."""
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")


def in_window(v):
    return (v.get("published") or "") >= cutoff()


def load(name, default):
    p = DATA / name
    return json.loads(p.read_text()) if p.exists() else default


def save(name, obj, compact=False):
    p = DATA / name
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=None if compact else 1, sort_keys=False))
    tmp.replace(p)


def people_pool():
    """All billionaire candidates (for name matching), with manual overrides applied."""
    import yaml
    pool = load("candidates.json", {"people": []})["people"]
    ov_path = ROOT / "roster" / "overrides.yaml"
    ov = yaml.safe_load(ov_path.read_text()) if ov_path.exists() else {}
    ov = ov or {}
    drop = set(ov.get("exclude", []) or [])
    keep = set(ov.get("include", []) or [])
    import re as _re
    office = _re.compile(r"\b(King|Queen|Emir|Sultan|Grand Duke|Crown Prince|monarch|President of|Prime Minister|Chancellor of|ruler of|Prince of|head of state|dictator|Supreme Leader|politician|militant|mercenary)\b")
    crime = _re.compile(r"sex offender|drug lord|drug traffick|terroris|convicted|fraudster|crime boss|mobster|cartel", _re.I)
    biz = _re.compile(r"business|investor|entrepreneur|industrialist|tycoon|magnate|executive|founder", _re.I)
    # heads of state/government and monarchs are out by default (their speaking is office business); see overrides `include`
    pool = [p for p in pool if p["qid"] not in drop and (p["qid"] in keep or (
        not (office.search(p.get("desc") or "") and not biz.search(p.get("desc") or ""))
        and not crime.search(p.get("desc") or "")))]
    by = {p["qid"]: p for p in pool}
    for q, patch in (ov.get("people", {}) or {}).items():
        if q in by:
            extra = patch.get("aliases_add", [])
            by[q].setdefault("aliases", [])
            by[q]["aliases"] = list(dict.fromkeys(by[q]["aliases"] + extra))
            for k, v in patch.items():
                if k != "aliases_add":
                    by[q][k] = v
    from urllib.parse import unquote
    import re
    for p in pool:
        # display name = English Wikipedia title (the common name: "Ken Griffin", not "Kenneth C. Griffin")
        if p.get("enwiki") and not p.get("_named"):
            t = re.sub(r"\s*\([^)]*\)$", "", unquote(p["enwiki"].rsplit("/", 1)[-1]).replace("_", " "))
            if t and t != p["name"]:
                p["aliases"] = list(dict.fromkeys((p.get("aliases") or []) + [p["name"]]))
                p["name"] = t
            p["_named"] = True
        seen, obs = set(), []
        for o in p.get("nw_obs", []):
            k = (o.get("source"), o.get("usd"), o.get("date"))
            if k not in seen:
                seen.add(k); obs.append(o)
        p["nw_obs"] = obs
    for p in pool:  # historical titans: died before 2000 -> Legends only
        d = p.get("died") or ""
        if d[:4].isdigit() and int(d[:4]) < 2000:
            p["legend"] = True
    return pool, by
