# HAMIOS 6

**Real-time HF propagation and DX monitor for radio amateurs — Windows, macOS, Linux and Raspberry Pi.**

HAMIOS 6 brings propagation, DX, satellites, meteor scatter, lightning and CAT control together in the "Focus HUD": a full-screen world map with glass panels and six views in a dock (Map, Bands, Sats, Space, Console, Listen). English, Dutch, German and French.

New in 6.4: a **digital-mode decoder** (beta, receive only) for FT8, FT4, WSPR, JT65, JT9 and JS8Call. It decodes the audio of your radio, follows the frequency and mode you pick under Listen › Digital modes, and puts every station it hears on the map in its band colour. HAMIOS never transmits. Listen also keeps your **own frequencies** in a separate file and shows them at their place in every list.

New in 6.13: the **Antenna Designer** makes **Yagis of 2 to 12 elements** (fewer on the low bands), with the length and the place on the boom of every element. The drawings have much more detail, with a brick house, a real boom, clamps and guy ropes, and a **Night / Day** switch. That switch also shows what day and night do to your range: absorption in the D layer, the silent zone and whether the band is usually open (typical values, no forecast).

New in 6.12.1: the lists that open from a **dropdown** are dark and readable everywhere (in 6.12.0 they were white in the Antenna Designer), wide enough for long names; the bottom bar always fits a narrow window.

New in 6.12: the **HAM Antenna Designer** is now part of HAMIOS itself, built anew as the view **Antennas** (Ctrl 7): 21 antennas from 160 m to 70 cm and CB, with listening antennas such as the loop on ground; the antenna in 3D with lengths, radials and counterpoises, current and radiation, calculated with the method of moments above real ground; graphs for direction, height, SWR, impedance and Smith chart; 42 cables with loss and velocity factor checked against datasheets; which balun, unun and choke you need and where; the safe distance for your power; metres, feet and inches; and a building sheet as PDF. The separate program is no longer included.

New in 6.11: the **Console** also shows **VFO B** (small, with TX when you work split) and which **antenna port** the radio is on — click ANT 1 or 2 to switch, and HAMIOS keeps it for that frequency. **Radio info** refreshes by itself while it is open. **Space weather now** is a new panel in Space: the NOAA scales now and for three days, HF absorption and aurora at your QTH, the strongest flare, highest Kp and lowest Bz of the last 24 hours and the latest NOAA messages; the propagation overview stands there too. **Layers** is a panel you can move and close, with the map layers in groups; the map styles Light and Follow theme are gone. **Callsign country codes** cover every DXCC country, never overlap, and are also on the decoder map, next to a Clear map button. **SSTV from space** lists only transmissions that pass over your QTH, in QTH time, with a button that opens the decoder, and says when nothing is announced; the ISS frequency is the same everywhere (437.550 MHz). Also a deep clean-up of old code, and CAT reconnects in one more case where the link dropped unseen.

New in 6.10: **SSTV from space** in Sats — when the ISS or a satellite sends pictures (from the ARISS announcements), with frequency, mode, the next passes over your QTH in that period, and alerts a day before, at the start and 10 minutes before each pass. The SSTV decoder gets a **Start/Stop button**: tuned in halfway a picture, it takes the mode from the rhythm of the signal and draws from there. The source switch in the lists now reads **TRX | SDR**. Also: fonts that exist on every system (macOS, Linux), CAT keeps trying when the first connection fails, decodes keep the band and mode they were received in, CW pitch per Yaesu model, SDR antenna power per receiver, and a top bar that fits in a narrow window.

New in 6.9: **My frequencies** in the SDR window can be changed and deleted, sorted by name, frequency, mode or bandwidth, keep the bandwidth, and show as **flags in the waterfall** (click one to tune); the spectrum is see-through so the waterfall shows behind it. The **antenna port is kept per frequency**: pick ANT 1/2 once and HAMIOS switches back to it when you tune there again over CAT. With CW the Console also lights the **sideband** it listens on (USB or LSB, for CW-R). In the broadcast list a click on a **target or language filters** on it, and target codes all have names. Only the row you tuned from says *Tuned*. Faster Bands view and a large clean-up of old code (no change in what the app does).

New in 6.8: the decoder waterfall shows your **radio's receive filter** over CAT — passband width and IF shift, notch and contour (Yaesu; width in Hz for the FT-950). The SDR gets a second sound output, **Also to**, for a virtual audio cable to WSJT-X or fldigi, and the help explains step by step how to get audio to a decoder. CAT setups keep an **antenna per band** (ANT 1/2, with a warning when the wrong one is in use), and every Listen list has **All CAT / All SDR** buttons. **WEFAX**: a status card with signal and tuning, a Start/Stop button to decode without the start tone (speed and slant found automatically), click to set the line start, and the chart builds top-down. **SSTV**: a status card with sync, picture tones, tuning and the mode recognised by its rhythm. The **decoder map** gets a keep time (5 minutes to 24 hours, or for good) with fading, stacks callsigns that would overlap, shows each station once, keeps its zoom and settings and opens in front. The SDR window says clearly when the SDRplay service is stopped and can start it. Selected rows are amber; Radio info is larger.

6.9.2: short **news messages** from the maker: a card above the button bar, shown once; earlier messages stay under the bell › News until you delete them.

6.9.1: the EiBi broadcast list keeps updating after New Year; damaged settings are restored from the daily backup; CAT reconnects by itself after a dropped link and no longer drops out on one slow answer; no rigctld is left behind; changing the SDR mode no longer leaves an error on screen.

6.7.1: the SDR window also opens on Linux without PulseAudio.

New in 6.7 (SDR and decoder beta): an **SDR window** — your own receiver without other programs: SDRplay RSP (API 3), HackRF One and RTL-SDR (libraries from your own installations; HAMIOS ships none), waterfall and spectrum with an Auto brightness, AM/SAM/FM/WFM/USB/LSB/CW/DSB, **WFM stereo with RDS**, an S-meter on the signal above the noise and **My frequencies**. Every Listen list gets a **CAT | SDR switch** per frequency: Tune goes to the radio or the SDR, and the decoder follows (line-in or SDR audio). The Console gets **Radio info**: everything your radio tells over CAT, per category. All maps get a **borders** layer, and the map layers are in a logical order. Fixes: Manage satellites opens again, Space charts no longer stretch on tall screens.

New in 6.6 (decoder still beta): **picture modes** — the decoder now has DIGITAL and PICTURE buttons; **SSTV** (Martin, Scottie, Robot, PD, recognised by their VIS code) and **WEFAX** weather charts build up live next to a card with what is decoded (mode, VIS code, lines, sync, slant), and are saved as PNG; recordings (WAV) can be decoded too. A new Listen tab **Picture modes** lists SSTV and WEFAX frequencies (Tune puts WEFAX 1.9 kHz below the carrier on USB). The decoder gets its **own map** with its own layers, map style, coastlines, text size and a band legend; decoded stations also show on the main map. **Set clock right** button when the PC clock is off. Band colours are the same everywhere in the app; Tune buttons turn green when tuned; the Console gets mode buttons and a compact S-meter; clicking a panel brings it to the front.

New in 6.5: **CAT for 300+ radios** — choose your radio by brand and model from Hamlib's list; HAMIOS starts Hamlib's `rigctld` itself. Hamlib is included in the Windows EXE; on macOS `brew install hamlib`, on Linux/Raspberry Pi `sudo apt install libhamlib-utils`. **Save CAT settings** under a name to fall back on. **Own frequencies** can be edited from the detail panel, you choose per frequency in which Listen lists it shows, and the new **★ Own list** tab has them all together. The decoder gets a **Mode** column and an adjustable **noise filter** for the waterfall (display only). About now lists the licences of the components used, plus a disclaimer.

Website and downloads: **[hamios.space](https://hamios.space)** · Releases: [fvdijke/HAMIOS](https://github.com/fvdijke/HAMIOS/releases/latest)

## Download

| Platform | File |
|---|---|
| Windows 10/11 (x64) | `HAMIOS6.exe` — no installation needed |
| macOS Apple Silicon (M1 and later) | `HAMIOS6-macOS-arm64.dmg` |
| macOS Intel | `HAMIOS6-macOS-intel.dmg` |
| Linux x86_64 | `HAMIOS6-linux-x86_64.AppImage` |
| Raspberry Pi / Linux arm64 | `HAMIOS6-linux-arm64.AppImage` (Raspberry Pi OS 13 Trixie or Ubuntu 24.04 and later) |

All files are on the [latest release](https://github.com/fvdijke/HAMIOS/releases/latest).

**macOS:** the app is not signed with an Apple Developer ID. The first time, right-click HAMIOS6 → *Open*, or allow it under *System Settings → Privacy & Security*.
**Linux:** `chmod +x HAMIOS6-*.AppImage` and start it.

## HAMIOS 5 users

HAMIOS 6 has its own folder and its own settings. On first start it can copy your HAMIOS 5 settings; HAMIOS 5 itself is never changed, so both can stay installed side by side.

## Run from source

Windows:

```bash
py -3.14 HAMIOS6.py
```

macOS / Linux:

```bash
python3.14 -m venv .venv && .venv/bin/pip install -r requirements-build.txt
.venv/bin/python HAMIOS6.py
```

Requires PySide6 (and optionally pyserial and websocket-client); `requirements-build.txt` lists everything. Python 3.14 on all platforms.

## Layout

```
HAMIOS6/
├── HAMIOS6.py      entry point
├── hud/            the Focus HUD interface
├── modules/        calculation and data modules (propagation, satellites, CAT, …)
│   └── digi/       digital-mode decoders (FT8/FT4, WSPR, JT65, JT9, JS8Call)
├── packaging/      build scripts: Windows EXE, macOS DMG, Linux AppImage
└── tests/          unit and window tests (offscreen)
```

## Tests

```bash
py -3.14 run_tests.py
```

`run_tests.py` points `HAMIOS6_HOME` at a temporary folder before anything is
loaded, so tests never touch your real settings. The window tests refuse to run
without it.

## Releases

The version lives in `modules/version.py` (`VERSION`, `CHANNEL`) and `version.json`.
A tag `v<VERSION>` (for example `v6.1.0`) builds macOS and Linux on GitHub Actions and
publishes a final release in fvdijke/HAMIOS once the Windows EXE is added too
(`windows-exe.yml` with *publish*, or `packaging/windows/release_windows.ps1`).
A tag with a suffix (`v6.1.1-beta`, `v6.2.0-rc1`) becomes a pre-release; a tag with
`test` in its name only builds.

---

Frank van Dijke · developed with Claude AI (Anthropic)
