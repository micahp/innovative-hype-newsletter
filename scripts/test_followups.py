#!/usr/bin/env python3
"""Tests for followups.py, built on the miss that started it.

The desk kept "Tidal bans AI music" in 8 runs, Nov 25 to Nov 28 2026. On
Dec 7 a songwriter sued to keep about 400 of his songs out of that ban, and
the suit ran in AllHipHop, which no feed carries. These tests replay that:
kept Tidal rows in runs/decisions.jsonl, a pool that already holds the
Billboard ban story, and a Google News search result that holds the lawsuit.
The pass must add the lawsuit, once, marked as a follow-up of the ban, and
must not add the ban story again.

No network: the search is a fixture. The live check is
`python3 scripts/followups.py --dry-run --all --match tidal --max-age-h 720`
on the server, where runs/decisions.jsonl lives.

    python3 scripts/test_followups.py
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import followups as fu  # noqa: E402

DESK = "Tidal banned AI-generated music from its platform, the first streaming service to do it."
BILLBOARD = "Tidal Becomes First Streaming Service to Ban AI Music From Its Platform"
VERGE = "Tidal will start banning AI-generated music next month"
ALREADY = "Tidal's ban on AI music takes effect today"
LAWSUIT = "EXCLUSIVE: Songwriter Sues To Keep Tidal's AI Ban From Sweeping Up His Music"

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def rss(items):
    """Google News RSS shape: ' - Outlet' title suffix, <source>, GMT dates."""
    body = "".join(
        "<item><title>%s - %s</title><link>https://news.google.com/rss/articles/%d</link>"
        "<pubDate>%s</pubDate><source url=\"https://x.example\">%s</source></item>"
        % (t.replace("&", "&amp;"), src, i, date, src)
        for i, (t, src, date) in enumerate(items))
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?><rss version=\"2.0\"><channel>"
            "<title>search</title>%s</channel></rss>" % body).encode()


SEARCH_RESULT = rss([
    (LAWSUIT, "AllHipHop", "Tue, 08 Dec 2026 18:00:00 GMT"),
    (BILLBOARD, "Billboard", "Tue, 24 Nov 2026 15:00:00 GMT"),       # before kept
    (BILLBOARD, "Billboard", "Wed, 09 Dec 2026 15:00:00 GMT"),       # own source
    (ALREADY, "Variety", "Wed, 09 Dec 2026 16:00:00 GMT"),           # in pool
    ("Spotify raises prices again in the US", "The Verge", "Wed, 09 Dec 2026 10:00:00 GMT"),
    ("Tidal adds AI DJ mix to its HiFi tier", "TechRadar", "Mon, 30 Nov 2026 10:00:00 GMT"),  # > 72h
])


def make_runs(root, kept=(("20261125_100000", "2026-11-25T10:00:00+00:00"),
                          ("20261127_100000", "2026-11-27T10:00:00+00:00"),
                          ("20261128_100000", "2026-11-28T10:00:00+00:00"))):
    """A runs/ dir as narrative_desk.py leaves it: decisions.jsonl plus each
    run's cards.json (aligned cards) and input.json (clusters)."""
    rows = []
    for run, ts in kept:
        d = os.path.join(root, run)
        os.makedirs(d)
        with open(os.path.join(d, "cards.json"), "w") as f:
            json.dump({"cards": [
                {"narrative": "Unrelated card about Texas zoning.", "_cluster_idx": 0},
                {"narrative": DESK, "paragraph": "Tidal will remove AI music.",
                 "_cluster_idx": 1},
            ]}, f)
        with open(os.path.join(d, "input.json"), "w") as f:
            json.dump({"clusters": [
                {"name": "Cities", "items": [
                    {"title": "Austin zoning vote", "source": "Texas Tribune",
                     "link": "https://texastribune.org/zoning"}]},
                {"name": "AI and music", "items": [
                    {"title": BILLBOARD, "source": "Billboard",
                     "link": "https://www.billboard.com/tidal-ban"},
                    {"title": VERGE, "source": "The Verge AI",
                     "link": "https://www.theverge.com/tidal"}]},
            ]}, f)
        rows.append({"cluster": 0, "verdict": "kept", "headline": "Unrelated card about Texas zoning.",
                     "timestamp": ts, "run": run})
        rows.append({"cluster": 1, "verdict": "kept", "headline": DESK,
                     "timestamp": ts, "run": run})
        rows.append({"cluster": 2, "verdict": "declined_by_model", "headline": None,
                     "timestamp": ts, "run": run})
    with open(os.path.join(root, "decisions.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


class FakeSearch:
    def __init__(self, result=SEARCH_RESULT, error=None):
        self.result, self.error, self.urls = result, error, []

    def __call__(self, url):
        self.urls.append(url)
        if self.error:
            raise self.error
        if "tidal" in url.lower():
            return self.result
        return rss([])


class QueryTests(unittest.TestCase):
    def test_tidal_query_anchors_on_tidal(self):
        q = fu.derive_query(DESK, [BILLBOARD, VERGE])
        self.assertEqual(q["anchors"], ["tidal"])
        self.assertEqual(fu.query_string(q), "tidal AI music")
        self.assertEqual(q["sources_used"], 2)

    def test_the_lawsuit_headline_is_relevant(self):
        q = fu.derive_query(DESK, [BILLBOARD, VERGE])
        self.assertTrue(fu.is_relevant(LAWSUIT, q))
        self.assertFalse(fu.is_relevant("Spotify raises prices again in the US", q))
        # Names the anchor but no topic word: not the story.
        self.assertFalse(fu.is_relevant("Tidal adds lossless tier", q))

    def test_a_wrong_source_does_not_steer_the_query(self):
        # Production source resolution is loose; a card about AI labs once
        # resolved to a ScreenAI paper. A source sharing < 2 words with the
        # desk headline is ignored.
        q = fu.derive_query(DESK, [BILLBOARD, "ScreenAI: A visual language model for UI"])
        self.assertEqual(q["sources_used"], 1)
        self.assertEqual(q["anchors"], ["tidal"])

    def test_surname_beats_first_name(self):
        q = fu.derive_query(
            "David Ellison's $111 billion Warner Bros. Discovery bid is in settlement talks.")
        self.assertEqual(q["anchors"][0], "ellison")

    def test_no_named_thing_is_unsearchable(self):
        self.assertIsNone(fu.derive_query("the labs are racing and nobody is checking."))

    def test_stems(self):
        self.assertEqual({fu._stem(w) for w in ("ban", "bans", "banned", "banning")}, {"ban"})
        self.assertNotEqual(fu._stem("band"), fu._stem("ban"))


class ParseTests(unittest.TestCase):
    def test_gnews_suffix_source_and_gmt_date(self):
        items = fu.parse_gnews_rss(SEARCH_RESULT)
        self.assertEqual(items[0]["title"], LAWSUIT)
        self.assertEqual(items[0]["source"], "AllHipHop")
        self.assertEqual(items[0]["_ts"],
                         datetime(2026, 12, 8, 18, tzinfo=timezone.utc).timestamp())

    def test_malformed_xml_raises(self):
        with self.assertRaises(Exception):
            fu.parse_gnews_rss(b"<html>not rss")


class CollectTests(unittest.TestCase):
    def setUp(self):
        fu._RUN_CACHE.clear()
        self.dir = tempfile.mkdtemp()
        self.runs = os.path.join(self.dir, "runs")
        os.makedirs(self.runs)
        self.state = os.path.join(self.runs, "followups_state.json")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def collect(self, search, now=NOW, pool=None):
        pool = {fu._norm_title(BILLBOARD), fu._norm_title(ALREADY)} if pool is None else pool
        return fu.collect(pool, {"Billboard": "culture", "The Verge AI": "technology"},
                          now=now, runs_dir=self.runs, state_path=self.state,
                          fetch=search, sleep=lambda s: None)

    def test_the_tidal_lawsuit_is_found(self):
        make_runs(self.runs)
        search = FakeSearch()
        arts, meta = self.collect(search)

        self.assertEqual([a["title"] for a in arts], [LAWSUIT])
        a = arts[0]
        self.assertTrue(a["followup"])
        self.assertTrue(a["gnews"])
        self.assertEqual(a["source"], "AllHipHop")
        self.assertEqual(a["category"], "culture")
        self.assertEqual(a["followup_of"]["query"], "tidal AI music")
        self.assertEqual(a["followup_of"]["kept_runs"], 3)
        self.assertEqual(a["followup_of"]["first_kept"], "2026-11-25T10:00:00+00:00")
        self.assertIn(BILLBOARD, a["followup_of"]["source_headlines"])

        # One search for the Tidal story although the desk kept it 3 times.
        tidal_urls = [u for u in search.urls if "tidal" in u.lower()]
        self.assertEqual(len(tidal_urls), 1)
        self.assertIn("q=tidal+AI+music+when:3d", tidal_urls[0])

        self.assertEqual(meta["status"], "ok")
        self.assertEqual(meta["kept_in_window"], 6)
        self.assertEqual(meta["joined_sources"], 6)
        self.assertEqual(meta["stories"], 2)
        self.assertEqual(meta["queries_run"], 2)
        self.assertEqual(meta["results"], 6)
        self.assertEqual(meta["added"], 1)
        self.assertEqual(meta["off_topic"], 1)    # Spotify
        self.assertEqual(meta["before_kept"], 1)  # Billboard, Nov 24
        self.assertEqual(meta["too_old"], 1)      # Tidal AI DJ, Nov 30
        self.assertEqual(meta["own_source"], 1)   # Billboard again
        self.assertEqual(meta["in_pool"], 1)      # Variety, already pooled

        state = json.load(open(self.state))
        self.assertEqual(state["queries"]["tidal AI music"]["last_added"], 1)

    def test_a_search_is_not_repeated_within_the_recheck_interval(self):
        make_runs(self.runs)
        self.collect(FakeSearch())
        again = FakeSearch()
        arts, meta = self.collect(again, now=NOW.replace(hour=14))
        self.assertEqual(again.urls, [])
        self.assertEqual((meta["queries_due"], meta["queries_run"], meta["status"]),
                         (0, 0, "ok"))

    def test_the_same_article_is_never_added_twice(self):
        make_runs(self.runs)
        pool = {fu._norm_title(ALREADY), fu._norm_title(LAWSUIT)}
        arts, meta = self.collect(FakeSearch(), pool=pool)
        self.assertEqual(arts, [])
        self.assertEqual(meta["in_pool"], 2)

    def test_failed_searches_are_counted_and_not_marked_checked(self):
        make_runs(self.runs)
        arts, meta = self.collect(FakeSearch(error=urllib.error.URLError("429")))
        self.assertEqual(arts, [])
        self.assertEqual(meta["status"], "all_queries_failed")
        self.assertEqual(meta["queries_failed"], 2)
        rec = json.load(open(self.state))["queries"]["tidal AI music"]
        self.assertNotIn("last_checked", rec)
        self.assertIn("429", rec["last_error"])

    def test_stories_outside_the_window_are_not_followed(self):
        make_runs(self.runs)
        arts, meta = self.collect(FakeSearch(), now=datetime(2027, 1, 30, tzinfo=timezone.utc))
        self.assertEqual(meta["status"], "no_kept_stories")
        self.assertEqual(meta["kept_rows"], 6)
        self.assertEqual(meta["kept_in_window"], 0)

    def test_a_missing_run_dir_falls_back_to_the_headline(self):
        make_runs(self.runs)
        for run in ("20261125_100000", "20261127_100000", "20261128_100000"):
            shutil.rmtree(os.path.join(self.runs, run))
        arts, meta = self.collect(FakeSearch())
        self.assertEqual(meta["joined_sources"], 0)
        self.assertEqual(meta["headline_only"], 6)
        self.assertEqual([a["title"] for a in arts], [LAWSUIT])

    def test_missing_decisions_raises(self):
        with self.assertRaises(fu.FollowupError):
            self.collect(FakeSearch())

    def test_corrupt_decisions_raises(self):
        make_runs(self.runs)
        with open(os.path.join(self.runs, "decisions.jsonl"), "a") as f:
            f.write("{not json\n")
        with self.assertRaises(fu.FollowupError):
            self.collect(FakeSearch())

    def test_corrupt_state_raises(self):
        make_runs(self.runs)
        with open(self.state, "w") as f:
            f.write("{")
        with self.assertRaises(fu.FollowupError):
            self.collect(FakeSearch())


class MergeTests(unittest.TestCase):
    def test_rewordings_of_one_story_are_one_search(self):
        def g(headline, runs):
            q = fu.derive_query(headline)
            return {"query": fu.query_string(q), "q": q, "headline": headline,
                    "first_kept": NOW, "last_kept": NOW, "kept_runs": set(runs),
                    "source_headlines": [], "source_names": []}
        out = fu.merge_stories([
            g("Cathy Engelbert will retire as WNBA commissioner at the end of 2026.", ["a"]),
            g("WNBA Commissioner Cathy Engelbert is retiring after growing the league.", ["b", "c"]),
            g("Lane Kiffin brought influencers to his LSU debut.", ["d"]),
        ])
        self.assertEqual(len(out), 2)
        self.assertEqual(sorted(s["kept_runs"] for s in out), [1, 2 + 1])


class AggregatorWiringTests(unittest.TestCase):
    """feed_aggregator.main() adds follow-ups to the pool, scores them, and
    records the pass in articles.json; a crashed pass is recorded, not lost."""

    def setUp(self):
        try:
            import feed_aggregator
        except ImportError as e:  # feedparser missing on this interpreter
            self.skipTest("feed_aggregator not importable: %s" % e)
        self.fa = feed_aggregator
        self.dir = tempfile.mkdtemp()
        self._saved = (feed_aggregator.WEB, feed_aggregator.fetch_feed,
                       feed_aggregator.trafilatura, fu.collect)
        feed_aggregator.WEB = self.dir
        feed_aggregator.trafilatura = None
        feed_aggregator.fetch_feed = lambda feed, ua_index=0: (
            [{"title": BILLBOARD, "link": "https://www.billboard.com/tidal-ban",
              "summary": "", "gnews": False, "source": "Billboard",
              "category": "culture", "published": "Tue, 08 Dec 2026 10:00:00 +0000",
              "_body": ""}] if feed["name"] == "Billboard" else [])
        feed_aggregator.time.sleep = lambda s: None

    def tearDown(self):
        (self.fa.WEB, self.fa.fetch_feed, self.fa.trafilatura, fu.collect) = self._saved
        shutil.rmtree(self.dir)

    def run_main(self):
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            self.fa.main()
        return json.load(open(os.path.join(self.dir, "articles.json")))

    def test_followups_reach_the_pool_and_are_scored(self):
        def fake_collect(pool_titles, cats):
            self.assertIn(fu._norm_title(BILLBOARD), pool_titles)
            story = fu.adhoc_story(DESK, [BILLBOARD, VERGE], NOW)
            it = {"title": LAWSUIT, "link": "https://news.google.com/x",
                  "published": "Tue, 08 Dec 2026 18:00:00 GMT", "source": "AllHipHop",
                  "_ts": datetime(2026, 12, 8, 18, tzinfo=timezone.utc).timestamp()}
            return [fu.to_article(it, story, cats)], {"status": "ok", "added": 1}
        fu.collect = fake_collect
        out = self.run_main()
        self.assertEqual(out["followups"], {"status": "ok", "added": 1})
        hits = [a for a in out["articles"] if a.get("followup")]
        self.assertEqual(len(hits), 1)
        self.assertIn("_score", hits[0])
        self.assertEqual(hits[0]["followup_of"]["query"], "tidal AI music")

    def test_a_crashed_pass_is_recorded(self):
        def boom(*a, **k):
            raise fu.FollowupError("decisions.jsonl does not exist")
        fu.collect = boom
        out = self.run_main()
        self.assertEqual(out["followups"]["status"], "error")
        self.assertIn("decisions.jsonl", out["followups"]["error"])
        self.assertTrue(out["articles"])  # the pool still refreshed


if __name__ == "__main__":
    unittest.main(verbosity=2)
