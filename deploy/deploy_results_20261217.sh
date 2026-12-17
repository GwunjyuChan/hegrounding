#!/usr/bin/env bash
# 2026-12-17 (copy of deploy_results_20261211.sh): results page reorganised as conclusion -> evidence (same data plus a few paired tests); same upload/backup/check logic. Static page at https://chenlukaka.com/experiment/results.html.
# Adds two files next to the homepage (index.html) in the homepage static folder, which the existing homepage server
# already serves from disk: results.html and results_20261217.json. No service or Caddy change, no restart.
# Map images are NOT uploaded: the page uses the review site's existing assets review/images/<sha256>.<ext>;
# the script checks on the server that every one of them exists before installing.
# Review data (human_reviews.jsonl, difficulty_reviews.jsonl) is never touched; their hashes are checked before/after.
# Anything that would be overwritten is backed up to /var/backups/hegrounding/results-page-<stamp>/.
# Run from the repo root:  bash deploy/deploy_results_20261217.sh            (HEG_HOST=user@host to override the ssh host)
# Needs only the two committed files in benchmark/gui/results_20261217/dist/, python3, ssh/scp and sudo on the server.
# To regenerate dist first (needs benchmark/gui/results_20261211/dist/results_20261211.json, numpy, scipy): REBUILD=1 bash deploy/deploy_results_20261217.sh
set -euo pipefail
HOST=${HEG_HOST:-hegvps}
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
PY=python3; [ -x .venv/bin/python ] && PY=.venv/bin/python
[ "${REBUILD:-0}" = 1 ] && "$PY" benchmark/gui/results_20261217/build_results.py
DIST=benchmark/gui/results_20261217/dist
[ -f "$DIST/results.html" ] && [ -f "$DIST/results_20261217.json" ] || { echo "Missing $DIST/results.html or results_20261217.json"; exit 1; }
HTML_SHA=$(shasum -a 256 "$DIST/results.html" | cut -d' ' -f1)
JSON_SHA=$(shasum -a 256 "$DIST/results_20261217.json" | cut -d' ' -f1)
"$PY" -c "import json,sys;print('\n'.join(sorted({e['image'].split('/')[-1] for e in json.load(open(sys.argv[1]))['events']})))" \
  "$DIST/results_20261217.json" > "${TMPDIR:-/tmp}/results-$STAMP.images"
# 2026-12-09: uploads over ~10 KB in one connection get reset on this network (scp and git push both failed),
# so files go up gzip-compressed in 6 KB pieces, one ssh call each; the remote side checks the sha256 as before.
put() {  # put LOCAL REMOTE   (each piece is its own remote file, so a retried piece is simply overwritten)
  local tmp c b; tmp=$(mktemp -d); gzip -9c "$1" > "$tmp/f.gz"; (cd "$tmp" && split -b 6000 f.gz part.)
  ssh "$HOST" "rm -rf '$2.d' && mkdir '$2.d'"
  for c in "$tmp"/part.*; do b=$(basename "$c")
    for try in 1 2 3 4 5; do ssh "$HOST" "cat > '$2.d/$b'" < "$c" && break; [ $try = 5 ] && { echo "upload failed: $1"; exit 1; }; sleep 2; done
  done
  ssh "$HOST" "cat '$2.d'/part.* | gunzip > '$2' && rm -rf '$2.d'"; rm -rf "$tmp"
}
put "$DIST/results.html" "/tmp/results-$STAMP.html"
put "$DIST/results_20261217.json" "/tmp/results-$STAMP.json"
put "${TMPDIR:-/tmp}/results-$STAMP.images" "/tmp/results-$STAMP.images"; rm -f "${TMPDIR:-/tmp}/results-$STAMP.images"
ssh "$HOST" bash -s -- "$STAMP" "$HTML_SHA" "$JSON_SHA" <<'REMOTE'
set -euo pipefail
STAMP=$1 HTML_SHA=$2 JSON_SHA=$3
# 2026-11-30 fix: the claude account has ACL write on $GUI and /var/backups/hegrounding and no general sudo
# (sudo -n failed -> sha check read nothing -> "Upload corrupted"). Use sudo only if the folder is not writable.
SUDO=""; [ "$(id -u)" = 0 ] || [ -w /opt/hegrounding/current/benchmark/gui ] || SUDO="sudo -n"
GUI=/opt/hegrounding/current/benchmark/gui
DATA=/var/lib/hegrounding/reviews/dataset_v2_20261116
sha() { $SUDO sha256sum "$1" | cut -d' ' -f1; }
cleanup() { rm -rf "/tmp/results-$STAMP.html" "/tmp/results-$STAMP.json" "/tmp/results-$STAMP.images" /tmp/results-$STAMP.*.d; }
trap cleanup EXIT
[ "$(sha "/tmp/results-$STAMP.html")" = "$HTML_SHA" ] && [ "$(sha "/tmp/results-$STAMP.json")" = "$JSON_SHA" ] || { echo "Upload corrupted; nothing changed."; exit 1; }
$SUDO test -f "$GUI/index.html" || { echo "Homepage folder $GUI not found; nothing changed."; exit 1; }
miss=0; while read -r f; do $SUDO test -f "$DATA/images/$f" || { echo "missing review image: $f"; miss=1; }; done < "/tmp/results-$STAMP.images"
[ $miss = 0 ] || { echo "Some map images are not on the review site; nothing changed."; exit 1; }
journals() { for j in "$DATA/human_reviews.jsonl" "$DATA/difficulty_reviews.jsonl"; do $SUDO test -f "$j" && sha "$j" || echo absent; done; }
BEFORE=$(journals)
BK=/var/backups/hegrounding/results-page-$STAMP; $SUDO mkdir -p "$BK"
for f in results.html results_20261125.json results_20261126.json results_20261129.json results_20261130.json results_20261203.json results_20261209.json results_20261211.json results_20261217.json; do $SUDO test -e "$GUI/$f" && $SUDO cp -p "$GUI/$f" "$BK/$f"; done
# install as the current user (same as the 11-25/11-26 deploys: files owned by claude, mode 644); chown needs root
if [ -n "$SUDO" ]; then OWN=(-o "$($SUDO stat -c %u "$GUI/index.html")" -g "$($SUDO stat -c %g "$GUI/index.html")"); else OWN=(); fi
$SUDO install "${OWN[@]}" -m 644 "/tmp/results-$STAMP.html" "$GUI/results.html"
$SUDO install "${OWN[@]}" -m 644 "/tmp/results-$STAMP.json" "$GUI/results_20261217.json"
if [ "$(sha "$GUI/results.html")" != "$HTML_SHA" ] || [ "$(sha "$GUI/results_20261217.json")" != "$JSON_SHA" ]; then
  for f in results.html results_20261217.json; do if $SUDO test -e "$BK/$f"; then $SUDO cp -p "$BK/$f" "$GUI/$f"; else $SUDO rm -f "$GUI/$f"; fi; done
  echo "Install check failed; previous state restored."; exit 1
fi
[ "$(journals)" = "$BEFORE" ] || echo "Note: review journals changed during the deploy (normal if someone was reviewing); this script did not write them."
echo "OK: installed $GUI/results.html and $GUI/results_20261217.json. Backup folder: $BK ($($SUDO ls "$BK" | wc -l) previous files)."
echo "Undo: ssh $(hostname) 'sudo rm $GUI/results.html $GUI/results_20261217.json'  (or copy back from $BK)"
REMOTE
echo "Done. Open https://chenlukaka.com/experiment/results.html"
