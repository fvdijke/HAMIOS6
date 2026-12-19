"""
HAMIOS 6 — SDR receivers, without external programs.

  libs     the DLL folder (APP_DIR/sdr): finds, copies and loads rtlsdr, hackrf and sdrplay_api
  devices  one interface for every receiver; a built-in test signal
  rtlsdr / hackrf / sdrplay   ctypes drivers on the vendor libraries
  dsp      tune, filter and demodulate (AM, SAM, FM, WFM, USB, LSB, CW, DSB) in numpy
  engine   receiver thread: IQ in, audio and spectrum lines out
  freqs    the SDR window's own frequency list
"""
