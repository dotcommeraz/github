"""Policy-risk rules for a YouTube channel snapshot.

Every rule maps to a published YouTube policy and returns Findings. A Finding
carries points against one or both of two separate outcomes:

  ypp    - failing a YouTube Partner Program review / losing monetization
  strike - Community Guidelines or copyright action (removal, strike, termination)

These are heuristics over public data. They estimate how a channel *looks* to a
reviewer; they are not YouTube's verdict and cannot see Studio-only state.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter
from dataclasses import dataclass, field

SEVERITY_POINTS = {"critical": 40, "high": 22, "medium": 10, "low": 4, "info": 0}

POLICY = {
    "inauthentic": "YouTube channel monetization policies: inauthentic content (mass-produced / repetitive)",
    "reused": "YouTube channel monetization policies: reused content",
    "fake_engagement": "YouTube fake engagement policy",
    "spam": "YouTube spam, deceptive practices & scams policies (misleading metadata, tag stuffing)",
    "minors": "YouTube child safety policy and rules for content featuring minors",
    "ai": "YouTube altered or synthetic content disclosure",
    "copyright": "YouTube copyright rules (Content ID claims, takedowns, strikes)",
    "kids": "YouTube 'made for kids' audience setting (COPPA)",
    "studio": "Self-reported YouTube Studio state",
}


@dataclass
class Finding:
    rule: str
    category: str
    severity: str
    title: str
    detail: str
    fix: str
    affects: tuple = ("ypp",)
    confidence: float = 1.0
    evidence: list = field(default_factory=list)

    @property
    def points(self) -> float:
        return SEVERITY_POINTS[self.severity] * self.confidence


# --------------------------------------------------------------------------- helpers

APHORISM_WORDS = {
    "discipline", "disciplined", "motivation", "mindset", "standards", "purpose", "excuses",
    "pressure", "preparation", "growth", "grow", "character", "sacrifice", "brotherhood",
    "champion", "champions", "limit", "glory", "habits", "hungry", "shortcuts", "confidence",
    "responsibility", "entitlement", "approval", "fatigue", "strength", "master", "earned",
    "fail", "fire", "grind", "hustle", "success", "wealth", "stoic", "focus", "fear",
}
REUSE_MARKERS = [
    r"no copyright (infringement )?intended", r"all rights? (belong|go) to", r"i do not own",
    r"credits? to (the )?(original )?owners?", r"\bfair use\b", r"\bcompilation\b",
    r"\breupload", r"clips? (from|via|courtesy)", r"\bcredit\s*:",
]
MUSIC_LICENSE_MARKERS = [r"license code", r"uppbeat", r"inaudio", r"epidemic sound", r"artlist", r"suno"]
AI_MARKERS = [r"ai[- ]generated", r"created (with|using) ai", r"made with ai", r"\bsuno\b", r"\bsora\b",
              r"\bveo\b", r"midjourney", r"elevenlabs", r"ai voice"]
THIRD_PARTY_EVENT = [r"\bvs\.?\b", r"\btournament\b", r"\bchampionship\b", r"\bfull game\b", r"\bplayoff"]
THIRD_PARTY_FOOTAGE = [r"official footage", r"manufacturer('s)? (footage|demonstration)", r"trailer excerpts?",
                       r"demonstration footage", r"credited .{0,30}footage", r"additional demonstration"]
KID_DIRECTED = [r"\bkids?\b", r"\btoddler", r"\btoy (review|unboxing)", r"family[- ]friendly", r"\bfor children\b"]
AI_PERSON = [r"ai[- ]generated (visuals|voice|imagery)", r"presentation is ai[- ]generated", r"ai[- ]created",
             r"host performance .{0,40}ai", r"digitally created (through|using) ai"]
CLICKBAIT = [r"you won'?t believe", r"gone wrong", r"\(not clickbait\)", r"shocking", r"must see"]


def _norm_title(t: str) -> str:
    t = re.sub(r"#\w+", " ", t.lower())
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _words(t: str) -> list:
    return re.findall(r"[a-z']+", t.lower())


def _is_aphorism(title: str, own_tokens: set) -> bool:
    """Short, generic motivational line with nothing tying it to this channel."""
    if re.search(r"[\d|#@?]", title):
        return False
    w = _words(title)
    if not 2 <= len(w) <= 8 or own_tokens & set(w):
        return False
    return bool(APHORISM_WORDS & set(w))


def _has(patterns, text) -> bool:
    return any(re.search(p, text, re.I) for p in patterns)


def _median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def _ids(vs, n=6):
    return [f"{v['title'].strip()} ({v['id']})" for v in vs[:n]]


# --------------------------------------------------------------------------- rules

def rule_templated_uploads(snap):
    ch, vids = snap["channel"], snap["videos"]
    own = set(_words(ch.get("title", "") + " " + ch.get("handle", "")))
    fam = [v for v in vids if _is_aphorism(v["title"], own)]
    share = len(fam) / max(len(vids), 1)
    if len(fam) < 5 or share < 0.10:
        return []
    narrated = [v for v in fam if v.get("transcript")]
    generic = [v for v in narrated
               if not re.search(r"\b(i|i'm|my|we|our)\b", v["transcript"], re.I)]
    sev = "high" if share >= 0.25 else "medium"
    detail = (f"{len(fam)} of {len(vids)} sampled uploads ({share:.0%}) are short generic "
              "motivational lines with nothing in the title tying them to this channel. "
              "A family of look-alike uploads on one template is the pattern YouTube's "
              "inauthentic-content policy describes ('content that looks like it's made with a "
              "template with little to no variation across videos').")
    if narrated:
        detail += (f" {len(generic)} of {len(narrated)} with transcripts are third-person "
                   "narration with no first-person voice, which reads as stock scripted voiceover.")
    return [Finding(
        "templated_uploads", "inauthentic", sev, "Templated motivational uploads",
        detail,
        "Make each one visibly yours: the channel's own person on camera or speaking, a specific "
        "moment/game/lesson named in the title, and varied structure. Unlist or delete the weakest "
        "look-alikes before any YPP review. If the voice is synthetic, say so.",
        affects=("ypp",), confidence=0.8, evidence=_ids(fam, 10))]


def rule_duplicate_titles(snap):
    groups = Counter(_norm_title(v["title"]) for v in snap["videos"])
    dups = {t: n for t, n in groups.items() if n > 1 and t}
    if not dups:
        return []
    ev = []
    for t in dups:
        ev += _ids([v for v in snap["videos"] if _norm_title(v["title"]) == t], 4)
    return [Finding(
        "duplicate_titles", "inauthentic", "low", "Identical titles on different uploads",
        f"{len(dups)} title(s) are reused word for word across {sum(dups.values())} uploads. "
        "Reviewers and the duplicate-content classifiers read repeated titles as repetitive content.",
        "Give every upload a distinct, specific title (opponent, date, drill, or the one thing that happens).",
        affects=("ypp",), confidence=0.9, evidence=ev)]


def rule_reuse_markers(snap):
    hits = [v for v in snap["videos"]
            if _has(REUSE_MARKERS, v["title"] + " " + (v.get("description") or ""))]
    if not hits:
        return []
    share = len(hits) / len(snap["videos"])
    return [Finding(
        "reuse_markers", "reused", "high" if share > 0.2 else "medium",
        "Language that signals third-party footage",
        f"{len(hits)} upload(s) use phrases like 'no copyright intended', 'credit to owner', or "
        "'compilation'. Those phrases give no legal protection and tell a reviewer the footage isn't yours.",
        "Only monetize footage you shot or licensed. Where you use others' clips, add clear commentary, "
        "editing, or education so the value is yours.",
        affects=("ypp", "strike"), confidence=0.7, evidence=_ids(hits))]


def rule_audience_mismatch(snap):
    ch = snap["channel"]
    subs = ch.get("subscribers") or 0
    if subs < 1000:
        return []
    longs = sorted((v for v in snap["videos"] if v["type"] == "video" and v.get("published")),
                   key=lambda v: v["published"], reverse=True)[:15]
    med = _median([v.get("views") for v in longs])
    out = []
    if med is not None and longs:
        ratio = med / subs
        if ratio < 0.02:
            sev = "high" if ratio < 0.005 else "medium"
            out.append(Finding(
                "views_vs_subs", "fake_engagement", sev,
                "Subscriber count far ahead of real viewership",
                f"Median views on the last {len(longs)} long-form uploads is {med:,.0f} against "
                f"{subs:,} subscribers ({ratio:.2%}). Healthy channels usually see several percent. "
                "A gap this size is what purchased or incentivized subscribers look like from outside, "
                "and it is the first thing a YPP reviewer checks. Subscribers bought from third-party "
                "services violate the fake engagement policy; subscribers gained through YouTube's own "
                "Promote / Google Ads campaigns are allowed but still depress every performance signal.",
                "Confirm where the subscribers came from (Studio > Analytics > Audience > subscription "
                "source). If any came from a third-party growth service, stop it now. If they came from "
                "Google Ads, stop optimizing campaigns for subscribers and retarget toward watch time.",
                affects=("ypp", "strike"), confidence=0.75,
                evidence=[f"median recent long-form views: {med:,.0f}", f"subscribers: {subs:,}"]))
    views = ch.get("views")
    if views and views / subs < 30:
        out.append(Finding(
            "lifetime_views_per_sub", "fake_engagement", "medium",
            "Very few lifetime views per subscriber",
            f"{views:,} lifetime views across {subs:,} subscribers is {views / subs:.0f} views per "
            "subscriber. Organically grown channels typically sit in the hundreds, because people "
            "watch many videos before and after subscribing.",
            "Same root cause as above. Do not add more subscribers until viewership catches up.",
            affects=("ypp",), confidence=0.6))
    rated = [v for v in snap["videos"] if v.get("likes") is not None and (v.get("views") or 0) >= 50]
    base = _median([v["likes"] / v["views"] for v in rated])
    spikes = [v for v in rated if v["views"] >= 5000 and v["likes"] / v["views"] > 0.08
              and base is not None and v["likes"] / v["views"] > 3 * max(base, 0.005)]
    if spikes:
        out.append(Finding(
            "like_rate_outlier", "fake_engagement", "low", "Like rate spike on a promoted-looking upload",
            f"{len(spikes)} upload(s) have a like rate over 8% and more than 3x the channel's "
            f"typical {base:.1%}. Paid promotion and engagement pods both produce this shape.",
            "Fine if it came from a YouTube Promote / Google Ads campaign. Never buy likes or use pods.",
            affects=("ypp",), confidence=0.4,
            evidence=[f"{v['title'].strip()} ({v['id']}): {v['likes']:,} likes / {v['views']:,} views"
                      for v in spikes]))
    return out


def rule_metadata(snap):
    out, vids = [], snap["videos"]
    stuffed = []
    for v in vids:
        d = v.get("description") or ""
        tag_block = re.search(r"\*{0,2}tags?\*{0,2}\s*:?\s*\n?([^\n]*,[^\n]*)", d, re.I)
        many_hash = len(re.findall(r"#\w+", d)) > 15
        if (tag_block and tag_block.group(1).count(",") >= 5) or many_hash:
            stuffed.append(v)
    if stuffed:
        out.append(Finding(
            "tag_stuffing", "spam", "medium", "Tag lists pasted into descriptions",
            f"{len(stuffed)} sampled description(s) contain a pasted keyword list or more than 15 "
            "hashtags. YouTube's spam policy names 'placing excessive tags in the video description "
            "(tag stuffing)' as misleading metadata.",
            "Delete the 'Tags' block from descriptions; put keywords in the Tags field. Keep 3 to 5 "
            "relevant hashtags.",
            affects=("strike",), confidence=0.8, evidence=_ids(stuffed)))
    raw = [v for v in vids if v["title"].strip() and v["title"].upper() == v["title"]
           and len(_words(v["title"])) >= 4 and not re.search(r"[|:!?🏆🔥]", v["title"])]
    if raw:
        out.append(Finding(
            "raw_titles", "spam", "info", "Working titles left on published uploads",
            f"{len(raw)} upload(s) have all-caps file-name style titles. Not a policy issue, but it "
            "lowers perceived quality in a manual review.",
            "Retitle them.", affects=(), evidence=_ids(raw)))
    bait = [v for v in vids if _has(CLICKBAIT, v["title"])]
    if bait:
        out.append(Finding(
            "clickbait", "spam", "low", "Clickbait phrasing in titles",
            f"{len(bait)} title(s) use phrases YouTube's misleading-metadata enforcement targets.",
            "Make sure the video delivers exactly what the title promises.",
            affects=("strike",), confidence=0.5, evidence=_ids(bait)))
    return out


def rule_minors(snap):
    ch, year = snap["channel"], int(snap.get("captured", "2026")[:4])
    text = " ".join([ch.get("title", ""), ch.get("description", ""), ch.get("tags", "")]
                    + [v["title"] for v in snap["videos"]])
    signals = []
    m = re.search(r"class of\s*(20\d\d)", text, re.I)
    if m and int(m.group(1)) > year:
        signals.append(f"'Class of {m.group(1)}' (about {18 - (int(m.group(1)) - year)} years old)")
    ages = [int(a) for a in re.findall(r"\b(\d{1,2})U\b", text) if int(a) < 18]
    if ages:
        signals.append(f"age-group label {min(ages)}U")
    yo = re.search(r"\b(\d{1,2}|four|five|six|seven)[ -]?(yr|year)s?[ -]old", text, re.I)
    if yo:
        signals.append(f"'{yo.group(0)}' in channel text")
    if re.search(r"\b(youth|freshman|middle school|kids?|toddler)\b", text, re.I):
        signals.append("child / youth wording")
    if ch.get("features_minor"):
        signals.append("declared in snapshot")
    if not signals:
        return []
    sample = [v for v in snap["videos"] if v.get("comments") is not None]
    no_comments = sample and sum(v["comments"] for v in sample) <= len(sample) * 0.5
    detail = ("The channel is built around a minor (" + "; ".join(signals) + "). That is allowed, "
              "but it puts the channel under stricter rules: comments are often switched off "
              "automatically, live streaming needs an adult visibly present for under-16s, and "
              "other families' children appear in game footage and can file privacy removals.")
    if no_comments:
        detail += (f" {len(sample)} sampled uploads show almost no comments, consistent with "
                   "comments being restricted already.")
    return [Finding(
        "features_minor", "minors", "medium", "Channel features a minor", detail,
        "Keep the account owned and managed by an adult and say so in the About section. Keep "
        "home address, class schedule, and jersey-plus-school combos for other kids out of "
        "titles and descriptions. Honor any takedown request from another parent immediately. "
        "No solo live streams.",
        affects=("strike",), confidence=0.6, evidence=signals)]


def rule_kids_audience(snap):
    ch = snap["channel"]
    text = " ".join([ch.get("description", ""), ch.get("tags", "")]
                    + [v["title"] + " " + (v.get("description") or "") for v in snap["videos"]])
    hits = sorted({m.group(0).lower() for p in KID_DIRECTED for m in re.finditer(p, text, re.I)})
    if len(hits) < 3:
        return []
    commented = [v for v in snap["videos"] if (v.get("comments") or 0) > 0]
    mfk = (snap.get("studio") or {}).get("made_for_kids")
    if mfk is True:
        return []
    detail = ("The channel's own tags and descriptions aim it at children (" + ", ".join(hits[:6]) + "). "
              "Child-directed videos must be set as 'made for kids', which turns off comments, "
              "personalized ads, and notifications. ")
    if commented:
        detail += (f"{len(commented)} sampled upload(s) have public comments, which a made-for-kids "
                   "video cannot have, so at least some are set as not made for kids. ")
    detail += ("YouTube can override the setting, and a wrong setting on child-directed content is "
               "the exact issue behind the FTC's COPPA actions against channel owners.")
    return [Finding(
        "kids_audience_setting", "kids", "high" if commented else "medium",
        "Child-directed content, audience setting in question", detail,
        "Decide per video: content made for children (toys, kid characters, kid-addressed narration) "
        "is 'made for kids'; content addressed to parents can be general audience. Set it explicitly "
        "on every upload and record it in the snapshot's studio block as made_for_kids.",
        affects=("strike", "ypp"), confidence=0.6 if commented else 0.4,
        evidence=_ids(commented) or hits[:6])]


def rule_ai_likeness_of_minor(snap):
    if not rule_minors(snap):
        return []
    hits = [v for v in snap["videos"] if _has(AI_PERSON, v.get("description") or "")]
    if not hits:
        return []
    return [Finding(
        "ai_likeness_minor", "ai", "medium", "AI-generated likeness or voice of a real child",
        f"{len(hits)} sampled description(s) say a real child's on-screen presence or voice is "
        "AI-generated. Realistic synthetic footage of a real person needs YouTube's 'altered content' "
        "label set in Studio, not only a line in the description, and synthetic content involving a "
        "minor is reviewed more strictly.",
        "Turn on the altered-content setting for every upload with an AI version of the child, keep "
        "the description disclosure, and keep the AI scenes clearly fictional and safe.",
        affects=("strike", "ypp"), confidence=0.6, evidence=_ids(hits))]


def rule_third_party_footage(snap):
    with_desc = [v for v in snap["videos"] if v.get("description")]
    hits = [v for v in with_desc if _has(THIRD_PARTY_FOOTAGE, v["description"])]
    if not hits:
        return []
    share = len(hits) / len(with_desc)
    untested = [v for v in hits if re.search(r"not (personally )?(own|test)|not a claim", v["description"], re.I)]
    detail = (f"{len(hits)} of {len(with_desc)} sampled descriptions credit footage from studios, "
              "manufacturers, or other people's product videos. Crediting does not grant permission. "
              "YouTube's reused-content policy allows it only when your commentary clearly transforms it, "
              "and each rights holder can still claim or remove the upload.")
    if untested:
        detail += (f" {len(untested)} also say the product was not tested first-hand, so the "
                   "upload's value rests entirely on the narration over someone else's footage.")
    return [Finding(
        "third_party_footage", "reused", "high" if share >= 0.4 else "medium",
        "Uploads built on third-party footage", detail,
        "Shoot your own product footage wherever you can. Where you use trailers or manufacturer "
        "clips, keep them short, keep commentary over them the whole time, and get written permission "
        "for any individual's video (for example an Amazon reviewer's).",
        affects=("ypp", "strike"), confidence=0.7, evidence=_ids(hits))]


def rule_third_party_events(snap):
    games = [v for v in snap["videos"]
             if v["type"] == "video" and (v.get("duration_s") or 0) >= 600
             and _has(THIRD_PARTY_EVENT, v["title"])]
    if len(games) < 3:
        return []
    return [Finding(
        "event_footage", "copyright", "low", "Full-game footage of organized events",
        f"{len(games)} long uploads are full games or tournaments. Footage you shot is your "
        "copyright, but leagues, school associations, and tournament operators sometimes hold "
        "exclusive broadcast rights and can file removals, and stadium PA music gets Content ID claims.",
        "Check each tournament's and the state association's media policy, especially for varsity "
        "and postseason games. Mute or replace stadium music.",
        affects=("strike",), confidence=0.5, evidence=_ids(games))]


def rule_ai_disclosure(snap):
    with_desc = [v for v in snap["videos"] if v.get("description")]
    ai = [v for v in with_desc if _has(AI_MARKERS, v["description"])]
    if not ai:
        return []
    return [Finding(
        "ai_disclosed", "ai", "info", "AI use is mentioned in descriptions",
        f"{len(ai)} sampled upload(s) say AI was used (music, thumbnail, or graphics). AI music "
        "and thumbnails over real footage do not require YouTube's altered-content label; realistic "
        "synthetic people, voices, or events do.",
        "Keep disclosing. If any upload uses a cloned or synthetic voice presented as a real person, "
        "turn on the 'altered content' setting for it in Studio.",
        affects=(), evidence=_ids(ai))]


def rule_music_licensing(snap):
    with_desc = [v for v in snap["videos"] if v.get("description")]
    if len(with_desc) < 5:
        return []
    licensed = [v for v in with_desc if _has(MUSIC_LICENSE_MARKERS, v["description"])]
    if len(licensed) / len(with_desc) >= 0.4:
        return [Finding(
            "music_licensed", "copyright", "info", "Music licensing is documented",
            f"{len(licensed)} of {len(with_desc)} sampled descriptions cite a music license or "
            "source. That is the right habit and it makes claim disputes easy.",
            "Keep the license codes on file outside YouTube as well.", affects=(),
            evidence=_ids(licensed, 3))]
    return []


def rule_studio(snap):
    s = snap.get("studio") or {}
    out = []
    if s.get("community_strikes"):
        n = s["community_strikes"]
        out.append(Finding(
            "active_strikes", "studio", "critical" if n >= 2 else "high",
            f"{n} active Community Guidelines strike(s)",
            "Three active strikes in 90 days terminates the channel.",
            "Complete policy training if offered, and appeal only strikes you can clearly rebut.",
            affects=("strike", "ypp")))
    if s.get("copyright_strikes"):
        n = s["copyright_strikes"]
        out.append(Finding(
            "copyright_strikes", "studio", "critical" if n >= 2 else "high",
            f"{n} active copyright strike(s)", "Three active copyright strikes terminates the channel.",
            "Remove or dispute the claimed uploads; strikes expire after 90 days with Copyright School.",
            affects=("strike", "ypp")))
    if (s.get("content_id_claims") or 0) >= 5:
        out.append(Finding(
            "content_id_claims", "studio", "medium", f"{s['content_id_claims']} Content ID claims",
            "Many claims signal reused audio or footage to a YPP reviewer.",
            "Replace claimed audio with licensed tracks using Studio's erase/replace song tool.",
            affects=("ypp",)))
    if s.get("third_party_growth_service"):
        out.append(Finding(
            "bought_engagement", "studio", "critical", "Third-party growth service used",
            "Buying subscribers, views, or likes from a third party violates the fake engagement "
            "policy and can end in termination.",
            "Cancel the service. Expect YouTube to remove those subscribers over time.",
            affects=("strike", "ypp")))
    return out


RULES = [rule_studio, rule_audience_mismatch, rule_templated_uploads, rule_duplicate_titles,
         rule_reuse_markers, rule_third_party_footage, rule_kids_audience,
         rule_ai_likeness_of_minor, rule_metadata, rule_minors, rule_third_party_events,
         rule_music_licensing, rule_ai_disclosure]


def tier(score: float) -> str:
    return ("Low risk" if score >= 85 else "Watch" if score >= 65
            else "Elevated risk" if score >= 45 else "High risk")


def evaluate(snap: dict) -> dict:
    findings = [f for rule in RULES for f in rule(snap)]
    findings.sort(key=lambda f: -f.points)

    def score(outcome):
        return max(0.0, 100.0 - sum(f.points for f in findings if outcome in f.affects))

    ypp, strike = score("ypp"), score("strike")
    if len(snap["videos"]) < 5:
        thin = {"score": None, "tier": "Not enough uploads to score"}
        return {"findings": findings,
                "scores": {"monetization_review": thin, "strike_or_removal": thin, "overall": thin}}
    return {
        "findings": findings,
        "scores": {
            "monetization_review": {"score": round(ypp), "tier": tier(ypp)},
            "strike_or_removal": {"score": round(strike), "tier": tier(strike)},
            "overall": {"score": round(min(ypp, strike) * 0.7 + max(ypp, strike) * 0.3),
                        "tier": tier(min(ypp, strike) * 0.7 + max(ypp, strike) * 0.3)},
        },
    }
