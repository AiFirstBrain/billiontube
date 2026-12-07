# BillionTube data: a guide for people and AI agents

This archive is the full BillionTube catalog: YouTube videos where people who have been US-dollar
billionaires speak on camera. It's rebuilt daily. Everything here is plain JSON or YAML.

## Files

| File | What it is |
|---|---|
| `site/data/catalog.json` | **Start here.** Everything the website shows, in one file. |
| `data/videos.json` | Approved videos with full pipeline fields (the source for the catalog). |
| `roster/roster.yaml` | People who appear in at least one approved video, with net-worth citations. |
| `data/channels.yaml` | Curated discovery channels and their trust tier. |
| `data/channels_resolved.json` | Those channels with IDs, uploads playlists and subscriber counts. |
| `data/shorts.json` | Approved shorts (≤ 3 min) with full pipeline fields. |
| `data/review_queue.json` | Videos that are plausible but not yet human-checked. They are **not** in the catalog. |
| `rising_suns.yaml`, `data/rising_suns_scores.json` | Manual Rising Sun overrides and the computed scores. |

## catalog.json

```jsonc
{
  "gen": "2026-12-07",                 // build date (UTC)
  "people": {
    "Q317521": {                        // Wikidata QID: the stable person key
      "n": "Elon Musk", "s": "elon-musk",   // name, URL slug (/p/<slug>/)
      "nw": 4.5e11, "nws": "Wikidata P2218", "nwu": "https://…", "nwd": "2026-…",  // net worth USD + source + url + date
      "liv": true, "leg": false,        // living; "legend" = historical titan (shown only on Legends)
      "ind": "Technology", "self": true, "by": 1971,   // industry, self-made (null = unknown), birth year
      "d": "tagline", "bio": "original short bio", "wp": "https://en.wikipedia.org/wiki/…",
      "rs": 0.42, "rsn": true,          // Rising Sun score 0–1, and whether they're currently a Rising Sun
      "cnt": 17                         // number of catalog videos
    }
  },
  "videos": [{
    "i": "dQw4w9WgXcQ",                 // YouTube video id → https://www.youtube.com/watch?v=<i>
    "t": "title", "c": "channel title", "ci": "UC…", "ct": "official|show|news|archive|unknown",
    "p": ["Q317521"],                   // billionaires who SPEAK in it (first = primary)
    "d": 5421,                          // duration, seconds
    "u": "2025-03-01",                  // upload date
    "v": 123456, "l": 4567,             // views, likes (refreshed at least every 30 days)
    "la": "en",                         // language (ISO 639-1; "hi" = Hindi)
    "ty": "podcast|interview|keynote|lecture|panel|shareholder|testimony|archival",
    "r": "why it's here (trust tier · duration · rule that admitted it)",
    "s": "one-line factual summary",
    "b": 0.61, "tr": 812.0,             // Best-first score, trending (views/day over the last 7 days)
    "g": 0, "e": 1,                     // hidden gem, evergreen flags
    "dup": [{"i": "…", "t": "…", "c": "…"}]   // reuploads of the same event (not shown in grids)
  }],
  "shorts": [{                         // vertical clips <= 3 min, separate feed (/shorts)
    "i": "id", "t": "title", "c": "channel", "p": ["Q..."], "d": 45, "u": "2026-11-02", "v": 120000,
    "r": "why it's here", "f": "id of the full-length catalog video it was cut from, or null", "b": 0.7
  }],
  "cats": [{"k": "ind-technology", "n": "Technology", "kind": "industry|type", "count": 12, "ids": ["…"]}],
  "playlists": [{"k": "ai", "n": "AI builders", "d": "description", "ids": ["…"]}],
  "stats": {"videos": 0, "people": 0, "hours": 0, "channels": 0, "new7": 0, "langs": 0}
}
```

## Rules the data follows

- **Who counts as a billionaire:** anyone recorded at ≥ US$1B net worth on a Wikipedia per-country
  net-worth list or in a Wikidata P2218 (net worth) statement. Forbes and Bloomberg are never scraped.
  The cited figure and date travel with each person.
- **What counts as a video:** the billionaire speaks (host or guest). Commentary, reactions,
  compilations, motivational edits, AI voices and deepfakes, crypto giveaway streams and clips
  under 4 minutes (except rare archival footage) are excluded. The original upload is kept and
  reuploads are listed under `dup`.
- **Verification without transcripts:** channel trust tier, the person named in the title,
  duration, and a weekly human/AI review of everything uncertain.
- **Freshness:** every stored view and like count is refreshed at least every 30 days. Videos
  that disappear from YouTube are dropped (logged in `data/removed.json`).

## Using it

- To play a video, embed `https://www.youtube-nocookie.com/embed/<i>`. YouTube's terms apply to the videos themselves.
- To join to other data, use Wikidata QIDs for people and YouTube IDs for videos and channels.
- For semantic search, `site/data/emb.bin` holds int8 vectors (384 dims, all-MiniLM-L6-v2,
  normalized ×127) in the same order as `site/data/emb_ids.json`.
- If you republish the data, link back and keep the net-worth citations next to the figures.
