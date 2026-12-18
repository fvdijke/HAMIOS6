# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec voor HAMIOS 6 op macOS → HAMIOS6.app (onedir + BUNDLE).
#
# Naast HAMIOS6.spec (Windows), die ongewijzigd blijft. Verschillen:
#   - geen Tk-bootsplash (PyInstaller ondersteunt die niet op macOS; een .app
#     hoeft ook niet uit te pakken, dus het eigen opstartscherm staat er meteen)
#   - geen tools/*.exe; wel tools/HAM_Antenna_Designer als build_antenna_designer.sh die maakte
#   - geen UPX; icoon .icns; Info.plist met versie uit modules/version.py
#
# Bouwen: packaging/macos/build_macos.sh (maakt een schone export, het icoon en de DMG).
# Gebruikt de omgevingsvariabele HAMIOS_ICNS (pad naar hamios.icns) als die bestaat.

import importlib.util
import os
import re

from PyInstaller.utils.hooks import copy_metadata

ROOT = os.path.abspath(os.path.join(SPECPATH, '..', '..'))


def _version():
    with open(os.path.join(ROOT, 'modules', 'version.py'), encoding='utf-8') as f:
        return re.search(r'^VERSION\s*=\s*"([^"]+)"', f.read(), re.M).group(1)


VERSION = _version()
ICNS = os.environ.get('HAMIOS_ICNS') or None


def R(*p):
    return os.path.join(ROOT, *p)


# HAM Antenna Designer (gebouwd door packaging/build_antenna_designer.sh) meenemen als hij er is
ANTENNA = R('tools', 'HAM_Antenna_Designer')
antenna_bins = [(ANTENNA, 'tools')] if os.path.isfile(ANTENNA) else []

a = Analysis(
    [R('HAMIOS6.py')],
    pathex=[ROOT],
    binaries=antenna_bins,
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
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,                    # bouwt voor de architectuur van deze Mac/runner
    codesign_identity=None,              # ad-hoc ondertekend (geen Apple Developer ID)
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='HAMIOS6',
)

app = BUNDLE(
    coll,
    name='HAMIOS6.app',
    icon=ICNS,
    bundle_identifier='space.hamios.hamios6',
    version=VERSION,
    info_plist={
        'CFBundleName': 'HAMIOS 6',
        'CFBundleDisplayName': 'HAMIOS 6',
        'CFBundleShortVersionString': VERSION,
        'CFBundleVersion': VERSION,
        'NSHighResolutionCapable': True,
        'NSMicrophoneUsageDescription': 'HAMIOS decodes FT8 and FT4 from the audio of your radio (receive only).',
        'LSMinimumSystemVersion': '12.0',
        'LSApplicationCategoryType': 'public.app-category.utilities',
        'NSHumanReadableCopyright': 'HAMIOS — https://hamios.space',
    },
)
