"""CLI: python -m ytscore score snapshot.json [-o report.md] [--json]
        python -m ytscore console snapshot.json -o console.html
        python -m ytscore fetch @handle -o snapshot.json     (needs YOUTUBE_API_KEY)
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

from .ingest import from_youtube_api
from .console import render_console
from .review import assess
from .rules import POLICY, evaluate

ICON = {"critical": "CRITICAL", "high": "HIGH", "medium": "MEDIUM", "low": "LOW", "info": "NOTE"}


def render(snap, result) -> str:
    ch, sc = snap["channel"], result["scores"]
    n_short = sum(v["type"] == "short" for v in snap["videos"])
    out = [
        f"# Channel risk report: {ch.get('title')} ({ch.get('handle')})",
        "",
        f"Captured {snap.get('captured', '')} from public data. {ch.get('subscribers') or 0:,} "
        f"subscribers, {ch.get('views') or 0:,} views, {ch.get('video_count') or 0} uploads. "
        f"Sampled {len(snap['videos'])} uploads ({len(snap['videos']) - n_short} long-form, "
        f"{n_short} Shorts).",
        "",
        "| | Score (100 = clean) | Verdict |",
        "|---|---|---|",
        f"| **Overall** | **{sc['overall']['score'] if sc['overall']['score'] is not None else 'n/a'}** | **{sc['overall']['tier']}** |",
        f"| Monetization (YPP) review | {sc['monetization_review']['score'] if sc['monetization_review']['score'] is not None else 'n/a'} | {sc['monetization_review']['tier']} |",
        f"| Strike / removal | {sc['strike_or_removal']['score'] if sc['strike_or_removal']['score'] is not None else 'n/a'} | {sc['strike_or_removal']['tier']} |",
        "",
        "Scores are heuristics over public data, not YouTube's verdict. They cannot see strikes, "
        "claims, or subscriber sources in Studio unless you add a `studio` block to the snapshot.",
        "",
    ]
    m = assess(snap)
    out += ["## Machine assessment (channel-level structure)", "",
            f"Suggested label: **{m['label']}**, confidence **{m['confidence']:.2f}**. {m['routing']}", ""]
    out += [f"- {'n/a' if s['strength'] is None else format(s['strength'], '.2f')}: {s['text']}"
            for s in m["signals"]]
    out += [f"- In the channel's favour: {m['counter']['text']}", "", "## Findings"]
    for f in result["findings"]:
        hits = " and ".join({"ypp": "monetization", "strike": "strike/removal"}[a] for a in f.affects)
        out += ["", f"### {ICON[f.severity]}: {f.title}",
                f"*Policy: {POLICY[f.category]}." + (f" Counts against: {hits} (-{f.points:.0f}).*" if hits else " Not scored.*"),
                "", f.detail, "", f"**Fix:** {f.fix}"]
        if f.evidence:
            out += ["", "Evidence:"] + [f"- {e}" for e in f.evidence]
    if not result["findings"]:
        out.append("\nNo findings.")
    return "\n".join(out) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(prog="ytscore", description="Score a YouTube channel's policy risk.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score", help="score a snapshot JSON file")
    s.add_argument("snapshot")
    s.add_argument("-o", "--out")
    s.add_argument("--json", action="store_true")
    f = sub.add_parser("fetch", help="build a snapshot with the YouTube Data API")
    f.add_argument("channel", help="@handle or UC... channel id")
    f.add_argument("-o", "--out", required=True)
    f.add_argument("--limit", type=int, default=150)
    c = sub.add_parser("console", help="render the mock reviewer console as HTML")
    c.add_argument("snapshot")
    c.add_argument("-o", "--out", required=True)
    a = p.parse_args(argv)

    if a.cmd == "fetch":
        key = os.environ.get("YOUTUBE_API_KEY")
        if not key:
            sys.exit("Set YOUTUBE_API_KEY to a YouTube Data API v3 key.")
        snap = from_youtube_api(a.channel, key, a.limit, datetime.date.today().isoformat())
        with open(a.out, "w") as fh:
            json.dump(snap, fh, indent=1)
        print(f"Wrote {len(snap['videos'])} uploads to {a.out}")
        return

    with open(a.snapshot) as fh:
        snap = json.load(fh)
    if a.cmd == "console":
        with open(a.out, "w") as fh:
            fh.write(render_console(snap))
        m = assess(snap)
        print(f"Machine assessment: {m['label']} at {m['confidence']:.2f}. Console: {a.out}")
        return
    result = evaluate(snap)
    if a.json:
        text = json.dumps({"scores": result["scores"],
                           "findings": [{**vars(x), "points": x.points} for x in result["findings"]]},
                          indent=1)
    else:
        text = render(snap, result)
    if a.out:
        with open(a.out, "w") as fh:
            fh.write(text)
        print(f"Overall {result['scores']['overall']['score']} of 100 "
              f"({result['scores']['overall']['tier']}). Report: {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
