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

# Mock reviewer console: channel overview, machine assessment, uploads side by side
python -m ytscore console data/chanceabbate-2026-12-01.json -o reports/chanceabbate-console.html

# Build a snapshot yourself (YouTube Data API v3 key, about 5 quota units)
YOUTUBE_API_KEY=... python -m ytscore fetch @handle -o snapshot.json

python -m unittest discover -s tests
```

No dependencies beyond Python 3.9+.

Agents with the TubeAlfred connector can build a snapshot without an API key: save the
`channel_get`, `channel_videos`, `channel_shorts`, and `videos_batch` responses and pass them
to `ytscore.ingest.from_tubealfred(...)`.

## Website

```bash
YOUTUBE_API_KEY=... python -m ytscore.web        # http://localhost:8000
docker build -t channel-review . && docker run -p 8000:8000 -e YOUTUBE_API_KEY=... channel-review
```

Paste a channel link (`youtube.com/@handle` or `/channel/UC...`) and get the reviewer console.
Set `APP_PASSWORD` to require a password, and `CACHE_HOURS` (default 12) to control how long a
channel's data is reused. A review costs about 4 YouTube API quota units of the free 10,000 a day.
The website has no transcripts, so the script-structure signal shows n/a there.

## Machine assessment

`ytscore/review.py` follows the model in Romayroh's video "I Reverse Engineered YouTube's
Channel Review Process": the review is about the whole channel and its structure, not one video.
It measures title-format concentration in the last 30 uploads, templated title families, script
structure across transcripts (length, sentence rhythm, shared phrasing, first-person voice),
runtime uniformity, reused titles, clones of the most-viewed upload, description depth, and
upload velocity, then combines them into a suggested label and a 0 to 1 confidence.

The console layout is his mock-up, which he says he rebuilt from a Google patent and labels a
theory. The weights and the 0.35 / 0.85 routing thresholds here are ours. Thumbnail format
variety is not computed; the console shows the thumbnails side by side for you to judge.

## What it can't see

Strikes, Content ID claims, and where subscribers came from only exist in YouTube Studio.
Add them to the snapshot to have them scored:

```json
"studio": {"community_strikes": 0, "copyright_strikes": 0,
           "content_id_claims": 0, "third_party_growth_service": false,
           "in_ypp": true, "linked_channels": 3, "linked_channel_actioned": false}
```

The scores are heuristics about how a channel looks to a reviewer. They are not YouTube's verdict.

## Status

- Rules and the TubeAlfred ingest are covered by tests and were run on a real channel.
- `fetch` and the website's YouTube Data API calls have not been run against the live API yet;
  the website was tested end to end with stubbed YouTube data.
- Transcript-based checks only fire for uploads whose transcript is in the snapshot.
