"""
HAMIOS 6 — the SDR library folder.

HAMIOS does not ship the receiver libraries (librtlsdr and libhackrf are GPL, the SDRplay
API is SDRplay's own). It uses the ones you already have: copied into its own folder
APP_DIR/sdr ("Copy from installations" in the SDR window), or put there by hand after a
download. A library that is not in the folder is still looked for where it is installed
(SDRplay API, SDR++, SDRangel, SatDump, PATH), so the window also works without copying.

    LIB_DIR                      the folder
    find_sources()               {kind: [file, …]} found on this computer
    copy_in()                    copy the found libraries (and libusb / pthread next to them) into LIB_DIR
    load(kind)                   ctypes library, or raises LibMissing with a readable reason
    status()                     {kind: (path | "", where)} for the window
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import shutil
import sys

from modules._appdir import APP_DIR

LIB_DIR = os.path.join(APP_DIR, "sdr")
KINDS = ("sdrplay", "hackrf", "rtlsdr")

if sys.platform == "win32":
    NAMES = {"rtlsdr": ("rtlsdr.dll", "librtlsdr.dll"), "hackrf": ("hackrf.dll", "libhackrf.dll"),
             "sdrplay": ("sdrplay_api.dll",)}
    DEPS = ("libusb-1.0.dll", "pthreadVC2.dll")         # beside rtlsdr / hackrf, copied with them
elif sys.platform == "darwin":
    NAMES = {"rtlsdr": ("librtlsdr.dylib", "librtlsdr.0.dylib"), "hackrf": ("libhackrf.dylib", "libhackrf.0.dylib"),
             "sdrplay": ("libsdrplay_api.so.3", "libsdrplay_api.so", "libsdrplay_api.dylib")}
    DEPS = ("libusb-1.0.dylib", "libusb-1.0.0.dylib")
else:
    NAMES = {"rtlsdr": ("librtlsdr.so.0", "librtlsdr.so"), "hackrf": ("libhackrf.so.0", "libhackrf.so"),
             "sdrplay": ("libsdrplay_api.so.3", "libsdrplay_api.so")}
    DEPS = ()
SYSTEM = {"rtlsdr": "rtlsdr", "hackrf": "hackrf", "sdrplay": "sdrplay_api"}

DOWNLOADS = {   # official pages; the user downloads, HAMIOS never fetches a library itself
    "sdrplay": "https://www.sdrplay.com/api/",
    "rtlsdr": "https://github.com/rtlsdrblog/rtl-sdr-blog/releases",
    "hackrf": "https://github.com/greatscottgadgets/hackrf/releases",
}


class LibMissing(RuntimeError):
    pass


_loaded: dict[str, ctypes.CDLL] = {}
_dll_dirs: list = []            # os.add_dll_directory handles stay alive


def _arch_dir() -> str:
    import platform
    m = platform.machine().lower()
    if m in ("arm64", "aarch64"):
        return "arm64"
    return "x64" if sys.maxsize > 2 ** 32 else "x86"


def _registry_dirs() -> list[str]:
    out = []
    if sys.platform != "win32":
        return out
    try:
        import winreg
        for key in (r"SOFTWARE\SDRplay\Service\API", r"SOFTWARE\SDRplay\API"):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
                    d = winreg.QueryValueEx(k, "Install_Dir")[0]
                    out.append(os.path.join(d, _arch_dir()))
            except OSError:
                pass
    except ImportError:
        pass
    return out


def _roots() -> list[str]:
    """Folders where SDR software usually lives."""
    roots = []
    if sys.platform == "win32":
        for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            v = os.environ.get(env)
            if v:
                roots.append(v)
        for letter in "CDEFGH":
            d = f"{letter}:\\"
            if os.path.isdir(d):
                roots.append(d)
    else:
        roots += ["/usr/local/lib", "/opt/homebrew/lib", "/usr/lib", "/usr/lib/x86_64-linux-gnu",
                  "/usr/lib/aarch64-linux-gnu", "/opt/local/lib"]
    return roots


def _walk_sdr_dirs(root: str, depth: int = 4):
    """Sub-folders of root whose path mentions SDR software (sdr, rtl, hackrf, satdump …), a few levels deep."""
    keys = ("sdr", "rtl", "hackrf", "satdump", "pothos", "sdrangel", "gqrx", "cubic")
    try:
        entries = list(os.scandir(root))
    except OSError:
        return
    for e in entries:
        try:
            if not e.is_dir(follow_symlinks=False):
                continue
        except OSError:
            continue
        low = e.name.lower()
        if any(k in low for k in keys):
            yield e.path
            yield from _walk_all(e.path, depth - 1)


def _walk_all(d: str, depth: int):
    if depth <= 0:
        return
    try:
        entries = list(os.scandir(d))
    except OSError:
        return
    for e in entries:
        try:
            if e.is_dir(follow_symlinks=False) and e.name.lower() not in ("res", "recordings", "docs", "inc",
                                                                           "modules", "plugins", "x86", "arm64") and "backup" not in e.name.lower():
                yield e.path
                yield from _walk_all(e.path, depth - 1)
        except OSError:
            continue


def find_sources(roots: list[str] | None = None) -> dict[str, list[str]]:
    """Every copy of each library on this computer (outside LIB_DIR), best first."""
    found: dict[str, list[str]] = {k: [] for k in KINDS}
    dirs = _registry_dirs()
    for root in (roots if roots is not None else _roots()):
        if sys.platform == "win32":
            dirs += list(_walk_sdr_dirs(root))
        else:
            dirs.append(root)
    seen = set()
    for d in dirs:
        key = os.path.normcase(os.path.abspath(d))
        if key in seen or key == os.path.normcase(os.path.abspath(LIB_DIR)):
            continue
        seen.add(key)
        for kind, names in NAMES.items():
            for n in names:
                p = os.path.join(d, n)
                if os.path.isfile(p):
                    found[kind].append(p)
                    break
    for kind in found:      # the vendor's own folder first (SDRplay API), then the newest file
        found[kind].sort(key=lambda p: (not _official(kind, p), -_mtime(p)))
    return found


def _official(kind: str, path: str) -> bool:
    low = path.lower().replace("/", "\\")
    return kind == "sdrplay" and "sdrplay\\api" in low


def _mtime(path: str) -> float:
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def in_folder(kind: str) -> str:
    for n in NAMES[kind]:
        p = os.path.join(LIB_DIR, n)
        if os.path.isfile(p):
            return p
    return ""


def copy_in(found: dict[str, list[str]] | None = None) -> dict[str, str]:
    """Copy the first loadable copy of each library into LIB_DIR. Returns {kind: source or ''}."""
    found = find_sources() if found is None else found
    os.makedirs(LIB_DIR, exist_ok=True)
    done = {}
    for kind in KINDS:
        done[kind] = ""
        for src in found.get(kind, []):
            if not _loads(src):
                continue
            dst = os.path.join(LIB_DIR, os.path.basename(src))
            try:
                _drop(kind)
                shutil.copy2(src, dst)
                for dep in DEPS:                     # libusb / pthread from the same folder
                    s = os.path.join(os.path.dirname(src), dep)
                    if os.path.isfile(s) and not os.path.isfile(os.path.join(LIB_DIR, dep)):
                        shutil.copy2(s, os.path.join(LIB_DIR, dep))
            except OSError:
                continue
            done[kind] = src
            break
    return done


def _drop(kind: str):
    _loaded.pop(kind, None)


def _loads(path: str) -> bool:
    """Can this file be loaded here (right architecture, dependencies present)?"""
    try:
        _open(path)
        return True
    except OSError:
        return False


def _open(path: str) -> ctypes.CDLL:
    d = os.path.dirname(path)
    if sys.platform == "win32" and d and hasattr(os, "add_dll_directory"):
        try:
            _dll_dirs.append(os.add_dll_directory(d))
        except OSError:
            pass
    return ctypes.CDLL(path)


def candidates(kind: str) -> list[str]:
    out = []
    p = in_folder(kind)
    if p:
        out.append(p)
    out += find_sources().get(kind, [])
    sysname = ctypes.util.find_library(SYSTEM[kind])
    if sysname:
        out.append(sysname)
    return out


def load(kind: str) -> ctypes.CDLL:
    if kind in _loaded:
        return _loaded[kind]
    errs = []
    for p in candidates(kind):
        try:
            lib = _open(p)
        except OSError as e:
            errs.append(f"{p}: {e}")
            continue
        lib._hamios_path = p
        _loaded[kind] = lib
        return lib
    raise LibMissing(NAMES[kind][0] + (" — " + errs[0] if errs else ""))


def path_of(kind: str) -> str:
    lib = _loaded.get(kind)
    return getattr(lib, "_hamios_path", "") if lib is not None else ""


def status(found: dict[str, list[str]] | None = None) -> dict[str, tuple[str, str]]:
    """{kind: (path, 'folder' | 'installed' | '')} — where each library comes from."""
    found = find_sources() if found is None else found
    out = {}
    for kind in KINDS:
        p = in_folder(kind)
        if p:
            out[kind] = (p, "folder")
        elif found.get(kind):
            out[kind] = (found[kind][0], "installed")
        else:
            out[kind] = ("", "")
    return out
