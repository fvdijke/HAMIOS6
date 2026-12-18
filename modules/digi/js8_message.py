"""
JS8Call frames (72 bits) <-> text, as JS8Call's varicode.

Frame types (first 3 bits): 0 heartbeat / CQ, 1 compound, 2 compound
directed, 3 directed, 10x data (Huffman text), 11x data (JSC-compressed
text). Each frame also carries 3 transmission flags (first / last / data).

Compressed text (JSC) needs JS8Call's dictionary of 262 144 words, which is
not part of HAMIOS: such frames come back as JSC_TEXT. Directed commands,
heartbeats, CQ and Huffman-coded text decode fully.

Written from the protocol description; no JS8Call code is used. The first-
character table of a heartbeat/CQ variant is not reproduced: a heartbeat
shows as "@HB HEARTBEAT", an "alt" heartbeat as "@ALLCALL CQ".
"""

from __future__ import annotations

from . import jt_message as JT

JSC_TEXT = "[JSC]"                       # compressed text: dictionary not present

FIRST, LAST, DATA = 1, 2, 4               # transmission flags

NBASE = JT.NBASE
_BASECALLS = {1: "<....>", 2: "@ALLCALL", 3: "@JS8NET", 35: "@JS8", 44: "@CQ", 45: "@HB"}
_BASECALLS_BY_NAME = {v: k for k, v in _BASECALLS.items()}

CMDS = {0: " SNR?", 1: " DIT DIT", 2: " NACK", 3: " HEARING?", 4: " GRID?", 5: ">", 6: " STATUS?",
        7: " STATUS", 8: " HEARING", 9: " MSG", 10: " MSG TO:", 11: " QUERY", 12: " QUERY MSGS",
        13: " QUERY CALL", 14: " ACK", 15: " GRID", 16: " INFO?", 17: " INFO", 18: " FB", 19: " HW CPY?",
        20: " SK", 21: " RR", 22: " QSL?", 23: " QSL", 24: " CMD", 25: " SNR", 26: " NO", 27: " YES",
        28: " 73", 29: " HEARTBEAT SNR", 30: " AGN?", 31: " "}
_SNR_CMDS = (25, 29)

HUFF = {
    " ": "01", "E": "100", "T": "1101", "A": "0011", "O": "11111", "I": "11100", "N": "10111", "S": "10100",
    "H": "00011", "R": "00000", "D": "111011", "L": "110011", "C": "110001", "U": "101101", "M": "101011",
    "W": "001011", "F": "001001", "G": "000101", "Y": "000011", "P": "1111011", "B": "1111001", ".": "1110100",
    "V": "1100101", "K": "1100100", "-": "1100001", "+": "1100000", "?": "1011001", "!": "1011000",
    '"': "1010101", "X": "1010100", "0": "0010101", "J": "0010100", "1": "0010001", "Q": "0010000",
    "2": "0001001", "Z": "0001000", "3": "0000101", "5": "0000100", "4": "11110101", "9": "11110100",
    "8": "11110001", "6": "11110000", "7": "11101011", "/": "11101010",
}
_UNHUFF = {v: k for k, v in HUFF.items()}

_ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ /@"
_W50 = (39, 38, 38, 2, 38, 38, 38, 2, 38, 38, 38)


def _int(bits) -> int:
    v = 0
    for b in bits:
        v = (v << 1) | int(b)
    return v


def _bits(v: int, n: int) -> list[int]:
    return [(v >> (n - 1 - i)) & 1 for i in range(n)]


# ── fields ──────────────────────────────────────────────────────────────────
def unpack_alnum50(v: int) -> str:
    out = []
    for w in reversed(_W50):
        d = v % w
        v //= w
        out.append(("/" if d else " ") if w == 2 else _ALNUM[d])
    return "".join(reversed(out)).replace(" ", "")


def pack_alnum50(text: str) -> int:
    s = text.upper()
    if len(s) > 3 and s[3] != "/":
        s = s[:3] + " " + s[3:]
    if len(s) > 7 and s[7] != "/":
        s = s[:7] + " " + s[7:]
    s = s.ljust(11)[:11]
    v = 0
    for ch, w in zip(s, _W50):
        v = v * w + ((1 if ch == "/" else 0) if w == 2 else _ALNUM.index(ch))
    return v


def unpack_call28(v: int) -> str:
    if v < NBASE:
        return JT.unpack_call(v) or ""
    return _BASECALLS.get(v - NBASE, "@GROUP")


def pack_call28(call: str) -> int | None:
    if call in _BASECALLS_BY_NAME:
        return NBASE + _BASECALLS_BY_NAME[call]
    v = JT.pack_call(call)
    return v if v is not None and v < NBASE else None


def _extra(v: int) -> str:
    """16-bit extra of heartbeat/compound frames: grid or command."""
    if v <= JT.NGBASE:
        return JT.unpack_grid(v) or ""
    if v >= 32410 and v != 32767:
        c = v - 32410
        if c & 0x80:
            n = (c & 63) - 31
            return f"SNR {n:+03d}" if c & 0x40 == 0 else f"HEARTBEAT SNR {n:+03d}"
        return CMDS.get(c & 31, "").strip()
    return ""


def huff_decode(bits) -> str:
    out, cur = [], ""
    for b in bits:
        cur += "1" if b else "0"
        if cur in _UNHUFF:
            out.append(_UNHUFF[cur])
            cur = ""
        elif len(cur) > 8:
            return "".join(out) + "…"
    return "".join(out)


def huff_encode(text: str) -> list[int]:
    return [int(c) for ch in text.upper() if ch in HUFF for c in HUFF[ch]]


# ── frames ──────────────────────────────────────────────────────────────────
def unpack(bits72, flags: int = 0) -> str | None:
    """72 frame bits + transmission flags -> text, or None when the frame makes no sense."""
    b = [int(x) for x in bits72]
    if flags & DATA:                                        # fast-mode data: JSC, no header
        return JSC_TEXT
    if b[0] == 1:                                           # data frame
        try:
            end = len(b) - 1 - b[::-1].index(0)             # padding: a 0, then 1s
        except ValueError:
            return None
        payload = b[2:end]
        return huff_decode(payload) if b[1] == 0 else JSC_TEXT
    kind = _int(b[0:3])
    if kind in (0, 1, 2):
        call = unpack_alnum50(_int(b[3:53]))
        if not call:
            return None
        extra = _int(b[53:69])
        if kind == 0:
            alt = bool(extra & 0x8000)
            grid = _extra(extra & 0x7FFF) if (extra & 0x7FFF) <= JT.NGBASE else ""
            body = "@ALLCALL CQ" if alt else "@HB HEARTBEAT"
            return f"{call}: {body} {grid}".rstrip()
        return f"{call}: {_extra(extra)}".rstrip() if kind == 1 else f"{call}:{(' ' + _extra(extra)) if _extra(extra) else ''}"
    if kind == 3:
        frm, to = unpack_call28(_int(b[3:31])), unpack_call28(_int(b[31:59]))
        if not frm or not to:
            return None
        cmd, extra = _int(b[59:64]), _int(b[64:72])
        if extra & 0x80:
            frm += "/P"
        if extra & 0x40:
            to += "/P"
        text = f"{frm}: {to}{CMDS.get(cmd, ' ')}".rstrip()
        num = extra & 63
        if cmd in _SNR_CMDS and num:
            text += f" {num - 31:+03d}"
        return text
    return None


def pack_directed(frm: str, to: str, cmd: int, num: int | None = None) -> list[int]:
    """For tests: a directed frame."""
    extra = (min(max(num, -30), 31) + 31) if num is not None else 0
    return _bits(3, 3) + _bits(pack_call28(frm), 28) + _bits(pack_call28(to), 28) + _bits(cmd, 5) + _bits(extra, 8)


def pack_heartbeat(call: str, grid: str, cq: bool = False) -> list[int]:
    """For tests: a heartbeat (cq=False) or CQ (cq=True) frame."""
    extra = JT.pack_grid(grid) | (0x8000 if cq else 0)
    return _bits(0, 3) + _bits(pack_alnum50(call), 50) + _bits(extra, 16) + _bits(0, 3)


def pack_text(text: str) -> list[int]:
    """For tests: one Huffman data frame (text must fit)."""
    body = [1, 0] + huff_encode(text)
    if len(body) > 71:
        raise ValueError("text does not fit in one frame")
    return body + [0] + [1] * (71 - len(body))
