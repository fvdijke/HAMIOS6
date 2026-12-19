"""
HAMIOS 6 — picture modes from the sound card: SSTV and WEFAX (HF weather fax).

Pure numpy, no Qt: each module decodes recorded audio in one go (``decode(samples, rate)``)
and has a ``Stream`` class that takes audio blocks as they arrive (``feed``) and reports the
picture as it grows (``poll``), so it can later hang on the same sound-card input as the
digital-mode receiver (modules/digi/receiver.py). Every module also has an encoder: the tests
make a signal, add noise and check that the picture comes back.

    sstv.py   SSTV: VIS code, Martin M1/M2, Scottie S1/S2/DX, Robot 36/72, PD 90/120/180
    wefax.py  WEFAX: 120 lpm, IOC 576 (also 60/90/240 lpm, IOC 288), start/stop tones, phasing

Receive only: HAMIOS never transmits; the encoders exist for the tests.

METEOR-M: the Russian weather satellites send LRPT, a digital QPSK signal (72 kbit/s) that needs
IQ samples from an SDR, not sound-card audio. NOAA APT is not here: the last APT satellites (NOAA-15/18/19) were switched off in 2025.
A LRPT decoder would be a separate module on IQ input.
"""
