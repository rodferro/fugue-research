"""Does the subject predict how dissonant Bach's exposition is?

Features are computed from the subject alone, as the engine receives it
(the saved heldout requests), and compared with the dissonance per bar of
Bach's exposition (the heldout -bach.csv). Within each voice count the
target is centred, since 4-voice expositions are denser anyway.

    python scripts/subject_features.py --split dev runs/arm-dev-soft --split test runs/arm-test-soft

Fit on the first split only; later splits are only scored.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from compare_arms import DISSONANCE, by_source, pooled, read, source  # noqa: E402
from fugue_research.voices import meter_for  # noqa: E402

MAJOR = {0, 2, 4, 5, 7, 9, 11}
MINOR = {0, 2, 3, 5, 7, 8, 10, 11, 9}  # natural + harmonic + melodic degrees


def features(req: dict) -> dict[str, float]:
    s = req["settings"]
    tq = s["ticksPerQuarter"]
    num, den = (int(x) for x in s["meter"].split("/"))
    mt = meter_for(num, den, tq)
    beat, bar = mt.beat_ticks, mt.beat_ticks * mt.beats_per_bar
    notes = req["subject"]
    start, end = notes[0]["start"], notes[-1]["start"] + notes[-1]["dur"]
    beats = (end - start) / beat
    key = s.get("key") or {"tonic": 0, "mode": "major"}
    scale = MINOR if key.get("mode") == "minor" else MAJOR
    ints = [b["pitch"] - a["pitch"] for a, b in zip(notes, notes[1:])]
    crosses = sum(1 for n in notes if (n["start"] // beat) != ((n["start"] + n["dur"] - 1) // beat) and n["start"] % beat)
    held = sum(1 for n in notes if n["start"] % beat == 0 and n["dur"] > beat)  # starts on a beat, lasts past it
    short = sum(1 for n in notes if n["dur"] < beat / 2)
    return {
        "beats": beats,
        "notesPerBeat": len(notes) / beats,
        "syncopated": crosses / len(notes),          # starts off the beat and is held across one
        "heldOverBeat": held / len(notes),
        "longShare": sum(n["dur"] for n in notes if n["dur"] >= beat) / (end - start),
        "shortShare": short / len(notes),
        "chromatic": sum(1 for n in notes if (n["pitch"] - key["tonic"]) % 12 not in scale) / len(notes),
        "semitones": sum(1 for i in ints if abs(i) == 1) / max(1, len(ints)),
        "leaps": sum(1 for i in ints if abs(i) > 2) / max(1, len(ints)),
        "meanInterval": statistics.mean(abs(i) for i in ints) if ints else 0.0,
        "range": max(n["pitch"] for n in notes) - min(n["pitch"] for n in notes),
        "compound": 1.0 if den == 8 and num % 3 == 0 else 0.0,
        "upbeat": 1.0 if notes[0]["start"] % bar else 0.0,
    }


def load(prefix: str) -> list[dict]:
    reqs = {}
    with open(prefix + "-requests.jsonl", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            reqs.setdefault(r["id"], r["request"])
    bach = {source(r): r for r in read(prefix + "-bach.csv")}
    eng = by_source(read(prefix + "-engine.csv"))
    out = []
    for pid, req in reqs.items():
        if pid not in bach:
            continue
        b = bach[pid]
        out.append({"id": pid, "voices": int(b["voices"]), "f": features(req),
                    "bach": pooled([b], DISSONANCE), "bachSusp": pooled([b], ["suspension", "ornamentedSuspension"]),
                    "engine": pooled(eng[pid], DISSONANCE) if pid in eng else None})
    return out


def centred(rows: list[dict], key: str) -> list[float]:
    means = {nv: statistics.mean(r[key] for r in rows if r["voices"] == nv) for nv in {r["voices"] for r in rows}}
    return [r[key] - means[r["voices"]] for r in rows]


def rank(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(x: list[float], y: list[float]) -> float:
    if statistics.pstdev(x) == 0 or statistics.pstdev(y) == 0:
        return float("nan")
    return statistics.correlation(rank(x), rank(y))


def fit_linear(xs: list[list[float]], y: list[float], lam: float = 1.0) -> list[float]:
    """Ridge regression on standardized columns (normal equations, Gauss-Jordan)."""
    n, k = len(xs), len(xs[0])
    a = [[sum(xs[r][i] * xs[r][j] for r in range(n)) + (lam if i == j else 0) for j in range(k)] for i in range(k)]
    b = [sum(xs[r][i] * y[r] for r in range(n)) for i in range(k)]
    for c in range(k):
        p = max(range(c, k), key=lambda r: abs(a[r][c]))
        a[c], a[p], b[c], b[p] = a[p], a[c], b[p], b[c]
        for r in range(k):
            if r != c and a[c][c]:
                m = a[r][c] / a[c][c]
                a[r] = [x - m * y_ for x, y_ in zip(a[r], a[c])]
                b[r] -= m * b[c]
    return [b[i] / a[i][i] for i in range(k)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", nargs=2, action="append", required=True, metavar="NAME_PREFIX")
    ap.add_argument("--top", type=int, default=2, help="features in the fitted model, chosen on the first split")
    a = ap.parse_args()
    splits = [(name, load(prefix)) for name, prefix in a.split]
    name0, dev = splits[0]
    names = list(dev[0]["f"])
    y = centred(dev, "bach")
    print(f"## Spearman with Bach's exposition dissonance per bar, centred within voice count ({name0}, {len(dev)} subjects)\n")
    print("| feature | bach total | bach suspensions | engine total |")
    print("|---|---|---|---|")
    ys, ye = centred(dev, "bachSusp"), centred([r for r in dev if r["engine"] is not None], "engine")
    rs = {}
    for f in names:
        x = [r["f"][f] for r in dev]
        xe = [r["f"][f] for r in dev if r["engine"] is not None]
        rs[f] = spearman(x, y)
        print(f"| {f} | {rs[f]:+.2f} | {spearman(x, ys):+.2f} | {spearman(xe, ye):+.2f} |")
    both = [r for r in dev if r["engine"] is not None]  # centre both sides on the same subjects
    print(f"\nengine vs Bach per subject (centred, {len(both)} subjects): {spearman(centred(both, 'engine'), centred(both, 'bach')):+.2f}")

    def select(rows: list[dict], ys: list[float]) -> tuple[list[str], dict, dict]:
        r = {f: spearman([x["f"][f] for x in rows], ys) for f in names}
        top = sorted(names, key=lambda f: -abs(r[f]) if r[f] == r[f] else 0)[: a.top]
        mu = {f: statistics.mean(x["f"][f] for x in rows) for f in top}
        sd = {f: statistics.pstdev([x["f"][f] for x in rows]) or 1.0 for f in top}
        return top, mu, sd

    def zs(row: dict, top: list[str], mu: dict, sd: dict) -> list[float]:
        return [(row["f"][f] - mu[f]) / sd[f] for f in top]

    # Leave-one-out with the whole procedure inside the loop: centring, feature choice, scaling and fit
    # see only the other subjects.
    loo = []
    for i in range(len(dev)):
        rest = [r for j, r in enumerate(dev) if j != i]
        yr = centred(rest, "bach")
        top_i, mu_i, sd_i = select(rest, yr)
        w_i = fit_linear([zs(r, top_i, mu_i, sd_i) for r in rest], yr)
        loo.append(sum(wi * xi for wi, xi in zip(w_i, zs(dev[i], top_i, mu_i, sd_i))))
    top, mu, sd = select(dev, y)
    w = fit_linear([zs(r, top, mu, sd) for r in dev], y)
    z = lambda r: zs(r, top, mu, sd)  # noqa: E731
    print(f"\nmodel on {top}: weights {[round(x, 3) for x in w]}; leave-one-out Spearman on {name0} "
          f"(features re-chosen in each fold): {spearman(loo, y):+.2f}")
    for name, rows in splits[1:]:
        yt = centred(rows, "bach")
        pred = [sum(wi * xi for wi, xi in zip(w, z(r))) for r in rows]
        print(f"held-out {name} ({len(rows)} subjects): Spearman {spearman(pred, yt):+.2f}; per feature: "
              + ", ".join(f"{f} {spearman([r['f'][f] for r in rows], yt):+.2f}" for f in top))


if __name__ == "__main__":
    main()
