"""A small ABC subset: write a voice (to show a subject to a language model), read a multi-voice reply.

Reading supports what a fugue exposition needs: header and inline fields (K: L: M: V:), notes with
accidentals (^ ^^ _ __ =) and octave marks (' ,), lengths (2, /2, /, //, 3/2), rests (z x Z), ties (-),
bar lines, tuplets ((3, (3:2:3), broken rhythm (> <), and it skips chord symbols, decorations, slurs and
grace notes. It refuses what would change the timing or make a voice polyphonic (chords, repeat signs)
instead of guessing. Accidentals last to the end of the bar, per letter and octave.
"""
from __future__ import annotations

import re
from fractions import Fraction

LETTERS = "CDEFGAB"
NATURAL = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
SHARP_ORDER = "FCGDAEB"
LETTER_FIFTHS = {"F": -1, "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5}
MAJOR_NAMES = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
MINOR_NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "G#", "A", "Bb", "B"]
ACC_TEXT = {2: "^^", 1: "^", 0: "=", -1: "_", -2: "__"}


class AbcError(ValueError):
    pass


def key_name(key: dict) -> str:
    t = key["tonic"] % 12
    return MINOR_NAMES[t] + "m" if key.get("mode") == "minor" else MAJOR_NAMES[t]


def key_fifths(name: str) -> int:
    m = re.fullmatch(r"\s*([A-Ga-g])([#b]?)\s*(maj|major|ion|ionian|min|minor|aeo|aeolian|m)?\b.*", name, re.I)
    if not m:
        raise AbcError(f"key {name!r}")
    f = LETTER_FIFTHS[m.group(1).upper()] + (7 if m.group(2) == "#" else -7 if m.group(2) == "b" else 0)
    if (m.group(3) or "").lower() in ("m", "min", "minor", "aeo", "aeolian"):
        f -= 3
    return f


def signature(fifths: int) -> dict[str, int]:
    acc = {l: 0 for l in LETTERS}
    order = SHARP_ORDER if fifths >= 0 else SHARP_ORDER[::-1]
    for i in range(abs(fifths)):
        acc[order[i % 7]] += 1 if fifths > 0 else -1
    return acc


def spell(pitch: int, sig: dict[str, int], prefer_up: bool) -> tuple[str, int, int]:
    """(letter, accidental, octave) for a MIDI pitch: in the key if possible, else one step from the signature."""
    pc = pitch % 12
    for l in LETTERS:
        if (NATURAL[l] + sig[l]) % 12 == pc:
            acc = sig[l]
            break
    else:
        opts = []
        for delta in ((1, -1) if prefer_up else (-1, 1)):
            for l in LETTERS:
                a = sig[l] + delta
                if abs(a) <= 2 and (NATURAL[l] + a) % 12 == pc:
                    opts.append((l, a))
        l, acc = opts[0]
    nat = pitch - acc  # the letter's own MIDI pitch
    return l, acc, nat // 12 - 1


def note_text(letter: str, octave: int) -> str:
    if octave >= 5:
        return letter.lower() + "'" * (octave - 5)
    return letter + "," * (4 - octave)


def length_text(f: Fraction) -> str:
    if f == 1:
        return ""
    if f.denominator == 1:
        return str(f.numerator)
    return ("" if f.numerator == 1 else str(f.numerator)) + "/" + str(f.denominator)


def write_voice(notes: list[dict], bar: int, unit: int, fifths: int, prefer_up: bool) -> str:
    """One voice as ABC body text. Ticks: `bar` per bar, `unit` per L: length. Gaps become rests;
    notes crossing a bar line are split and tied."""
    sig = signature(fifths)
    out: list[str] = []
    state: dict[tuple[str, int], int] = {}
    t = 0
    events: list[tuple[int | None, int, int]] = []
    for n in sorted(notes, key=lambda n: n["start"]):
        if n["start"] > t:
            events.append((None, t, n["start"] - t))
        events.append((n["pitch"], n["start"], n["dur"]))
        t = n["start"] + n["dur"]
    t = 0
    for pitch, start, d in events:
        t = start
        while d > 0:
            piece = min(d, bar - t % bar)
            ln = length_text(Fraction(piece, unit))
            if pitch is None:
                out.append("z" + ln)
            else:
                l, acc, octv = spell(pitch, sig, prefer_up)
                eff = state.get((l, octv), sig[l])
                out.append(("" if eff == acc else ACC_TEXT[acc]) + note_text(l, octv) + ln + ("-" if d > piece else ""))
                state[(l, octv)] = acc
            t += piece
            d -= piece
            if t % bar == 0:
                out.append("|")
                state.clear()
    return " ".join(out)


TOKEN = re.compile(r"""
 (?P<ws>\s+|\\|`)
|(?P<vfield>\[V:\s*(?P<vid>[^\]\s]+)[^\]]*\])
|(?P<field>\[(?P<fk>[KLMQPIN]):(?P<fv>[^\]]*)\])
|(?P<chord>\[[^\]|]*[A-Ga-g][^\]|]*\])
|(?P<rep>:\||\|:|::|\[\d|\|\d)
|(?P<bar>\|\]|\[\||\|\||\|)
|(?P<annot>"[^"]*"|![^!]*!|\+[^+]*\+)
|(?P<tuplet>\((?P<tp>\d)(?::(?P<tq>\d*))?(?::(?P<tr>\d*))?)
|(?P<slur>[()])
|(?P<deco>[.~HLMOPSTuv])
|(?P<broken>[<>]+)
|(?P<note>(?P<acc>\^\^|\^|__|_|=)?(?P<letter>[A-Ga-g])(?P<oct>[',]*)(?P<len>\d*(?:/+\d*)?)(?P<tie>-?))
|(?P<rest>[zx](?P<rlen>\d*(?:/+\d*)?))
|(?P<mrest>Z(?P<mlen>\d*))
|(?P<grace>\{[^}]*\})
""", re.X)


def parse_length(s: str) -> Fraction:
    m = re.fullmatch(r"(\d*)(/*)(\d*)", s)
    num = int(m.group(1)) if m.group(1) else 1
    slashes = len(m.group(2))
    if not slashes:
        return Fraction(num)
    den = int(m.group(3)) if m.group(3) else 2 ** slashes
    return Fraction(num, den)


def parse_meter(s: str) -> Fraction:
    s = s.strip()
    if s in ("C", "C|"):
        return Fraction(1)
    m = re.fullmatch(r"(\d+)\s*/\s*(\d+)", s)
    if not m:
        raise AbcError(f"meter {s!r}")
    return Fraction(int(m.group(1)), int(m.group(2)))


class _Voice:
    def __init__(self) -> None:
        self.t = Fraction(0)  # whole notes
        self.notes: list[list] = []  # [pitch, start, dur] in whole notes
        self.state: dict[tuple[str, int], int] = {}
        self.tie = False
        self.tuplet: tuple[Fraction, int] | None = None
        self.broken = Fraction(1)
        self.last: list | None = None  # last note or rest [pitch|None, start, dur]


def extract(text: str) -> str:
    """The ABC in a reply: the last fenced block if there is one (a reply may show drafts first), else the whole text."""
    blocks = re.findall(r"```[a-zA-Z]*\n(.*?)```", text, re.S)
    return blocks[-1] if blocks else text


def parse(text: str, ticks_per_quarter: int = 48) -> dict:
    """{"voices": [[{pitch, start, dur}]...], "ids": [...], "meter": "4/4", "fifths": n}. Voices with
    numeric ids are sorted by number (V:1 first), others in order of appearance."""
    unit = Fraction(1, 8)
    meter, meter_text = Fraction(1), "4/4"
    fifths = 0
    voices: dict[str, _Voice] = {}
    order: list[str] = []
    cur = None

    def voice(vid: str) -> _Voice:
        if vid not in voices:
            voices[vid] = _Voice()
            order.append(vid)
        return voices[vid]

    def add(v: _Voice, pitch: int | None, length: Fraction) -> None:
        d = length * unit * v.broken
        v.broken = Fraction(1)
        if v.tuplet:
            ratio, left = v.tuplet
            d *= ratio
            v.tuplet = (ratio, left - 1) if left > 1 else None
        if pitch is not None and v.tie and v.last and v.last[0] == pitch and v.last[1] + v.last[2] == v.t:
            v.last[2] += d
        else:
            ev = [pitch, v.t, d]
            if pitch is not None:
                v.notes.append(ev)
            v.last = ev
        v.tie = False
        v.t += d

    for raw in text.splitlines():
        line = re.sub(r"(?<!\\)%.*", "", raw).rstrip()
        if not line.strip():
            continue
        fm = re.match(r"^([A-Za-z]):(.*)$", line)
        if fm and not re.match(r"^[A-Ga-gzxZ]:", line) or (fm and fm.group(1) in "KLMV"):
            k, val = fm.group(1), fm.group(2).strip()
            if k == "K":
                fifths = key_fifths(val) if val and not val.lower().startswith("none") else 0
            elif k == "L":
                unit = parse_length(val)
            elif k == "M":
                meter, meter_text = parse_meter(val), val
            elif k == "V":
                cur = val.split()[0] if val else "1"
                voice(cur)
            continue
        if cur is None:
            cur = "1"
        v = voice(cur)
        pos = 0
        while pos < len(line):
            m = TOKEN.match(line, pos)
            if not m:
                raise AbcError(f"unexpected {line[pos]!r} in {line.strip()[:40]!r}")
            pos = m.end()
            g = m.lastgroup
            if g == "vfield":
                cur = m.group("vid")
                v = voice(cur)
            elif g == "field":
                k, val = m.group("fk"), m.group("fv").strip()
                if k == "K":
                    fifths = key_fifths(val)
                elif k == "L":
                    unit = parse_length(val)
                elif k == "M":
                    meter, meter_text = parse_meter(val), val
            elif g == "chord":
                raise AbcError("chord in a voice")
            elif g == "rep":
                raise AbcError("repeat signs")
            elif g == "bar":
                v.state.clear()
            elif g == "tuplet":
                p = int(m.group("tp"))
                q = int(m.group("tq")) if m.group("tq") else {2: 3, 3: 2, 4: 3, 6: 2, 8: 3}.get(p, 2)
                r = int(m.group("tr")) if m.group("tr") else p
                v.tuplet = (Fraction(q, p), r)
            elif g == "broken":
                n = len(m.group("broken"))
                short = Fraction(1, 2 ** n)
                if v.last is None:
                    raise AbcError("broken rhythm with no note before it")
                first, second = (2 - short, short) if m.group("broken")[0] == ">" else (short, 2 - short)
                extra = v.last[2] * (first - 1)
                v.last[2] += extra
                v.t += extra
                v.broken = second
            elif g == "note":
                letter = m.group("letter")
                octv = (4 if letter.isupper() else 5) + m.group("oct").count("'") - m.group("oct").count(",")
                L = letter.upper()
                key = (L, octv)
                if m.group("acc"):
                    acc = {"^^": 2, "^": 1, "=": 0, "_": -1, "__": -2}[m.group("acc")]
                    v.state[key] = acc
                else:
                    acc = v.state.get(key, signature(fifths)[L])
                tie = bool(m.group("tie"))
                add(v, NATURAL[L] + acc + 12 * (octv + 1), parse_length(m.group("len")))
                v.tie = tie
            elif g == "rest":
                add(v, None, parse_length(m.group("rlen")))
            elif g == "mrest":
                bars = int(m.group("mlen") or 1)
                v.last = [None, v.t, meter * bars]
                v.t += meter * bars
    ids = sorted(order, key=int) if order and all(i.isdigit() for i in order) else order
    out = []
    for vid in ids:
        line = []
        for pitch, start, dur in voices[vid].notes:
            s, d = start * 4 * ticks_per_quarter, dur * 4 * ticks_per_quarter
            if s.denominator != 1 or d.denominator != 1:
                raise AbcError(f"voice {vid}: note at {float(start * 4):g} quarters is off a {ticks_per_quarter}-tick grid")
            line.append({"pitch": pitch, "start": int(s), "dur": int(d)})
        out.append(line)
    return {"voices": out, "ids": ids, "meter": meter_text, "fifths": fifths,
            "lengths": [voices[i].t * 4 * ticks_per_quarter for i in ids]}
