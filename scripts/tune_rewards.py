"""Tune the engine's dissonance rewards on the development split of the held-out test.

Coordinate search: one reward at a time, a few values, keeping the value
whose generated expositions land closest to Bach's on the development set
(squared error over the rewarded kinds plus total dissonance, per bar).
Results are appended to a JSONL log so the search can be resumed.

    python scripts/tune_rewards.py --voices 3 --log results/tuning-3v.jsonl
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fugue_research.heldout import run  # noqa: E402

KINDS = ["suspension", "ornamentedSuspension", "retardation", "passingTone", "neighbourTone", "chordalSeventh"]
DISSONANCE = KINDS + ["appoggiatura", "escapeTone", "anticipation", "pedalPoint", "chromaticClash", "unexplainedDissonance"]
START = {  # TEXTURE_REWARDS in fugue-lab/src/engine/fugue.ts
    3: {"suspension": 4, "ornamentedSuspension": 5.7, "retardation": 0.6, "passingTone": -1, "chordalSeventh": 1},
    4: {"suspension": 2.1, "ornamentedSuspension": 3.3, "retardation": -4.2, "passingTone": -3.7, "chordalSeventh": 1},
}
STEPS = [-3, -1.5, 0, 1.5, 3]


def rates(summary: dict, nv: int) -> dict:
    g = summary["byVoices"].get(str(nv), {}).get("kinds", {})
    r = {k: g.get(k, {}).get("perBar", 0.0) for k in DISSONANCE}
    r["total"] = sum(r[k] for k in DISSONANCE)
    return r


def loss(eng: dict, bach: dict) -> float:
    return sum((eng[k] - bach[k]) ** 2 for k in KINDS) + (eng["total"] - bach["total"]) ** 2


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voices", type=int, choices=[3, 4], required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--seeds", type=int, default=2)
    ap.add_argument("--fugue-lab", default=os.environ.get("FUGUE_LAB", "../fugue-lab"))
    ap.add_argument("--cli", default=os.environ.get("FUGUE_CLI", "npx tsx src/cli/fugue-cli.ts"))
    ap.add_argument("--params", default=",".join(START[3]))
    ap.add_argument("--budget", type=float, default=150, help="seconds; stop and resume later")
    a = ap.parse_args()
    t0 = time.time()
    done = [json.loads(l) for l in open(a.log)] if os.path.exists(a.log) else []
    seen = {json.dumps(d["rewards"], sort_keys=True): d for d in done}
    best = min(done, key=lambda d: d["loss"]) if done else None
    current = dict(best["rewards"]) if best else dict(START[a.voices])

    def evaluate(rw: dict) -> dict:
        k = json.dumps(rw, sort_keys=True)
        if k in seen:
            return seen[k]
        _, sb, se = run("data/processed/mcma-fugues.jsonl", "data/processed/mcma-entries.jsonl", "data/raw/algomus/fugues/bach-wtc-i",
                        os.path.abspath(a.fugue_lab), a.cli, a.seeds, "/tmp/tune", "dev", {a.voices: rw})
        b, e = rates(sb, a.voices), rates(se, a.voices)
        d = {"rewards": rw, "loss": round(loss(e, b), 5), "engine": e, "bach": b}
        seen[k] = d
        with open(a.log, "a") as f:
            f.write(json.dumps(d) + "\n")
        return d

    base = evaluate(current)
    best = min([base] + list(seen.values()), key=lambda d: d["loss"])
    current = dict(best["rewards"])
    for p in a.params.split(","):
        for step in STEPS:
            if time.time() - t0 > a.budget:
                print(f"budget reached; best loss {best['loss']} with {best['rewards']}")
                return 0
            rw = dict(current)
            rw[p] = round(current[p] + step, 2)
            d = evaluate(rw)
            if d["loss"] < best["loss"]:
                best = d
        current = dict(best["rewards"])
    print(f"pass done; best loss {best['loss']} with {best['rewards']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
