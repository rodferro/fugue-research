"""Key plans for the report's interval spelling: from a piece's title, or estimated locally.

The report spells vertical intervals in a key, so augmented and diminished
intervals (C#-F) count as dissonant. A wrong key misspells notes and invents
clashes, so Bach's own chromatic-clash rate (near zero if spelled right) is
the check on whichever plan is used.
"""
from __future__ import annotations

import math
import re

PCS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
# Krumhansl-Kessler key profiles.
MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
MINOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
# Works whose titles don't name a key.
KNOWN_KEYS = {"kunst_der_fuge": {"tonic": 2, "mode": "minor"}}


def key_from_title(title: str, collection: str = "") -> dict | None:
    m = re.search(r"\bin ([A-G])\s*(#|♯|b|♭)?\s+(major|minor)\b", title or "", re.I)
    if m:
        pc = PCS[m.group(1).upper()] + {"#": 1, "♯": 1, "b": -1, "♭": -1}.get(m.group(2) or "", 0)
        return {"tonic": pc % 12, "mode": m.group(3).lower()}
    for name, key in KNOWN_KEYS.items():
        if name in collection:
            return dict(key)
    return None


def _corr(a: list[float], b: list[float]) -> float:
    ma, mb = sum(a) / 12, sum(b) / 12
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return num / den if den else 0.0


def _scores(hist: list[float]) -> list[tuple[float, dict]]:
    out = []
    for tonic in range(12):
        for mode, prof in (("major", MAJOR), ("minor", MINOR)):
            rot = [prof[(pc - tonic) % 12] for pc in range(12)]
            out.append((_corr(hist, rot), {"tonic": tonic, "mode": mode}))
    return out


def local_key_plan(voices: list[list[dict]], bar: int, window_bars: int = 2, stickiness: float = 0.08, home: dict | None = None) -> list[dict]:
    """One key per bar from a duration-weighted pitch-class histogram over a window, as [{start, key}] spans.

    The current key gets a `stickiness` bonus so the plan doesn't flip on a
    single chromatic bar; `home` (e.g. the title key) starts the plan.
    """
    length = max((n["start"] + n["dur"] for v in voices for n in v), default=0)
    bars = max(1, -(-length // bar))
    hists = [[0.0] * 12 for _ in range(bars)]
    for v in voices:
        for n in v:
            s, e = n["start"], n["start"] + n["dur"]
            for b in range(s // bar, min(bars, (e - 1) // bar + 1)):
                overlap = min(e, (b + 1) * bar) - max(s, b * bar)
                if overlap > 0:
                    hists[b][n["pitch"] % 12] += overlap
    spans: list[dict] = []
    current = home
    half = window_bars // 2
    for b in range(bars):
        lo, hi = max(0, b - half), min(bars, b - half + window_bars)
        hist = [sum(h[pc] for h in hists[lo:hi]) for pc in range(12)]
        if not any(hist):
            continue
        best_score, best = max(_scores(hist), key=lambda x: x[0])
        if current is not None:
            cur = next(s for s, k in _scores(hist) if k == current)
            if cur + stickiness >= best_score:
                best = current
        if not spans or spans[-1]["key"] != best:
            spans.append({"start": b * bar, "key": best})
        current = best
    return spans or ([{"start": 0, "key": home}] if home else [])
