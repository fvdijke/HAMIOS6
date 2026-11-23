# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for HAMIOS 6 (beta) — version: modules/version.py
# Build from a clean export (git archive), never from the working folder.

import os

from PyInstaller.utils.hooks import copy_metadata

block_cipher = None

a = Analysis(
    ['HAMIOS6.py'],
    pathex=[os.path.abspath('.')],
    binaries=[],
    datas=[
        ('worldmap_eq.jpg',              '.'),
        ('worldmap_eq_hires.jpg',        '.'),    # 3840×1920: scherp bij inzoomen
        ('HAMIOS_LOGO.png',              '.'),
        ('hamios.ico',                   '.'),
        ('config/hamios_resources_defaults.json', 'config'),
        ('config/hamios_resources.json',          'config'),
        ('modules',                      'modules'),
        ('hud',                          'hud'),
        ('tools',                        'tools'),
    # h3 (via timezonefinder) leest bij import zijn eigen pakketversie
    ] + copy_metadata('h3') + copy_metadata('timezonefinder'),
    hiddenimports=[
        'PySide6.QtCore',
        'PySide6.QtGui',
        'PySide6.QtWidgets',
        'PySide6.QtNetwork',
        'serial',
        'serial.tools',
        'serial.tools.list_ports',
        'websocket',
        'websocket._core',
        'websocket._http',
        'timezonefinder',
        'h3',
        'cffi',
        'zoneinfo',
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
# ziet de gebruiker een paar seconden niets). Het is een kopie van het HAMIOS-
# opstartscherm (zelfde maat en opmaak), zodat het als één scherm overloopt. HAMIOS6.py sluit het zodra het
# eigen opstartscherm er staat. De tekstregel toont wat er geladen wordt.
splash = Splash(
    'splash_boot.png',
    binaries=a.binaries,
    datas=a.datas,
    text_pos=(500, 100),                 # onder 'STARTING UP', waar daarna de stappen komen
    text_size=10,
    text_color='#8b98a5',
    minify_script=True,
    always_on_top=True,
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
