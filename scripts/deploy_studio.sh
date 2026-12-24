#!/usr/bin/env bash
# Explicit destination only. Keep the original guide form on first upgrade.
set -euo pipefail
dest="${1:?Pass the verified Studio web root}"
here="$(cd "$(dirname "$0")" && pwd)"
test -d "$dest"
if [[ -f "$dest/index.html" ]]; then
  if ! grep -Eq 'guideOpen|Innovative Hype Studio</title>' "$dest/index.html"; then
    echo "Unrecognized Studio destination" >&2
    exit 1
  fi
  backup="${BACKUP_DIR:-/var/backups/ih-studio}/$(date -u +%Y%m%dT%H%M%S%NZ)"
  mkdir -p "$backup"
  cp -p "$dest/index.html" "$backup/"
  if grep -q guideOpen "$dest/index.html" && [[ ! -e "$dest/guides.html" ]]; then
    cp -p "$dest/index.html" "$dest/guides.html"
  fi
fi
python3 "$here/build_studio.py" "$dest"
