"""
HAMIOS 6 — feedback vanuit de app (Instellingen → Over → Feedback).

Een bericht (ervaring, tip of probleem) gaat als JSON naar hamios.space/feedback.php.
Daar komt het in een map die via het web afgeschermd is; alleen de ontwikkelaar
leest het (via SFTP). Er gaat alleen mee wat de gebruiker ziet: soort, tekst,
optioneel naam/roepnaam en e-mail, plus HAMIOS-versie, Windows-versie, taal en
het scherm waar je was. Geen IP-adres, geen instellingen, geen log.
"""

from __future__ import annotations

import json
import os
import platform
import threading
import urllib.error
import urllib.request

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                               QRadioButton, QVBoxLayout, QWidget)

from modules.version import USER_AGENT, VERSION_LABEL

from . import style as S
from .strings import t

FEEDBACK_URL = "https://hamios.space/feedback.php"
KINDS = ("experience", "tip", "problem")
MAX_LEN = 5000


def feedback_url() -> str:
    return os.environ.get("HAMIOS_FEEDBACK_URL", "").strip() or FEEDBACK_URL


def os_label() -> str:
    try:
        rel, ver = platform.release(), platform.version()
        if rel == "10" and ver.split(".")[-1].isdigit() and int(ver.split(".")[-1]) >= 22000:
            rel = "11"                                  # Windows 11 meldt zich als 10
        return f"{platform.system()} {rel} ({ver})"
    except Exception:
        return platform.system()


def build_payload(kind: str, message: str, name: str = "", email: str = "",
                  lang: str = "", view: str = "") -> dict:
    return {"kind": kind, "message": message.strip()[:MAX_LEN], "name": name.strip()[:80],
            "email": email.strip()[:200], "app": VERSION_LABEL, "os": os_label(),
            "lang": lang[:5], "view": view[:20]}


def send(payload: dict, timeout: float = 15) -> tuple[bool, str]:
    """(gelukt, foutcode) — blokkerend, dus in een thread draaien."""
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(feedback_url(), data=data, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = json.loads(r.read(4096).decode("utf-8", "replace") or "{}")
            return bool(body.get("ok")), str(body.get("error", ""))
    except urllib.error.HTTPError as e:
        try:
            return False, str(json.loads(e.read(4096).decode("utf-8", "replace")).get("error", e.code))
        except Exception:
            return False, str(e.code)
    except Exception:
        return False, "network"


class _Done(QObject):
    done = Signal(bool, str)


class FeedbackForm(QWidget):
    """Soort, bericht, optioneel naam en e-mail, Versturen."""

    sent = Signal()

    def __init__(self, cfg, view_getter=None, parent=None):
        super().__init__(parent)
        self._cfg = cfg
        self._view = view_getter or (lambda: "")
        self._busy = False
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        intro = QLabel(t("fb.intro"))
        intro.setWordWrap(True)
        intro.setStyleSheet(f"color: {S.TEXT_2};")
        v.addWidget(intro)

        row = QHBoxLayout()
        self.kind = QButtonGroup(self)
        for k in KINDS:
            rb = QRadioButton(t(f"fb.kind.{k}"))
            rb.setProperty("kind", k)
            self.kind.addButton(rb)
            row.addWidget(rb)
        self.kind.buttons()[0].setChecked(True)
        row.addStretch(1)
        v.addLayout(row)

        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(t("fb.placeholder"))
        self.text.setMinimumHeight(130)
        self.text.setStyleSheet(
            f"QPlainTextEdit {{ background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.12);"
            f" border-radius: 8px; padding: 6px 8px; color: {S.TEXT}; }}"
            f"QPlainTextEdit:focus {{ border-color: {S.ACCENT}; }}")
        self.text.textChanged.connect(self._update)
        v.addWidget(self.text)

        who = QHBoxLayout()
        self.name = QLineEdit(getattr(cfg, "callsign", "") or "")
        self.name.setPlaceholderText(t("fb.name"))
        self.email = QLineEdit()
        self.email.setPlaceholderText(t("fb.email"))
        who.addWidget(self.name, 1)
        who.addWidget(self.email, 2)
        v.addLayout(who)

        self.meta = QLabel(t("fb.meta", app=VERSION_LABEL, os=os_label()))
        self.meta.setWordWrap(True)
        self.meta.setStyleSheet(f"color: {S.MUTED}; font-size: 12px;")
        v.addWidget(self.meta)

        act = QHBoxLayout()
        self.send_btn = QPushButton(t("fb.send"))
        self.send_btn.setObjectName("primary")
        self.send_btn.clicked.connect(self.submit)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        act.addWidget(self.send_btn)
        act.addWidget(self.status, 1)
        v.addLayout(act)

        self._sig = _Done()
        self._sig.done.connect(self._on_done, Qt.ConnectionType.QueuedConnection)
        self._update()

    def _update(self):
        n = len(self.text.toPlainText().strip())
        self.send_btn.setEnabled(not self._busy and 3 <= n <= MAX_LEN)
        if n > MAX_LEN:
            self._say(t("fb.too_long", n=MAX_LEN), S.AMBER)

    def _say(self, text: str, color: str):
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")

    def payload(self) -> dict:
        kind = next((b.property("kind") for b in self.kind.buttons() if b.isChecked()), "experience")
        return build_payload(kind, self.text.toPlainText(), self.name.text(), self.email.text(),
                             getattr(self._cfg, "language", "") or "", self._view() or "")

    def submit(self):
        if self._busy or not self.send_btn.isEnabled():
            return
        p = self.payload()
        if p["email"] and ("@" not in p["email"] or "." not in p["email"].split("@")[-1]):
            self._say(t("fb.err.email"), S.AMBER)
            return
        self._busy = True
        self._update()
        self._say(t("fb.sending"), S.TEXT_2)
        threading.Thread(target=lambda: self._sig.done.emit(*send(p)), daemon=True, name="feedback").start()

    def _on_done(self, ok: bool, err: str):
        self._busy = False
        if ok:
            self.text.clear()
            self._say(t("fb.thanks"), S.GREEN)
            self.sent.emit()
        else:
            key = {"rate": "fb.err.rate", "email": "fb.err.email", "full": "fb.err.later",
                   "network": "fb.err.network"}.get(err, "fb.err.other")
            self._say(t(key), S.RED)                    # tekst blijft staan: opnieuw proberen kan
        self._update()
