import json, pathlib, unittest
from ytscore import evaluate
from ytscore.ingest import from_tubealfred

ROOT = pathlib.Path(__file__).resolve().parent.parent


TITLES = ["I built a walnut desk with hand tools only", "Why my first dovetails failed",
          "Shop tour: 200 square feet, no table saw", "Restoring a 1940s Stanley plane",
          "Is cheap plywood ever worth it? I tested 5 sheets", "The chair that took me three months",
          "Fixing a wobbly table (the right way)", "What I'd buy first with $500",
          "Milling rough lumber without a jointer", "A cutting board for my dad",
          "Finishing mistakes that ruined a tabletop", "Q&A: going full time, pricing, burnout"]


def clean():
    return {"captured": "2026-12-01",
            "channel": {"title": "Maple Woodshop", "handle": "@maplewood", "subscribers": 20000,
                        "views": 6000000, "tags": "", "description": "I'm Dana, a furniture maker "
                        "in Vermont working mostly with hand tools in a 200 square foot shop. Every "
                        "build here is filmed start to finish, mistakes included, with the plans "
                        "and cut lists linked so you can make it yourself."},
            "videos": [{"id": f"v{i}", "title": t, "type": "video",
                        "views": 4000 + i * 100, "likes": 120, "comments": 30,
                        "duration_s": 420 + i * 137, "published": f"2026-{1 + i % 11:02d}-{i + 1:02d}",
                        "description": "Build notes."} for i, t in enumerate(TITLES)]}


class Rules(unittest.TestCase):
    def test_clean_channel_scores_100(self):
        r = evaluate(clean())
        self.assertEqual(r["scores"]["overall"]["score"], 100)
        self.assertEqual([f for f in r["findings"] if f.points], [])

    def test_sub_view_gap_flagged(self):
        s = clean(); s["channel"]["subscribers"] = 5_000_000
        self.assertIn("views_vs_subs", [f.rule for f in evaluate(s)["findings"]])

    def test_studio_strikes_are_critical(self):
        s = clean(); s["studio"] = {"community_strikes": 2}
        r = evaluate(s)
        self.assertEqual(r["findings"][0].severity, "critical")
        self.assertLess(r["scores"]["strike_or_removal"]["score"], 65)

    def test_sample_channel(self):
        snap = json.loads((ROOT / "data/chanceabbate-2026-12-01.json").read_text())
        rules = {f.rule for f in evaluate(snap)["findings"]}
        self.assertTrue({"templated_uploads", "views_vs_subs", "features_minor", "tag_stuffing",
                         "duplicate_titles"} <= rules)

    def test_tubealfred_ingest(self):
        snap = from_tubealfred(
            {"data": {"channel_id": "UC1", "title": "T", "handle": "@t", "subscriber_count_int": 5}},
            videos={"data": {"videos": [{"id": "a", "title": "A", "view_count_int": 3,
                                         "length_seconds": 60, "published_time": "2026-01-02T00:00:00Z"}]}},
            shorts={"data": {"shorts": [{"id": "b", "title": "B", "view_count_int": 9}]}},
            details={"data": {"items": [{"id": "a", "details": {"id": "a", "like_count_int": 2,
                                                                  "comment_count_int": 0, "description": "d"}}]}},
            transcripts={"b": "hello"})
        by = {v["id"]: v for v in snap["videos"]}
        self.assertEqual((by["a"]["likes"], by["a"]["published"], by["b"]["type"], by["b"]["transcript"]),
                         (2, "2026-01-02", "short", "hello"))


class Review(unittest.TestCase):
    def test_clean_channel_not_flagged(self):
        from ytscore.review import assess
        a = assess(clean())
        self.assertEqual(a["label"], "No label")

    def test_same_prompt_scripts_flagged(self):
        from ytscore.review import assess
        s = clean()
        for i, v in enumerate(s["videos"]):
            v["title"] = f"Top 10 Facts About Planet {i} | Space Documentary"
            v["transcript"] = (f"Have you ever wondered about planet {i}? Today we count down ten facts. "
                               "Stay until the end for the biggest surprise. Number ten is strange. "
                               "Number one will change how you see the sky. Subscribe for more.")
        a = assess(s)
        self.assertGreaterEqual(a["confidence"], 0.5)

    def test_console_renders(self):
        from ytscore.console import render_console
        snap = json.loads((ROOT / "data/chanceabbate-2026-12-01.json").read_text())
        html = render_console(snap)
        self.assertIn("Machine assessment", html)
        self.assertNotIn("<script>alert", render_console({**clean(), "channel": {**clean()["channel"], "title": "<script>alert(1)</script>"}}))


if __name__ == "__main__":
    unittest.main()
