"""Bootstrap intervals for the controllability table (per-subject agreement with Bach).

For each split, voice count and arm: Pearson's r between the arm's level and
Bach's, subject by subject (seeds pooled), and the mean absolute gap per bar,
each with a 95% percentile interval from resampling subjects with replacement.
Also the paired gain in r over the untargeted arm (same resampled subjects).
Writes a per-subject CSV (target, achieved, Bach) for the figure.

    python scripts/controllability_ci.py --out results/controllability
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import statistics
import sys

sys.path.insert(0, os.path.dirname(__file__))
from compare_arms import DISSONANCE, by_source, pooled, read, source  # noqa: E402

ARMS = ["soft", "tgtrest", "tgtexpo"]
SPLITS = ["dev", "test"]


def corr(x, y):
    if len(x) < 3:
        return math.nan
    sx, sy = statistics.pstdev(x), statistics.pstdev(y)
    if sx == 0 or sy == 0:
        return math.nan
    return statistics.correlation(x, y)


def interval(vals, lo=2.5, hi=97.5):
    v = sorted(x for x in vals if not math.isnan(x))
    if not v:
        return (math.nan, math.nan)
    q = lambda p: v[min(len(v) - 1, max(0, int(round(p / 100 * (len(v) - 1)))))]
    return (q(lo), q(hi))


def targets(path):
    out = {}
    if not os.path.exists(path):
        return out
    for l in open(path, encoding="utf-8"):
        d = json.loads(l)
        t = d["request"]["settings"].get("targetDissonance")
        if t is not None:
            out.setdefault(d["id"], t)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=os.path.join(os.path.dirname(__file__), "..", "runs"))
    ap.add_argument("--boot", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=20261123)
    ap.add_argument("--out", required=True, help="prefix: writes <out>.json, <out>.md, <out>-subjects.csv")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    results, subj_rows = [], []
    md = ["| split | voices | arm | subjects | r [95% CI] | gain in r over no target [95% CI] | mean gap per bar [95% CI] |",
          "|---|---|---|---|---|---|---|"]
    for split in SPLITS:
        bach = read(os.path.join(a.runs, f"arm-{split}-soft-bach.csv"))
        arms = {arm: read(os.path.join(a.runs, f"arm-{split}-{arm}-engine.csv")) for arm in ARMS}
        tg = {arm: targets(os.path.join(a.runs, f"arm-{split}-{arm}-requests.jsonl")) for arm in ARMS}
        for nv in ("3", "4"):
            bs = {source(r): pooled([r], DISSONANCE) for r in bach if r["voices"] == nv}
            lv = {arm: {s: pooled(rs, DISSONANCE) for s, rs in by_source([r for r in rows if r["voices"] == nv]).items() if s in bs}
                  for arm, rows in arms.items()}
            ids = sorted(set(bs).intersection(*[set(v) for v in lv.values()]))
            for i in ids:
                subj_rows.append({"split": split, "voices": nv, "subject": i, "bach": round(bs[i], 4),
                                  **{f"{arm}": round(lv[arm][i], 4) for arm in ARMS},
                                  **{f"target_{arm}": tg[arm].get(i, "") for arm in ARMS if arm != "soft"}})
            boots = {arm: {"r": [], "gap": [], "gain": []} for arm in ARMS}
            for _ in range(a.boot):
                s = [rng.choice(ids) for _ in ids]
                b = [bs[i] for i in s]
                r0 = corr([lv["soft"][i] for i in s], b)
                for arm in ARMS:
                    e = [lv[arm][i] for i in s]
                    r = corr(e, b)
                    boots[arm]["r"].append(r)
                    boots[arm]["gap"].append(statistics.mean(abs(x - y) for x, y in zip(e, b)))
                    boots[arm]["gain"].append(r - r0)
            b = [bs[i] for i in ids]
            r0 = corr([lv["soft"][i] for i in ids], b)
            for arm in ARMS:
                e = [lv[arm][i] for i in ids]
                r, gap = corr(e, b), statistics.mean(abs(x - y) for x, y in zip(e, b))
                rec = {"split": split, "voices": int(nv), "arm": arm, "subjects": len(ids),
                       "r": r, "r_ci": interval(boots[arm]["r"]), "gap": gap, "gap_ci": interval(boots[arm]["gap"]),
                       "gain": r - r0, "gain_ci": interval(boots[arm]["gain"]),
                       "gain_above_zero": sum(g > 0 for g in boots[arm]["gain"] if not math.isnan(g)) / max(1, sum(not math.isnan(g) for g in boots[arm]["gain"]))}
                results.append(rec)
                f = lambda x: f"{x:.2f}"
                gain = "—" if arm == "soft" else f"{rec['gain']:+.2f} [{rec['gain_ci'][0]:+.2f}, {rec['gain_ci'][1]:+.2f}]"
                md.append(f"| {split} | {nv} | {arm} | {len(ids)} | {f(r)} [{f(rec['r_ci'][0])}, {f(rec['r_ci'][1])}] | {gain} | "
                          f"{f(gap)} [{f(rec['gap_ci'][0])}, {f(rec['gap_ci'][1])}] |")
    with open(a.out + ".json", "w", encoding="utf-8") as fh:
        json.dump({"options": {"boot": a.boot, "seed": a.seed, "interval": "percentile 2.5-97.5, subjects resampled",
                               "measure": "total strong-beat dissonance per bar over the exposition, seeds pooled; beat = the meter's beat, bars = none, suspensions on, classified"},
                   "results": results}, fh, indent=1)
    with open(a.out + "-subjects.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(subj_rows[0]))
        w.writeheader()
        w.writerows(subj_rows)
    with open(a.out + ".md", "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
