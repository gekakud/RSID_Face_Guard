#!/bin/bash
# Build the app package for the ITSU board from the working tree (committed or not).
#   usage: build-package.sh [output dir, default /tmp]
# Runtime files only: no docs, server, Windows libs, SDK sources, or device data.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(git -C "$HERE" rev-parse --show-toplevel)
OUTDIR=${1:-/tmp}
mkdir -p "$OUTDIR"
cd "$REPO"

PATHS=(main_web.py config.py requirements.txt run_main_web.sh run_service.sh
       card_backends_impl db demo_ui face_auth gui_web hardware observability
       provisioning provisioning_keys qr_scanner rpi_py_build_lib session)

COMMIT=$(git rev-parse --short HEAD)
DIRTY=""; [[ -n $(git status --porcelain -- "${PATHS[@]}") ]] && DIRTY="-dirty"
STAMP=$(date +%Y%m%d-%H%M)
NAME="face-guard-$COMMIT$DIRTY-$STAMP"
OUT="$OUTDIR/$NAME.tar.zst"

STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
mkdir "$STAGE/RSID_Face_Guard"
git ls-files -co --exclude-standard -z -- "${PATHS[@]}" \
  | grep -zv -e '__pycache__' -e '\.json$' \
  | xargs -0 cp --parents -t "$STAGE/RSID_Face_Guard"
printf 'commit %s%s\nbuilt %s\n' "$COMMIT" "$DIRTY" "$(date '+%F %T')" > "$STAGE/RSID_Face_Guard/VERSION"

tar -C "$STAGE" -c RSID_Face_Guard | zstd -T0 -q -o "$OUT"
(cd "$OUTDIR" && sha256sum "$NAME.tar.zst" > "$NAME.tar.zst.sha256")
echo "OK: $OUT ($(du -h "$OUT" | cut -f1), $(tar -I zstd -tf "$OUT" | grep -vc '/$') files)"
echo "$OUT"
