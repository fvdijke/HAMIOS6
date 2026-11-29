"""HAMIOS sound utilities - consolidated beep/alert functions.

Windows: winsound (ongewijzigd). macOS/Linux: dezelfde WAV-toon via de standaard
afspeler van het systeem (afplay op macOS; paplay, pw-play of aplay op Linux),
op de achtergrond zodat HAMIOS niet wacht.
"""

import os
import subprocess
import sys
import tempfile
import threading


MIN_BEEP_MS = 20          # korter is via de geluidskaart niet te horen
_TONES: dict = {}


def _tone_wav(frequency: int, duration: int) -> bytes:
    """Sinustoon als WAV in het geheugen (mono, 16 bit, 44,1 kHz) met korte fade in/uit."""
    key = (int(frequency), int(duration))
    wav = _TONES.get(key)
    if wav is not None:
        return wav
    import io
    import math
    import struct
    import wave
    rate = 44100
    n = max(1, int(rate * duration / 1000))
    fade = min(n // 2, int(rate * 0.003))           # 3 ms: geen klik aan begin en eind
    amp = 0.45 * 32767
    frames = bytearray()
    w = 2 * math.pi * frequency / rate
    for i in range(n):
        env = 1.0
        if fade:
            if i < fade:
                env = i / fade
            elif i >= n - fade:
                env = (n - 1 - i) / fade
        frames += struct.pack("<h", int(amp * env * math.sin(w * i)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(bytes(frames))
    wav = buf.getvalue()
    if len(_TONES) > 32:
        _TONES.clear()
    _TONES[key] = wav
    return wav


def play_beep(frequency: int, duration: int) -> None:
    """Toon met deze frequentie (Hz) en duur (ms) via de geluidskaart.

    HAMIOS 6: winsound.Beep (de oude pc-speaker-piep) wordt op moderne Windows via
    de audiodriver nagebootst en is bij korte tonen (5–10 ms) vaak niet te horen of
    helemaal stil. Nu een echte toon via PlaySound; minimaal MIN_BEEP_MS lang.

    Args:
        frequency: Frequency in Hz (e.g., 600, 1400, 2800)
        duration: Duration in milliseconds (e.g., 20, 180)
    """
    frequency = max(37, min(20000, int(frequency)))
    duration = max(MIN_BEEP_MS, min(5000, int(duration)))
    if sys.platform != "win32":
        _play_external(_tone_wav(frequency, duration))
        return
    try:
        import winsound
        winsound.PlaySound(_tone_wav(frequency, duration), winsound.SND_MEMORY | winsound.SND_NODEFAULT)
    except Exception:
        try:
            import winsound
            winsound.Beep(frequency, duration)
        except Exception:
            pass


def play_tick() -> None:
    """Geigerteller-tick: één korte puls."""
    play_beep(2800, 5)


def play_sat_enter() -> None:
    """Satelliet komt QTH-zone binnen: één hoge ping."""
    play_beep(1400, 180)


def play_sat_exit() -> None:
    """Satelliet verlaat QTH-zone: één lage ping."""
    play_beep(600, 180)


def play_sat_ping() -> None:
    """Stijgende "ding" ping for satellite detection."""
    if sys.platform != "win32":
        _play_external(_tone_wav(880, 80), _tone_wav(1320, 120))
        return
    try:
        import winsound
        winsound.Beep(880, 80)      # Low tone
        winsound.Beep(1320, 120)    # High tone - rising
    except Exception:
        pass


# ── macOS / Linux ─────────────────────────────────────────────────────────────
_PLAYERS = {
    "darwin": [["afplay"]],
    "linux":  [["paplay"], ["pw-play"], ["aplay", "-q"]],
}
_MAX_PLAYING = 4                 # Geigertikken kunnen snel na elkaar komen
_playing: list = []
_player_cmd: list | None = None
_lock = threading.Lock()


def _find_player(platform: str | None = None) -> list | None:
    """Eerste afspeelprogramma dat op dit systeem bestaat (of None)."""
    import shutil
    plat = "linux" if (platform or sys.platform).startswith("linux") else (platform or sys.platform)
    for cmd in _PLAYERS.get(plat, []):
        if shutil.which(cmd[0]):
            return cmd
    return None


def _wav_file(wav: bytes) -> str:
    """WAV als tijdelijk bestand (afspelers lezen een bestand); per toon hergebruikt."""
    import hashlib
    folder = os.path.join(tempfile.gettempdir(), "hamios6_tones")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, hashlib.sha1(wav).hexdigest()[:16] + ".wav")
    if not os.path.exists(path):
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(wav)
        os.replace(tmp, path)
    return path


def _play_external(*wavs: bytes) -> None:
    """Speel één of meer tonen na elkaar af zonder te blokkeren; stil als het niet kan."""
    global _player_cmd
    try:
        with _lock:
            if _player_cmd is None:
                _player_cmd = _find_player() or []
            if not _player_cmd:
                return
            _playing[:] = [p for p in _playing if p.poll() is None]
            if len(_playing) >= _MAX_PLAYING:
                return
            cmd = list(_player_cmd)
        files = [_wav_file(w) for w in wavs]
        if len(files) == 1:
            p = subprocess.Popen(cmd + files, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with _lock:
                _playing.append(p)
            return

        def run():                      # meerdere tonen: na elkaar, in een eigen thread
            for f in files:
                try:
                    subprocess.run(cmd + [f], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=5)
                except Exception:
                    return
        threading.Thread(target=run, daemon=True, name="sound").start()
    except Exception:
        pass
