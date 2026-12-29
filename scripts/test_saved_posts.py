import unittest
import tempfile
from email.utils import formatdate
import json
from pathlib import Path
from unittest.mock import patch
import feed_aggregator as f
from saved_posts import replay, CASES


def row(title, **kwargs):
    return dict(dict(title=title, _ts=1, _noise=False, top=False, _score=1, source="daily",
                     category="sports", summary="", link="https://example.org/" + title), **kwargs)


class EditionTest(unittest.TestCase):
    def test_austin(self):
        for text in ["Austin Thomas to stay", "Lakers Austin Reaves injury",
                     "Austin Griffith Reports", "Duo Austin, Doc Rivers make history"]:
            self.assertNotIn("austin", f.voice_hits(text))
        for text in ["Austin Chip Campus", "Austin Highrise", "Austin man shot",
                     "Austin Apartment Overhaul", "Austin Mixed-Income Project", "in Austin"]:
            self.assertIn("austin", f.voice_hits(text))

    def test_evidence(self):
        self.assertIsNone(f.editorial_signal(row("Team giveaway")))
        self.assertTrue(f.editorial_signal(row("Team giveaway", _body="Fans found a typo.")))
        self.assertIsNone(f.editorial_signal(row("Duke wins bowl game", _body="A new record")))
        self.assertTrue(f.editorial_signal(row("Bowl game", _body="I am a man of my word")))
        self.assertTrue(f.editorial_signal(row("State pension fund sells bonds")))
        self.assertIsNone(f.editorial_signal(row("Lakers win", _body="Texas bonds")))

    def test_fit_does_not_stack(self):
        a = row("State buys bonds", summary="AI startup surveillance")
        b = row("State buys bonds")
        self.assertEqual(f.score_article(a, now=1)["_score"], f.score_article(b, now=1)["_score"])
        self.assertGreater(len(a["_pillars"]), len(b["_pillars"]))
        self.assertIsNone(f.score_article(row("Save up to 50% off Texas bonds"))["_editorial"])

    def test_nyt_alternate(self):
        cfg = next(x for x in f.FEEDS if x["name"] == "NYT Business")
        entry = dict(title="Market news", link="https://news.google.com/1",
                     published=formatdate(), source=dict(href="https://www.nytimes.com"))
        with patch.object(f, "_entries", side_effect=[TimeoutError(), [], [entry]]):
            health = {}
            self.assertEqual(f.fetch_feed(cfg, health=health)[0]["_route"], "discovery")
            self.assertEqual(len(health[cfg["name"]]), 3)

    def test_selection(self):
        items = [row("ad", _noise=True), row("missing", _ts=0), row("one"),
                 row("copy", link=row("one")["link"]), row("two"), row("three")]
        f.select_top(items)
        self.assertEqual([a["title"] for a in items if a["top"]], ["one", "two"])

    def test_fallback_and_stale(self):
        cfg = dict(name="Example", url="bad", category="business", scope="example.org")
        def entry(domain, age):
            return dict(source=dict(href="https://" + domain, title="Paper"),
                        title="Story - Paper", link="https://news.google.com/rss/1",
                        published=formatdate(f.time.time() - age * 86400))
        health = {}
        with patch.object(f, "_entries", side_effect=[TimeoutError(), [
                entry("example.org.fake", 0), entry("example.org", 60), entry("www.example.org", 1)]]):
            rows = f.fetch_feed(cfg, health=health)
        self.assertEqual([r["title"] for r in rows], ["Story"])
        self.assertEqual(rows[0]["_route"], "discovery")
        self.assertTrue(rows[0]["gnews"])
        self.assertEqual(health["Example"][1]["stale_or_undated"], 1)

    def test_main(self):
        cfg = dict(name="Test", url="example", category="sports")
        entries = [dict(title="Home club jersey giveaway", summary="A typo in the print",
                        published=formatdate(), link="https://example.org/1")]
        with tempfile.TemporaryDirectory() as work, patch.object(f, "WEB", work), \
                patch.object(f, "FEEDS", [cfg]), patch.object(f, "trafilatura", None), \
                patch.object(f, "_entries", return_value=entries):
            f.main()
            data = json.loads((Path(work)/"articles.json").read_text())
            self.assertTrue(data["articles"][0]["top"])
            self.assertTrue(data["articles"][0]["_editorial"])
            self.assertEqual(data["feeds_ok"], 1)
            entries.clear()
            with self.assertRaises(RuntimeError):
                f.main()
            self.assertEqual(json.loads((Path(work)/"articles.json").read_text()), data)

    def test_benchmark(self):
        self.assertEqual(len(CASES), len(set(c[0] for c in CASES)))
        snapshot = dict(updated="2026-12-29T12:21:51+00:00", articles=[
            row("Nate Sheppard sets a record"), row("A man of my word"),
            row("Kings SpongeBob giveaway", _body="typo")])
        result = replay(snapshot)["rescored"]["cases"]
        self.assertFalse(result["1.70 Sheppard"]["candidates"])
        self.assertEqual(result["1.50 Kings"]["candidates"][0]["slot"], 1)


if __name__ == "__main__":
    unittest.main()
