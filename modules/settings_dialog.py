"""HAMIOS — hulpfuncties voor de instellingen: locator, seriële poorten, foutteksten (hud/settings_page.py)."""

import os

# Pad naar het layouts-bestand
from ._appdir import APP_DIR as _HERE

_CONFIG_FILE  = os.path.join(_HERE, "config", "hamios_config.json")


from .i18n import tr


_ANTENNAS = [
    "Isotropic 0dBi", "Magnetic loop", "Ground loop", "Vertical",
    "Groundplane", "Inverted V", "Dipole ~2dBi", "EFHW", "OCFD",
    "J-pole", "Long wire", "Delta loop ~3dBi", "Quad ~8dBi",
    "Yagi ~7dBi", "Beam ~10dBi", "Stack 2×Yagi",
]

# ── Maidenhead ────────────────────────────────────────────────────────────────

def latlon_to_locator(lat: float, lon: float) -> str:
    # Precies op de pool / datumgrens hoort nog bij het laatste veld (R)
    lon = min(max(lon, -180.0), 180.0 - 1e-9) + 180
    lat = min(max(lat, -90.0), 90.0 - 1e-9) + 90
    loc  = chr(ord('A') + int(lon / 20))
    loc += chr(ord('A') + int(lat / 10))
    loc += str(int((lon % 20) / 2))
    loc += str(int(lat % 10))
    loc += chr(ord('A') + int((lon % 2) / (2 / 24)))
    loc += chr(ord('A') + int((lat % 1) / (1 / 24)))
    return loc.upper()


def locator_to_latlon(loc: str):
    """Maidenhead (4 of 6 tekens) → middelpunt van het vak. Ongeldige invoer → None."""
    loc = loc.strip().upper()
    if len(loc) < 4:
        return None
    if not ("A" <= loc[0] <= "R" and "A" <= loc[1] <= "R"
            and loc[2].isdigit() and loc[3].isdigit()):
        return None
    six = len(loc) >= 6 and "A" <= loc[4] <= "X" and "A" <= loc[5] <= "X"
    lon = (ord(loc[0]) - ord('A')) * 20 - 180 + int(loc[2]) * 2
    lat = (ord(loc[1]) - ord('A')) * 10 - 90 + int(loc[3])
    if six:
        # Subsquare 5' × 2,5': middelpunt = halve subsquare verder
        lon += (ord(loc[4]) - ord('A')) * 2 / 24 + 1 / 24
        lat += (ord(loc[5]) - ord('A')) / 24 + 0.5 / 24
    else:
        # Square 2° × 1°: middelpunt
        lon += 1.0
        lat += 0.5
    return round(lat, 4), round(lon, 4)


# ── Stylesheet ────────────────────────────────────────────────────────────────


# ── Checkmark helper ─────────────────────────────────────────────────────────

# make_checkmark_path is now imported from theme


# ── Helpers ───────────────────────────────────────────────────────────────────

# ── Dialoog ───────────────────────────────────────────────────────────────────

# ── Hulpfuncties ──────────────────────────────────────────────────────────────

# Yaesu/Kenwood radio-ID codes (ID; antwoord zonder puntkomma)
_RADIO_ID_MAP = {
    "ID0310": "Yaesu FT-950",
    "ID0650": "Yaesu FT-2000",
    "ID0670": "Yaesu FTDX-5000",
    "ID0680": "Yaesu FTDX-3000",
    "ID0920": "Yaesu FTDX-101",
    "ID019":  "Kenwood TS-590S",
    "ID021":  "Kenwood TS-590SG",
    "ID018":  "Kenwood TS-480",
    "ID023":  "Kenwood TS-890S",
}


def _friendly_serial_error(msg: str) -> str:
    """Vertaal een pyserial-foutmelding naar een begrijpelijke Nederlandse tekst."""
    m = msg.lower()
    if "permissionerror" in m or "access is denied" in m or "[errno 13]" in m or "error(13" in m:
        return tr("cat.err.port_busy")
    if "filenotfounderror" in m or "cannot find the file" in m or "no such file" in m:
        return tr("cat.err.port_missing")
    if "seriaalexception" in m or "serialexception" in m:
        return tr("cat.err.serial", msg=msg)
    if "timed out" in m or "timeout" in m:
        return tr("cat.err.timeout")
    return msg


def _list_serial_ports() -> list[tuple[str, str]]:
    """Geef lijst van (port, beschrijving) voor alle beschikbare seriële poorten."""
    try:
        from serial.tools import list_ports
        return [(p.device, p.description or "") for p in sorted(
            list_ports.comports(), key=lambda p: p.device)]
    except ImportError:
        pass
    # Fallback als pyserial niet beschikbaar: scan Windows COM-poorten via registry
    import sys
    if sys.platform == "win32":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DEVICEMAP\SERIALCOMM")
            ports = []
            i = 0
            while True:
                try:
                    _, val, _ = winreg.EnumValue(key, i)
                    ports.append((val, ""))
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
            return sorted(ports)
        except Exception:
            pass
    return []


_IMPORT_MAP = {"pyserial": "serial", "websocket-client": "websocket", "timezonefinder": "timezonefinder"}


def _check_dep(pkg: str) -> bool:
    import_name = _IMPORT_MAP.get(pkg, pkg.replace("-", "_"))
    try:
        __import__(import_name)
        return True
    except ImportError:
        return False
