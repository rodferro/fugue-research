"""Spot-check the strong-beat dissonances Fugue Lab's report leaves unexplained.

For every `unexplainedDissonance` in a pieces JSONL, look at both notes and
their neighbours and sort the event into the first matching category:
devices the classifier doesn't know yet (retardation, escape tone,
anticipation, pedal, ornamented suspension...), near-misses of known rules
(a rest or a long gap breaks the passing/neighbour pattern), thin textures
(only two pitch classes, so the chordal-seventh rule can't apply), or
"other". Prints category shares, the pieces with most events, and examples.

    python scripts/unexplained.py data/processed/mcma-fugues.jsonl --fugue-lab ../fugue-lab
"""
from __future__ import annotations

import argparse
import bisect
import collections
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fugue_research.ingest import read_pieces  # noqa: E402
from fugue_research.rates import DEFAULT_CLI, RateOptions, build_request, run_cli  # noqa: E402

NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
DISS = {1, 2, 6, 10, 11}


def name(p: int) -> str:
    return f"{NAMES[p % 12]}{p // 12 - 1}"


class Line:
    def __init__(self, notes):
        self.notes = sorted(notes, key=lambda n: n["start"])
        self.starts = [n["start"] for n in self.notes]

    def at(self, t):
        k = bisect.bisect_right(self.starts, t) - 1
        if k >= 0 and self.notes[k]["start"] + self.notes[k]["dur"] > t:
            return k
        return None

    def get(self, k):
        return self.notes[k] if k is not None and 0 <= k < len(self.notes) else None


def end(n):
    return n["start"] + n["dur"]


def categorize(x: Line, y: Line, t: int, beat: int, bar: int, voices_at_t: list[int]) -> str:
    """Category for a dissonance between voice x and y at tick t, trying x as the dissonant note."""
    k = x.at(t)
    n, prev, nxt = x.get(k), x.get(k - 1 if k is not None else None), x.get(k + 1 if k is not None else None)
    o = y.get(y.at(t))
    held = n["start"] < t
    restruck = prev is not None and end(prev) == n["start"] == t and prev["pitch"] == n["pitch"]
    prepared = held or restruck
    step = lambda a, b: 0 < abs(a - b) <= 2
    # Pedal: the other voice is a long note sustained through t (a bar or more), started before.
    if o and o["start"] < t and o["dur"] >= bar:
        return "pedal (other voice holds >= 1 bar)"
    if prepared and nxt and end(n) == nxt["start"] and nxt["pitch"] - n["pitch"] in (1, 2):
        return "retardation (prepared, resolves up)"
    if prepared and nxt:
        after = x.get(k + 2)
        if after and n["pitch"] - after["pitch"] in (1, 2) and after["start"] <= t + 3 * beat:
            return "ornamented suspension (resolves down after another note)"
        if nxt["start"] > t + 2 * beat or end(n) != nxt["start"]:
            return "suspension with late or rest-broken resolution"
        if n["pitch"] - nxt["pitch"] in (1, 2):
            return "suspension shape, but preparation dissonant or other voice still"
        return "prepared, no step resolution"
    if not held and nxt and nxt["pitch"] == n["pitch"] and end(n) == nxt["start"]:
        return "anticipation / repeated note"
    if not held and prev and nxt and end(prev) == n["start"] and end(n) == nxt["start"]:
        a, b = n["pitch"] - prev["pitch"], nxt["pitch"] - n["pitch"]
        if step(n["pitch"], prev["pitch"]) and abs(b) > 2 and (a > 0) != (b > 0):
            return "escape tone (step in, leap out the other way)"
        if step(n["pitch"], prev["pitch"]) and abs(b) > 2:
            return "step in, leap out (same direction)"
        if abs(a) > 2 and abs(b) > 2:
            return "leap in, leap out"
        if abs(a) > 2 and step(n["pitch"], nxt["pitch"]) and (a > 0) == (b > 0):
            return "leap in, step out same direction"
        if a == 0 or b == 0:
            return "repeated note"
    if not held and nxt and end(n) == nxt["start"] and nxt["start"] > t + 2 * beat:
        return "long note, resolution beyond two beats"
    if not held and (prev is None or end(prev) < n["start"] or (nxt is not None and end(n) < nxt["start"])):
        return "rest next to the note (breaks passing/neighbour)"
    return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pieces")
    ap.add_argument("--fugue-lab", default=os.environ.get("FUGUE_LAB", "../fugue-lab"))
    ap.add_argument("--cli", default=DEFAULT_CLI)
    ap.add_argument("--beat", choices=["meter", "quarter"], default="quarter")
    ap.add_argument("--examples", type=int, default=3, help="examples per category")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    pieces = [p for p in read_pieces(a.pieces) if "error" not in p]
    opts = RateOptions(beat=a.beat)
    reqs = [build_request(p, opts)[0] for p in pieces]
    res = run_cli(reqs, os.path.abspath(a.fugue_lab), a.cli)
    cats: dict[str, list[str]] = collections.defaultdict(list)
    by_piece: collections.Counter = collections.Counter()
    intervals: collections.Counter = collections.Counter()
    total = 0
    for p, req, r in zip(pieces, reqs, res):
        lines = [Line(v) for v in req["voices"]]
        bar = req["ticksPerBeat"] * req["beatsPerBar"]
        beat = req["ticksPerBeat"]
        for i in r["issues"]:
            if i["kind"] != "unexplainedDissonance":
                continue
            total += 1
            by_piece[p["id"]] += 1
            t, (vi, vj) = i["tick"], i["voices"]
            sounding = [l.get(l.at(t))["pitch"] for l in lines if l.at(t) is not None]
            pa, pb = lines[vi].get(lines[vi].at(t))["pitch"], lines[vj].get(lines[vj].at(t))["pitch"]
            intervals[abs(pa - pb) % 12] += 1
            cat = categorize(lines[vi], lines[vj], t, beat, bar, sounding) or categorize(lines[vj], lines[vi], t, beat, bar, sounding)
            if not cat:
                cat = "two pitch classes only (seventh rule can't apply)" if len({s % 12 for s in sounding}) < 3 else "other"
            m, rest = divmod(t, bar)
            pick = p.get("stats", {}).get("pickupShift")
            bar_no = m + (0 if pick else 1)
            where = f"{p['id']} bar {bar_no} beat {rest // beat + 1}: voices {vi + 1}/{vj + 1} {name(pa)}-{name(pb)}; sounding {' '.join(name(s) for s in sorted(sounding, reverse=True))}"
            cats[cat].append(where)
    print(f"{total} unexplained strong-beat dissonances in {len(pieces)} pieces\n")
    print("interval classes:", ", ".join(f"{k}: {v}" for k, v in sorted(intervals.items())), "\n")
    rng = random.Random(a.seed)
    for cat, items in sorted(cats.items(), key=lambda kv: -len(kv[1])):
        print(f"{len(items):5d}  {100 * len(items) / total:5.1f}%  {cat}")
        for ex in rng.sample(items, min(a.examples, len(items))):
            print(f"         e.g. {ex}")
    print("\npieces with most events:", ", ".join(f"{k} {v}" for k, v in by_piece.most_common(8)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
