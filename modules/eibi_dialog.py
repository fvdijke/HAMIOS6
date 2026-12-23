"""
HAMIOS — EiBi-kortegolflijst: ophalen (in een thread), lezen en bewaren. Getoond in hud/eibi_view.py.

Bron: http://www.eibispace.de/
"""

from .version import USER_AGENT as _HAMIOS_UA
import csv
import datetime
import io
import json
import os
import urllib.request

from PySide6.QtCore import QThread, Signal

from .i18n import tr
from .resources_config import get_eibi_url

from ._appdir import APP_DIR as _HERE
_CACHE_FILE = os.path.join(_HERE, "config", "hamios_eibi.csv")
_META_FILE  = os.path.join(_HERE, "config", "hamios_eibi_meta.json")


def _load_cache() -> list[dict]:
    """Laad EIBI uit lokale cache."""
    if not os.path.exists(_CACHE_FILE):
        return []
    rows = []
    try:
        with open(_CACHE_FILE, encoding="latin-1") as f:
            reader = csv.reader(f, delimiter=";")
            for row in reader:
                if len(row) >= 5:
                    rows.append(row)
    except Exception:
        pass
    return rows


def _load_meta() -> dict:
    try:
        with open(_META_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_meta(meta: dict):
    try:
        with open(_META_FILE, "w", encoding="utf-8") as f:
            json.dump(meta, f)
    except Exception:
        pass


# ── Downloadthread ────────────────────────────────────────────────────────────

class _EibiDownloadThread(QThread):
    progress = Signal(str)
    done     = Signal(list)   # list of rows (list of str)
    error    = Signal(str)

    def run(self):
        try:
            url = get_eibi_url()
            self.progress.emit(tr("eibi.status.dl_url", url=url))
            req = urllib.request.Request(url, headers={"User-Agent": _HAMIOS_UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read().decode("latin-1", errors="replace")
            self.progress.emit(tr("eibi.status.processing"))

            # Opslaan in cache
            with open(_CACHE_FILE, "w", encoding="latin-1") as f:
                f.write(raw)

            # Sla meta (tijdstip, URL) op
            _save_meta({
                "updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                "url": url,
            })

            # Parseer
            rows = []
            reader = csv.reader(io.StringIO(raw), delimiter=";")
            for row in reader:
                if len(row) >= 5:
                    rows.append(row)
            self.done.emit(rows)
        except Exception as e:
            self.error.emit(str(e))


# ── Numerieke proxy (sorteert kHz-kolom als float) ───────────────────────────


# ── Dialoog ───────────────────────────────────────────────────────────────────
