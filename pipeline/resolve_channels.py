"""Resolve channels.yaml handles to channel IDs (cached). 1 unit per new handle."""
import json, sys
from pathlib import Path
import yaml
sys.path.insert(0, str(Path(__file__).parent))
import yt

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "channels.yaml"
OUT = ROOT / "data" / "channels_resolved.json"


def load():
    return json.loads(OUT.read_text()) if OUT.exists() else {}


def main():
    cfg = yaml.safe_load(SRC.read_text())
    cache = load()
    for tier, rows in cfg.items():
        for row in rows or []:
            h = row["handle"]
            if h in cache and cache[h].get("id"):
                cache[h].update(tier=tier, hosts=row.get("hosts", []), note=row.get("note", ""), lang=row.get("lang", ""), raw=row.get("raw", False), solo=row.get("solo", False))
                continue
            ch = yt.channel_by_handle(h)
            if not ch:
                print("UNRESOLVED", h, file=sys.stderr)
                cache[h] = {"handle": h, "tier": tier, "id": None}
                continue
            cache[h] = {"handle": h, "tier": tier, "id": ch["id"], "title": ch["snippet"]["title"],
                        "uploads": ch["contentDetails"]["relatedPlaylists"]["uploads"],
                        "subs": int(ch["statistics"].get("subscriberCount", 0) or 0),
                        "videos": int(ch["statistics"].get("videoCount", 0) or 0),
                        "hosts": row.get("hosts", []), "note": row.get("note", ""), "lang": row.get("lang", ""), "raw": row.get("raw", False), "solo": row.get("solo", False)}
            print(f"{tier:8} {h:32} {cache[h]['title'][:40]:40} subs={cache[h]['subs']:>10,} vids={cache[h]['videos']}")
    # drop handles removed from yaml
    live = {r["handle"] for rows in cfg.values() for r in rows or []}
    cache = {h: v for h, v in cache.items() if h in live}
    OUT.write_text(json.dumps(cache, indent=1, ensure_ascii=False))
    print("units today:", yt.usage(), file=sys.stderr)


if __name__ == "__main__":
    main()
