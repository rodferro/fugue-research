"""Score the entry-finder against Algomus's reference analyses of the WTC I fugues.

Reference: Giraud, Groult, Leguy & Levé, Computational Fugue Analysis, CMJ
39(2), 2015; data from https://gitlab.com/algomus.fr/algomus-data (fugues/),
expected in data/raw/algomus/fugues/bach-wtc-i/*-ref.dez. In .dez files,
positions are in quarter notes from the start and staff 1 is the top voice.

    python scripts/validate_algomus.py [--entries data/processed/mcma-entries.jsonl]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fugue_research.entries import analyze, find_entries  # noqa: E402
from fugue_research.ingest import read_pieces  # noqa: E402
from fugue_research.keys import key_from_title  # noqa: E402

SUBJECT_TYPES = {"S", "S-var"}  # complete subject occurrences in the reference
FIRST_ENTRY_TYPES = SUBJECT_TYPES | {"S-inv", "S-aug", "S-inc"}  # what a voice may enter with
TOL = 1.0  # quarters: an occurrence matches if it starts within this distance, in the same voice


def load_refs(folder: str) -> dict[str, dict]:
    refs = {}
    for f in sorted(glob.glob(os.path.join(folder, "*-ref.dez"))):
        m = re.search(r"bwv(\d+)", os.path.basename(f))
        refs[f"BachJS-BWV{m.group(1)}-2"] = json.load(open(f, encoding="utf-8"))
    return refs


def occurrences(ref: dict, types: set[str]) -> list[tuple[int, float, float]]:
    """(voice index 0 = top, start, duration) in quarters."""
    out = []
    for l in ref["labels"]:
        if l["type"] in types and l.get("staff"):
            out.append((int(l["staff"]) - 1, float(l["start"]), float(l.get("duration", 0))))
    return sorted(out, key=lambda o: o[1])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pieces", default="data/processed/mcma-fugues.jsonl")
    ap.add_argument("--refs", default="data/raw/algomus/fugues/bach-wtc-i")
    a = ap.parse_args()
    refs = load_refs(a.refs)
    pieces = {p["id"]: p for p in read_pieces(a.pieces) if "error" not in p}
    rows = []
    tot = {"ref": 0, "found": 0, "ours": 0, "ours_ok": 0}
    for pid, ref in refs.items():
        p = pieces.get(pid)
        if p is None:
            print(f"{pid}: not in the ingested corpus")
            continue
        q = p["ticksPerQuarter"]
        an = analyze(p, key_from_title(p.get("title", ""), p.get("collection", "")))
        subj_ref = occurrences(ref, SUBJECT_TYPES)
        # 1. Subject length: our subject's span vs the reference subject's (most common) duration.
        ref_len = statistics.mode([d for _, _, d in subj_ref]) if subj_ref else None
        ours_len = (an.subject[-1]["start"] + an.subject[-1]["dur"] - an.subject[0]["start"]) / q if an.subject else None
        # 2. Exposition: each voice's first reference entry vs our exposition entry for that voice.
        firsts = {}
        for v, s, d in occurrences(ref, FIRST_ENTRY_TYPES):
            firsts.setdefault(v, s)
        ours_expo = {e.voice: e.start / q for e in an.exposition}
        expo_ok = sum(1 for v, s in firsts.items() if v in ours_expo and abs(ours_expo[v] - s) <= TOL)
        # 3. All complete subject occurrences: recall and precision.
        ours = [(e.voice, e.start / q) for e in (find_entries(p["voices"], an.subject, an.key["tonic"] if an.key else 0) if an.subject else [])]
        found = sum(1 for v, s, _ in subj_ref if any(ov == v and abs(os_ - s) <= TOL for ov, os_ in ours))
        ours_ok = sum(1 for ov, os_ in ours if any(ov == v and abs(os_ - s) <= TOL for v, s, _ in occurrences(ref, FIRST_ENTRY_TYPES | {"S-invinc", "S2", "S3"})))
        tot["ref"] += len(subj_ref); tot["found"] += found; tot["ours"] += len(ours); tot["ours_ok"] += ours_ok
        # 4. Countersubject: does a reference CS sound in the second-entry voice during the third entry?
        cs_ref = None
        if len(an.exposition) >= 3:
            e2, e3 = an.exposition[1], an.exposition[2]
            cs_ref = any(v == e2.voice and s - TOL <= e3.start / q <= s + d for v, s, d in occurrences(ref, {"CS1", "CS1a", "CS1b", "CS1-inc"}))
        cs_ours = an.countersubject["recurs"] if an.countersubject else None
        rows.append({"id": pid, "refLen": ref_len, "oursLen": ours_len, "expo": (expo_ok, len(firsts)), "occ": (found, len(subj_ref)), "ours": (ours_ok, len(ours)), "cs": (cs_ref, cs_ours), "complete": an.complete})
    print("| fugue | subject length ref / ours (quarters) | exposition entries | occurrences found | our entries correct | CS returns ref / ours |")
    print("|---|---|---|---|---|---|")
    for r in rows:
        ln = f"{r['refLen']:g} / {r['oursLen']:g}" if r["refLen"] is not None and r["oursLen"] is not None else "-"
        print(f"| {r['id'].replace('BachJS-', '')} | {ln} | {r['expo'][0]}/{r['expo'][1]} | {r['occ'][0]}/{r['occ'][1]} | {r['ours'][0]}/{r['ours'][1]} | {r['cs'][0]} / {r['cs'][1]} |")
    n = len(rows)
    lens = [(r["refLen"], r["oursLen"]) for r in rows if r["refLen"] is not None and r["oursLen"] is not None]
    exact = sum(abs(x - y) <= 0.5 for x, y in lens)
    near = sum(abs(x - y) <= 1.0 for x, y in lens)
    ex = sum(r["expo"][0] for r in rows), sum(r["expo"][1] for r in rows)
    full_expo = sum(r["expo"][0] == r["expo"][1] for r in rows)
    cs = [(x, y) for x, y in (r["cs"] for r in rows) if x is not None and y is not None]
    print()
    print(f"{n} fugues with a reference analysis")
    print(f"subject end within half a beat: {exact}/{len(lens)}; within a beat: {near}/{len(lens)}")
    print(f"exposition entries matched: {ex[0]}/{ex[1]}; whole exposition right: {full_expo}/{n}")
    print(f"subject occurrences found (recall): {tot['found']}/{tot['ref']} = {tot['found'] / max(tot['ref'], 1):.0%}")
    print(f"our entries that are reference entries (precision): {tot['ours_ok']}/{tot['ours']} = {tot['ours_ok'] / max(tot['ours'], 1):.0%}")
    if cs:
        print(f"countersubject-returns agreement: {sum(x == y for x, y in cs)}/{len(cs)} (reference says it returns in {sum(x for x, _ in cs)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
