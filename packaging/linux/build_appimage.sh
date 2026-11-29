#!/usr/bin/env bash
# HAMIOS 6 — bouw HAMIOS6-linux-<arch>.AppImage (x86_64 of arm64/Raspberry Pi)
#
# Gebruik (vanuit de repo, op Linux of in CI):
#   packaging/linux/build_appimage.sh [python]              # standaard: python3, bouwt HEAD
#   HAMIOS_FROM_WORKTREE=1 packaging/linux/build_appimage.sh  # proefbouw met niet-gecommitte wijzigingen
#
# Nodig: git, python met requirements-build.txt, en appimagetool. Staat appimagetool
# niet in PATH en is APPIMAGETOOL niet gezet, dan wordt hij van de officiële
# GitHub-release (AppImage/appimagetool) gehaald.
# Bouw op de oudste ondersteunde distributie (CI: Ubuntu 22.04): een AppImage
# draait alleen op systemen met dezelfde of een nieuwere glibc.
set -euo pipefail

PY="${1:-python3}"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
case "$(uname -m)" in
  x86_64)         ARCH=x86_64;  ARCH_NAME=x86_64 ;;
  aarch64|arm64)  ARCH=aarch64; ARCH_NAME=arm64 ;;
  *) echo "Niet ondersteunde architectuur: $(uname -m)"; exit 1 ;;
esac
WORK="$(mktemp -d)"
OUT="${HAMIOS_OUT:-$REPO/dist-linux}"
trap 'rm -rf "$WORK"' EXIT

mkdir -p "$WORK/src"
if [ "${HAMIOS_FROM_WORKTREE:-0}" = "1" ]; then
  echo "== Export van de werkmap (proefbouw)"
  (cd "$REPO" && git ls-files -co --exclude-standard -z | xargs -0 tar -cf - ) | tar -x -C "$WORK/src"
else
  echo "== Export van HEAD"
  git -C "$REPO" archive HEAD | tar -x -C "$WORK/src"
fi
for f in worldmap_eq.jpg worldmap_eq_hires.jpg; do
  [ -f "$WORK/src/$f" ] || cp "$REPO/$f" "$WORK/src/$f"
done

if [ "${HAMIOS_WITH_ANTENNA:-1}" = "1" ]; then
  bash "$WORK/src/packaging/build_antenna_designer.sh" "$PY" "$WORK/src/tools/HAM_Antenna_Designer"
fi

echo "== PyInstaller ($("$PY" --version), $ARCH)"
"$PY" -m PyInstaller --noconfirm --clean \
  --distpath "$WORK/dist" --workpath "$WORK/build" \
  "$WORK/src/packaging/linux/HAMIOS6-linux.spec"

echo "== AppDir"
APPDIR="$WORK/HAMIOS6.AppDir"
mkdir -p "$APPDIR/usr/lib"
cp -a "$WORK/dist/HAMIOS6" "$APPDIR/usr/lib/hamios6"
cp "$WORK/src/packaging/linux/hamios6.desktop" "$APPDIR/hamios6.desktop"
# icoon: logo vierkant maken en verkleinen naar 256 px (met Qt, dat staat er toch)
QT_QPA_PLATFORM=offscreen "$PY" - "$WORK/src/HAMIOS_LOGO.png" "$APPDIR/hamios6.png" <<'EOF'
import sys
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
app = QGuiApplication([])
src = QImage(sys.argv[1])
side = max(src.width(), src.height())
sq = QImage(side, side, QImage.Format.Format_ARGB32)
sq.fill(Qt.GlobalColor.transparent)
p = QPainter(sq)
p.drawImage((side - src.width()) // 2, (side - src.height()) // 2, src)
p.end()
sq.scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio,
          Qt.TransformationMode.SmoothTransformation).save(sys.argv[2])
EOF
cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/hamios6/HAMIOS6" "$@"
EOF
chmod +x "$APPDIR/AppRun"

TOOL="${APPIMAGETOOL:-$(command -v appimagetool || true)}"
if [ -z "$TOOL" ]; then
  echo "== appimagetool ophalen"
  TOOL="$WORK/appimagetool"
  curl -fsSL -o "$TOOL" \
    "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${ARCH}.AppImage"
  chmod +x "$TOOL"
fi

NAME="HAMIOS6-linux-${ARCH_NAME}.AppImage"
mkdir -p "$OUT"
echo "== $NAME"
# --appimage-extract-and-run: werkt ook zonder FUSE (CI-runners, containers)
ARCH="$ARCH" "$TOOL" --appimage-extract-and-run --no-appstream "$APPDIR" "$OUT/$NAME"
echo "== Klaar: $OUT/$NAME"
du -sh "$OUT/$NAME"
