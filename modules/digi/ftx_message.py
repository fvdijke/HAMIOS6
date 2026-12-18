"""
FT8/FT4 message packing: the 77-bit payload <-> text.

A port of ft8/message.c and ft8/text.c from ft8_lib by Karlis Goba (MIT
licence, github.com/kgoba/ft8_lib), with the DXpedition (fox/hound) message
added from the WSJT-X description. The payload is handled as a Python int of
77 bits (bit 76 is the first bit sent).

Decoding needs a CallsignHashes table: some messages only carry a 10, 12 or
22-bit hash of a callsign. Every full callsign that is decoded is stored, so a
later hashed one can be shown as <PA0ABC>; an unknown one shows as <...>.
"""

from __future__ import annotations

NTOKENS = 2063592
MAX22 = 4194304
MAXGRID4 = 32400

# Character tables (index -> character)
_ALNUM_SPACE = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"           # 37
_ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"                  # 36
_NUMERIC = "0123456789"                                          # 10
_LETTERS_SPACE = " ABCDEFGHIJKLMNOPQRSTUVWXYZ"                   # 27
_ALNUM_SPACE_SLASH = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ/"    # 38
_FULL = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ+-./?"             # 42


class CallsignHashes:
    """Remembers callsigns by their 22-bit hash (the 12 and 10-bit hashes are its top bits)."""

    def __init__(self, max_size: int = 2000):
        self._by22: dict[int, str] = {}
        self._max = max_size

    @staticmethod
    def hash22(call: str) -> int | None:
        n58 = 0
        call = call[:11]
        for c in call:
            j = _ALNUM_SPACE_SLASH.find(c)
            if j < 0:
                return None
            n58 = 38 * n58 + j
        n58 *= 38 ** (11 - len(call))
        return ((47055833459 * n58) & 0xFFFFFFFFFFFFFFFF) >> 42

    def save(self, call: str) -> None:
        h = self.hash22(call)
        if h is None:
            return
        self._by22.pop(h, None)
        self._by22[h] = call
        while len(self._by22) > self._max:          # drop the oldest
            self._by22.pop(next(iter(self._by22)))

    def lookup(self, bits: int, value: int) -> str | None:
        shift = 22 - bits
        for h, call in reversed(self._by22.items()):
            if (h >> shift) == value:
                return call
        return None

    def bracketed(self, bits: int, value: int) -> str:
        c = self.lookup(bits, value)
        return f"<{c}>" if c else "<...>"


# ── helpers ────────────────────────────────────────────────────────────────
def _dd(value: int, width: int, full_sign: bool) -> str:
    s = "-" if value < 0 else ("+" if full_sign else "")
    return s + str(abs(value)).zfill(width)


def _unpack28(n28: int, ip: int, i3: int, hashes: CallsignHashes) -> str | None:
    if n28 < NTOKENS:
        if n28 <= 2:
            return ("DE", "QRZ", "CQ")[n28]
        if n28 <= 1002:
            return "CQ " + _dd(n28 - 3, 3, False)
        if n28 <= 532443:
            n = n28 - 1003
            s = ""
            for _ in range(4):
                s = _LETTERS_SPACE[n % 27] + s
                n //= 27
            return "CQ " + s.lstrip(" ")
        return None
    n28 -= NTOKENS
    if n28 < MAX22:
        return hashes.bracketed(22, n28)
    n = n28 - MAX22
    c5 = _LETTERS_SPACE[n % 27]; n //= 27
    c4 = _LETTERS_SPACE[n % 27]; n //= 27
    c3 = _LETTERS_SPACE[n % 27]; n //= 27
    c2 = _NUMERIC[n % 10]; n //= 10
    c1 = _ALNUM[n % 36]; n //= 36
    c0 = _ALNUM_SPACE[n % 37]
    call = c0 + c1 + c2 + c3 + c4 + c5
    if call.startswith("3D0") and call[3] != " ":
        res = "3DA0" + call[3:].strip()
    elif call[0] == "Q" and call[1].isalpha():
        res = "3X" + call[1:].strip()
    else:
        res = call.strip()
    if len(res) < 3:
        return None
    if ip:
        if i3 == 1:
            res += "/R"
        elif i3 == 2:
            res += "/P"
        else:
            return None
    hashes.save(res)
    return res


def _unpack_grid(igrid4: int, ir: int) -> str:
    if igrid4 <= MAXGRID4:
        n = igrid4
        d3 = n % 10; n //= 10
        d2 = n % 10; n //= 10
        l1 = n % 18; n //= 18
        l0 = n % 18
        g = chr(65 + l0) + chr(65 + l1) + str(d2) + str(d3)
        return ("R " + g) if ir else g
    irpt = igrid4 - MAXGRID4
    if irpt == 1:
        return ""
    if irpt == 2:
        return "RRR"
    if irpt == 3:
        return "RR73"
    if irpt == 4:
        return "73"
    return ("R" if ir else "") + _dd(irpt - 35, 2, True)


def _unpack58(n58: int, hashes: CallsignHashes) -> str:
    s = ""
    for _ in range(11):
        s = _ALNUM_SPACE_SLASH[n58 % 38] + s
        n58 //= 38
    call = s.strip()
    if len(call) >= 3:
        hashes.save(call)
    return call


def _free_text(b71: int) -> str:
    s = ""
    for _ in range(13):
        s = _FULL[b71 % 42] + s
        b71 //= 42
    return s.strip()


# ── decode ─────────────────────────────────────────────────────────────────
def unpack(p77: int, hashes: CallsignHashes) -> str | None:
    """77-bit payload -> message text, or None for a type this decoder does not know."""
    i3 = p77 & 0x7
    if i3 in (1, 2):
        n29a = (p77 >> 48) & 0x1FFFFFFF
        n29b = (p77 >> 19) & 0x1FFFFFFF
        ir = (p77 >> 18) & 1
        igrid4 = (p77 >> 3) & 0x7FFF
        a = _unpack28(n29a >> 1, n29a & 1, i3, hashes)
        b = _unpack28(n29b >> 1, n29b & 1, i3, hashes)
        if a is None or b is None:
            return None
        extra = _unpack_grid(igrid4, ir)
        return " ".join(x for x in (a, b, extra) if x)
    if i3 == 4:
        n12 = (p77 >> 65) & 0xFFF
        n58 = (p77 >> 7) & ((1 << 58) - 1)
        iflip = (p77 >> 6) & 1
        nrpt = (p77 >> 4) & 3
        icq = (p77 >> 3) & 1
        plain = _unpack58(n58, hashes)
        hashed = hashes.bracketed(12, n12)
        c1, c2 = (plain, hashed) if iflip else (hashed, plain)
        if icq:
            return f"CQ {c2}"
        extra = ("", "RRR", "RR73", "73")[nrpt]
        return " ".join(x for x in (c1, c2, extra) if x)
    if i3 == 0:
        n3 = (p77 >> 3) & 0x7
        if n3 == 0:
            return _free_text(p77 >> 6)
        if n3 == 1:                      # DXpedition: K1ABC RR73; W9XYZ <KH1/KH7Z> -08
            n28a = (p77 >> 49) & 0xFFFFFFF
            n28b = (p77 >> 21) & 0xFFFFFFF
            n10 = (p77 >> 11) & 0x3FF
            n5 = (p77 >> 6) & 0x1F
            a = _unpack28(n28a, 0, 1, hashes)
            b = _unpack28(n28b, 0, 1, hashes)
            if a is None or b is None:
                return None
            return f"{a} RR73; {b} {hashes.bracketed(10, n10)} {_dd(2 * n5 - 30, 2, True)}"
        if n3 == 5:                      # telemetry: 71 bits as hex
            return f"{p77 >> 6:018X}"
    return None


# ── encode (standard messages and free text; used by the tests) ───────────
def _pack_basecall(call: str) -> int:
    n = len(call)
    if n <= 2:
        return -1
    c6 = None
    if call.startswith("3DA0") and 4 < n <= 7:
        c6 = "3D0" + call[4:]
    elif call.startswith("3X") and call[2].isalpha() and n <= 7:
        c6 = "Q" + call[2:]
    elif call[2].isdigit() and n <= 6:
        c6 = call
    elif call[1].isdigit() and n <= 5:
        c6 = " " + call
    if c6 is None:
        return -1
    c6 = c6.ljust(6)
    tabs = (_ALNUM_SPACE, _ALNUM, _NUMERIC, _LETTERS_SPACE, _LETTERS_SPACE, _LETTERS_SPACE)
    idx = [tab.find(c) for tab, c in zip(tabs, c6)]
    if min(idx) < 0:
        return -1
    v = idx[0]
    for i, base in zip(idx[1:], (36, 10, 27, 27, 27)):
        v = v * base + i
    return v


def _pack28(call: str, hashes: CallsignHashes) -> tuple[int, int]:
    if call in ("DE", "QRZ", "CQ"):
        return ("DE", "QRZ", "CQ").index(call), 0
    if call.startswith("CQ ") and len(call) < 8:
        mod = call[3:]
        if mod.isdigit() and len(mod) == 3:
            return 3 + int(mod), 0
        if mod.isalpha() and len(mod) <= 4:
            m = 0
            for c in mod:
                m = 27 * m + (ord(c) - 64)
            return 3 + 1000 + m, 0
        return -1, 0
    ip, base = 0, call
    if call.endswith("/P") or call.endswith("/R"):
        ip, base = 1, call[:-2]
    n = _pack_basecall(base)
    if n >= 0:
        hashes.save(call)
        return NTOKENS + MAX22 + n, ip
    h = CallsignHashes.hash22(call)
    if h is None or not 3 <= len(call) <= 11:
        return -1, 0
    hashes.save(call)
    return NTOKENS + h, 0


def _pack_grid(extra: str) -> int:
    if not extra:
        return MAXGRID4 + 1
    if extra in ("RRR", "RR73", "73"):
        return MAXGRID4 + {"RRR": 2, "RR73": 3, "73": 4}[extra]
    if (len(extra) == 4 and "A" <= extra[0] <= "R" and "A" <= extra[1] <= "R"
            and extra[2:].isdigit()):
        return ((ord(extra[0]) - 65) * 18 + ord(extra[1]) - 65) * 100 + int(extra[2:])
    if extra.startswith("R") and len(extra) > 1:
        return (MAXGRID4 + 35 + int(extra[1:])) | 0x8000
    return MAXGRID4 + 35 + int(extra)


def pack(text: str, hashes: CallsignHashes | None = None) -> int:
    """Message text -> 77-bit payload (standard message, else free text up to 13 characters)."""
    hashes = hashes or CallsignHashes()
    words = text.upper().split()
    if words[:1] == ["CQ"] and len(words) >= 3 and _pack_basecall(words[1]) < 0 and not words[1].isdigit() \
            and len(words[1]) <= 4 and words[1].isalpha():
        words = ["CQ " + words[1]] + words[2:]
    if 2 <= len(words) <= 3:
        n28a, ipa = _pack28(words[0], hashes)
        n28b, ipb = _pack28(words[1], hashes)
        if n28a >= 0 and n28b >= 0:
            i3 = 2 if (words[0].endswith("/P") or words[1].endswith("/P")) else 1
            try:
                g = _pack_grid(words[2] if len(words) == 3 else "")
            except ValueError:
                g = -1
            if g >= 0:
                ir, g = (g >> 15) & 1, g & 0x7FFF
                return (((n28a << 1 | ipa) << 29 | (n28b << 1 | ipb)) << 1 | ir) << 18 | g << 3 | i3
    s = text.upper()
    if len(s) > 13 or any(c not in _FULL for c in s):
        raise ValueError(f"cannot pack {text!r}")
    b71 = 0
    for c in s.ljust(13):
        b71 = b71 * 42 + _FULL.index(c)
    return b71 << 6        # n3 = 0, i3 = 0
