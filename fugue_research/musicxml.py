"""Minimal MusicXML reader (score-partwise; .mxl, .musicxml, .xml), standard library only.

Built for corpora like MCMA, where each part is one contrapuntal voice:

- one line per part, in sounding pitch (<transpose> is applied);
- tied notes are merged into one note;
- inside a chord only the first (main) note is kept;
- <voice> numbers are decided per measure, because editors renumber them
  freely: a measure with one voice keeps it whatever its number, and in a
  measure with several, only the part's dominant voice (most notes overall)
  is kept. Chord notes and dropped voices are counted in the stats;
- grace notes and cue notes are skipped;
- a pickup bar (an implicit first measure) is shifted so that the first full
  measure starts on a bar line of the grid;
- repeats are not unfolded (the score is read once, as written).
"""
from __future__ import annotations

import posixpath
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from fractions import Fraction

from .voices import DEFAULT_TPQ, Line, Piece, finish_piece, meter_from_signatures

STEPS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


class MusicXmlError(ValueError):
    pass


def load_root(path: str) -> ET.Element:
    try:
        if path.lower().endswith(".mxl"):
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
                rootfile = None
                if "META-INF/container.xml" in names:
                    rf = ET.fromstring(z.read("META-INF/container.xml")).find(".//rootfile")
                    rootfile = rf.get("full-path") if rf is not None else None
                if not rootfile:
                    rootfile = next((n for n in names if n.lower().endswith((".xml", ".musicxml")) and not n.startswith("META-INF/")), None)
                if not rootfile:
                    raise MusicXmlError("no score inside the .mxl archive")
                return ET.fromstring(z.read(posixpath.normpath(rootfile)))
        return ET.parse(path).getroot()
    except (zipfile.BadZipFile, ET.ParseError, KeyError) as e:
        raise MusicXmlError(f"cannot read {path}: {e}") from e


def _num(text: str | None, what: str) -> Fraction:
    if text is None:
        raise MusicXmlError(f"missing {what}")
    try:
        return Fraction(text.strip())
    except ValueError as e:
        raise MusicXmlError(f"bad {what}: {text!r}") from e


def _beats(text: str | None) -> int:
    # Composite signatures such as "3+2" are summed.
    try:
        return sum(int(x) for x in (text or "").split("+"))
    except ValueError as e:
        raise MusicXmlError(f"unsupported time signature beats {text!r}") from e


def read_musicxml(root: ET.Element, tpq: int = DEFAULT_TPQ) -> Piece:
    if root.tag == "score-timewise":
        raise MusicXmlError("score-timewise MusicXML is not supported")
    if root.tag != "score-partwise":
        raise MusicXmlError(f"not a MusicXML score (root <{root.tag}>)")
    names = {sp.get("id"): (sp.findtext("part-name") or "").strip() or None for sp in root.iter("score-part")}
    parts = root.findall("part")
    if not parts:
        raise MusicXmlError("score has no parts")

    warnings: list[str] = []
    stats = {"chordNotesDropped": 0, "extraVoiceNotesDropped": 0, "graceNotesSkipped": 0, "tiesMerged": 0}
    sigs: list[tuple[Fraction, int, int]] = []
    measures: list[tuple[bool, Fraction]] = []  # (implicit, start) from the first part
    repeats = 0
    lines: list[Line] = []

    for pi, part in enumerate(parts):
        divisions = Fraction(1)
        transpose = 0
        cursor = Fraction(0)  # start of the current measure, in quarters
        line = Line(names.get(part.get("id")), [])
        # (measure index, voice, pitch, start, end, tie_stop) for every sounding main note
        cands: list[tuple[int, str, int, Fraction, Fraction, bool]] = []
        for mi, measure in enumerate(part.findall("measure")):
            pos = furthest = cursor
            last_start = cursor
            if pi == 0:
                measures.append((measure.get("implicit") == "yes", cursor))
                repeats += len(measure.findall(".//repeat"))
            for el in measure:
                if el.tag == "attributes":
                    if el.findtext("divisions") is not None:
                        divisions = _num(el.findtext("divisions"), "divisions")
                        if divisions <= 0:
                            raise MusicXmlError("divisions must be positive")
                    for t in el.findall("time"):
                        if pi == 0 and t.find("senza-misura") is None and t.findtext("beats") is not None:
                            sigs.append((pos, _beats(t.findtext("beats")), int(_num(t.findtext("beat-type"), "beat-type"))))
                    tr = el.find("transpose")
                    if tr is not None:
                        transpose = int(_num(tr.findtext("chromatic") or "0", "chromatic")) + 12 * int(_num(tr.findtext("octave-change") or "0", "octave-change"))
                elif el.tag in ("backup", "forward"):
                    d = _num(el.findtext("duration"), f"{el.tag} duration") / divisions
                    pos += d if el.tag == "forward" else -d
                    furthest = max(furthest, pos)
                elif el.tag == "note":
                    if el.find("grace") is not None:
                        stats["graceNotesSkipped"] += 1
                        continue
                    chord = el.find("chord") is not None
                    dur = _num(el.findtext("duration"), "note duration") / divisions
                    start = last_start if chord else pos
                    if not chord:
                        last_start = pos
                        pos += dur
                        furthest = max(furthest, pos)
                    p = el.find("pitch")
                    if p is None or el.find("cue") is not None:
                        continue  # rest, unpitched or cue note
                    if chord:
                        stats["chordNotesDropped"] += 1
                        continue
                    if dur <= 0:
                        continue
                    midi = 12 * (int(_num(p.findtext("octave"), "octave")) + 1) + STEPS[(p.findtext("step") or "").strip().upper()]
                    midi += round(float(p.findtext("alter") or 0)) + transpose
                    tie_stop = any(t.get("type") == "stop" for t in el.findall("tie"))
                    cands.append((mi, (el.findtext("voice") or "1").strip(), midi, start, start + dur, tie_stop))
            cursor = furthest
        # Choose voices per measure, then merge ties in time order.
        dominant = Counter(c[1] for c in cands).most_common(1)[0][0] if cands else "1"
        by_measure: dict[int, Counter] = {}
        for c in cands:
            by_measure.setdefault(c[0], Counter())[c[1]] += 1
        keep = {mi: (dominant if dominant in vs else vs.most_common(1)[0][0]) for mi, vs in by_measure.items()}
        chosen = []
        for c in cands:
            if c[1] == keep[c[0]]:
                chosen.append(c)
            else:
                stats["extraVoiceNotesDropped"] += 1
        chosen.sort(key=lambda c: c[3])
        for _, _, midi, start, end, tie_stop in chosen:
            prev = line.notes[-1] if line.notes else None
            if tie_stop and prev and prev[0] == midi and prev[2] == start:
                line.notes[-1] = (midi, prev[1], end)
                stats["tiesMerged"] += 1
            else:
                line.notes.append((midi, start, end))
        lines.append(line)

    meter = meter_from_signatures(sigs, tpq, warnings)
    # Pickup: shift so the first non-implicit measure starts on a bar line.
    bar = Fraction(meter.numerator * 4, meter.denominator)
    first_full = next((start for implicit, start in measures if not implicit), Fraction(0))
    shift = (-first_full) % bar
    if shift:
        lines = [Line(l.name, [(p, s + shift, e + shift) for p, s, e in l.notes]) for l in lines]
        stats["pickupShift"] = float(shift)  # in quarters
    if repeats:
        warnings.append(f"{repeats} repeat sign(s) ignored; the score is read once as written")
    if stats["extraVoiceNotesDropped"]:
        warnings.append(f"dropped {stats['extraVoiceNotesDropped']} notes where a part had two voices at once")
    return finish_piece(lines, meter, tpq, warnings, stats)


def read_musicxml_file(path: str, tpq: int = DEFAULT_TPQ) -> Piece:
    return read_musicxml(load_root(path), tpq)
