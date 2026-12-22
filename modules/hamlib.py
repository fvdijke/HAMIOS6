"""
HAMIOS — Hamlib: CAT voor ruim 300 radio's via rigctld.

HAMIOS spreekt het protocol van de radio niet zelf: het start Hamlibs rigctld met het
gekozen model (merk/type) en de COM-poort, en praat er via TCP mee (zie rig_net.NetRig).

  find_rigctld()       meegeleverd, ingesteld pad, PATH, of van WSJT-X / JS8Call
  list_models(exe)     'rigctld -l' → [Model(num, mfg, model, status)], per merk te groeperen
  Rigctld(...)         rigctld als achtergrondproces op een vrije poort op 127.0.0.1
  read_meters(net)     S-meter, PTT, SWR, ALC en vermogen in de schaal van de Console
"""

from __future__ import annotations

import glob
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from dataclasses import dataclass

DUMMY = 1                       # Hamlib-model 1: testradio zonder hardware
_NO_PORT = {1, 2, 4, 5, 6, 8, 9}  # dummy en netwerk-'radio's: geen COM-poort nodig
_EXE = "rigctld.exe" if sys.platform == "win32" else "rigctld"


@dataclass(frozen=True)
class Model:
    num: int
    mfg: str
    model: str
    status: str = "Stable"

    @property
    def name(self) -> str:
        return f"{self.mfg} {self.model}".strip()


# ── rigctld vinden ───────────────────────────────────────────────────────────
def _bundled_dirs() -> list[str]:
    dirs = []
    if getattr(sys, "_MEIPASS", None):
        dirs.append(os.path.join(sys._MEIPASS, "hamlib"))
    dirs.append(os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "hamlib"))
    if sys.platform == "darwin" and getattr(sys, "frozen", False):      # .app/Contents/Resources
        dirs.append(os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "..", "Resources", "hamlib"))
    dirs.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hamlib"))
    return dirs


def _known_installs() -> list[str]:
    """Andere programma's die Hamlib meebrengen (WSJT-X, JS8Call) en gangbare installaties."""
    pats = []
    if sys.platform == "win32":
        for root in {os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                     os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")}:
            if root:
                pats += [os.path.join(root, "hamlib*", "bin", "rigctld.exe"),
                         os.path.join(root, "*", "bin", "rigctld*.exe")]
    elif sys.platform == "darwin":
        pats += ["/opt/homebrew/bin/rigctld", "/usr/local/bin/rigctld",
                 "/Applications/wsjtx.app/Contents/MacOS/rigctld-wsjtx",
                 "/Applications/JS8Call.app/Contents/MacOS/rigctld-js8call"]
    else:
        pats += ["/usr/bin/rigctld", "/usr/local/bin/rigctld", "/usr/bin/rigctld-wsjtx"]
    out = []
    for p in pats:
        out += sorted(glob.glob(p))
    return out


def find_rigctld(configured: str = "") -> str:
    """Pad naar rigctld, of '' als Hamlib niet te vinden is."""
    for p in (configured, os.environ.get("HAMIOS_RIGCTLD", "")):
        if p and os.path.isfile(p):
            return p
    for d in _bundled_dirs():
        p = os.path.join(d, _EXE)
        if os.path.isfile(p):
            return os.path.abspath(p)
    for name in ("rigctld", "rigctld-wsjtx", "rigctld-js8call"):
        p = shutil.which(name)
        if p:
            return p
    found = _known_installs()
    return found[0] if found else ""


def _popen_flags() -> dict:
    if sys.platform == "win32":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


@__import__("functools").lru_cache(maxsize=8)
def version(exe: str) -> str:
    try:
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=10, **_popen_flags())
        return (r.stdout or r.stderr).strip().splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        return ""


# ── modellenlijst ────────────────────────────────────────────────────────────
def parse_models(text: str) -> list[Model]:
    """Uitvoer van 'rigctld -l' (kolommen met vaste breedte; namen kunnen spaties bevatten)."""
    lines = text.splitlines()
    head = next((i for i, ln in enumerate(lines) if "Mfg" in ln and "Model" in ln), None)
    if head is None:
        return []
    h = lines[head]
    cols = [h.find(k) for k in ("Mfg", "Model", "Version", "Status")]
    end_status = h.find("Macro")
    if min(cols) < 0:
        return []
    out = []
    for ln in lines[head + 1:]:
        num = ln[:cols[0]].strip()
        if not num.isdigit():
            continue
        mfg = ln[cols[0]:cols[1]].strip()
        model = ln[cols[1]:cols[2]].strip()
        status = (ln[cols[3]:end_status] if end_status > 0 else ln[cols[3]:]).strip() or "Stable"
        if mfg and model:
            out.append(Model(int(num), mfg, model, status))
    return out


_cache: dict[str, list[Model]] = {}


def _cache_file() -> str:
    try:
        from ._appdir import APP_DIR
        return os.path.join(APP_DIR, "config", "hamios_hamlib_models.json")
    except Exception:
        return ""


def list_models(exe: str) -> list[Model]:
    """Alle modellen van deze rigctld (in het geheugen en op schijf bewaard per exe-versie)."""
    if not exe:
        return []
    try:
        st = os.stat(exe)
        key = f"{os.path.abspath(exe)}|{st.st_size}|{int(st.st_mtime)}"
    except OSError:
        return []
    if key in _cache:
        return _cache[key]
    cf = _cache_file()
    if cf and os.path.isfile(cf):
        try:
            with open(cf, encoding="utf-8") as f:
                d = json.load(f)
            if d.get("key") == key:
                models = [Model(*m) for m in d["models"]]
                _cache[key] = models
                return models
        except (OSError, ValueError, TypeError, KeyError):
            pass
    try:
        r = subprocess.run([exe, "-l"], capture_output=True, text=True, timeout=20, **_popen_flags())
    except (OSError, subprocess.SubprocessError):
        return []
    models = parse_models(r.stdout)
    if models:
        _cache[key] = models
        if cf:
            try:
                with open(cf, "w", encoding="utf-8") as f:
                    json.dump({"key": key, "models": [[m.num, m.mfg, m.model, m.status] for m in models]}, f)
            except OSError:
                pass
    return models


def brands(models: list[Model]) -> list[str]:
    """Merken alfabetisch; 'Hamlib' (testradio's) achteraan."""
    names = sorted({m.mfg for m in models}, key=str.lower)
    if "Hamlib" in names:
        names.remove("Hamlib")
        names.append("Hamlib")
    return names


def models_of(models: list[Model], mfg: str) -> list[Model]:
    return sorted((m for m in models if m.mfg == mfg), key=lambda m: _natural(m.model))


def _natural(s: str):
    import re
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", s)]


def needs_port(model: int) -> bool:
    return int(model) not in _NO_PORT


# ── rigctld als achtergrondproces ────────────────────────────────────────────
def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def command(exe: str, model: int, port: str, baud: int, tcp_port: int, *,
            rtscts: bool = False, dtr: bool = False, rts: bool = False) -> list[str]:
    """De rigctld-opdrachtregel. Seriële instellingen (bits, pariteit) kent Hamlib per model;
    HAMIOS geeft alleen poort, snelheid en wat de gebruiker expliciet aanzette."""
    cmd = [exe, "-m", str(int(model)), "-T", "127.0.0.1", "-t", str(tcp_port)]
    if needs_port(model):
        cmd += ["-r", port]
        if baud:
            cmd += ["-s", str(int(baud))]
        conf = []
        if rtscts:
            conf.append("serial_handshake=Hardware")
        if dtr:
            conf.append("dtr_state=ON")
        if rts and not rtscts:
            conf.append("rts_state=ON")
        if conf:
            cmd += ["--set-conf=" + ",".join(conf)]
    return cmd


class Rigctld:
    """Start rigctld en wacht tot hij luistert. close() stopt hem weer."""

    START_TIMEOUT_S = 10.0

    def __init__(self, exe: str, model: int, port: str = "", baud: int = 0, **serial_opts):
        self.exe, self.model, self.port, self.baud = exe, int(model), port, baud
        self.serial_opts = serial_opts
        self.tcp_port = 0
        self.proc: subprocess.Popen | None = None
        self._log = None
        self._closed = False

    @property
    def address(self) -> str:
        return f"127.0.0.1:{self.tcp_port}"

    def start(self):
        """Start; geeft niets terug, gooit RuntimeError met Hamlibs eigen melding bij een fout."""
        import tempfile
        self.tcp_port = _free_port()
        cmd = command(self.exe, self.model, self.port, self.baud, self.tcp_port, **self.serial_opts)
        self._log = tempfile.TemporaryFile()
        proc = self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=self._log, stderr=self._log,
                                            **_popen_flags())
        deadline = time.monotonic() + self.START_TIMEOUT_S
        while time.monotonic() < deadline:
            if self._closed:                         # close() uit een andere thread tijdens het starten
                self.close()
                raise RuntimeError("rigctld start cancelled")
            if proc.poll() is not None:
                msg = self._tail()
                self.close()
                raise RuntimeError(msg or f"rigctld stopped (exit {proc.returncode})")
            try:
                with socket.create_connection(("127.0.0.1", self.tcp_port), timeout=0.3):
                    return
            except OSError:
                time.sleep(0.15)
        self.close()
        raise RuntimeError("rigctld did not start in time")

    def _tail(self) -> str:
        log = self._log
        if log is None:
            return ""
        try:
            log.seek(0)
            lines = [ln.strip() for ln in log.read().decode("utf-8", "replace").splitlines() if ln.strip()]
        except (OSError, ValueError):
            return ""
        err = [ln for ln in lines if "error" in ln.lower() or "fail" in ln.lower() or "unable" in ln.lower()]
        return (err or lines)[-1][:200] if lines else ""

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def close(self):
        self._closed = True
        p, self.proc = self.proc, None
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()
        log, self._log = self._log, None
        if log is not None:
            try:
                log.close()
            except OSError:
                pass


# ── meters ───────────────────────────────────────────────────────────────────
def to_console(strength_db=None, swr=None, alc=None, watts=None, ptt=None) -> dict:
    """Hamlib-waarden → de schaal van de Console (zoals Yaesu: 0..255, S9 ≈ 128)."""
    def clamp(v):
        return max(0, min(255, int(round(v))))
    s = None
    if strength_db is not None:                     # dB t.o.v. S9; S0 = −54
        s = clamp((strength_db + 54) / 54 * 128) if strength_db <= 0 else clamp(128 + strength_db / 60 * 127)
    sw = clamp((swr - 1) * 64) if swr is not None and swr >= 1 else None
    al = clamp(alc * 255) if alc is not None else None
    pw = int(round(watts)) if watts is not None else None
    tx = bool(ptt) or (pw is not None and pw > 0 and sw is not None and sw > 0)
    return {"s": s, "tx": tx, "swr": sw, "alc": al, "pwr": pw}
