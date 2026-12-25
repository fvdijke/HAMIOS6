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

Valt de verbinding weg (USB los, rigctld gestopt) of lukt de eerste keer niet (radio nog uit),
dan probeert de controller het vanzelf opnieuw, met een oplopende pauze (RETRY_S). Alleen niet als
de instellingen onvolledig zijn (geen poort, geen Hamlib): dan helpt opnieuw proberen niet.
"""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, QTimer, Signal

from modules import cat_interface as _cat_mod

from .bands import BandStack, band_of


RETRY_S = (3, 5, 10, 30)            # pauze vóór elke nieuwe poging; de laatste blijft gelden


class CatController(QObject):
    freq_changed  = Signal(int)        # Hz (>0)
    mode_changed  = Signal(str)        # laatst gezette werkmode (CAT leest de mode niet terug)
    state_changed = Signal(str)        # zie module-docstring
    meters_changed = Signal(dict)      # S-meter/TX/SWR/ALC/vermogen (alleen Yaesu)
    extra_changed = Signal(dict)       # VFO B, split and the antenna port, at every poll (CatInterface.read_extra)
    _meters_thread = Signal(object)
    _extra_thread = Signal(int, object)      # with the number of the connection
    _from_thread  = Signal(object)     # brug poll-thread → GUI-thread
    _connect_done = Signal(int, bool, str)   # int: nummer van de verbinding (zie _gen)
    _poll_value   = Signal(int, object)      # poll-thread, met het nummer van de verbinding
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
        self.extra: dict = {}
        self._extra_thread.connect(self._on_extra)
        self._connect_done.connect(self._on_connected)
        self._poll_value.connect(self._on_poll_value)
        self._gen = 0                  # nummer van de huidige verbinding: late meldingen van een oude vervallen
        self._tries = 0
        self._start_signal.connect(self.start)
        self._closing = None
        self.panel_tx = False          # the FT-950 panel has the transmitter on (MOX)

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
        self._gen += 1
        gen, cat = self._gen, self._cat
        cat._cfg = self._cfg
        cat._freq_callback = lambda v: self._poll_value.emit(gen, v)
        cat._meter_callback = self._meters_thread.emit
        cat._extra_callback = lambda d: self._extra_thread.emit(gen, d)

        def work():
            if gen != self._gen:            # intussen alweer gestopt
                return
            try:
                ok, msg = cat.connect()
            except Exception as e:          # pragma: no cover - hardwarefout
                ok, msg = False, str(e)
            if gen != self._gen:            # gestopt tijdens het verbinden: niets open laten
                if ok:
                    cat.disconnect()
                return
            self._connect_done.emit(gen, ok, msg)

        threading.Thread(target=work, daemon=True, name="cat-connect").start()

    def stop(self, wait: bool = False):
        """Verbinding sluiten in een achtergrond-thread: een COM-poort die niet
        reageert (USB-driver, radio uit) mag de HUD nooit laten hangen."""
        self._gen += 1
        self._cat._freq_callback = None            # late meldingen van de oude verbinding negeren
        self._cat._meter_callback = None
        self._cat._extra_callback = None
        self.extra = {}
        cat = self._cat
        tx_off, self.panel_tx = self.panel_tx, False

        def work():
            if tx_off:                             # never leave the radio transmitting
                try:
                    cat.yaesu_send("MX0;", timeout=1.0)
                except Exception:
                    pass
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
        self._tries = 0
        old = self._cat
        self.stop()
        if getattr(cfg, "cat_enabled", False):
            # nieuwe interface: de oude sluit op de achtergrond, ook als dat even duurt
            self._cat = _cat_mod.CatInterface(cfg)
            _cat_mod.set_instance(self._cat)
            closing = getattr(self, "_closing", None)
            gen = self._gen

            def later():
                if closing is not None:
                    closing.join(timeout=5.0)     # zelfde poort: eerst de oude dicht
                if gen == self._gen:              # niet alweer gestopt of gewijzigd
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

    # ── FT-950 panel (hud/ft950_window.py) ────────────────────────────────────
    @property
    def yaesu_ready(self) -> bool:
        """Direct serial connection with the Yaesu command set (not through Hamlib or flrig)."""
        c = self._cat
        return c._kind() == "yaesu8" and c._serial is not None and c.connected

    def yaesu_query(self, cmd: str) -> str | None:
        return self._cat._yaesu_raw(cmd) if self.yaesu_ready else None

    def yaesu_send(self, cmd: str) -> bool:
        return self._cat.yaesu_send(cmd) if self.yaesu_ready else False

    def follow(self, hz: int):
        """The panel read or set the frequency: show it everywhere, without the band memory of note_tuned."""
        if hz > 0 and self._state == "online":
            self._update_freq(int(hz))

    def band_step(self, direction: int) -> bool:
        self.stack.remember(self._freq)
        return self.tune(self.stack.step(self._freq, direction))

    # ── intern ────────────────────────────────────────────────────────────────
    def _on_connected(self, gen: int, ok: bool, _msg: str):
        if gen != self._gen:
            return
        if ok:
            if self._state != "online":          # de eerste frequentie kan er al zijn
                self._set_state("connecting")
        else:
            self._set_state("lost")
            if not self._cat.setup_error:
                self._retry()

    def _on_poll_value(self, gen: int, value):
        if gen != self._gen:
            return
        self._on_poll(value)
        if value is None and self._cat.broken:
            self._retry()

    def _retry(self):
        """Over een paar tellen opnieuw verbinden, tenzij er intussen iets anders is gebeurd."""
        wait = RETRY_S[min(self._tries, len(RETRY_S) - 1)]
        self._tries += 1
        gen = self._gen
        QTimer.singleShot(int(wait * 1000), self, lambda: self.start() if gen == self._gen else None)

    def _on_poll(self, value):
        if value is None:
            self._set_state("lost")
        elif value == -1:
            self._set_state("offline")
        elif value and value > 0:
            self._tries = 0
            self._update_freq(int(value))
            self._set_state("online")

    def _on_meters(self, m):
        if isinstance(m, dict):
            self.meters = m
            self.meters_changed.emit(m)

    def _on_extra(self, gen: int, d):
        if gen == self._gen and isinstance(d, dict):
            self.extra = d
            self.extra_changed.emit(d)

    @property
    def can_antenna(self) -> bool:
        return self._cat.can_antenna()

    def _update_freq(self, hz: int):
        if hz != self._freq:
            self._freq = hz
            self.freq_changed.emit(hz)

    def _set_state(self, st: str):
        if st != self._state:
            self._state = st
            self.state_changed.emit(st)
