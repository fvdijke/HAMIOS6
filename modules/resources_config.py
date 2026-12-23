"""HAMIOS - Online Resource Configuration

Central definition of all monitored resources with customizable URLs.
Used by splash screen, resource monitor, and settings resource tab.
"""

import datetime


def _last_sunday(year: int, month: int) -> datetime.date:
    d = datetime.date(year, month, 31)               # maart en oktober hebben 31 dagen
    return d - datetime.timedelta(days=(d.weekday() + 1) % 7)


def eibi_season(day: datetime.date) -> str:
    """Omroepseizoen: 'a27' (zomer) loopt van de laatste zondag van maart tot die van oktober,
    'b27' (winter) van oktober 2027 tot maart 2028. De winterlijst houdt dus na nieuwjaar het
    jaartal waarin hij begon."""
    if day < _last_sunday(day.year, 3):
        return f"b{(day.year - 1) % 100:02d}"
    return f"{'a' if day < _last_sunday(day.year, 10) else 'b'}{day.year % 100:02d}"


def get_eibi_url(day: datetime.date | None = None) -> str:
    """URL van de EiBi-lijst van het lopende omroepseizoen."""
    day = day or datetime.datetime.now(datetime.timezone.utc).date()
    return f"http://www.eibispace.de/dx/sked-{eibi_season(day)}.csv"
