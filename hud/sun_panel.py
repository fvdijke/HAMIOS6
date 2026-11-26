"""
HAMIOS 6 — Space view: zonnevlekken.

Links de actuele opname van de zon van NASA SDO (te kiezen: zonnevlekken
HMI-continuüm, magnetogram, AIA 171 Å corona), rechts het zonnevlekkengetal,
het aantal actieve regio's met vlekken (NOAA SWPC solar_regions.json) en de
grootste regio's met hun magnetische klasse en flare-kansen.

Alles wordt in een achtergrondthread opgehaald (elke 30 minuten) en in
config/sun/ bewaard, zodat het paneel ook direct na het opstarten iets toont.
"""

from __future__ import annotations

import json
import os
import urllib.request

from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from modules._appdir import APP_DIR
from modules.version import USER_AGENT

from .qtutil import on
from . import style as S
from .glass import GlassPanel, caps_label, label
from .strings import t

SDO = "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_512_{code}.jpg"
IMAGES = [("spots", "HMIIF"), ("mag", "HMIB"), ("corona", "0171")]
REGIONS_URL = "https://services.swpc.noaa.gov/json/solar_regions.json"
SUN_DIR = os.path.join(APP_DIR, "config", "sun")


def _get(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def summarize(regions: list) -> dict:
    """NOAA-regio's → samenvatting van de laatste dag met vlekgegevens."""
    days = sorted({r.get("observed_date", "") for r in regions if r.get("number_spots") is not None}, reverse=True)
    if not days:
        return {"date": "", "regions": [], "count": 0, "spots": 0}
    day = days[0]
    cur = [r for r in regions if r.get("observed_date") == day and (r.get("number_spots") or 0) > 0]
    cur.sort(key=lambda r: -(r.get("area") or 0))
    return {
        "date": day,
        "regions": cur,
        "count": len(cur),
        "spots": sum(r.get("number_spots") or 0 for r in cur),
        "m_prob": max([r.get("m_flare_probability") or 0 for r in cur] or [0]),
        "x_prob": max([r.get("x_flare_probability") or 0 for r in cur] or [0]),
    }


_RUNNING: set = set()                  # threads leven los van het paneel (geen crash bij sluiten)


class _Fetch(QThread):
    done = Signal(dict)

    def run(self):
        os.makedirs(SUN_DIR, exist_ok=True)
        out = {}
        for key, code in IMAGES:
            path = os.path.join(SUN_DIR, f"{key}.jpg")
            try:
                data = _get(SDO.format(code=code))
                if len(data) > 1000:
                    with open(path + ".tmp", "wb") as f:
                        f.write(data)
                    os.replace(path + ".tmp", path)
            except Exception as e:                     # offline: oude opname blijft
                print(f"sun: {key} niet opgehaald: {e}")
        try:
            regions = json.loads(_get(REGIONS_URL).decode("utf-8", "replace"))
            with open(os.path.join(SUN_DIR, "regions.json"), "w", encoding="utf-8") as f:
                json.dump(regions, f)
            out["regions"] = regions
        except Exception as e:
            print(f"sun: regio's niet opgehaald: {e}")
        self.done.emit(out)


class SunPanel(GlassPanel):
    """Zonnevlekken: opname van de zon + getallen."""

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        self._kind = "spots"
        self._thread = None
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 12)
        v.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(caps_label(t("sun.title")))
        head.addStretch(1)
        self.group = QButtonGroup(self)
        for key, _code in IMAGES:
            b = QPushButton(t(f"sun.img.{key}"))
            b.setCheckable(True)
            b.setChecked(key == self._kind)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(S.ui_font(11))
            b.setStyleSheet(f"QPushButton {{ color: {S.MUTED}; background: transparent; border: none;"
                            " border-radius: 7px; padding: 3px 8px; }"
                            f"QPushButton:checked {{ color: {S.ACCENT}; background: rgba(255,154,31,0.14); }}")
            b.clicked.connect(lambda _=False, k=key: self._show(k))
            self.group.addButton(b)
            head.addWidget(b)
        v.addLayout(head)

        row = QHBoxLayout()
        row.setSpacing(14)
        self.img = QLabel()
        self.img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img.setStyleSheet("background: transparent;")
        self.img.setToolTip(t("sun.img_tip"))
        row.addWidget(self.img, 0, Qt.AlignmentFlag.AlignTop)
        facts = QVBoxLayout()
        facts.setSpacing(2)
        facts.addWidget(label(t("sun.ssn"), S.ui_font(11), S.MUTED))
        self.ssn = label("—", S.mono_font(26, QFont.Weight.Bold), S.AMBER)
        facts.addWidget(self.ssn)
        facts.addSpacing(6)
        self.counts = label("", S.ui_font(12), S.TEXT_2)
        self.counts.setWordWrap(True)
        facts.addWidget(self.counts)
        self.flares = label("", S.ui_font(12), S.TEXT_2)
        self.flares.setWordWrap(True)
        self.flares.setTextFormat(Qt.TextFormat.RichText)
        facts.addWidget(self.flares)
        facts.addStretch(1)
        row.addLayout(facts, 1)
        v.addLayout(row)

        self.table = label("", S.mono_font(11), S.TEXT_2)
        self.table.setTextFormat(Qt.TextFormat.RichText)
        self.table.setWordWrap(True)
        v.addWidget(self.table)
        v.addStretch(1)
        self.src = label(t("sun.src"), S.ui_font(10), S.MUTED)
        v.addWidget(self.src)

        on(self, core.solar_updated, lambda _d: self._update_ssn())
        self._load_cached()
        self._update_ssn()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._apply_interval()                           # Instellingen → Resources
        on(self, core.intervals_changed, self._apply_interval)
        on(self, core.source_refresh_requested, lambda k: self.refresh() if k == "sun" else None)
        QTimer.singleShot(1500, self, self.refresh)

    # ── gegevens ─────────────────────────────────────────────────────────────
    def refresh(self):
        try:
            if self._thread is not None and self._thread.isRunning():
                return
        except RuntimeError:                    # vorige thread al opgeruimd
            pass
        th = _Fetch()                       # geen parent: mag doorlopen als het paneel weg is
        th.done.connect(self._on_fetched)
        _RUNNING.add(th)
        th.finished.connect(lambda t=th: (_RUNNING.discard(t), t.deleteLater()))
        self._thread = th
        th.start()

    def _load_cached(self):
        try:
            with open(os.path.join(SUN_DIR, "regions.json"), encoding="utf-8") as f:
                self._set_regions(json.load(f))
        except (OSError, ValueError):
            self._set_regions([])
        self._show(self._kind)

    def _apply_interval(self):
        from .sources import minutes
        self._timer.start(max(60_000, int(minutes(self._core.cfg, "sun") * 60_000)))

    def _on_fetched(self, out: dict):
        try:
            self.isVisible()                    # paneel al opgeruimd? dan niets doen
        except RuntimeError:
            return
        self._core.mark_source("sun", bool(out))
        if "regions" in out:
            self._set_regions(out["regions"])
        self._show(self._kind)

    def _update_ssn(self):
        ssn = (self._core.solar or {}).get("ssn")
        self.ssn.setText(str(ssn) if ssn not in (None, "") else "—")

    def _set_regions(self, regions: list):
        s = summarize(regions)
        if not s["date"]:
            self.counts.setText(t("sun.no_data"))
            self.flares.setText("")
            self.table.setText("")
            return
        self.counts.setText(t("sun.counts", n=s["count"], spots=s["spots"], date=s["date"]))
        mp, xp = s.get("m_prob", 0), s.get("x_prob", 0)
        mc = S.RED if mp >= 50 else (S.AMBER if mp >= 20 else S.TEXT_2)
        xc = S.RED if xp >= 10 else S.TEXT_2
        self.flares.setText(f"{t('sun.flare_prob')} <span style='color:{mc}'>M {mp}%</span>"
                            f" · <span style='color:{xc}'>X {xp}%</span>")
        rows = [f"<tr><td style='color:{S.MUTED}; padding-right:10px'>{t('sun.col.region')}</td>"
                f"<td style='color:{S.MUTED}; padding-right:10px'>{t('sun.col.loc')}</td>"
                f"<td style='color:{S.MUTED}; padding-right:10px'>{t('sun.col.spots')}</td>"
                f"<td style='color:{S.MUTED}; padding-right:10px'>{t('sun.col.area')}</td>"
                f"<td style='color:{S.MUTED}'>{t('sun.col.mag')}</td></tr>"]
        for r in s["regions"][:5]:
            mag = r.get("mag_class") or "—"
            mcol = S.RED if "d" in mag.lower() or "g" in mag.lower() else S.TEXT_2   # complex = flare-gevoelig
            rows.append(f"<tr><td style='color:{S.CYAN_LIGHT}; padding-right:10px'>{r.get('region', '')}</td>"
                        f"<td style='padding-right:10px'>{r.get('location', '')}</td>"
                        f"<td style='padding-right:10px'>{r.get('number_spots') or 0}</td>"
                        f"<td style='padding-right:10px'>{r.get('area') or '—'}</td>"
                        f"<td style='color:{mcol}'>{mag}</td></tr>")
        self.table.setText("<table cellspacing='0'>" + "".join(rows) + "</table>")

    def _show(self, kind: str):
        self._kind = kind
        path = os.path.join(SUN_DIR, f"{kind}.jpg")
        pm = QPixmap(path)
        if pm.isNull():
            self.img.setText(t("sun.loading"))
            self.img.setFixedSize(170, 170)
            return
        side = max(120, min(220, self.height() // 2 - 20 if self.height() > 0 else 180))
        self.img.setFixedSize(side, side)
        self.img.setPixmap(pm.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._show(self._kind)
