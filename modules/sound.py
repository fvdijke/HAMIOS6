"""HAMIOS sound utilities - consolidated beep/alert functions."""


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
    try:
        import winsound
        winsound.Beep(880, 80)      # Low tone
        winsound.Beep(1320, 120)    # High tone - rising
    except Exception:
        pass
