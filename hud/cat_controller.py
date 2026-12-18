"""
HAMIOS 6 — CAT-besturing voor de HUD.

Wikkelt de (ongewijzigde) v5-CatInterface in een QObject. De poll-thread van
CatInterface roept een callback aan; via een Qt-signaal komt dat veilig op de
GUI-thread. Elk scherm praat met de radio via deze ene controller.

Status (signaal state_changed):
    "off"         CAT staat uit in de instellingen
    "connecting"  verbinden loopt (in een achtergrond-thread)
    "online"      frequentie ontvangen
    "offline"     poort open, radio antwoordt niet
    "lost"        verbinding verbroken / openen mislukt
"""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal

from modules import cat_interface as _cat_mod

from .bands import BandStack, band_of


class CatController(QObject):
    freq_changed  = Signal(int)        # Hz (>0)
    mode_changed  = Signal(str)        # laatst gezette werkmode (CAT leest de mode niet terug)
    state_changed = Signal(str)        # zie module-docstring
    meters_changed = Signal(dict)      # S-meter/TX/SWR/ALC/vermogen (alleen Yaesu)
    _meters_thread = Signal(object)
    _from_thread  = Signal(object)     # brug poll-thread → GUI-thread
    _connect_done = Signal(bool, str)
    _start_signal = Signal()            # opnieuw verbinden nadat de oude poort dicht is

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self._cfg = cfg
        self._cat = _cat_mod.CatInterface(cfg)
        _cat_mod.set_instance(self._cat)
        self._freq: int = 0
        self.mode: str = ""
        self._state = "off"
        self.stack = BandStack()
        self._from_thread.connect(self._on_poll)
        self.meters: dict = {}
        self._meters_thread.connect(self._on_meters)
        self._connect_done.connect(self._on_connected)
        self._start_signal.connect(self.start)
        self._closing = None

    # ── eigenschappen ─────────────────────────────────────────────────────────
    @property
    def freq(self) -> int:
        return self._freq

    @property
    def band(self) -> str:
        return band_of(self._freq)

    @property
    def state(self) -> str:
        return self._state

    @property
    def radio_name(self) -> str:
        rtype = getattr(self._cfg, "cat_radio_type", "") or ""
        if rtype.startswith("Hamlib (") and getattr(self._cfg, "cat_hamlib_name", ""):
            return self._cfg.cat_hamlib_name
        # "Yaesu (FT-950/2000/DX/3000/5000)" → "Yaesu FT-950"
        if "(" in rtype:
            brand, models = rtype.split("(", 1)
            first = models.split("/")[0].strip(" )")
            return f"{brand.strip()} {first}".strip()
        return rtype.strip()

    # ── verbinden ─────────────────────────────────────────────────────────────
    def start(self):
        """Verbind als CAT aan staat; blokkeert de GUI niet."""
        if not getattr(self._cfg, "cat_enabled", False):
            self._set_state("off")
            return
        self._set_state("connecting")
        self._cat._cfg = self._cfg
        self._cat._freq_callback = self._from_thread.emit
        self._cat._meter_callback = self._meters_thread.emit

        def work():
            try:
                ok, msg = self._cat.connect()
            except Exception as e:          # pragma: no cover - hardwarefout
                ok, msg = False, str(e)
            self._connect_done.emit(ok, msg)

        threading.Thread(target=work, daemon=True, name="cat-connect").start()

    def stop(self, wait: bool = False):
        """Verbinding sluiten in een achtergrond-thread: een COM-poort die niet
        reageert (USB-driver, radio uit) mag de HUD nooit laten hangen."""
        self._cat._freq_callback = None            # late meldingen van de oude verbinding negeren
        self._cat._meter_callback = None
        cat = self._cat

        def work():
            try:
                cat.disconnect()
            except Exception:
                pass

        th = threading.Thread(target=work, daemon=True, name="cat-disconnect")
        th.start()
        self._closing = th
        if wait:
            th.join(timeout=3.0)
        self._set_state("off")

    def apply_config(self, cfg):
        """Na wijzigen van de instellingen: opnieuw verbinden indien nodig."""
        self._cfg = cfg
        old = self._cat
        self.stop()
        if getattr(cfg, "cat_enabled", False):
            # nieuwe interface: de oude sluit op de achtergrond, ook als dat even duurt
            self._cat = _cat_mod.CatInterface(cfg)
            _cat_mod.set_instance(self._cat)
            closing = getattr(self, "_closing", None)

            def later():
                if closing is not None:
                    closing.join(timeout=5.0)     # zelfde poort: eerst de oude dicht
                self._start_signal.emit()

            if closing is not None and old is not self._cat:
                threading.Thread(target=later, daemon=True, name="cat-reconnect").start()
                self._set_state("connecting")
                return
        self.start()

    # ── afstemmen ─────────────────────────────────────────────────────────────
    def tune(self, freq_hz: int) -> bool:
        if not self._cat.connected:
            return False
        ok, _ = self._cat.set_freq_hz(int(freq_hz))
        if ok:
            self.stack.remember(self._freq)
            self._update_freq(int(freq_hz))
        return ok

    def set_mode(self, mode: str) -> bool:
        """Werkmode (USB, LSB, CW, AM, FM, FT8 …) → radiomode via CAT."""
        if not self._cat.connected:
            return False
        from modules.panels5 import _cat_mode_for
        radio_mode = _cat_mode_for(mode, self._freq or 14_000_000, self._cfg) or mode
        ok, _ = self._cat.set_mode(radio_mode)
        if ok:
            self.mode = mode.upper()
            self.mode_changed.emit(self.mode)
        return ok

    def note_tuned(self, hz: int, mode: str | None = None):
        """Iemand anders (advies, spots) heeft afgestemd: meteen tonen."""
        self.stack.remember(self._freq)
        self._update_freq(int(hz))
        if mode:
            self.mode = mode.upper()
            self.mode_changed.emit(self.mode)

    def band_step(self, direction: int) -> bool:
        self.stack.remember(self._freq)
        return self.tune(self.stack.step(self._freq, direction))

    # ── intern ────────────────────────────────────────────────────────────────
    def _on_connected(self, ok: bool, _msg: str):
        self._set_state("connecting" if ok else "lost")

    def _on_poll(self, value):
        if value is None:
            self._set_state("lost")
        elif value == -1:
            self._set_state("offline")
        elif value and value > 0:
            self._update_freq(int(value))
            self._set_state("online")

    def _on_meters(self, m):
        if isinstance(m, dict):
            self.meters = m
            self.meters_changed.emit(m)

    def _update_freq(self, hz: int):
        if hz != self._freq:
            self._freq = hz
            self.freq_changed.emit(hz)

    def _set_state(self, st: str):
        if st != self._state:
            self._state = st
            self.state_changed.emit(st)
