"""Compare engine arms with Bach on the held-out test.

Reads the CSVs that `heldout` writes (<prefix>-bach.csv, <prefix>-engine.csv)
for each arm and split, and prints Markdown tables: pooled dissonance per bar
by voice count, and per-subject agreement with Bach.

    python scripts/compare_arms.py --split dev runs/arm-dev-soft runs/arm-dev-hard \
        --split test runs/arm-test-soft runs/arm-test-hard

The arm's name is the last "-"-separated part of its prefix.
"""
from __future__ import annotations

import argparse
import csv
import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fugue_research.rates import DISSONANCE_KINDS  # noqa: E402

KINDS = ["suspension", "ornamentedSuspension", "retardation", "passingTone", "neighbourTone", "chordalSeventh"]
DISSONANCE = DISSONANCE_KINDS
SHOWN = ["suspension", "passingTone", "retardation", "unexplainedDissonance"]


def read(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if not r.get("error")]


def source(r: dict) -> str:
    i = r["id"].rfind("-engine-s")
    return r["id"][:i] if i >= 0 else r["id"]


def pooled(rows: list[dict], kinds: list[str]) -> float:
    bars = sum(float(r["bars"]) for r in rows)
    return sum(float(r["n_" + k]) for r in rows for k in kinds) / bars if bars else 0.0


def by_source(rows: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(source(r), []).append(r)
    return out


def corr(xs: list[float], ys: list[float]) -> float:
    if len(xs) < 3 or statistics.pstdev(xs) == 0 or statistics.pstdev(ys) == 0:
        return float("nan")
    return statistics.correlation(xs, ys)


def compare(splits: list[tuple[str, list[str]]]) -> str:
    out = []
    for split, prefixes in splits:
        bach = read(prefixes[0] + "-bach.csv")
        arms = {p.rsplit("-", 1)[-1]: read(p + "-engine.csv") for p in prefixes}
        voices = sorted({r["voices"] for r in bach}, key=int)
        out += [f"## {split}", "", "Pooled per bar (engine arms / Bach). `total` sums every dissonance kind.", ""]
        head = ["voices", "subjects", "kind"] + list(arms) + ["Bach"]
        out += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        for nv in voices:
            b = [r for r in bach if r["voices"] == nv]
            for kind, ks in [("total", DISSONANCE)] + [(k, [k]) for k in SHOWN]:
                cells = [f"{pooled([r for r in rows if r['voices'] == nv], ks):.2f}" for rows in arms.values()]
                out.append(f"| {nv} | {len(b)} | {kind} | " + " | ".join(cells) + f" | {pooled(b, ks):.2f} |")
        out += ["", "Per subject (total dissonance per bar, seeds pooled):", ""]
        head = ["voices", "arm", "above Bach", "median diff", "mean abs diff", "correlation", "kind-profile loss"]
        out += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        for nv in voices:
            bs = {source(r): pooled([r], DISSONANCE) for r in bach if r["voices"] == nv}
            bk = {k: pooled([r for r in bach if r["voices"] == nv], [k]) for k in KINDS}
            bt = pooled([r for r in bach if r["voices"] == nv], DISSONANCE)
            for arm, rows in arms.items():
                rows = [r for r in rows if r["voices"] == nv]
                es = {s: pooled(rs, DISSONANCE) for s, rs in by_source(rows).items() if s in bs}
                ids = sorted(es)
                d = [es[i] - bs[i] for i in ids]
                if not d:
                    out.append(f"| {nv} | {arm} | — | — | — | — | — |")
                    continue
                loss = sum((pooled(rows, [k]) - bk[k]) ** 2 for k in KINDS) + (pooled(rows, DISSONANCE) - bt) ** 2
                out.append(f"| {nv} | {arm} | {sum(1 for x in d if x > 0)} of {len(d)} | {statistics.median(d):+.2f} | "
                           f"{statistics.mean(abs(x) for x in d):.2f} | {corr([es[i] for i in ids], [bs[i] for i in ids]):.2f} | {loss:.3f} |")
        out.append("")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", nargs="+", action="append", required=True, metavar="NAME_THEN_PREFIXES")
    a = ap.parse_args()
    print(compare([(s[0], s[1:]) for s in a.split]))


if __name__ == "__main__":
    main()
