"""
HAMIOS 6 — de kern: databronnen, kaart, advies en meldingen op één plek.

Dit is het niet-visuele deel van het v5-hoofdvenster (mainwindow.py), los van
elke indeling. Elk HUD-scherm leest hieruit; niets wordt dubbel opgehaald.

  data_mgr   NOAA-gegevens (zon, Kp, Bz, X-ray, storm, aurora, D-RAP, meldingen)
  engine     het centrale propagatiemodel (+ ionosondes)
  map        de wereldkaart met alle lagen (StyledMapView)
  wspr       WSPR-feed rond de QTH
  verifier   model vs werkelijkheid (WSPR + PSKReporter)
  advice     uitkomst van advisor.build_advice (signaal advice_updated)
  alerts     meldingen voor de bel (AlertCenter)
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from PySide6.QtCore import QObject, QTimer, Signal, Qt

from modules import advisor as _adv
from modules import history as _history
from modules import qtime as _qtime
from modules.charts import NoaaDataManager
from modules.config import save_config
from modules.i18n import tr
from modules.propagation import ENGINE, IonosondeFeed

from . import map_styles as MS
from .map_canvas import StyledMapView


@dataclass
class Alert:
    icon: str
    text: str
    color: str
    source: str
    at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class AlertCenter(QObject):
    """Alle meldingen (bel in de bovenbalk). Nieuwste eerst, max. cfg.alert_max."""
    changed = Signal()
    added = Signal(object)          # Alert — naar de meldingenlijst

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self._cfg = cfg
        self.items: list[Alert] = []
        self.unread = 0

    def add(self, icon: str, text: str, color: str = "#ff9a1f", source: str = ""):
        # dezelfde melding binnen 10 minuten niet opnieuw
        now = datetime.now(timezone.utc)
        for a in self.items[:20]:
            if a.text == text and (now - a.at).total_seconds() < 600:
                return
        self.items.insert(0, Alert(icon, text, color, source, now))
        del self.items[max(1, int(getattr(self._cfg, "alert_max", 50))):]
        self.unread += 1
        self.added.emit(self.items[0])
        self.changed.emit()

    def bump(self):
        """Melding die elders in de lijst is gezet (NOAA, drempels): alleen tellen."""
        self.unread += 1
        self.changed.emit()

    def mark_read(self):
        if self.unread:
            self.unread = 0
            self.changed.emit()

    def clear(self):
        self.items.clear()
        self.unread = 0
        self.changed.emit()


def _dt_now():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc)


class Core(QObject):
    solar_updated       = Signal(dict)
    advice_updated      = Signal(object)     # advisor.Advice
    propagation_updated = Signal()
    qth_changed         = Signal(float, float)
    update_available    = Signal(str)        # nieuwere HAMIOS-versie op hamios.space
    _update_found       = Signal(str)
    news_available      = Signal(list)       # nieuwsberichten die nog niet in beeld waren (modules/news.py)
    news_changed        = Signal()           # archief gewijzigd (bel › Nieuws)
    _news_found         = Signal(object)
    _update_checked     = Signal(bool)
    map_style_changed   = Signal(str)
    spots_updated       = Signal(list)       # DX-spots (dicts) van het cluster
    sats_changed        = Signal()           # selectie/TLE van satellieten gewijzigd
    language_changed    = Signal(str)        # HUD-teksten volgen na een herstart
    source_status_changed = Signal(str)      # bron: laatste verversing (tijd, gelukt) gewijzigd
    source_refresh_requested = Signal(str)   # 'nu verversen' voor bronnen buiten Core (zon)
    intervals_changed   = Signal()           # verversingstijden aangepast
    eibi_updated        = Signal()           # nieuwe EiBi-lijst opgeslagen
    layer_changed       = Signal(str, bool)  # kaartlaag aan/uit (Lagen-menu)
    antenna_changed     = Signal(int)        # radio's antenna port read over CAT (0 = unknown)
    antenna_warning     = Signal(int, str)   # (hz, text): tuned frequency's band belongs on another antenna
    _antenna_read       = Signal(int, int)   # (hz, port) from the reader thread
    launches_updated    = Signal()           # lanceringen (Launch Library 2) of 'volgen' gewijzigd
    _launches_fetched   = Signal(object, bool)
    sstv_updated        = Signal()           # SSTV-uitzendingen vanuit de ruimte (ARISS)
    _sstv_fetched       = Signal(object, bool)

    def __init__(self, cfg, cat=None, parent=None):
        super().__init__(parent)
        self._update_found.connect(self._on_update_found)
        self._news_found.connect(self._on_news)
        self._update_checked.connect(lambda ok: self.mark_source("update", ok))
        self._update_seen = ""
        self.cfg = cfg
        _qtime.configure_from(cfg)                # tijden op het scherm: QTH-tijd of UTC
        self.cat = cat
        if hasattr(cat, "extra_changed"):
            cat.extra_changed.connect(self._on_cat_extra)
        self.solar: dict = {}
        self.advice = None
        self.alerts = AlertCenter(cfg, self)
        self._last_cat = tuple(getattr(cfg, k, None) for k in self._CAT_KEYS)
        self.source_status: dict[str, tuple[float, bool]] = {}   # bron → (tijd, gelukt)
        from modules import tle_sources as _TS
        _TS.set_enabled(getattr(cfg, "sat_sources", None))      # satellietbronnen aan/uit
        self._applied: dict[str, float] = {}
        self._src_timers: dict[str, QTimer] = {}
        self._last_lang = getattr(cfg, "language", "en")
        from modules import launches as _LS
        self.launches: dict = _LS.load_cache()            # meteen tonen, zonder verzoek
        self._launch_busy = False
        self._launch_sent: set = set()                    # al gemelde drempels
        _LS.due_alerts(self.launches, getattr(cfg, "launch_follow", []), getattr(cfg, "launch_follow_prov", []),
                       self._launch_sent)                 # wat al voorbij is: niet opnieuw melden
        self._launches_fetched.connect(self._on_launches)
        from modules import sstv_events as _SE
        self.sstv: dict = _SE.load_cache()                # meteen tonen, zonder verzoek
        self._sstv_busy = False
        self._sstv_passes: dict = {}                      # overkomsten per uitzending, zie sstv_passes()
        self._sstv_fetched.connect(self._on_sstv)

        # ── kaart ──────────────────────────────────────────────────────────────
        self.map = StyledMapView(self.current_map_style())
        from .weather import WeatherItem
        self.weather_items = {"clouds": WeatherItem(0.8), "precip": WeatherItem(0.85)}
        for it in self.weather_items.values():
            self.map.scene().addItem(it)
            self.map.add_under_overlay(it)           # onder nacht en grijze lijn ingebakken
        self._wx_thread = None
        self.map.detail_started.connect(self._on_detail_started)
        self.map.detail_done.connect(self._on_detail_done)
        self.map.style_changed.connect(self.map_style_changed)
        from .launch_layer import LaunchLayer
        self.launch_layer = LaunchLayer(self)            # lanceringen op de kaart (6.0.12)
        self.map.scene().addItem(self.launch_layer)
        from .meteor_layers import MskLayer, FireballLayer
        self.msk_layer = MskLayer(self)                  # live meteor scatter (6.2)
        self.map._msk_layer = self.msk_layer             # de kaart tekent de pulsringen (ring_update)
        self.fireball_layer = FireballLayer(self)        # vuurbollen, NASA CNEOS (6.2)
        for lay, attr in ((self.msk_layer, "show_msk"), (self.fireball_layer, "show_fireballs")):
            lay.setVisible(bool(getattr(cfg, attr, True)))
            self.map.scene().addItem(lay)
            self.map.add_click_layer(lay)

        # ── NOAA + model ───────────────────────────────────────────────────────
        self.data_mgr = NoaaDataManager(self)
        self.data_mgr.solar_ready.connect(ENGINE.set_solar)        # model eerst
        self.data_mgr.drap_ready.connect(ENGINE.set_drap)
        self.data_mgr.drap_ready.connect(self.map.set_drap)
        self.data_mgr.aurora_ready.connect(self.map.set_ovation)
        self.data_mgr.solar_ready.connect(self._on_solar)
        self.iono = IonosondeFeed(self)
        self.iono.stations_ready.connect(ENGINE.set_ionosondes)

        self._prop_refresh = QTimer(self)
        self._prop_refresh.setSingleShot(True)
        self._prop_refresh.setInterval(300)
        self._prop_refresh.timeout.connect(self._on_propagation)
        ENGINE.updated.connect(self._prop_refresh.start)
        self._propmap_timer = QTimer(self)
        self._propmap_timer.timeout.connect(lambda: self.refresh_propmap(force=True))
        self._propmap_sig = None

        # ── waarnemingen ───────────────────────────────────────────────────────
        from modules.wspr_feed import WSPRFeed
        from modules.verify import Verifier
        self.wspr = WSPRFeed(cfg.qth_lat, cfg.qth_lon)
        self.wspr_records: list = []
        self.wspr.data_updated.connect(self._on_wspr)
        self.verifier = Verifier()
        self.map._psk.reports_updated.connect(self._on_psk)
        self.psk_reports: list = []
        from .bands_model import SpotHistory
        import os as _os
        from modules._appdir import APP_DIR as _APP
        self.spot_history = SpotHistory(path=_os.path.join(_APP, "config", "hamios6_spot_activity.json"))
        self.dx_spots: list = []
        self.map._dx_spots.spots_updated.connect(self._on_spots)
        self._hook_source_status()

        self._advice_timer = QTimer(self)
        self._advice_timer.setSingleShot(True)
        self._advice_timer.setInterval(500)
        self._advice_timer.timeout.connect(self.rebuild_advice)

        # ── periodieke controles ───────────────────────────────────────────────
        self._timers: list[QTimer] = []
        self._every(10_000, self._check_lightning)
        self._every(10 * 60_000, self.verifier.save)
        self._every(60_000, self.rebuild_advice)          # tijdvensters schuiven
        self._every(30_000, self._check_sat_zone)
        self._sat_zone_prev: dict[str, bool] = {}
        self.sat_visible_now: list[str] = []
        self._sat_dlg = None
        self._last_lightning_alert = 0.0

    # ── opstarten / stoppen ──────────────────────────────────────────────────
    def start(self):
        from modules import cty as _cty
        _cty.ensure_loaded_async()
        threading.Thread(target=_history.prune, daemon=True).start()
        self.iono.start()
        self.wspr.start()
        self.apply_config()                       # past ook de verversingstijden toe
        QTimer.singleShot(6000, self, self._check_tle_age)
        QTimer.singleShot(8000, self, self._first_update)           # na het opstarten
        for kind, attr in (("clouds", "show_clouds"), ("precip", "show_precip")):
            if getattr(self.cfg, attr, False):
                self._show_weather(kind, True)
        QTimer.singleShot(20_000, self, self._auto_tle)                # verouderde TLE's bijwerken
        QTimer.singleShot(25_000, self, self._auto_eibi)               # verouderde EiBi-lijst bijwerken
        QTimer.singleShot(12_000, self, self._auto_launches)           # lanceringen (Sats)
        self._every(20_000, self._check_launches)                      # meldingen T-60 / T-10
        QTimer.singleShot(16_000, self, self._auto_sstv)               # SSTV vanuit de ruimte (Sats)
        self._every(60_000, self._check_sstv)                          # meldingen
        if hasattr(self.map, "download_missing_maps"):
            # v5 geeft de threads terug zonder ze te starten (de v5-splash deed dat);
            # zonder start() kwam de scherpe kaart (3840 px) er nooit
            started = set()
            for _name, th in self.map.download_missing_maps() or []:
                if id(th) not in started:
                    started.add(id(th))
                    from modules.qthreads import keep_thread_alive
                    keep_thread_alive(th)
                    th.start()

    def stop(self, wait: bool = True):
        """Alles stoppen en bewaren. wait=False (afsluiten): de downloads alleen een
        stopsignaal geven en niet wachten tot ze klaar zijn; anders kon het venster tot
        ~9 s bevriezen als er net NOAA-, ionosonde- of WSPR-gegevens binnenkwamen.
        HAMIOS6.finish() stopt het proces daarna hoe dan ook."""
        for t in self._timers:
            t.stop()
        self.verifier.save()                       # eerst bewaren
        self.spot_history.save()
        if wait:
            self.data_mgr.stop()
            self.map._lightning._worker.stop()
            self.wspr.stop()
            self.iono.stop()
            return
        try:
            self.data_mgr._timer.stop()
            th = self.data_mgr._thread
            if th is not None and th.isRunning():
                th.requestInterruption()
        except (AttributeError, RuntimeError):
            pass
        for feed in (self.wspr, self.iono):
            feed._running = False
            feed._wake.set()
        # het onweer-websocket sluiten kan even duren: niet op wachten
        threading.Thread(target=self.map._lightning._worker.stop, daemon=True, name="stop-lightning").start()

    # ── gegevensbronnen: verversingstijden, status, nu verversen ────────────
    def set_sat_source(self, key: str, on: bool):
        """Satellietbron aan/uit (Instellingen → Resources); uit = niet meer benaderen."""
        from modules import tle_sources as _TS
        d = dict(getattr(self.cfg, "sat_sources", None) or {})
        d[key] = bool(on)
        self.cfg.sat_sources = d
        _TS.set_enabled(d)
        save_config(self.cfg)

    def _src_timer(self, key: str, fn) -> QTimer:
        t = self._src_timers.get(key)
        if t is None:
            t = QTimer(self)
            t.timeout.connect(fn)
            self._src_timers[key] = t
        return t

    def apply_intervals(self, force: bool = False):
        """Verversingstijden uit de instellingen op alle bronnen zetten. Alleen wat
        veranderd is (de NOAA-ronde haalt bij elke wijziging meteen op)."""
        from . import sources as SRC
        from modules import tle_sources as _TS
        _TS.set_enabled(getattr(self.cfg, "sat_sources", None))
        c, m = self.cfg, self.map
        now = {k: SRC.minutes(c, k) for k in SRC.BY_KEY if SRC.BY_KEY[k].kind == "timed"}
        changed = {k for k, v in now.items() if force or self._applied.get(k) != v}
        if not changed:
            return
        # Qt-timers kunnen hooguit ~24 dagen; lange tijden (TLE, EiBi, cty, update)
        # controleren elk uur of de gegevens ouder zijn dan de ingestelde tijd.
        ms = lambda k: max(1000, min(int(now[k] * 60_000), 3_600_000))   # noqa: E731

        def restart(t: QTimer, k: str):
            if now[k] > 0:
                t.start(ms(k))
            else:
                t.stop()
        if "noaa" in changed:
            self.data_mgr.set_interval(int(now["noaa"]))
        if "dx" in changed:
            m._dx_spots._timer.start(ms("dx"))
        if "psk" in changed:
            m._psk._timer.start(ms("psk"))
        if "wspr" in changed:
            self.wspr._update_interval = int(now["wspr"] * 60)
        if "iono" in changed:
            self.iono.poll_s = int(now["iono"] * 60)
        if "propmap" in changed:
            restart(self._propmap_timer, "propmap")
        if "weather" in changed:
            restart(self._src_timer("weather", self.refresh_weather), "weather")
        if "update" in changed:
            restart(self._src_timer("update", self._auto_update), "update")
        if "tle" in changed:
            restart(self._src_timer("tle", self._auto_tle), "tle")          # zelf leeftijd controleren
        if "eibi" in changed:
            restart(self._src_timer("eibi", self._auto_eibi), "eibi")
        if "launches" in changed:
            restart(self._src_timer("launches", self._auto_launches), "launches")
        if "sstv" in changed:
            restart(self._src_timer("sstv", self._auto_sstv), "sstv")      # zelf leeftijd controleren
        if "msk" in changed:
            self.msk_layer.timer.start(ms("msk"))
        if "fireballs" in changed:
            restart(self.fireball_layer.timer, "fireballs")         # zelf leeftijd controleren
        if "cty" in changed:
            from modules import cty as _cty
            _cty.MAX_AGE_S = int(now["cty"] * 60)
            restart(self._src_timer("cty", self._auto_cty), "cty")
        self._applied.update({k: now[k] for k in changed})
        self.intervals_changed.emit()

    def _first_update(self):
        """Na het opstarten; staat de bron op uit, dan wordt hamios.space niet benaderd."""
        from . import sources as SRC
        if SRC.minutes(self.cfg, "update") > 0:
            self.check_update()

    def _auto_update(self):
        """Update-controle als de laatste langer geleden is dan de ingestelde tijd."""
        from . import sources as SRC
        mins = SRC.minutes(self.cfg, "update")
        last = self.source_status.get("update", (0, False))[0]
        if mins > 0 and time.time() - last >= mins * 60 - 30:
            self.check_update()

    def mark_source(self, key: str, ok: bool = True):
        self.source_status[key] = (time.time(), bool(ok))
        self.source_status_changed.emit(key)

    def refresh_source(self, key: str):
        """'Nu verversen' vanuit Instellingen → Resources."""
        m = self.map
        if key == "noaa":
            self.data_mgr.refresh()
        elif key == "dx":
            m._dx_spots._fetch()
        elif key == "psk":
            m._psk._fetch()
        elif key == "wspr":
            self.wspr._wake.set()
        elif key == "iono":
            self.iono._wake.set()
        elif key == "propmap":
            self.refresh_propmap(force=True)
            self.mark_source("propmap", True)
        elif key == "weather":
            self.refresh_weather(["clouds", "precip"])
        elif key == "update":
            self.check_update()
        elif key == "tle":
            self._auto_tle(force=True)
        elif key == "eibi":
            self._auto_eibi(force=True)
        elif key == "launches":
            self._auto_launches(force=True)
        elif key == "sstv":
            self._auto_sstv(force=True)
        elif key == "msk":
            self.msk_layer.fetch()
        elif key == "fireballs":
            self.fireball_layer.auto(force=True)
        elif key == "cty":
            self._auto_cty(force=True)
        else:
            self.source_refresh_requested.emit(key)          # b.v. zon (paneel op Ruimte)

    def _hook_source_status(self):
        """Per bron bijhouden wanneer de laatste verversing binnenkwam en of die lukte."""
        m = self.map
        from .qtutil import on
        on(self, self.data_mgr.solar_ready, lambda _d: self.mark_source("noaa", True))
        on(self, m._dx_spots.spots_updated, lambda _s: self.mark_source("dx", True))
        on(self, self.wspr.data_updated, lambda _r: self.mark_source("wspr", True))
        on(self, self.wspr.error_occurred, lambda _e: self.mark_source("wspr", False))
        on(self, self.iono.stations_ready, lambda _s: self.mark_source("iono", True))
        on(self, self.iono.error_occurred, lambda _e: self.mark_source("iono", False))
        psk = m._psk
        orig = psk._on_data

        import shiboken6
        me = self

        def on_psk(data, _o=orig):
            _o(data)
            if shiboken6.isValid(me):                    # Core kan al opgeruimd zijn (tests)
                me.mark_source("psk", data is not None)
        psk._on_data = on_psk
        on(self, m._lightning._worker.status, lambda st: self.mark_source("lightning", st == "live"))

    def _auto_tle(self, force: bool = False):
        """TLE's verversen als ze ouder zijn dan de ingestelde tijd (bronnen hebben eigen limieten)."""
        from . import sources as SRC
        from modules.layers import TleFetchThread, tle_cache_age_seconds
        mins = SRC.minutes(self.cfg, "tle")
        age = tle_cache_age_seconds()
        from modules.layers import load_tle_cache
        from modules import tle_sources as TS
        new_groups = mins > 0 and TS.extra_due(load_tle_cache() or {})   # Landsat e.d.: nog nooit opgehaald
        if not force and not new_groups and (mins <= 0 or (age is not None and age < mins * 60)):
            return
        if getattr(self, "_tle_thread", None) is not None:
            return
        t = TleFetchThread()
        from modules.qthreads import keep_thread_alive
        keep_thread_alive(t)              # mag niet met de eigenaar mee verdwijnen

        def done(cache):
            tle = {}
            for sats in (cache or {}).values():
                for row in sats:
                    if len(row) == 3:
                        tle[row[0]] = (row[1], row[2])
            if tle:
                self.map.update_tle(tle)
                self.sats_changed.emit()
            self.mark_source("tle", bool(tle))
        t.done.connect(done)
        t.finished.connect(t.deleteLater)
        t.finished.connect(lambda: setattr(self, "_tle_thread", None))
        self._tle_thread = t
        t.start()

    def _auto_eibi(self, force: bool = False):
        """EiBi-omroeplijst verversen als die ouder is dan de ingestelde tijd."""
        import os as _os
        from . import sources as SRC
        from modules import eibi_dialog as ED
        mins = SRC.minutes(self.cfg, "eibi")
        try:
            age = time.time() - _os.path.getmtime(ED._CACHE_FILE)
        except OSError:
            age = None
        if not force and (mins <= 0 or (age is not None and age < mins * 60)):
            return
        if getattr(self, "_eibi_thread", None) is not None:
            return
        t = ED._EibiDownloadThread()
        from modules.qthreads import keep_thread_alive
        keep_thread_alive(t)              # mag niet met de eigenaar mee verdwijnen
        t.done.connect(lambda _rows: (self.mark_source("eibi", True), self.eibi_updated.emit()))
        t.error.connect(lambda _e: self.mark_source("eibi", False))
        t.finished.connect(t.deleteLater)
        t.finished.connect(lambda: setattr(self, "_eibi_thread", None))
        self._eibi_thread = t
        t.start()

    # ── raketlanceringen (Launch Library 2) ─────────────────────────────────
    def _auto_launches(self, force: bool = False):
        """Lanceringen ophalen als de ingestelde tijd om is (0 = uit: nooit benaderen).
        'Nu verversen' respecteert de minimale tussentijd van de gratis API."""
        from . import sources as SRC
        from modules import launches as LS
        mins = SRC.minutes(self.cfg, "launches")
        import os as _os
        if self._launch_busy or mins <= 0 or _os.environ.get("HAMIOS_OFFLINE") == "1":   # tests: geen verbinding
            return
        if not force and not LS.is_due(self.launches, mins):
            return
        if LS.seconds_until_allowed(self.launches) > 0:
            self.mark_source("launches", not self.launches.get("error"))
            self._launch_retry()
            return
        self._launch_busy = True
        old = dict(self.launches)

        def run():
            try:
                cache, ok = LS.fetch(old)
            except Exception:                       # noqa: BLE001 — nooit de app laten vallen
                cache, ok = old, False
            self._launches_fetched.emit(cache, ok)
        threading.Thread(target=run, daemon=True, name="launches").start()

    def _on_launches(self, cache: dict, ok: bool):
        self._launch_busy = False
        self.launches = cache or {}
        self.mark_source("launches", ok)
        if not ok:
            self._launch_retry()
        self.launches_updated.emit()
        self._check_launches()

    def _launch_retry(self):
        """Na een weigering of tijdens de wachttijd: opnieuw proberen zodra het weer mag
        (niet pas bij de volgende ronde van de timer)."""
        from modules import launches as LS
        wait = LS.seconds_until_allowed(self.launches)
        if not self.launches.get("error") or not 0 < wait < 2 * 3600 or getattr(self, "_launch_retry_on", False):
            return
        self._launch_retry_on = True

        def again():
            self._launch_retry_on = False
            self._auto_launches()
        QTimer.singleShot(int(wait * 1000) + 2000, self, again)

    def follow_launch(self, launch_id: str = "", provider: str = "", on: bool = True):
        """Een lancering of een hele aanbieder volgen (meldingen) of niet meer."""
        c = self.cfg
        for attr, val in (("launch_follow", launch_id), ("launch_follow_prov", provider)):
            if not val:
                continue
            cur = [x for x in (getattr(c, attr, None) or []) if x != val]
            if on:
                cur.append(val)
            setattr(c, attr, cur)
        save_config(c)
        self.launches_updated.emit()

    def _check_launches(self):
        from modules import launches as LS
        from .strings import t
        c = self.cfg
        for kind, x, mins in LS.due_alerts(self.launches, getattr(c, "launch_follow", []),
                                          getattr(c, "launch_follow_prov", []), self._launch_sent):
            name = f"{x.get('rocket', '')} · {x.get('mission', '')}"
            if kind == "liftoff":                      # T-0: ook op de kaart (pulserende ring)
                self.alerts.add("🚀", t("launch.alert_liftoff", name=name, prov=x.get("provider", "")),
                                "#FF7A3C", t("launch.source"))
                if getattr(c, "sat_zone_ping", True):
                    from modules.sound import play_sat_enter
                    threading.Thread(target=play_sat_enter, daemon=True).start()
                self.launch_layer.refresh()
            elif kind == "soon":
                self.alerts.add("🚀", t("launch.alert_soon", name=name, n=mins,
                                       prov=x.get("provider", "")), "#FFB74D", t("launch.source"))
            else:
                good = x.get("status") in LS.DONE_OK
                self.alerts.add("🚀", t("launch.alert_ok" if good else "launch.alert_fail", name=name),
                                "#7CFC9A" if good else "#FF5C5C", t("launch.source"))

    # ── SSTV vanuit de ruimte (ARISS) ───────────────────────────────────────
    def _auto_sstv(self, force: bool = False):
        """Aankondigingen ophalen als de ingestelde tijd om is (0 = uit: nooit benaderen)."""
        from . import sources as SRC
        from modules import sstv_events as SE
        import os as _os
        mins = SRC.minutes(self.cfg, "sstv")
        if self._sstv_busy or mins <= 0 or _os.environ.get("HAMIOS_OFFLINE") == "1":
            return
        if not (SE.may_fetch(self.sstv) if force else SE.is_due(self.sstv, mins)):
            if force:
                self.mark_source("sstv", not self.sstv.get("error"))
            return
        self._sstv_busy = True
        old = dict(self.sstv)

        def run():
            try:
                cache, ok = SE.fetch(old)
            except Exception:                       # noqa: BLE001 — nooit de app laten vallen
                cache, ok = old, False
            self._sstv_fetched.emit(cache, ok)
        threading.Thread(target=run, daemon=True, name="sstv-events").start()

    def _on_sstv(self, cache: dict, ok: bool):
        self._sstv_busy = False
        self.sstv = {**(cache or {}), "sent": list(self.sstv.get("sent") or [])}   # meldingen van tijdens het ophalen
        self._sstv_passes.clear()
        self.mark_source("sstv", ok)
        self.sstv_updated.emit()
        self._check_sstv()

    def sstv_passes(self, ev: dict) -> list:
        """Eerstvolgende overkomsten tijdens deze uitzending; hooguit elke 10 minuten opnieuw berekend,
        en meteen als de QTH of de baangegevens veranderen."""
        from modules import sstv_events as SE
        sat = self.map._sat_layer
        with sat._lock:
            tle = SE.find_tle(sat._tle, ev["norad"])
        sig = (int(time.time() // 600), tle, self.cfg.qth_lat, self.cfg.qth_lon, ev["end"])
        k = SE.key(ev)
        if self._sstv_passes.get(k, (None,))[0] != sig:
            self._sstv_passes[k] = (sig, SE.passes(ev, tle, self.cfg.qth_lat, self.cfg.qth_lon))
        return self._sstv_passes[k][1]

    def sstv_over_qth(self, ev: dict) -> bool | None:
        """Does this transmission pass over the QTH? None: no orbit data yet (see sstv_events.over_qth)."""
        from modules import sstv_events as SE
        sat = self.map._sat_layer
        with sat._lock:
            tle = SE.find_tle(sat._tle, ev["norad"])
        st = SE.state(ev, _dt_now())
        sig = (int(time.time() // 600) if st == "now" else st, tle, self.cfg.qth_lat, self.cfg.qth_lon, ev["end"])
        k = SE.key(ev) + "|qth"
        if self._sstv_passes.get(k, (None,))[0] != sig:
            self._sstv_passes[k] = (sig, SE.over_qth(ev, tle, self.cfg.qth_lat, self.cfg.qth_lon))
        return self._sstv_passes[k][1]

    def _check_sstv(self):
        """Meldingen: een dag vooraf, bij het begin en 10 minuten voor elke overkomst."""
        from . import sources as SRC
        from modules import qtime as QT, sstv_events as SE
        from modules.sat_passes import compass
        from .strings import t
        if not getattr(self.cfg, "sstv_alerts", True) or SRC.minutes(self.cfg, "sstv") <= 0:
            return
        evs = [e for e in SE.events(self.sstv)
               if SE.state(e, _dt_now()) != "past" and self.sstv_over_qth(e) is not False]
        if not evs:
            return
        sent = self.sstv.setdefault("sent", [])
        n = len(sent)
        new = SE.due_alerts(evs, {SE.key(e): self.sstv_passes(e) for e in evs}, sent)
        for kind, ev, x in new:
            what = f"{ev['mhz']:.3f} MHz" + (f" · {ev['mode']}" if ev["mode"] else "")
            if kind == "pass":
                mins = max(1, round((x.aos - _dt_now()).total_seconds() / 60))
                txt = t("sstv.alert_pass", sat=ev["sat"], n=mins, el=f"{x.max_el:.0f}",
                        dir=f"{compass(x.az_aos)} → {compass(x.az_los)}", what=what)
            else:
                txt = t("sstv.alert_" + kind, sat=ev["sat"], at=f"{QT.local(x):%a %d %b %H:%M} {QT.zone_label(x)}",
                        what=what)
            self.alerts.add("🖼", txt, "#4FC3F7", t("sstv.source"))
        if new and getattr(self.cfg, "sat_zone_ping", True):
            from modules.sound import play_sat_enter
            threading.Thread(target=play_sat_enter, daemon=True).start()
        if len(sent) != n or new:
            SE.save_cache(self.sstv)

    def _auto_cty(self, force: bool = False):
        from modules import cty as _cty
        if force:
            old, _cty.MAX_AGE_S = _cty.MAX_AGE_S, 0
        try:
            _cty.ensure_loaded_async(on_ready=lambda *_a: self.mark_source("cty", True))
        finally:
            if force:
                _cty.MAX_AGE_S = old

    def _every(self, ms: int, fn):
        t = QTimer(self)
        t.timeout.connect(fn)
        t.start(ms)
        self._timers.append(t)

    # ── kaartstijl ───────────────────────────────────────────────────────────
    def current_map_style(self) -> str:
        return MS.resolve(getattr(self.cfg, "map_style", "classic"))

    def set_map_style(self, style: str):
        self.cfg.map_style = style
        save_config(self.cfg)
        self.map.set_style(self.current_map_style())

    # ── config op de kaart (= v5 _apply_config) ──────────────────────────────
    def apply_config(self):
        c, m = self.cfg, self.map
        _qtime.configure_from(c)
        self.set_qth(c.qth_lat, c.qth_lon)
        m.set_overlay_font_size(c.overlay_font_size)
        if hasattr(m, "set_hover_info"):
            m.set_hover_info(getattr(c, "map_hover_info", True))
        if hasattr(m, "set_detail_enabled"):
            m.set_detail_enabled(getattr(c, "map_detail", True))
        if hasattr(m, "set_coast_visible"):
            m.set_coast_visible(getattr(c, "show_coast", True))
        if hasattr(m, "set_borders_visible"):
            m.set_borders_visible(getattr(c, "show_borders", True))
        if hasattr(m, "set_path_visible"):
            m.set_path_visible(getattr(c, "show_path", True))
        m.set_maidenhead_font_size(getattr(c, "maidenhead_font_size", 9))
        m.set_grat_step(getattr(c, "grat_step", 30))
        if hasattr(m, "set_grat_sub"):
            m.set_grat_sub(getattr(c, "grat_sub", 0))
            m.set_grat_style(getattr(c, "grat_color", "#5078AA"), getattr(c, "grat_width", 1.0),
                             getattr(c, "grat_sub_width", 0.6), getattr(c, "grat_opacity", 70))
        m.set_sun_size(getattr(c, "sun_icon_px", 24))
        m.set_moon_size(getattr(c, "moon_icon_px", 20))
        m.set_sat_font_size(getattr(c, "sat_font_size", 9))
        m.set_satellite_path_width(getattr(c, "sat_path_width", 1.2))
        m.set_dx_map_font_size(getattr(c, "dx_map_font_size", 9))
        m.set_lightning_fade(c.lightning_fade)
        m.set_lightning_enabled(c.show_lightning)
        m.set_lightning_visible(getattr(c, "lightning_overlay_visible", False))
        m.set_lightning_font_size(getattr(c, "lightning_font_size", 9))
        self._apply_lightning_zones()
        m._lightning.set_cfg(c)
        m._lightning.set_anim_scale(getattr(c, "lightning_anim_scale", 2.0))
        m._lightning._timer.setInterval(max(100, int(getattr(c, "lightning_rate", 500))))
        m.set_dx_spots_visible(c.show_dx_spots)
        m._dx_spots.set_continent_filter(getattr(c, "dx_own_continent", False),
                                         c.qth_lat, c.qth_lon)
        m._dx_spots.set_line_style(getattr(c, "dx_line_width", 1.2), getattr(c, "dx_line_opacity", 60) / 100,
                                   getattr(c, "dx_line_anim", False), getattr(c, "dx_lines", "all"),
                                   getattr(c, "dx_line_age", 15))
        m._night.setVisible(c.show_night)
        m.set_satellite_hours(getattr(c, "sat_back_h", 1), getattr(c, "sat_fwd_h", 12))
        m.set_satellite_visible(getattr(c, "sat_visible", False))
        if c.sat_selected:
            from modules.sat_colors import assign as _assign_colors
            c.sat_colors = _assign_colors(c.sat_selected, getattr(c, "sat_colors", {}))
            m.set_satellite_colors(c.sat_colors)          # vóór de selectie: meteen de goede kleur
            m.set_satellite_selection(set(c.sat_selected))
            m.set_satellite_paths(set(c.sat_path))
            m.set_satellite_footprints(set(getattr(c, "sat_fp", [])))
        m.set_grayline_visible(c.show_grayline)
        m.set_aurora_visible(c.show_aurora)
        m.set_sun_visible(c.show_sun)
        m.set_moon_visible(c.show_moon)
        m.set_graticule_visible(bool(getattr(c, "show_grat", True)))
        m.set_locator_visible(getattr(c, "show_locator", False))
        m._psk.setVisible(getattr(c, "show_psk", False))
        m.set_callsign_overlay_visible(getattr(c, "show_callsign_overlay", False))
        m.set_callsign_overlay_font_size(getattr(c, "callsign_overlay_font_size", 9))
        m.set_drap_visible(getattr(c, "show_drap", False))
        m.set_propmap_visible(getattr(c, "show_propmap", False))
        m.set_style(self.current_map_style())
        self.refresh_propmap()

    # Kaart en Sats delen één kaart, maar elk scherm heeft zijn eigen lagen
    LAYER_ATTRS = ("show_night", "show_grayline", "show_aurora", "show_drap", "show_sun", "show_moon",
                   "show_locator", "show_callsign_overlay", "show_dx_spots", "show_psk", "sat_visible",
                   "lightning_overlay_visible", "show_propmap", "show_clouds", "show_precip", "show_coast",
                   "show_lightning_alert_zone", "show_lightning_warn_zone", "show_msk", "show_fireballs",
                   "show_path", "show_borders")

    def _profile_snapshot(self) -> dict:
        c = self.cfg
        d = {a: bool(getattr(c, a, False)) for a in self.LAYER_ATTRS}
        d["map_style"] = getattr(c, "map_style", "classic")          # stijl ook per scherm
        return d

    def use_layer_profile(self, name: str):
        """Lagen en kaartstijl van scherm `name` op de kaart zetten; die van het vorige
        scherm bewaren."""
        c = self.cfg
        cur = getattr(c, "layer_profile_active", "map") or "map"
        profs = dict(getattr(c, "layer_profiles", {}) or {})
        profs[cur] = self._profile_snapshot()
        if name == cur:
            c.layer_profiles = profs
            return
        target = profs.get(name)
        if target is None:                          # eerste keer: kopie, Sats met satellieten aan
            target = dict(profs[cur])
            if name == "sats":
                target["sat_visible"] = True
        for a in self.LAYER_ATTRS:
            want = bool(target.get(a, getattr(c, a, False)))
            if bool(getattr(c, a, False)) != want:
                self.set_layer(a, want)
        style = target.get("map_style", getattr(c, "map_style", "classic"))
        if style != getattr(c, "map_style", "classic"):
            c.map_style = style
            self.map.set_style(self.current_map_style())
        profs[name] = self._profile_snapshot()
        c.layer_profiles = profs
        c.layer_profile_active = name
        save_config(c)

    def set_layer(self, attr: str, on: bool):
        """Eén kaartlaag aan/uit (lagen-menu); bewaart de keuze."""
        c, m = self.cfg, self.map
        setattr(c, attr, on)
        apply = {
            "show_night":    lambda: m._night.setVisible(on),
            "show_grayline": lambda: m.set_grayline_visible(on),
            "show_aurora":   lambda: m.set_aurora_visible(on),
            "show_sun":      lambda: m.set_sun_visible(on),
            "show_moon":     lambda: m.set_moon_visible(on),
            "show_dx_spots": lambda: m.set_dx_spots_visible(on),
            "sat_visible":   lambda: m.set_satellite_visible(on),
            "show_locator":  lambda: m.set_locator_visible(on),
            "show_psk":      lambda: m._psk.setVisible(on),
            "show_msk":      lambda: (self.msk_layer.setVisible(on), self.msk_layer._tick()),
            "show_fireballs": lambda: self.fireball_layer.setVisible(on),
            "show_callsign_overlay": lambda: m.set_callsign_overlay_visible(on),
            "show_drap":     lambda: m.set_drap_visible(on),
            "show_propmap":  lambda: (m.set_propmap_visible(on), self.refresh_propmap()),
            "show_coast":    lambda: m.set_coast_visible(on),
            "show_borders":  lambda: m.set_borders_visible(on) if hasattr(m, "set_borders_visible") else None,
            "show_path":     lambda: m.set_path_visible(on),
            "show_clouds":   lambda: self._show_weather("clouds", on),
            "show_precip":   lambda: self._show_weather("precip", on),
            "lightning_overlay_visible": lambda: m.set_lightning_visible(on),
            "show_lightning_alert_zone": self._apply_lightning_zones,
            "show_lightning_warn_zone":  self._apply_lightning_zones,
        }.get(attr)
        if apply:
            apply()
        save_config(c)
        self.layer_changed.emit(attr, bool(on))

    def _apply_lightning_zones(self):
        """Alarm- (rood) en waarschuwingszone (oranje) rond de QTH: elk apart aan/uit
        (Lagen), met een straal > 0 (Instellingen → Bliksem). Los van de Blitzortung-feed."""
        c, m = self.cfg, self.map
        # Eén straal voor de alarmzone: het veld in Instellingen (lightning_radius);
        # het oude v5-veld lightning_beep_r liep daar soms los van (bleef 0)
        alert = int(getattr(c, "lightning_radius", 0) or 0)
        c.lightning_beep_r = alert
        warn = int(getattr(c, "lightning_warn_radius", 0) or 0)
        m.set_lightning_radius(alert if getattr(c, "show_lightning_alert_zone", False) else 0)
        m.set_lightning_beep_radius(warn if getattr(c, "show_lightning_warn_zone", True) else 0)

    def set_propmap_band(self, band: str):
        self.cfg.propmap_band = band
        self.refresh_propmap()
        save_config(self.cfg)

    # ── QTH ──────────────────────────────────────────────────────────────────
    def set_qth(self, lat: float, lon: float):
        _qtime.configure(lat, lon)
        self.map.set_qth(lat, lon)
        self.map._sat_layer.set_qth(lat, lon)
        self.wspr.set_qth(lat, lon)
        QTimer.singleShot(0, self, self.refresh_propmap)
        self.qth_changed.emit(lat, lon)

    def refresh_propmap(self, force: bool = False):
        c = self.cfg
        if not (getattr(c, "show_propmap", False) or getattr(c, "console_propmap", False)):
            self._propmap_sig = None
            return
        from modules.panels5 import _station_snr
        band, snr = getattr(c, "propmap_band", "20m"), _station_snr(c)
        sig = (band, round(c.qth_lat, 3), round(c.qth_lon, 3), snr)
        if not force and sig == self._propmap_sig:
            return
        self._propmap_sig = sig
        self.map.update_propmap(band, snr)

    # ── afstemmen ────────────────────────────────────────────────────────────
    def tune(self, hz: int, mode: str | None = None) -> tuple[bool | None, str]:
        """Afstemmen via CAT. None = geen radio verbonden (geen foutmelding)."""
        from modules import cat_interface as _cat_mod
        from modules.panels5 import _cat_send
        cat = _cat_mod.get_instance()
        if cat is None or not getattr(cat, "connected", False):
            return None, ""
        ok, msg = _cat_send(int(hz), mode)
        if ok and self.cat is not None:
            self.cat.note_tuned(int(hz), mode)
        if ok:
            from .listen_common import set_tuned
            set_tuned(int(hz))                     # every Tune button of this frequency turns green
            self.check_antenna(int(hz))
        return ok, msg

    # ── antenna port per band (Settings › CAT): a warning, never a switch ──
    antenna: int = 0                               # last port read from the radio (0 = unknown)

    def check_antenna(self, hz: int, delay_ms: int = 500):
        """Read the radio's antenna port a moment after tuning (a band change may switch it)."""
        from PySide6.QtCore import QTimer
        QTimer.singleShot(delay_ms, lambda: self.read_antenna(hz))

    def read_antenna(self, hz: int = 0):
        from modules import cat_interface as _cat_mod
        cat = _cat_mod.get_instance()
        if cat is None or not getattr(cat, "connected", False):
            return
        if not getattr(self, "_ant_wired", False):
            self._antenna_read.connect(self._on_antenna_read)
            self._ant_wired = True

        def work():
            try:
                port = cat.get_antenna() or 0
            except Exception:
                port = 0
            self._antenna_read.emit(int(hz), int(port))
        threading.Thread(target=work, daemon=True).start()

    def set_antenna(self, port: int) -> tuple[bool, str]:
        from modules import cat_interface as _cat_mod
        cat = _cat_mod.get_instance()
        if cat is None or not getattr(cat, "connected", False):
            return False, ""
        ok, msg = cat.set_antenna(int(port))
        if ok:
            self.antenna = int(port)
            self.antenna_changed.emit(self.antenna)
        return ok, msg

    def _on_cat_extra(self, d: dict):
        """Port read with every poll: follows the switch on the radio itself (never switches)."""
        port = d.get("antenna") or 0
        if port and port != self.antenna:
            self.antenna = port
            self.antenna_changed.emit(port)

    def antenna_text(self, hz: int) -> str:
        """Warning text when the radio's known port does not match the band of hz; '' when fine."""
        from modules import antenna_map as AM
        from .strings import t as _t
        bad = AM.mismatch(self.cfg, hz, self.antenna)
        if not bad:
            return ""
        if AM.for_freq(self.cfg, hz):
            return _t("ant.warn_freq", want=bad[1], have=self.antenna)
        return _t("ant.warn", band=bad[0], want=bad[1], have=self.antenna)

    def _on_antenna_read(self, hz: int, port: int):
        if port:
            self.antenna = port
        from modules import antenna_map as AM
        own = AM.for_freq(self.cfg, hz) if hz else None
        if own and port and own != port:                 # a port saved for this frequency: switch to it
            ok, _msg = self.set_antenna(own)
            if ok:
                return
        self.antenna_changed.emit(port)
        if hz and port:
            txt = self.antenna_text(hz)
            if txt:
                self.antenna_warning.emit(hz, txt)

    def snr_db(self) -> float:
        from modules.panels5 import _station_snr
        return float(_station_snr(self.cfg))

    def show_rec(self, rec) -> tuple[bool | None, str]:
        """Aanbeveling gekozen: pad op de kaart, en afstemmen als CAT verbonden is."""
        from modules.advice_panel import _region
        label = f"{rec.band} → {_region(rec.region)} · {rec.dist_km:,} km".replace(",", ".")
        from modules.band_colors import band_color
        self.map.show_path(float(rec.lat), float(rec.lon), label, band_color(rec.band))
        return self.tune(int(round(rec.freq_khz * 1000)), rec.mode)

    # ── data-afhandeling ─────────────────────────────────────────────────────
    def _on_solar(self, d: dict):
        self.solar = dict(d)
        try:
            k = float(str(d.get("k_index", "2")).replace("—", "2") or "2")
        except ValueError:
            k = 2.0
        self.map.set_k_index(k)
        try:
            from modules.panels5 import _prop_now
            band_pct = dict(_prop_now(self.cfg).band_pct)
            threading.Thread(target=_history.append, args=(band_pct, d), daemon=True).start()
        except Exception:
            pass
        self.solar_updated.emit(self.solar)
        self._advice_soon()

    def _on_wspr(self, recs: list):
        self.wspr_records = list(recs)
        from modules.panels5 import _station_snr
        self.verifier.add_wspr(recs, (self.cfg.qth_lat, self.cfg.qth_lon), _station_snr(self.cfg))
        self._advice_soon()

    def _on_psk(self, reps: list):
        self.psk_reports = list(reps)
        from modules.panels5 import _station_snr
        self.verifier.add_psk(reps, (self.cfg.qth_lat, self.cfg.qth_lon), _station_snr(self.cfg))
        self._advice_soon()

    def _on_spots(self, spots: list):
        self.dx_spots = list(spots)
        self.spot_history.add(spots)
        self.spots_updated.emit(self.dx_spots)
        self._advice_soon()

    def _on_propagation(self):
        self.refresh_propmap(force=True)
        self.propagation_updated.emit()
        self._advice_soon()

    def _advice_soon(self):
        self._advice_timer.start()

    def rebuild_advice(self):
        c = self.cfg
        from modules.panels5 import _station_snr
        k_alert = float(getattr(c, "k_alert", 4)) if getattr(c, "k_alert_en", True) else 99
        try:
            adv = _adv.build_advice((c.qth_lat, c.qth_lon), self.solar, snr_db=_station_snr(c),
                                    cfg_mode=getattr(c, "mode", "SSB"), wspr=self.wspr_records,
                                    dx=list(getattr(self.map._dx_spots, "_raw_spots", []) or []),
                                    psk=self.psk_reports, k_alert=k_alert)
        except Exception as e:          # het advies mag de app nooit laten vallen
            print(f"advies mislukt: {e}")
            return
        old = self.advice
        self.advice = adv
        self._forward_events(old, adv)
        self.advice_updated.emit(adv)

    def _forward_events(self, old, new):
        """Nieuwe rood/oranje gebeurtenissen (flare, storm, Es …) naar de bel."""
        seen = set()
        if old is not None:
            seen = {(e.key, tuple(sorted(e.params.items()))) for e in old.events}
        colors = {"red": "#ff8a8a", "amber": "#ffd08a", "green": "#6fe3a1", "info": "#9be7ff"}
        for e in new.events:
            sig = (e.key, tuple(sorted(e.params.items())))
            if sig in seen or e.level not in ("red", "amber"):
                continue
            params = dict(e.params)
            if "sid" in params:
                params["name"] = tr(f"meteor.{params['sid']}")
            self.alerts.add(e.icon, tr(e.key, **params), colors[e.level], tr("alert.prop_changed"))

    # ── bliksem dichtbij (= v5 _check_lightning_proximity) ───────────────────
    def lightning_summary(self) -> dict:
        kms = [km for *_, km in self.map._lightning.strikes_km() if km is not None]
        near = [k for k in kms if k <= 2000]
        return {"count_2000": len(near), "nearest": min(kms) if kms else None,
                "enabled": bool(getattr(self.cfg, "show_lightning", False))}

    def _check_lightning(self):
        radius = int(getattr(self.cfg, "lightning_radius", 0))
        if radius <= 0:
            return
        s = self.lightning_summary()
        if s["nearest"] is not None and s["nearest"] <= radius:
            now = time.time()
            if now - self._last_lightning_alert > 60:
                self._last_lightning_alert = now
                self.alerts.add("⚡", tr("alert.lightning_msg", km=s["nearest"]), "#ff8a8a",
                                tr("alert.lightning_det", radius=radius))

    # ── satellieten ──────────────────────────────────────────────────────────
    def sat_source(self):
        """(TLE's van de gevolgde satellieten, QTH) — voor passen en Doppler."""
        sat = self.map._sat_layer
        with sat._lock:
            tles = {n: sat._tle[n] for n in sat._selected if n in sat._tle}
        return tles, self.cfg.qth_lat, self.cfg.qth_lon

    # ── satellieten: zone-ping en TLE-leeftijd (overgenomen uit v5) ─────────────
    def _check_sat_zone(self):
        import math
        from modules.layers import _qth_in_footprint
        from modules.sat_passes import sat_elevation as _sat_elevation
        from modules.sound import play_sat_enter, play_sat_exit
        R = 6371.0
        sat = self.map._sat_layer
        with sat._lock:
            pos = dict(sat._positions)
            ql, qn = sat._qth_lat, sat._qth_lon
        visible = []
        for name, (lat, lon, alt) in pos.items():
            if alt <= 0:
                continue
            rho = math.degrees(math.acos(min(1.0, R / (R + alt))))
            in_zone = _qth_in_footprint(lat, lon, rho, ql, qn)
            short = name.split("(")[0].strip()[:20]
            if in_zone:
                visible.append(f"{short} ({_sat_elevation(lat, lon, alt, ql, qn, R):.0f}°)")
            was = self._sat_zone_prev.get(name)
            self._sat_zone_prev[name] = in_zone
            if was is None or was == in_zone:
                continue
            key = "alerts.sat.enter" if in_zone else "alerts.sat.exit"
            self.alerts.add("🛰", tr(key, name=short), "#4FC3F7" if in_zone else "#7080A0",
                            tr("alert.sat_zone"))
            if getattr(self.cfg, "sat_zone_ping", True):
                fn = play_sat_enter if in_zone else play_sat_exit
                threading.Thread(target=fn, daemon=True).start()
        self.sat_visible_now = visible

    def _check_tle_age(self):
        from modules.layers import tle_cache_is_stale, tle_cache_age_seconds, format_tle_age
        if getattr(self.cfg, "sat_selected", None) and tle_cache_is_stale():
            self.alerts.add("🛰", tr("alert.tle_stale", age=format_tle_age(tle_cache_age_seconds() or 0)),
                            "#FFA726", tr("alert.tle_stale_detail"))

    def on_sat_pass_soon(self, name: str, minutes: int, max_el: float, direction: str):
        self.alerts.add("🛰", tr("alerts.sat.pass", name=name, n=minutes, el=f"{max_el:.0f}",
                                 dir=direction), "#4FC3F7", tr("alert.sat_pass"))
        if getattr(self.cfg, "sat_zone_ping", True):
            from modules.sound import play_sat_enter
            threading.Thread(target=play_sat_enter, daemon=True).start()

    # ── weerlagen (bewolking, neerslag) ──────────────────────────────────────
    def _show_weather(self, kind: str, on: bool):
        it = self.weather_items[kind]
        it.setVisible(on)
        if on and not it.has_image():
            self.refresh_weather([kind])                 # eerste keer: meteen ophalen

    def refresh_weather(self, kinds: list | None = None):
        """Zichtbare weerlagen opnieuw ophalen (in de achtergrond)."""
        if kinds is None:
            kinds = [k for k, a in (("clouds", "show_clouds"), ("precip", "show_precip"))
                     if getattr(self.cfg, a, False)]
        if not kinds:
            return
        if self._wx_thread is not None:
            try:
                if self._wx_thread.isRunning():
                    QTimer.singleShot(5000, self, lambda k=list(kinds): self.refresh_weather(k))
                    return
            except RuntimeError:
                pass
        from .weather import WeatherFetch
        t = WeatherFetch(kinds)
        from modules.qthreads import keep_thread_alive
        keep_thread_alive(t)              # mag niet met de eigenaar mee verdwijnen
        t.done.connect(self._on_weather)
        t.failed.connect(lambda _k, _e: self.mark_source("weather", False))
        t.finished.connect(t.deleteLater)
        t.finished.connect(lambda: setattr(self, "_wx_thread", None))
        self._wx_thread = t
        t.start()

    def _on_weather(self, kind: str, img, stamp: int):
        self.weather_items[kind].set_image(img, stamp)
        self.mark_source("weather", True)

    def _on_detail_started(self, style: str, nbytes: int):
        from .strings import t
        text = t("detail.started", mb=f"{nbytes / 1e6:.0f}") if nbytes else t("detail.started_local")
        self.alerts.add("🗺", text, "#4FC3F7", t("detail.source"))

    def _on_detail_done(self, style: str, ok: bool):
        from .strings import t
        self.alerts.add("🗺", t("detail.ready" if ok else "detail.failed"),
                        "#3ddc84" if ok else "#ff8a8a", t("detail.source"))

    def check_update(self):
        """Nieuwere versie op hamios.space? → update_available + één melding (bel)."""
        from modules import version as V
        if not V.update_check_enabled():
            return

        def run():
            pub = V.fetch_published_version()
            new = V.newer_version(pub) if pub else ""
            self._update_checked.emit(bool(pub))
            if new:
                self._update_found.emit(new)
            from modules import news
            items = news.fetch()
            if items is not None:
                self._news_found.emit(items)
        threading.Thread(target=run, daemon=True, name="update-check").start()

    def _on_update_found(self, new: str):
        self.update_available.emit(new)
        if new != getattr(self, "_update_seen", ""):
            self._update_seen = new
            from .strings import t
            self.alerts.add("⬆", t("update.alert", v=new), "#3ddc84", t("update.source"))

    def _on_news(self, items: list):
        """Berichten van hamios.space: alleen wat nog niet in beeld is geweest."""
        self.news_available.emit([n for n in items if n.id not in self.cfg.news_seen])

    def news_shown(self, n):
        """Eén keer in beeld geweest: niet meer tonen, wel terug te lezen (bel › Nieuws)."""
        if n.id in self.cfg.news_seen:
            return
        from modules import news
        news.remember(n)
        self.cfg.news_seen = (list(self.cfg.news_seen) + [n.id])[-100:]
        save_config(self.cfg)
        self.news_changed.emit()

    def forget_news(self, news_id: str):
        from modules import news
        news.forget(news_id)
        self.news_changed.emit()

    def set_sat_hours(self, back_h: int, fwd_h: int):
        """Lengte van de satellietbaan: uren terug (verleden) en vooruit (toekomst)."""
        c = self.cfg
        c.sat_back_h, c.sat_fwd_h = max(0, int(back_h)), max(0, int(fwd_h))
        self.map.set_satellite_hours(c.sat_back_h, c.sat_fwd_h)
        save_config(c)

    def set_sat_orbits(self, on: bool):
        """Baan tekenen voor alle gekozen satellieten (aan) of voor geen enkele (uit)."""
        c = self.cfg
        c.sat_path = list(c.sat_selected) if on else []
        self.map.set_satellite_paths(set(c.sat_path))
        save_config(c)
        self.sats_changed.emit()

    def open_sat_dialog(self, parent=None):
        """De v5-satellietbeheerder (TLE-bronnen, selectie, banen, footprints)."""
        from modules.sat_dialog import SatelliteDialog
        if self._sat_dlg is not None:
            return                                   # staat al open als sheet
        c, m = self.cfg, self.map
        dlg = SatelliteDialog(c.sat_selected, c.sat_path, getattr(c, "sat_fp", []),
                              getattr(c, "sat_back_h", 1), getattr(c, "sat_fwd_h", 2),
                              filter_sel=getattr(c, "sat_filter_sel", False), cfg=c, parent=parent)

        def on_selection(selected, path, fp, back_h, fwd_h):
            c.sat_selected, c.sat_path, c.sat_fp = selected, path, fp
            c.sat_back_h, c.sat_fwd_h = back_h, fwd_h
            save_config(c)
            m.set_satellite_selection(set(selected))
            m.set_satellite_paths(set(path))
            m.set_satellite_footprints(set(fp))
            m.set_satellite_hours(back_h, fwd_h)
            self.sats_changed.emit()

        def on_hours(back_h, fwd_h):
            c.sat_back_h, c.sat_fwd_h = back_h, fwd_h
            m.set_satellite_hours(back_h, fwd_h)
            save_config(c)

        def load_tle_now():
            tle = {}
            for sats in dlg.tle_data.values():
                for row in sats:
                    if len(row) == 3:
                        tle[row[0]] = (row[1], row[2])
            if tle:
                m.update_tle(tle)
                self.sats_changed.emit()

        dlg.selection_changed.connect(on_selection)
        dlg.hours_changed.connect(on_hours)
        dlg.live_pos_changed.connect(m.set_satellite_selection)
        dlg.live_path_changed.connect(m.set_satellite_paths)
        dlg.live_fp_changed.connect(m.set_satellite_footprints)

        def on_colors(colors):
            c.sat_colors = dict(colors)
            m.set_satellite_colors(c.sat_colors)
        dlg.live_colors_changed.connect(on_colors)
        m.set_satellite_colors(dict(dlg._colors))         # nieuw toegewezen kleuren meteen
        dlg.accepted.connect(load_tle_now)
        dlg.tle_updated.connect(load_tle_now)
        QTimer.singleShot(200, load_tle_now)
        dlg.destroyed.connect(lambda *_: setattr(self, "_sat_dlg", None))
        self._sat_dlg = dlg
        if parent is None:                           # geen HUD-venster (tests): los venster
            dlg.setWindowFlag(Qt.WindowType.Window, True)
            dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
            dlg.show()
            return
        from .sheet import open_sheet
        from .strings import t
        open_sheet(parent, dlg, t("sats.manage"), size=(760, 860))

    # ── instellingen (v5-instellingenvenster) ───────────────────────────────
    _CAT_KEYS = ("cat_enabled", "cat_port", "cat_baud", "cat_databits", "cat_parity", "cat_stopbits",
                 "cat_rtscts", "cat_dtr", "cat_rts", "cat_radio_type", "cat_civ_addr",
                 "cat_hamlib_model", "cat_rigctld_path")

    def apply_settings(self, new_cfg):
        """Het v5-venster geeft (mogelijk) een nieuw config-object door: neem de
        waarden over in het gedeelde object, zodat elk scherm ze ziet."""
        from dataclasses import fields
        from modules.i18n import set_language
        c = self.cfg
        if new_cfg is not c:
            for f in fields(c):
                if hasattr(new_cfg, f.name):
                    setattr(c, f.name, getattr(new_cfg, f.name))
        lang = getattr(c, "language", "en")
        if lang != self._last_lang:              # alleen als de instelling zelf wijzigt
            self._last_lang = lang
            set_language(lang)
            self.language_changed.emit(lang)
        self.apply_config()
        self.apply_intervals()
        cat_now = tuple(getattr(c, k, None) for k in self._CAT_KEYS)
        if self.cat is not None and cat_now != getattr(self, "_last_cat", cat_now):
            self.cat.apply_config(c)
        self._last_cat = cat_now
        self._advice_soon()
