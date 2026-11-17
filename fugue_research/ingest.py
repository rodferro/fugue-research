"""Scan a dataset folder and export voice-separated pieces as JSONL.

Built for MCMA (Multitrack Contrapuntal Music Archive): compressed MusicXML
(.mxl) with one part per voice, and a metadata.csv per collection whose
"Title" column names each piece ("Fugue N.1 in C major, BWV 846",
"Contrapunctus I"). Multitrack MIDI folders work too. Run `scan` first to see
what the filter selects.
"""
from __future__ import annotations

import csv
import json
import os
import re
from collections import Counter
from dataclasses import dataclass

from .musicxml import MusicXmlError, read_musicxml_file
from .smf import MidiError, read_midi_file
from .voices import DEFAULT_TPQ, Piece, extract_piece

MIDI_EXTS = {".mid", ".midi"}
XML_EXTS = {".mxl", ".musicxml", ".xml"}
SCORE_EXTS = MIDI_EXTS | XML_EXTS
# Fugues by title or path ("Fugue N.3 ...", "Contrapunctus I", kunst_der_fuge/),
# minus the Art of Fugue's canons and alternative versions.
DEFAULT_INCLUDE = r"(?i)(fug|contrapunctus)"
DEFAULT_EXCLUDE = r"(?i)(canon|alternative)"


@dataclass
class Found:
    path: str  # relative to the root, with forward slashes
    stem: str
    title: str = ""
    catalog: str = ""


def _is_musicxml(path: str) -> bool:
    if not path.lower().endswith(".xml"):
        return True
    with open(path, "rb") as f:
        head = f.read(4096)
    return b"score-partwise" in head or b"score-timewise" in head


def _metadata(dirpath: str) -> dict[str, dict]:
    path = os.path.join(dirpath, "metadata.csv")
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        return {row["ID"].strip(): row for row in csv.DictReader(f) if row.get("ID")}


def find_scores(root: str) -> list[Found]:
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        meta = _metadata(dirpath)
        for f in sorted(filenames):
            stem, ext = os.path.splitext(f)
            full = os.path.join(dirpath, f)
            if ext.lower() not in SCORE_EXTS or not _is_musicxml(full):
                continue
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            row = meta.get(stem, {})
            out.append(Found(rel, stem, (row.get("Title") or "").strip(), (row.get("Catalog Number") or "").strip()))
    return out


def matches(found: Found, include: str | None, exclude: str | None) -> bool:
    targets = [found.path.rsplit(".", 1)[0], found.title]
    if include and not any(re.search(include, t) for t in targets if t):
        return False
    if exclude and any(re.search(exclude, t) for t in targets if t):
        return False
    return True


def read_score(path: str, tpq: int = DEFAULT_TPQ) -> Piece:
    if os.path.splitext(path)[1].lower() in MIDI_EXTS:
        return extract_piece(read_midi_file(path), tpq)
    return read_musicxml_file(path, tpq)


def scan(root: str, include: str | None = DEFAULT_INCLUDE, exclude: str | None = DEFAULT_EXCLUDE, show: int = 15) -> str:
    """Human-readable overview: file types, folders, and which scores the filter selects."""
    exts: Counter[str] = Counter()
    for _, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for f in filenames:
            if not f.startswith("."):
                exts[os.path.splitext(f)[1].lower() or "(none)"] += 1
    found = find_scores(root)
    folders = Counter(f.path.rsplit("/", 1)[0] if "/" in f.path else "." for f in found)
    picked = [f for f in found if matches(f, include, exclude)]
    picked_folders = Counter(f.path.rsplit("/", 1)[0] if "/" in f.path else "." for f in picked)
    label = lambda f: f"{f.path}" + (f"  ({f.title})" if f.title else "")
    lines = [f"root: {root}", "file types: " + ", ".join(f"{e} {n}" for e, n in exts.most_common()), "", "scores per folder (selected / all):"]
    lines += [f"  {picked_folders.get(d, 0):4d} / {n:<4d} {d}" for d, n in sorted(folders.items())]
    lines += ["", f"filter include={include!r} exclude={exclude!r}: {len(picked)} of {len(found)} scores"]
    lines += [f"  + {label(f)}" for f in picked[:show]]
    if len(picked) > show:
        lines.append(f"  ... {len(picked) - show} more")
    skipped = [f for f in found if f not in picked]
    lines += [f"  - {label(f)}" for f in skipped[: min(show, 8)]]
    if len(skipped) > min(show, 8):
        lines.append(f"  ... {len(skipped) - min(show, 8)} more not selected")
    return "\n".join(lines)


def ingest(root: str, out_path: str, include: str | None = DEFAULT_INCLUDE, exclude: str | None = DEFAULT_EXCLUDE, tpq: int = DEFAULT_TPQ) -> dict:
    """Write one JSON line per selected piece. Returns counts; failed files get an "error" line."""
    found = [f for f in find_scores(root) if matches(f, include, exclude)]
    ok = failed = 0
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as out:
        for f in found:
            rec: dict = {"id": f.stem, "path": f.path, "collection": f.path.rsplit("/", 1)[0] if "/" in f.path else "", "title": f.title, "catalog": f.catalog}
            try:
                piece = read_score(os.path.join(root, f.path), tpq)
                if len(piece.voices) < 2:
                    raise ValueError(f"only {len(piece.voices)} voice(s) with notes")
                m = piece.meter
                rec.update(
                    {
                        "ticksPerQuarter": piece.tpq,
                        "meter": {"numerator": m.numerator, "denominator": m.denominator, "beatTicks": m.beat_ticks, "beatsPerBar": m.beats_per_bar, "changes": m.changes},
                        "length": piece.length,
                        "voiceNames": piece.voice_names,
                        "voices": piece.voices,
                        "stats": piece.stats,
                        "warnings": piece.warnings,
                    }
                )
                ok += 1
            except (MidiError, MusicXmlError, ValueError, OSError) as e:
                rec["error"] = str(e)
                failed += 1
            out.write(json.dumps(rec) + "\n")
    return {"selected": len(found), "ok": ok, "failed": failed}


def read_pieces(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
