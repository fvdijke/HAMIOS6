"""
HAMIOS — korte nieuwsberichten van de maker (b.v. "de EiBi-lijst stopt op 1 januari").

De berichten staan in één bestand op hamios.space en worden samen met de update-controle
opgehaald; een nieuw bericht heeft dus geen nieuwe versie nodig. In de app verschijnt het
als kaartje boven de knoppenbalk (hud/news_card.py) tot de gebruiker het wegklikt. Elk bericht komt één keer; een nieuw bericht (nieuw "id")
verschijnt weer. Getoonde berichten blijven bewaard (config/hamios_news.json) en staan onder
de bel › Nieuws, tot de gebruiker ze verwijdert.

Een bericht plaatsen: Hamios-Website/hamios6/news.json aanpassen en uploaden
(upload_to_strato.py hamios hamios6/news.json). Nieuwste bericht bovenaan:

    {"news": [{
        "id":    "eibi-2027",              verplicht, uniek: eenmaal getoond = nooit meer tonen
        "title": {"en": "…", "nl": "…"},   en is verplicht; andere talen vallen terug op en
        "text":  {"en": "…", "nl": "…"},   gewone tekst, een paar regels (max. 400 tekens)
        "link":  "https://hamios.space/#download",      mag weg; alleen hamios.space
        "from":  "2026-12-22", "until": "2027-01-31",   mag weg; t/m deze datum (UTC)
        "min":   "6.9.2", "max": "6.9.9"                mag weg; alleen voor deze versies
    }]}

Een fout in het bestand of geen verbinding geeft nooit een melding of een crash.
Testen: HAMIOS_NEWS_URL = andere URL of een lokaal bestandspad.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from urllib.parse import urlsplit

from ._appdir import APP_DIR
from .safe_json import write
from .version import TIMEOUT_S, USER_AGENT, VERSION, compare_versions, is_valid_version

NEWS_URL = "https://hamios.space/hamios6/news.json"
MAX_TITLE, MAX_TEXT, MAX_ITEMS, MAX_ARCHIVE = 80, 400, 20, 50


@dataclass(frozen=True)
class News:
    id: str
    title: dict
    text: dict
    link: str = ""
    shown: str = ""                  # datum waarop het in beeld kwam (alleen in het archief)

    def in_lang(self, lang: str) -> tuple[str, str]:
        return tuple(d.get(lang) or d["en"] for d in (self.title, self.text))


def _texts(v, limit: int) -> dict:
    """{taal: tekst}; een losse tekst geldt als Engels. Leeg als het Engels ontbreekt."""
    if isinstance(v, str):
        v = {"en": v}
    if not isinstance(v, dict):
        return {}
    out = {k: s.strip()[:limit] for k, s in v.items() if isinstance(k, str) and isinstance(s, str) and s.strip()}
    return out if "en" in out else {}


def _safe_link(v) -> str:
    try:
        u = urlsplit(v) if isinstance(v, str) else None
        ok = u is not None and u.scheme == "https" and u.netloc == "hamios.space"
    except ValueError:
        ok = False
    return v if ok else ""


def parse(text: str, version: str = VERSION, today: str = "") -> list[News]:
    """De berichten die nu voor deze versie gelden, in de volgorde van het bestand."""
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        items = json.loads(text)["news"]
    except (ValueError, TypeError, KeyError):
        return []
    out: list[News] = []
    for it in items[:MAX_ITEMS] if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        nid, title, body = it.get("id"), _texts(it.get("title"), MAX_TITLE), _texts(it.get("text"), MAX_TEXT)
        if not (isinstance(nid, str) and 0 < len(nid) <= 64 and title and body):
            continue
        lo, hi = it.get("min", ""), it.get("max", "")
        if any(v and not is_valid_version(v) for v in (lo, hi)):
            continue
        if (lo and compare_versions(version, lo) < 0) or (hi and compare_versions(version, hi) > 0):
            continue
        if today < str(it.get("from") or "") or today > str(it.get("until") or "9999"):
            continue
        out.append(News(nid, title, body, _safe_link(it.get("link"))))
    return out


# ── archief: wat al getoond is ────────────────────────────────────────────────
def archive_path() -> str:
    return os.path.join(APP_DIR, "config", "hamios_news.json")


def archive() -> list[News]:
    """Nieuwste eerst. Onleesbaar of leeg bestand: geen berichten."""
    try:
        with open(archive_path(), encoding="utf-8") as f:
            items = json.load(f)
    except (OSError, ValueError):
        return []
    out = []
    for it in items if isinstance(items, list) else []:
        if isinstance(it, dict) and isinstance(it.get("id"), str):
            title, body = _texts(it.get("title"), MAX_TITLE), _texts(it.get("text"), MAX_TEXT)
            if title and body:
                out.append(News(it["id"], title, body, _safe_link(it.get("link")), str(it.get("shown") or "")))
    return out


def _save(items: list[News]):
    try:
        write(archive_path(), [asdict(n) for n in items[:MAX_ARCHIVE]])
    except OSError:
        pass                                    # schijf vol of alleen-lezen: het nieuws is niet het belangrijkste


def remember(n: News):
    items = archive()
    if all(o.id != n.id for o in items):
        _save([replace(n, shown=datetime.now().strftime("%Y-%m-%d")), *items])


def forget(news_id: str):
    """Definitief weg uit het archief."""
    _save([n for n in archive() if n.id != news_id])


def fetch(timeout: float = TIMEOUT_S) -> list[News] | None:
    """Ophalen (blokkerend: in een thread). None = niet gelukt."""
    src = os.environ.get("HAMIOS_NEWS_URL", "").strip() or NEWS_URL
    try:
        if os.path.isabs(src):                                   # lokaal bestand (testen)
            with open(src, "r", encoding="utf-8") as f:
                return parse(f.read(64 * 1024))
        import urllib.request
        req = urllib.request.Request(src, headers={"User-Agent": USER_AGENT, "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return parse(r.read(64 * 1024).decode("utf-8", "replace")) if r.status == 200 else None
    except Exception:
        return None
