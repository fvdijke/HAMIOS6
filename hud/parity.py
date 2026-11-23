"""
HAMIOS 6 — waar elk v5-paneel en elke v5-kopbalkknop in HAMIOS 6 zit.

Een test (tests/test_parity.py) leest uit modules/mainwindow.py welke panelen
v5 bouwt en welke knoppen de kopbalk heeft, en controleert dat elk ervan hier
een plek heeft. Zo valt een vergeten v5-functie meteen op.
"""

V5_PANELS = {
    "worldmap":   "Map — the map itself",
    "prop_adv":   "Map — briefing (verdict, events, recommendations, coming hours, trends)",
    "lightning":  "Map — lightning/QRN card + map layer; alerts via the bell",
    "dx_spots":   "Map — side panel, Spots",
    "wspr_feed":  "Map — side panel, WSPR",
    "my_signal":  "Map — side panel, My signal",
    "watchlist":  "Map — side panel, Watchlist",
    "path_fc":    "Map — side panel, Path",
    "band_rel":   "Bands — Now (band list)",
    "band_sched": "Bands — 24 hours",
    "prop_tips":  "Dock — Overview (pop-up, every view)",
    "azimuthal":  "Console — Beam view",
    "sat_passes": "Sats — passes",
    "doppler":    "Sats — Doppler",
    "solar":      "Space — solar/ionosphere",
    "storm_fc":   "Space — storm forecast",
    "kp_48h":     "Space — charts, Kp",
    "bz_24h":     "Space — charts, Bz",
    "xray_24h":   "Space — charts, X-ray",
    "solar_hist": "Space — charts, solar history",
    "band_hist":  "Space — charts, band history",
    "ionosondes": "Space — ionosondes",
    "verify":     "Space — model vs reality",
    "alerts":     "Top bar — bell",
}

V5_HEADER = {
    "btn_sat":         "Sats — Manage satellites",
    "btn_spy":         "Listen — Numbers stations",
    "btn_eibi":        "Listen — Broadcast (EiBi)",
    "btn_ft8":         "Listen — Digital modes",
    "btn_overlay":     "Map — Layers (dock)",
    "btn_panels":      "Dock — the six views",
    "btn_tools":       "Gear menu — HAM Antenna Designer",
    "btn_help":        "Gear menu — Help (F1)",
    "btn_settings":    "Gear menu — Settings",
    "btn_exit":        "Top bar — red exit button",
    "btn_fs":          "Gear menu — Full screen",
    "btn_min":         "Window minimise button",
    "spin_refresh":    "Settings — Resources — Data refresh",
}
