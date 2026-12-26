"""Voice-separated lines on an integer grid, from MIDI or MusicXML.

Conventions match Fugue Lab's engine: a note is {pitch, start, dur} in integer
ticks, and voices are ordered top (index 0) to bottom by mean pitch. Readers
produce `Line`s with exact positions in quarter notes; `finish_piece`
quantizes them, orders the voices and collects statistics and warnings.

MIDI: each (track, channel) pair with notes becomes one voice; channel 10
(drums) is dropped, and tick 0 is taken to be the first downbeat, so a file
that starts with an upbeat but no padding rest gets shifted bar lines.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction

from .smf import Midi

DEFAULT_TPQ = 24  # grid ticks per quarter: exact for 32nds, 16th triplets and compound meters
DRUM_CHANNEL = 9


@dataclass
class Meter:
    numerator: int
    denominator: int
    beat_ticks: int  # grid ticks per metrical beat (dotted in compound meters)
    beats_per_bar: int
    changes: int = 0  # time-signature changes after the first (ignored)


@dataclass
class Line:
    name: str | None
    notes: list[tuple[int, Fraction, Fraction]]  # (pitch, start, end) in quarter notes


@dataclass
class Piece:
    tpq: int
    meter: Meter
    voices: list[list[dict]]  # [{pitch, start, dur}] per voice, top to bottom
    voice_names: list[str | None]
    length: int  # grid ticks
    stats: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def meter_for(numerator: int, denominator: int, tpq: int = DEFAULT_TPQ) -> Meter:
    """Beat size and beats per bar for a time signature, on a grid of `tpq` ticks per quarter.

    Simple meters beat in the denominator unit (4/4 → 4 quarters, 2/2 → 2 halves,
    3/4 → 3 quarters, 3/2 → 3 halves). Compound meters beat in dotted units: a
    numerator that is a multiple of 3 and either above 3 or over an eighth or
    shorter (6/8 → 2 dotted quarters, 12/16 → 4 dotted eighths, 6/4 → 2 dotted
    halves, and 3/8 → 1 dotted quarter, 3/16 → 1 dotted eighth). 3/8 beating
    once per bar is Fugue Lab's reading (src/engine/model.ts, timeGrid); the
    dissonance control steers by the engine, so the scores must agree with it.
    tests/test_voices.py pins the table, and the engine's test mirrors it.
    """
    if numerator <= 0 or denominator <= 0:
        raise ValueError(f"invalid time signature {numerator}/{denominator}")
    unit = Fraction(4 * tpq, denominator)
    compound = numerator % 3 == 0 and (numerator > 3 or denominator >= 8)
    beat = unit * 3 if compound else unit
    beats = numerator // 3 if compound else numerator
    if beat.denominator != 1:
        raise ValueError(f"{numerator}/{denominator} beats do not fit a grid of {tpq} ticks per quarter")
    return Meter(numerator, denominator, int(beat), beats)


def finish_piece(lines: list[Line], meter: Meter, tpq: int, warnings: list[str], stats: dict | None = None) -> Piece:
    """Quantize lines to the grid, drop empty ones, order top to bottom, and measure what was lost."""
    max_err = err_sum = Fraction(0)
    moved = collapsed = edges = 0
    done: list[tuple[float, str | None, list[dict]]] = []
    for line in lines:
        out = []
        for pitch, start, end in line.notes:
            s_exact, e_exact = start * tpq, end * tpq
            s, e = round(s_exact), round(e_exact)
            for err in (abs(s_exact - s), abs(e_exact - e)):
                max_err = max(max_err, err)
                err_sum += err
                moved += err > 0
                edges += 1
            if e <= s:
                collapsed += 1
                continue
            out.append({"pitch": pitch, "start": s, "dur": e - s})
        if not out:
            continue
        out.sort(key=lambda x: (x["start"], -x["pitch"]))
        weight = sum(x["dur"] for x in out)
        done.append((sum(x["pitch"] * x["dur"] for x in out) / weight, line.name, out))
    done.sort(key=lambda x: -x[0])
    if collapsed:
        warnings.append(f"{collapsed} notes vanished when quantized to {tpq} ticks per quarter")
    overlaps = sum(1 for _, _, v in done for a, b in zip(v, v[1:]) if a["start"] + a["dur"] > b["start"])
    if overlaps:
        warnings.append(f"{overlaps} overlapping notes inside voices (lines are not strictly monophonic)")
    voices = [v for _, _, v in done]
    length = max((n["start"] + n["dur"] for v in voices for n in v), default=0)
    all_stats = {
        "notes": sum(len(v) for v in voices),
        "quantMaxError": float(max_err),  # in grid ticks
        "quantMeanError": float(err_sum / edges) if edges else 0.0,
        "quantMovedEdges": moved,
        "overlaps": overlaps,
    }
    all_stats.update(stats or {})
    return Piece(tpq, meter, voices, [n for _, n, _ in done], length, all_stats, warnings)


def meter_from_signatures(sigs: list[tuple[Fraction, int, int]], tpq: int, warnings: list[str]) -> Meter:
    """First time signature of (position, numerator, denominator) events; changes are counted, not applied."""
    if not sigs:
        warnings.append("no time signature; assuming 4/4")
        return meter_for(4, 4, tpq)
    sigs = sorted(sigs)
    pos, num, den = sigs[0]
    if pos != 0:
        warnings.append(f"first time signature is at quarter {pos}, not 0")
    distinct = [s for i, s in enumerate(sigs) if i == 0 or s[1:] != sigs[i - 1][1:]]
    meter = meter_for(num, den, tpq)
    meter.changes = len(distinct) - 1
    if meter.changes:
        warnings.append(f"{meter.changes} time-signature change(s); only {num}/{den} is used")
    return meter


def extract_piece(midi: Midi, tpq: int = DEFAULT_TPQ) -> Piece:
    """MIDI file → Piece."""
    warnings: list[str] = []
    q = lambda t: Fraction(t, midi.ppq)
    meter = meter_from_signatures([(q(s.tick), s.numerator, s.denominator) for s in midi.time_signatures], tpq, warnings)
    groups: dict[tuple[int, int], Line] = {}
    drums = dangling = zero = 0
    for tr in midi.tracks:
        dangling += tr.dangling
        zero += tr.zero_length
        for n in tr.notes:
            if n.channel == DRUM_CHANNEL:
                drums += 1
                continue
            groups.setdefault((tr.index, n.channel), Line(tr.name, [])).notes.append((n.pitch, q(n.start), q(n.end)))
    if drums:
        warnings.append(f"dropped {drums} notes on the drum channel")
    if dangling:
        warnings.append(f"{dangling} notes had no note-off and were closed at the track end")
    return finish_piece(list(groups.values()), meter, tpq, warnings, {"zeroLength": zero})
