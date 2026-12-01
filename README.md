# ytscore

Scores a YouTube channel's policy risk from public data and says what would get it flagged.

It gives two separate scores (100 = clean), because they fail differently:

- **Monetization (YPP) review**: inauthentic / mass-produced content, reused content, fake engagement.
- **Strike / removal**: misleading metadata, child-safety rules, copyright, self-reported strikes.

Each finding names the YouTube policy it maps to, the evidence, and the fix.

## Use

```bash
# Score a snapshot
python -m ytscore score data/chanceabbate-2026-12-01.json -o reports/chanceabbate-2026-12-01.md
python -m ytscore score snapshot.json --json

# Build a snapshot yourself (YouTube Data API v3 key, about 5 quota units)
YOUTUBE_API_KEY=... python -m ytscore fetch @handle -o snapshot.json

python -m unittest discover -s tests
```

No dependencies beyond Python 3.9+.

Agents with the TubeAlfred connector can build a snapshot without an API key: save the
`channel_get`, `channel_videos`, `channel_shorts`, and `videos_batch` responses and pass them
to `ytscore.ingest.from_tubealfred(...)`.

## What it can't see

Strikes, Content ID claims, and where subscribers came from only exist in YouTube Studio.
Add them to the snapshot to have them scored:

```json
"studio": {"community_strikes": 0, "copyright_strikes": 0,
           "content_id_claims": 0, "third_party_growth_service": false}
```

The scores are heuristics about how a channel looks to a reviewer. They are not YouTube's verdict.

## Status

- Rules and the TubeAlfred ingest are covered by tests and were run on a real channel.
- `fetch` (YouTube Data API) has not been run against the live API yet.
- Transcript-based checks only fire for uploads whose transcript is in the snapshot.
