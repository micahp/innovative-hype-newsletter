#!/usr/bin/env python3
"""Tests for the collection: python3 scripts/test_collection.py (exits 1 on failure).

Plain asserts, no test framework, like scripts/test_type_gate.py. Each test
builds its own corpus and decision files in a temp directory, so the repo's
real files are only read, by the last test, never written.
"""
from __future__ import annotations

import json
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_collection as B  # noqa: E402
import collection as C  # noqa: E402


def _corpus(tmp: Path, archive=None, accounts=None, desktop=None) -> Path:
    root = tmp / "corpus"
    (root / "desktop" / "2026-12-13").mkdir(parents=True)
    archive = archive if archive is not None else [
        {"id": "100", "date": "Sun May 17 04:55:22 +0000 2026", "text": "RT @someone: hi", "is_rt": True, "is_reply": False},
        {"id": "101", "date": "Sun May 17 05:00:00 +0000 2026", "text": "@a reply", "is_rt": False, "is_reply": True},
        {"id": "102", "date": "Sun May 17 06:00:00 +0000 2026", "text": "original", "is_rt": False, "is_reply": False},
    ]
    (root / "x_archive_all_tweets.json").write_text(json.dumps(archive))
    accounts = accounts or {
        "geoppls": [{"id": "102", "date": "May 17, 2026 · 6:00 AM UTC", "text": "original",
                     "media": [{"type": "photo", "url": "https://pbs.twimg.com/media/A?name=small"}]}],
        "innovativehype": [{"id": "200", "date": "Oct 15, 2025 · 1:14 PM UTC", "text": "hello"},
                           {"id": 201, "date": "Oct 15, 2025 · 1:14 PM UTC", "text": "numeric id"}],
    }
    for acc, rows in accounts.items():
        (root / f"{acc}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    desktop = desktop or {"innovativehype": [
        {"id": "300", "date": "2026-12-12T19:45:10.000Z", "text": "drop post", "kind": "quote", "quoted_id": "999"},
        {"id": "301", "date": "2026-12-12T19:46:10.000Z", "text": "their words", "kind": "repost", "reposted_from": "@someone"},
    ]}
    for acc, rows in desktop.items():
        (root / "desktop" / "2026-12-13" / f"{acc}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return root


def _entries(tmp: Path, text: str) -> Path:
    p = tmp / "entries.yaml"
    p.write_text(text)
    return p


GOOD_ENTRIES = """
entries:
  - id: "watch:a"
    section: watch
    kind: film
    title: A
    why: "Real words."
  - id: "watch:b"
    section: watch
    kind: film
    title: B
    why: "Placeholder."
    why_draft: true
    embed: "https://youtu.be/dQw4w9WgXcQ"
"""


def test_dates():
    assert C.iso(C.parse_date("2026-12-12T19:45:10.000Z")) == "2026-12-12T19:45:10Z"
    assert C.iso(C.parse_date("Oct 15, 2025 · 1:14 PM UTC")) == "2025-10-15T13:14:00Z"
    assert C.iso(C.parse_date("Sun May 17 04:55:22 +0000 2026")) == "2026-05-17T04:55:22Z"
    assert C.parse_date("yesterday") is None and C.parse_date(None) is None


def test_embeds():
    assert C.parse_embed("https://www.youtube.com/watch?v=dQw4w9WgXcQ")["id"] == "dQw4w9WgXcQ"
    assert C.parse_embed("https://youtu.be/dQw4w9WgXcQ")["provider"] == "youtube"
    assert C.parse_embed("https://youtube.com/shorts/dQw4w9WgXcQ")["id"] == "dQw4w9WgXcQ"
    assert C.parse_embed("https://x.com/geoppls/status/2131837785489244442")["id"] == "2131837785489244442"
    assert C.parse_embed("https://twitter.com/i/web/status/123")["provider"] == "x"
    assert C.parse_embed("https://www.instagram.com/reel/Cabc_12/")["url"] == "https://www.instagram.com/reel/Cabc_12/"
    for bad in ("http://youtu.be/dQw4w9WgXcQ", "https://www.youtube.com/@channel5youtube",
                "https://example.com/x", "javascript:alert(1)"):
        try:
            C.parse_embed(bad)
        except C.CollectionError:
            continue
        raise AssertionError(f"accepted {bad}")


def test_posts_kinds_dedupe_and_drops():
    with tempfile.TemporaryDirectory() as t:
        rep = C.Report()
        posts = C.load_posts(rep, corpus=_corpus(Path(t)))
        assert posts["x:100"]["kind"] == "repost" and posts["x:100"]["reposted_from"] == "someone"
        assert "embed" not in posts["x:100"], "a repost without the original id must not embed the retweet id"
        assert posts["x:101"]["kind"] == "reply" and posts["x:101"]["kind_source"] == "archive"
        # 102 is in both the archive and geoppls: archive kind wins, media merged in
        assert posts["x:102"]["kind_source"] == "archive" and posts["x:102"]["media"]
        assert posts["x:200"]["kind"] == "post" and posts["x:200"]["kind_source"] == "unknown"
        assert posts["x:300"]["kind"] == "quote" and posts["x:300"]["kind_source"] == "drop"
        assert posts["x:300"]["quoted_id"] == "999"
        # a drop repost row carries the original's id, so it embeds that
        assert posts["x:301"]["embed"]["id"] == "301" and posts["x:301"]["reposted_from"] == "someone"
        assert "x:201" not in posts
        assert any("id missing" in k for k in rep.dropped), rep.dropped
        assert rep.dropped.get("duplicate id across sources (merged)") == 1


def test_missing_and_empty_sources_fail():
    with tempfile.TemporaryDirectory() as t:
        root = _corpus(Path(t))
        (root / "innovativehype.jsonl").write_text("\n")
        try:
            C.load_posts(C.Report(), corpus=root)
        except C.CollectionError as e:
            assert "no rows" in str(e)
        else:
            raise AssertionError("an empty corpus file loaded silently")
        (root / "innovativehype.jsonl").unlink()
        try:
            C.load_posts(C.Report(), corpus=root)
        except C.CollectionError as e:
            assert "missing" in str(e)
        else:
            raise AssertionError("a missing corpus file loaded silently")


def test_entries_validation():
    with tempfile.TemporaryDirectory() as t:
        e = C.load_entries(_entries(Path(t), GOOD_ENTRIES))
        assert e["watch:b"]["embed"]["provider"] == "youtube"
        for bad in (
            GOOD_ENTRIES + GOOD_ENTRIES.split("entries:")[1],                       # duplicate ids
            'entries:\n  - {id: "watch:c", section: nowhere, kind: film, title: C}',  # bad section
            'entries:\n  - {id: "watch:c", section: watch, kind: film, title: C, embed: "https://example.com"}',
            'entries:\n  - {id: "watch:c", section: watch, kind: film, title: C, links: [{label: x, url: "http://a"}]}',
            'entries:\n  - {id: "watch:c", section: feed, kind: film, title: C}',     # feed is posts only
        ):
            try:
                C.load_entries(_entries(Path(t), bad))
            except C.CollectionError:
                continue
            raise AssertionError(f"accepted invalid entries:\n{bad}")


def test_approval_gate():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        posts = C.load_posts(C.Report(), corpus=_corpus(tmp))
        entries = C.load_entries(_entries(tmp, GOOD_ENTRIES))
        dec = tmp / "decisions.jsonl"
        rows = [C.decision_row("x:102", "approved", "my take"),
                C.decision_row("x:101", "approved"), C.decision_row("x:101", "rejected"),  # latest wins
                C.decision_row("watch:a", "approved"), C.decision_row("watch:b", "approved")]
        dec.write_text("".join(json.dumps(r) + "\n" for r in rows))
        rep = C.Report()
        items = C.assemble(posts, entries, C.load_decisions(dec), rep)
        pub = {i["id"] for i in C.public_items(items, rep)}
        assert pub == {"x:102", "watch:a"}, pub
        assert any("watch:b" in w and "placeholder" in w for w in rep.warnings), rep.warnings
        assert next(i for i in items if i["id"] == "x:102")["commentary"] == "my take"
        assert next(i for i in items if i["id"] == "x:200")["status"] == "pending"

        # an approved id that vanished is an error, not a silent unpublish
        dec.write_text(json.dumps(C.decision_row("x:404", "approved")) + "\n")
        try:
            C.assemble(posts, entries, C.load_decisions(dec), C.Report())
        except C.CollectionError as e:
            assert "x:404" in str(e)
        else:
            raise AssertionError("orphaned approval passed")

        dec.write_text('{"id": "x:1", "decision": "maybe"}\n')
        try:
            C.load_decisions(dec)
        except C.CollectionError:
            pass
        else:
            raise AssertionError("invalid decision value accepted")


def test_newsletter_escapes_and_links_back():
    item = {"id": "x:1", "section": "feed", "kind": "post", "text": "<script>alert(1)</script> & more",
            "commentary": "<b>bold</b>", "embed": C.x_embed("1")}
    out = B.newsletter_html([item], "now")
    assert "<script>" not in out and "&lt;script&gt;" in out and "&lt;b&gt;" in out
    assert "https://innovativehype.xyz/feed/#x-1" in out
    assert "<iframe" not in out
    yt = {"id": "watch:a", "section": "watch", "kind": "film", "title": "A", "year": "1999",
          "embed": C.parse_embed("https://youtu.be/dQw4w9WgXcQ")}
    assert "i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg" in B.newsletter_html([yt], "now")
    assert "[A (1999)](https://innovativehype.xyz/watch/#watch-a)" in B.newsletter_md([yt], "now")


def test_repo_files_load():
    """The real entries.yaml and decisions.jsonl must always parse."""
    entries = C.load_entries()
    C.load_decisions()
    assert not any(e["section"] == "goypedia" for e in entries.values()), \
        "goypedia stays empty until its scope is defined"


def main() -> int:
    tests = [(n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except Exception:
            failed += 1
            print(f"FAIL {name}")
            traceback.print_exc()
    print(f"{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
