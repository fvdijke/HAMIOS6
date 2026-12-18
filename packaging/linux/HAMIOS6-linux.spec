# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec voor HAMIOS 6 op Linux (x86_64 en arm64 / Raspberry Pi) → onedir.
# build_appimage.sh maakt daar HAMIOS6-linux-<arch>.AppImage van.
#
# Naast HAMIOS6.spec (Windows), die ongewijzigd blijft. Verschillen:
#   - onedir (snellere start dan onefile; de AppImage is zelf al één bestand)
#   - geen Tk-bootsplash, geen tools/*.exe (wel tools/HAM_Antenna_Designer), geen UPX
#   - libxcb-cursor meenemen als die op de bouwmachine staat (Qt 6 xcb-plugin
#     heeft hem nodig en hij ontbreekt op veel kale installaties)

import glob
import importlib.util
import os

from PyInstaller.utils.hooks import copy_metadata

ROOT = os.path.abspath(os.path.join(SPECPATH, '..', '..'))


def R(*p):
    return os.path.join(ROOT, *p)


extra_bins = []
for pattern in ('/usr/lib/*-linux-gnu/libxcb-cursor.so.0', '/usr/lib64/libxcb-cursor.so.0'):
    for lib in glob.glob(pattern):
        extra_bins.append((lib, '.'))
        break

# HAM Antenna Designer (gebouwd door packaging/build_antenna_designer.sh) meenemen als hij er is
ANTENNA = R('tools', 'HAM_Antenna_Designer')
antenna_bins = [(ANTENNA, 'tools')] if os.path.isfile(ANTENNA) else []

a = Analysis(
    [R('HAMIOS6.py')],
    pathex=[ROOT],
    binaries=extra_bins + antenna_bins,
    datas=[
        (R('worldmap_eq.jpg'),        '.'),
        (R('worldmap_eq_hires.jpg'),  '.'),
        (R('HAMIOS_LOGO.png'),        '.'),
        (R('hamios.ico'),             '.'),
        (R('config', 'hamios_resources_defaults.json'), 'config'),
        (R('config', 'hamios_resources.json'),          'config'),
        (R('modules'),                'modules'),
        (R('hud'),                    'hud'),
    ] + (copy_metadata('h3') if importlib.util.find_spec('h3') else []) + copy_metadata('timezonefinder'),
    hiddenimports=[
        'PySide6.QtCore',
        'PySide6.QtGui',
        'PySide6.QtWidgets',
        'PySide6.QtNetwork',
        'PySide6.QtMultimedia',           # FT8/FT4-decoder: geluidsingang
        'serial',
        'serial.tools',
        'serial.tools.list_ports',
        'websocket',
        'websocket._core',
        'websocket._http',
        'timezonefinder',
        'cffi',
        'zoneinfo',
        'tzdata',
        'numpy',
        'certifi',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[R('packaging', 'rthook_ssl_certs.py')],   # HTTPS-certificaten (certifi)
    excludes=[
        'tkinter', 'matplotlib', 'scipy',
        'PIL', 'Pillow', 'cv2', 'pandas',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='HAMIOS6',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='HAMIOS6',
)
