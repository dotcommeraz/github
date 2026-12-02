"""Channel-level "machine assessment", modelled on the reviewer console described in
Romayroh's video "I Reverse Engineered YouTube's Channel Review Process".

His claim, which matches YouTube's own description of the inauthentic-content policy: the
review is about the channel as a whole and about structure (do the uploads look like one
template), not about any single video or its production quality. This module measures that
structure. The signal weights and routing thresholds are ours and are illustrative; YouTube
publishes none of this.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter

from .rules import _is_aphorism, _norm_title, _words

EMOJI = re.compile(r"[\U0001F000-\U0001FAFF☀-➿]")
ROUTE_LOW, ROUTE_HIGH = 0.35, 0.85


def _clamp(x):
    return max(0.0, min(1.0, x))


def title_format(title: str) -> str:
    """Reduce a title to its layout: separators, length bucket, and decoration."""
    seps = "".join(re.findall(r"[|:?!]| [-–—] |\bvs\.?\b", title.lower())).replace(" ", "")
    n = len(_words(re.sub(r"#\w+", "", title)))
    size = "short" if n <= 4 else "mid" if n <= 9 else "long"
    return "/".join(filter(None, [
        seps or "plain", size, "num" if re.search(r"\d", title) else "",
        "emoji" if EMOJI.search(title) else "", "hashtag" if "#" in title else ""]))


def _recent(snap, kind, n=30):
    vs = [v for v in snap["videos"] if v["type"] == kind]
    if all(v.get("published") for v in vs):
        vs.sort(key=lambda v: v["published"], reverse=True)
    return vs[:n]  # undated lists are kept in listing order, which is newest first


def _sentences(text):
    text = re.sub(r"\[[^\]]*\]", " ", text)
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) >= 2]


def _ngrams(text, n=4):
    w = _words(re.sub(r"\[[^\]]*\]", " ", text))
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


def _cv(xs):
    return statistics.pstdev(xs) / statistics.mean(xs) if len(xs) > 1 and statistics.mean(xs) else None


def sig_title_format(snap):
    best = None
    for kind, name in (("video", "long-form uploads"), ("short", "Shorts")):
        recent = _recent(snap, kind)
        if len(recent) < 8:
            continue
        fmt, n = Counter(title_format(v["title"]) for v in recent).most_common(1)[0]
        share = n / len(recent)
        if not best or share > best[0]:
            best = (share, n, len(recent), name, fmt)
    if not best:
        return None
    share, n, total, name, fmt = best
    return {"key": "title_format", "weight": 0.30, "strength": _clamp((share - 0.4) / 0.5),
            "text": f"Titles follow one format in {n} of the last {total} {name} ({fmt})."}


def sig_template_family(snap):
    own = set(_words(snap["channel"].get("title", "") + " " + snap["channel"].get("handle", "")))
    fam = [v for v in snap["videos"] if _is_aphorism(v["title"], own)]
    share = len(fam) / max(len(snap["videos"]), 1)
    if len(fam) < 5:
        return None
    return {"key": "template_family", "weight": 0.25, "strength": _clamp(share / 0.3),
            "text": f"{len(fam)} of {len(snap['videos'])} sampled uploads ({share:.0%}) belong to "
                    "one family of generic motivational titles."}


def sig_scripts(snap):
    ts = [(v, v["transcript"]) for v in snap["videos"] if v.get("transcript")]
    if len(ts) < 3:
        return {"key": "scripts", "weight": 0.35, "strength": None,
                "text": f"Script structure not assessed: {len(ts)} transcript(s) in the snapshot, need 3."}
    lengths = [len(_words(t)) for _, t in ts]
    sent_len = [statistics.mean(len(s.split()) for s in _sentences(t) or [t]) for _, t in ts]
    grams = [_ngrams(t) for _, t in ts]
    sharing = sum(1 for i, g in enumerate(grams)
                  if any(g & h for j, h in enumerate(grams) if j != i))
    shared = Counter(p for i, g in enumerate(grams) for p in g
                     if any(p in h for j, h in enumerate(grams) if j != i))
    no_first = sum(1 for _, t in ts if not re.search(r"\b(i|i'm|my|we|our)\b", t, re.I))
    len_cv, rhythm_cv = _cv(lengths), _cv(sent_len)
    strength = _clamp(0.35 * _clamp((0.35 - len_cv) / 0.25) + 0.25 * _clamp((0.30 - rhythm_cv) / 0.2)
                      + 0.25 * (sharing / len(ts)) + 0.15 * (no_first / len(ts)))
    text = (f"Across {len(ts)} transcripts: scripts run {min(lengths)} to {max(lengths)} words "
            f"(variation {len_cv:.0%}), sentence rhythm varies {rhythm_cv:.0%}, "
            f"{sharing} share exact 4-word phrases with another script, and {no_first} have no "
            "first-person voice.")
    if shared:
        text += " Shared phrasing: " + "; ".join(f"'{p}'" for p, _ in shared.most_common(3)) + "."
    return {"key": "scripts", "weight": 0.35, "strength": strength, "text": text}


def sig_duration(snap):
    best = None
    for kind, name in (("video", "long-form uploads"), ("short", "Shorts")):
        d = [v["duration_s"] for v in _recent(snap, kind) if v.get("duration_s")]
        if len(d) < 6:
            continue
        cv = _cv(d)
        if best is None or cv < best[0]:
            best = (cv, len(d), name, statistics.median(d))
    if not best:
        return None
    cv, n, name, med = best
    return {"key": "duration", "weight": 0.15, "strength": _clamp((0.35 - cv) / 0.25),
            "text": f"Length varies {cv:.0%} across {n} {name} with known durations "
                    f"(median {med:.0f}s). Under 15% reads as one fixed runtime."}


def sig_duplicates(snap):
    c = Counter(_norm_title(v["title"]) for v in snap["videos"])
    n = sum(k for k in c.values() if k > 1)
    if not n:
        return None
    return {"key": "duplicates", "weight": 0.10, "strength": _clamp(n / len(snap["videos"]) / 0.15),
            "text": f"{n} uploads reuse another upload's title word for word."}


def sig_top_video_clones(snap):
    vids = [v for v in snap["videos"] if v.get("views") is not None]
    if len(vids) < 8:
        return None
    top = max(vids, key=lambda v: v["views"])
    a = set(_words(top["title"]))
    clones = [v for v in vids if v is not top and a
              and len(a & set(_words(v["title"]))) / len(a | set(_words(v["title"]))) >= 0.5]
    return {"key": "top_video", "weight": 0.15, "strength": _clamp(len(clones) / len(vids) / 0.25),
            "text": f"Most-viewed upload is '{top['title'].strip()}' ({top['views']:,} views). "
                    f"{len(clones)} other upload(s) reuse most of its title."}


def sig_description(snap):
    d = (snap["channel"].get("description") or "").strip()
    if d.endswith("..."):
        return {"key": "description", "weight": 0.05, "strength": None,
                "text": "Channel description not assessed: only a truncated copy is in the snapshot."}
    return {"key": "description", "weight": 0.05, "strength": 1.0 if len(d) < 200 else 0.0,
            "text": f"Channel description is {len(d)} characters."
                    + (" Too thin to tell a reviewer what makes the channel different." if len(d) < 200 else "")}


def sig_velocity(snap):
    dated = [v["published"] for v in snap["videos"] if v.get("published")]
    cap = snap.get("captured")
    if not dated or not cap:
        return None
    from datetime import date
    c = date.fromisoformat(cap)
    n = sum(1 for p in dated if 0 <= (c - date.fromisoformat(p)).days <= 30)
    return {"key": "velocity", "weight": 0.10, "strength": _clamp((n - 30) / 60), "uploads_30d": n,
            "text": f"{n} dated uploads in the last 30 days (Shorts in this snapshot may be undated)."}


def sig_linked_channel(snap):
    if not (snap.get("studio") or {}).get("linked_channel_actioned"):
        return None
    return {"key": "linked", "weight": 0.40, "strength": 1.0,
            "text": "Another channel on this account was actioned for the same policy."}


SIGNALS = [sig_title_format, sig_template_family, sig_scripts, sig_duration, sig_duplicates,
           sig_top_video_clones, sig_description, sig_velocity, sig_linked_channel]


def counter_evidence(snap):
    """What a human would see in the channel's favour: uploads tied to a specific event or person."""
    own = set(_words(snap["channel"].get("title", "")))
    specific = [v for v in snap["videos"]
                if re.search(r"\d|\bvs\.?\b", v["title"], re.I) or own & set(_words(v["title"]))]
    return {"specific_uploads": len(specific), "total": len(snap["videos"]),
            "text": f"{len(specific)} of {len(snap['videos'])} sampled uploads name a specific event, "
                    "date, product, or the channel's own person, which is what original content looks like."}


def assess(snap: dict) -> dict:
    signals = [s for s in (f(snap) for f in SIGNALS) if s]
    miss = 1.0
    for s in signals:
        if s["strength"]:
            miss *= 1 - s["weight"] * s["strength"]
    conf = round(1 - miss, 2)
    if len(snap["videos"]) < 5:
        return {"label": "Not enough uploads to assess", "confidence": 0.0,
                "routing": "Fewer than 5 public uploads. A channel-level pattern cannot be measured yet.",
                "signals": signals, "counter": counter_evidence(snap)}
    if conf < ROUTE_LOW:
        routing = "Below the flag threshold. Unlikely to be queued for review on these signals."
    elif conf < ROUTE_HIGH:
        routing = "The model is not confident enough to decide alone. Sent to a human reviewer."
    else:
        routing = "High confidence. A human reviewer would almost certainly agree."
    return {"label": "Inauthentic or repetitive content" if conf >= ROUTE_LOW else "No label",
            "confidence": conf, "routing": routing,
            "signals": sorted(signals, key=lambda s: -(s["weight"] * (s["strength"] or 0))),
            "counter": counter_evidence(snap)}
