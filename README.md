# HAMIOS 6 (beta)

The next HAMIOS: the same propagation, DX, satellite, lightning and CAT functions as HAMIOS 5.9.1, in a new "Focus HUD" interface (full-screen map, glass panels, six views in a dock).

HAMIOS 6 runs **next to** HAMIOS 5. It has its own folder, its own settings and its own EXE. On first start it can copy your HAMIOS 5 settings; HAMIOS 5 itself is never changed.

## Run from source

```bash
py -3.14 HAMIOS6.py
```

macOS / Linux:

```bash
python3.14 -m venv .venv && .venv/bin/pip install -r requirements-build.txt
.venv/bin/python HAMIOS6.py
```

Requires PySide6 (and optionally pyserial, websocket-client, as in v5); `requirements-build.txt` lists everything. Python 3.14 on all platforms.

## Layout

```
HAMIOS6/
├── HAMIOS6.py      entry point
├── hud/            new v6 interface (Focus HUD)
├── modules/        calculation and data modules, copied from HAMIOS 5.9.1
└── tests/          v5 tests + v6 tests (offscreen)
```

## Tests

```bash
py -3.14 run_tests.py
```

`run_tests.py` points `HAMIOS6_HOME` at a temporary folder before anything is
loaded, so tests never touch your real settings. The window tests refuse to run
without it.

## Status

| Phase | Content | State |
|---|---|---|
| 0 | Foundation: HUD shell, six views, CAT bar, own config + v5 import | done |
| 1 | Map view | done |
| 2 | Bands + Console | done |
| 3 | Sats, Listen, Space | — |
| 4 | Settings, alerts, profiles, themes, help, EN/NL | — |
| 5 | Beta release | — |
