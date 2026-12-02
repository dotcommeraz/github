"""Website: paste a YouTube channel URL, get the reviewer console and risk report.

Run:  YOUTUBE_API_KEY=... python -m ytscore.web          (serves on $PORT, default 8000)
Optional:  APP_PASSWORD=...  to require a password (any username) before anything is served.
           CACHE_HOURS=12    how long a channel's fetched data is reused.
"""
from __future__ import annotations

import base64
import datetime
import hmac
import os
import re
import time
import urllib.error
from html import escape as e
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs, unquote, urlparse
from wsgiref.simple_server import WSGIServer, make_server

from .console import CSS, render_console
from .ingest import from_youtube_api

_CACHE: dict = {}

HOME = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Channel review</title>
<style>{css}
.home{{max-width:640px;margin:12vh auto;padding:0 16px}}.home h1{{font-size:28px;margin:0 0 8px}}
.home p{{color:var(--mute)}}form{{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0}}
input[type=text]{{flex:1 1 260px;font:inherit;padding:10px 12px;border-radius:6px;border:1px solid var(--line);
background:var(--panel);color:var(--ink)}}.err{{color:var(--bad);font-weight:600}}
</style></head><body><div class="home"><h1>See your channel the way a reviewer would</h1>
<p>Paste a YouTube channel link. You get a policy-risk score, a channel-level machine assessment,
and the uploads side by side.</p>
<form action="/review" method="get"><input type="text" name="channel" value="{value}"
placeholder="https://www.youtube.com/@yourchannel" aria-label="YouTube channel URL" required>
<button class="approve" type="submit">Review channel</button></form>{error}
<p>Heuristics over public data. Not affiliated with YouTube and not YouTube's verdict.</p></div></body></html>"""

NAV = ('<div style="padding:8px 16px;font-size:13px"><a href="/" style="color:var(--accent)">'
       'Review another channel</a> · data fetched {when}</div>')


def parse_channel(text: str):
    """Return a UC... id or an @handle from whatever the user pasted, or None."""
    text = unquote((text or "").strip())
    if re.fullmatch(r"UC[\w-]{22}", text):
        return text
    if re.fullmatch(r"@[\w.\-]{3,}", text):
        return text
    if not re.match(r"https?://", text):
        text = "https://" + text
    u = urlparse(text)
    if not re.fullmatch(r"(www\.|m\.)?youtube\.com", u.netloc.lower()):
        return None
    parts = [p for p in u.path.split("/") if p]
    if not parts:
        return None
    if parts[0].startswith("@") and len(parts[0]) > 3:
        return parts[0]
    if parts[0] == "channel" and len(parts) > 1 and re.fullmatch(r"UC[\w-]{22}", parts[1]):
        return parts[1]
    return None


def get_snapshot(channel: str, fetch=from_youtube_api):
    ttl = float(os.environ.get("CACHE_HOURS", "12")) * 3600
    hit = _CACHE.get(channel.lower())
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    snap = fetch(channel, os.environ["YOUTUBE_API_KEY"], limit=100,
                 captured=datetime.date.today().isoformat())
    if len(_CACHE) > 200:
        _CACHE.clear()
    _CACHE[channel.lower()] = (time.time(), snap)
    return snap


def _authorized(environ) -> bool:
    want = os.environ.get("APP_PASSWORD")
    if not want:
        return True
    try:
        kind, token = environ.get("HTTP_AUTHORIZATION", "").split(" ", 1)
        given = base64.b64decode(token).decode().split(":", 1)[1]
    except Exception:
        return False
    return kind.lower() == "basic" and hmac.compare_digest(given, want)


def make_app(fetch=from_youtube_api):
    def app(environ, start_response):
        def reply(status, body, extra=()):
            data = body.encode()
            start_response(status, [("Content-Type", "text/html; charset=utf-8"),
                                    ("Content-Length", str(len(data))),
                                    ("X-Content-Type-Options", "nosniff"),
                                    ("Referrer-Policy", "no-referrer"), *extra])
            return [data]

        def home(error="", value="", status="200 OK"):
            err = f'<p class="err">{e(error)}</p>' if error else ""
            return reply(status, HOME.format(css=CSS, error=err, value=e(value)))

        path = environ.get("PATH_INFO", "/")
        if path == "/healthz":
            return reply("200 OK", "ok")
        if not _authorized(environ):
            return reply("401 Unauthorized", "Password required.",
                         [("WWW-Authenticate", 'Basic realm="Channel review"')])
        if path == "/":
            return home()
        if path != "/review":
            return reply("404 Not Found", "Not found.")
        raw = parse_qs(environ.get("QUERY_STRING", "")).get("channel", [""])[0][:300]
        channel = parse_channel(raw)
        if not channel:
            return home("That doesn't look like a YouTube channel link. Use the @handle link or a "
                        "/channel/UC... link.", raw, "400 Bad Request")
        if not os.environ.get("YOUTUBE_API_KEY"):
            return home("The server has no YouTube API key configured.", raw, "500 Internal Server Error")
        try:
            snap = get_snapshot(channel, fetch)
        except (IndexError, KeyError):
            return home("YouTube has no channel at that link.", raw, "404 Not Found")
        except urllib.error.HTTPError as err:
            msg = ("YouTube API quota is used up for today. Try again tomorrow." if err.code == 403
                   else f"YouTube returned an error ({err.code}). Try again shortly.")
            return home(msg, raw, "502 Bad Gateway")
        except Exception:
            return home("Could not reach YouTube. Try again shortly.", raw, "502 Bad Gateway")
        return reply("200 OK", render_console(snap, NAV.format(when=e(snap.get("captured", "")))))
    return app


class _Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    print(f"Serving on http://0.0.0.0:{port}")
    make_server("0.0.0.0", port, make_app(), server_class=_Server).serve_forever()
