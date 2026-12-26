"""
HAMIOS 6 — Antenna Designer (was a program of its own until 6.11).

Left the antenna and the station; right one of the screens of hud/antenna_views.py, chosen with the buttons in
the dock. The calculations are in modules/antenna/, in the background through hud/antenna_model.py.
"""

from __future__ import annotations

from PySide6.QtCore import QLocale, QMarginsF, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QGuiApplication, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QHBoxLayout, QLabel, QPushButton,
                               QSlider, QStackedWidget, QVBoxLayout, QWidget)

from modules.antenna import cables as CB
from modules.antenna import designs as D
from modules.i18n import get_language
from modules.theme import CHECK_IMG


from . import antenna_views as V
from . import style as S
from .antenna_model import AntennaModel, far, kind_name, length, num
from .antenna_scene import scene
from .checks import CHECK_QSS
from .dock import PanelButton
from .glass import GlassPanel, caps_label, label
from .strings import t

TOOLS = [("pick", "grid"), ("design", "antennas"), ("graphs", "bands"), ("cables", "cable"), ("map", "map"), ("connect", "connect"), ("safety", "shield")]
LEFT_W = 262

_QSS = f"""
QComboBox, QDoubleSpinBox {{ background: rgba(255,255,255,0.05); color: {S.TEXT}; border: 1px solid rgba(255,255,255,0.12);
  border-radius: 8px; padding: 4px 8px; font-size: 12px; min-height: 20px; }}
QComboBox:hover, QDoubleSpinBox:hover {{ border-color: rgba(255,255,255,0.3); }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url("{CHECK_IMG['arrow']}"); width: 10px; height: 10px; }}
QComboBox::down-arrow:on {{ image: url("{CHECK_IMG['arrow_on']}"); }}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; }}
QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: rgba(255,255,255,0.14); }}
QSlider::sub-page:horizontal {{ height: 4px; border-radius: 2px; background: {S.ACCENT}; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: {S.ACCENT}; border: 1px solid {S.ACCENT_INK}; }}
QCheckBox {{ color: {S.TEXT_2}; font-size: 12px; spacing: 8px; background: transparent; }}
"""
_BTN = (f"QPushButton {{ color: {S.TEXT}; background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.12); border-radius: 8px;"
        f" padding: 5px 10px; font-size: 12px; }} QPushButton:hover {{ background: rgba(255,255,255,0.12); }}")
_SEG = (f"QPushButton {{ color: {S.TEXT_2}; background: transparent; border: none; border-radius: 6px; padding: 3px 8px; font-size: 12px; font-weight: 600; }}"
        f"QPushButton:checked {{ color: {S.ACCENT_INK}; background: {S.ACCENT}; }}")


class Dial(QWidget):
    """A slider with its name and value above it."""

    def __init__(self, name, show, moved, parent=None):
        super().__init__(parent)
        self._show, self._moved, self._map = show, moved, (0., 1.)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        h = QHBoxLayout()
        self.name = label(name, S.ui_font(12), S.TEXT_2)
        self.value = label("", S.mono_font(12, QFont.Weight.Bold), S.TEXT)
        h.addWidget(self.name)
        h.addStretch(1)
        h.addWidget(self.value)
        v.addLayout(h)
        self.bar = QSlider(Qt.Orientation.Horizontal)
        self.bar.setAccessibleName(name)
        self.bar.setFixedHeight(18)
        self.bar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bar.valueChanged.connect(self._slid)
        v.addWidget(self.bar)

    def put(self, val, lo, hi, step):
        self.bar.blockSignals(True)
        self._map = (lo, step)
        self.bar.setRange(0, max(1, round((hi - lo) / step)))
        self.bar.setValue(round((val - lo) / step))
        self.bar.blockSignals(False)
        self.value.setText(self._show(val))

    def _slid(self, i):
        lo, step = self._map
        v = round(lo + i * step, 3)
        self.value.setText(self._show(v))
        self._moved(v)


class Controls(GlassPanel):
    def __init__(self, model, page, parent=None):
        super().__init__(parent)
        self.m = model
        self._page = page
        self._busy = False
        self.setStyleSheet(_QSS + CHECK_QSS)
        out = QVBoxLayout(self)
        out.setContentsMargins(4, 12, 4, 12)
        body = QWidget()
        body.setStyleSheet("QWidget#antbody { background: transparent; }")
        body.setObjectName("antbody")
        v = QVBoxLayout(body)
        v.setContentsMargins(12, 0, 12, 0)
        v.setSpacing(9)
        self.v = v

        top = QHBoxLayout()
        top.addWidget(caps_label(t("ant.antenna")))
        top.addStretch(1)
        seg = GlassPanel(radius=8, fill=S.FIELD_FILL, stroke=S.FIELD_STROKE)
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(2, 2, 2, 2)
        sl.setSpacing(0)
        self.units = QButtonGroup(self)
        for u, n in (("m", "m"), ("ft", "ft"), ("in", "inch")):
            b = QPushButton(n)
            b.setCheckable(True)
            b.setStyleSheet(_SEG)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(t("ant.unit_tip"))
            b.clicked.connect(lambda _=False, q=u: self.m.set(unit=q))
            b.unit = u
            self.units.addButton(b)
            sl.addWidget(b)
        top.addWidget(seg)
        v.addLayout(top)

        self.kind = QComboBox()
        self.kind.setMaxVisibleItems(24)
        self.kind.setAccessibleName(t("ant.antenna"))
        last = None
        for k in D.KINDS:
            if last not in (None, k.group):
                self.kind.insertSeparator(self.kind.count())
            last = k.group
            self.kind.addItem(kind_name(k.key, self.m["elements"]), k.key)
        self.kind.activated.connect(lambda _i: self.m.set(kind=self.kind.currentData()))
        v.addWidget(self.kind)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.band = QComboBox()
        self.band.setMaxVisibleItems(16)
        self.band.setAccessibleName(t("ant.band"))
        self.band.activated.connect(lambda _i: self.m.set(band=self.band.currentData()))
        row.addWidget(self.band, 2)
        self.freq = QDoubleSpinBox()
        self.freq.setLocale(QLocale(get_language()))
        self.freq.setDecimals(3)
        self.freq.setSingleStep(.005)
        self.freq.setSuffix(" MHz")
        self.freq.setKeyboardTracking(False)
        self.freq.setAccessibleName(t("ant.freq"))
        self.freq.valueChanged.connect(lambda x: self._busy or self.m.set(f=round(x, 3)))
        row.addWidget(self.freq, 3)
        v.addLayout(row)

        unit = lambda: self.m["unit"]
        self.h_dial = Dial(t("ant.height"), lambda x: t("ant.on_ground") if x < .3 else far(x, unit()), lambda x: self.m.set(h=0. if x < .3 else x))
        self.radials = Dial(t("ant.nradials"), lambda x: f"{x:.0f}", lambda x: self.m.set(radials=int(x)))
        self.rlen = Dial(t("ant.lradials"), lambda x: length(x, unit(), 1), lambda x: self.m.set(rlen=x))
        self.side = Dial(t("ant.part.side"), lambda x: length(x, unit(), 1), lambda x: self.m.set(side=x))
        self.elements = Dial(t("ant.elements"), lambda x: f"{x:.0f}", lambda x: self.m.set(elements=int(x)))
        self.elements.setToolTip(t("ant.elements_tip"))
        for q in (self.elements, self.h_dial, self.radials, self.rlen, self.side):
            v.addWidget(q)
        self.multi = QCheckBox(t("ant.multiband"))
        self.multi.toggled.connect(lambda x: self._busy or self.m.set(multiband=x))
        v.addWidget(self.multi)
        self.wire = self._combo(v, "ant.wire", [(k, t(f"ant.wire.{k}")) for k in D.WIRES], "wire")
        self.soil = self._combo(v, "ant.soil", [(k, t(f"ant.soil.{k}")) for k in D.SOILS], "soil")
        self.region = self._combo(v, "ant.region", [(1, t("ant.region.1")), (2, t("ant.region.2"))], "region")

        v.addSpacing(4)
        v.addWidget(caps_label(t("ant.garden")))
        self.gl = Dial(t("ant.garden_l"), lambda x: far(x, unit()), lambda x: self.m.set(garden_l=int(x)))
        self.gw = Dial(t("ant.garden_w"), lambda x: far(x, unit()), lambda x: self.m.set(garden_w=int(x)))
        v.addWidget(self.gl)
        v.addWidget(self.gw)

        v.addSpacing(4)
        v.addWidget(caps_label(t("ant.station")))
        self.power = Dial(t("ant.tx_power"), lambda x: f"{x:.0f} W", lambda x: self.m.set(power=int(x)))
        v.addWidget(self.power)
        self.duty = self._combo(v, "ant.duty", [(k, t(f"ant.duty.{k}")) for k in ("ssb", "cw", "digi", "fm")], "duty")
        self.cable = self._combo(v, "ant.cable", [(c.name, c.name) for c in CB.CABLES], "cable")
        self.run = Dial(t("ant.run"), lambda x: far(x, unit()), lambda x: self.m.set(run=int(x)))
        v.addWidget(self.run)
        v.addStretch(1)
        out.addWidget(V.scroll(body), 1)

        foot = QVBoxLayout()
        foot.setContentsMargins(12, 6, 12, 0)
        foot.setSpacing(6)
        self.saved = QComboBox()
        self.saved.setAccessibleName(t("ant.kept"))
        self.saved.activated.connect(self._open_saved)
        foot.addWidget(self.saved)
        row = QHBoxLayout()
        row.setSpacing(6)
        for key, fn in (("ant.save", self.m.save_design), ("ant.sheet", page.save_sheet), ("ant.copy", page.copy_list)):
            b = QPushButton(t(key))
            b.setStyleSheet(_BTN)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(t(key + "_tip"))
            b.clicked.connect(lambda _=False, f=fn: f())
            row.addWidget(b)
        foot.addLayout(row)
        out.addLayout(foot)
        model.changed.connect(self.sync)
        self.sync()

    def _combo(self, v, name, items, key):
        h = QHBoxLayout()
        h.addWidget(label(t(name), S.ui_font(12), S.TEXT_2), 2)
        c = QComboBox()
        c.setMaxVisibleItems(24)
        c.setAccessibleName(t(name))
        for k, n in items:
            c.addItem(n, k)
        c.activated.connect(lambda _i: self.m.set(**{key: c.currentData()}))
        h.addWidget(c, 3)
        v.addLayout(h)
        return c

    def _open_saved(self, i):
        d = self.saved.itemData(i)
        if d is None:
            return
        if d < 0:
            cur = {k: self.m[k] for k in ("kind", "band", "f", "h", "elements")}
            hit = [j for j, it in enumerate(self.m["saved"]) if all(it.get(k, 3) == v for k, v in cur.items())]
            if hit:
                self.m.drop_design(hit[-1])
            self.sync()
        else:
            self.m.open_design(d)
            self._page.show_tool("design")

    def sync(self):
        s = self.m.st
        self._busy = True
        for b in self.units.buttons():
            b.setChecked(b.unit == s["unit"])
        self.kind.setCurrentIndex(self.kind.findData(s["kind"]))
        want = self.m.allowed_bands()
        if [self.band.itemData(i) for i in range(self.band.count())] != want:
            self.band.clear()
            for b in want:
                self.band.addItem("CB 27 MHz" if b == "CB" else b, b)
        self.band.setCurrentIndex(self.band.findData(s["band"]))
        lo, hi = D.bands(s["region"])[s["band"]]
        self.freq.setRange(lo, hi)
        self.freq.setValue(s["f"])
        lo, hi = self.m.height_range()
        self.h_dial.put(s["h"], lo, hi, .1)
        self.h_dial.setVisible(s["kind"] != "log")
        ground = s["kind"] in ("vertical", "vertical58") and s["h"] < .3
        self.radials.put(s["radials"], 0, 64, 1)
        self.rlen.put(s["rlen"], 1, max(10, round(75 / s["f"] * 1.1)), .1)
        self.radials.setVisible(ground)
        self.rlen.setVisible(ground)
        self.side.put(s["side"], 2, 15, .1)
        self.side.setVisible(s["kind"] == "log")
        self.elements.put(s["elements"], 2, D.yagi_max(s["band"]), 1)
        self.elements.setVisible(s["kind"] == "yagi")
        self.kind.setItemText(self.kind.findData("yagi"), kind_name("yagi", s["elements"]))
        self.multi.setChecked(bool(s["multiband"]))
        self.multi.setVisible(s["kind"] == "ocf")
        for c, k in ((self.wire, "wire"), (self.soil, "soil"), (self.region, "region"), (self.duty, "duty"), (self.cable, "cable")):
            c.setCurrentIndex(c.findData(s[k]))
        self.gl.put(s["garden_l"], 3, 80, 1)
        self.gw.put(s["garden_w"], 3, 80, 1)
        self.power.put(s["power"], 1 if s["power"] < 5 else 5, 1500, 1 if s["power"] < 5 else 5)
        self.run.put(s["run"], 1, 100, 1)
        self.saved.clear()
        self.saved.addItem(t("ant.kept") + f" ({len(s['saved'])})", None)
        for i, it in enumerate(s["saved"]):
            self.saved.addItem(self.m.saved_name(it), i)
        if any(all(it.get(k, 3) == s[k] for k in ("kind", "band", "f", "h", "elements")) for it in s["saved"]):
            self.saved.insertSeparator(self.saved.count())
            self.saved.addItem(t("ant.drop"), -1)
        self._busy = False


class AntennaPage(QWidget):
    backdrop = "blur"

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self.key = "antennas"
        self._core = core
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        cfg = core.cfg
        self.model = m = AntennaModel(cfg, getattr(core, "save_config", None), self)
        self.left = Controls(m, self, self)
        self.stack = QStackedWidget(self)
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.scene = V.SceneView(m)
        self.result = V.ResultView(m)
        self.result.setToolTip(t("ant.hop_tip"))
        self.grid = V.PickGrid(m)
        self.grid.chosen.connect(lambda _k: self.show_tool("design"))
        self.pages: dict = {}
        self.pages["pick"] = self._pick_page()
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        h.addWidget(self.scene, 27)
        h.addWidget(self.result, 15)
        self.pages["design"] = w
        self.pages["graphs"] = V.GraphView(m)
        self.pages["cables"] = self._cable_page()
        self.pages["map"] = V.MapView(m, lambda: (cfg.qth_lat, cfg.qth_lon))
        self.pages["connect"] = V.ConnectView(m)
        self.pages["safety"] = V.SafetyView(m)
        for k, _i in TOOLS:
            self.stack.addWidget(self.pages[k])
        core.qth_changed.connect(lambda *_a: self.pages["map"].update())
        self._buttons = []
        for k, ic in TOOLS:
            b = PanelButton(ic, t(f"ant.tool.{k}"), parent=self)
            b.setToolTip(t(f"ant.tool_tip.{k}"))
            b.clicked.connect(lambda _=False, q=k: self.show_tool(q))
            b.hide()
            self._buttons.append(b)
        self.tool = ""
        self.show_tool(m["view"] if m["view"] in self.pages else "pick")

    def dock_buttons(self):
        return self._buttons

    def _pick_page(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        h = QHBoxLayout()
        h.setSpacing(6)
        g = QButtonGroup(w)
        for k in ("all", "wire", "vertical", "beam", "rx"):
            b = QPushButton(t(f"ant.group.{k}"))
            b.setCheckable(True)
            b.setChecked(k == "all")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"QPushButton {{ color: {S.TEXT_2}; background: rgba(9,13,19,0.74); border: 1px solid rgba(255,255,255,0.18); border-radius: 8px;"
                            f" padding: 6px 12px; font-size: 12px; }} QPushButton:checked {{ color: {S.ACCENT}; border-color: {S.ACCENT}; background: rgba(60,38,10,0.9); }}")
            b.clicked.connect(lambda _=False, q=k: self._group(q))
            g.addButton(b)
            h.addWidget(b)
        note = QLabel(t("ant.pick_note"))
        note.setFont(S.ui_font(11))
        note.setStyleSheet(f"color: {S.TEXT_2}; background: transparent;")
        h.addSpacing(8)
        h.addWidget(note)
        h.addStretch(1)
        v.addLayout(h)
        v.addWidget(V.scroll(self.grid), 1)
        return w

    def _group(self, k):
        self.grid.group = k
        self.grid.fit()
        self.grid.update()

    def _cable_page(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        p = GlassPanel()
        v = QVBoxLayout(p)
        v.setContentsMargins(8, 12, 6, 10)
        v.setSpacing(6)
        top = QHBoxLayout()
        top.setContentsMargins(8, 0, 8, 0)
        top.addWidget(caps_label(t("ant.tool.cables")))
        self.cable_note = label("", S.ui_font(11), S.MUTED)
        top.addSpacing(8)
        top.addWidget(self.cable_note)
        top.addStretch(1)
        v.addLayout(top)
        self.cable_table = V.CableTable(self.model)
        v.addWidget(V.scroll(self.cable_table), 1)
        q = label("", S.ui_font(11), S.MUTED)
        q.setText(f"<span style='color:{S.GREEN}'>✓ {t('ant.chk.ok')}</span> &nbsp; <span style='color:{S.AMBER}'>~ {t('ant.chk.part')}</span> &nbsp;"
                  f" <span style='color:{S.RED}'>? {t('ant.chk.no')}</span> &nbsp; VF = velocity factor")
        q.setContentsMargins(8, 0, 0, 0)
        v.addWidget(q)
        h.addWidget(p, 58)
        h.addWidget(V.CableInfo(self.model), 42)
        note = lambda: self.cable_note.setText(t("ant.cable_unit", u="100 m" if self.model["unit"] == "m" else "100 ft"))
        self.model.changed.connect(note)
        note()
        return w

    def show_tool(self, k: str):
        for (q, _i), b in zip(TOOLS, self._buttons):
            b.setChecked(q == k)
        self.model.want_more = k == "graphs"
        if k != self.tool:
            self.tool = k
            self.stack.setCurrentWidget(self.pages[k])
            self.model.set(view=k)
        if self.isVisible():
            self.model.refresh()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.model.refresh()                         # nothing is calculated before the page is opened

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        g = S.GAP
        self.left.setGeometry(0, 0, LEFT_W, self.height())
        self.stack.setGeometry(LEFT_W + g, 0, max(100, self.width() - LEFT_W - g), self.height())

    # ── building sheet ────────────────────────────────────────────────────────
    def sheet_lines(self) -> list:
        m = self.model
        o = m.out
        d, u = o.d, m["unit"]
        z = V.z_text(o.res.z)
        lines = [(t("ant.freq"), f"{num(d.f, 3)} MHz ({m['band']})"), (t("ant.height"), t("ant.on_ground") if d.h < .3 else far(d.h, u)),
                 (t("ant.gain"), f"{num(o.res.gain)} dBi, {o.res.el}°")]
        if not d.rx:
            lines += [(t("ant.imp"), f"{z} Ω"), ("SWR", num(o.swr_now()) if o.swr_now() else t("ant.tuner"))]
        lines += [(t("ant.balun"), V.match_name(d)), (t("ant.choke"), V.choke(d)[1] if V.choke(d)[0] == "in" else self.pages["connect"].place(d))]
        if not d.rx:
            lines.append((t("ant.safe_d"), f"{far(self.pages['safety'].numbers(o)[1], u)} ({m['power']} W, {t('ant.duty.' + m['duty'])})"))
        return lines

    def copy_list(self):
        if self.model.out is None:
            return
        o, u = self.model.out, self.model["unit"]
        rows = [f"{kind_name(o.d.kind, self.model['elements'])} · {self.model['band']}"] + [f"{a}: {b}{' (' + n + ')' if n else ''}" for a, b, n, _c in V.cut_list(o, u)]
        rows += [f"{a}: {b}" for a, b in self.sheet_lines()]
        QGuiApplication.clipboard().setText("\n".join(rows))

    def save_sheet(self, path: str = ""):
        if self.model.out is None:
            return None
        if not path:
            name = f"{kind_name(self.model['kind'], self.model['elements'])} {self.model['band']}.pdf".replace("/", "-")
            path, _f = QFileDialog.getSaveFileName(self, t("ant.sheet"), name, "PDF (*.pdf)")
            if not path:
                return None
            ask = True
        else:
            ask = False
        w = QPdfWriter(path)
        w.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        w.setPageOrientation(QPageLayout.Orientation.Portrait)
        w.setPageMargins(QMarginsF(14, 14, 14, 14), QPageLayout.Unit.Millimeter)
        w.setResolution(150)
        w.setTitle(kind_name(self.model["kind"], self.model["elements"]))
        p = QPainter(w)
        k = w.width() / 760
        p.scale(k, k)
        self.paint_sheet(p, 760, w.height() / k)
        p.end()
        if ask:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        return path

    def paint_sheet(self, p, W, H):
        from . import antenna_paint as G
        m = self.model
        o, u = m.out, m["unit"]
        ink, grey = "#14202b", "#5b6b78"
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        G.text(p, 0, 16, f"{kind_name(o.d.kind, self.model['elements'])} · {m['band']}", G.disp(26), ink)
        G.text(p, W, 16, "HAMIOS 6 · Antenna Designer", G.ui(12), grey, "r")
        im = QImage(int(W * 2), 760, QImage.Format.Format_RGB32)         # the scene as a picture: small file, looks as on screen
        q = QPainter(im)
        q.scale(2, 2)
        scene(q, QRectF(0, 0, W, 380), o.res, self.scene.az, self.scene.el, self.scene.zoom, "current", u, day=m["sky"] == "day")
        q.end()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(QRectF(0, 40, W, 380), im)
        y = 446.

        def table(title, rows, y):
            G.caps(p, 0, y, title, grey, 12)
            y += 24
            for i, r in enumerate(rows):
                if i % 2 == 0:
                    p.fillRect(QRectF(0, y - 11, W, 22), QColor("#eef3f6"))
                G.text(p, 8, y, r[0], G.ui(13, G.MED), ink, fit=W * .36)
                G.text(p, W * .39, y, r[1], G.ui(13, G.DEMI), ink, fit=W * (.34 if len(r) > 2 and r[2] else .60))
                if len(r) > 2 and r[2]:
                    G.text(p, W - 8, y, r[2], G.ui(11), grey, "r", fit=W * .26)
                y += 22
            return y + 14
        y = table(t("ant.cutlist"), V.cut_list(o, u), y)
        y = table(t("ant.result"), self.sheet_lines(), y)
        for k in ("cut.place",) * (o.d.kind == "yagi") + ("cut.note", "dg.touch", "dg.line", "dg.storm"):
            s = t("ant." + k) + (f": {t('ant.' + k + '2')}" if k.startswith("dg") else "")
            y += G.wrap(p, 0, y, W, "• " + s, G.ui(11), grey) + 4
        p.setPen(QPen(QColor(grey), .6))
        G.text(p, 0, H - 10, t("ant.sheet_foot"), G.ui(10), grey, fit=W)


