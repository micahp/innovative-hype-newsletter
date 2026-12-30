#!/usr/bin/env python3
"""build_collection.py — build the site's collection, the editorial inbox and
the newsletter picks from one content collection (scripts/collection.py).

Writes:
  web/collection.json        APPROVED items only. The public pages read this.
  web/inbox.json             every item with its status. Dev-only; never deployed.
  web/newsletter-picks.html  email-safe block of recently approved items
  web/newsletter-picks.md    the same picks as Markdown for Substack

Usage:
  python3 scripts/build_collection.py                    # build everything
  python3 scripts/build_collection.py --days 14          # newsletter window
  python3 scripts/build_collection.py --archive-since 2016-01-01   # whole X archive in the inbox

Exits 1 on any broken input (missing corpus file, invalid entries.yaml, a bad
decision row, an approved id that no longer exists). Prints per-source counts
and every drop reason on every run.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collection as C  # noqa: E402

WEB = C.REPO / "web"
SITE = os.environ.get("IH_SITE", "https://innovativehype.xyz").rstrip("/")

SECTION_PATH = {
    "feed": "/feed/",
    "watch": "/watch/",
    "archive-books": "/archive/books/",
    "archive-maps": "/archive/maps/",
    "labs": "/labs/",
    "articles": "/articles/",
    "goypedia": "/goypedia/",
}

# Fields the inbox page needs. Keeps web/inbox.json small enough to open.
INBOX_FIELDS = ("id", "section", "kind", "kind_source", "account", "date", "text", "title",
                "year", "collection", "status", "decided_at", "commentary", "reposted_from",
                "embed", "permalink", "media", "urls", "why", "why_draft", "notes", "notes_draft")


def site_url(item: dict) -> str:
    anchor = item["id"].replace(":", "-")
    return f"{SITE}{SECTION_PATH[item['section']]}#{anchor}"


def write_json(path: Path, obj) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


# ----------------------------------------------------------------- newsletter

def _label(item: dict) -> str:
    if item["section"] == "feed":
        return {"post": "Posted", "repost": "Reposted", "reply": "Replied", "quote": "Quoted"}[item["kind"]]
    return {"watch": "Screening Room", "archive-books": "Archive · Books", "archive-maps": "Archive · Maps",
            "labs": "The Lab", "articles": "Article", "goypedia": "Goypedia"}[item["section"]]


def _headline(item: dict) -> str:
    if item.get("title"):
        return item["title"] + (f" ({item['year']})" if item.get("year") else "")
    text = " ".join((item.get("text") or "").split())
    return text if len(text) <= 220 else text[:217].rsplit(" ", 1)[0] + "…"


def _body(item: dict) -> str:
    return item.get("commentary") or item.get("why") or item.get("notes") or ""


def _thumb(item: dict) -> str | None:
    e = item.get("embed") or {}
    if e.get("provider") == "youtube":
        return f"https://i.ytimg.com/vi/{e['id']}/hqdefault.jpg"
    for m in item.get("media", []):
        if m.get("type") == "photo":
            return m["url"].replace("name=small", "name=medium")
    return None


def newsletter_html(picks: list, generated: str) -> str:
    """Table layout and inline styles only: email clients drop <style>,
    scripts and iframes, so every embed becomes a preview card that links back
    to the site, where the real embed lives."""
    e = html.escape
    rows = []
    for it in picks:
        thumb = _thumb(it)
        img = (f'<a href="{e(site_url(it))}"><img src="{e(thumb)}" width="560" alt="" '
               f'style="display:block;width:100%;max-width:560px;height:auto;border:0;margin:0 0 12px"></a>'
               if thumb else "")
        body = _body(it)
        rows.append(
            '<tr><td style="padding:0 0 28px">'
            f'<div style="font:600 12px/1.4 Arial,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:#b5860f">{e(_label(it))}</div>'
            f'{img}'
            f'<div style="font:700 20px/1.3 Georgia,serif;color:#17171a;margin:6px 0 8px">'
            f'<a href="{e(site_url(it))}" style="color:#17171a;text-decoration:none">{e(_headline(it))}</a></div>'
            + (f'<div style="font:400 16px/1.55 Arial,sans-serif;color:#3a3a40;margin:0 0 8px">{e(body)}</div>' if body else "")
            + f'<a href="{e(site_url(it))}" style="font:600 14px/1.4 Arial,sans-serif;color:#b5860f">Open on Innovative Hype</a>'
            '</td></tr>')
    if not rows:
        rows.append('<tr><td style="font:400 16px Arial,sans-serif;color:#65646a">No items were approved in this window.</td></tr>')
    return ("<!-- Innovative Hype newsletter picks, generated " + e(generated) + " by scripts/build_collection.py -->\n"
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px">\n'
            + "\n".join(rows) + "\n</table>\n")


def newsletter_md(picks: list, generated: str) -> str:
    out = [f"<!-- generated {generated} by scripts/build_collection.py -->", "## From the collection", ""]
    if not picks:
        out.append("_No items were approved in this window._")
    for it in picks:
        out.append(f"**{_label(it)}:** [{_headline(it)}]({site_url(it)})")
        if _body(it):
            out.append("")
            out.append(_body(it))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


# ----------------------------------------------------------------------- main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--days", type=int, default=7, help="newsletter window: items approved in the last N days (default 7)")
    ap.add_argument("--archive-since", default="2025-01-01",
                    help="oldest X-archive post to put in the inbox (default 2025-01-01). "
                         "Approved items older than this are still kept.")
    ap.add_argument("--out", default=str(WEB), help="output directory (default web/)")
    args = ap.parse_args(argv)
    out = Path(args.out)

    rep = C.Report()
    try:
        since = datetime.fromisoformat(args.archive_since).replace(tzinfo=timezone.utc)
        decisions = C.load_decisions(rep=rep)
        # Load the whole archive, then window it for the inbox, so an approved
        # old post never falls out of the published collection.
        posts = C.load_posts(rep)
        entries = C.load_entries()
        items = C.assemble(posts, entries, decisions, rep)
    except C.CollectionError as err:
        print(f"build_collection: FAILED: {err}", file=sys.stderr)
        return 1

    now = datetime.now(timezone.utc)
    generated = C.iso(now)
    published = C.public_items(items, rep)

    cutoff = C.iso(since)
    inbox_items, windowed_out = [], 0
    for it in items:
        if it.get("source") == "x_archive" and it["status"] == "pending" and it["date"] < cutoff:
            windowed_out += 1
            continue
        inbox_items.append({k: it[k] for k in INBOX_FIELDS if k in it})

    by_status: dict = {}
    by_section: dict = {}
    by_kind: dict = {}
    for it in items:
        by_status[it["status"]] = by_status.get(it["status"], 0) + 1
        by_section[it["section"]] = by_section.get(it["section"], 0) + 1
        if it["section"] == "feed":
            key = f"{it['kind']} ({it['kind_source']})"
            by_kind[key] = by_kind.get(key, 0) + 1

    meta = {
        "formula": C.FORMULA,
        "generated": generated,
        "sources": rep.as_dict(),
        "counts": {"items": len(items), "published": len(published), "by_status": by_status,
                   "by_section": by_section, "feed_by_kind": by_kind},
    }

    window = C.iso(now - timedelta(days=args.days))
    picks = [it for it in published if (it.get("decided_at") or "") >= window]

    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "collection.json", {"meta": {k: meta[k] for k in ("formula", "generated")} |
                                          {"count": len(published)},
                                          "items": published})
    write_json(out / "inbox.json", {"meta": meta | {"inbox": {"shown": len(inbox_items),
                                                              "archive_since": args.archive_since,
                                                              "archive_pending_left_out": windowed_out}},
                                    "items": inbox_items})
    (out / "newsletter-picks.html").write_text(newsletter_html(picks, generated), encoding="utf-8")
    (out / "newsletter-picks.md").write_text(newsletter_md(picks, generated), encoding="utf-8")

    # ---- report, every run
    print(f"build_collection ({C.FORMULA}) {generated}")
    for src, n in rep.loaded.items():
        print(f"  loaded   {src:<24} {n:>6}")
    for reason, n in sorted(rep.dropped.items()):
        print(f"  dropped  {n:>6}  {reason}")
    print(f"  items {len(items)}  ·  status {by_status}")
    print(f"  sections {by_section}")
    print(f"  feed kinds {by_kind}")
    unknown = sum(n for k, n in by_kind.items() if k.endswith("(unknown)"))
    if unknown:
        print(f"  NOTE {unknown} feed rows have no repost/reply/quote flag in their source; "
              f"a quote-post among them shows as a post (see content/README.md)")
    print(f"  inbox {len(inbox_items)} items (pending X-archive posts before {args.archive_since} left out: {windowed_out})")
    print(f"  published {len(published)} -> {out / 'collection.json'}")
    print(f"  newsletter picks {len(picks)} (approved in the last {args.days} days)")
    for w in rep.warnings:
        print(f"  WARNING {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
