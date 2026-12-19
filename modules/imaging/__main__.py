"""
Decode a recording:  python -m modules.imaging opname.wav [-k auto|sstv|wefax] [-o beeld.png]
                     [--mode "Martin M1"] [--lpm 120] [--ioc 576]

auto: SSTV when there is a VIS code, else WEFAX when there is a start tone or phasing.
"""

from __future__ import annotations

import argparse
import os
import sys

from . import sstv, wefax
from .files import read_wav, write_png


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m modules.imaging", description=__doc__.strip().splitlines()[0])
    ap.add_argument("wav")
    ap.add_argument("-k", "--kind", default="auto", choices=("auto", "sstv", "wefax"))
    ap.add_argument("-o", "--out")
    ap.add_argument("--mode", help="SSTV mode, when there is no VIS code: " + ", ".join(sstv.MODES))
    ap.add_argument("--lpm", type=int)
    ap.add_argument("--ioc", type=int)
    a = ap.parse_args(argv)
    x, rate = read_wav(a.wav)
    out = a.out or os.path.splitext(a.wav)[0] + ".png"
    kinds = ("sstv", "wefax") if a.kind == "auto" else (a.kind,)
    for k in kinds:
        if k == "sstv":
            p = sstv.decode(x, rate, a.mode)
            if p:
                write_png(out, p.rgb)
                print(f"SSTV {p.mode.name}: {p.lines}/{p.mode.height} lines, slant {p.slant_ppm:+.0f} ppm,"
                      f" syncs {p.sync_found:.0%} -> {out}")
                return 0
        else:
            c = wefax.decode(x, rate, a.lpm, a.ioc)
            if c and c.lines:
                write_png(out, c.gray)
                print(f"WEFAX {c.lpm} lpm IOC {c.ioc}: {c.lines} lines, phasing {'yes' if c.phased else 'no'},"
                      f" stop tone {'yes' if c.stopped else 'no'}, slant {c.slant_ppm:+.0f} ppm -> {out}")
                return 0
    print("No picture found (" + "/".join(kinds) + ").", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
