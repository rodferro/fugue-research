"""Minimal Standard MIDI File reader (formats 0 and 1), standard library only.

Reads what the pipeline needs: notes per track and channel, track names,
programs, tempo and time-signature events. Note-ons with velocity 0 count as
note-offs; repeated notes of the same pitch are paired first-in, first-out.
SMPTE time division is not supported.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field


class MidiError(ValueError):
    pass


@dataclass
class RawNote:
    pitch: int
    start: int  # MIDI ticks
    end: int
    channel: int
    velocity: int


@dataclass
class Track:
    index: int
    name: str | None = None
    notes: list[RawNote] = field(default_factory=list)
    programs: dict[int, int] = field(default_factory=dict)  # channel -> first program
    end_tick: int = 0
    dangling: int = 0  # note-ons never switched off (closed at track end)
    zero_length: int = 0  # notes dropped because on and off fell on the same tick


@dataclass
class TimeSignature:
    tick: int
    numerator: int
    denominator: int


@dataclass
class Midi:
    format: int
    ppq: int
    tracks: list[Track]
    time_signatures: list[TimeSignature]
    tempos: list[tuple[int, int]]  # (tick, microseconds per quarter)


def _vlq(data: bytes, pos: int) -> tuple[int, int]:
    value = 0
    for _ in range(4):
        if pos >= len(data):
            raise MidiError("truncated variable-length quantity")
        b = data[pos]
        pos += 1
        value = (value << 7) | (b & 0x7F)
        if not b & 0x80:
            return value, pos
    raise MidiError("variable-length quantity longer than 4 bytes")


def _parse_track(index: int, data: bytes, sigs: list[TimeSignature], tempos: list[tuple[int, int]]) -> Track:
    track = Track(index)
    open_notes: dict[tuple[int, int], deque[tuple[int, int]]] = defaultdict(deque)
    pos = 0
    tick = 0
    status = 0

    def note_off(ch: int, pitch: int) -> None:
        q = open_notes.get((ch, pitch))
        if not q:
            return  # stray note-off
        start, vel = q.popleft()
        if tick > start:
            track.notes.append(RawNote(pitch, start, tick, ch, vel))
        else:
            track.zero_length += 1

    while pos < len(data):
        delta, pos = _vlq(data, pos)
        tick += delta
        if pos >= len(data):
            raise MidiError("truncated event")
        b = data[pos]
        if b & 0x80:
            pos += 1
            if b < 0xF0:
                status = b  # running status applies to channel messages only
        elif status == 0:
            raise MidiError("data byte without running status")
        else:
            b = status
        if b == 0xFF:
            if pos >= len(data):
                raise MidiError("truncated meta event")
            kind = data[pos]
            length, pos = _vlq(data, pos + 1)
            body = data[pos:pos + length]
            pos += length
            if kind == 0x03 and track.name is None:
                track.name = body.decode("latin-1").strip() or None
            elif kind == 0x51 and length == 3:
                tempos.append((tick, int.from_bytes(body, "big")))
            elif kind == 0x58 and length >= 2:
                sigs.append(TimeSignature(tick, body[0], 2 ** body[1]))
            elif kind == 0x2F:
                break
            continue
        if b in (0xF0, 0xF7):
            length, pos = _vlq(data, pos)
            pos += length
            continue
        if b >= 0xF0:
            raise MidiError(f"unsupported system message 0x{b:02X} in a file")
        kind, ch = b & 0xF0, b & 0x0F
        size = 1 if kind in (0xC0, 0xD0) else 2
        if pos + size > len(data):
            raise MidiError("truncated channel message")
        d1 = data[pos]
        d2 = data[pos + 1] if size == 2 else 0
        pos += size
        if kind == 0x90 and d2 > 0:
            open_notes[(ch, d1)].append((tick, d2))
        elif kind in (0x80, 0x90):
            note_off(ch, d1)
        elif kind == 0xC0:
            track.programs.setdefault(ch, d1)
    track.end_tick = tick
    for (ch, pitch), q in open_notes.items():
        for start, vel in q:
            track.dangling += 1
            if tick > start:
                track.notes.append(RawNote(pitch, start, tick, ch, vel))
    track.notes.sort(key=lambda n: (n.start, -n.pitch))
    return track


def read_midi(data: bytes) -> Midi:
    if data[:4] != b"MThd":
        raise MidiError("not a Standard MIDI File (no MThd header)")
    hlen = int.from_bytes(data[4:8], "big")
    if hlen < 6 or len(data) < 8 + hlen:
        raise MidiError("short MThd header")
    fmt = int.from_bytes(data[8:10], "big")
    division = int.from_bytes(data[12:14], "big")
    if fmt not in (0, 1):
        raise MidiError(f"MIDI format {fmt} is not supported")
    if division & 0x8000:
        raise MidiError("SMPTE time division is not supported")
    if division == 0:
        raise MidiError("zero ticks per quarter note")
    pos = 8 + hlen
    tracks: list[Track] = []
    sigs: list[TimeSignature] = []
    tempos: list[tuple[int, int]] = []
    while pos + 8 <= len(data):
        kind, length = data[pos:pos + 4], int.from_bytes(data[pos + 4:pos + 8], "big")
        body = data[pos + 8:pos + 8 + length]
        pos += 8 + length
        if kind == b"MTrk":
            tracks.append(_parse_track(len(tracks), body, sigs, tempos))
    sigs.sort(key=lambda s: s.tick)
    tempos.sort()
    return Midi(fmt, division, tracks, sigs, tempos)


def read_midi_file(path: str) -> Midi:
    with open(path, "rb") as f:
        return read_midi(f.read())
