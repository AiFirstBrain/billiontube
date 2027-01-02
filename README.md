# BillionTube

**What billionaires said in the last 30 days, in their own words**: podcasts, interviews, keynotes, talks and testimony.
No commentary, reactions or motivational edits. Nothing older than 30 days is found, stored or shown, and the site updates
itself several times a day.

Built in the spirit of [HackerTube](https://hackertube.org). It costs nothing to run: no paid APIs, no server and no domain.

- **Site:** https://billiontube.pages.dev (Cloudflare Pages)
- **Data for forks:** `/billiontube-data.zip` on the site, explained in [DATA.md](DATA.md)

## How it works

```
 Wikipedia lists + Wikidata net worth ──> data/candidates.json (weekly)
                                                  │
 ~240 channels: every upload since the last run ─┐▼
 ~12 searches per run, people who are due a look ─┴> match names ─> rules ─> data/videos.json, data/shorts.json
                                                                       │
                        refresh.py: new view counts, drop deleted ─────┤
                        videos and everything past 30 days             ▼
                        build.py + embed.py ──> site/ ──> Cloudflare Pages
```

1. **Who's a billionaire.** `pipeline/roster_candidates.py` takes everyone with a Wikidata net-worth statement of
   at least $1B (in USD, EUR, GBP, CHF or KWD), plus every person on Wikipedia's per-country net-worth lists who is listed
   at $1B or more. `pipeline/roster_categories.py` adds Wikipedia's per-country "billionaires" categories, with the figure
   taken from each article's infobox. Forbes and Bloomberg are never contacted. The public roster
   (`roster/roster.yaml`) is everyone in that pool who appears in a video from the last 30 days. Use
   `roster/overrides.yaml` to exclude a person, add aliases or block a namesake.
2. **The window.** `store.WINDOW_DAYS = 30` is the only place the limit is set. Discovery ignores older uploads, `refresh.py`
   deletes what has aged out, `build.py` filters again, and the page itself hides anything past 30 days even if an update is late.
   Old recordings uploaded again ("2014 interview") and videos of people who have died are left out too.
3. **Discovery.** `data/channels.yaml` lists curated channels as `official`, `show` or `news`. YouTube's free feed holds only a
   channel's 15 newest uploads, which on a busy news channel is a few hours, so when the feed doesn't reach back to the last run the
   API fills the gap. Searches go to people by how active they are: every 2 days, 6 days or 15 days (`search_interval`).
4. **Rules** (`pipeline/rules.py`). The title must show that the billionaire is the one *speaking*. On news channels it has to open
   with them, be an interview with them, or end by attributing a quote to them. A small channel found by search is accepted only if its own
   description says it hosted the conversation and the text identifies the right person, not a namesake.
   `tests/test_rules.py` holds real titles and the right answer for each. **Found a wrong video? Add its title there, then fix the rule.**
5. **Shorts** (`pipeline/shorts.py`). Clips of up to 3 minutes, only from curated official channels and known shows, at most 20 per channel.
6. **Search.** Instant keyword search in the browser. "Search by meaning" is optional and runs `all-MiniLM-L6-v2` locally through transformers.js.

## Run it locally

```bash
pip install -r requirements.txt
echo "YOUTUBE_API_KEY=your_key" > .env     # never commit this; .gitignore covers it
python tests/test_rules.py
python pipeline/update.py run              # or: rescan, to decide the whole 30 days again after changing a rule
python pipeline/refresh.py
python pipeline/build.py && python pipeline/embed.py
python pipeline/serve.py                   # http://localhost:8000
```

## Automation

`.github/workflows/daily.yml` asks four times an hour and runs when the last update is more than 2.5 hours old, because GitHub often starts
scheduled jobs hours late or skips them. Pushing a change to the pipeline also runs it. Pushes to a `staging` branch build a preview
at `staging.billiontube.pages.dev` without touching the live site. The list of billionaires is refreshed once a week, after publishing.

**Secret needed:** `YOUTUBE_API_KEY` under repo Settings → Secrets and variables → Actions.

## Free-tier limits

| Service | Free limit | Our use |
|---|---|---|
| YouTube Data API | 10,000 units/day, plus 100 searches/day | `yt.py` stops at 9,000 units and 80 searches. A full 30-day rescan costs about 700 units; a normal run far less |
| GitHub Actions | Unlimited minutes for public repos | about 8 runs a day, 2–4 minutes each |
| Cloudflare Pages | 500 builds/month | about 240 |
| transformers.js model | Public CDN | ~23 MB, only when someone asks to search by meaning |

## Policy notes

- Embeds use `youtube-nocookie.com`. There are no ads or sponsors on video or grid pages and nothing is paywalled (YouTube API
  policies III.F.3.a and III.G.1.d). The only places a sponsor could ever go are person pages and digests,
  which carry original text.
- Cards show the video's own YouTube thumbnail. Automatic mid-video frames often showed the interviewer instead of the guest.
- Transcripts and captions are never downloaded.
- Net worth is always shown with its source and date.

## Repo map

```
pipeline/   store.py (window) yt.py net.py match.py rules.py update.py refresh.py shorts.py build.py embed.py review_tool.py
tests/      test_rules.py
data/       channels.yaml, candidates.json, videos.json, shorts.json, review_queue.json, rejected.json, bios.json, state/
roster/     roster.yaml (generated), overrides.yaml (yours)
site/       static site (index.html, app.js, style.css, fonts/, data/, watch/, p/, digests/)
digests/    weekly Markdown digests
```
