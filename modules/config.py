"""HAMIOS v5 — Configuratie (hamios_config.json)"""

import json
import os
from dataclasses import dataclass, field, asdict

from ._appdir import APP_DIR as _HERE
_CONFIG_FILE = os.path.join(_HERE, "config", "hamios_config.json")


@dataclass
class AppConfig:
    # ── Station ──────────────────────────────────────────────────────────────
    callsign:       str   = ""
    qth_lat:        float = 52.0
    qth_lon:        float = 5.0
    time_utc:       bool  = False    # 6.0.14: alle tijden in UTC i.p.v. QTH-tijd
    time_dst:       bool  = True     # 6.0.14: QTH-tijd met zomertijd (uit = altijd standaardtijd)
    qth_locator:    str   = "JO22"
    mode:           str   = "SSB"
    power:          str   = "100W"
    antenna:        str   = "Dipole ~2dBi"   # reëlere standaard

    # ── Kaart overlays ────────────────────────────────────────────────────────
    show_night:     bool  = False   # nieuwe installatie: geen overlays actief
    show_grayline:  bool  = False
    show_aurora:    bool  = False
    show_sun:       bool  = False
    show_moon:      bool  = False
    show_lightning: bool  = False   # bliksemverbinding (Blitzortung) — nieuwe installatie: uit
    show_dx_spots:  bool  = False
    show_locator:          bool  = False
    show_psk:              bool  = False    # PSKReporter digitale propagatiepaden
    show_msk:              bool  = True     # HAMIOS 6.2: live meteor scatter (MSK144 via PSKReporter)
    show_fireballs:        bool  = True     # HAMIOS 6.2: vuurbollen (NASA CNEOS)
    show_callsign_overlay:        bool  = False    # DXCC callsign prefix + country overlay
    show_drap:             bool  = False    # NOAA D-RAP HF-absorptie als kaartlaag
    show_clouds:           bool  = False    # HAMIOS 6: bewolking (NOAA GMGSI-satellietmozaïek)
    show_precip:           bool  = False    # HAMIOS 6: neerslag (RainViewer-radar)
    show_borders:          bool  = True     # HAMIOS 6: landsgrenzen als vectoren (Natural Earth)
    show_coast:            bool  = True     # HAMIOS 6: kustlijnen en eilanden als vectoren (Natural Earth)
    show_path:             bool  = True     # HAMIOS 6: grootcirkelpad QTH → gekozen punt op de kaart
    show_propmap:          bool  = False    # propagatiekaart vanaf de QTH
    propmap_band:          str   = "20m"    # band van de propagatiekaart
    callsign_overlay_font_size:   int   = 9        # lettergrootte DXCC overlay (pt)
    wspr_font_size:     int   = 9        # WSPR Live panel font size (pt)
    map_overlay:    bool  = True    # header-knop staat

    # ── Bliksem ───────────────────────────────────────────────────────────────
    lightning_fade:           int   = 600   # seconden
    lightning_radius:         int   = 500   # km — drempel voor header-melding (0 = uit)
    lightning_rate:           int   = 500   # ms — animatie-update interval
    lightning_beep:           bool  = False # piepje bij elke inslag
    lightning_beep_r:         int   = 0     # alert zone radius km (0 = uit)
    lightning_warn_radius:    int   = 0     # warning zone radius km (outer, 0 = uit)
    lightning_beep_pitch:     int   = 2800  # warning zone sound pitch in Hz
    lightning_beep_duration:  int   = 5     # warning zone sound duration in ms
    lightning_alert_sound_enabled: bool = True  # enable/disable alert zone sound
    lightning_alert_pitch:    int   = 5000  # alert zone sound pitch in Hz
    lightning_alert_duration: int   = 10    # alert zone sound duration in ms
    lightning_anim_scale:     float = 2.0   # schaal animatie (2.0 = standaard voor 4096px kaart)
    lightning_font_size:      int   = 9     # lettergrootte labels op kaart (pt)
    lightning_overlay_visible: bool = False  # overlay zichtbaarheid (onafhankelijk van show_lightning)
    panel_transparency: int = -1             # HAMIOS 6: doorzichtigheid panelen in % (-1 = per kaartstijl)
    show_lightning_alert_zone: bool = False  # HAMIOS 6: alarmzone (rode cirkel) op de kaart
    show_lightning_warn_zone:  bool = True   # HAMIOS 6: waarschuwingszone (oranje cirkel) op de kaart
    lightning_zones_free:      bool = True   # HAMIOS 6.3.2: zones staan los van show_lightning (zie migrate_lightning_zones)

    # ── Refresh-interval ─────────────────────────────────────────────────────
    refresh_interval:  int   = 5      # minuten (0 = uit)

    # ── Snap-raster / weergave ────────────────────────────────────────────────
    snap_grid:         int   = 10     # alleen nog voor vrije panelen (niet in tegelmodus)
    layout_locked:     bool  = False  # tegelindeling vergrendeld (geen slepen/scheidingslijnen)
    overlay_font_size: int   = 9      # graticule lettergrootte (pt)
    sat_font_size:     int   = 9      # satelliet-labels op kaart
    dx_map_font_size:  int   = 9      # DX spots callsigns op kaart
    dx_font_size:      int   = 9      # DX spots tabel
    language:               str   = "en"  # "en", "nl", "de" of "fr"
    grat_step:              int   = 30   # graticule: hoofdlijnen om de … graden (met labels)
    grat_sub:               int   = 0    # HAMIOS 6: sublijnen om de … graden (0 = uit)
    show_grat:              bool  = True # HAMIOS 6: graticule aan/uit
    grat_color:             str   = "#5078AA"  # HAMIOS 6: lijnkleur graticule
    grat_width:             float = 1.0  # HAMIOS 6: dikte hoofdlijnen (px)
    grat_sub_width:         float = 0.6  # HAMIOS 6: dikte sublijnen (px)
    grat_opacity:           int   = 70   # HAMIOS 6: dekking (%), sublijnen ongeveer de helft
    maidenhead_font_size:   int   = 9    # Maidenhead locatorraster label-lettergrootte
    sun_icon_size:          int   = 24   # (oud, kaartschaal — niet meer gebruikt)
    moon_icon_size:         int   = 20   # (oud, kaartschaal — niet meer gebruikt)
    sun_icon_px:            int   = 24   # zon-icoon op het scherm, incl. stralen (px)
    moon_icon_px:           int   = 20   # maan-icoon op het scherm (px)
    show_splash:       bool  = True
    theme:             str   = "night"   # night / day / contrast / custom (actief na herstart)
    custom_theme:      dict  = field(default_factory=dict)   # palet uit de thema-designer

    # ── HAMIOS 6 ──────────────────────────────────────────────────────────────
    map_style:          str   = "classic"   # classic/dark/contrast/satellite/night/relief/vector
    hud_view:           str   = "map"       # laatst gekozen scherm
    news_seen:          list  = field(default_factory=list)   # al getoonde nieuwsberichten (id's)
    start_view:         str   = "map"       # scherm bij het opstarten (Instellingen → Layout)
    map_hover_info:     bool  = True        # kaart: info onder de muis (prefixen, locator, tooltips)
    map_detail:         bool  = True        # kaart: scherpere tegels bij inzoomen (eenmalige download)
    source_intervals:   dict  = field(default_factory=dict)   # HAMIOS 6: verversingstijden per bron (hud/sources.py)
    dx_line_width:      float = 1.2        # HAMIOS 6: DX-lijnen, breedte in schermpixels
    dx_line_opacity:    int   = 60         # %
    dx_line_anim:       bool  = False      # bewegende streepjes (kost processortijd)
    dx_lines:           str   = "all"      # "all" | "recent" | "none"
    dx_line_age:        int   = 15         # min (bij "recent")
    layer_profiles:     dict  = field(default_factory=dict)   # lagen per scherm (map / sats)
    console_propmap:    bool  = False       # Console: propagatiekaart op de beam-kaart
    console_drap:       bool  = False       # Console: HF-absorptie (D-RAP) op de beam-kaart
    layer_profile_active: str = "map"
    map_panels:         dict  = field(default_factory=dict)   # Kaart: welke panelen zichtbaar
    sats_panels:        dict  = field(default_factory=dict)   # Sats: welke panelen zichtbaar
    panel_pos:          dict  = field(default_factory=dict)   # versleepte panelen: {"map.brief": [x, y]}
    sat_sources:        dict  = field(default_factory=dict)   # satellietbronnen aan/uit {"celestrak": False}; leeg = alles aan
    launch_follow:      list  = field(default_factory=list)   # gevolgde lanceringen (LL2-id's)
    launch_map:         bool  = True                          # lanceringen (en geschatte baan) op de kaart
    launch_follow_prov: list  = field(default_factory=lambda: ["SpaceX", "National Aeronautics and Space Administration"])   # gevolgde aanbieders
    sstv_alerts:        bool  = True                          # meldingen bij SSTV vanuit de ruimte (Sats)
    hud_side_tab:       str   = "spots"     # tab in het zijpaneel van de Map view
    last_session:       str   = ""          # "22 Nov 15:30" — voor de begroeting
    listen_favorites:   list  = field(default_factory=list)  # [{"khz", "name", "mode"}] — Listen view
    antenna_designer:   dict  = field(default_factory=dict)   # Antenna Designer: chosen antenna, station and saved antennas (hud/antenna_model.py)
    listen_on_air:      bool  = True        # Listen/EiBi: alleen wat nu uitzendt
    listen_col_widths:  dict  = field(default_factory=dict)   # Listen: kolombreedtes per lijst
    listen_source:      dict  = field(default_factory=dict)   # per frequency (Hz/100) that listens through the SDR: 'sdr' (else CAT)
    listen_notes:       str   = ""          # Listen: algemeen notitieblok (geen regel gekozen)
    listen_notes_by:    dict  = field(default_factory=dict)   # Listen: notities per frequentie (kHz → tekst)
    digi_audio_device:  str   = ""          # FT8/FT4-decoder: geluidsingang (QtMultimedia-id; leeg = standaard)
    digi_map_layers:    dict  = field(default_factory=dict)   # decoder map: own layers (hud/digi_map.py)
    digi_map_style:     str   = ""          # decoder map: own map style ("" = as the main map)
    digi_map_keep_min:  int   = 15          # decoder map: minutes a station stays after its last decode (0 = for good)
    digi_map_view:      list  = field(default_factory=list)   # decoder map: [zoom × whole map, centre x, centre y]
    digi_hidden_bands:  list  = field(default_factory=list)   # decoder: bands switched off (list and maps)
    digi_map_font_px:   int   = 12          # decoder map: text size in screen pixels (callsigns, grid, Maidenhead)
    digi_pic_mode:      str   = ""          # decoder: "" = digital modes, else SSTV / WEFAX
    digi_wefax_lpm:     int   = 0           # WEFAX line speed, 0 = auto
    # SDR window (hud/sdr_window.py)
    sdr_device:         str   = "test:0"    # kind:serial of the last receiver
    sdr_freq:           int   = 7_130_000
    sdr_mode:           str   = "LSB"
    sdr_bw:             dict  = field(default_factory=dict)   # mode → bandwidth Hz
    sdr_freq_sort:      str   = "freq"      # SDR › My frequencies: sort column (name/freq/mode/bw), "-" = reversed
    freq_antenna:       dict  = field(default_factory=dict)   # Hz (str) → antenna port picked for that frequency
    sdr_markers:        bool  = True        # SDR: saved frequencies as flags in the waterfall
    sdr_rate:           dict  = field(default_factory=dict)   # kind → sample rate
    sdr_controls:       dict  = field(default_factory=dict)   # kind → {control: value}
    sdr_volume:         int   = 70
    sdr_squelch:        int   = -150        # dBFS, -150 = off
    sdr_nb:             bool  = False
    sdr_stereo:         bool  = True      # WFM: stereo when the pilot is there
    sdr_auto_levels:    bool  = True      # waterfall brightness follows the noise floor
    sdr_step:           int   = 1000
    sdr_contrast:       int   = 50          # dB shown from black to white
    sdr_floor:          int   = -125        # dBFS at black
    sdr_zoom:           int   = 1
    sdr_fft:            int   = 4096
    sdr_speed:          int   = 25          # waterfall lines a second
    sdr_audio_out:      str   = ""          # sound output id, "" = default
    cat_band_antenna:   dict  = field(default_factory=dict)   # band → antenna port (1/2): warning only
    sdr_audio_out2:     str   = ""          # second output (virtual cable to a decoder), "" = off
    digi_wf_filter:     int   = 1           # decoder waterfall noise filter: 0 off, 1 light, 2 strong (display only)
    digi_mode:          str   = "FT8"       # FT8/FT4-decoder: mode
    band_activity_min:  int   = 60          # Bands: venster van de kolom Activiteit (minuten)

    # ── DX spots status ───────────────────────────────────────────────────────
    dx_own_continent:  bool  = False
    dx_heatmap:        bool  = False

    # ── BandRel instellingen (gebruikt dezelfde mode/power als Station-tab) ──
    band_day_auto: bool = True

    # ── Satellieten ───────────────────────────────────────────────────────────
    sat_visible:    bool  = False
    sat_selected:   list  = field(default_factory=list)
    sat_path:       list  = field(default_factory=list)
    sat_fp:         list  = field(default_factory=list)
    sat_colors:     dict  = field(default_factory=dict)  # naam → "#rrggbb" (modules/sat_colors.py)
    sat_back_h:     int   = 1
    sat_fwd_h:      int   = 1
    sat_path_width: float = 1.2
    sat_filter_sel: bool  = False  # "Geselecteerd"-filter actief bij openen
    sat_zone_ping:  bool  = True   # ping-geluid als satelliet QTH-zone binnenkomt
    sat_pass_alert: bool  = True   # melding 5 min vóór een overkomst
    sat_pass_min_el: int  = 10     # alleen overkomsten met max. elevatie ≥ (°)

    # ── Meldingen ─────────────────────────────────────────────────────────────
    k_alert:        int   = 4       # K-index drempel (0–9)
    k_alert_en:     bool  = True
    xflare_alert_en: bool = True
    band_alert:     int   = 40      # band-betrouwbaarheid % drempel
    band_alert_en:  bool  = True
    alert_max:      int   = 50     # max aantal meldingen (FIFO)

    # ── Lay-out & vensterposities (panels + dialogen) ─────────────────────────
    layouts:            dict  = field(default_factory=dict)
    dialog_geometries:  dict  = field(default_factory=dict)

    # ── CAT ───────────────────────────────────────────────────────────────────
    cat_enabled:    bool  = False
    cat_port:       str   = ""
    cat_baud:       int   = 4800
    cat_databits:   int   = 8
    cat_parity:     str   = "Geen"
    cat_stopbits:   str   = "1"
    cat_rtscts:     bool  = False
    cat_dtr:        bool  = False
    cat_rts:        bool  = False
    cat_radio_type: str   = "Yaesu"
    cat_civ_addr:   int   = 0x58   # Icom standaard adres 0x58
    cat_data_mode:  str   = "USB"  # radiomode voor FT8/FT4/WSPR: "USB" of "PKT-U" (DATA-U)
    cat_hamlib_model: int = 0      # Hamlib-modelnummer (rigctld -l), bij radiotype "Hamlib (300+ radios)"
    cat_hamlib_name:  str = ""     # "Yaesu FT-950": voor de weergave
    ft950_cs_menu:  int   = 0      # FT-950 window: menu item behind [C.S] (0 = none yet)
    cat_rigctld_path: str = ""     # leeg = automatisch zoeken (meegeleverd, PATH, WSJT-X)

    # ── Rotor (azimutale kaart) ───────────────────────────────────────────────
    rotor_type:     str   = ""     # "" (geen), "gs232" (serieel) of "rotctld" (netwerk)
    rotor_addr:     str   = ""     # COM-poort of host:poort
    rotor_baud:     int   = 9600

    # ── Watchlist (gezochte stations/landen in het DX-cluster) ────────────────
    watchlist:          list  = field(default_factory=list)   # roepnamen, prefixen, landnamen
    watch_open_only:    bool  = True    # alleen melden als de band op dat pad open is
    watch_notify:       bool  = True    # Windows-melding + geluid


def migrate_lightning_zones(data: dict) -> dict:
    """Instellingen van vóór 6.3.2 (bestand, profiel of v5): de zones waren toen alleen
    zichtbaar met de Blitzortung-feed aan. Houd het kaartbeeld gelijk: stond de feed uit,
    dan gaan ook de zones uit, in elk laagprofiel. Nieuwere instellingen blijven zoals ze zijn."""
    if "show_lightning" not in data or data.get("lightning_zones_free"):
        return data
    data = dict(data, lightning_zones_free=True)
    zones = ("show_lightning_alert_zone", "show_lightning_warn_zone")
    if data["show_lightning"]:
        for z in zones:
            data.setdefault(z, True)                 # dat was de standaard
        return data
    data.update(dict.fromkeys(zones, False))
    profs = data.get("layer_profiles")
    if isinstance(profs, dict):
        data["layer_profiles"] = {k: dict(p, **dict.fromkeys(zones, False)) if isinstance(p, dict) else p
                                  for k, p in profs.items()}
    return data


def _read_file(path: str) -> dict:
    """Instellingen uit een bestand; ValueError als de inhoud beschadigd is."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("geen instellingen")
    return data


def _recover() -> dict:
    """Het configbestand is beschadigd: bewaar het apart en neem de nieuwste leesbare
    dagelijkse kopie uit config/backup (geen kopie: de standaardinstellingen)."""
    from .safe_json import set_aside, write
    if not set_aside(_CONFIG_FILE):
        return {}
    bdir = os.path.join(os.path.dirname(_CONFIG_FILE), "backup")
    try:
        names = sorted((f for f in os.listdir(bdir) if f.startswith("hamios_config-") and f.endswith(".json")),
                       reverse=True)
    except OSError:
        names = []
    for name in names:
        try:
            data = _read_file(os.path.join(bdir, name))
        except (OSError, ValueError):
            continue
        write(_CONFIG_FILE, data)
        print(f"Instellingen hersteld uit {name}")
        return data
    return {}


def load_config() -> AppConfig:
    cfg = AppConfig()
    try:
        os.makedirs(os.path.dirname(_CONFIG_FILE), exist_ok=True)
        if os.path.exists(_CONFIG_FILE):
            try:
                data = _read_file(_CONFIG_FILE)
            except ValueError:
                data = _recover()
            data = migrate_lightning_zones(data)
            for k, v in data.items():
                if hasattr(cfg, k):
                    default = getattr(cfg, k)
                    try:
                        setattr(cfg, k, type(default)(v))
                    except Exception:
                        # HAMIOS 6: één rare waarde mag de rest niet wissen
                        try:
                            setattr(cfg, k, v)
                        except Exception:
                            pass
    except Exception as e:
        print(f"Config lezen mislukt: {e}")
    return cfg


def save_config(cfg: AppConfig):
    try:
        # Merge dialog_geometries en layouts vanuit het bestaande bestand:
        # geometry.py en settings_dialog.py schrijven deze velden direct naar
        # JSON; save_config mag ze niet overschrijven met lege dicts.
        if os.path.exists(_CONFIG_FILE):
            try:
                existing = _read_file(_CONFIG_FILE)
            except ValueError:                       # beschadigd: apart bewaren en gewoon opslaan
                from .safe_json import set_aside
                set_aside(_CONFIG_FILE)
                existing = {}
            if not cfg.dialog_geometries and existing.get("dialog_geometries"):
                cfg.dialog_geometries = existing["dialog_geometries"]
            if not cfg.layouts and existing.get("layouts"):
                cfg.layouts = existing["layouts"]
        os.makedirs(os.path.dirname(_CONFIG_FILE), exist_ok=True)
        _daily_backup()
        # Atomisch: eerst een tijdelijk bestand, dan vervangen (nooit half geschreven)
        tmp = _CONFIG_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(cfg), f, ensure_ascii=False, indent=2)
        os.replace(tmp, _CONFIG_FILE)
    except Exception as e:
        print(f"Config opslaan mislukt: {e}")


def _daily_backup(keep: int = 7):
    """HAMIOS 6: bij de eerste opslag van de dag een kopie in config/backup/
    (de laatste `keep` dagen), zodat een per ongeluk overschreven config terug kan."""
    import shutil
    from datetime import date
    if not os.path.exists(_CONFIG_FILE):
        return
    bdir = os.path.join(os.path.dirname(_CONFIG_FILE), "backup")
    target = os.path.join(bdir, f"hamios_config-{date.today():%Y%m%d}.json")
    if os.path.exists(target):
        return
    try:
        os.makedirs(bdir, exist_ok=True)
        shutil.copy2(_CONFIG_FILE, target)
        olds = sorted(f for f in os.listdir(bdir) if f.startswith("hamios_config-"))
        for f in olds[:-keep]:
            os.remove(os.path.join(bdir, f))
    except OSError:
        pass
