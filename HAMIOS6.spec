# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for HAMIOS 6 (beta) — version: modules/version.py
# Build from a clean export (git archive), never from the working folder.

import importlib.util
import os
import sys

from PyInstaller.utils.hooks import copy_metadata

block_cipher = None

# 6.9.0 and 6.10.0 went out without Hamlib because ./hamlib is not in git: never again unnoticed
if (sys.platform == 'win32' and os.environ.get('HAMIOS_NO_HAMLIB') != '1'
        and not os.path.isfile(os.path.join('hamlib', 'rigctld.exe'))):
    raise SystemExit('hamlib/rigctld.exe is missing: run packaging/windows/fetch_hamlib.py first '
                     '(or set HAMIOS_NO_HAMLIB=1 for a test build without it)')

a = Analysis(
    ['HAMIOS6.py'],
    pathex=[os.path.abspath('.')],
    binaries=[],
    datas=[
        ('worldmap_eq.jpg',              '.'),
        ('worldmap_eq_hires.jpg',        '.'),    # 3840×1920: scherp bij inzoomen
        ('HAMIOS_LOGO.png',              '.'),
        ('hamios.ico',                   '.'),
        ('hud/ft950/*.webp',             'hud/ft950'),    # het FT-950-venster
        ('config/hamios_resources_defaults.json', 'config'),
        ('config/hamios_resources.json',          'config'),
        ('modules',                      'modules'),
        ('hud',                          'hud'),
    # h3 (via timezonefinder < 9) leest bij import zijn eigen pakketversie;
    # timezonefinder 9+ (Python 3.14) heeft h3 niet meer nodig
    ] + (copy_metadata('h3') if importlib.util.find_spec('h3') else []) + copy_metadata('timezonefinder')
      # Hamlib (rigctld + dll's + licenties): packaging/windows/fetch_hamlib.py zet ze in ./hamlib
      + ([('hamlib', 'hamlib')] if os.path.isfile(os.path.join('hamlib', 'rigctld.exe')) else []),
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
        'tzdata',                        # tijdzones op Windows (geen eigen database)
        'numpy',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # numpy is nodig: timezonefinder (QTH-klok) en de kaartstijlen
    excludes=[
        'tkinter', 'matplotlib', 'scipy',
        'PIL', 'Pillow', 'cv2', 'pandas',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# Opstartplaatje van de bootloader: zichtbaar terwijl de EXE uitpakt (anders
# ziet de gebruiker een paar seconden niets). Het wordt bij elke build gemaakt van
# het echte HAMIOS-opstartscherm (make_boot_splash.py): zelfde maat, plek en versie,
# zodat beide bij de wissel samenvallen. HAMIOS6.py sluit het zodra het eigen
# opstartscherm er staat. De tekstregel toont wat er geladen wordt.
import subprocess
import sys
try:
    subprocess.run([sys.executable, 'make_boot_splash.py', 'splash_boot.png'], check=True, timeout=120)
except Exception as e:                   # dan het bestaande plaatje gebruiken
    print(f'WARNING: make_boot_splash.py mislukt ({e}); bestaand splash_boot.png gebruikt')

splash = Splash(
    'splash_boot.png',
    binaries=a.binaries,
    datas=a.datas,
    text_pos=(500, 76),                  # in het stappenpaneel, waar daarna 'STARTING UP' staat
    text_size=10,
    text_color='#8b98a5',
    minify_script=True,
    always_on_top=True,
    # NIET verkleinen (standaard max. 760x480): Tk is niet DPI-bewust en wordt door
    # Windows met de schermschaal opgerekt, net als het Qt-opstartscherm (900x560
    # logisch). Verkleind was het plaatje bij 125 % 950 px breed i.p.v. 1125 px.
    max_img_size=(4096, 4096),
)

exe = EXE(
    pyz,
    a.scripts,
    splash,
    splash.binaries,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='HAMIOS6',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='hamios.ico',
    version_file=None,
)
