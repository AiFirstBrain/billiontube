"""Embed every catalog video with all-MiniLM-L6-v2 (open source, 384 dims) for
client-side semantic search. The browser embeds the query with the same model
(transformers.js, Xenova/all-MiniLM-L6-v2) and does a dot product.

Output: site/data/emb.bin (int8, normalized x127) + site/data/emb_ids.json.
Cache: data/state/emb_cache.npz so only new videos are embedded each day.
"""
import json, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "site" / "data" / "catalog.json"
CACHE = ROOT / "data" / "state" / "emb_cache.npz"


def text(v, people):
    names = ", ".join(people[q]["n"] for q in v["p"] if q in people)
    desc = "; ".join(people[q].get("d", "") for q in v["p"] if q in people)
    return f"{names}: {v['t']}. {v['s']} ({desc})"[:900]


def main():
    from fastembed import TextEmbedding
    cat = json.loads(CAT.read_text())
    vids, people = cat["videos"], cat["people"]
    cache = {}
    if CACHE.exists():
        z = np.load(CACHE, allow_pickle=False)
        cache = dict(zip(z["ids"].tolist(), z["vecs"]))
    todo = [v for v in vids if v["i"] not in cache]
    if todo:
        model = TextEmbedding("sentence-transformers/all-MiniLM-L6-v2")
        for v, e in zip(todo, model.embed([text(v, people) for v in todo], batch_size=64)):
            e = np.asarray(e, dtype=np.float32)
            cache[v["i"]] = (e / np.linalg.norm(e) * 127).round().clip(-127, 127).astype(np.int8)
    ids = [v["i"] for v in vids]
    mat = np.stack([cache[i] for i in ids]) if ids else np.zeros((0, 384), np.int8)
    (ROOT / "site" / "data" / "emb.bin").write_bytes(mat.astype(np.int8).tobytes())
    (ROOT / "site" / "data" / "emb_ids.json").write_text(json.dumps(ids))
    keep = set(ids)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    k = [i for i in cache if i in keep]
    np.savez_compressed(CACHE, ids=np.array(k), vecs=np.stack([cache[i] for i in k]) if k else np.zeros((0, 384), np.int8))
    print(f"embedded {len(todo)} new, {len(ids)} total", file=sys.stderr)


if __name__ == "__main__":
    main()
