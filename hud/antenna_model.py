"""Antenna Designer — the chosen antenna and station (kept in the settings) and the calculations in the background."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QObject, QThread, QTimer, Signal

from modules.antenna import analysis as A
from modules.antenna import cables as CB
from modules.antenna import designs as D
from modules.i18n import get_language
from modules.qthreads import keep_thread_alive

DEFAULTS = {"kind": "dipole", "band": "20m", "f": 14.175, "h": 10.0, "soil": "average", "wire": "bare", "radials": 16, "rlen": 5.0,
            "multiband": False, "side": 5.0, "elements": 3, "power": 100, "duty": "ssb", "cable": "RG-213/U", "run": 25, "unit": "m",
            "heading": 0, "region": 1, "garden_l": 15, "garden_w": 10, "saved": [], "view": "pick", "mode": "current", "sky": "night"}
DESIGN = ("kind", "band", "f", "h", "soil", "wire", "radials", "rlen", "multiband", "side", "elements")     # what a saved antenna holds


def num(v: float, n: int = 1) -> str:
    s = f"{v:.{n}f}".replace("-", "−")
    return s if get_language() == "en" else s.replace(".", ",")


def length(m: float, unit: str = "m", n: int = 2) -> str:
    """Metres, feet with inches, or inches."""
    if unit == "in":
        return num(m / .0254, 1) + "″"
    if unit == "ft":
        half = round(m / .0254 * 2)
        f, r = divmod(half, 24)
        return f"{f}′ {r // 2}{'½' if r % 2 else ''}″"
    return num(m, n) + " m"


def far(m: float, unit: str = "m") -> str:
    """A round distance or height."""
    return num(m, 0 if abs(m) >= 20 or abs(m - round(m)) < .05 else 1) + " m" if unit == "m" else f"{m / .3048:.0f} ft"


class Out:
    """All that the screens draw for one antenna."""

    def __init__(self, st: dict):
        self.st = st
        self.res = analyse(st)
        d = self.d = self.res.d
        self.lo, self.hi = D.bands(st["region"])[st["band"]]
        w = max(self.hi - self.lo, .004 * d.f)
        self.f0, self.f1 = self.lo - .2 * w, self.hi + .2 * w
        self.f, self.z, self.swr = A.sweep(d, st["soil"], self.f0, self.f1)
        self.ref = None if st["kind"] == "dipole" or d.rx else A.analyse("dipole", d.f, max(d.h, D.default_height("dipole", d.f)), st["soil"])
        self.heights = self.maps = self.radials = None

    def swr_now(self):
        return None if self.swr is None else float(np.interp(self.d.f, self.f, self.swr))

    def more(self):
        """The slower part of the graphs: gain against height, or efficiency against the number of radials."""
        d, st = self.d, self.st
        if d.on_ground and d.radials:
            r = self.res
            R0 = r.z.real - r.r_ground
            ns = [0, 1, 2, 4, 8, 16, 32, 64, 120]
            top = d.wires[0].pts[1][2]
            self.radials = (ns, {L: [R0 / (R0 + A.ground_loss(d.f, top, n, L, st["soil"])) for n in ns]
                                 for L in sorted({round(A.C / d.f / 4, 1), d.radials[1], 2.5})})
            return self
        if d.kind == "log":
            return self
        lo = max(D.min_height(d.kind, d.f), .5)
        self.heights = np.linspace(lo, max(lo + 8, min(30., 1.6 * A.C / d.f + 6)), 13)
        cols = []
        for h in self.heights:
            q = D.make(d.kind, d.f, float(h), d.scale, st["wire"], None, st["multiband"], st["side"], st["elements"])
            cols.append(A.Result(q, st["soil"], quick=True).dbi(np.maximum(np.arange(61), .5), self.res.az))
        self.maps = np.stack(cols, 1)
        return self


def analyse(st: dict):
    ground = st["kind"] in ("vertical", "vertical58") and st["h"] < .3
    return A.analyse(st["kind"], round(st["f"], 4), 0. if ground else round(st["h"], 2), st["soil"], st["wire"],
                     (int(st["radials"]), round(st["rlen"], 2)) if ground else None, bool(st["multiband"]) and st["kind"] == "ocf",
                     round(st["side"], 2) if st["kind"] == "log" else 5.0, int(st["elements"]) if st["kind"] == "yagi" else 3)


def kind_name(kind: str, elements: int = 3) -> str:
    from .strings import t
    return t(f"ant.k.{kind}", n=elements) if kind == "yagi" else t(f"ant.k.{kind}")


class _Job(QThread):
    out = Signal(object)

    def __init__(self, fn):
        super().__init__()
        self._fn = fn

    def run(self):
        try:
            for r in self._fn():
                if self.isInterruptionRequested():
                    return
                self.out.emit(r)
        except Exception as e:                     # never take HAMIOS down with a calculation
            print(f"Antenna Designer: {type(e).__name__}: {e}")


class AntennaModel(QObject):
    changed = Signal()              # a setting changed (labels may follow at once)
    ready = Signal()                # self.out is new
    picks_changed = Signal(str)     # one antenna of the chooser is calculated

    def __init__(self, cfg, save=None, parent=None):
        super().__init__(parent)
        self._cfg, self._save = cfg, save
        self.st = dict(DEFAULTS)
        old = getattr(cfg, "antenna_designer", None) or {}
        for k, v in old.items():
            if k in DEFAULTS and isinstance(v, (int, float) if isinstance(DEFAULTS[k], (int, float)) else type(DEFAULTS[k])):
                self.st[k] = v
        if self.st["kind"] not in D.BY_KEY or self.st["band"] not in D.BANDS:
            self.st = dict(DEFAULTS)
        if self.st["cable"] not in CB.BY_NAME:
            self.st["cable"] = DEFAULTS["cable"]
        self._fit()
        self.out: Out | None = None
        self.busy = False
        self.picks: dict = {}
        self._pick_sig = None
        self._job = self._pick_job = None
        self._again = False
        self.want_more = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._start)
        self._store = QTimer(self)
        self._store.setSingleShot(True)
        self._store.setInterval(1500)
        self._store.timeout.connect(self._keep)

    # ── settings ──────────────────────────────────────────────────────────────
    def __getitem__(self, k):
        return self.st[k]

    def allowed_bands(self, kind=None):
        return list(D.BY_KEY[kind or self.st["kind"]].bands or D.BANDS)

    def height_range(self):
        f = self.st["f"]
        lo = D.min_height(self.st["kind"], f)
        return lo, max(30., round(lo + 12))

    def _fit(self):
        """Keep band, frequency and height within what this antenna allows."""
        s = self.st
        if s["band"] not in self.allowed_bands():
            s["band"] = self.allowed_bands()[0]
        lo, hi = D.bands(s["region"])[s["band"]]
        if not lo <= s["f"] <= hi:
            s["f"] = round((lo + hi) / 2, 3)
        s["elements"] = min(max(int(s["elements"]), 2), D.yagi_max(s["band"]))
        lo, hi = self.height_range()
        s["h"] = min(max(s["h"], lo), hi)

    def set(self, **kw):
        s = self.st
        kw = {k: v for k, v in kw.items() if s[k] != v}
        if not kw:
            return
        s.update(kw)
        if "kind" in kw or "band" in kw:
            if s["band"] not in self.allowed_bands():
                s["band"] = self.allowed_bands()[0]
            if "f" not in kw:
                lo, hi = D.bands(s["region"])[s["band"]]
                s["f"] = round((lo + hi) / 2, 3)
            if "h" not in kw:
                s["h"] = D.default_height(s["kind"], s["f"])
            if s["kind"] in ("vertical", "vertical58") and "rlen" not in kw:
                s["rlen"] = round(min(.125 * A.C / s["f"], 10), 1)
        self._fit()
        self.changed.emit()
        self._store.start()
        if any(k in DESIGN or k == "region" for k in kw):
            self._timer.start()

    def _keep(self):
        self._cfg.antenna_designer = {k: v for k, v in self.st.items() if DEFAULTS[k] != v}
        if self._save:
            self._save(self._cfg)

    def saved_name(self, it: dict) -> str:
        return f"{kind_name(it['kind'], it.get('elements', 3))} · {it['band']} · {far(it['h'], self.st['unit'])}"

    def save_design(self):
        it = {k: self.st[k] for k in DESIGN}
        if it not in self.st["saved"]:
            self.st["saved"] = [*self.st["saved"], it][-40:]
            self._keep()
            self.changed.emit()

    def drop_design(self, i: int):
        self.st["saved"] = [q for j, q in enumerate(self.st["saved"]) if j != i]
        self._keep()
        self.changed.emit()

    def open_design(self, i: int):
        it = self.st["saved"][i]
        if it.get("kind") in D.BY_KEY:
            self.set(**{k: it.get(k, DEFAULTS[k]) for k in DESIGN if k in it or k == "elements"})

    # ── calculations ──────────────────────────────────────────────────────────
    def current(self) -> bool:
        return self.out is not None and all(self.out.st[k] == self.st[k] for k in DESIGN)

    def refresh(self):
        if not self.current() or (self.want_more and self.out.heights is None and self.out.radials is None and not self.out.st.get("_more")):
            self._start()

    def _start(self):
        if self._job is not None:
            self._again = True
            return
        st, more = dict(self.st), self.want_more

        def work():
            o = Out(st)
            yield o
            if more:
                o.more()
                o.st["_more"] = True
                yield o
        self.busy = True
        j = self._job = keep_thread_alive(_Job(work))
        j.out.connect(self._got)
        j.finished.connect(self._done)
        j.start()

    def _got(self, o):
        self.out = o
        self.ready.emit()

    def _done(self):
        self._job = None
        self.busy = False
        if self._again:
            self._again = False
            self._start()

    def load_picks(self):
        """Every antenna on this band, one after the other, at its usual height."""
        s = self.st
        sig = (s["band"], s["soil"], s["region"], s["wire"], s["elements"])
        if sig == self._pick_sig:
            return
        if self._pick_job is not None:
            self._pick_job.requestInterruption()
        self._pick_sig, self.picks = sig, {}
        lo, hi = D.bands(s["region"])[s["band"]]
        f = round((lo + hi) / 2, 3)
        kinds = [k.key for k in D.KINDS if not k.bands or s["band"] in k.bands]

        def work():
            for k in kinds:
                yield sig, k, A.analyse(k, f, D.default_height(k, f), sig[1], sig[3], elements=sig[4] if k == "yagi" else 3)
        j = self._pick_job = keep_thread_alive(_Job(work))
        j.out.connect(self._got_pick)
        j.start()

    def _got_pick(self, r):
        sig, k, res = r
        if sig == self._pick_sig:
            self.picks[k] = res
            self.picks_changed.emit(k)

    def stop(self):
        for j in (self._job, self._pick_job):
            if j is not None:
                j.requestInterruption()
        self._again = False
        if self._store.isActive():
            self._store.stop()
            self._keep()

    # ── station ───────────────────────────────────────────────────────────────
    def line(self, swr: float = 1.0):
        """(cable, matched loss dB, loss with this SWR dB, watts at the antenna)."""
        s = self.st
        c = CB.pick(s["cable"])
        m = c.loss100(s["f"]) * s["run"] / 100
        tot = CB.total_loss(m, min(max(swr, 1.0), 50))
        return c, m, tot, s["power"] * 10 ** (-tot / 10)

    def coax_swr(self) -> float:
        v = self.out.swr_now() if self.out else None
        return v if v else 1.0
