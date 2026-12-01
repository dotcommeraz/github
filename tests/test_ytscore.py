import json, pathlib, unittest
from ytscore import evaluate
from ytscore.ingest import from_tubealfred

ROOT = pathlib.Path(__file__).resolve().parent.parent


def clean():
    return {"captured": "2026-12-01",
            "channel": {"title": "Maple Woodshop", "handle": "@maplewood", "subscribers": 20000,
                        "views": 6000000, "description": "Furniture builds.", "tags": ""},
            "videos": [{"id": f"v{i}", "title": f"Building a walnut desk, part {i}", "type": "video",
                        "views": 4000 + i * 100, "likes": 120, "comments": 30, "duration_s": 900,
                        "published": f"2026-11-{i + 1:02d}", "description": "Build notes."}
                       for i in range(12)]}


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


if __name__ == "__main__":
    unittest.main()
