"""Frequencies for the picture modes (Listen › Picture modes): SSTV and WEFAX.

khz is the listed frequency: for WEFAX the carrier (the radio is tuned 1.9 kHz lower on USB, so the
1500–2300 Hz tones land in the decoder). station / note are short; region is where it is heard best.
Sources: IARU Region 1 band plans and SSTV guides (SSTV), NOAA 'Worldwide Marine Radiofacsimile
Broadcast Schedules', DWD and UKHO (WEFAX).
No APT: the last NOAA APT satellites were switched off in 2025."""

from __future__ import annotations

from .sstv_events import ISS_MHZ

WEFAX_OFFSET_KHZ = 1.9
ISS_STATION = "ISS (ARISS)"          # its frequency follows the announcements (sstv_events.iss_mhz)

# (khz, mode, radio mode, station, region, note)
FREQS = [
    # SSTV — amateurs (LSB below 10 MHz, USB above)
    (3730.0, "SSTV", "LSB", "SSTV 80 m", "IARU R1", "analog"),
    (3733.0, "SSTV", "LSB", "SSTV 80 m", "IARU R1", "digital"),
    (7058.0, "SSTV", "LSB", "SSTV 40 m", "IARU R1", "digital"),
    (7165.0, "SSTV", "LSB", "SSTV 40 m", "IARU R1", "analog / digital"),
    (14230.0, "SSTV", "USB", "SSTV 20 m", "worldwide", "most active"),
    (14233.0, "SSTV", "USB", "SSTV 20 m", "worldwide", "digital"),
    (14240.0, "SSTV", "USB", "SSTV 20 m", "Europe", ""),
    (21340.0, "SSTV", "USB", "SSTV 15 m", "worldwide", ""),
    (28680.0, "SSTV", "USB", "SSTV 10 m", "worldwide", ""),
    (144887.5, "SSTV", "FM", "PI3DFT", "Netherlands", "SSTV repeater, simplex"),
    (ISS_MHZ * 1000, "SSTV", "FM", ISS_STATION, "satellite", "only during SSTV events"),
    # WEFAX — weather charts (carrier frequencies)
    (2618.5, "WEFAX", "USB", "Northwood GYA", "United Kingdom", "night"),
    (3855.0, "WEFAX", "USB", "Pinneberg DDH3", "Germany", "DWD, night"),
    (4482.9, "WEFAX", "USB", "Athens SVJ4", "Greece", ""),
    (4610.0, "WEFAX", "USB", "Northwood GYA", "United Kingdom", ""),
    (7880.0, "WEFAX", "USB", "Pinneberg DDK3", "Germany", "DWD, day and night"),
    (8040.0, "WEFAX", "USB", "Northwood GYA", "United Kingdom", ""),
    (8106.9, "WEFAX", "USB", "Athens SVJ4", "Greece", ""),
    (11086.5, "WEFAX", "USB", "Northwood GYA", "United Kingdom", "day"),
    (13882.5, "WEFAX", "USB", "Pinneberg DDK6", "Germany", "DWD, day"),
]


def dial_khz(khz: float, mode: str) -> float:
    """Where the radio goes: WEFAX 1.9 kHz below the carrier, the others on the frequency."""
    return khz - WEFAX_OFFSET_KHZ if mode == "WEFAX" else khz
