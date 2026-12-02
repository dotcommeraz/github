"""Render a mock reviewer console as one self-contained HTML file."""
from __future__ import annotations

from html import escape as e

from .review import assess
from .rules import evaluate

CSS = """
:root{--bg:#f4f5f7;--panel:#fff;--ink:#16181d;--mute:#5d6470;--line:#dfe2e7;--accent:#1a5fd0;
--bad:#b3261e;--warn:#9a6700;--ok:#1a7f4b;--chip:#eef0f3}
@media (prefers-color-scheme:dark){:root{--bg:#111317;--panel:#1a1d23;--ink:#e8eaee;--mute:#9aa2ae;
--line:#2c3038;--accent:#7fb0ff;--bad:#ff8a80;--warn:#e3b341;--ok:#5fd39a;--chip:#252930}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{position:sticky;top:0;z-index:2;background:var(--panel);border-bottom:1px solid var(--line);
padding:10px 16px;display:flex;flex-wrap:wrap;gap:10px;align-items:center}
header h1{font-size:15px;margin:0;flex:1 1 220px}header small{color:var(--mute);font-weight:400}
button{font:inherit;font-weight:600;padding:7px 14px;border-radius:6px;border:1px solid var(--line);
background:var(--panel);color:var(--ink);cursor:pointer}
button.approve{border-color:var(--ok);color:var(--ok)}button.violate{border-color:var(--bad);color:var(--bad)}
button.on{color:var(--panel)}button.approve.on{background:var(--ok)}button.violate.on{background:var(--bad)}
main{display:grid;grid-template-columns:minmax(0,300px) minmax(0,1fr);gap:16px;padding:16px;max-width:1280px;margin:auto}
@media (max-width:820px){main{grid-template-columns:minmax(0,1fr)}}
section{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px;margin-bottom:16px}
h2{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--mute);margin:0 0 10px}
dl{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;margin:0}dt{color:var(--mute)}
dd{margin:0;text-align:right;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.desc{color:var(--mute);font-size:13px;margin:10px 0 0;overflow-wrap:anywhere}
.label{font-size:18px;font-weight:700}.conf{font-size:34px;font-weight:700;font-variant-numeric:tabular-nums}
.bar{height:8px;border-radius:4px;background:var(--chip);position:relative;margin:8px 0 4px}
.bar i{position:absolute;inset:0 auto 0 0;border-radius:4px;background:var(--warn)}
.bar b{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--mute)}
.route{font-weight:600;margin:10px 0}.sig{display:grid;grid-template-columns:44px 1fr;gap:10px;
padding:8px 0;border-top:1px solid var(--line)}.sig .s{font-weight:700;font-variant-numeric:tabular-nums}
.sig .na{color:var(--mute);font-weight:400}.hi{color:var(--bad)}.mid{color:var(--warn)}.lo{color:var(--ok)}
.note{color:var(--mute);font-size:12px}.scores{display:flex;flex-wrap:wrap;gap:10px}
.scores div{flex:1 1 120px;background:var(--chip);border-radius:6px;padding:8px 10px}
.scores b{display:block;font-size:22px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.grid.shorts{grid-template-columns:repeat(auto-fill,minmax(110px,1fr))}
.card{border:1px solid var(--line);border-radius:6px;overflow:hidden;background:var(--chip)}
.card img{display:block;width:100%;aspect-ratio:16/9;object-fit:cover}.shorts .card img{aspect-ratio:9/16}
.card p{margin:0;padding:6px 8px;font-size:12px;overflow-wrap:anywhere}.card span{color:var(--mute)}
.card.flag{outline:2px solid var(--warn)}
li{margin-bottom:6px}ul{padding-left:18px;margin:0}
#out{flex-basis:100%;color:var(--mute)}
"""

JS = """
const out=document.getElementById('out'),conf=CONF;
document.querySelectorAll('button[data-v]').forEach(b=>b.onclick=()=>{
 document.querySelectorAll('button[data-v]').forEach(x=>x.classList.remove('on'));
 if(b.dataset.v==='end'){out.textContent='Session ended.';return}
 b.classList.add('on');
 const agree=(b.dataset.v==='violate')===(conf>=0.5);
 out.textContent='You chose: '+b.textContent.trim()+'. Machine confidence was '+conf.toFixed(2)+
  (agree?'. You agree with the machine.':'. You overrode the machine.');
});
"""


def _dur(s):
    return f"{s // 60}:{s % 60:02d}" if s else ""


def _grid(vids, flagged, shorts=False):
    cards = []
    for v in vids:
        thumb = v.get("thumbnail") or f"https://i.ytimg.com/vi/{v['id']}/" + ("frame0.jpg" if shorts else "mqdefault.jpg")
        meta = " · ".join(filter(None, [f"{v['views']:,} views" if v.get("views") is not None else "",
                                        _dur(v.get("duration_s")), v.get("published") or ""]))
        cards.append(f'<div class="card{" flag" if v["id"] in flagged else ""}">'
                     f'<img loading="lazy" src="{e(thumb)}" alt="" onerror="this.remove()">'
                     f'<p>{e(v["title"].strip())}<br><span>{e(meta)}</span></p></div>')
    return f'<div class="grid{" shorts" if shorts else ""}">{"".join(cards)}</div>'


def render_console(snap: dict, nav: str = "") -> str:
    ch, a, r = snap["channel"], assess(snap), evaluate(snap)
    studio = snap.get("studio") or {}
    from .rules import _is_aphorism, _words
    own = set(_words(ch.get("title", "") + " " + ch.get("handle", "")))
    flagged = {v["id"] for v in snap["videos"] if _is_aphorism(v["title"], own)}
    longs = [v for v in snap["videos"] if v["type"] == "video"]
    shorts = [v for v in snap["videos"] if v["type"] == "short"]
    vel = next((s for s in a["signals"] if s["key"] == "velocity"), {})

    def row(k, v):
        return f"<dt>{e(k)}</dt><dd>{e(str(v))}</dd>"

    sigs = ""
    for s in a["signals"]:
        st = s["strength"]
        cls = "na" if st is None else "hi" if st >= 0.6 else "mid" if st >= 0.25 else "lo"
        sigs += (f'<div class="sig"><div class="s {cls}">{"n/a" if st is None else f"{st:.2f}"}</div>'
                 f'<div>{e(s["text"])}</div></div>')
    findings = "".join(f"<li><b>{e(f.severity.upper())}: {e(f.title)}.</b> {e(f.fix)}</li>"
                       for f in r["findings"] if f.points)
    sc = r["scores"]
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Reviewer console: {e(ch.get('title', ''))}</title>
<style>{CSS}</style></head><body>{nav}
<header><h1>Channel review: {e(ch.get('title', ''))} <small>{e(ch.get('handle', ''))} · mock-up, not YouTube's tool</small></h1>
<button class="approve" data-v="approve">Approve</button>
<button class="violate" data-v="violate">Mark violative</button>
<button data-v="end">End session</button><div id="out">Look at the upload grids the way a reviewer would, then make the call.</div></header>
<main><div>
<section><h2>Channel overview</h2><dl>
{row('Subscribers', f"{ch.get('subscribers') or 0:,}")}{row('Uploads', ch.get('video_count') or len(snap['videos']))}
{row('Lifetime views', f"{ch.get('views') or 0:,}")}{row('Uploads, last 30 days', vel.get('uploads_30d', 'unknown'))}
{row('Created', ch.get('joined', ''))}</dl><p class="desc">{e(ch.get('description', '') or 'No description.')}</p></section>
<section><h2>Policy info</h2><dl>
{row('In Partner Program', studio.get('in_ypp', 'not provided'))}
{row('Reviewed for', 'Inauthentic content')}</dl></section>
<section><h2>Account</h2><dl>
{row('Country', ch.get('country', 'not provided'))}
{row('Other channels on account', studio.get('linked_channels', 'not provided'))}
{row('Linked channel actioned', 'yes' if studio.get('linked_channel_actioned') else 'no / not provided')}</dl>
<p class="note">Only YouTube can see account links. Fill these in the snapshot's studio block.</p></section>
<section><h2>Policy-risk scores</h2><div class="scores">
<div>Overall<b>{sc['overall']['score'] if sc['overall']['score'] is not None else 'n/a'}</b>{e(sc['overall']['tier'])}</div>
<div>Monetization<b>{sc['monetization_review']['score'] if sc['monetization_review']['score'] is not None else 'n/a'}</b>{e(sc['monetization_review']['tier'])}</div>
<div>Strike<b>{sc['strike_or_removal']['score'] if sc['strike_or_removal']['score'] is not None else 'n/a'}</b>{e(sc['strike_or_removal']['tier'])}</div></div></section>
</div><div>
<section><h2>Machine assessment</h2>
<div class="label">Suggested label: {e(a['label'])}</div>
<div class="conf">{a['confidence']:.2f} <span class="note">confidence</span></div>
<div class="bar"><i style="width:{a['confidence'] * 100:.0f}%"></i><b style="left:35%"></b><b style="left:85%"></b></div>
<div class="note">Below 0.35 not flagged · 0.35 to 0.85 human review · above 0.85 near-certain. Thresholds are illustrative.</div>
<p class="route">{e(a['routing'])}</p>{sigs}
<div class="sig"><div class="s lo">for</div><div>{e(a['counter']['text'])}</div></div></section>
<section><h2>What to fix</h2><ul>{findings or '<li>Nothing scored.</li>'}</ul></section>
<section><h2>Long-form uploads, side by side ({len(longs)})</h2>{_grid(longs, flagged)}</section>
<section><h2>Shorts, side by side ({len(shorts)})</h2>
<p class="note">Outlined uploads belong to the templated family the machine flagged.</p>{_grid(shorts, flagged, True)}</section>
</div></main><script>const CONF={a['confidence']};{JS}</script></body></html>"""
