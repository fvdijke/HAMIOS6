"""
HAMIOS 6 — alle instellingen in één lijst.

Het HUD-instellingenscherm tekent zichzelf uit deze lijst: tabbladen →
secties → velden. Elk veld zegt welk config-veld het bewaart, welk soort
invoer het is, en welk label (bij voorkeur een bestaande v5-tekstsleutel,
dus meteen EN/NL). Daardoor:
  • kan het zoekveld over alle instellingen zoeken;
  • controleert een test dat elk veld uit het v5-venster hier staat
    (tests/test_settings_schema.py).

Soorten invoer (kind):
  text, upper     tekstveld (upper = hoofdletters, bv. callsign)
  int, float      getal met min/max/stap (+ eenheid, decimalen)
  choice          keuzelijst: options = [(waarde, label), …]
  check           aan/uit
  locator         Maidenhead-locator (vult lat/lon)
  port            seriële poort/adres (bewerkbaar, met zoekknop)
  lang            taal (EN/NL)
Een label dat begint met "6:" is een HAMIOS 6-tekst (hud/strings.py), anders
een v5-sleutel (modules/i18n.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .osinfo import serial_example


# Kleuren voor de graticule (waarde = #rrggbb, label = HAMIOS 6-tekst)
GRAT_COLORS = [("#5078AA", "6:col.blue"), ("#FFFFFF", "6:col.white"), ("#D0D5DB", "6:col.lightgrey"),
               ("#9AA7B4", "6:col.grey"), ("#5F6B78", "6:col.darkgrey"), ("#000000", "6:col.black"),
               ("#4DD0E1", "6:col.cyan"), ("#66BB6A", "6:col.green"), ("#FFD54F", "6:col.yellow"),
               ("#FF9A1F", "6:col.orange"), ("#EF5350", "6:col.red")]


@dataclass
class Field:
    attr: str
    kind: str
    label: str
    options: list = field(default_factory=list)
    lo: float = 0
    hi: float = 100
    step: float = 1
    decimals: int = 0
    suffix: str = ""
    tip: str = ""
    placeholder: str = ""
    also_set: tuple = ()          # extra config-velden met dezelfde waarde
    enabled_if: str = ""          # config-veld dat aan moet staan (bool)
    enabled_if_text: str = ""     # ...of: tekst die in dat veld moet voorkomen
    hex: bool = False


@dataclass
class Section:
    title: str
    fields: list = field(default_factory=list)
    extra: str = ""               # naam van een eigen onderdeel (knoppen, lijst …)
    wide: bool = False
    note: str = ""


@dataclass
class Tab:
    key: str
    title: str
    icon: str
    sections: list = field(default_factory=list)


# ── keuzelijsten (zoals in v5) ────────────────────────────────────────────────
MODES = ["SSB", "CW", "FT8", "FT4", "WSPR", "AM", "FM", "PSK31", "RTTY"]
POWERS = ["5W", "10W", "25W", "50W", "100W", "200W", "400W", "1kW", "1.5kW"]
BAUDS = [300, 600, 1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200]


def _same(values):
    return [(v, str(v)) for v in values]


def _antennas() -> list:
    from modules.settings_dialog import _ANTENNAS
    return _same(_ANTENNAS)


def _radio_types() -> list:
    from modules.cat_interface import CatInterface
    return _same(CatInterface.RADIO_TYPES)


def _themes() -> list:
    from modules import theme_engine as te
    return [(k, f"theme.{k}") for k in te.PRESET_ORDER]


def build() -> list[Tab]:
    """De volledige indeling (opgebouwd bij gebruik: sommige lijsten komen uit v5)."""
    F = Field
    return [
        Tab("station", "set.tab.station.lbl", "map", [
            Section("sec.qth", [
                F("callsign", "upper", "set.station.call_lbl", placeholder="AB1CD"),
                F("qth_locator", "locator", "set.station.loc_lbl", placeholder="JO22NC"),
                F("qth_lat", "float", "6:set6.lat", lo=-90, hi=90, step=0.01, decimals=4, suffix=" °N"),
                F("qth_lon", "float", "6:set6.lon", lo=-180, hi=180, step=0.01, decimals=4, suffix=" °E"),
            ]),
            Section("6:set6.time", [
                F("time_utc", "check", "6:set6.time_utc", tip="6:set6.time_utc_tip"),
                F("time_dst", "check", "6:set6.time_dst", tip="6:set6.time_dst_tip"),
            ]),
            Section("sec.setup", [
                F("mode", "choice", "set.station.mode", options=_same(MODES)),
                F("power", "choice", "set.station.power", options=_same(POWERS)),
                F("antenna", "choice", "set.station.antenna", options=_antennas()),
                F("band_day_auto", "check", "day_auto_cb", tip="tip.day_auto"),
            ]),
        ]),
        Tab("map", "set.tab.map.lbl", "map", [
            Section("6:layers.style", [
                F("map_follow_theme", "check", "6:set6.follow"),
            ], extra="map_styles", wide=True),
            Section("6:dxl.title", [
                F("dx_lines", "choice", "6:dxl.show", options=[("all", "6:dxl.all"), ("recent", "6:dxl.recent"),
                                                               ("none", "6:dxl.none")]),
                F("dx_line_age", "int", "6:dxl.age", lo=1, hi=120, suffix=" min"),
                F("dx_line_width", "float", "6:dxl.width", lo=0.5, hi=4.0, step=0.1, decimals=1, suffix=" px"),
                F("dx_line_opacity", "int", "6:dxl.opacity", lo=10, hi=100, suffix=" %"),
                F("dx_line_anim", "check", "6:dxl.anim", tip="6:dxl.anim_tip"),
            ]),
            Section("6:set6.hover", [
                F("map_hover_info", "check", "6:set6.hover_info", tip="6:set6.hover_tip"),
                F("map_detail", "check", "6:set6.detail", tip="6:set6.detail_tip"),
            ]),
            Section("6:set6.glass", [
                F("panel_transparency", "slider", "6:set6.glass_lbl", lo=0, hi=90, suffix=" %",
                  tip="6:set6.glass_tip"),
            ]),
            Section("sec.grat", [
                F("show_grat", "check", "6:set6.grat_show"),
                F("grat_step", "choice", "6:set6.grat_main", enabled_if="show_grat",
                  options=[(10, "10°"), (15, "15°"), (20, "20°"), (30, "30°"), (45, "45°")]),
                F("grat_sub", "choice", "6:set6.grat_sub", enabled_if="show_grat", tip="6:set6.grat_sub_tip",
                  options=[(0, "6:set6.grat_sub_off"), (1, "1°"), (2, "2°"), (5, "5°"), (10, "10°"), (15, "15°")]),
                F("grat_color", "choice", "6:set6.grat_color", enabled_if="show_grat", options=GRAT_COLORS),
                F("grat_width", "float", "6:set6.grat_width", enabled_if="show_grat",
                  lo=0.5, hi=5.0, step=0.1, decimals=1, suffix=" px"),
                F("grat_sub_width", "float", "6:set6.grat_sub_width", enabled_if="show_grat",
                  lo=0.3, hi=4.0, step=0.1, decimals=1, suffix=" px"),
                F("grat_opacity", "slider", "6:set6.grat_opacity", enabled_if="show_grat", lo=10, hi=100, suffix=" %"),
                F("sun_icon_px", "int", "set.map.sun_size", lo=12, hi=48, suffix=" px"),
                F("moon_icon_px", "int", "set.map.moon_size", lo=10, hi=48, suffix=" px"),
                F("sat_path_width", "float", "set.map.path_width", lo=0.3, hi=6.0, step=0.1, decimals=1,
                  suffix=" px"),
            ]),
            Section("sec.overlay_fonts2", [
                F("overlay_font_size", "int", "set.map.font_grat", lo=6, hi=72, suffix=" pt"),
                F("maidenhead_font_size", "int", "set.map.font_maid", lo=6, hi=72, suffix=" pt"),
                F("sat_font_size", "int", "set.map.font_sat", lo=6, hi=72, suffix=" pt"),
                F("callsign_overlay_font_size", "int", "set.map.font_callsign", lo=5, hi=72, suffix=" pt"),
                F("wspr_font_size", "int", "set.wspr_font", lo=7, hi=72, suffix=" pt"),
                F("dx_map_font_size", "int", "set.map.font_dx_map", lo=6, hi=72, suffix=" pt"),
                F("dx_font_size", "int", "set.map.font_dx_tbl", lo=6, hi=72, suffix=" pt"),
            ]),
        ]),
        Tab("lightning", "set.tab.lightn.lbl", "bolt", [
            Section("sec.lightn_blitz", [
                F("show_lightning", "check", "set.lightn.enable", tip="tip.lightn.en"),
                F("lightning_fade", "int", "set.lightn.fade", lo=30, hi=3600, step=30, suffix=" s"),
            ], extra="lightning_status"),
            # Twee kolommen, rij voor rij: Blitzortung | Waarschuwing, Animatie | Alarm
            Section("6:set6.lightn.warn_zone", [
                F("lightning_warn_radius", "int", "6:set6.lightn.warn_radius", lo=0, hi=5000, step=50,
                  suffix=" km"),
                F("lightning_beep", "check", "6:set6.lightn.warn_sound"),
                F("lightning_beep_pitch", "int", "set.lightn.pitch", lo=1000, hi=8000, step=100, suffix=" Hz",
                  enabled_if="lightning_beep"),
                F("lightning_beep_duration", "int", "set.lightn.duration", lo=20, hi=1000, step=10, suffix=" ms",
                  enabled_if="lightning_beep"),
            ], extra="preview_warn", note="6:set6.lightn.zone_note"),
            Section("set.lightn.anim", [
                F("lightning_anim_scale", "float", "set.lightn.ring_size", lo=0.5, hi=8.0, step=0.5,
                  decimals=1, suffix=" ×", tip="tip.lightn.scale"),
                F("lightning_font_size", "int", "set.map.font_lightning", lo=5, hi=72, suffix=" pt"),
                F("lightning_rate", "int", "set.lightn.interval", lo=100, hi=5000, step=100, suffix=" ms",
                  tip="tip.lightn.rate"),
            ]),
            Section("6:set6.lightn.alert_zone", [
                F("lightning_radius", "int", "6:set6.lightn.alert_radius", lo=0, hi=5000, step=50, suffix=" km",
                  tip="tip.lightn.radius", also_set=("lightning_beep_r",)),
                F("lightning_alert_sound_enabled", "check", "6:set6.lightn.alert_sound"),
                F("lightning_alert_pitch", "int", "set.lightn.pitch", lo=1000, hi=8000, step=100, suffix=" Hz",
                  enabled_if="lightning_alert_sound_enabled"),
                F("lightning_alert_duration", "int", "set.lightn.duration", lo=20, hi=1000, step=10, suffix=" ms",
                  enabled_if="lightning_alert_sound_enabled"),
            ], extra="preview_alert", note="6:set6.lightn.zone_note"),
        ]),
        Tab("alerts", "set.tab.alerts.lbl", "bell", [
            Section("sec.k_storm", [
                F("k_alert_en", "check", "k_en_cb"),
                F("k_alert", "int", "k_thr_lbl", lo=0, hi=9, enabled_if="k_alert_en"),
            ], note="k_note"),
            Section("sec.xray", [
                F("xflare_alert_en", "check", "xflare_en_cb"),
            ]),
            Section("sec.bandcond", [
                F("band_alert_en", "check", "band_en_cb"),
                F("band_alert", "int", "band_thr_lbl", lo=0, hi=100, suffix=" %", enabled_if="band_alert_en"),
            ]),
            Section("set.alerts.sat", [
                F("sat_zone_ping", "check", "set.alerts.sat_ping_en", tip="tip.sat.ping"),
                F("sat_pass_alert", "check", "set.alerts.sat_pass_en", tip="tip.sat.pass"),
                F("sat_pass_min_el", "int", "set.alerts.sat_pass_min", lo=0, hi=80, suffix="°",
                  enabled_if="sat_pass_alert"),
            ]),
            Section("6:set6.watchlist", [
                F("watch_open_only", "check", "6:set6.watch_open"),
                F("watch_notify", "check", "6:set6.watch_notify"),
            ]),
            Section("set.alerts.fifo", [
                F("alert_max", "int", "set.alerts.fifo_max", lo=5, hi=500, tip="tip.alert.max"),
            ]),
        ]),
        Tab("cat", "set.tab.cat.lbl", "console", [
            Section("sec.cat", [
                F("cat_enabled", "check", "cat.enable_cb", tip="tip.cat.en"),
            ], extra="cat_actions"),
            Section("sec.connection", [
                F("cat_port", "port", "cat.port_lbl", placeholder=f"{serial_example(3)}  /  127.0.0.1:4532"),
                F("cat_baud", "choice", "cat.baud_lbl", options=_same(BAUDS)),
                F("cat_databits", "choice", "cat.bits_lbl", options=_same([7, 8])),
                F("cat_parity", "choice", "cat.parity_lbl",
                  options=[("Geen", "cat.parity.none"), ("Even", "cat.parity.even"), ("Odd", "cat.parity.odd")]),
                F("cat_stopbits", "choice", "cat.stop_lbl", options=_same(["1", "2"])),
                F("cat_rtscts", "check", "cat.rtscts"),
                F("cat_dtr", "check", "cat.dtr"),
                F("cat_rts", "check", "cat.rts"),
            ]),
            Section("sec.radio_type", [
                F("cat_radio_type", "choice", "cat.type_lbl", options=_radio_types()),
                F("cat_civ_addr", "int", "cat.civ_lbl", lo=0, hi=255, hex=True, tip="tip.civ",
                  enabled_if="cat_radio_type", enabled_if_text="Icom"),
                F("cat_data_mode", "choice", "cat.data_mode_lbl",
                  options=[("USB", "USB"), ("PKT-U", "PKT-U (DATA-U)")], tip="tip.cat_data_mode"),
            ], extra="cat_presets"),
            Section("6:ant.title", [], extra="cat_antennas", note="6:ant.note"),
            Section("6:catsave.title", [], extra="cat_saved", note="6:catsave.note"),
            Section("sec.rotor", [
                F("rotor_type", "choice", "rotor.type_lbl",
                  options=[("", "rotor.none"), ("gs232", "Yaesu GS-232 (COM)"),
                           ("rotctld", "Hamlib rotctld (TCP)")]),
                F("rotor_addr", "text", "rotor.addr_lbl", placeholder=f"{serial_example(5)}  /  127.0.0.1:4533",
                  tip="tip.rotor_addr"),
                F("rotor_baud", "choice", "rotor.baud_lbl", options=_same([1200, 4800, 9600, 19200, 38400])),
            ]),
        ]),
        Tab("resources", "set.tab.resources.lbl", "space", [
            Section("6:src.title", [], extra="sources", wide=True),
        ]),
        Tab("layout", "set.tab.layout.lbl", "layers", [
            Section("sec.theme", [
                F("theme", "choice", "sec.theme", options=_themes()),
            ], extra="theme_actions"),
            Section("6:set6.start", [
                F("start_view", "choice", "6:set6.start_view",
                  options=[(k, f"6:view.{k}") for k in ("map", "bands", "console", "sats", "listen", "space")]),
                F("show_splash", "check", "about.splash"),
            ]),
            Section("sec.profiles", [], extra="profiles", wide=True),
        ]),
        Tab("about", "set.tab.about.lbl", "help", [
            Section("sec.version", [], extra="version"),
            Section("6:fb.title", [], extra="feedback"),
            Section("set.lang_section", [
                F("language", "lang", "set.lang_section"),
            ], note="about.lang_note"),
            Section("sec.deps", [], extra="deps"),
            Section("sec.files", [], extra="files"),
            Section("6:lic.title", [], extra="licenses", wide=True),
            Section("6:disc.title", [], extra="disclaimer", wide=True),
        ]),
    ]


def all_fields(tabs: list[Tab] | None = None) -> list[Field]:
    out = []
    for tab in tabs or build():
        for sec in tab.sections:
            out.extend(sec.fields)
    return out


def covered_attrs(tabs: list[Tab] | None = None) -> set[str]:
    attrs = set()
    for f in all_fields(tabs):
        attrs.add(f.attr)
        attrs.update(f.also_set)
    return attrs


# v5-velden die in HAMIOS 6 op een andere plek staan of niet meer nodig zijn
HANDLED_ELSEWHERE = {
    "show_night", "show_grayline", "show_aurora", "show_sun", "show_moon",
    "show_dx_spots", "show_locator",          # → Map view, lagen-menu
    "custom_theme",                           # → thema-designer (knop bij Thema)
    "snap_grid",                              # v5-tegels; bestaan niet in HAMIOS 6
}
