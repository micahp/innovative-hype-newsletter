#!/usr/bin/env bash
# Publish the Innovative Hype homepage and its data to a web root.
#
# Run after narrative_desk.py has written web/ (cron: 07:30 UTC, after the 07:00 desk run).
# Copies an explicit list of files, so dev-only pages (pipeline.html, social.html,
# tweets.html, samples/) never reach the public site. Never deletes anything at DEST.
# Before overwriting index.html, the current one is copied to BACKUP_DIR.
#
#   scripts/deploy_site.sh [DEST]          DEST defaults to /var/www/html (production)
#
# Fails loudly: exits non-zero if a source file is missing or the data is empty.

set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$REPO/web"
DEST="${1:-/var/www/html}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/ih-site}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"

# Homepage served as index.html; everything else copied under its own name.
PAGES=(brief.html newsletter.html)
DATA=(articles.json brief-cards.json brief-feed.json collection.json)
# Collection sections, each a directory with an index.html. They read
# collection.json, which holds APPROVED items only (scripts/build_collection.py).
# web/inbox.html and web/inbox.json are dev-only and deliberately absent here.
SECTIONS=(feed watch archive labs goypedia)

for f in index.html "${PAGES[@]}" "${DATA[@]}"; do
  [ -s "$SRC/$f" ] || { echo "deploy: missing or empty $SRC/$f" >&2; exit 1; }
done
[ -d "$SRC/assets" ] || { echo "deploy: missing $SRC/assets" >&2; exit 1; }
for d in "${SECTIONS[@]}"; do
  [ -s "$SRC/$d/index.html" ] || { echo "deploy: missing $SRC/$d/index.html" >&2; exit 1; }
done

python3 - "$SRC" <<'PY'
import json, sys
src = sys.argv[1]
arts = json.load(open(src + "/articles.json"))["articles"]
cards = json.load(open(src + "/brief-cards.json"))["cards"]
if not arts or not cards:
    sys.exit("deploy: articles.json or brief-cards.json has no entries")
# collection.json may legitimately hold zero items (nothing approved yet), but
# it must parse, and it must never carry an item that is not approved.
col = json.load(open(src + "/collection.json"))
items = col.get("items")
if not isinstance(items, list):
    sys.exit("deploy: collection.json has no items list")
bad = [i.get("id") for i in items if i.get("status") != "approved"]
if bad:
    sys.exit("deploy: collection.json carries unapproved items: %s" % bad[:5])
PY

mkdir -p "$BACKUP_DIR"
if [ -f "$DEST/index.html" ]; then
  cp -p "$DEST/index.html" "$BACKUP_DIR/index-$STAMP.html"
  echo "backed up $DEST/index.html -> $BACKUP_DIR/index-$STAMP.html"
fi

cp -p "$SRC/index.html" "$DEST/index.html"
for f in "${PAGES[@]}" "${DATA[@]}"; do
  cp -p "$SRC/$f" "$DEST/$f"
done
rsync -a --exclude '.DS_Store' "$SRC/assets/" "$DEST/assets/"
for d in "${SECTIONS[@]}"; do
  rsync -a --exclude '.DS_Store' "$SRC/$d/" "$DEST/$d/"
done

echo "deployed to $DEST at $STAMP"
