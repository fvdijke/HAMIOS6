"""
HAMIOS 6 — own frequencies in the Listen lists.

  UserFreqEditor  form (HUD sheet) to add or edit one entry, with Delete
  UserFreqBar     "★ Eigen" filter + "+ Eigen" button for a list's filter row
  notifier()      one signal for all lists when the own list changes
  attach(view)    right-click menu on a list: edit/delete own rows, copy others
  detail(e, tab)  an own entry as detail for the right-hand panel

The entries themselves live in modules/user_freqs (own file in config/).
"""

from __future__ import annotations

import datetime as _dt

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QMenu,
                               QPushButton, QVBoxLayout, QWidget)

from modules import user_freqs as UF

from . import style as S
from .glass import label
from .listen_common import pill
from .strings import t

STAR = "★"


class _Notifier(QObject):
    changed = Signal(str)          # id of the entry added/edited ('' = removed or several)


_N: list[_Notifier] = []


def notifier() -> _Notifier:
    if not _N:
        _N.append(_Notifier())
    return _N[0]


def changed(entry_id: str = ""):
    notifier().changed.emit(entry_id or "")


# ── time ────────────────────────────────────────────────────────────────────
def minutes(e: dict) -> tuple[int, int] | None:
    """(start, end) in minutes UTC, or None when the entry has no time (always)."""
    u = e.get("utc", "")
    if not u:
        return None
    a, b = u.split("-")
    return int(a[:2]) * 60 + int(a[2:]), int(b[:2]) * 60 + int(b[2:])


def on_day(e: dict, weekday: int) -> bool:
    d = (e.get("days") or "").strip()
    return not d or not d.isdigit() or str(weekday + 1) in d


def active(e: dict, now: _dt.datetime | None = None) -> bool:
    now = now or _dt.datetime.now(_dt.timezone.utc)
    if not on_day(e, now.weekday()):
        return False
    mm = minutes(e)
    if mm is None:
        return True
    m, (a, b) = now.hour * 60 + now.minute, mm
    return a <= m < b if b > a else (m >= a or m < b)


def matches(e: dict, q: str) -> bool:
    q = q.strip().lower().replace(",", ".")
    return not q or q in f"{e['khz']:g} {e['name']} {e['mode']} {e['note']} {t('listen.own')}".lower()


def radio_mode(e: dict) -> str:
    return e.get("mode") or ("AM" if e["khz"] < 30000 else "FM")


# ── detail ──────────────────────────────────────────────────────────────────
def detail(e: dict, tab: str) -> dict:
    from modules import qtime as QT
    mode = radio_mode(e)
    on = active(e)
    if e.get("utc"):
        when = QT.from_utc_range(e["utc"])
        status = (t("listen.on_air_now"), S.GREEN) if on else (t("listen.off_now"), S.MUTED)
    else:
        when, status = t("listen.own_always"), (t("listen.own"), S.ACCENT)
    return {
        "big": f"{e['khz']:g} kHz", "name": f"{STAR} {e['name'] or t('listen.own')}",
        "info": " · ".join(x for x in (t("listen.own"), mode) if x),
        "facts": [(QT.zone_label(), when, None),
                  (t("listen.fact.days"), e.get("days") or t("listen.daily"), None),
                  (t("listen.fact.mode"), mode, None),
                  (t("listen.fact.status"), status[0], status[1])],
        "note": e.get("note", ""),
        "tunes": [(t("listen.tune_khz", khz=f"{e['khz']:g}", mode=mode), int(round(e["khz"] * 1000)), mode)],
        "fav": {"khz": e["khz"], "name": e["name"], "mode": mode, "tab": tab, "user": e["id"]},
        "user": e,
    }


# ── form ────────────────────────────────────────────────────────────────────
class UserFreqEditor(QDialog):
    """Add (entry without id) or edit an own frequency."""

    def __init__(self, entry: dict | None = None, parent=None):
        super().__init__(parent)
        self.entry = dict(entry or {})
        editing = bool(self.entry.get("id"))
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(12)
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.khz = QLineEdit(f"{self.entry['khz']:g}" if self.entry.get("khz") else "")
        self.khz.setPlaceholderText("6070")
        self.name = QLineEdit(self.entry.get("name", ""))
        self.name.setPlaceholderText(t("ufreq.name_ph"))
        self.mode = QComboBox()
        self.mode.setEditable(True)
        self.mode.addItems(UF.MODES)
        self.mode.setCurrentText(self.entry.get("mode") or "AM")
        self.utc = QLineEdit(self.entry.get("utc", ""))
        self.utc.setPlaceholderText(t("ufreq.utc_ph"))
        self.days = QLineEdit(self.entry.get("days", ""))
        self.days.setPlaceholderText(t("ufreq.days_ph"))
        self.note = QLineEdit(self.entry.get("note", ""))
        for key, w in (("khz", self.khz), ("name", self.name), ("mode", self.mode), ("utc", self.utc),
                       ("days", self.days), ("note", self.note)):
            form.addRow(label(t(f"ufreq.{key}"), S.ui_font(13), S.TEXT_2), w)
        # in which Listen lists it shows (new entries: all of them)
        lists_row = QHBoxLayout()
        lists_row.setSpacing(14)
        self.lists: dict[str, QCheckBox] = {}
        cur = self.entry.get("lists", UF.LISTS)
        for key in UF.LISTS:
            cb = QCheckBox(t(f"ufreq.list.{key}"))
            cb.setChecked(key in cur)
            lists_row.addWidget(cb)
            self.lists[key] = cb
        lists_row.addStretch(1)
        form.addRow(label(t("ufreq.lists"), S.ui_font(13), S.TEXT_2), lists_row)
        v.addLayout(form)
        v.addWidget(label(t("ufreq.own_file"), S.ui_font(12), S.MUTED))
        self.msg = label("", S.ui_font(12), S.RED)
        v.addWidget(self.msg)
        v.addStretch(1)
        row = QHBoxLayout()
        if editing:
            self.del_btn = QPushButton(t("ufreq.delete"))
            self.del_btn.setStyleSheet(f"QPushButton {{ color: {S.RED}; }}")
            self.del_btn.clicked.connect(self._delete)
            row.addWidget(self.del_btn)
        row.addStretch(1)
        cancel = QPushButton(t("set6.close"))
        cancel.clicked.connect(self.reject)
        self.ok_btn = QPushButton(t("ufreq.save") if editing else t("ufreq.add"))
        self.ok_btn.setDefault(True)
        self.ok_btn.setFont(S.ui_font(13, QFont.Weight.DemiBold))
        self.ok_btn.clicked.connect(self._ok)
        row.addWidget(cancel)
        row.addWidget(self.ok_btn)
        v.addLayout(row)
        self.setStyleSheet("QLineEdit, QComboBox { min-height: 30px; padding: 2px 8px; }")

    def _ok(self):
        try:
            khz = float(self.khz.text().strip().lower().replace("khz", "").replace(",", "."))
        except ValueError:
            khz = 0
        if not 1 <= khz <= 3_000_000:
            self.msg.setText(t("ufreq.need_freq"))
            return
        lists = [k for k, cb in self.lists.items() if cb.isChecked()]
        if not lists:
            self.msg.setText(t("ufreq.need_list"))
            return
        utc = self.utc.text().strip()
        if utc and not UF.norm_utc(utc):
            self.msg.setText(t("ufreq.bad_utc"))
            return
        self.entry = UF.put(dict(self.entry, khz=khz, name=self.name.text(), mode=self.mode.currentText(),
                                 utc=UF.norm_utc(utc), days=self.days.text(), note=self.note.text(),
                                 lists=lists))
        changed(self.entry["id"])                     # lists re-sort and jump to it
        self.accept()

    def _delete(self):
        UF.remove(self.entry["id"])
        self.entry = {}
        changed()
        self.accept()


def open_editor(anchor: QWidget, entry: dict | None = None):
    from .sheet import open_sheet
    dlg = UserFreqEditor(entry)
    title = t("ufreq.edit_title") if (entry or {}).get("id") else t("ufreq.title")
    open_sheet(anchor, dlg, title, size=(620, 520))
    return dlg


# ── filter row + menu ───────────────────────────────────────────────────────
class UserFreqBar(QWidget):
    """'★ Eigen' (only own) and '+ Eigen' for a list's filter row."""

    toggled = Signal(bool)

    def __init__(self, anchor: QWidget, prefill=None, parent=None):
        super().__init__(parent)
        self._anchor, self._prefill = anchor, prefill
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self.only = pill(f"{STAR} {t('listen.own')}")
        self.only.setToolTip(t("ufreq.only_tip"))
        self.only.toggled.connect(self.toggled.emit)
        self.add = QPushButton(f"+ {t('listen.own')}")
        self.add.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add.setToolTip(t("ufreq.add_tip"))
        self.add.setStyleSheet(f"QPushButton {{ color: {S.ACCENT}; background: rgba(255,154,31,0.10); border: 1px solid"
                               " rgba(255,154,31,0.45); border-radius: 10px; padding: 7px 12px; }"
                               "QPushButton:hover { background: rgba(255,154,31,0.20); }")
        self.add.clicked.connect(lambda: open_editor(self._anchor, self._prefill() if self._prefill else None))
        h.addWidget(self.only)
        h.addWidget(self.add)


def attach(table, entry_at, copy_at=None):
    """Right-click on a list row: own row -> Edit/Delete; other row -> Copy to own list.
    entry_at(row) gives the own entry or None; copy_at(row) gives a prefill dict or None.
    A double click on an own row also opens it."""
    def menu(pos):
        idx = table.indexAt(pos)
        if not idx.isValid():
            return
        e = entry_at(idx.row())
        m = QMenu(table)
        if e:
            m.addAction(t("ufreq.edit")).triggered.connect(lambda: open_editor(table, e))
            m.addAction(t("ufreq.delete")).triggered.connect(lambda: (UF.remove(e["id"]), changed("")))
        else:
            pre = copy_at(idx.row()) if copy_at else None
            if not pre:
                return
            m.addAction(t("ufreq.copy")).triggered.connect(lambda: open_editor(table, pre))
        m.exec(table.viewport().mapToGlobal(pos))

    def dbl(idx):
        e = entry_at(idx.row())
        if e:
            open_editor(table, e)

    table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    table.customContextMenuRequested.connect(menu)
    table.doubleClicked.connect(dbl)


def reveal(table, ids_at, entry_id: str, status=None) -> bool:
    """After add/edit: select the row of entry_id and scroll to it (centred).
    ids_at(row) gives the own id of a row or None. False (and a note in status) when filters hide it."""
    if not entry_id:
        return False
    model = table.model()
    for i in range(model.rowCount()):
        if ids_at(i) == entry_id:
            table.selectRow(i)
            from PySide6.QtWidgets import QAbstractItemView
            table.scrollTo(model.index(i, 0), QAbstractItemView.ScrollHint.PositionAtCenter)
            return True
    if status is not None:
        status.setText(t("ufreq.hidden_by_filter"))
    return False
