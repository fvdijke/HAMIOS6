"""
HAMIOS 6 — opstartscherm (zoals de goedgekeurde mock-up).

Links het merk, de versie en een begroeting met callsign en locator; rechts
de opstartstappen die live meelopen met wat de kern echt doet:

  instellingen en kaart · DXCC-database · NOAA · ionosondes ·
  DX-cluster en WSPR · radio (CAT) · satellieten (TLE)

Het scherm sluit vanzelf zodra alles binnen is, of zodra de belangrijkste
stappen (ESSENTIAL) klaar zijn en er GRACE_S seconden voorbij zijn; uiterlijk
na TIMEOUT_S. Wat dan nog loopt (radio, spots) komt in het hoofdvenster binnen.
Een klik of Enter slaat het over. De update-check loopt mee: is er een nieuwere
versie, dan verschijnt een groen label. Nooit blokkerend.
"""

from __future__ import annotations

import datetime as _dt
import os
import threading

from PySide6.QtCore import Qt, QTimer, Signal, QRectF, QPointF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap, QRadialGradient, QFont
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox

from modules._appdir import APP_DIR
from modules.version import VERSION, VERSION_LABEL

from .qtutil import on
from . import style as S
from .backdrop import blur_pixmap, _cover
from .glass import GlassPanel, IconMark, caps_label, label
from .strings import t

TIMEOUT_S = 10
GRACE_S = 4                         # na zoveel seconden niet meer op trage stappen wachten
ESSENTIAL = ("files", "noaa")       # zonder deze heeft het hoofdscherm nog niets te tonen
STEPS = ["files", "cty", "noaa", "iono", "spots", "cat", "tle"]


class _Step(QWidget):
    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        self.mark = QLabel("")
        self.mark.setFixedSize(22, 22)
        self.mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mark.setFont(S.ui_font(11, QFont.Weight.Bold))
        self.text = label(text, S.ui_font(13), S.MUTED)
        self.note = label("", S.mono_font(12), S.MUTED)
        h.addWidget(self.mark)
        h.addWidget(self.text, 1)
        h.addWidget(self.note)
        self.state = ""
        self._spin = 0
        self._spin_timer = QTimer(self)                 # "bezig" zichtbaar laten draaien
        self._spin_timer.timeout.connect(self._tick)
        self.set("wait")

    _SPIN = "◐◓◑◒"

    def _tick(self):
        self._spin = (self._spin + 1) % len(self._SPIN)
        self.mark.setText(self._SPIN[self._spin])

    def set(self, state: str, note: str = ""):
        self.state = state
        if state == "busy":
            self._spin_timer.start(140)
        else:
            self._spin_timer.stop()
        look = {"wait": ("", "rgba(255,255,255,0.06)", S.MUTED, S.MUTED),
                "busy": ("◐", "rgba(255,154,31,0.18)", S.ACCENT, S.TEXT),
                "ok":   ("✓", "rgba(61,220,132,0.16)", S.GREEN, S.TEXT),
                "warn": ("!", "rgba(255,197,66,0.16)", S.AMBER, S.TEXT),
                "off":  ("–", "rgba(255,255,255,0.06)", S.MUTED, S.MUTED)}[state]
        self.mark.setText(look[0])
        self.mark.setStyleSheet(f"background: {look[1]}; color: {look[2]}; border-radius: 11px;")
        self.text.setStyleSheet(f"color: {look[3]}; background: transparent;")
        if note:
            self.note.setText(note)

    @property
    def done(self) -> bool:
        return self.state in ("ok", "warn", "off")


class SplashScreen(QWidget):
    finished = Signal()
    _update = Signal(str)

    def __init__(self, cfg, parent=None):
        super().__init__(parent, Qt.WindowType.FramelessWindowHint | Qt.WindowType.SplashScreen)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(900, 560)
        self._cfg = cfg
        self._closed = False
        self._bg = self._make_background()

        # ── links: merk, versie, begroeting ──────────────────────────────────
        brand = QWidget(self)
        brand.setGeometry(48, 52, 420, 300)
        bv = QVBoxLayout(brand)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(14)
        top.addWidget(IconMark("bolt", 44, S.ACCENT))
        name = QVBoxLayout()
        name.setSpacing(2)
        name.addWidget(label("HAMIOS 6", S.display_font(44), S.TEXT))
        name.addWidget(label(t("splash.tagline"), S.ui_font(13), S.MUTED))
        top.addLayout(name)
        top.addStretch(1)
        bv.addLayout(top)
        chips = QHBoxLayout()
        chips.setSpacing(8)
        ver = label(VERSION_LABEL, S.mono_font(12, QFont.Weight.DemiBold), S.ACCENT)
        ver.setStyleSheet(f"color: {S.ACCENT}; background: rgba(255,154,31,0.16); border-radius: 11px;"
                          " padding: 4px 10px;")
        self.upd = label("", S.ui_font(12, QFont.Weight.DemiBold), S.GREEN)
        self.upd.setStyleSheet(f"color: {S.GREEN}; background: rgba(61,220,132,0.14); border-radius: 11px;"
                               " padding: 4px 10px;")
        self.upd.hide()
        chips.addWidget(ver)
        chips.addWidget(self.upd)
        chips.addStretch(1)
        bv.addSpacing(14)
        bv.addLayout(chips)
        bv.addSpacing(36)
        bv.addWidget(label(self._greeting(), S.display_font(22, QFont.Weight.DemiBold), S.TEXT))
        sub = label(self._station_line(), S.ui_font(13), S.TEXT_2)
        sub.setWordWrap(True)
        bv.addWidget(sub)
        bv.addStretch(1)

        # ── rechts: opstartstappen ───────────────────────────────────────────
        panel = GlassPanel(self, fill=QColor(9, 13, 19, 205))
        panel.setGeometry(900 - 40 - 380, 40, 380, 360)
        pv = QVBoxLayout(panel)
        pv.setContentsMargins(20, 18, 20, 18)
        pv.setSpacing(10)
        pv.addWidget(caps_label(t("splash.starting")))
        pv.addSpacing(4)
        self.steps: dict[str, _Step] = {}
        for key in STEPS:
            st = _Step(t(f"splash.step.{key}"))
            pv.addWidget(st)
            self.steps[key] = st
        pv.addStretch(1)
        self.bar = _Bar()
        pv.addWidget(self.bar)

        # ── onder ────────────────────────────────────────────────────────────
        foot = QWidget(self)
        foot.setGeometry(48, 560 - 30 - 24, 900 - 48 - 40, 24)
        fh = QHBoxLayout(foot)
        fh.setContentsMargins(0, 0, 0, 0)
        self.show_again = QCheckBox(t("splash.show"))
        self.show_again.setChecked(bool(getattr(cfg, "show_splash", True)))
        self.show_again.setStyleSheet(f"QCheckBox {{ color: {S.MUTED}; font-size: 12px; background: transparent; }}")
        self.show_again.toggled.connect(lambda on: setattr(cfg, "show_splash", bool(on)))
        fh.addWidget(self.show_again)
        fh.addStretch(1)
        fh.addWidget(label(t("splash.footer"), S.ui_font(12), S.MUTED))

        self._update.connect(self._on_update)
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.timeout.connect(self.finish)
        self._timeout.start(TIMEOUT_S * 1000)
        self._check_update()

    # ── tekst ─────────────────────────────────────────────────────────────────
    def _greeting(self) -> str:
        h = _dt.datetime.now().hour
        part = "morning" if 5 <= h < 12 else ("afternoon" if h < 18 else "evening")
        call = (getattr(self._cfg, "callsign", "") or "").strip()
        return t(f"splash.good_{part}") + (f", {call}" if call else "")

    def _station_line(self) -> str:
        c = self._cfg
        parts = [getattr(c, "qth_locator", "") or ""]
        if getattr(c, "cat_enabled", False):
            rtype = (getattr(c, "cat_radio_type", "") or "").split("(")
            radio = rtype[1].split("/")[0].strip(" )") if len(rtype) > 1 else rtype[0].strip()
            parts.append(t("splash.radio_on", radio=radio, port=getattr(c, "cat_port", "") or "—"))
        last = getattr(c, "last_session", "") or ""
        if last:
            parts.append(t("splash.last", when=last))
        return "  ·  ".join(p for p in parts if p)

    # ── achtergrond ───────────────────────────────────────────────────────────
    def _make_background(self) -> QPixmap:
        src = QPixmap(os.path.join(APP_DIR, "worldmap_eq.jpg"))
        if src.isNull():
            return QPixmap()
        return blur_pixmap(_cover(src, self.size()), factor=10)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 18, 18)
        p.setClipPath(path)
        p.fillRect(self.rect(), QColor(S.BG))
        if not self._bg.isNull():
            p.setOpacity(0.55)
            p.drawPixmap(0, 0, self._bg)
            p.setOpacity(1.0)
        g = QRadialGradient(QPointF(self.width() * 0.3, self.height() * 0.4), self.width() * 0.8)
        g.setColorAt(0.0, QColor(4, 6, 10, 30))
        g.setColorAt(1.0, QColor(4, 6, 10, 220))
        p.fillRect(self.rect(), g)
        p.setClipping(False)
        p.setPen(QColor(255, 255, 255, 30))
        p.drawPath(path)

    # ── stappen ───────────────────────────────────────────────────────────────
    def set_step(self, key: str, state: str, note: str = ""):
        if self._closed or key not in self.steps:
            return
        self.steps[key].set(state, note)
        done = sum(1 for s in self.steps.values() if s.done)
        self.bar.set_fraction(done / len(self.steps))
        if done == len(self.steps):
            QTimer.singleShot(700, self, self.finish)
        else:
            self._maybe_finish()

    def _maybe_finish(self):
        """Belangrijkste stappen klaar en GRACE_S voorbij: niet op radio/spots blijven wachten."""
        import time
        if self._closed or not getattr(self, "_t0", None):
            return
        if all(self.steps[k].done for k in ESSENTIAL if k in self.steps) and \
                time.monotonic() - self._t0 >= GRACE_S:
            QTimer.singleShot(500, self, self.finish)

    def attach(self, core, cat):
        """Volg de echte opstart van de kern en de radio."""
        import time
        self._t0 = time.monotonic()
        self._grace = QTimer(self)
        self._grace.timeout.connect(self._maybe_finish)
        self._grace.start(500)
        from modules import cty
        from modules.layers import format_tle_age, tle_cache_age_seconds, tle_cache_is_stale
        c = self._cfg
        cfg_ok = os.path.exists(os.path.join(APP_DIR, "config", "hamios_config.json"))
        map_ok = os.path.exists(os.path.join(APP_DIR, "worldmap_eq.jpg"))
        self.set_step("files", "ok" if (cfg_ok and map_ok) else "warn",
                      "" if map_ok else t("splash.map_dl"))
        self.set_step("cty", "ok" if cty._DB.loaded or cty.load_cached() else "busy")
        for key in ("noaa", "iono", "spots"):
            self.set_step(key, "busy")

        def solar(d):
            self.set_step("noaa", "ok", f"SFI {d.get('sfi', '—')} · Kp {d.get('k_index', '—')}")
        core.solar_updated.connect(solar)

        def iono(stations):
            from modules.propagation import ENGINE
            s = ENGINE.nearest_ionosonde(c.qth_lat, c.qth_lon)
            self.set_step("iono", "ok" if stations else "warn", s.name.split(",")[0] if s else "")
        core.iono.stations_ready.connect(iono)
        on(self, core.iono.error_occurred, lambda _e: self.set_step("iono", "warn", t("splash.offline")))
        on(self, core.spots_updated, lambda s: self.set_step("spots", "ok", f"{len(s)} spots"))
        QTimer.singleShot(1500, self, lambda: self.set_step("cty", "ok" if cty._DB.loaded else "warn"))

        if not getattr(c, "cat_enabled", False):
            self.set_step("cat", "off", t("splash.cat_off"))
        else:
            self.set_step("cat", "busy", cat.radio_name)

            def cat_state(st):
                if st == "online":
                    self.set_step("cat", "ok", cat.radio_name)
                elif st in ("lost", "offline"):
                    self.set_step("cat", "warn", t("splash.cat_none"))
            cat.state_changed.connect(cat_state)

        if not getattr(c, "sat_selected", None):
            self.set_step("tle", "off", t("splash.no_sats"))
        elif tle_cache_is_stale():
            self.set_step("tle", "warn", format_tle_age(tle_cache_age_seconds() or 0))
        else:
            self.set_step("tle", "ok", f"{len(c.sat_selected)} sats")

    # ── update ────────────────────────────────────────────────────────────────
    def _check_update(self):
        from modules import version as V
        if not V.update_check_enabled():
            return

        def run():
            pub = V.fetch_published_version()
            new = V.newer_version(pub) if pub else ""
            if new:
                self._update.emit(new)
        threading.Thread(target=run, daemon=True).start()

    def _on_update(self, new: str):
        if not self._closed:
            self.upd.setText(t("splash.update", v=new))
            self.upd.show()

    # ── sluiten ───────────────────────────────────────────────────────────────
    def finish(self):
        if self._closed:
            return
        self._closed = True
        self._timeout.stop()
        self.finished.emit()          # eerst het hoofdvenster tonen, dan sluiten
        self.close()

    def mousePressEvent(self, _ev):
        self.finish()

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape, Qt.Key.Key_Space):
            self.finish()


class _Bar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.f = 0.0
        self._phase = 0.0
        self.setFixedHeight(4)
        self._anim = QTimer(self)                        # glimmer die heen en weer loopt: hij is bezig
        self._anim.timeout.connect(self._step)
        self._anim.start(30)

    def _step(self):
        self._phase = (self._phase + 0.012) % 1.0
        if self.f >= 1.0:
            self._anim.stop()
        self.update()

    def set_fraction(self, f: float):
        self.f = max(0.0, min(1.0, f))
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 20))
        p.drawRoundedRect(self.rect(), 2, 2)
        p.setBrush(QColor(S.ACCENT))
        p.drawRoundedRect(QRectF(0, 0, self.width() * self.f, self.height()), 2, 2)
        if self.f < 1.0:                                 # glimmer over het nog lege deel
            from PySide6.QtGui import QLinearGradient
            w = self.width()
            x = self.width() * self.f + (w * (1 - self.f)) * self._phase
            g = QLinearGradient(x - 60, 0, x + 60, 0)
            g.setColorAt(0.0, QColor(255, 154, 31, 0))
            g.setColorAt(0.5, QColor(255, 154, 31, 170))
            g.setColorAt(1.0, QColor(255, 154, 31, 0))
            p.setBrush(g)
            p.drawRoundedRect(QRectF(max(0, x - 60), 0, 120, self.height()), 2, 2)


def place_like_boot(win: QWidget, img_w: int = 900, img_h: int = 560):
    """Zet het opstartscherm op exact de plek van het uitpak-plaatje van de bootloader.

    Dat plaatje (Tk) rekent in schermpixels op het HELE scherm, taakbalk inbegrepen:
    x = int((schermbreedte - beeldbreedte) / 2). Qt rekent in logische pixels en
    centreert anders op het vlak zonder taakbalk; dan springt het scherm bij de wissel
    een halve taakbalk omhoog. Hier dezelfde som, terugvertaald naar logische pixels."""
    from PySide6.QtGui import QGuiApplication
    scr = win.screen() or QGuiApplication.primaryScreen()
    if scr is None:
        return
    g, dpr = scr.geometry(), scr.devicePixelRatio() or 1.0
    phys_w, phys_h = round(g.width() * dpr), round(g.height() * dpr)
    x = int(0.5 * (phys_w - img_w))
    y = int(0.5 * (phys_h - img_h))
    win.move(g.x() + round(x / dpr), g.y() + round(y / dpr))


class ScaledSplashHost(QWidget):
    """Toont het opstartscherm verkleind (1/schaal), zodat het in de EXE precies over
    het uitpak-plaatje van de bootloader valt (dat in fysieke pixels wordt getoond):
    zo lijkt het één opstartscherm in plaats van twee."""

    def __init__(self, splash: "SplashScreen", scale: float):
        import math
        from PySide6.QtGui import QPainter as _QP
        from PySide6.QtWidgets import QGraphicsScene, QGraphicsView, QVBoxLayout as _V
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.SplashScreen)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        w, h = math.ceil(splash.width() * scale), math.ceil(splash.height() * scale)
        self.setFixedSize(w, h)
        view = QGraphicsView(self)
        view.setStyleSheet("background: transparent; border: none;")
        view.setFrameShape(QGraphicsView.Shape.NoFrame)
        view.viewport().setAutoFillBackground(False)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setRenderHints(_QP.RenderHint.Antialiasing | _QP.RenderHint.SmoothPixmapTransform
                            | _QP.RenderHint.TextAntialiasing)
        scene = QGraphicsScene(view)
        view.setScene(scene)
        splash.setWindowFlags(Qt.WindowType.Widget)
        self.proxy = scene.addWidget(splash)
        view.setSceneRect(0, 0, splash.width(), splash.height())
        from PySide6.QtGui import QTransform
        view.setTransform(QTransform.fromScale(scale, scale))
        lay = _V(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(view)
        self.splash = splash
        splash.finished.connect(self.close)
        place_like_boot(self, round(w / scale), round(h / scale))
