#!/usr/bin/env bash
# HAMIOS 6 — HAM Antenna Designer bouwen voor macOS/Linux (één uitvoerbaar bestand).
#
# Gebruik:  packaging/build_antenna_designer.sh <python> <doelbestand>
#   bv.     packaging/build_antenna_designer.sh python "$WORK/src/tools/HAM_Antenna_Designer"
#
# De Antenna Designer is een eigen programma (Tkinter) in de publieke repo
# fvdijke/ham-antenna-designer. Op Windows zit de .exe in tools/ van HAMIOS; voor
# macOS/Linux wordt hij hier per build gemaakt, van een vaste versie (ANTENNA_REF).
# HAMIOS (hud/osinfo.py) toont het menu-item alleen als dit bestand er is.
set -euo pipefail

PY="$1"
DEST="$2"
REF="${ANTENNA_REF:-v3.0.1}"
REPO_URL="https://github.com/fvdijke/ham-antenna-designer.git"

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

echo "== Antenna Designer $REF"
git clone -q --depth 1 --branch "$REF" "$REPO_URL" "$WORK/src"
if ! "$PY" -c "import tkinter"; then
  # CI zet HAMIOS_REQUIRE_ANTENNA=1: dan is dit een fout, lokaal alleen een melding
  echo "Python zonder tkinter: Antenna Designer overgeslagen"
  [ "${HAMIOS_REQUIRE_ANTENNA:-0}" = "1" ] && exit 1
  exit 0
fi

SEP=":"
(cd "$WORK/src" && "$PY" -m PyInstaller --noconfirm --clean --onefile \
  --name HAM_Antenna_Designer \
  --add-data "$WORK/src/data${SEP}data" --add-data "$WORK/src/assets${SEP}assets" \
  --distpath "$WORK/dist" --workpath "$WORK/build" --specpath "$WORK" \
  gui.py)

mkdir -p "$(dirname "$DEST")"
cp "$WORK/dist/HAM_Antenna_Designer" "$DEST"
chmod +x "$DEST"
echo "== Antenna Designer klaar: $DEST"
