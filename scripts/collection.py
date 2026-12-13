#!/usr/bin/env python3
"""collection.py — the one Innovative Hype content collection.

Every section of the site (feed, watch, archive, labs, articles, goypedia) and
the newsletter read the SAME list of items. There is no per-section store.

Two kinds of source feed the collection:

  1. Social posts, from the corpus this repo already keeps:
       corpus/x_archive_all_tweets.json        official X archive (has is_rt / is_reply)
       corpus/<account>.jsonl                  nitter-era account corpora
       corpus/desktop/<date>/<account>.jsonl   the desktop pull (docs/TASK-desktop-pull.md)
  2. Hand-curated entries in content/entries.yaml (watch, archive, labs ...).

Publication is gated by content/decisions.jsonl, an append-only log written by
scripts/editorial.py and by serve.py's /api/decision. The LATEST row per id
wins. An item is public only when its latest decision is "approved". There is
no default-approve path anywhere: a missing decision means pending.

Fail-loudly rules (see .claude/skills/fail-loudly): a missing or empty source is
an error, every dropped row is counted by reason, and an approved id that no
longer resolves to an item is an error, because that is published content
silently disappearing.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import yaml

REPO = Path(__file__).resolve().parent.parent
CORPUS = REPO / "corpus"
CONTENT = REPO / "content"
ENTRIES = CONTENT / "entries.yaml"
DECISIONS = CONTENT / "decisions.jsonl"

# The official X archive in corpus/ carries no handle. It is attributed to
# @geoppls: docs/TASK-desktop-pull.md calls @geoppls Micah's real account, and
# 102 of the ids in corpus/geoppls.jsonl also appear in the archive while none
# of corpus/innovativehype.jsonl's do (checked 2026-12-13).
ARCHIVE_ACCOUNT = "geoppls"
ACCOUNTS = ("geoppls", "innovativehype")

SECTIONS = ("feed", "watch", "archive-books", "archive-maps", "labs", "articles", "goypedia")
POST_KINDS = ("post", "repost", "reply", "quote")
DECISION_VALUES = ("approved", "rejected", "pending")

FORMULA = "ih_collection_v1"


def rel(p: Path) -> str:
    try:
        return str(p.relative_to(REPO))
    except ValueError:
        return str(p)


class CollectionError(Exception):
    """A broken input. Callers print it and exit non-zero; never swallow it."""


@dataclass
class Report:
    """Per-source counts so a partial load can never look like a full one."""
    loaded: dict = field(default_factory=dict)
    dropped: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)

    def drop(self, reason: str, n: int = 1):
        self.dropped[reason] = self.dropped.get(reason, 0) + n

    def as_dict(self):
        return {"loaded": self.loaded, "dropped": self.dropped, "warnings": self.warnings}


# --------------------------------------------------------------------- dates

_NITTER = "%b %d, %Y · %I:%M %p UTC"


def parse_date(s) -> datetime | None:
    """Accepts the three formats in the corpus. Returns aware UTC or None."""
    if not isinstance(s, str) or not s.strip():
        return None
    s = s.strip()
    try:  # ISO, the desktop drop format
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    try:  # nitter render format
        return datetime.strptime(s, _NITTER).replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    try:  # X archive: "Sun May 17 04:55:22 +0000 2026"
        return datetime.strptime(s, "%a %b %d %H:%M:%S %z %Y").astimezone(timezone.utc)
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(s).astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def iso(d: datetime) -> str:
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# -------------------------------------------------------------------- embeds

_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_X_STATUS = re.compile(r"^/(?:[A-Za-z0-9_]+|i(?:/web)?)/status/(\d+)")
_IG_POST = re.compile(r"^/(?:[A-Za-z0-9_.]+/)?(p|reel|tv)/([A-Za-z0-9_-]+)")


def parse_embed(url: str) -> dict:
    """URL -> {provider, id, url}. Raises CollectionError on anything it cannot
    embed, so a typo in entries.yaml fails the build instead of rendering a
    blank box on the site."""
    if not isinstance(url, str) or not url.startswith("https://"):
        raise CollectionError(f"embed url must be https: {url!r}")
    u = urlparse(url)
    host = (u.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    if host in ("youtube.com", "youtube-nocookie.com"):
        if u.path == "/watch":
            vid = (parse_qs(u.query).get("v") or [""])[0]
        else:
            m = re.match(r"^/(?:embed|shorts|live)/([^/?]+)", u.path)
            vid = m.group(1) if m else ""
        if _YT_ID.match(vid or ""):
            return {"provider": "youtube", "id": vid, "url": f"https://www.youtube.com/watch?v={vid}"}
    elif host == "youtu.be":
        vid = u.path.strip("/")
        if _YT_ID.match(vid):
            return {"provider": "youtube", "id": vid, "url": f"https://www.youtube.com/watch?v={vid}"}
    elif host in ("x.com", "twitter.com"):
        m = _X_STATUS.match(u.path)
        if m:
            return x_embed(m.group(1))
    elif host == "instagram.com":
        m = _IG_POST.match(u.path)
        if m:
            kind, code = m.groups()
            return {"provider": "instagram", "id": code,
                    "url": f"https://www.instagram.com/{kind}/{code}/"}
    raise CollectionError(f"cannot embed {url!r}: expected a YouTube video, an X post or an Instagram post/reel")


def x_embed(status_id: str) -> dict:
    return {"provider": "x", "id": status_id, "url": f"https://x.com/i/status/{status_id}"}


def safe_link(url) -> bool:
    return isinstance(url, str) and url.startswith("https://") and " " not in url


# --------------------------------------------------------------- social posts

_RT = re.compile(r"^RT @([A-Za-z0-9_]{1,15}):")


def classify(row: dict, archive: bool) -> tuple[str, str]:
    """-> (kind, kind_source). kind_source says how sure we are:
    'drop'      the row carries an explicit `kind` (future desktop pulls)
    'archive'   the official X archive's is_rt / is_reply flags
    'heuristic' a text prefix: 'RT @' or a leading '@'
    'unknown'   none of the above. A quote-post looks exactly like a post here.
    """
    k = row.get("kind")
    if isinstance(k, str) and k in POST_KINDS:
        return k, "drop"
    if archive:
        if row.get("is_rt"):
            return "repost", "archive"
        if row.get("is_reply"):
            return "reply", "archive"
        return "post", "archive"
    text = row.get("text") or ""
    if _RT.match(text):
        return "repost", "heuristic"
    if text.startswith("@"):
        return "reply", "heuristic"
    return "post", "unknown"


def _post_item(row: dict, account: str, source: str, archive: bool, rep: Report) -> dict | None:
    rid = row.get("id")
    if not isinstance(rid, str) or not rid.isdigit():
        rep.drop(f"{source}: id missing or not a digit string")
        return None
    d = parse_date(row.get("date"))
    if d is None:
        rep.drop(f"{source}: unparseable date")
        return None
    text = row.get("text")
    if not isinstance(text, str):
        rep.drop(f"{source}: text missing")
        return None
    kind, kind_source = classify(row, archive)
    item = {
        "id": f"x:{rid}",
        "section": "feed",
        "kind": kind,
        "kind_source": kind_source,
        "account": account,
        "date": iso(d),
        "text": text,
        "source": source,
    }
    m = _RT.match(text)
    if kind == "repost" and isinstance(row.get("reposted_from"), str) and row["reposted_from"]:
        item["reposted_from"] = row["reposted_from"].lstrip("@")
    elif kind == "repost" and m:
        item["reposted_from"] = m.group(1)
    for key in ("reposted_id", "quoted_id", "in_reply_to_id"):
        v = row.get(key)
        if isinstance(v, str) and v.isdigit():
            item[key] = v
    # What the site embeds. In the X archive a repost's id is the retweet's
    # own id, not the original's, and the original's id is not recorded, so an
    # archive repost shows as text with a link out. A desktop-drop repost row
    # carries the ORIGINAL post's id (docs/TASK-desktop-pull.md, "Kinds"), so
    # it embeds that.
    if kind == "repost":
        if "reposted_id" in item:
            item["embed"] = x_embed(item["reposted_id"])
        elif kind_source == "drop":
            item["embed"] = x_embed(rid)
    else:
        item["embed"] = x_embed(rid)
    item["permalink"] = f"https://x.com/i/status/{rid}"
    media = [m for m in (row.get("media") or [])
             if isinstance(m, dict) and str(m.get("url", "")).startswith(("https://pbs.twimg.com/", "https://video.twimg.com/"))]
    if len(media) != len(row.get("media") or []):
        rep.drop(f"{source}: media entries with a non-X host (row kept)", len(row.get("media") or []) - len(media))
    if media:
        item["media"] = media
    urls = [u for u in (row.get("urls") or []) if safe_link(u)]
    if urls:
        item["urls"] = urls
    return item


def _read_jsonl(path: Path, rep: Report, source: str):
    n = 0
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                rep.drop(f"{source}: not json")
                continue
            if not isinstance(r, dict):
                rep.drop(f"{source}: not an object")
                continue
            n += 1
            yield r
    if n == 0:
        raise CollectionError(f"{rel(path)} has no rows")


def load_posts(rep: Report, archive_since: datetime | None = None, corpus: Path | None = None) -> dict:
    """-> {item id: item}. Dedupes by status id. When two sources carry the
    same id, the one with the more authoritative kind wins (drop > archive >
    heuristic > unknown), and media/urls are merged."""
    corpus = corpus or CORPUS
    rank = {"drop": 3, "archive": 2, "heuristic": 1, "unknown": 0}
    out: dict = {}

    def add(item):
        if item is None:
            return
        prev = out.get(item["id"])
        if prev is None:
            out[item["id"]] = item
            return
        winner, loser = (item, prev) if rank[item["kind_source"]] > rank[prev["kind_source"]] else (prev, item)
        for key in ("media", "urls"):
            if key not in winner and key in loser:
                winner[key] = loser[key]
        out[item["id"]] = winner
        rep.drop("duplicate id across sources (merged)")

    archive_path = corpus / "x_archive_all_tweets.json"
    if not archive_path.exists():
        raise CollectionError(f"missing {rel(archive_path)}")
    rows = json.loads(archive_path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise CollectionError(f"{rel(archive_path)} is empty or not a list")
    kept = 0
    for r in rows:
        item = _post_item(r, ARCHIVE_ACCOUNT, "x_archive", True, rep)
        if item and archive_since and item["date"] < iso(archive_since):
            rep.drop("x_archive: older than --archive-since (by choice)")
            continue
        kept += item is not None
        add(item)
    rep.loaded["x_archive"] = kept

    for acc in ACCOUNTS:
        p = corpus / f"{acc}.jsonl"
        if not p.exists():
            raise CollectionError(f"missing {rel(p)}")
        src = f"corpus/{acc}"
        kept = 0
        for r in _read_jsonl(p, rep, src):
            item = _post_item(r, acc, src, False, rep)
            kept += item is not None
            add(item)
        rep.loaded[src] = kept

    drops = sorted((corpus / "desktop").glob("*/*.jsonl"))
    if not drops:
        raise CollectionError("no files under corpus/desktop/*/")
    for p in drops:
        acc = p.stem
        if acc not in ACCOUNTS:
            rep.warnings.append(f"skipped {rel(p)}: unknown account {acc!r}")
            continue
        src = "desktop"
        kept = 0
        for r in _read_jsonl(p, rep, src):
            item = _post_item(r, acc, src, False, rep)
            kept += item is not None
            add(item)
        rep.loaded[src] = rep.loaded.get(src, 0) + kept
    return out


# ------------------------------------------------------------ curated entries

_REQUIRED = ("id", "section", "kind", "title")
_ID = re.compile(r"^[a-z-]+:[a-z0-9-]+$")


def load_entries(path: Path | None = None) -> dict:
    path = path or ENTRIES
    if not path.exists():
        raise CollectionError(f"missing {rel(path)}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        raise CollectionError(f"{path.name} has no `entries` list")
    out, errors = {}, []
    for i, e in enumerate(entries):
        where = f"{path.name} entry #{i + 1}"
        if not isinstance(e, dict):
            errors.append(f"{where}: not a mapping")
            continue
        missing = [k for k in _REQUIRED if not e.get(k)]
        if missing:
            errors.append(f"{where}: missing {', '.join(missing)}")
            continue
        eid = str(e["id"])
        if not _ID.match(eid) or eid.startswith("x:"):
            errors.append(f"{where}: id {eid!r} must look like section:slug")
        if eid in out:
            errors.append(f"{where}: duplicate id {eid}")
        if e["section"] not in SECTIONS or e["section"] == "feed":
            errors.append(f"{where}: section {e['section']!r} not one of {', '.join(s for s in SECTIONS if s != 'feed')}")
        item = {k: v for k, v in e.items() if v not in (None, "", [])}
        item["id"] = eid
        if "year" in item:
            item["year"] = str(item["year"])
        if e.get("embed"):
            try:
                item["embed"] = parse_embed(e["embed"])
            except CollectionError as err:
                errors.append(f"{where}: {err}")
        for link in item.get("links", []):
            if not isinstance(link, dict) or not safe_link(link.get("url")):
                errors.append(f"{where}: link {link!r} must be {{label, url}} with an https url")
        for key in ("source_url", "viewer_url", "transcription_url"):
            if key in item and not safe_link(item[key]):
                errors.append(f"{where}: {key} must be an https url")
        out[eid] = item
    if errors:
        raise CollectionError("entries.yaml is invalid:\n  " + "\n  ".join(errors))
    return out


# ------------------------------------------------------------------ decisions

def load_decisions(path: Path | None = None, rep: Report | None = None) -> dict:
    """-> {id: latest decision row}. A missing file is an error; an empty one
    is fine (nothing approved yet)."""
    path = path or DECISIONS
    if not path.exists():
        raise CollectionError(f"missing {rel(path)} (create it empty)")
    latest = {}
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
                if r["decision"] not in DECISION_VALUES or not isinstance(r["id"], str):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                raise CollectionError(f"{path.name} line {n} is not a valid decision row: {line.strip()[:120]}")
            latest[r["id"]] = r
    return latest


def decision_row(item_id: str, decision: str, note: str = "", by: str = "") -> dict:
    if decision not in DECISION_VALUES:
        raise CollectionError(f"decision must be one of {DECISION_VALUES}")
    row = {"ts": iso(datetime.now(timezone.utc)), "id": item_id, "decision": decision}
    if note:
        row["note"] = note
    if by:
        row["by"] = by
    return row


# ---------------------------------------------------------------------- build

def publishable_problem(item: dict) -> str | None:
    """Why an approved item still may not go public, or None."""
    if item.get("why_draft"):
        return "its `why` is still placeholder copy (why_draft: true)"
    if item.get("notes_draft"):
        return "its `notes` are still placeholder copy (notes_draft: true)"
    return None


def assemble(posts: dict, entries: dict, decisions: dict, rep: Report) -> list:
    """Merge, attach decisions, and return every item with its status."""
    items = dict(posts)
    clash = set(posts) & set(entries)
    if clash:
        raise CollectionError(f"ids used by both posts and entries: {sorted(clash)[:5]}")
    items.update(entries)

    orphans = sorted(i for i, d in decisions.items() if d["decision"] == "approved" and i not in items)
    if orphans:
        raise CollectionError(
            f"{len(orphans)} approved id(s) no longer resolve to an item, so published content "
            f"would silently disappear: {', '.join(orphans[:10])}")
    stale = sorted(i for i, d in decisions.items() if d["decision"] != "approved" and i not in items)
    if stale:
        rep.warnings.append(f"{len(stale)} non-approved decision(s) point at ids that no longer exist")

    out = []
    for item in items.values():
        d = decisions.get(item["id"])
        item["status"] = d["decision"] if d else "pending"
        if d:
            item["decided_at"] = d["ts"]
            if d.get("note"):
                item["commentary"] = d["note"]
        out.append(item)
    out.sort(key=lambda x: (x.get("date") or x.get("decided_at") or ""), reverse=True)
    return out


def public_items(items: list, rep: Report) -> list:
    pub = []
    for it in items:
        if it["status"] != "approved":
            continue
        problem = publishable_problem(it)
        if problem:
            rep.warnings.append(f"{it['id']} is approved but NOT published: {problem}")
            continue
        pub.append(it)
    return pub
