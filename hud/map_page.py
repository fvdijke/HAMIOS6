"""
HAMIOS 6 — Map view.

Boven de echte wereldkaart (Core.map, met alle v5-lagen) liggen glaspanelen:
  • briefing (midden boven): oordeel, gebeurtenissen en aanbevelingen met Tune
  • links: space weather, bliksem/QRN, volgende satellietpas
  • rechts: zijpaneel met Spots · WSPR · My signal · Watchlist · Path
  • lagen-menu (dock-knop "Layers"): kaartstijl, alle overlays, propagatieband

Klikken buiten de panelen gaat naar de kaart (pannen, zoomen, pad tekenen):
de pagina zet een masker op precies de panelen.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone

from PySide6.QtCore import Qt, QRect, QTimer, Signal, QPoint
from PySide6.QtGui import QFont, QRegion, QColor, QPainter, QPen, QPainterPath
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
                               QPushButton, QStackedWidget, QCheckBox, QComboBox, QSpinBox,
                               QButtonGroup, QRadioButton, QFrame, QSizePolicy)

from modules import advisor as _adv
from modules import qtime as QT
from modules.config import save_config
from modules.i18n import tr

from .qtutil import on
from . import map_styles as MS
from . import style as S
from .dock import PanelButton
from .glass import GlassPanel, caps_label, label
from .strings import t


# ══════════════════════════════════════════════════════════════════════════════
#  Kaartjes links
# ══════════════════════════════════════════════════════════════════════════════
class _Card(GlassPanel):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setFixedWidth(260)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(16, 14, 16, 14)
        self.lay.setSpacing(6)
        self.lay.addWidget(caps_label(title))


class SpaceWeatherCard(_Card):
    open_space = Signal()

    def __init__(self, core, parent=None):
        super().__init__(t("card.space"), parent)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self.vals: dict[str, QLabel] = {}
        for i, (key, name) in enumerate((("sfi", "SFI"), ("k_index", "Kp"),
                                         ("xray", "X-ray"), ("sw_bz", "Bz"))):
            box = QVBoxLayout()
            box.setSpacing(0)
            box.addWidget(label(name, S.ui_font(12), S.MUTED))
            v = label("—", S.mono_font(20, QFont.Weight.DemiBold), S.TEXT)
            box.addWidget(v)
            self.vals[key] = v
            grid.addLayout(box, i // 2, i % 2)
        self.lay.addLayout(grid)
        core.solar_updated.connect(self.set_data)

    def set_data(self, d: dict):
        def num(k):
            try:
                return float(str(d.get(k, "")).replace("—", ""))
            except ValueError:
                return None
        k = num("k_index")
        bz = num("sw_bz")
        for key, lb in self.vals.items():
            v = str(d.get(key, "—") or "—")
            color = S.TEXT
            if key == "k_index" and k is not None:
                color = S.GREEN if k < 4 else (S.AMBER if k < 5 else S.RED)
            if key == "sw_bz" and bz is not None:
                color = S.AMBER if bz < -5 else S.TEXT
            lb.setText(v)
            lb.setStyleSheet(f"color: {color}; background: transparent;")


class LightningCard(_Card):
    def __init__(self, core, parent=None):
        super().__init__(t("card.lightning"), parent)
        self._core = core
        self.main = label("—", S.ui_font(15, QFont.Weight.DemiBold), S.AMBER)
        self.sub = label("", S.ui_font(12), S.TEXT_2)
        self.sub.setWordWrap(True)
        self.lay.addWidget(self.main)
        self.lay.addWidget(self.sub)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(10_000)
        QTimer.singleShot(3000, self, self.refresh)

    def refresh(self):
        s = self._core.lightning_summary()
        if not s["enabled"]:
            self.main.setText(t("card.lightning.off"))
            self.main.setStyleSheet(f"color: {S.MUTED}; background: transparent;")
            self.sub.setText(t("card.lightning.off_sub"))
            return
        n = s["count_2000"]
        level = t("card.qrn.none") if n == 0 else (t("card.qrn.low") if n < 10
                                                   else t("card.qrn.mod") if n < 50 else t("card.qrn.high"))
        color = S.GREEN if n == 0 else (S.AMBER if n < 50 else S.RED)
        self.main.setText(level)
        self.main.setStyleSheet(f"color: {color}; background: transparent;")
        near = "—" if s["nearest"] is None else f"{s['nearest']:.0f} km"
        self.sub.setText(t("card.lightning.sub", n=n, near=near))


class _PassThread(threading.Thread):
    def __init__(self, source, done):
        super().__init__(daemon=True)
        self._source, self._done = source, done

    def run(self):
        from modules.sat_passes import predict_passes
        try:
            tles, lat, lon = self._source()
            passes = predict_passes(tles, lat, lon, hours=24, min_el=0.0) if tles else []
        except Exception:
            passes = []
        self._done(passes)


class NextPassCard(_Card):
    open_sats = Signal()
    _ready = Signal(list)

    def __init__(self, core, parent=None):
        super().__init__(t("card.nextpass"), parent)
        self._core = core
        self._passes: list = []
        self.main = label("—", S.ui_font(15, QFont.Weight.DemiBold), S.TEXT)
        self.sub = label(t("card.nextpass.none"), S.ui_font(12), S.TEXT_2)
        self.sub.setWordWrap(True)
        self.lay.addWidget(self.main)
        self.lay.addWidget(self.sub)
        self._ready.connect(self._on_passes)
        self._calc = QTimer(self)
        self._calc.timeout.connect(self.recalc)
        self._calc.start(5 * 60_000)
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._show)
        self._tick.start(30_000)
        QTimer.singleShot(4000, self, self.recalc)

    def recalc(self):
        _PassThread(self._core.sat_source, self._ready.emit).start()

    def _on_passes(self, passes: list):
        self._passes = passes
        self._show()

    def _show(self):
        now = datetime.now(timezone.utc)
        min_el = float(getattr(self._core.cfg, "sat_pass_min_el", 10))
        up = [p for p in self._passes if p.los > now and p.max_el >= min_el]
        if not up:
            self.main.setText("—")
            self.sub.setText(t("card.nextpass.none"))
            return
        p = up[0]
        mins = int((p.aos - now).total_seconds() // 60)
        when = t("card.nextpass.now") if mins <= 0 else (
            t("card.nextpass.in_min", n=mins) if mins < 90 else t("card.nextpass.in_h", h=mins // 60, m=mins % 60))
        from modules.sat_passes import compass
        self.main.setText(f"{p.name.split('(')[0].strip()} · {QT.hm(p.aos)} {QT.zone_label(p.aos)}")
        self.sub.setText(f"{when} · max {p.max_el:.0f}° · {compass(p.az_aos)} → {compass(p.az_los)}")


# ══════════════════════════════════════════════════════════════════════════════
#  Briefing
# ══════════════════════════════════════════════════════════════════════════════
_LEVEL_COLORS = {0: (S.RED, "#2a1414"), 1: (S.AMBER, "#2a220f"),
                 2: (S.CYAN_LIGHT, "#0f2430"), 3: (S.GREEN, "#0f2a1b")}
_EVENT_COLORS = {"red": S.RED, "amber": S.AMBER, "green": S.GREEN, "info": S.CYAN_LIGHT}


class _Bar(QWidget):
    """Kansbalkje: effectieve kans gevuld, modelkans als streepje."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(70, 8)
        self._eff = self._model = 0

    def set_value(self, eff: int, model: int):
        self._eff, self._model = eff, model
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 20))
        p.drawRoundedRect(self.rect(), 4, 4)
        w = int(self.width() * max(0, min(100, self._eff)) / 100)
        color = QColor(S.ACCENT if self._eff >= 50 else S.CYAN)
        p.setBrush(color)
        p.drawRoundedRect(QRect(0, 0, w, self.height()), 4, 4)
        x = int(self.width() * max(0, min(100, self._model)) / 100)
        p.setPen(QPen(QColor(S.TEXT), 1.5))
        p.drawLine(x, 0, x, self.height())


class RecRow(QFrame):
    picked = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rec = None
        self.setObjectName("rec")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(34)
        self.setStyleSheet("QFrame#rec { background: rgba(255,255,255,0.04); border-radius: 8px; }"
                           f"QFrame#rec:hover {{ background: rgba(255,154,31,0.10); }}")
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 0, 6, 0)
        h.setSpacing(10)
        self.band = label("", S.mono_font(13, QFont.Weight.Bold), S.ACCENT)
        self.band.setFixedWidth(40)
        self.freq = label("", S.mono_font(12), S.TEXT_2)
        self.freq.setFixedWidth(108)
        self.dest = label("", S.ui_font(13), S.TEXT)
        self.bar = _Bar()
        self.when = label("", S.ui_font(12), S.MUTED)
        self.when.setFixedWidth(78)
        self.evid = label("", S.ui_font(12), S.MUTED)
        self.evid.setFixedWidth(150)
        self.tune = QPushButton(t("brief.tune"))
        self.tune.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tune.setFont(S.ui_font(12, QFont.Weight.DemiBold))
        from PySide6.QtGui import QFontMetrics
        fm = QFontMetrics(self.tune.font())
        tw = max(fm.horizontalAdvance(t("brief.tune")), fm.horizontalAdvance(t("con.tuned")))
        self.tune.setFixedSize(max(58, tw + 22), 24)        # 'Afstemmen' en 'Afgestemd' passen
        self.tune.setStyleSheet(f"QPushButton {{ color: {S.ACCENT}; background: transparent;"
                                f" border: 1px solid rgba(255,154,31,0.5); border-radius: 6px; }}"
                                f"QPushButton:hover {{ background: {S.ACCENT}; color: {S.ACCENT_INK}; }}"
                                f"QPushButton:disabled {{ color: rgba(255,255,255,0.28); border-color: rgba(255,255,255,0.10); background: transparent; }}")
        from . import tuned as TU
        TU.mark(self.tune, lambda: int(round(self.rec.freq_khz * 1000)) if self.rec is not None else None)
        self.tune.clicked.connect(lambda: self.picked.emit(self.rec))
        for w in (self.band, self.freq):
            h.addWidget(w)
        h.addWidget(self.dest, 1)
        for w in (self.bar, self.when, self.evid, self.tune):
            h.addWidget(w)

    def set_rec(self, r):
        from modules.advice_panel import _region
        self.rec = r
        self.band.setText(r.band)
        from modules.band_colors import band_color
        self.band.setStyleSheet(f"color: {band_color(r.band)}; background: transparent;")   # band colour
        self.freq.setText(f"{r.mode} {r.freq_khz / 1000:.3f}")
        self.dest.setText(f"→ {_region(r.region)}")
        self.bar.set_value(r.eff, r.pct)
        self.bar.setToolTip(tr("adv.bar_tip", eff=r.eff, p=r.pct, n=r.obs))
        self.when.setText(tr("adv.until", t=_adv.fmt_hhmm(r.until)) if r.until
                          else (tr("adv.open_long") if r.pct >= 50 else ""))
        if r.confidence == "confirmed":
            ev, c = tr("adv.conf.confirmed", n=r.obs), S.GREEN
        elif r.confidence == "observed":
            ev, c = tr("adv.conf.observed", n=r.obs, p=r.pct), S.CYAN_LIGHT
        else:
            ev, c = tr("adv.conf.model", p=r.pct), S.MUTED
        self.evid.setText(ev)
        self.evid.setStyleSheet(f"color: {c}; background: transparent;")
        from . import tuned as TU
        TU.refresh(self.tune)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton and self.rec is not None:
            self.picked.emit(self.rec)
        super().mousePressEvent(ev)


class BriefingCard(GlassPanel):
    MAX_RECS = 6
    MAX_EVENTS = 3
    MAX_COMING = 5

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(caps_label(t("brief.title")))
        self.time = label("", S.ui_font(12), S.MUTED)
        head.addWidget(self.time)
        head.addStretch(1)
        self.chip = label("", S.ui_font(12, QFont.Weight.DemiBold), S.MUTED)
        head.addWidget(self.chip, 0, Qt.AlignmentFlag.AlignVCenter)
        v.addLayout(head)

        self.verdict = label(t("brief.waiting"), S.display_font(19), S.TEXT)
        self.verdict.setWordWrap(True)
        v.addWidget(self.verdict)
        self.sub = label("", S.ui_font(12), S.MUTED)
        v.addWidget(self.sub)

        self.events = []
        for _ in range(self.MAX_EVENTS):
            lb = label("", S.ui_font(13), S.TEXT_2)
            lb.setWordWrap(True)
            lb.hide()
            v.addWidget(lb)
            self.events.append(lb)

        self.rows = []
        from .tune_gate import tune_gate
        gate = tune_gate(core.cat) if getattr(core, "cat", None) is not None else None
        for _ in range(self.MAX_RECS):
            r = RecRow()
            if gate is not None:
                gate.bind(r.tune)                       # grijs zonder radio
            r.picked.connect(self._pick)
            r.hide()
            v.addWidget(r)
            self.rows.append(r)

        # v5: "Coming hours" (tijdlijn) en trends / sporadische E
        self.coming = label("", S.ui_font(12), S.TEXT_2)
        self.coming.setWordWrap(True)
        self.coming.hide()
        v.addWidget(self.coming)
        self.trend = label("", S.ui_font(12), S.MUTED)
        self.trend.setWordWrap(True)
        self.trend.hide()
        v.addWidget(self.trend)

        # HAMIOS 6: waar het oordeel op rust en zon/grijze lijn op de QTH
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background: rgba(255,255,255,0.07);")
        v.addWidget(line)
        self.basis = label("", S.ui_font(12), S.MUTED)
        self.basis.setWordWrap(True)
        self.basis.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(self.basis)
        self.sunline = label("", S.ui_font(12), S.MUTED)
        self.sunline.setWordWrap(True)
        self.sunline.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(self.sunline)

        self.toast = label("", S.ui_font(12), S.MUTED)
        self.toast.hide()
        v.addWidget(self.toast)
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self.toast.hide)

        core.advice_updated.connect(self.set_advice)

    def set_advice(self, adv):
        from modules.advice_panel import _region
        lvl = tr(f"adv.level.{adv.level}")
        fg, bg = _LEVEL_COLORS.get(adv.level, (S.MUTED, "rgba(255,255,255,0.06)"))
        self.chip.setText(lvl)
        self.chip.setStyleSheet(f"color: {fg}; background: {bg}; border-radius: 10px; padding: 3px 9px;")
        if adv.recs:
            r = adv.recs[0]
            self.verdict.setText(tr("adv.verdict", level=lvl, band=r.band, region=_region(r.region)))
        else:
            self.verdict.setText(tr("adv.verdict_none", level=lvl))
        src = tr("adv.src.model") if adv.source == "model" else adv.source
        self.sub.setText(tr("adv.sub", muf=adv.muf, src=src, n=adv.obs_total))
        self.time.setText(f"{QT.hm(datetime.now(timezone.utc))} {QT.zone_label()}")
        evs = [e for e in adv.events if e.level in ("red", "amber", "green")][: self.MAX_EVENTS]
        for lb, e in zip(self.events, evs + [None] * self.MAX_EVENTS):
            if e is None:
                lb.hide()
                continue
            params = dict(e.params)
            if "sid" in params:
                params["name"] = tr(f"meteor.{params['sid']}")
            c = _EVENT_COLORS.get(e.level, S.TEXT_2)
            lb.setText(f"{e.icon}  {tr(e.key, **params)}")
            lb.setStyleSheet(f"color: {c}; background: transparent;")
            lb.show()
        for row, rec in zip(self.rows, adv.recs[: self.MAX_RECS] + [None] * self.MAX_RECS):
            if rec is None:
                row.hide()
            else:
                row.set_rec(rec)
                row.show()
        self.sync_tuned()
        items = adv.timeline[: self.MAX_COMING]
        if items:
            parts = [f"{_adv.fmt_hhmm(it.time)}  {it.icon} {tr(it.key, **it.params)}" for it in items]
            self.coming.setText(f"<span style='color:{S.MUTED}'>{tr('adv.sec.timeline')}</span>"
                                "&nbsp;&nbsp;" + "&nbsp;&nbsp;·&nbsp;&nbsp;".join(parts))
            self.coming.setTextFormat(Qt.TextFormat.RichText)
        self.coming.setVisible(bool(items))
        up = [b for b, v in adv.trends.items() if v > 0]
        down = [b for b, v in adv.trends.items() if v < 0]
        bits = []
        if up or down:
            bits.append(tr("adv.trends") + "  " + "  ".join([f"▲{b}" for b in up] + [f"▼{b}" for b in down]))
        if adv.es.get("foes") is not None:
            bits.append(tr("adv.es_line", foes=adv.es["foes"], station=adv.es["station"]))
        self.trend.setText("   ·   ".join(bits))
        self.trend.setVisible(bool(bits))
        self._basis(adv)
        self._sun()
        self.adjustSize()
        if self.parentWidget():
            self.parentWidget().update_layout()

    def _basis(self, adv):
        """Waar het oordeel op rust: sterke paden en waarnemingen per bron."""
        m = S.MUTED
        src = "  ·  ".join(f"{k} {v}" for k, v in sorted((adv.obs_by_source or {}).items(), key=lambda x: -x[1]) if v)
        txt = (f"<span style='color:{m}'>{t('brief.basis')}</span>&nbsp;&nbsp;"
               f"<span style='color:{S.TEXT_2}'>{t('brief.good_paths', n=adv.good)}</span>")
        if src:
            txt += f"&nbsp;&nbsp;·&nbsp;&nbsp;<span style='color:{S.TEXT_2}'>{src}</span>"
        if adv.level_raw != adv.level:
            txt += f"&nbsp;&nbsp;·&nbsp;&nbsp;<span style='color:{S.AMBER}'>{t('brief.adjusted')}</span>"
        self.basis.setText(txt)

    def _sun(self):
        """Zon op de QTH: op/onder (lokaal) en de grijze-lijnvensters — beste kansen op lange paden."""
        from modules.mapview import sun_times
        c = self._core.cfg
        try:
            st = sun_times(c.qth_lat, c.qth_lon)
        except Exception:
            self.sunline.setText("")
            return
        def hm(d):
            return QT.hm(d)
        m = S.MUTED
        if st.get("polar"):
            self.sunline.setText(f"<span style='color:{m}'>{t('brief.sun')}</span>&nbsp;&nbsp;"
                                 + t("brief.polar_" + st["polar"]))
            return
        parts = [f"☀ {hm(st['rise'])} – {hm(st['set'])}"]
        g = [w for w in (st.get("gray_am"), st.get("gray_pm")) if w]
        if g:
            parts.append(t("brief.greyline") + " " + " & ".join(f"{hm(a)}–{hm(b)}" for a, b in g))
        self.sunline.setText(f"<span style='color:{m}'>{t('brief.sun')}</span>&nbsp;&nbsp;"
                             f"<span style='color:{S.TEXT_2}'>" + "&nbsp;&nbsp;·&nbsp;&nbsp;".join(parts)
                             + f"</span>&nbsp;&nbsp;<span style='color:{m}'>({t('brief.local')})</span>")

    def sync_tuned(self):
        """Green Tune button on the recommendation the radio was tuned to."""
        from . import tuned as TU
        for r in self.rows:
            TU.refresh(r.tune)

    def showEvent(self, ev):
        super().showEvent(ev)
        self.sync_tuned()                               # tuned elsewhere (Listen) meanwhile

    def _pick(self, rec):
        ok, msg = self._core.show_rec(rec)
        self.sync_tuned()
        if ok is None:
            from modules.advice_panel import _region
            text, color = tr("adv.path_only", label=f"{rec.band} → {_region(rec.region)}"), S.MUTED
        elif ok:
            text, color = f"{rec.freq_khz / 1000:.3f} MHz {rec.mode}", S.GREEN
        else:
            text, color = msg, S.RED
        self.toast.setText(text)
        self.toast.setStyleSheet(f"color: {color}; background: transparent;")
        self.toast.show()
        self._toast_timer.start(5000)


# ══════════════════════════════════════════════════════════════════════════════
#  Zijpaneel met tabbladen (hergebruikt de v5-widgets)
# ══════════════════════════════════════════════════════════════════════════════
_EMBED_QSS = (
    "QWidget { background: transparent; color: %s; }"
    "QTableView, QTableWidget, QTreeWidget, QListWidget { background: transparent;"
    " alternate-background-color: rgba(255,255,255,0.03); gridline-color: rgba(255,255,255,0.05);"
    " border: none; selection-background-color: rgba(255,154,31,0.22); }"
    "QHeaderView::section { background: transparent; color: %s; border: none;"
    " border-bottom: 1px solid rgba(255,255,255,0.08); padding: 4px; }"
    "QLineEdit, QComboBox, QSpinBox { background: rgba(255,255,255,0.05);"
    " border: 1px solid rgba(255,255,255,0.10); border-radius: 6px; padding: 2px 6px; }"
) % (S.TEXT, S.MUTED)


class SidePanel(GlassPanel):
    TABS = ["spots", "wspr", "mysignal", "watch", "path"]
    FIT = {"path"}                      # deze tabbladen: paneel zo hoog als de inhoud
    size_changed = Signal()

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        self.setFixedWidth(S.SIDE_W)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)
        bar = QHBoxLayout()
        bar.setSpacing(2)
        self.tab_buttons: dict[str, QPushButton] = {}
        # Eerst inhangen, dan vullen: anders bepaalt Qt bij het inhangen de stijl van
        # alle vijf de tabbladen nog eens (scheelt ~0,3 s bij het opstarten)
        v.addLayout(bar)
        self.stack = QStackedWidget(self)
        self.stack.setStyleSheet(_EMBED_QSS)
        v.addWidget(self.stack, 1)
        group = QButtonGroup(self)
        for key in self.TABS:
            b = QPushButton(t(f"side.{key}"))
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(S.ui_font(12, QFont.Weight.DemiBold))
            b.setFixedHeight(30)
            b.setStyleSheet(
                f"QPushButton {{ color: {S.MUTED}; background: transparent; border: none; border-radius: 8px; }}"
                f"QPushButton:checked {{ color: {S.ACCENT}; background: rgba(255,154,31,0.16); }}"
                f"QPushButton:hover:!checked {{ background: rgba(255,255,255,0.05); }}")
            b.clicked.connect(lambda _=False, k=key: self.select(k))
            group.addButton(b)
            bar.addWidget(b)
            self.tab_buttons[key] = b
            from .hudify import keep_hud
            self.stack.addWidget(keep_hud(self._make(key)))
        self.select(getattr(core.cfg, "hud_side_tab", "spots"))

    def _make(self, key: str) -> QWidget:
        c, core, m = self._core.cfg, self._core, self._core.map
        if key == "spots":
            from modules.panels5 import DXSpotsTable
            w = DXSpotsTable(cfg=c)
            m._dx_spots.spots_updated.connect(w.set_data)

            def sync():
                save_config(c)
                m._dx_spots.set_continent_filter(getattr(c, "dx_own_continent", False),
                                                 c.qth_lat, c.qth_lon)
            w.settings_changed.connect(sync)
            w.set_font_size(c.dx_font_size)
            self._no_hscroll(w)
        elif key == "wspr":
            from modules.panels5 import WSPRTableWidget
            w = WSPRTableWidget()
            w.set_wspr_feed(core.wspr)
            w.set_font_size(getattr(c, "wspr_font_size", 9))
            self._no_hscroll(w)
        elif key == "mysignal":
            from modules.my_signal import MySignalWidget
            w = MySignalWidget(cfg=c)
            w.path_requested.connect(m.show_path)
        elif key == "watch":
            from modules.watchlist import WatchlistWidget
            w = WatchlistWidget(cfg=c, save=lambda: save_config(c))
            m._dx_spots.spots_updated.connect(w.set_spots)
            w.path_requested.connect(m.show_path)
            w.tune_requested.connect(lambda hz, mode: core.tune(hz, mode))
            w.hit.connect(self._on_watch_hit)
        else:
            from modules.path_forecast import PathForecastWidget
            from .path_grid import hudify_path_forecast
            w = PathForecastWidget(cfg=c)
            grid = hudify_path_forecast(w)                # vierkante vakjes
            grid.current_band = lambda: getattr(c, "propmap_band", "20m")
            self._path_w = w
            self._path_grid = grid
            w.installEventFilter(self)                      # nieuwe hoogte → paneel past zich aan
            m.path_target.connect(w.set_target)
            m.path_target.connect(lambda *_: self.select("path"))
            w.show_on_map.connect(m.show_path)
            # Path tab and the "Path from your QTH" layer belong together: layer off → only a hint
            page = QWidget()
            pv = QVBoxLayout(page)
            pv.setContentsMargins(0, 0, 0, 0)
            self.path_off = label(t("side.path_off"), S.ui_font(13), S.MUTED)
            self.path_off.setWordWrap(True)
            self.path_off.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.path_off.setContentsMargins(12, 24, 12, 24)
            pv.addWidget(self.path_off)
            pv.addWidget(w)
            core.layer_changed.connect(lambda a, _on: a == "show_path" and self._sync_path())
            self._sync_path()
            return page
        return w

    def _sync_path(self):
        on = bool(getattr(self._core.cfg, "show_path", True))
        self.path_off.setVisible(not on)
        self._path_w.setVisible(on)
        self.size_changed.emit()

    @staticmethod
    def _no_hscroll(w: QWidget):
        """Smal zijpaneel: tabellen zonder horizontale schuifbalk."""
        from PySide6.QtWidgets import QAbstractScrollArea
        for area in w.findChildren(QAbstractScrollArea):
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def _on_watch_hit(self, h: dict):
        pct = "—" if h.get("pct") is None else f"{h['pct']}%"
        text = tr("watch.alert", call=h["call"], band=h["band"], khz=f"{h['khz']:.1f}",
                  entity=h.get("entity") or h.get("entry", ""), pct=pct)
        self._core.alerts.add("🎯", text, S.GREEN, tr("watch.source"))

    def select(self, key: str):
        if key not in self.TABS:
            key = "spots"
        self.stack.setCurrentIndex(self.TABS.index(key))
        for k, b in self.tab_buttons.items():
            b.setChecked(k == key)
        if getattr(self._core.cfg, "hud_side_tab", "") != key:
            self._core.cfg.hud_side_tab = key
        self.size_changed.emit()

    def current_key(self) -> str:
        return self.TABS[self.stack.currentIndex()]

    def preferred_height(self, max_h: int) -> int:
        """Hoogte voor het huidige tabblad: vol voor tabellen, passend voor Path."""
        if self.current_key() not in self.FIT:
            return max_h
        page = self.stack.currentWidget()
        m = self.layout().contentsMargins()
        inner_w = self.width() - m.left() - m.right()
        lay = page.layout()
        need = lay.totalHeightForWidth(inner_w) if lay.hasHeightForWidth() else lay.totalSizeHint().height()
        h = m.top() + 30 + self.layout().spacing() + need + m.bottom()
        return max(160, min(max_h, h))

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if ev.type() == QEvent.Type.LayoutRequest:      # raster kreeg gegevens of andere breedte
            self.size_changed.emit()
        return False


# ══════════════════════════════════════════════════════════════════════════════
#  Lagen-menu
# ══════════════════════════════════════════════════════════════════════════════
# in a logical order: weather, the map itself, sky (sun, moon, night), ionosphere, then what is on it
LAYERS = [
    ("show_clouds", "6:ov.clouds"), ("show_precip", "6:ov.precip"),
    ("show_coast", "6:ov.coast"), ("show_borders", "6:ov.borders"),
    ("show_locator", "ov.locator"), ("show_callsign_overlay", "ov.callsign"),
    ("show_sun", "ov.sun"), ("show_moon", "ov.moon"),
    ("show_night", "ov.night"), ("show_grayline", "ov.grayline"),
    ("show_aurora", "ov.aurora"), ("show_drap", "ov.drap"), ("show_msk", "6:ov.msk"),
    ("lightning_overlay_visible", "ov.lightning"),
    ("show_lightning_alert_zone", "6:ov.lightning_alert"), ("show_lightning_warn_zone", "6:ov.lightning_warn"),
    ("show_dx_spots", "ov.dx_spots"), ("show_psk", "ov.psk"), ("show_path", "6:ov.path"),
    ("sat_visible", "ov.satellites"), ("show_fireballs", "6:ov.fireballs"),
]

from .checks import CHECK_QSS

_CHECK_QSS = (f"QCheckBox, QRadioButton {{ color: {S.TEXT}; background: transparent; spacing: 8px; }}"
              f"QComboBox {{ color: {S.TEXT}; background: rgba(255,255,255,0.06);"
              f" border: 1px solid rgba(255,255,255,0.12); border-radius: 6px; padding: 2px 8px; }}"
              # de uitklaplijst zelf: donker met lichte tekst (anders wit Windows-menu,
              # waarin de lichte tekst van het paneel onzichtbaar wordt)
              f"QComboBox QAbstractItemView {{ background: #0d141b; color: {S.TEXT};"
              f" border: 1px solid rgba(255,255,255,0.14); outline: none;"
              f" selection-background-color: rgba(255,154,31,0.25); selection-color: {S.TEXT}; }}"
              f"QComboBox QAbstractItemView::item {{ min-height: 22px; padding: 0 8px; color: {S.TEXT}; }}"
              f"QSpinBox {{ color: {S.TEXT}; background: rgba(255,255,255,0.06);"
              f" border: 1px solid rgba(255,255,255,0.12); border-radius: 6px; padding: 2px 6px; }}"
              f"QSpinBox:focus {{ border-color: {S.ACCENT}; }}"
              + CHECK_QSS)


class LayersPopup(GlassPanel):
    """Kaartstijl, kaartlagen en (per scherm) welke panelen zichtbaar zijn.
    panels: [(sleutel, label, get() -> bool, set(bool))]"""
    _stay_on_top = True          # stays above panels brought to the front with a click

    def __init__(self, core, parent=None, panels: list | None = None, orbits: bool = False,
                 reset_positions=None):
        super().__init__(parent)                        # glas, net als de andere panelen
        self._core = core
        self._panels = panels or []
        self.setStyleSheet(_CHECK_QSS)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(6)
        v.addWidget(caps_label(t("layers.style")))
        sg = QGridLayout()
        sg.setHorizontalSpacing(14)
        self.style_group = QButtonGroup(self)
        for i, st in enumerate(MS.STYLES):
            rb = QRadioButton(t(f"map.{st}"))
            rb.setFont(S.ui_font(13))
            rb.setProperty("style_key", st)
            self.style_group.addButton(rb)
            sg.addWidget(rb, i // 2, i % 2)
        self.follow = QCheckBox(t("layers.follow"))
        self.follow.setFont(S.ui_font(13))
        sg.addWidget(self.follow, (len(MS.STYLES) + 1) // 2, 0, 1, 2)
        v.addLayout(sg)
        self.dl = label("", S.ui_font(12), S.MUTED)
        self.dl.hide()
        v.addWidget(self.dl)
        v.addSpacing(6)
        v.addWidget(caps_label(t("layers.title")))
        lg = QGridLayout()
        lg.setHorizontalSpacing(14)
        lg.setVerticalSpacing(2)
        self.checks: dict[str, QCheckBox] = {}
        for i, (attr, key) in enumerate(LAYERS):
            cb = QCheckBox(t(key[2:]) if key.startswith("6:") else tr(key))
            cb.setFont(S.ui_font(13))
            if attr in ("show_clouds", "show_precip", "show_coast", "show_borders", "show_path", "show_msk", "show_fireballs",
                        "show_lightning_alert_zone", "show_lightning_warn_zone"):
                cb.setToolTip(t(key[2:] + "_tip"))
            cb.toggled.connect(lambda on, a=attr: self._core.set_layer(a, on))
            lg.addWidget(cb, i // 2, i % 2)
            self.checks[attr] = cb
        v.addLayout(lg)
        row = QHBoxLayout()
        self.prop = QCheckBox(tr("ov.propmap"))
        self.prop.setFont(S.ui_font(13))
        self.prop.toggled.connect(lambda on: self._core.set_layer("show_propmap", on))
        self.band = QComboBox()
        from modules.propagation import BANDS
        self.band.addItems([b for b, _ in BANDS])
        self.band.setMaxVisibleItems(len(BANDS))        # alle banden zonder schuifbalk
        self.band.view().setMinimumWidth(84)            # '160m' niet afkappen
        self.band.currentTextChanged.connect(self._core.set_propmap_band)
        from modules.band_colors import color_combo
        color_combo(self.band)                         # bands in their own colour
        row.addWidget(self.prop)
        row.addWidget(self.band)
        row.addStretch(1)
        v.addLayout(row)
        self.orbit_all = self.back = self.fwd = None
        if orbits:                                      # Sats: lengte van de satellietbaan
            v.addSpacing(6)
            v.addWidget(caps_label(t("layers.orbit")))
            self.orbit_all = QCheckBox(t("layers.orbit_all"))
            self.orbit_all.setFont(S.ui_font(13))
            self.orbit_all.toggled.connect(self._core.set_sat_orbits)
            v.addWidget(self.orbit_all)
            orow = QHBoxLayout()
            orow.setSpacing(8)
            for attr, key in (("back", "layers.past"), ("fwd", "layers.future")):
                lab = label(t(key), S.ui_font(13), S.TEXT)
                sp = QSpinBox()
                sp.setRange(0, 24)
                sp.setSuffix(t("layers.hours"))
                sp.setFixedWidth(58)
                sp.setAlignment(Qt.AlignmentFlag.AlignCenter)
                # Eigen −/+ knoppen: de pijltjes van de Windows-stijl staan naast elkaar en
                # het tekstvak eroverheen ving de klik af (pijltjes deden niets)
                sp.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
                sp.valueChanged.connect(self._hours_changed)
                setattr(self, attr, sp)
                orow.addWidget(lab)
                for sym, step in (("−", -1), ("+", 1)):
                    b = QPushButton(sym)
                    b.setFixedSize(28, 28)
                    b.setCursor(Qt.CursorShape.PointingHandCursor)
                    b.setAutoRepeat(True)                      # ingedrukt houden = doortellen
                    b.setStyleSheet(
                        f"QPushButton {{ color: {S.TEXT}; background: rgba(255,255,255,0.06);"
                        f" border: 1px solid rgba(255,255,255,0.12); border-radius: 6px;"
                        f" font-size: 15px; font-weight: 600; padding: 0; }}"
                        f"QPushButton:hover {{ border-color: {S.ACCENT}; color: {S.ACCENT}; }}")
                    b.clicked.connect(lambda _=False, s=sp, d=step: s.setValue(s.value() + d))
                    if step < 0:
                        orow.addWidget(b)
                        orow.addWidget(sp)
                    else:
                        orow.addWidget(b)
                    setattr(self, f"{attr}_{'dec' if step < 0 else 'inc'}", b)
                orow.addSpacing(12)
            orow.addStretch(1)
            v.addLayout(orow)
        self.panel_checks: dict[str, QCheckBox] = {}
        if self._panels:
            v.addSpacing(6)
            v.addWidget(caps_label(t("layers.panels")))
            pg = QGridLayout()
            pg.setHorizontalSpacing(14)
            pg.setVerticalSpacing(2)
            for i, (key, text, _get, setter) in enumerate(self._panels):
                cb = QCheckBox(text)
                cb.setFont(S.ui_font(13))
                cb.toggled.connect(lambda on, f=setter: f(on))
                pg.addWidget(cb, i // 2, i % 2)
                self.panel_checks[key] = cb
            v.addLayout(pg)
        self.reset_pos = None
        if self._panels and reset_positions is not None:   # versleepte panelen terugzetten
            self.reset_pos = QPushButton(t("layers.reset_pos"))
            self.reset_pos.setCursor(Qt.CursorShape.PointingHandCursor)
            self.reset_pos.setFont(S.ui_font(12, QFont.Weight.DemiBold))
            self.reset_pos.setStyleSheet(
                f"QPushButton {{ color: {S.ACCENT}; background: transparent;"
                f" border: 1px solid rgba(255,154,31,0.5); border-radius: 8px; padding: 4px 10px; }}"
                f"QPushButton:hover {{ background: {S.ACCENT}; color: {S.ACCENT_INK}; }}")
            self.reset_pos.clicked.connect(reset_positions)
            rrow = QHBoxLayout()
            rrow.addWidget(self.reset_pos)
            rrow.addStretch(1)
            v.addLayout(rrow)

        self.style_group.buttonClicked.connect(self._style_clicked)
        self.follow.toggled.connect(self._follow_toggled)
        core.map.download_progress.connect(self._dl_progress)
        on(self, core.map.download_failed, lambda s: self._dl_msg(t("layers.dl_failed", name=t(f"map.{s}"))))
        on(self, core.map_style_changed, lambda _s: (self.dl.hide(), self._coast_state()))
        self.sync()

    def sync(self):
        c = self._core.cfg
        for b in self.style_group.buttons():
            b.setChecked(b.property("style_key") == getattr(c, "map_style", "classic"))
            b.setEnabled(not getattr(c, "map_follow_theme", False))
        self.follow.blockSignals(True)
        self.follow.setChecked(getattr(c, "map_follow_theme", False))
        self.follow.blockSignals(False)
        for attr, cb in self.checks.items():
            cb.blockSignals(True)
            cb.setChecked(bool(getattr(c, attr, False)))
            cb.blockSignals(False)
        self._coast_state()
        for key, _text, getter, _set in self._panels:
            cb = self.panel_checks.get(key)
            if cb is not None:
                try:
                    on = bool(getter())
                except AttributeError:               # knop van het scherm bestaat nog niet
                    continue
                cb.blockSignals(True)
                cb.setChecked(on)
                cb.blockSignals(False)
        self.prop.blockSignals(True)
        self.prop.setChecked(bool(getattr(c, "show_propmap", False)))
        self.prop.blockSignals(False)
        self.band.blockSignals(True)
        self.band.setCurrentText(getattr(c, "propmap_band", "20m"))
        self.band.blockSignals(False)
        if self.orbit_all is not None:
            sel = set(getattr(c, "sat_selected", []) or [])
            for w, val in ((self.orbit_all, bool(sel) and sel <= set(getattr(c, "sat_path", []) or [])),
                           (self.back, int(getattr(c, "sat_back_h", 1))),
                           (self.fwd, int(getattr(c, "sat_fwd_h", 12)))):
                w.blockSignals(True)
                w.setChecked(val) if isinstance(w, QCheckBox) else w.setValue(val)
                w.blockSignals(False)
            self.orbit_all.setEnabled(bool(sel))

    def _hours_changed(self, _v=None):
        self._core.set_sat_hours(self.back.value(), self.fwd.value())

    def _coast_state(self, style: str | None = None):
        """Stijl 'Alleen kustlijnen': de kustlaag ís de kaart — vinkje uit en grijs.
        De eigen keuze (show_coast) blijft bewaard voor de andere stijlen."""
        cb = self.checks.get("show_coast")
        if cb is None:
            return
        style = style or getattr(self._core.map, "style", "")
        vector = style == "vector"
        cb.blockSignals(True)
        cb.setChecked(False if vector else bool(getattr(self._core.cfg, "show_coast", False)))
        cb.blockSignals(False)
        cb.setEnabled(not vector)

    def _style_clicked(self, btn):
        st = btn.property("style_key")
        self._coast_state(st)
        if st in MS.DOWNLOADS and not MS.is_available(st):
            self._dl_msg(t("layers.downloading", name=t(f"map.{st}")))
        self._core.set_map_style(st)

    def _follow_toggled(self, on: bool):
        self._core.set_map_style(self._core.cfg.map_style, follow_theme=on)
        self.sync()

    def _dl_progress(self, style: str, got: int, total: int):
        pct = f" {100 * got // total}%" if total else f" {got // 1024} kB"
        self._dl_msg(t("layers.downloading", name=t(f"map.{style}")) + pct)

    def _dl_msg(self, text: str):
        self.dl.setText(text)
        self.dl.show()
        self.adjustSize()


# ══════════════════════════════════════════════════════════════════════════════
#  De pagina
# ══════════════════════════════════════════════════════════════════════════════
class MapPage(QWidget):
    backdrop = "map"          # de echte kaart staat achter deze pagina

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self.key = "map"
        self._core = core
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.space = SpaceWeatherCard(core, self)
        self.lightning = LightningCard(core, self)
        self.nextpass = NextPassCard(core, self)
        self.brief = BriefingCard(core, self)
        self.side = SidePanel(core, self)
        self.side.size_changed.connect(lambda: QTimer.singleShot(0, self, self.update_layout))
        mp = dict(getattr(core.cfg, "map_panels", {}) or {})
        for key, card in (("space", self.space), ("lightning", self.lightning), ("nextpass", self.nextpass)):
            card.setVisible(mp.get(key, True))
        self.layers = LayersPopup(core, self, panels=[
            ("brief", t("dock.briefing"), lambda: self.btn_brief.isChecked(), lambda on: self.btn_brief.setChecked(on)),
            ("space", t("panel.space"), lambda: not self.space.isHidden(), lambda on: self._show_card("space", on)),
            ("lightning", t("panel.lightning"), lambda: not self.lightning.isHidden(),
             lambda on: self._show_card("lightning", on)),
            ("nextpass", t("panel.nextpass"), lambda: not self.nextpass.isHidden(),
             lambda on: self._show_card("nextpass", on)),
            ("side", t("dock.sidepanel"), lambda: self.btn_side.isChecked(), lambda on: self.btn_side.setChecked(on)),
        ], reset_positions=self._reset_positions)
        self.layers.hide()

        self.btn_layers = PanelButton("layers", t("dock.layers"))
        self.btn_layers.toggled.connect(self._toggle_layers)
        self.btn_brief = PanelButton("brief", t("dock.briefing"))
        self.btn_brief.setChecked(mp.get("brief", True))
        self.brief.setVisible(mp.get("brief", True))
        self.btn_brief.toggled.connect(lambda on: self._show_card("brief", on))
        self.btn_side = PanelButton("panel", t("dock.sidepanel"))
        self.btn_side.setChecked(mp.get("side", True))
        self.side.setVisible(mp.get("side", True))
        self.btn_side.toggled.connect(lambda on: self._show_card("side", on))

        # Panelen verslepen (greep of achtergrond) en verbergen (kruisje → aan via Lagen)
        from .movable import make_movable
        relayout = self.update_layout
        make_movable(self.brief, "map.brief", core.cfg, lambda: self.btn_brief.setChecked(False), relayout)
        make_movable(self.side, "map.side", core.cfg, lambda: self.btn_side.setChecked(False), relayout)
        for key, card in (("space", self.space), ("lightning", self.lightning), ("nextpass", self.nextpass)):
            make_movable(card, f"map.{key}", core.cfg, lambda k=key: self._show_card(k, False), relayout)

        # Path: klik op een band = die band op de propagatiekaart
        grid = getattr(self.side, "_path_grid", None)
        if grid is not None:
            grid.band_clicked.connect(self._path_band)
            self.layers.band.currentTextChanged.connect(lambda _b: grid.update())

    def _path_band(self, band: str):
        self._core.set_propmap_band(band)
        self.layers.sync()

    def _reset_positions(self):
        from .movable import reset_all
        reset_all(self._core.cfg, "map.")
        self.update_layout()

    def dock_buttons(self) -> dict:
        return {"layers": self.btn_layers, "brief": self.btn_brief, "side": self.btn_side}

    def _toggle_layers(self, on: bool):
        if on:
            self._lift_layers()
            self.layers.sync()
        self.layers.setVisible(on)
        self.update_layout()

    def _show_card(self, key: str, on: bool):
        """Paneel van de Kaart aan/uit (Lagen-paneel of dockknop), en bewaren."""
        from modules.config import save_config
        w = {"brief": self.brief, "space": self.space, "lightning": self.lightning,
             "nextpass": self.nextpass, "side": self.side}[key]
        w.setVisible(on)
        c = self._core.cfg
        mp = dict(getattr(c, "map_panels", {}) or {})
        mp[key] = bool(on)
        c.map_panels = mp
        save_config(c)
        self.layers.sync()
        self.update_layout()

    def apply_saved_panels(self):
        """Panelen en hun plek zoals in de instellingen staan (na het laden van een profiel)."""
        mp = dict(getattr(self._core.cfg, "map_panels", {}) or {})
        for key, btn in (("brief", self.btn_brief), ("side", self.btn_side)):
            btn.setChecked(mp.get(key, True))
        for key, card in (("space", self.space), ("lightning", self.lightning), ("nextpass", self.nextpass)):
            if card.isHidden() == mp.get(key, True):
                self._show_card(key, mp.get(key, True))
        self.update_layout()

    def _lift_layers(self):
        """Lagen-paneel naar het hoofdvenster: dan ligt het altijd bovenop
        (ook boven de Overzicht-pop-up en de andere panelen)."""
        win = self.window()
        host = win.centralWidget() if hasattr(win, "centralWidget") and win.centralWidget() else None
        if host is not None and self.layers.parentWidget() is not host:
            vis = self.layers.isVisible()
            self.layers.setParent(host)
            self.layers.setVisible(vis)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.update_layout()

    def prepare_show(self):
        """Vóór het tonen (wissel van scherm): indeling en masker klaar."""
        if self.width() > 0:
            self.update_layout()

    def showEvent(self, ev):
        super().showEvent(ev)
        self._core.use_layer_profile("map")      # eigen lagen van de Kaart
        self.layers.sync()
        if self.btn_layers.isChecked():          # terug op de Kaart: Lagen weer tonen
            self.layers.show()
        self.update_layout()

    def hideEvent(self, ev):
        super().hideEvent(ev)
        if self.layers.parentWidget() is not self:   # ligt in het hoofdvenster: meeverbergen
            self.layers.hide()

    def update_layout(self):
        w, h, g = self.width(), self.height(), S.GAP
        side_w = S.SIDE_W if self.side.isVisible() else 0
        self.side.setGeometry(w - S.SIDE_W, 0, S.SIDE_W, self.side.preferred_height(h))
        # Briefing linksboven, de overige kaarten in een rij eronder (even breed)
        right = w - (side_w + g if side_w else 0)
        bw = max(560, min(820, right))
        self.brief.setFixedWidth(bw)
        self.brief.adjustSize()
        self.brief.move(0, 0)
        y = 0 if self.brief.isHidden() else self.brief.height() + 12
        cards = (self.space, self.lightning, self.nextpass)
        cw = 260                                        # oorspronkelijke breedte van de kaarten
        for card in cards:
            card.adjustSize()
        shown = [c for c in cards if not c.isHidden()]
        ch = max([c.sizeHint().height() for c in shown] or [0])
        x = 0
        for card in shown:                              # rij onder de Briefing; past het niet, dan een nieuwe rij
            if x and x + cw > bw:
                x, y = 0, y + ch + 12
            card.setGeometry(x, y, cw, ch)
            x += cw + 12
        from .movable import apply_pos
        apply_pos(self.brief, self.side, *cards)         # versleepte panelen: eigen plek
        self.layers.adjustSize()
        lw = self.layers.sizeHint().width()
        lh = self.layers.sizeHint().height()
        pos = QPoint((w - lw) // 2, h - lh)
        host = self.layers.parentWidget()
        if host is not None and host is not self:
            pos = self.mapTo(host, pos)
        self.layers.setGeometry(pos.x(), pos.y(), lw, lh)
        self.layers.raise_()
        self._update_mask()

    def _update_mask(self):
        region = QRegion()
        for wdg in (self.space, self.lightning, self.nextpass, self.brief, self.side, self.layers):
            if not wdg.isHidden() and wdg.parentWidget() is self:
                region = region.united(QRegion(wdg.geometry()))
        if region.isEmpty():
            region = QRegion(0, 0, 1, 1)
        self.setMask(region)
        from .window import share_mask
        share_mask(self, region)
