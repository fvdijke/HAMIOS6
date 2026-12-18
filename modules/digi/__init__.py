"""
HAMIOS 6 — digital-mode decoders (receive only).

  ftx          FT8 and FT4 decoder (numpy; method of ft8_lib, MIT licence)
  ftx_message  77-bit payload <-> text
  ftx_tables   LDPC tables (from ft8_lib)
  wspr         WSPR decoder (sequential/Fano decoding of the K=32 code)
  jt9          JT9 decoder (same code as WSPR)
  jt65         JT65 decoder (Reed-Solomon errors-and-erasures)
  jt_message   72-bit JT65/JT9 message <-> text
  js8          JS8Call (Normal) decoder: FT8 waveform, LDPC (174,87)
  js8_message  JS8Call frames (varicode) <-> text
  js8_tables   LDPC (174,87) tables (from JS8Call)
  modes        the modes: period, decode moment, decoder
  receiver     sound card -> T/R periods -> decoder (Qt)
  stations     who sent a message and where they are
  map_layer    heard stations on the map

A new decoder (Q65, …) gets a module of its own and a factory in modes.
"""
