"""Test helper: write small Standard MIDI Files byte by byte."""
from __future__ import annotations


def vlq(n: int) -> bytes:
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.insert(0, (n & 0x7F) | 0x80)
        n >>= 7
    return bytes(out)


def meta(kind: int, body: bytes) -> bytes:
    return bytes([0xFF, kind]) + vlq(len(body)) + body


def track(events: list[tuple[int, bytes]]) -> bytes:
    """events: (absolute tick, raw event bytes without delta). End-of-track is appended."""
    data = b""
    last = 0
    for t, ev in sorted(events, key=lambda e: e[0]):
        data += vlq(t - last) + ev
        last = t
    data += vlq(0) + meta(0x2F, b"")
    return b"MTrk" + len(data).to_bytes(4, "big") + data


def notes_track(notes: list[tuple[int, int, int]], channel: int = 0, name: str | None = None, vel0_off: bool = False) -> bytes:
    """notes: (pitch, start, end) in MIDI ticks."""
    ev: list[tuple[int, bytes]] = []
    if name:
        ev.append((0, meta(0x03, name.encode())))
    # Offs before ons at the same tick (sorted() is stable and offs are added first per tick below).
    offs = [(e, bytes([0x90 | channel, p, 0]) if vel0_off else bytes([0x80 | channel, p, 0])) for p, s, e in notes]
    ons = [(s, bytes([0x90 | channel, p, 80])) for p, s, e in notes]
    ev += offs + ons
    ev.sort(key=lambda x: (x[0], 0 if x[1][0] & 0xF0 == 0x80 or x[1][2:] == b"\x00" else 1))
    return track(ev)


def conductor(numerator: int = 4, denominator: int = 4, tempo: int = 500000) -> bytes:
    dd = denominator.bit_length() - 1
    return track([(0, meta(0x51, tempo.to_bytes(3, "big"))), (0, meta(0x58, bytes([numerator, dd, 24, 8])))])


def smf(tracks: list[bytes], ppq: int = 480, fmt: int = 1) -> bytes:
    return b"MThd" + (6).to_bytes(4, "big") + fmt.to_bytes(2, "big") + len(tracks).to_bytes(2, "big") + ppq.to_bytes(2, "big") + b"".join(tracks)
