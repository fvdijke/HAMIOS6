"""
HAMIOS 6 — set the PC clock right (decoder: FT8/FT4/JS8 need the clock within ~1 s).

sync() asks the operating system to synchronise with its time server. Setting the
clock needs administrator rights, so the system asks the user for permission:
  Windows  UAC prompt, then: start the Windows Time service and `w32tm /resync /force`
  macOS    password prompt, then: `sntp -sS time.apple.com`
  Linux    pkexec, then: `timedatectl set-ntp true` (switches on NTP sync)
HAMIOS itself never changes the time; it only starts the system's own sync.
Returns True when the command was started (the user said yes).
"""

from __future__ import annotations

import subprocess
import sys


def sync() -> bool:
    try:
        if sys.platform == "win32":
            import ctypes
            args = "/c net start w32time >nul 2>&1 & w32tm /resync /force"
            r = ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe", args, None, 0)
            return int(r) > 32                          # <= 32: refused (UAC "No") or failed
        if sys.platform == "darwin":
            p = subprocess.run(["osascript", "-e",
                                'do shell script "sntp -sS time.apple.com" with administrator privileges'],
                               capture_output=True, timeout=60)
            return p.returncode == 0
        p = subprocess.run(["pkexec", "timedatectl", "set-ntp", "true"], capture_output=True, timeout=60)
        return p.returncode == 0
    except Exception:
        return False
