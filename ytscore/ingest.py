"""Turn raw YouTube data into the snapshot shape the rules read.

Snapshot shape:
  {"captured": "YYYY-MM-DD",
   "channel": {id, title, handle, subscribers, views, video_count, joined, description, tags},
   "videos": [{id, title, type: "video"|"short", views, likes, comments, duration_s,
               published, description, transcript}],
   "studio": {community_strikes, copyright_strikes, content_id_claims,
              third_party_growth_service}}          # optional, self-reported
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

API = "https://www.googleapis.com/youtube/v3/"


def _data(obj):
    return obj.get("data", obj) if isinstance(obj, dict) else obj


def from_tubealfred(channel, videos=None, shorts=None, details=None, transcripts=None, captured=""):
    """Build a snapshot from saved TubeAlfred responses (channel_get, channel_videos,
    channel_shorts, videos_batch) plus an optional {video_id: transcript_text} map."""
    c = _data(channel)
    snap = {"captured": captured, "channel": {
        "id": c.get("channel_id"), "title": c.get("title", ""), "handle": c.get("handle", ""),
        "subscribers": c.get("subscriber_count_int"), "views": c.get("view_count_int"),
        "video_count": c.get("video_count_int"), "joined": c.get("joined_date_text", ""),
        "description": c.get("description", ""), "tags": c.get("tags", "")}, "videos": []}
    by_id = {}
    for kind, payload, key in (("video", videos, "videos"), ("short", shorts, "shorts")):
        for v in (_data(payload or {}).get(key) or []):
            by_id[v["id"]] = {
                "id": v["id"], "title": v.get("title", ""), "type": kind,
                "views": v.get("view_count_int"), "duration_s": v.get("length_seconds"),
                "published": (v.get("published_time") or "")[:10] or None,
                "description": v.get("description") or ""}
    for item in (_data(details or {}).get("items") or []):
        d = item.get("details") or {}
        v = by_id.setdefault(d["id"], {"id": d["id"], "title": d.get("title", ""), "type": "video"})
        v.update(description=d.get("description", ""), likes=d.get("like_count_int"),
                 comments=d.get("comment_count_int"), views=d.get("view_count_int", v.get("views")),
                 published=(d.get("publish_date") or "")[:10] or v.get("published"),
                 duration_s=(d.get("duration_ms") or 0) // 1000 or v.get("duration_s"))
    for vid, text in (transcripts or {}).items():
        if vid in by_id:
            by_id[vid]["transcript"] = text
    snap["videos"] = list(by_id.values())
    return snap


def _get(path, key, **params):
    url = API + path + "?" + urllib.parse.urlencode({**params, "key": key})
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


def _iso_seconds(d):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    return sum(int(x or 0) * k for x, k in zip(m.groups(), (3600, 60, 1))) if m else None


def from_youtube_api(channel, key, limit=150, captured=""):
    """Build a snapshot with the YouTube Data API v3 (needs an API key, about 5 quota units).
    `channel` is a UC... id or an @handle."""
    sel = {"forHandle": channel} if channel.startswith("@") else {"id": channel}
    c = _get("channels", key, part="snippet,statistics,contentDetails,brandingSettings", **sel)["items"][0]
    st, sn = c["statistics"], c["snippet"]
    snap = {"captured": captured, "channel": {
        "id": c["id"], "title": sn["title"], "handle": sn.get("customUrl", ""),
        "subscribers": int(st.get("subscriberCount", 0)), "views": int(st.get("viewCount", 0)),
        "video_count": int(st.get("videoCount", 0)), "joined": sn.get("publishedAt", "")[:10],
        "description": sn.get("description", ""),
        "tags": c.get("brandingSettings", {}).get("channel", {}).get("keywords", "")}, "videos": []}
    ids, token = [], None
    while len(ids) < limit:
        page = _get("playlistItems", key, part="contentDetails", maxResults=50,
                    playlistId=c["contentDetails"]["relatedPlaylists"]["uploads"],
                    **({"pageToken": token} if token else {}))
        ids += [i["contentDetails"]["videoId"] for i in page["items"]]
        token = page.get("nextPageToken")
        if not token:
            break
    for i in range(0, len(ids[:limit]), 50):
        for v in _get("videos", key, part="snippet,statistics,contentDetails",
                      id=",".join(ids[i:i + 50]))["items"]:
            s, n = v.get("statistics", {}), v["snippet"]
            secs = _iso_seconds(v["contentDetails"].get("duration"))
            snap["videos"].append({
                "id": v["id"], "title": n["title"], "description": n.get("description", ""),
                # The API has no Shorts flag; treat anything up to 3 minutes as a Short candidate.
                "type": "short" if secs is not None and secs <= 180 else "video",
                "views": int(s["viewCount"]) if "viewCount" in s else None,
                "likes": int(s["likeCount"]) if "likeCount" in s else None,
                "comments": int(s["commentCount"]) if "commentCount" in s else None,
                "duration_s": secs, "published": n.get("publishedAt", "")[:10]})
    return snap
