"""
HAMIOS — open-sourcecomponenten en hun licenties (Instellingen › Over, en de website).

Elk onderdeel houdt zijn eigen licentie. Bij een nieuw pakket in requirements-build.txt
of nieuw overgenomen code: hier toevoegen (de test controleert dat elk pakket erin staat).
"""

# (naam, licentie, link naar de licentie, waarvoor)
COMPONENTS = [
    ("Python", "PSF License", "https://docs.python.org/3/license.html", "runtime"),
    ("Qt 6 / PySide6", "LGPL v3", "https://doc.qt.io/qtforpython-6/licenses.html", "interface"),
    ("NumPy", "BSD 3-Clause", "https://numpy.org/doc/stable/license.html", "maps, decoders"),
    ("pySerial", "BSD 3-Clause", "https://github.com/pyserial/pyserial/blob/master/LICENSE.txt", "CAT, rotor"),
    ("websocket-client", "Apache 2.0",
     "https://github.com/websocket-client/websocket-client/blob/master/LICENSE", "lightning"),
    ("timezonefinder", "MIT", "https://github.com/jannikmi/timezonefinder/blob/master/LICENSE", "QTH clock"),
    ("certifi", "MPL 2.0", "https://github.com/certifi/python-certifi/blob/master/LICENSE", "HTTPS"),
    ("tzdata", "Apache 2.0", "https://github.com/python/tzdata/blob/master/LICENSE", "time zones"),
    ("Hamlib", "LGPL 2.1 / GPL 2", "https://github.com/Hamlib/Hamlib/blob/master/LICENSE", "CAT (rigctld)"),
    ("ft8_lib (Kārlis Goba)", "MIT", "https://github.com/kgoba/ft8_lib/blob/master/LICENSE", "FT8/FT4 decoder"),
    ("WSJT-X (K1JT et al.)", "GPL 3", "https://sourceforge.net/projects/wsjt/", "FT8, FT4, JT65, JT9, WSPR protocols"),
    ("JS8Call (KN4CRD)", "GPL 3", "https://github.com/js8call/js8call", "JS8 protocol, LDPC tables"),
    ("PyInstaller", "GPL 2 + bootloader exception",
     "https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt", "Windows/macOS/Linux builds"),
]

# pakketnaam in requirements-build.txt → naam hierboven
PACKAGES = {"pyside6": "Qt 6 / PySide6", "numpy": "NumPy", "pyserial": "pySerial",
            "websocket-client": "websocket-client", "timezonefinder": "timezonefinder",
            "certifi": "certifi", "tzdata": "tzdata", "pyinstaller": "PyInstaller"}


def html(link_color: str = "") -> str:
    """Eén alinea: 'Naam (licentie) · Naam (licentie) · …' met links."""
    style = f' style="color:{link_color}; text-decoration:none"' if link_color else ""
    return " · ".join(f'<a href="{url}"{style}>{name}</a> ({lic})' for name, lic, url, _ in COMPONENTS)
