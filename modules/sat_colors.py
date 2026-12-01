"""
HAMIOS — vaste kleur per satelliet (icoon, naam, baan en footprint).

Een satelliet krijgt bij het volgen de eerste kleur die het minst gebruikt
wordt, en houdt die (cfg.sat_colors: naam → "#rrggbb"). Zelf kiezen kan in
Satellieten beheren. Groen zit er bewust niet bij: een groene footprint
betekent "jouw QTH ligt erin" (de satelliet is nu bereikbaar).
"""

from __future__ import annotations

# (naam-sleutel voor de tooltip, kleur) — goed te onderscheiden op de donkere kaart
PALETTE: list[tuple[str, str]] = [
    ("gold",   "#ffc800"),
    ("cyan",   "#64dcff"),
    ("orange", "#ff8c00"),
    ("purple", "#dc64ff"),
    ("red",    "#ff6464"),
    ("pink",   "#ff78c8"),
    ("blue",   "#5a8cff"),
    ("white",  "#e6e6e6"),
]
HEXES = [h for _, h in PALETTE]


def _valid(h) -> bool:
    return isinstance(h, str) and h.lower() in HEXES


def assign(names, colors: dict | None) -> dict:
    """Kleuren voor `names` aanvullen; bestaande keuzes blijven staan.

    Nieuwe satellieten (alfabetisch, dus voorspelbaar) krijgen de kleur die bij
    de gevolgde satellieten het minst voorkomt; bij gelijkspel de eerste in PALETTE.
    Geeft een nieuwe dict terug (ook kleuren van niet-gevolgde satellieten blijven,
    zodat een satelliet bij opnieuw volgen zijn oude kleur terugkrijgt)."""
    out = {k: v.lower() for k, v in (colors or {}).items() if _valid(v)}
    names = sorted(set(names))
    used = {h: 0 for h in HEXES}
    for n in names:
        if n in out:
            used[out[n]] += 1
    for n in names:
        if n not in out:
            h = min(HEXES, key=lambda x: (used[x], HEXES.index(x)))
            out[n] = h
            used[h] += 1
    return out
