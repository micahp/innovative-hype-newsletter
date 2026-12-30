#!/usr/bin/env python3
"""editorial.py — approve, reject or reset items in the Innovative Hype collection.

Appends one row to content/decisions.jsonl per call. Nothing is ever edited or
deleted in that file; the latest row per id wins. Run build_collection.py
afterwards to republish, or let this script do it (it rebuilds by default).

  python3 scripts/editorial.py approve x:2131837785489244442 --note "Icahn on BlackRock."
  python3 scripts/editorial.py approve watch:channel-5
  python3 scripts/editorial.py reject  x:2131841244422979680
  python3 scripts/editorial.py pending watch:the-matrix-1999
  python3 scripts/editorial.py show    watch:channel-5

`--note` becomes the commentary shown with the item on the site and in the
newsletter. The id must exist in the collection; a typo is an error.
After recording, it rebuilds web/collection.json (skip with --no-build).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collection as C  # noqa: E402


def known_ids() -> set:
    rep = C.Report()
    ids = set(C.load_entries())
    ids |= set(C.load_posts(rep))
    return ids


def append_decision(row: dict, path: Path = C.DECISIONS) -> None:
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="approve / reject / reset collection items")
    ap.add_argument("action", choices=["approve", "reject", "pending", "show"])
    ap.add_argument("ids", nargs="+")
    ap.add_argument("--note", default="", help="commentary to publish with the item")
    ap.add_argument("--by", default="cli")
    ap.add_argument("--no-build", action="store_true", help="record the decision without rebuilding web/")
    args = ap.parse_args(argv)
    try:
        ids = known_ids()
        if args.action == "show":
            latest = C.load_decisions()
            for i in args.ids:
                print(i, "unknown id" if i not in ids else json.dumps(latest.get(i, {"decision": "pending"})))
            return 0
        bad = [i for i in args.ids if i not in ids]
        if bad:
            print(f"editorial: unknown id(s): {', '.join(bad)}", file=sys.stderr)
            return 1
        value = {"approve": "approved", "reject": "rejected", "pending": "pending"}[args.action]
        for i in args.ids:
            append_decision(C.decision_row(i, value, args.note, args.by))
            print(f"{value}: {i}")
    except C.CollectionError as err:
        print(f"editorial: FAILED: {err}", file=sys.stderr)
        return 1
    if args.no_build:
        return 0
    import build_collection  # rebuild so web/collection.json reflects the decision now
    return build_collection.main([])


if __name__ == "__main__":
    sys.exit(main())
