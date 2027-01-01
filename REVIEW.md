# Optional review session

> The site no longer depends on this. The rules decide on their own, and anything left in `data/review_queue.json` expires after
> 30 days. Run it when you want to rescue a few extra videos, write bios for new people, or check quality.

Once a week, open a Claude Code session on this repo and paste the prompt below. It clears
`data/review_queue.json`, writes bios for new people and rebuilds the site. Plan on 10–30 minutes.

---

## Prompt to paste

```
You are running the weekly BillionTube review. Read README.md (section "How it works") and
pipeline/rules.py first. Only videos from the last 30 days count. Then:

1. git pull. Run `python pipeline/review_tool.py export 60`, which writes scratch/review_batch_*.json.

2. Review every batch. Use subagents (one per batch, run them in parallel) with these instructions:
   "For each item, decide approve or reject. Approve ONLY if a listed candidate billionaire is
   very likely SPEAKING in this video (as host or guest): an interview, podcast, keynote,
   lecture, panel, shareholder Q&A, testimony or a real event. Judge from the title,
   channel, description, duration and tier only. Do NOT fetch transcripts or captions.
   Reject: commentary about them, news reports with only a soundbite, reactions, compilations,
   motivational edits, AI voices, deepfakes, crypto/giveaway streams, trailers, clips of a longer
   video already listed, and anything where the candidate is merely mentioned. For unknown
   channels, approve only with corroboration: the description names the event or show and says
   who speaks, or it is clearly a full reupload of a real event. When unsure, reject.
   Output a JSON list: {id, decision, people: [qids of billionaires who speak], note: <=12 words}.
   Save it to scratch/decisions_<batch>.json."
   Then run `python pipeline/review_tool.py apply scratch/decisions_*.json`.

3. Bios: run `python pipeline/build.py`, then list people in roster/roster.yaml who have no entry
   in data/bios.json. For each, write an ORIGINAL bio (do not copy Wikipedia sentences) of 70–120
   words: who they are, how the fortune was made, what they talk about on camera. Base it on facts
   from their Wikipedia and Wikidata pages (WebFetch is fine for those two sites only; never
   Forbes or Bloomberg). Add {tagline (<=8 words), industry (one of: Technology, Finance &
   Investments, Retail, Media & Entertainment, Energy, Manufacturing, Real Estate, Healthcare,
   Food & Beverage, Fashion & Retail, Telecom, Automotive, Logistics, Diversified, Sports,
   Gaming & Casinos, Metals & Mining, Construction & Engineering), self_made (true/false/null),
   bio} to data/bios.json, keyed by QID. Use subagents in batches of 25.

4. Summaries: for videos added this week that have no entry in data/summaries.json, write a
   one-sentence factual summary (<=30 words) from the title and description only: who speaks,
   where, and the stated topics. No opinions, no invented claims. Save to data/summaries.json.

5. Catalog audit (monthly is enough): group data/videos.json by person and have subagents list
   videos to remove where the speaker is a different person with the same name, the person is only
   discussed, it was uploaded after their death and isn't archival, or it is a performance, clip or
   campaign video. Remove them into data/rejected.json with reason "audit: ...".

6. Rising Suns: read data/rising_suns_scores.json and the Rising Suns page. Add obviously missing
   new billionaires to rising_suns.yaml `boost`, and anyone wrongly included to `exclude`.

7. Check channels: if a channel keeps producing rejected items, move it to a lower tier or
   remove it in data/channels.yaml. Add good new channels you noticed.

8. Rebuild: `python pipeline/build.py && python pipeline/embed.py`. Commit with message
   "Weekly review YYYY-MM-DD" and push. Report: approved/rejected counts, new people, and
   anything that needs a human decision.
```

---

## Notes

- `data/rejected.json` remembers rejected IDs so they never come back. To un-reject a video,
  delete its entry and add it via `review_queue.json`, or add it to `data/videos.json` directly.
- `roster/overrides.yaml` lets you add aliases, exclude a person, or mark someone as a Legend
  (historical titans: shown only on the Legends page).
- The free API quota (10,000 units/day) is enforced by `pipeline/yt.py`. A review session uses
  no quota unless you run `update.py`.
