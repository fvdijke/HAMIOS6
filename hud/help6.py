"""
HAMIOS 6 — helpteksten.

De nieuwe hoofdstukken over HAMIOS 6 (bediening, de zeven schermen,
instellingen, meldingen) staan hier in EN en NL. De v5-onderwerpen over data
en het model (MUF, ionosondes, WSPR, Doppler, CAT …) kloppen nog en worden
overgenomen uit modules/help_dialog.py; verwijzingen naar de oude bediening
(tegels, 🪟 Panelen, 🗺 Overlays) worden daarbij omgezet. v5-onderwerpen die
alleen over de oude bediening gaan vallen weg.

topics(lang) → [(categorie, titel, html)]
"""

from __future__ import annotations

_V6_EN = [
    ("🚀 Getting started", "Welcome to HAMIOS 6", """
<h3>Welcome to HAMIOS 6</h3>
<p>HAMIOS 6 shows the same propagation, DX, satellite, lightning and CAT information as HAMIOS 5,
in a new interface: the world map fills the window and everything else floats on top of it in glass
panels. HAMIOS 6 runs <b>next to</b> HAMIOS 5 — it has its own folder and its own settings.</p>
<h4>Finding your way</h4>
<ul>
<li><b>Dock</b> (bottom): switch between the seven views — <b>Map, Bands, Sats, Space, Console,
  Listen, Antennas</b>. The buttons on the right of the dock belong to the view you are in.</li>
<li><b>Top bar</b>: the verdict and one-line briefing, search (Ctrl K), the <b>bell</b> with alerts,
  the clock (local time at your QTH and UTC; hover it for the next data refresh) and, at the far right, <b>Help</b> (?), the <b>gear</b> (Settings, HAM Antenna Designer), <b>full screen</b> and the red <b>exit</b> button.</li>
<li><b>CAT bar</b> (top right): your radio on every view — frequency, band ‹ ›, rotator heading and a
  button to the Console.</li>
</ul>
<h4>Keyboard</h4>
<ul><li><b>Ctrl 1 … 7</b> — the seven views</li><li><b>Ctrl K</b> — search</li>
<li><b>Esc</b> — close Settings or Help</li></ul>
"""),
    ("🚀 Getting started", "First start and HAMIOS 5 settings", """
<h3>First start and HAMIOS 5 settings</h3>
<p>On the first start HAMIOS 6 looks for HAMIOS 5 next to its own folder (or in
%LOCALAPPDATA%\\HAMIOS) and offers to copy your settings: station, CAT and rotator, alerts,
watchlist, satellites, lightning, map layers and font sizes. HAMIOS 5 itself is only read, never
changed. Window layouts and v5 profiles are not copied — they belong to the v5 tiles.</p>
<p>HAMIOS 6 keeps a daily backup of its settings in <code>config/backup</code> (last 7 days).</p>
"""),
    ("🚀 Getting started", "Start screen and updates", """
<h3>Start screen and updates</h3>
<p>While HAMIOS 6 starts you see a greeting with your callsign and locator, and the start-up steps as
they really happen: settings and world map, DXCC database, NOAA space weather, ionosondes, DX cluster
and WSPR, radio (CAT) and satellites. The start screen closes by itself when everything is in, or
after 20 seconds; a click or Enter skips it. Turn it off with <i>Show at start-up</i>.</p>
<p>HAMIOS 6 checks for a newer version at start-up and every 6 hours. When one is available, a green
<i>Update</i> button appears next to the name at the top (click it to download) and a notice is added
under the bell. <i>Settings → About</i> has a <i>Check for updates</i> button.</p>
<p>Now and then a short <b>news message</b> from the maker appears above the buttons at the bottom. It comes once; close it with ×.
Earlier messages stay under the bell, tab <i>News</i>, until you delete them there.</p>
"""),
    ("🖥 The seven views", "Map", """
<h3>Map</h3>
<p>The world map with all layers. Click the map to draw a great-circle path and open its forecast;
drag to pan, scroll to zoom. Clicks between the panels go to the map.</p>
<ul>
<li><b>Briefing</b> (top): the verdict, events such as flares or sporadic-E, and the best
  recommendations — band, mode and frequency, direction, chance and evidence. Click a recommendation:
  the path is drawn and, with CAT, the radio tunes (<b>Tune</b>).</li>
<li><b>Cards</b> (left): space weather, lightning/QRN and the next satellite pass.</li>
<li><b>Side panel</b> (right): Spots, WSPR, My signal, Watchlist and Path.</li>
<li><b>Dock buttons</b>: <b>Layers</b> (map style and every overlay, by category), <b>Briefing</b> and
  <b>Side panel</b> on/off. The layers panel can be moved and closed like every other panel.</li>
</ul>
<h4>Map styles</h4>
<p>Classic (HAMIOS 5), Dark, High contrast and Satellite are built in; Night lights and Relief
are downloaded the first time you choose them (public domain, Wikimedia Commons). All styles show the
same layers.</p>
<h4>Weather: clouds and precipitation</h4>
<p>Two layers in <b>Layers</b> show the weather on the map, refreshed every 10 minutes while they are on:
<b>Clouds (satellite)</b> — the infrared mosaic of all weather satellites (NOAA GMGSI), worldwide up to about
72°, day and night; high, cold cloud tops are the whitest. <b>Precipitation (radar)</b> — rain and snow from
weather radars (RainViewer), where radars exist: Europe, North America, Australia, Japan and more, not over
open sea (light blue is snow). Sources: NOAA nowCOAST and RainViewer.</p>
<h4>Coastlines and islands</h4>
<p>The layer <b>Coastlines and islands (detailed)</b> draws sharp coastlines from Natural Earth (1:10 million)
as lines, at any zoom. Islands that are too small to see on the map get a dot, so DXpedition islands stay
easy to find. One-time download of about 3.6 MB.</p>
<h4>DX lines</h4>
<p>In <i>Settings → Map → DX lines</i> you choose which spot lines are drawn (all, only recent spots, or none —
then only the dots), their width in screen pixels (they no longer get thicker when you zoom in), their opacity
and whether the dashes move.</p>
<h4>Sharper when you zoom in</h4>
<p>The world map is 4096 px wide. When you zoom in far, HAMIOS switches to sharper map tiles (2× and 4× more
detail) and only loads the part you see. The first time, it downloads the full-size NASA map once (6–26 MB
per style) and prepares the tiles in the background (about 30 s; you get a notice under the bell).
Switch it off in <i>Settings → Map</i>.</p>
"""),
    ("🖥 The seven views", "Bands", """
<h3>Bands</h3>
<p><b>Band radar</b> (left): each ring is a band — 160 m inside, 10 m outside — and each slice an
hour (UTC) of today. The colour is the chance from the central model: closed, fair, good or
excellent. The band names are in the gap at the top; the hand is now; MUF and LUF in the centre.
Hover a slice for band, hour and chance.</p>
<p><b>Bands now</b> (right): status and trend per band, activity in the last hour from the DX cluster,
number of spots, best direction, a frequency to try (click = tune, filter All/FT8/CW/SSB) and the model
chance. Radar and list use the same measure as the briefing: the best of the chance above your QTH and
the best path to a DX region.</p>
<p>The cards show the verdict, the event to watch and the next band change.</p>
<p>The dock buttons <b>Now</b> and <b>24 hours</b> switch the right-hand side: <i>24 hours</i> is the band schedule for the coming hours. The propagation overview cards open with <b>Overview</b> in the dock, on every view.</p>
"""),
    ("🖥 The seven views", "Console", """
<h3>Console</h3>
<p>The radio and what you can work with it now.</p>
<ul>
<li><b>Radio panel</b>: VFO, ±100 Hz and ±1 kHz, type a frequency (14.074 or 14074 ⏎), mode buttons and
  band buttons. Each band remembers your last frequency. Below the frequency stands <b>VFO B</b>, small, with
  <i>TX (split)</i> when the radio transmits there. <b>ANT 1</b> / <b>ANT 2</b> below RX/TX show the radio's antenna
  port; click one to switch it (kept for this frequency). Amber: this band or frequency belongs on the other port.
  VFO B and the antenna are read every few seconds, on Yaesu CAT and on Hamlib radios that tell them.</li>
<li><b>Radio info</b> (dock button): everything the radio tells over CAT, per category — receiver, gain &amp; AGC,
  noise &amp; filters, transmit, CW, FM &amp; tones, meters. Yaesu CAT and Hamlib radios. While it is open it reads again by itself every few seconds; <b>Refresh</b> reads at once.</li><li><b>Antenna per band</b> (Settings › CAT): which antenna port of the radio goes with which band. Tuning or picking a frequency through CAT while the radio is on the other port shows a warning; HAMIOS never switches the antenna itself. In Listen, <b>ANT 1</b> / <b>ANT 2</b> beside Tune show and switch the radio's port, and keep it for that frequency: when you tune there again through CAT, HAMIOS switches back to that port (a port saved for a frequency comes before the band setting). A saved CAT setup keeps this too.</li>
<li><b>Workable now</b>: DX spots ranked by the chance of a QSO from your QTH, with country, frequency
  and bearing. Click to select, double-click to tune.</li>
<li><b>Beam view</b>: the azimuthal map centred on your QTH; with a rotator the antenna turns along.</li>
<li><b>Selected station</b>: bearing, distance, chance now and for the next 6 hours; Tune, Turn rotator
  and Add to watchlist.</li>
<li><b>CAT log</b> (dock): the CAT terminal.</li>
</ul>
<p>CAT reads the frequency back from the radio; the mode you choose is remembered but not read back.</p>
"""),
    ("🖥 The seven views", "Sats", """
<h3>Sats</h3>
<p>Satellites on the live map: positions, orbits and footprints. Left the passes of your tracked
satellites for the next 24 hours (alert 5 minutes before a pass); right Doppler with the corrected
down- and uplink, <b>Tune</b> and <b>Follow</b>. <b>Manage satellites</b> opens the satellite manager:
TLE sources, selection, orbits and footprints.</p>
<p><b>SSTV from space</b> lists when the ISS (or a satellite) sends pictures: period, frequency, mode and the
next passes over your QTH in that period. Only transmissions that pass over your QTH are listed, in QTH time with
the time zone (UTC when you show times in UTC). <b>▶ Decoder</b> behind a transmission opens the SSTV decoder for it (grey once it has ended). A coming transmission stands at the top; nothing announced yet? Then the panel says so.
HAMIOS reads this from the ARISS announcements and alerts you a day
before, at the start and 10 minutes before each pass. Times can change: the link opens the announcement.</p>
"""),
    ("🖥 The seven views", "Listen", """
<h3>Listen</h3>
<p>Frequency lists to listen to, as tabs: <b>Broadcast (EiBi)</b>, <b>Numbers stations</b> and
<b>Digital modes</b> — each with search and filters. EiBi has <b>On air now</b> and a <b>Today</b> bar per
broadcast (the orange line is now); Numbers stations has <b>Active only</b>.</p>
<p>Click a row: the <b>Selected</b> panel on the right shows the details. <b>Tune</b> (in the row or the big
button) sets frequency and mode on the radio via CAT — AM for broadcasts, the station's mode for numbers
stations, the data mode for digital. A numbers station shows all its frequencies as extra buttons.</p>
<p>With <b>♡</b> you add the selection to your <b>Favourites</b> (one list for all three tabs, with whether it
is on air now); click a favourite to jump to it. Update the EiBi schedule with <b>Update list</b>.</p>
<p><b>★ Own</b>: your own frequencies, in their own file (an EiBi update leaves them alone). They sit at their place
(by frequency) in the lists you choose per frequency under <b>Show in</b>: Broadcast, Numbers stations, Digital modes
and the <b>★ Own list</b> tab, which has all of them together. <b>+ Own</b> adds one (the selected row is the start);
to change one, select it and click <b>✎ Edit own frequency</b>, double-click it, or right-click it (copy, edit, delete).
The <b>Tune</b> button of the frequency you tuned to turns green.</p>
<p><b>Picture modes</b> (Listen tab): SSTV and WEFAX frequencies. For WEFAX the list shows the carrier; <b>Tune</b> puts the radio on USB 1.9 kHz lower. A row opens the decoder in that mode. In WEFAX the card shows the reception status while waiting: whether a fax signal is there, where black and white sit, the tuning (“dial 40 Hz up”) and the line rhythm; the waterfall marks black (1500 Hz) and white (2300 Hz) and shows in green where the signal really is. Tuned in halfway an SSTV picture? <b>Start</b> takes the mode from the rhythm of the signal and draws from there. Tuned in halfway a chart? <b>Start</b> decodes from now without the start tone: speed and slant come from the picture itself, and a click on the chart’s left edge sets the line start. The button then reads <b>Stop</b>: that saves the chart so far and listens for a start tone again. SSTV shows the same kind of status: whether an SSTV signal is there, where the sync pulses sit, the span of the picture tones, the tuning, and which mode the line rhythm fits — also when the VIS code was missed.</p>
<p><b>SDR (beta)</b> (button in Listen): your own receiver in a separate window, without other programs — SDRplay RSP (API 3), HackRF One and RTL-SDR, plus a <b>test signal</b> to try everything without hardware. Waterfall and spectrum with <b>Contrast</b> and <b>Brightness</b>; click to tune, wheel = one step, right-drag moves the band. Modes AM, SAM, FM, WFM, USB, LSB, CW and DSB with a choice of bandwidth; each receiver shows its own gain controls (LNA, IF, VGA, AGC, Bias-T …). <b>My frequencies</b> keeps name, frequency, mode and bandwidth. <b>+ Save</b> opens a form with an empty name (left empty: band and mode); <b>Change</b> and <b>Delete</b> (click twice) work on the selected row; click a column title to sort by name, frequency, mode or bandwidth (again: reversed). With <b>Flags in waterfall</b> every saved frequency in view gets a flag with its name; click a flag to tune there. The spectrum is slightly see-through, so the waterfall shows behind it. HAMIOS does not ship the receiver libraries: <b>Libraries</b> shows which are found and copies them from your installations (SDRplay API, SDR++, SDRangel …) into HAMIOS' own SDR folder, or opens the download page. An RTL-SDR on Windows needs the WinUSB driver (Zadig). WFM plays in <b>stereo</b> with <b>RDS</b> (station name, radio text, programme type, clock); weak stations blend towards mono to keep the noise down. The S-meter reads the signal above the noise floor, and <b>Auto</b> keeps the waterfall brightness just above the noise. Every frequency list has a <b>TRX | SDR</b> switch beside the Tune button, kept per frequency: Tune then goes to the radio or to the SDR window, and the decoder listens to the line-in or to the SDR's audio (shown as LINE-IN or SDR in its header). <b>All TRX</b> and <b>All SDR</b> beside the search field switch every frequency shown in that list at once. <b>Also to</b> (under Sound output) sends the same audio at a fixed level to a second output — for example a virtual audio cable to WSJT-X or fldigi; volume and mute do not change it.</p>
<p><b>Decoder</b> (in Digital modes and Picture modes) — <b>beta</b>: the decoders are still being tested, so decodes can be missed or wrong. It decodes FT8, FT4, WSPR, JT65, JT9 and JS8Call (buttons <b>DIGITAL</b>) and SSTV and WEFAX pictures (buttons <b>PICTURE</b>: the picture grows next to a card with what is decoded — mode, VIS code, lines, sync, slant — and is saved as PNG when complete) from the radio's audio and
follows the mode and frequency picked in the list. <b>Receive only</b> — HAMIOS never transmits. Heard stations go
on the decoder's own map (<b>◱ Map</b>), apart from the main map and with its own layers (paths, callsigns,
day/night, grey line, grid, Maidenhead, country codes), in their band colour; move the mouse over one to see what was received,
click one to pick it. They also appear on the main map. <b>Keep</b> (under the map) sets how long a station stays after its last decode — 5 minutes to 24 hours, or <b>For good</b>: from 80 % of that time it fades, at 90 % the callsign goes, at 95 % the path, at 100 % the station; a changed time counts from that moment. <b>Clear map</b> (top right on that map) removes them. <b>Countries</b> shows the callsign prefix and name of every country; zoom in to see more of them. When the PC clock is more than
half a second off, <b>⟳ Set clock right</b> lets the system synchronise it (asks for permission).
The <b>Noise filter</b> (Off / Light / Strong) calms the waterfall: it flattens the background and mutes steady
carriers and hum so weak signals stand out. It is for the display only; the decoder always gets the untouched audio. With a Yaesu radio on CAT the waterfall also shows the radio's receive filter, updated every few seconds: outside the passband it is dimmed, with the width and IF shift at the bottom (the width in Hz is known for the FT-950); the manual notch is a red line and the contour a violet band. It is not shown while the decoder listens to the SDR.</p>
"""),
    ("🖥 The seven views", "Space", """
<h3>Space</h3>
<p>Space weather and the ionosphere: solar and ionosphere values, the NOAA storm forecast with the
27-day outlook, charts (Kp 48 h, Bz 24 h, X-ray 24 h, solar and band history, <i>Model check</i>),
<i>Meteor scatter</i>, the ionosondes near your QTH, the sunspots and the propagation overview.</p>
<h4>Space weather now</h4>
<p>The NOAA scales for radio blackouts (R), radiation storms (S) and geomagnetic storms (G): now, the worst of the
last 24 hours and the next three days (a level for G, a chance for R and S). Below that what it means at your QTH:
up to which frequency HF is absorbed (D-RAP) and the chance of aurora (OVATION), then the strongest flare, the
highest Kp and the lowest Bz of the last 24 hours with their time, and whether a shock front arrived in the solar
wind. At the bottom the latest NOAA messages, in NOAA's own English. Not everything fits? Scroll the page.</p>
<h4>Meteor scatter</h4>
<p>Meteor trails at about 100 km height reflect VHF signals for a fraction of a second up to a few
seconds: enough for a contact in MSK144 (WSJT-X) over 500–2300 km. The panel shows the active meteor shower
(ZHR now, peak, height of the radiant above your QTH) or "sporadic meteors only", and for the next 24 hours
an <b>MS index</b> per hour: sporadic meteors (most around 06, fewest around 18 local solar time) plus each
active shower × the height of its radiant. It is an indication, not a forecast. Orange marks the best three
hours. <b>Live</b> counts the MSK144 paths reported to PSK Reporter in the last hour and how many have an end
within 2300 km of you. The buttons tune your radio (CAT) to the MSK144 calling frequency of your region.</p>
<p>On the map, <b>Layers → Meteor scatter (live MSK144)</b> draws those paths: a spark at the midpoint marks
where a meteor trail reflected the signal; new paths pulse. <b>Layers → Fireballs (NASA)</b> shows the
fireballs (bolides) of the last two years from NASA CNEOS, sized by impact energy; meteorites may have
fallen from the largest. NASA reports them after a few weeks. Click a path or fireball for details.</p>
"""),
    ("🖥 The seven views", "Antennas", """
<h3>HAM Antenna Designer</h3>
<p>The view <b>Antennas</b> (Ctrl 7, or <b>HAM Antenna Designer</b> in the gear menu) designs an antenna for your garden and
your station and calculates what it does. Until version 6.11 this was a program of its own; it is now part of HAMIOS and has been
built anew. It works by itself: it does not control your radio or rotator.</p>
<ul>
<li><b>Left</b>: antenna, band, frequency and height, your garden, your station and cable. <b>m / ft / inch</b> converts every size.</li>
<li><b>Choose</b>: 21 antennas for the band you picked, from 160 m to 70 cm and CB (27 MHz), including listening antennas such as the loop on
ground and the Beverage. The cloud is the calculated radiation; antennas that do not fit the garden are marked.</li>
<li><b>Yagi</b>: choose 2 to 12 elements (fewer on the low bands, where the boom gets too long). The cutting list gives each element's
length and its place on the boom.</li>
<li><b>Night / Day</b>: the light in the picture, and what it does to your range. The antenna itself stays the same; by day the D layer
swallows the low bands, at night the F2 layer no longer returns the high ones. Typical values, no forecast.</li>
<li><b>Design</b>: the antenna in 3D with its lengths, radials or counterpoise, current and radiation, and the cutting list. Drag to
turn, scroll to zoom. <b>PDF</b> makes a building sheet, <b>Copy</b> puts the list on the clipboard.</li>
<li><b>Graphs</b>: direction, height against elevation, SWR, impedance, Smith chart and where the power goes.</li>
<li><b>Cables</b>: loss and velocity factor of 42 cables, with a mark that tells whether the maker's datasheet confirmed them.</li>
<li><b>Map</b>: where the antenna radiates to, seen from your QTH.</li>
<li><b>Connect</b>: which balun or unun each antenna needs, whether a choke is needed, and where.</li>
<li><b>Safety</b>: the safe distance for your power and mode, and high voltage on the antenna.</li>
</ul>
<h4>How good are the numbers?</h4>
<p>HAMIOS calculates the current on every piece of wire (method of moments) and the reflection from real ground. Loss in the ground
below verticals, the winding recipes for baluns and the place of the choke behind an end-fed are rules of thumb. Houses, trees and
masts are not in the calculation: cut a little longer, measure and trim.</p>
<p><b>The safe distance is an estimate</b>, from d = √(30 · P · G) / E, with a careful limit of 28 V/m next to the official ICNIRP 2020
limit. Very close to the antenna and on the low bands the formula is less certain: keep extra distance there.</p>
"""),
    ("⚙ Settings", "Settings", """
<h3>Settings</h3>
<p>Open them with the gear → <i>Settings…</i>. Tabs on the left: Station, Map, Lightning, Alerts, CAT
(with rotator), Resources, Layout and About. Changes apply immediately and are saved. Use
<i>Find a setting</i> to search all tabs; <i>Reset this tab to defaults</i> sets one tab back.</p>
<ul>
<li><b>CAT</b>: search ports, quick setup (FT-950, FT-817, TS-590, K3/KX3), <i>Test connection</i>
  (asks the radio for its ID) and the CAT terminal.</li>
<li><b>Map</b>: map style with previews, graticule, icons and font sizes.</li>
<li><b>Layout</b>: theme and theme designer, start view, start screen and profiles.</li>
<li><b>About</b>: version and updates, language, dependencies and files.</li>
</ul>
<p>The HUD itself stays dark for now; the theme changes the classic panels, after a restart.</p>
"""),
    ("⚙ Settings", "Profiles", """
<h3>Profiles</h3>
<p><i>Settings → Layout → Profiles</i> stores all settings plus the window position and the active view
under a name. <i>Load</i> applies a profile, <i>Overwrite</i> stores the current state in it.
<i>Save as default</i> and <i>Back to default</i> work with one default profile.</p>
"""),
    ("🔔 Alerts", "Alerts", """
<h3>Alerts</h3>
<p>The <b>bell</b> in the top bar counts new alerts; click it for the list. It holds NOAA alerts, your
thresholds for K-index, X-flares and band reliability, satellites above your horizon, plus everything
HAMIOS 6 itself notices: flares and storms in the briefing, sporadic-E, lightning nearby, watchlist
hits, satellite passes and stale TLE data. Opening the list sets the counter to zero.</p>
"""),
    ("🎧 Decoder", "Audio to a decoder", """
<h3>Getting audio to a decoder (virtual cable)</h3>
<p>There are two cases, and only the second one needs a virtual cable.</p>
<p><b>1. The HAMIOS decoder</b> (Listen › Digital modes › <b>Decoder</b>) needs no cable. It listens to the sound
input chosen at <b>Input</b>: normally the sound card's line-in or the radio's USB Audio CODEC, connected to the
radio's audio output. When you tuned through the <b>TRX | SDR</b> switch on <b>SDR</b> and the SDR receiver runs, the
decoder takes the SDR's audio by itself — its header then shows <b>SDR</b> instead of <b>LINE-IN</b>. Tune through
CAT again and it goes back to the sound input.</p>
<p><b>2. Another program on this PC</b> (WSJT-X, JTDX, JS8Call, fldigi, MMSSTV …) cannot reach HAMIOS's SDR audio
directly. That is what a <b>virtual audio cable</b> is for: a small Windows driver that adds a pretend loudspeaker
and a matching pretend microphone — whatever is played into the one comes out of the other. Well known are
<b>VB-Audio Virtual Cable</b> (free; its devices are called <i>CABLE Input</i> and <i>CABLE Output</i>) and
<b>VAC</b> (Virtual Audio Cable). HAMIOS does not install one: install it yourself, then restart HAMIOS so the new
devices appear in its lists.</p>
<ol>
<li>Open the <b>SDR</b> window (Listen) and start the receiver on the frequency you want.</li>
<li>Under <b>Sound output</b>, at <b>Also to</b>, pick the cable's playback side — e.g. <i>CABLE Input</i>. You keep
hearing the audio on your normal output; the cable gets the same audio at a fixed level. Volume and mute only
change what you hear, not what goes into the cable.</li>
<li>In the other program choose the cable's recording side — e.g. <i>CABLE Output</i> — as its audio input, and set
the level so its meter sits in the green part (WSJT-X: about 30 dB on the bar at the bottom left).</li>
<li>Done: set <b>Also to</b> back to <b>Off</b>.</li>
</ol>
<p><b>The other way round:</b> when another SDR program (SDRuno, SDR#, HDSDR …) plays its audio into a cable, choose
the cable's recording side (<i>CABLE Output</i>) at <b>Input</b> in the HAMIOS decoder; it then decodes that program's
audio.</p>
<p><b>Tips:</b> never make the cable your Windows default device (system sounds would end up in the decoder); one
cable per connection — two programs that both send into the same cable mix their audio; 48 kHz works everywhere.
Hear nothing in the other program? Check in Windows Sound settings › Recording that <i>CABLE Output</i> moves while
the SDR plays.</p>
"""),
]

_V6_NL = [
    ("🚀 Aan de slag", "Welkom bij HAMIOS 6", """
<h3>Welkom bij HAMIOS 6</h3>
<p>HAMIOS 6 toont dezelfde informatie over propagatie, DX, satellieten, onweer en CAT als HAMIOS 5,
in een nieuwe interface: de wereldkaart vult het venster en de rest zweeft erboven in glaspanelen.
HAMIOS 6 draait <b>naast</b> HAMIOS 5 — met een eigen map en eigen instellingen.</p>
<h4>De weg vinden</h4>
<ul>
<li><b>Dock</b> (onder): wissel tussen de zeven schermen — <b>Kaart, Banden, Sats, Ruimte, Console,
  Luisteren, Antennes</b>. De knoppen rechts in het dock horen bij het scherm waar je bent.</li>
<li><b>Bovenbalk</b>: het oordeel en de briefing op één regel, zoeken (Ctrl K), de <b>bel</b> met
  meldingen, de klok (lokale tijd op je QTH en UTC; muis erop voor de volgende verversing) en helemaal rechts
  <b>Help</b> (?), het <b>tandwiel</b> (Instellingen, HAM Antenna Designer), <b>volledig scherm</b> en de rode <b>afsluitknop</b>.</li>
<li><b>CAT-balk</b> (rechtsboven): je radio op elk scherm — frequentie, band ‹ ›, rotorrichting en
  een knop naar de Console.</li>
</ul>
<h4>Toetsenbord</h4>
<ul><li><b>Ctrl 1 … 7</b> — de zeven schermen</li><li><b>Ctrl K</b> — zoeken</li>
<li><b>Esc</b> — Instellingen of Help sluiten</li></ul>
"""),
    ("🚀 Aan de slag", "Eerste start en HAMIOS 5-instellingen", """
<h3>Eerste start en HAMIOS 5-instellingen</h3>
<p>Bij de eerste start zoekt HAMIOS 6 naar HAMIOS 5 naast zijn eigen map (of in
%LOCALAPPDATA%\\HAMIOS) en biedt aan je instellingen over te nemen: station, CAT en rotor, meldingen,
watchlist, satellieten, onweer, kaartlagen en lettergroottes. HAMIOS 5 zelf wordt alleen gelezen,
nooit gewijzigd. Vensterindelingen en v5-profielen worden niet overgenomen — die horen bij de
v5-tegels.</p>
<p>HAMIOS 6 bewaart elke dag een reservekopie van zijn instellingen in <code>config/backup</code>
(laatste 7 dagen).</p>
"""),
    ("🚀 Aan de slag", "Opstartscherm en updates", """
<h3>Opstartscherm en updates</h3>
<p>Tijdens het opstarten zie je een begroeting met je callsign en locator, en de opstartstappen zoals
ze echt gebeuren: instellingen en wereldkaart, DXCC-database, NOAA-ruimteweer, ionosondes, DX-cluster
en WSPR, radio (CAT) en satellieten. Het opstartscherm sluit vanzelf als alles binnen is, of na 20
seconden; een klik of Enter slaat het over. Zet het uit met <i>Tonen bij het opstarten</i>.</p>
<p>HAMIOS 6 zoekt bij het opstarten en daarna elke 6 uur naar een nieuwere versie. Is die er, dan
verschijnt bovenin naast de naam een groene knop <i>Update</i> (klik = downloaden) en staat er een
melding onder het belletje. <i>Instellingen → Over</i> heeft een knop <i>Zoeken naar updates</i>.</p>
<p>Af en toe verschijnt boven de knoppen onderaan een kort <b>nieuwsbericht</b> van de maker. Het komt één keer; sluit het met ×.
Eerdere berichten blijven onder het belletje staan, tab <i>Nieuws</i>, tot je ze daar verwijdert.</p>
"""),
    ("🖥 De zeven schermen", "Kaart", """
<h3>Kaart</h3>
<p>De wereldkaart met alle lagen. Klik op de kaart voor een grootcirkelpad en de voorspelling ervan;
slepen = verschuiven, scrollen = zoomen. Klikken tussen de panelen gaan naar de kaart.</p>
<ul>
<li><b>Briefing</b> (boven): het oordeel, gebeurtenissen zoals zonnevlammen of sporadische E, en de
  beste aanbevelingen — band, mode en frequentie, richting, kans en onderbouwing. Klik op een
  aanbeveling: het pad wordt getekend en met CAT stemt de radio af (<b>Afstemmen</b>).</li>
<li><b>Kaartjes</b> (links): ruimteweer, onweer/QRN en de volgende satellietpas.</li>
<li><b>Zijpaneel</b> (rechts): Spots, WSPR, Mijn signaal, Watchlist en Pad.</li>
<li><b>Dockknoppen</b>: <b>Lagen</b> (kaartstijl en alle overlays, per categorie), <b>Briefing</b> en
  <b>Zijpaneel</b> aan/uit. Het lagenpaneel kun je verplaatsen en sluiten zoals elk ander paneel.</li>
</ul>
<h4>Kaartstijlen</h4>
<p>Klassiek (HAMIOS 5), Donker, Hoog contrast en Satelliet zijn ingebouwd; Nachtlichten en
Reliëf worden gedownload als je ze voor het eerst kiest (publiek domein, Wikimedia Commons). Alle
stijlen tonen dezelfde lagen.</p>
<h4>Weer: bewolking en neerslag</h4>
<p>Twee lagen in <b>Lagen</b> tonen het weer op de kaart, elke 10 minuten ververst zolang ze aan staan:
<b>Bewolking (satelliet)</b> — het infraroodmozaïek van alle weersatellieten (NOAA GMGSI), wereldwijd tot
ca. 72°, dag en nacht; hoge, koude wolkentoppen zijn het witst. <b>Neerslag (radar)</b> — regen en sneeuw van
weerradars (RainViewer), waar radars staan: Europa, Noord-Amerika, Australië, Japan en meer, niet boven open
zee (lichtblauw is sneeuw). Bronnen: NOAA nowCOAST en RainViewer.</p>
<h4>Kustlijnen en eilanden</h4>
<p>De laag <b>Kustlijnen en eilanden (gedetailleerd)</b> tekent scherpe kustlijnen van Natural Earth
(1:10 miljoen) als lijnen, bij elke zoom. Eilanden die te klein zijn om op de kaart te zien krijgen een stip,
zodat DXpedition-eilanden goed vindbaar blijven. Eenmalige download van ca. 3,6 MB.</p>
<h4>DX-lijnen</h4>
<p>In <i>Instellingen → Kaart → DX-lijnen</i> kies je welke spotlijnen getekend worden (alle, alleen recente
spots, of geen — dan alleen de stippen), hun dikte in schermpixels (ze worden niet meer dikker bij inzoomen),
hun dekking en of de streepjes bewegen.</p>
<h4>Scherper bij inzoomen</h4>
<p>De wereldkaart is 4096 px breed. Zoom je ver in, dan schakelt HAMIOS over op scherpere kaarttegels (2× en
4× meer detail) en laadt alleen het stuk dat je ziet. De eerste keer downloadt hij één keer de NASA-kaart op
volle grootte (6–26 MB per stijl) en maakt de tegels in de achtergrond (ca. 30 s; je krijgt een melding onder
het belletje). Uitzetten kan in <i>Instellingen → Kaart</i>.</p>
"""),
    ("🖥 De zeven schermen", "Banden", """
<h3>Banden</h3>
<p><b>Bandradar</b> (links): elke ring is een band — 160 m binnen, 10 m buiten — en elk vakje een uur
(UTC) van vandaag. De kleur is de kans uit het centrale model: dicht, matig, goed of uitstekend. De
bandnamen staan in de opening bovenaan; de wijzer is nu; MUF en LUF in het midden. Wijs een vakje aan
voor band, uur en kans.</p>
<p><b>Banden nu</b> (rechts): status en trend per band, activiteit van het laatste uur volgens het
DX-cluster, aantal spots, beste richting, een frequentie om te proberen (klik = afstemmen, filter
Alle/FT8/CW/SSB) en de modelkans. Radar en lijst gebruiken dezelfde maat als de briefing: het hoogste
van de kans boven je QTH en het beste pad naar een DX-regio.</p>
<p>De kaartjes tonen het oordeel, waar je op moet letten en de volgende bandwissel.</p>
<p>Met de dockknoppen <b>Nu</b> en <b>24 uur</b> wissel je de rechterkant: <i>24 uur</i> is het bandschema voor de komende uren. De kaarten van het propagatie-overzicht open je met <b>Overzicht</b> in het dock, op elk scherm.</p>
"""),
    ("🖥 De zeven schermen", "Console", """
<h3>Console</h3>
<p>De radio en wat je er nu mee kunt werken.</p>
<ul>
<li><b>Radiopaneel</b>: VFO, ±100 Hz en ±1 kHz, frequentie intypen (14.074 of 14074 ⏎), modeknoppen en
  bandknoppen. Elke band onthoudt je laatste frequentie. Onder de frequentie staat klein <b>VFO B</b>, met
  <i>TX (split)</i> als de radio daar zendt. <b>ANT 1</b> / <b>ANT 2</b> onder RX/TX tonen de antennepoort van de
  radio; klik er een om te schakelen (bewaard bij deze frequentie). Amber: deze band of frequentie hoort op de andere
  poort. VFO B en de antenne worden om de paar seconden gelezen, bij Yaesu-CAT en bij Hamlib-radio's die ze doorgeven.</li>
<li><b>Radio-info</b> (knop in de dock): alles wat de radio via CAT vertelt, per categorie — ontvanger, versterking &amp; AGC,
  ruis &amp; filters, zenden, CW, FM &amp; tonen, meters. Yaesu-CAT en Hamlib-radio's. Zolang het open staat, leest het vanzelf om de paar seconden opnieuw; <b>Vernieuwen</b> leest meteen.</li><li><b>Antenne per band</b> (Instellingen › CAT): welke antennepoort van de radio bij welke band hoort. Stem je via CAT een frequentie af of kies je er een terwijl de radio op de andere poort staat, dan volgt een waarschuwing; HAMIOS schakelt de antenne nooit zelf om. Bij Luisteren tonen en schakelen <b>ANT 1</b> / <b>ANT 2</b> naast Afstemmen de poort van de radio, en bewaren hem bij die frequentie: stem je er later via CAT weer op af, dan schakelt HAMIOS terug naar die poort (een poort bij een frequentie gaat voor de bandinstelling). Een bewaarde CAT-instelling bewaart dit ook.</li>
<li><b>Nu te werken</b>: DX-spots gesorteerd op de kans op een verbinding vanaf je QTH, met land,
  frequentie en richting. Klik = kiezen, dubbelklik = afstemmen.</li>
<li><b>Beam-weergave</b>: de azimutale kaart rond je QTH; met een rotor draait de antenne mee.</li>
<li><b>Gekozen station</b>: richting, afstand, kans nu en de komende 6 uur; Afstemmen, Rotor draaien
  en Op de watchlist.</li>
<li><b>CAT-log</b> (dock): de CAT-terminal.</li>
</ul>
<p>CAT leest de frequentie terug van de radio; de mode die je kiest wordt onthouden maar niet
teruggelezen.</p>
"""),
    ("🖥 De zeven schermen", "Sats", """
<h3>Sats</h3>
<p>Satellieten op de echte kaart: posities, banen en footprints. Links de passen van je gevolgde
satellieten voor de komende 24 uur (melding 5 minuten voor een pas); rechts Doppler met de
gecorrigeerde down- en uplink, <b>Afstemmen</b> en <b>Volgen</b>. <b>Satellieten beheren</b> opent de
satellietbeheerder: TLE-bronnen, selectie, banen en footprints.</p>
<p><b>SSTV vanuit de ruimte</b> toont wanneer het ISS (of een satelliet) beelden uitzendt: periode, frequentie,
mode en de volgende overkomsten boven je QTH in die periode. Alleen uitzendingen die over je QTH gaan staan in de
lijst, in QTH-tijd met de tijdzone erbij (UTC als je tijden in UTC toont). <b>▶ Decoder</b> achter een uitzending
opent daarvoor de SSTV-decoder (grijs als hij voorbij is). Een komende uitzending staat bovenaan; is er nog niets aangekondigd, dan meldt het paneel dat. HAMIOS leest dit uit de aankondigingen van ARISS en
waarschuwt een dag vooraf, bij het begin en 10 minuten voor elke overkomst. Tijden kunnen wijzigen: de link opent
de aankondiging.</p>
"""),
    ("🖥 De zeven schermen", "Luisteren", """
<h3>Luisteren</h3>
<p>Frequentielijsten om naar te luisteren, als tabbladen: <b>Omroep (EiBi)</b>, <b>Nummerstations</b>
en <b>Digitale modes</b> — elk met zoeken en filters. EiBi heeft <b>Nu in de lucht</b> en per uitzending een
balk <b>Vandaag</b> (de oranje streep is nu); Nummerstations heeft <b>Alleen actief</b>.</p>
<p>Klik op een regel: het paneel <b>Gekozen</b> rechts toont de details. <b>Afstemmen</b> (in de regel of de grote
knop) zet frequentie en mode op de radio via CAT — AM voor omroepen, de mode van het station bij
nummerstations, de datamode bij digitaal. Een nummerstation toont al zijn frequenties als extra knoppen.</p>
<p>Met <b>♡</b> zet je de keuze bij je <b>Favorieten</b> (één lijst voor alle drie de tabbladen, met of hij nu
uitzendt); klik een favoriet om ernaartoe te gaan. Het EiBi-schema werk je bij met <b>Lijst bijwerken</b>.</p>
<p><b>★ Eigen</b>: je eigen frequenties, in een eigen bestand (een EiBi-update laat ze met rust). Ze staan op hun plek
(op frequentie) in de lijsten die je per frequentie kiest bij <b>Tonen in</b>: Omroep, Nummerstations, Digitale modes
en het tabblad <b>★ Eigen lijst</b>, waar ze allemaal bij elkaar staan. <b>+ Eigen</b> voegt er een toe (de gekozen
regel is het begin); aanpassen: kies hem en klik <b>✎ Eigen frequentie bewerken</b>, dubbelklik, of rechtsklik
(kopiëren, bewerken, verwijderen). De <b>Afstemmen</b>-knop van de frequentie waarop je hebt afgestemd wordt groen.</p>
<p><b>Beeldmodes</b> (tabblad bij Luisteren): SSTV- en WEFAX-frequenties. Bij WEFAX staat de draaggolf in de lijst; <b>Afstemmen</b> zet de radio op USB, 1,9 kHz lager. Een regel opent de decoder in die mode. Bij WEFAX toont de kaart tijdens het wachten de ontvangststatus: of er een faxsignaal is, waar zwart en wit zitten, de afstemming („dial 40 Hz omhoog”) en het regelritme; de waterval markeert zwart (1500 Hz) en wit (2300 Hz) en toont in groen waar het signaal echt zit. Halverwege een SSTV-beeld ingevallen? <b>Start</b> haalt de mode uit het ritme van het signaal en tekent vanaf daar. Halverwege een kaart ingevallen? <b>Start</b> decodeert vanaf nu zonder starttoon: snelheid en scheefstand komen uit het beeld zelf, en een klik op de linkerrand van de kaart zet het regelbegin. De knop heet dan <b>Stop</b>: die bewaart de kaart tot nu toe en luistert weer naar een starttoon. SSTV toont dezelfde soort status: of er een SSTV-signaal is, waar de syncpulsen zitten, het bereik van de beeldtonen, de afstemming en bij welke mode het regelritme past — ook als de VIS-code gemist is.</p>
<p><b>SDR (beta)</b> (knop bij Luisteren): je eigen ontvanger in een apart venster, zonder andere programma's — SDRplay RSP (API 3), HackRF One en RTL-SDR, plus een <b>testsignaal</b> om alles zonder hardware te proberen. Waterval en spectrum met <b>Contrast</b> en <b>Helderheid</b>; klik om af te stemmen, muiswiel = één stap, rechts slepen verschuift de band. Modes AM, SAM, FM, WFM, USB, LSB, CW en DSB met een keuze in bandbreedte; elke ontvanger toont zijn eigen gainbediening (LNA, IF, VGA, AGC, Bias-T …). <b>Mijn frequenties</b> bewaart naam, frequentie, mode en bandbreedte. <b>+ Bewaar</b> opent een formulier met een lege naam (leeg gelaten: band en mode); <b>Wijzigen</b> en <b>Verwijderen</b> (twee keer klikken) werken op de gekozen regel; klik een kolomkop om op naam, frequentie, mode of bandbreedte te sorteren (nogmaals: omgekeerd). Met <b>Vlaggen in waterval</b> krijgt elke bewaarde frequentie in beeld een vlaggetje met de naam; klik een vlag om erheen te gaan. Het spectrum is iets doorzichtig, zodat de waterval erachter te zien is. HAMIOS levert de ontvangerbibliotheken niet mee: <b>Bibliotheken</b> laat zien welke gevonden zijn en kopieert ze uit je installaties (SDRplay API, SDR++, SDRangel …) naar de eigen SDR-map van HAMIOS, of opent de downloadpagina. Een RTL-SDR heeft op Windows de WinUSB-driver nodig (Zadig). WFM speelt in <b>stereo</b> met <b>RDS</b> (zendernaam, radiotekst, programmatype, klok); zwakke zenders schuiven naar mono om de ruis te beperken. De S-meter meet het signaal boven de ruisvloer, en <b>Auto</b> houdt de helderheid van de waterval net boven de ruis. Elke frequentielijst heeft naast de Afstemmen-knop een schakelaar <b>TRX | SDR</b>, onthouden per frequentie: Afstemmen gaat dan naar de radio of naar het SDR-venster, en de decoder luistert naar de line-in of naar het geluid van de SDR (in zijn kop staat LINE-IN of SDR). <b>Alles TRX</b> en <b>Alles SDR</b> naast het zoekveld zetten alle frequenties die in die lijst staan in één keer om. <b>Ook naar</b> (onder Geluidsuitgang) stuurt hetzelfde geluid op vaste sterkte naar een tweede uitgang — bijvoorbeeld een virtuele audiokabel naar WSJT-X of fldigi; volume en dempen veranderen het niet.</p>
<p><b>Decoder</b> (bij Digitale modes en Beeldmodes) — <b>beta</b>: de decoders worden nog getest, dus meldingen kunnen ontbreken of fout zijn. Hij decodeert FT8, FT4, WSPR, JT65, JT9 en JS8Call (knoppen <b>DIGITAAL</b>) en SSTV- en WEFAX-beelden (knoppen <b>BEELD</b>: het beeld groeit naast een kaart met wat hij decodeert — mode, VIS-code, regels, sync, scheefstand — en wordt als PNG bewaard als het compleet is) uit het geluid van de radio en
volgt de mode en frequentie die je in de lijst kiest. <b>Alleen ontvangen</b> — HAMIOS zendt nooit. Gehoorde stations
komen op de eigen kaart van de decoder (<b>◱ Kaart</b>), los van de hoofdkaart en met eigen lagen (lijnen, roepnamen,
dag/nacht, grijze lijn, raster, Maidenhead, landcodes), in hun bandkleur; ga er met de muis op staan om te zien wat er is
ontvangen, klik er een om hem te kiezen. Ze staan ook op de hoofdkaart. <b>Bewaren</b> (onder de kaart) bepaalt hoe lang een station na de laatste decode blijft — 5 minuten tot 24 uur, of <b>Altijd</b>: vanaf 80 % van die tijd vervaagt het, op 90 % verdwijnt de roepnaam, op 95 % het pad, op 100 % het station; een gewijzigde tijd telt vanaf dat moment. Staat de pc-klok meer dan een halve seconde
verkeerd, dan zet <b>⟳ Klok gelijkzetten</b> hem via het systeem gelijk (vraagt om toestemming). <b>Kaart wissen</b>
(rechtsboven op die kaart) haalt de stations weg. <b>Landcodes</b> toont van elk land de prefix en de naam; zoom in om er meer te zien. Het <b>Ruisfilter</b> (Uit / Licht / Sterk) maakt de waterfall rustiger: de achtergrond wordt vlak en
vaste draaggolven en brom worden gedempt, zodat zwakke signalen opvallen. Het is alleen voor het beeld; de decoder
krijgt altijd het onbewerkte geluid. Met een Yaesu-radio op CAT toont de waterfall ook het ontvangstfilter van de radio, om de paar seconden bijgewerkt: buiten de doorlaat is hij gedimd, met de breedte en IF-shift onderaan (de breedte in Hz is bekend voor de FT-950); de handmatige notch is een rode lijn en de contour een violette band. Luistert de decoder naar de SDR, dan staat het er niet.</p>
"""),
    ("🖥 De zeven schermen", "Ruimte", """
<h3>Ruimte</h3>
<p>Ruimteweer en de ionosfeer: zon- en ionosfeerwaarden, de NOAA-stormverwachting met het
27-dagen-vooruitzicht, grafieken (Kp 48 u, Bz 24 u, X-ray 24 u, zon- en bandgeschiedenis, <i>Modelcheck</i>),
<i>Meteor scatter</i>, de ionosondes rond je QTH, de zonnevlekken en het propagatie-overzicht.</p>
<h4>Ruimteweer nu</h4>
<p>De NOAA-schalen voor radio-uitval (R), stralingsstormen (S) en geomagnetische stormen (G): nu, het ergste van de
laatste 24 uur en de komende drie dagen (een niveau voor G, een kans voor R en S). Daaronder wat dat op je QTH
betekent: tot welke frequentie HF wordt geabsorbeerd (D-RAP) en de kans op aurora (OVATION), dan de sterkste flare,
de hoogste Kp en de laagste Bz van de laatste 24 uur met de tijd erbij, en of er een schokgolf in de zonnewind is
aangekomen. Onderaan de laatste NOAA-meldingen, in het Engels van NOAA zelf. Past niet alles? Scroll de pagina.</p>
<h4>Meteor scatter</h4>
<p>Meteoorsporen op zo'n 100 km hoogte weerkaatsen VHF-signalen een fractie van een seconde tot enkele
seconden: genoeg voor een verbinding in MSK144 (WSJT-X) over 500–2300 km. Het paneel toont de actieve
meteorenzwerm (ZHR nu, piek, hoogte van de radiant boven je QTH) of "alleen sporadische meteoren", en voor de
komende 24 uur een <b>MS-index</b> per uur: sporadische meteoren (het meest rond 06, het minst rond 18 uur
lokale zonnetijd) plus elke actieve zwerm × de hoogte van zijn radiant. Het is een indicatie, geen
voorspelling. Oranje markeert de beste drie uur. <b>Live</b> telt de MSK144-paden die het afgelopen uur bij
PSK Reporter zijn gemeld, en hoeveel daarvan een eindpunt binnen 2300 km van jou hebben. De knoppen stemmen je
radio (CAT) af op de MSK144-aanroepfrequentie van je regio.</p>
<p>Op de kaart tekent <b>Lagen → Meteor scatter (live MSK144)</b> die paden: een vonkje halverwege markeert
waar een meteoorspoor het signaal weerkaatste; nieuwe paden pulseren. <b>Lagen → Vuurbollen (NASA)</b> toont
de vuurbollen (bolides) van de laatste twee jaar van NASA CNEOS, met de grootte naar inslagenergie; bij de
grootste kunnen meteorieten zijn gevallen. NASA meldt ze pas na enkele weken. Klik op een pad of vuurbol voor
de details.</p>
"""),
    ("🖥 De zeven schermen", "Antennes", """
<h3>HAM Antenna Designer</h3>
<p>Het scherm <b>Antennes</b> (Ctrl 7, of <b>HAM Antenna Designer</b> in het tandwielmenu) ontwerpt een antenne voor je tuin en je
station en berekent wat die doet. Tot en met versie 6.11 was dit een los programma; nu zit het in HAMIOS zelf en is het helemaal
opnieuw gebouwd. Het staat op zichzelf: het bedient je radio of rotor niet.</p>
<ul>
<li><b>Links</b>: antenne, band, frequentie en hoogte, je tuin, je station en kabel. <b>m / ft / inch</b> rekent alle maten om.</li>
<li><b>Kiezen</b>: 21 antennes voor de gekozen band, van 160 m tot 70 cm en CB (27 MHz), ook luisterantennes zoals de loop op de grond en
de Beverage. De wolk is de berekende straling; antennes die niet in de tuin passen zijn gemarkeerd.</li>
<li><b>Yagi</b>: kies 2 tot 12 elementen (minder op de lage banden, daar wordt de boom te lang). De zaaglijst geeft per element de lengte
en de plaats op de boom.</li>
<li><b>Nacht / Dag</b>: het licht in de tekening, en wat dat doet met je bereik. De antenne zelf blijft gelijk; overdag dempt de D-laag de
lage banden, 's nachts kaatst de F2-laag de hoge niet meer terug. Typische waarden, geen voorspelling.</li>
<li><b>Ontwerp</b>: de antenne in 3D met lengtes, radialen of tegengewicht, stroom en straling, en de zaaglijst. Sleep om te draaien,
scroll om te zoomen. <b>PDF</b> maakt een bouwblad, <b>Kopie</b> zet de lijst op het klembord.</li>
<li><b>Grafieken</b>: richting, hoogte tegen opstraling, SWR, impedantie, Smithkaart en waar het vermogen blijft.</li>
<li><b>Kabels</b>: demping en velocity factor van 42 kabels, met een teken dat zegt of de datasheet van de fabrikant ze bevestigt.</li>
<li><b>Kaart</b>: waar de antenne heen straalt, gezien vanaf je QTH.</li>
<li><b>Aansluiten</b>: welke balun of unun elke antenne nodig heeft, of er een choke bij moet, en waar.</li>
<li><b>Veiligheid</b>: de veilige afstand bij jouw vermogen en mode, en hoge spanning op de antenne.</li>
</ul>
<h4>Hoe goed zijn de getallen?</h4>
<p>HAMIOS berekent de stroom op elk stukje draad (momentenmethode) en de weerkaatsing van echte grond. Het verlies in de grond onder
verticals, de wikkelrecepten van baluns en de plek van de choke achter een eindgevoede antenne zijn vuistregels. Huizen, bomen en
masten zitten niet in de berekening: knip iets langer, meet en kort in.</p>
<p><b>De veilige afstand is een schatting</b>, uit d = √(30 · P · G) / E, met een voorzichtige limiet van 28 V/m naast de officiële limiet
van ICNIRP 2020. Heel dicht bij de antenne en op de lage banden is de formule minder zeker: houd daar extra afstand.</p>
"""),
    ("⚙ Instellingen", "Instellingen", """
<h3>Instellingen</h3>
<p>Open ze via het tandwiel → <i>Instellingen…</i>. Links de tabbladen: Station, Kaart, Onweer,
Meldingen, CAT (met rotor), Bronnen, Lay-out en Over. Wijzigingen werken meteen en worden bewaard.
<i>Instelling zoeken</i> zoekt in alle tabbladen; <i>Dit tabblad terug naar standaard</i> zet één
tabblad terug.</p>
<ul>
<li><b>CAT</b>: poorten zoeken, snel instellen (FT-950, FT-817, TS-590, K3/KX3), <i>Verbinding testen</i>
  (vraagt de radio om zijn ID) en de CAT-terminal.</li>
<li><b>Kaart</b>: kaartstijl met voorbeelden, graticule, iconen en lettergroottes.</li>
<li><b>Lay-out</b>: thema en thema-designer, startscherm, opstartscherm en profielen.</li>
<li><b>Over</b>: versie en updates, taal, afhankelijkheden en bestanden.</li>
</ul>
<p>De HUD zelf blijft voorlopig donker; het thema verandert de klassieke panelen, na een herstart.</p>
"""),
    ("⚙ Instellingen", "Profielen", """
<h3>Profielen</h3>
<p><i>Instellingen → Lay-out → Profielen</i> bewaart alle instellingen plus de vensterpositie en het
actieve scherm onder een naam. <i>Laden</i> past een profiel toe, <i>Overschrijven</i> bewaart de
huidige toestand erin. <i>Opslaan als standaard</i> en <i>Terug naar standaard</i> werken met één
standaardprofiel.</p>
"""),
    ("🔔 Meldingen", "Meldingen", """
<h3>Meldingen</h3>
<p>De <b>bel</b> in de bovenbalk telt nieuwe meldingen; klik erop voor de lijst. Daarin staan
NOAA-meldingen, je drempels voor K-index, X-flares en bandbetrouwbaarheid, satellieten boven je
horizon, en alles wat HAMIOS 6 zelf opmerkt: zonnevlammen en stormen uit de briefing, sporadische E,
onweer dichtbij, watchlist-treffers, satellietpassen en verouderde TLE-gegevens. De lijst openen zet
de teller op nul.</p>
"""),
    ("🎧 Decoder", "Geluid naar een decoder", """
<h3>Geluid naar een decoder sturen (virtual cable)</h3>
<p>Er zijn twee gevallen, en alleen het tweede heeft een virtual cable nodig.</p>
<p><b>1. De decoder van HAMIOS</b> (Luisteren › Digitale modes › <b>Decoder</b>) heeft geen kabel nodig. Hij luistert
naar de geluidsingang die bij <b>Ingang</b> staat: meestal de line-in van de geluidskaart of de USB Audio CODEC van de
radio, aangesloten op de geluidsuitgang van de radio. Heb je via de schakelaar <b>TRX | SDR</b> op <b>SDR</b>
afgestemd en draait de SDR-ontvanger, dan neemt de decoder vanzelf het geluid van de SDR — in de kop staat dan
<b>SDR</b> in plaats van <b>LINE-IN</b>. Stem je weer via CAT af, dan gaat hij terug naar de geluidsingang.</p>
<p><b>2. Een ander programma op deze pc</b> (WSJT-X, JTDX, JS8Call, fldigi, MMSSTV …) kan niet zomaar bij het
SDR-geluid van HAMIOS. Daar is een <b>virtual audio cable</b> voor: een klein Windows-stuurprogramma dat een
nep-luidspreker en een bijbehorende nep-microfoon toevoegt — wat je in de ene afspeelt, komt uit de andere. Bekend zijn
<b>VB-Audio Virtual Cable</b> (gratis; de apparaten heten <i>CABLE Input</i> en <i>CABLE Output</i>) en <b>VAC</b>
(Virtual Audio Cable). HAMIOS installeert er geen: installeer hem zelf en start HAMIOS daarna opnieuw, zodat de nieuwe
apparaten in de lijsten staan.</p>
<ol>
<li>Open het <b>SDR</b>-venster (Luisteren) en start de ontvanger op de gewenste frequentie.</li>
<li>Kies onder <b>Geluidsuitgang</b>, bij <b>Ook naar</b>, de afspeelkant van de kabel — bijv. <i>CABLE Input</i>. Je
blijft het geluid op je gewone uitgang horen; de kabel krijgt hetzelfde geluid op een vast niveau. Volume en dempen
veranderen alleen wat jij hoort, niet wat de kabel in gaat.</li>
<li>Kies in het andere programma de opnamekant van de kabel — bijv. <i>CABLE Output</i> — als geluidsingang, en zet het
niveau zo dat de meter in het groen staat (WSJT-X: ongeveer 30 dB op de balk linksonder).</li>
<li>Klaar: zet <b>Ook naar</b> weer op <b>Uit</b>.</li>
</ol>
<p><b>Andersom:</b> speelt een ander SDR-programma (SDRuno, SDR#, HDSDR …) zijn geluid in een kabel af, kies dan de
opnamekant van de kabel (<i>CABLE Output</i>) bij <b>Ingang</b> in de decoder van HAMIOS; die decodeert dan het geluid
van dat programma.</p>
<p><b>Tips:</b> maak de kabel nooit je standaardapparaat in Windows (dan komen systeemgeluiden in de decoder); één kabel
per verbinding — twee programma's die in dezelfde kabel sturen, mengen hun geluid; 48 kHz werkt overal. Hoort het
andere programma niets? Kijk in Windows bij Geluid › Opnemen of <i>CABLE Output</i> beweegt terwijl de SDR speelt.</p>
"""),
]

# v5-onderwerpen die alleen over de oude bediening gaan (vervangen door hierboven)
_DROP = {"Welcome", "Panels and layout", "Start screen and updates", "Settings overview",
         "Layout profiles", "Alerts panel",
         "Welkom", "Panelen en indeling", "Opstartscherm en updates", "Instellingen overzicht",
         "Layout-profielen", "Meldingen-paneel"}

_REPLACE_EN = [("🗺 Overlays", "Layers (dock of the Map view)"), ("🪟 Panels", "the dock"),
               ("⚙ Settings →", "Settings (gear) →")]
_REPLACE_NL = [("🗺 Overlays", "Lagen (dock van de Kaart)"), ("🪟 Panelen", "het dock"),
               ("🪟 Panels", "het dock"), ("⚙ Instellingen →", "Instellingen (tandwiel) →"),
               ("⚙ Settings →", "Instellingen (tandwiel) →")]


# Gerichte herschrijvingen per v5-onderwerp: {titel: (nieuwe titel | None, [(oud, nieuw), …])}.
# tests/test_help6.py controleert dat elke 'oud' nog in de v5-tekst staat.
_FIX_EN = {
    "World map and overlays": ("World map and layers", [
        ("via the <b>Layers (dock of the Map view)</b> button in the header.",
         "via <b>Layers</b> in the dock of the Map view; the map style is chosen there or in "
         "<b>Settings → Map</b>."),
    ]),
    "QTH and great-circle path": (None, [
        ("appears on the <b>Azimuthal map</b>.", "appears in the <b>Beam view</b> of the Console."),
    ]),
    "Azimuthal map and rotator": ("Beam view and rotator", [
        ("<h3>Azimuthal map</h3>", "<h3>Beam view (Console)</h3>"),
        ("<li><b>Click</b>: path and path forecast to that point.</li>",
         "<li><b>Click</b>: path and path forecast to that point (on the map and in the side panel "
         "<i>Path</i>).</li>"),
        ("the antenna turns when you click.",
         "the antenna turns when you click. The Console button <b>Turn rotator</b> turns it to the "
         "selected station."),
    ]),
    "Solar / Ionosphere panel": ("Solar / Ionosphere", [
        ("<p>This panel shows current solar parameters",
         "<p><b>Space → Solar · ionosphere</b> shows the current solar parameters"),
        ("(set in header).", "(<b>Settings → Resources → Data</b>; the time to the next refresh is "
                             "in the tooltip of the clock)."),
    ]),
    "Bands now": (None, [
        ("<p>Click a band to pick a frequency and send it to the radio via CAT.</p>",
         "<p>This is <b>Bands → Now</b>. The <b>Try</b> column suggests a mode and frequency; click "
         "it to tune the radio via CAT. <b>24 hours</b> in the dock shows the band schedule; "
         "<b>Overview</b> opens the propagation overview.</p>"),
    ]),
    "Propagation Advice": (None, [
        ("See also <b>ⓘ How to read this</b> in the panel.",
         "The advice is the <b>Briefing</b> card of the Map view."),
    ]),
    "Propagation overview": (None, [
        ("follows the panel width (1–3); in a low panel you can scroll.",
         "follows the width of the window (1–3); you can scroll. Open it with <b>Overview</b> in the dock (on every view) as a pop-up."),
    ]),
    "Path forecast": (None, [
        ("click the map or the azimuthal map,", "click the map or the Beam view,"),
        ("<h3>Path forecast — when can I work it?</h3>",
         "<h3>Path forecast — when can I work it?</h3>\n<p>On the Map view: side panel, tab "
         "<b>Path</b>.</p>"),
    ]),
    "Propagation model": (None, [
        ("<p>All panels and the advice use", "<p>All views and the advice use"),
    ]),
    "Ionosondes": (None, [
        (" In a narrow panel the foEs and age columns are hidden.", " Open via <b>Space → Ionosondes</b>."),
    ]),
    "Watchlist": (None, [
        ("an alert in the Alerts panel,", "an alert under the <b>bell</b> in the top bar,"),
    ]),
    "Satellite Tracking": (None, [
        ("<li>Click <b>🛰 Satellite</b> in the header.</li>",
         "<li>Open <b>Sats → Manage satellites</b>.</li>"),
        ("(also used by the passes panel)", "(also used for the passes in the Sats view)"),
    ]),
    "Doppler": (None, [
        ("<p>Track satellites via <b>🛰 Satellite</b> (tick <b>Position</b>).</p>",
         "<p>Doppler is part of the <b>Sats</b> view. Track satellites via <b>Manage satellites</b> "
         "(tick <b>Position</b>).</p>"),
    ]),
    "Lightning detection and QRN": (None, [
        ("<p>The Lightning panel shows the QRN level",
         "<p>The lightning card on the Map view shows the QRN level"),
        ("<p>The panel shows the <b>total discharges</b>", "<p>The card shows the <b>total discharges</b>"),
    ]),
    "CAT radio interface": (None, [
        ("<h4>Frequency in the header</h4>", "<h4>CAT bar</h4>"),
        ("the current radio frequency appears in the header (polled every 2 seconds).",
         "the current radio frequency appears in the <b>CAT bar</b> at the top right of every view "
         "(polled every 2 seconds), with band ‹ › buttons."),
        ("see <i>Azimuthal map and rotator</i>.", "see <i>Beam view and rotator</i>."),
    ]),
    "Requirements and files": (None, [
        ("(faster azimuthal map)", "(faster Beam view and map styles)"),
        ("— all settings and window positions", "— all settings (a daily backup is kept)"),
        ("<li><code>hamios_profiles.json</code> — layout profiles</li>",
         "<li><code>hamios_profiles.json</code> — saved profiles (Settings → Layout)</li>"),
    ]),
}

_FIX_NL = {
    "Wereldkaart en overlays": ("Wereldkaart en lagen", [
        ("via de <b>Lagen (dock van de Kaart)</b>-knop in de header.",
         "via <b>Lagen</b> in het dock van de Kaart; de kaartstijl kiest u daar of in "
         "<b>Instellingen → Kaart</b>."),
    ]),
    "QTH en grootcirkelpad": (None, [
        ("verschijnt op de <b>Azimutale kaart</b>.", "verschijnt in de <b>Beam-weergave</b> van de Console."),
    ]),
    "Azimutale kaart en rotor": ("Beam-weergave en rotor", [
        ("<h3>Azimutale kaart</h3>", "<h3>Beam-weergave (Console)</h3>"),
        ("<li><b>Klik</b>: pad en padvoorspelling naar dat punt.</li>",
         "<li><b>Klik</b>: pad en padvoorspelling naar dat punt (op de kaart en in het zijpaneel "
         "<i>Pad</i>).</li>"),
        ("gevraagde richting.</p>",
         "gevraagde richting. De Console-knop <b>Rotor draaien</b> draait naar het gekozen station.</p>"),
    ]),
    "Solar / Ionosfeer paneel": ("Solar / Ionosfeer", [
        ("<p>Dit paneel toont de actuele solar-parameters",
         "<p><b>Ruimte → Zon · ionosfeer</b> toont de actuele solar-parameters"),
        ("(instelbaar in header).", "(<b>Instellingen → Resources → Data</b>; de tijd tot de volgende "
                                    "verversing staat in de tooltip van de klok)."),
    ]),
    "Banden nu": (None, [
        ("<p>Klik op een band om een frequentie te kiezen en via CAT naar de radio te sturen.</p>",
         "<p>Dit is <b>Banden → Nu</b>. De kolom <b>Probeer</b> stelt een mode en frequentie voor; "
         "klik erop om de radio via CAT af te stemmen. <b>24 uur</b> in het dock toont het bandschema; "
         "<b>Overzicht</b> opent het propagatie-overzicht.</p>"),
    ]),
    "Propagatie Advies": (None, [
        ("Zie ook <b>ⓘ Hoe lees ik dit</b> in het paneel.",
         "Het advies is de kaart <b>Briefing</b> op het Kaart-scherm."),
    ]),
    "Propagatie-overzicht": (None, [
        ("Het aantal kolommen past zich aan de paneelbreedte aan (1–3); in een laag paneel kunt u scrollen.",
         "Het aantal kolommen past zich aan de vensterbreedte aan (1–3); u kunt scrollen. Open het met "
         "<b>Overzicht</b> in het dock (op elk scherm) als pop-up."),
    ]),
    "Padvoorspelling": (None, [
        ("klik op de kaart of de azimutale kaart,", "klik op de kaart of de Beam-weergave,"),
        ("<h3>Padvoorspelling — wanneer kan ik daar werken?</h3>",
         "<h3>Padvoorspelling — wanneer kan ik daar werken?</h3>\n<p>Op het Kaart-scherm: zijpaneel, "
         "tab <b>Pad</b>.</p>"),
    ]),
    "Propagatiemodel": (None, [
        ("<p>Alle panelen en het advies gebruiken", "<p>Alle schermen en het advies gebruiken"),
    ]),
    "Ionosondes": (None, [
        (" In een smal paneel verdwijnen de kolommen foEs en leeftijd.", " Te openen via <b>Ruimte → Ionosondes</b>."),
    ]),
    "Watchlist": (None, [
        ("een melding in het meldingen-paneel,", "een melding onder de <b>bel</b> in de bovenbalk,"),
    ]),
    "Satelliet Tracking": (None, [
        ("<li>Klik op <b>🛰 Satellite</b> in de header.</li>",
         "<li>Open <b>Sats → Satellieten beheren</b>.</li>"),
        ("(ook voor het overkomstenpaneel)", "(ook voor de overkomsten in het Sats-scherm)"),
    ]),
    "Doppler": (None, [
        ("<p>Satellieten volgt u via <b>🛰 Satellite</b> (vinkje <b>Positie</b>).</p>",
         "<p>Doppler zit in het <b>Sats</b>-scherm. Satellieten volgt u via <b>Satellieten beheren</b> "
         "(vinkje <b>Positie</b>).</p>"),
    ]),
    "Bliksemdetectie en QRN": (None, [
        ("<p>Het Onweer-paneel toont het QRN-niveau", "<p>De onweerkaart op het Kaart-scherm toont het QRN-niveau"),
        ("<p>Het paneel toont het <b>totaal aantal ontladingen</b>",
         "<p>De kaart toont het <b>totaal aantal ontladingen</b>"),
        ("<li><b>Header-melding (rood)</b> — ⚡ ONWEER X km verschijnt gecentreerd in de header.</li>",
         "<li><b>Melding (rood)</b> — ⚡ ONWEER X km verschijnt onder de <b>bel</b> in de bovenbalk.</li>"),
    ]),
    "CAT radio-interface": (None, [
        ("<h4>Frequentie in header</h4>", "<h4>CAT-balk</h4>"),
        ("verschijnt de actuele frequentie van uw radio in de header",
         "verschijnt de actuele frequentie van uw radio in de <b>CAT-balk</b> rechtsboven op elk scherm "
         "(met band ‹ ›)"),
        ("zie <i>Azimutale kaart en rotor</i>.", "zie <i>Beam-weergave en rotor</i>."),
    ]),
    "Vereisten en bestanden": (None, [
        ("(snellere azimutale kaart)", "(snellere Beam-weergave en kaartstijlen)"),
        ("— alle instellingen en vensterposities", "— alle instellingen (er wordt dagelijks een back-up bewaard)"),
        ("<li><code>hamios_profiles.json</code> — layout-profielen</li>",
         "<li><code>hamios_profiles.json</code> — opgeslagen profielen (Instellingen → Layout)</li>"),
    ]),
}


# ── geïllustreerde help ─────────────────────────────────────────────────────────
# Per afbeelding: (bestand, onderwerp-titel EN, onderwerp-titel NL, [(sleutel, EN, NL)]).
# De nummers op de afbeelding volgen deze volgorde. make_help_images.py maakt de
# afbeeldingen (hud/help_img/<taal>/<bestand>.jpg) en zet de nummers op de
# onderdelen die bij de sleutels horen; tests/test_help_images.py bewaakt dat.
FIGURES = [
    ("window", "Welcome to HAMIOS 6", "Welkom bij HAMIOS 6", [
        ("verdict", "Verdict and one-line briefing: how the bands are now.",
                    "Oordeel en briefing in één regel: hoe de banden er nu voor staan."),
        ("search", "Search (Ctrl K): a callsign, locator, country, band or setting.",
                   "Zoeken (Ctrl K): roepnaam, locator, land, band of instelling."),
        ("bell", "Alerts: the number of new alerts; click for the list.",
                 "Meldingen: het aantal nieuwe meldingen; klik voor de lijst."),
        ("clock", "Local time at your QTH and UTC; hover for the next data refresh.",
                  "Lokale tijd op je QTH en UTC; wijs aan voor de volgende verversing."),
        ("catbar", "CAT bar: your radio on every view: frequency, band, rotator and the Console.",
                   "CAT-balk: je radio op elk scherm: frequentie, band, rotor en de Console."),
        ("help", "Help (F1): this window.", "Help (F1): dit venster."),
        ("gear", "Settings, HAM Antenna Designer and more.", "Instellingen, HAM Antenna Designer en meer."),
        ("full", "Full screen (F11).", "Volledig scherm (F11)."),
        ("exit", "Exit HAMIOS 6 (asks first).", "HAMIOS 6 afsluiten (vraagt eerst)."),
        ("dock", "Dock: the seven views (Ctrl 1 … 7).", "Dock: de zeven schermen (Ctrl 1 … 7)."),
        ("overview", "Overview: the propagation overview as a pop-up, on every view.",
                     "Overzicht: het propagatie-overzicht als pop-up, op elk scherm."),
        ("viewbtns", "Buttons of the current view (here: Layers, Briefing, Side panel).",
                     "Knoppen van het huidige scherm (hier: Lagen, Briefing, Zijpaneel)."),
    ]),
    ("map", "Map", "Kaart", [
        ("brief", "Briefing: verdict, events and recommendations. Click one to draw the path and tune.",
                  "Briefing: oordeel, gebeurtenissen en aanbevelingen. Klik er een voor het pad en afstemmen."),
        ("space", "Space weather: SFI, Kp, X-ray and Bz.", "Ruimteweer: SFI, Kp, röntgen en Bz."),
        ("lightning", "Lightning · QRN: nearest strike and its direction.",
                      "Onweer · QRN: dichtstbijzijnde inslag en de richting."),
        ("nextpass", "Next satellite pass.", "Volgende satellietovergang."),
        ("side", "Side panel: Spots, WSPR, My signal, Watchlist and Path.",
                 "Zijpaneel: Spots, WSPR, Mijn signaal, Watchlist en Pad."),
        ("map", "The map: click for a great-circle path, drag to pan, scroll to zoom.",
                "De kaart: klik voor een grootcirkelpad, sleep om te schuiven, scroll om te zoomen."),
    ]),
    ("layers", "Map", "Kaart", [
        ("style", "Layers: map style. Each view keeps its own style.",
                  "Lagen: kaartstijl. Elk scherm houdt zijn eigen stijl."),
        ("overlays", "Map layers: grey line, aurora, D-RAP, grid, DX spots, satellites, lightning …",
                     "Kaartlagen: grijze lijn, aurora, D-RAP, raster, DX-spots, satellieten, onweer …"),
        ("propmap", "Propagation map with its band.", "Propagatiekaart met de band."),
        ("panels", "Panels of this view on/off.", "Panelen van dit scherm aan/uit."),
    ]),
    ("bands", "Bands", "Banden", [
        ("radar", "Band radar: rings = bands, slices = hours, colour = chance. Hover for details.",
                  "Bandradar: ringen = banden, taartpunten = uren, kleur = kans. Wijs aan voor details."),
        ("list", "Bands now: status, activity, spots, direction and a frequency to try (click = tune).",
                 "Banden nu: status, activiteit, spots, richting en een frequentie om te proberen (klik = afstemmen)."),
        ("viewbtns", "Now / 24 hours: switch the right-hand side.", "Nu / 24 uur: wissel de rechterkant."),
    ]),
    ("console", "Console", "Console", [
        ("rig", "Radio: VFO A and B, meters, antenna, mode and band buttons.", "Radio: VFO A en B, meters, antenne, mode- en bandknoppen."),
        ("work", "Workable now: click to select, double-click to tune.",
                 "Nu werkbaar: klik = selecteren, dubbelklik = afstemmen."),
        ("beam", "Beam view: open directions and countries around your QTH, your antenna heading.",
                 "Beam-weergave: open richtingen en landen rond je QTH, je antennerichting."),
        ("station", "Selected station: bearing, distance, chance; Tune, Turn rotator, Watchlist.",
                    "Gekozen station: richting, afstand, kans; Afstemmen, Rotor draaien, Watchlist."),
        ("viewbtns", "Layers of the beam map and the CAT log.", "Lagen van de beam-kaart en het CAT-log."),
    ]),
    ("sats", "Sats", "Sats", [
        ("map", "Satellites on the map: positions, orbits and footprints.",
                "Satellieten op de kaart: posities, banen en footprints."),
        ("passes", "Passes for the next 24 hours.", "Overgangen voor de komende 24 uur."),
        ("doppler", "Doppler: corrected down- and uplink, Tune and Follow.",
                    "Doppler: gecorrigeerde down- en uplink, Afstemmen en Volgen."),
        ("viewbtns", "Manage satellites and the Sats layers (orbit hours back and ahead).",
                     "Satellieten beheren en de Sats-lagen (uren baan terug en vooruit)."),
    ]),
    ("listen", "Listen", "Luisteren", [
        ("lists", "Broadcast (EiBi), numbers stations and digital modes, with search and filters.",
                  "Omroep (EiBi), nummerstations en digitale modes, met zoeken en filters."),
        ("selected", "Selected: details, Tune, favourite and your notes for that frequency.",
                     "Gekozen: details, Afstemmen, favoriet en je notities bij die frequentie."),
    ]),
    ("antennas", "Antennas", "Antennes", [
        ("left", "Your antenna, garden and station; m / ft / inch converts every size.",
                 "Je antenne, tuin en station; m / ft / inch rekent alle maten om."),
        ("scene", "The antenna in 3D: lengths, current or radiation. Drag to turn, scroll to zoom.",
                  "De antenne in 3D: lengtes, stroom of straling. Sleep om te draaien, scroll om te zoomen."),
        ("result", "Result, radiation from the side, first hop and the cutting list.",
                   "Resultaat, straling van opzij, eerste sprong en de zaaglijst."),
        ("viewbtns", "Choose, Design, Graphs, Cables, Map, Connect and Safety.",
                     "Kiezen, Ontwerp, Grafieken, Kabels, Kaart, Aansluiten en Veiligheid."),
    ]),
    ("space", "Space", "Ruimte", [
        ("solar", "Solar and ionosphere values.", "Zon- en ionosfeerwaarden."),
        ("now", "Space weather now: NOAA scales with the forecast, effects at your QTH, latest messages.",
                "Ruimteweer nu: NOAA-schalen met de verwachting, gevolgen op je QTH, laatste meldingen."),
        ("storm", "NOAA storm forecast and 27-day outlook.", "NOAA-stormverwachting en 27-daagse vooruitblik."),
        ("charts", "Charts: Kp, Bz, X-ray, solar and band history, and Model check (forecast vs what was heard).",
                   "Grafieken: Kp, Bz, röntgen, zon- en bandgeschiedenis, en Modelcheck (voorspelling vs wat er gehoord is)."),
        ("meteor", "Meteor scatter: active shower, MS index for 24 hours, live MSK144 paths and the calling frequencies.",
                   "Meteor scatter: actieve zwerm, MS-index voor 24 uur, live MSK144-paden en de aanroepfrequenties."),
        ("iono", "Ionosondes near your QTH.", "Ionosondes bij je QTH."),
        ("sun", "Sunspots: live NASA SDO images and NOAA regions.",
                "Zonnevlekken: live NASA SDO-beelden en NOAA-regio\'s."),
        ("overview", "Propagation overview: what the numbers mean for the bands.",
                     "Propagatie-overzicht: wat de cijfers voor de banden betekenen."),
    ]),
]

_HELP_IMG_W = 820          # weergavebreedte in het helpvenster (px)


def help_img_dir() -> str:
    import os
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "help_img")


EXTRA_LANGS = ("de", "fr")     # vertaald in hud/help_de.py en help_fr.py (TOPICS, CAPTIONS)


def _extra(lang: str):
    """Module met de vertaalde help (vaste imports: PyInstaller neemt ze mee)."""
    try:
        if lang == "de":
            from . import help_de as mod
        elif lang == "fr":
            from . import help_fr as mod
        else:
            return None
        return mod
    except ImportError:
        return None


def _captions(name: str, keys: list, lang: str) -> list[str]:
    if lang == "nl":
        return [nl_t for _k, _en, nl_t in keys]
    mod = _extra(lang)
    caps = (getattr(mod, "CAPTIONS", {}) or {}).get(name) if mod else None
    if caps and len(caps) == len(keys):
        return list(caps)
    return [en_t for _k, en_t, _nl in keys]


def figure_html(name: str, keys: list, lang: str) -> str:
    """Afbeelding met genummerde uitleg (leeg als de afbeelding ontbreekt).
    Zonder eigen afbeelding in deze taal: de Engelse."""
    import os
    rel = f"{lang}/{name}.jpg"
    if not os.path.exists(os.path.join(help_img_dir(), rel)):
        rel = f"en/{name}.jpg"
        if not os.path.exists(os.path.join(help_img_dir(), rel)):
            return ""
    rows = []
    for i, cap in enumerate(_captions(name, keys, lang), 1):
        rows.append("<tr><td valign='top' style='padding:3px 10px 3px 0'>"
                    "<span style='background:#ff9a1f; color:#1a0f00; font-weight:700;'>"
                    f"&nbsp;{i}&nbsp;</span></td><td style='padding:3px 0'>{cap}</td></tr>")
    return (f"<p><img src='{rel}' width='{_HELP_IMG_W}'></p>"
            f"<table cellspacing='0' cellpadding='0'>{''.join(rows)}</table>")


def _with_figures(base: list, lang: str) -> list:
    """Afbeeldingen (met genummerde uitleg) direct onder de kop van hun onderwerp.
    base: [(sleutel = Engelse titel, categorie, titel, html)]."""
    out = []
    for key, cat, title, html in base:
        figs = "".join(figure_html(name, keys, lang) for name, fen, _fnl, keys in FIGURES if fen == key)
        if figs:
            end = html.find("</h3>")
            html = html[:end + 5] + figs + html[end + 5:] if end >= 0 else figs + html
        out.append((cat, title, html))
    return out


def _base(lang: str) -> list[tuple[str, str, str, str]]:
    """[(sleutel, categorie, titel, html)] zonder afbeeldingen, voor en/nl.
    De sleutel is de Engelse titel (zelfde volgorde in beide talen)."""
    from modules import help_dialog as H
    nl = lang == "nl"
    v6 = _V6_NL if nl else _V6_EN
    v5 = H._HELP if nl else H._HELP_EN
    rep = _REPLACE_NL if nl else _REPLACE_EN
    fixes = _FIX_NL if nl else _FIX_EN
    out = [(cat, title, html) for cat, title, html in v6]
    for cat, title, html in v5:
        if title in _DROP:
            continue
        for a, b in rep:
            html = html.replace(a, b)
        new_title, pairs = fixes.get(title, (None, []))
        for a, b in pairs:
            html = html.replace(a, b)
        out.append((cat.replace("&amp;", "&"), new_title or title, html))
    if nl:
        keys = [k for k, *_r in _base("en")]
    else:
        keys = [t for _c, t, _h in out]
    return [(k, c, t, h) for k, (c, t, h) in zip(keys, out)]


def topics(lang: str) -> list[tuple[str, str, str]]:
    """[(categorie, titel, html)]: eerst HAMIOS 6, dan de geldige v5-onderwerpen.
    Duits en Frans uit hud/help_de.py / help_fr.py; ontbreekt die, dan Engels."""
    if lang in EXTRA_LANGS:
        mod = _extra(lang)
        base = list(getattr(mod, "TOPICS", []) or []) if mod else []
        if not base:
            lang_imgs = lang
            return _with_figures(_base("en"), lang_imgs)
        return _with_figures(base, lang)
    return _with_figures(_base("nl" if lang == "nl" else "en"), "nl" if lang == "nl" else "en")
