# BillionTube

**Videos where verified billionaires speak in their own words**: podcasts, interviews, keynotes, lectures,
panels, shareholder Q&As and testimony. It contains no commentary, reactions or motivational edits, and it updates itself every day.

Built in the spirit of [HackerTube](https://hackertube.org). It costs nothing to run: no paid APIs, no server and no domain.

- **Site:** `https://billiontube.pages.dev` (Cloudflare Pages)
- **Data for forks:** `/billiontube-data.zip` on the site, explained in [DATA.md](DATA.md)
- **Weekly human/AI review:** [REVIEW.md](REVIEW.md)

---

## How it works

```
 Wikipedia lists + categories ─┐                       ┌─ data/videos.json (approved)
 Wikidata P2218 (net worth) ───┴─> data/candidates.json │
                                        │               ├─ data/review_queue.json (uncertain → weekly review)
 curated channels (RSS + uploads) ─┐    ▼               │
 ≤80 searches/day (Rising Suns 1st)┴─> match names ─> rules ─┴─ data/rejected.json (never re-checked)
                                                          │
                     refresh stats (all videos, daily) ───┤
                                                          ▼
                     build.py: dedupe, rank, Rising Suns, pages, digest ──> site/ ──> Cloudflare Pages
                     embed.py: MiniLM vectors for in-browser semantic search
```

1. **Who's a billionaire.** `pipeline/roster_candidates.py` takes everyone with a Wikidata net-worth statement of
   at least $1B (in USD, EUR, GBP, CHF or KWD), plus every person on Wikipedia's per-country net-worth lists who is listed
   at $1B or more. `pipeline/roster_categories.py` adds Wikipedia's per-country "billionaires" categories, with the figure
   taken from each article's infobox. Forbes and Bloomberg are never contacted. The public roster
   (`roster/roster.yaml`) is everyone in that pool who appears in at least one approved video. Use
   `roster/overrides.yaml` to exclude a person, add aliases or mark a historical titan as a Legend.
2. **Discovery.** `data/channels.yaml` lists the curated channels in four trust tiers:
   `official` (the person's or company's own channel), `show` (known podcasts, conferences and universities),
   `news` and `archive`. Billionaires' own channels listed on Wikidata (P2397) are added automatically as `official`.
   Each day the job reads every channel's free RSS feed and runs up to 80 `search.list` calls, rotating through
   people with the most famous business names and Rising Suns first. With the quota left over (about 5,000 units), it also walks
   deeper into channel archives, picking up where the previous day stopped, so every curated channel's full history gets
   covered over a few weeks. Outside channels earn trust: once one has 3 reviewed approvals, it is promoted to the "show" tier
   (`data/state/promoted.json`), so its new uploads are checked automatically.
3. **Triage without transcripts** (`pipeline/rules.py`). A video is **auto-approved** only when it comes from a trusted
   channel, exactly one roster person is named *as the speaker* in the title, and it runs at least 10 minutes. The title's
   structure separates speakers from people who are only mentioned: in "Guest: topics | Show" or "CEO on Elon Musk",
   Elon Musk is a topic. Commentary, reactions, compilations, edits, clips, crypto streams and anything under 4 minutes are rejected.
   Everything uncertain, including every unknown channel, goes to `data/review_queue.json`, which is cleared weekly.
4. **Freshness and removal** (`pipeline/refresh.py`). Every stored video's statistics are re-fetched daily, which is far
   inside the 30-day limit in YouTube API policy III.E.4. Videos that disappear are dropped and logged in `data/removed.json`.
5. **Build** (`pipeline/build.py`). This step dedupes reuploads, keeping the original from the best tier or else the earliest upload. It then
   ranks videos, scores Rising Suns, writes the catalog and person pages, writes the weekly digest every Monday to
   `digests/YYYY-MM-DD.md` (ready to paste into a newsletter) and builds the data zip.
6. **Shorts** (`pipeline/shorts.py`). Clips of up to 3 minutes go to a separate vertical feed under stricter rules: curated
   official channels and known shows only, the speaker named at the start of the title (or the channel's billionaire host, or a
   clip of a catalog video), and at most 30 per channel. `python pipeline/shorts.py backfill` re-examines short videos that were set aside.
7. **Semantic search** (`pipeline/embed.py`). Videos are embedded with the open-source `all-MiniLM-L6-v2` model. The
   browser embeds the query with the same model through transformers.js and ranks results locally.

The ranking formula is explained on the site's About page and in `build.py` (`best_first`, `rising_suns`).

## Run it locally

```bash
pip install -r requirements.txt
echo "YOUTUBE_API_KEY=your_key" > .env           # never commit this; .gitignore covers it

python pipeline/roster_candidates.py              # ~40 min the first time (Wikipedia rate limits); cached after
python pipeline/roster_categories.py
python pipeline/resolve_channels.py               # handles -> channel IDs (1 unit each)
python pipeline/update.py backfill                # deep scan (~2,000 units)
python pipeline/update.py search 80               # 80 searches (separate 100/day bucket)
python pipeline/refresh.py
python pipeline/build.py && python pipeline/embed.py
python pipeline/serve.py                          # http://localhost:8000
```

## Daily automation

`.github/workflows/daily.yml` runs at 08:10 UTC (13:40 IST), right after the YouTube search quota resets. It runs `update.py daily`, then `refresh.py`, `build.py` and `embed.py`,
and commits the results. Cloudflare Pages is connected to the repo and redeploys on every commit. On Sundays it also
refreshes the billionaire pool from Wikipedia and Wikidata. You can start it by hand from the Actions tab.

**Secret needed:** `YOUTUBE_API_KEY` under repo Settings → Secrets and variables → Actions.

## Free-tier limits (and how we stay inside them)

| Service | Free limit | Our use |
|---|---|---|
| YouTube Data API | 10,000 units/day, plus a separate bucket of 100 `search.list` calls/day | `yt.py` stops at 9,000 units and 80 searches. A daily run uses ~100–300 units (1 unit per 50 videos for stats, 1 per channel when RSS fails) plus 80 searches |
| GitHub Actions | Unlimited minutes for public repos | ~5–10 min/day |
| GitHub repo | Soft limit of ~1 GB; files under 100 MB | `rejected.json` grows ~1 MB/month; the embeddings cache is ~400 bytes per video |
| Cloudflare Pages | 500 builds/month, 20,000 files, 25 MB per file | 1 deploy/day; files = person pages + digests |
| Cloudflare Web Analytics | Free, no cookies | Turn it on in the Pages project → Metrics |
| Wikipedia / Wikidata | Polite use with a User-Agent | Weekly refresh, with retries on HTTP 429 |
| transformers.js model | Loaded from jsDelivr and the Hugging Face CDN | ~23 MB, downloaded once per browser and only when someone searches |

## Policy notes

- Embeds use `youtube-nocookie.com`. There are no ads or sponsors on video or grid pages and nothing is paywalled (YouTube API
  policies III.F.3.a and III.G.1.d). The only places a sponsor could ever go are person pages and digests,
  which carry original text.
- Cards show YouTube's auto-generated mid-video frame (`hq2.jpg`), not the creator's thumbnail.
- Transcripts and captions are never downloaded.
- Net worth is always shown with its source and date.

## Repo map

```
pipeline/   python: net.py yt.py store.py match.py rules.py update.py refresh.py build.py embed.py review_tool.py
data/       channels.yaml, candidates.json, videos.json, review_queue.json, rejected.json, bios.json, summaries.json, state/
roster/     roster.yaml (generated), overrides.yaml (yours)
site/       static site (index.html, app.js, style.css, data/, p/, digests/)
digests/    weekly Markdown digests for the newsletter
```
