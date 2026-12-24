"""The format of the messages between a modem and the network (3GPP TS 23.040 and 23.038). Pure functions."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

GSM = (
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞ\x1bÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
EXTENSION = {"\f": 10, "^": 20, "{": 40, "}": 41, "\\": 47, "[": 60, "~": 61, "]": 62, "|": 64, "€": 101}
EXTENDED = {code: char for char, code in EXTENSION.items()}
ESCAPE = 27
# What phones and keyboards write, and the plain sign that says the same.
PLAIN = str.maketrans(
    {
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "«": '"',
        "»": '"',
        "–": "-",
        "—": "-",
        "−": "-",
        "…": "...",
        "œ": "oe",
        "Œ": "OE",
        "°": "o",
        "\u00a0": " ",
        "\u202f": " ",
    }
)
MAX_PARTS = 5


class PduError(ValueError):
    """A message that cannot be read."""


@dataclass(frozen=True)
class Incoming:
    """A message received, or a part of a long one."""

    sender: str
    text: str
    sent_at: datetime | None
    reference: int | None = None
    parts: int = 1
    part: int = 1


@dataclass(frozen=True)
class Report:
    """What became of a message sent."""

    reference: int
    delivered: bool
    # The network still tries.
    pending: bool = False


def _septets(text: str) -> list[int] | None:
    codes: list[int] = []
    for char in text:
        if char in EXTENSION:
            codes += [ESCAPE, EXTENSION[char]]
        elif (code := GSM.find(char)) >= 0 and code != ESCAPE:
            codes.append(code)
        else:
            return None
    return codes


def simplify(text: str) -> str:
    """The text with the letters every phone knows, when dropping accents is enough.

    A single « ê » would more than halve what a message holds. Another alphabet, or an emoji, is left as it is.
    """
    if _septets(text) is not None:
        return text
    plain = ""
    for char in text.translate(PLAIN):
        if _septets(char) is not None:
            plain += char
            continue
        base = "".join(c for c in unicodedata.normalize("NFD", char) if not unicodedata.combining(c))
        if not base or _septets(base) is None:
            return text
        plain += base
    return plain


def _pack(septets: list[int], fill: int = 0) -> bytes:
    bits, count = 0, fill
    out = bytearray()
    for code in septets:
        bits |= code << count
        count += 7
        while count >= 8:
            out.append(bits & 0xFF)
            bits >>= 8
            count -= 8
    if count:
        out.append(bits & 0xFF)
    return bytes(out)


def _unpack(data: bytes, count: int, fill: int = 0) -> list[int]:
    value = int.from_bytes(data, "little") >> fill
    return [(value >> (7 * i)) & 0x7F for i in range(count)]


def _text(septets: list[int]) -> str:
    out, escaped = "", False
    for code in septets:
        if escaped:
            out += EXTENDED.get(code, " ")
            escaped = False
        elif code == ESCAPE:
            escaped = True
        else:
            out += GSM[code]
    return out


def _split_septets(codes: list[int], size: int) -> list[list[int]]:
    """Parts of a size at most, an escape kept with its sign."""
    parts, start = [], 0
    while start < len(codes):
        end = min(start + size, len(codes))
        if end < len(codes) and codes[end - 1] == ESCAPE:
            end -= 1
        parts.append(codes[start:end])
        start = end
    return parts


def _split_wide(data: bytes, size: int) -> list[bytes]:
    """Parts of a size at most, the two halves of an emoji kept together."""
    parts, start = [], 0
    while start < len(data):
        end = min(start + size, len(data))
        if end < len(data) and 0xD8 <= data[end - 2] <= 0xDB:
            end -= 2
        parts.append(data[start:end])
        start = end
    return parts


def _address(number: str) -> bytes:
    digits = number.lstrip("+")
    padded = digits + "F" * (len(digits) % 2)
    swapped = "".join(padded[i + 1] + padded[i] for i in range(0, len(padded), 2))
    return bytes([len(digits), 0x91 if number.startswith("+") else 0x81]) + bytes.fromhex(swapped)


def encode(number: str, text: str, reference: int) -> list[tuple[str, int]]:
    """The parts of a message to send, a delivery report asked for: (hexadecimal, length without the centre)."""
    text = simplify(text)
    septets = _septets(text)
    if septets is not None:
        parts = [septets] if len(septets) <= 160 else _split_septets(septets, 153)
    else:
        data = text.encode("utf-16-be")
        parts = [data] if len(data) <= 140 else _split_wide(data, 134)
    if len(parts) > MAX_PARTS:
        raise PduError("too long")
    out = []
    for i, part in enumerate(parts or [[]]):
        header = bytes([5, 0, 3, reference & 0xFF, len(parts), i + 1]) if len(parts) > 1 else b""
        if septets is not None:
            # The header takes the room of seven letters, the seventh one filled up.
            body = header + _pack(list(part), 1 if header else 0)
            length = len(part) + (7 if header else 0)
        else:
            body = header + bytes(part)
            length = len(body)
        # Submit, with a validity of a day and a report asked for.
        first = 0x31 | (0x40 if header else 0)
        tpdu = bytes([first, 0]) + _address(number) + bytes([0, 0 if septets is not None else 8, 0xA7, length]) + body
        out.append(("00" + tpdu.hex().upper(), len(tpdu)))
    return out


class _Reader:
    def __init__(self, data: bytes) -> None:
        self._data = data
        self._at = 0

    def take(self, count: int) -> bytes:
        piece = self._data[self._at : self._at + count]
        if len(piece) < count:
            raise PduError("cut short")
        self._at += count
        return piece

    def byte(self) -> int:
        return self.take(1)[0]


def _read_address(reader: _Reader) -> str:
    length, kind = reader.byte(), reader.byte()
    raw = reader.take((length + 1) // 2)
    if kind & 0x70 == 0x50:
        # A name instead of a number.
        return _text(_unpack(raw, length * 4 // 7)).strip()
    digits = "".join(f"{b & 0xF:X}{b >> 4:X}" for b in raw)[:length]
    return ("+" if kind & 0x70 == 0x10 else "") + digits


def _read_time(raw: bytes) -> datetime | None:
    values = [(b & 0xF) * 10 + (b >> 4) for b in raw[:6]]
    zone = raw[6]
    quarters = (zone & 0x7) * 10 + (zone >> 4)
    offset = timedelta(minutes=15 * quarters * (-1 if zone & 0x8 else 1))
    try:
        return datetime(2000 + values[0], *values[1:], tzinfo=timezone(offset))
    except ValueError:
        return None


def _alphabet(coding: int) -> int:
    """0: the letters of phones, 1: bytes, 2: Unicode. Named in the general way, or in the « message class » one."""
    if coding & 0xC0 == 0:
        return (coding >> 2) & 0x3
    if coding & 0xF4 == 0xF4:
        return 1
    return 2 if coding & 0xF0 == 0xE0 else 0


def decode(pdu: str) -> Incoming | Report | None:
    """A message or a report from the network; None for what is neither."""
    try:
        reader = _Reader(bytes.fromhex(pdu))
    except ValueError:
        raise PduError("not hexadecimal") from None
    reader.take(reader.byte())
    first = reader.byte()
    kind = first & 0x3
    if kind == 2:
        reference = reader.byte()
        _read_address(reader)
        reader.take(14)
        status = reader.byte()
        return Report(reference, delivered=status < 0x20, pending=0x20 <= status < 0x40)
    if kind != 0:
        return None
    sender = _read_address(reader)
    reader.byte()
    coding = reader.byte()
    sent_at = _read_time(reader.take(7))
    length = reader.byte()
    alphabet = _alphabet(coding)
    data = reader.take(length if alphabet else (length * 7 + 7) // 8)
    header = data[1 : 1 + data[0]] if first & 0x40 and data else b""
    skip = len(header) + 1 if first & 0x40 else 0
    if alphabet == 0:
        lead = (skip * 8 + 6) // 7
        text = _text(_unpack(data[skip:], max(0, length - lead), (lead * 7 - skip * 8) if skip else 0))
    elif alphabet == 2:
        text = data[skip:].decode("utf-16-be", "replace")
    else:
        text = data[skip:].decode("latin-1")
    reference, parts, part, at = None, 1, 1, 0
    while at + 2 <= len(header):
        tag, size = header[at], header[at + 1]
        value = header[at + 2 : at + 2 + size]
        if (tag, size, len(value)) in ((0, 3, 3), (8, 4, 4)):
            reference, parts, part = int.from_bytes(value[:-2], "big"), value[-2], value[-1]
        at += 2 + size
    return Incoming(sender, text, sent_at, reference, max(1, parts), max(1, part))
