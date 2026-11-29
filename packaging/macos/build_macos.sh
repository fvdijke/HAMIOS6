#!/usr/bin/env bash
# HAMIOS 6 — bouw HAMIOS6.app en HAMIOS6-macOS-<arch>.dmg
#
# Gebruik (vanuit de repo, op een Mac of in CI):
#   packaging/macos/build_macos.sh [python]              # standaard: python3, bouwt HEAD
#   HAMIOS_FROM_WORKTREE=1 packaging/macos/build_macos.sh  # proefbouw: ook niet-gecommitte
#                                                          # wijzigingen (geen genegeerde bestanden)
#
# - bouwt uit een schone export van HEAD (git archive), nooit uit de werkmap
#   (en dus niet uit OneDrive); de wereldkaarten komen uit de werkmap als ze
#   niet in git staan
# - maakt hamios.icns van HAMIOS_LOGO.png (sips + iconutil, standaard op macOS)
# - resultaat in dist-macos/ in de repo-root
set -euo pipefail

PY="${1:-python3}"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
ARCH="$(uname -m)"; [ "$ARCH" = "x86_64" ] && ARCH_NAME="intel" || ARCH_NAME="arm64"
WORK="$(mktemp -d -t hamios6-build)"
OUT="${HAMIOS_OUT:-$REPO/dist-macos}"   # lokaal liever buiten OneDrive
trap 'rm -rf "$WORK"' EXIT

mkdir -p "$WORK/src"
if [ "${HAMIOS_FROM_WORKTREE:-0}" = "1" ]; then
  echo "== Export van de werkmap (proefbouw) naar $WORK/src"
  (cd "$REPO" && git ls-files -co --exclude-standard -z | xargs -0 tar -cf - ) | tar -x -C "$WORK/src"
else
  echo "== Export van HEAD naar $WORK/src"
  git -C "$REPO" archive HEAD | tar -x -C "$WORK/src"
fi
for f in worldmap_eq.jpg worldmap_eq_hires.jpg; do
  [ -f "$WORK/src/$f" ] || cp "$REPO/$f" "$WORK/src/$f"
done

echo "== Icoon"
ICONSET="$WORK/hamios.iconset"
mkdir -p "$ICONSET"
SQUARE="$WORK/logo_square.png"
# logo is niet vierkant: aanvullen tot vierkant (transparant), dan alle maten
sips -s format png --padToHeightWidth 1024 1024 "$WORK/src/HAMIOS_LOGO.png" --out "$SQUARE" >/dev/null
for s in 16 32 128 256 512; do
  sips -z $s $s "$SQUARE" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  d=$((s * 2))
  sips -z $d $d "$SQUARE" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$WORK/hamios.icns"

if [ "${HAMIOS_WITH_ANTENNA:-1}" = "1" ]; then
  bash "$WORK/src/packaging/build_antenna_designer.sh" "$PY" "$WORK/src/tools/HAM_Antenna_Designer"
fi

echo "== PyInstaller ($("$PY" --version), $ARCH)"
export HAMIOS_ICNS="$WORK/hamios.icns"
"$PY" -m PyInstaller --noconfirm --clean \
  --distpath "$WORK/dist" --workpath "$WORK/build" \
  "$WORK/src/packaging/macos/HAMIOS6-macos.spec"

VERSION="$(grep -E '^VERSION *=' "$WORK/src/modules/version.py" | sed -E 's/.*"(.*)".*/\1/')"
DMG_NAME="HAMIOS6-macOS-${ARCH_NAME}.dmg"

echo "== DMG $DMG_NAME (versie $VERSION)"
STAGE="$WORK/dmg"
mkdir -p "$STAGE"
cp -R "$WORK/dist/HAMIOS6.app" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
mkdir -p "$OUT"
rm -f "$OUT/$DMG_NAME"
# hdiutil faalt op CI-runners soms met "Resource busy": een paar keer opnieuw proberen
for try in 1 2 3 4 5; do
  if hdiutil create -volname "HAMIOS 6" -srcfolder "$STAGE" -ov -format UDZO "$OUT/$DMG_NAME"; then
    break
  fi
  [ "$try" = 5 ] && { echo "hdiutil bleef mislukken"; exit 1; }
  echo "hdiutil mislukt (poging $try), opnieuw over 10 s"
  sleep 10
done

rm -rf "$OUT/HAMIOS6.app"
cp -R "$WORK/dist/HAMIOS6.app" "$OUT/"
echo "== Klaar: $OUT/$DMG_NAME en $OUT/HAMIOS6.app"
du -sh "$OUT/$DMG_NAME" "$OUT/HAMIOS6.app"
