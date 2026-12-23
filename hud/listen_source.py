"""
HAMIOS 6 — per frequency: listen through the radio (CAT) or through the SDR window.

Every frequency list (Broadcast, Number stations, Digital modes, Picture modes, own list) has a
small TRX | SDR switch beside its Tune button. The choice is kept per frequency
(cfg.listen_source, key = frequency in Hz rounded to 100 Hz), each switch on its own; a
frequency without a choice of its own listens through CAT.

Tune follows the switch, and so does the decoders' input: after tuning through the SDR the
decoder listens to the SDR's audio, after tuning through CAT to the sound card (line-in).
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

CAT, SDR = "cat", "sdr"


class _Bus(QObject):
    changed = Signal()            # a switch changed (repaint lists, re-gate Tune buttons)
    active = Signal(str)          # the source last tuned with changed (decoder input follows)
    engine = Signal()             # the SDR receiver started or stopped


BUS = _Bus()
_CFG = [None]
_ACTIVE = [CAT]
_ENGINE = [None]                  # the SDR window's engine while it runs


def bind(cfg):
    _CFG[0] = cfg


def _key(hz: int) -> str:
    return str(int(round(int(hz) / 100.0)) * 100)


def source_for(hz: int | None) -> str:
    cfg = _CFG[0]
    if cfg is None or not hz:
        return CAT
    return (getattr(cfg, "listen_source", None) or {}).get(_key(hz)) or CAT


def set_all(hzs, src: str):
    """One source for many frequencies at once (the 'All CAT' / 'All SDR' buttons): one save, one repaint."""
    cfg = _CFG[0]
    if cfg is None or src not in (CAT, SDR):
        return
    d = dict(getattr(cfg, "listen_source", None) or {})
    for hz in hzs:
        if not hz:
            continue
        if src == CAT:
            d.pop(_key(hz), None)
        else:
            d[_key(hz)] = src
    cfg.listen_source = d
    from modules.config import save_config
    save_config(cfg)
    BUS.changed.emit()


def set_source(hz: int, src: str):
    cfg = _CFG[0]
    if cfg is None or src not in (CAT, SDR):
        return
    d = dict(getattr(cfg, "listen_source", None) or {})
    if src == CAT:
        d.pop(_key(hz), None)                      # CAT is the default: only SDR choices are stored
    else:
        d[_key(hz)] = src
    cfg.listen_source = d
    from modules.config import save_config
    save_config(cfg)
    BUS.changed.emit()


def toggle(hz: int) -> str:
    src = SDR if source_for(hz) == CAT else CAT
    set_source(hz, src)
    return src


def active() -> str:
    return _ACTIVE[0]


def set_active(src: str):
    if src in (CAT, SDR) and src != _ACTIVE[0]:
        _ACTIVE[0] = src
        BUS.active.emit(src)


def set_engine(eng):
    """Called by the SDR window when its receiver starts (eng) or stops (None)."""
    if eng is not _ENGINE[0]:
        _ENGINE[0] = eng
        BUS.engine.emit()


def engine():
    return _ENGINE[0]
