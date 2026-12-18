"""
HAMIOS 6 — Hamlib (rigctld) voor de Windows-EXE ophalen.

Haalt de officiële Windows-build van Hamlib (github.com/Hamlib/Hamlib, LGPL 2.1 / GPL 2)
op, controleert de vaste SHA-256, en zet alleen wat HAMIOS nodig heeft in ./hamlib:
rigctld.exe, de dll's en de licentieteksten. HAMIOS6.spec neemt die map dan mee.

Gebruik (in de schone export, vóór PyInstaller):
    python packaging/windows/fetch_hamlib.py            # downloaden
    python packaging/windows/fetch_hamlib.py <zip>      # een al gedownloade zip gebruiken

Nieuwe Hamlib-versie: VERSION en SHA256 hieronder aanpassen (sha256 van de zip).
"""

import hashlib
import io
import os
import sys
import urllib.request
import zipfile

VERSION = "4.7.2"
URL = f"https://github.com/Hamlib/Hamlib/releases/download/{VERSION}/hamlib-w64-{VERSION}.zip"
SHA256 = "8553bc6c5c6032e8debf99c017e98f58fed7e07e7c25d04815dc3e8bbe3304c7"
KEEP = {"bin/rigctld.exe", "bin/libhamlib-4.dll", "bin/libusb-1.0.dll", "bin/libgcc_s_seh-1.dll",
        "bin/libwinpthread-1.dll", "COPYING.txt", "COPYING.LIB.txt", "LICENSE.txt"}


def main() -> int:
    if len(sys.argv) > 1:
        with open(sys.argv[1], "rb") as f:
            data = f.read()
    else:
        print(f"Hamlib {VERSION} ophalen: {URL}")
        with urllib.request.urlopen(URL, timeout=60) as r:
            data = r.read()
    got = hashlib.sha256(data).hexdigest()
    if got != SHA256:
        print(f"FOUT: sha256 {got} klopt niet (verwacht {SHA256})")
        return 1
    out = os.path.join(os.getcwd(), "hamlib")
    os.makedirs(out, exist_ok=True)
    prefix = f"hamlib-w64-{VERSION}/"
    n = 0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            rel = name[len(prefix):] if name.startswith(prefix) else ""
            if rel in KEEP:
                target = os.path.join(out, os.path.basename(rel).replace(".txt", "") + (".txt" if rel.endswith(".txt") else ""))
                with z.open(name) as src, open(target, "wb") as dst:
                    dst.write(src.read())
                n += 1
    if n != len(KEEP):
        print(f"FOUT: {n} van {len(KEEP)} bestanden gevonden in de zip")
        return 1
    print(f"Hamlib {VERSION}: {n} bestanden in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
