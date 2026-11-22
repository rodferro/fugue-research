"""Is Bach's exposition dissonance a property of the whole fugue? Compare it with the rest of the piece.

Uses heldout.bach_levels (the same levels the --target runs use): the exposition cropped and rated as the
held-out test rates it, against the full piece's issues after the exposition's end. Spearman within each
voice count, and pooled after centring per voice count. Pieces need at least 4 bars after the exposition.

    python scripts/exposition_vs_rest.py [pieces.jsonl] [--entries entries.jsonl] [--fugue-lab ../fugue-lab] [--cli ...]
"""
from __future__ import annotations

import argparse
import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from fugue_research.heldout import bach_levels, split_of, voices_of  # noqa: E402
from fugue_research.ingest import read_pieces  # noqa: E402
from fugue_research.rates import DEFAULT_CLI  # noqa: E402
from subject_features import spearman  # noqa: E402

DEFAULT_FUGUE_LAB = os.environ.get("FUGUE_LAB", os.path.join(os.path.dirname(__file__), "..", "..", "fugue-lab"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("pieces", nargs="?", default="data/processed/mcma-fugues.jsonl")
    ap.add_argument("--entries", default="data/processed/mcma-entries.jsonl")
    ap.add_argument("--fugue-lab", default=DEFAULT_FUGUE_LAB)
    ap.add_argument("--cli", default=os.environ.get("FUGUE_CLI", DEFAULT_CLI))
    a = ap.parse_args()
    pieces = {p["id"]: p for p in read_pieces(a.pieces) if "error" not in p}
    ends = {x["id"]: x["exposition_end"] for x in read_pieces(a.entries) if x.get("complete") and x["id"] in pieces}
    levels = bach_levels([pieces[i] for i in sorted(ends)], ends, os.path.abspath(a.fugue_lab), a.cli)
    print("| split | voices | fugues | Spearman | mean exposition | mean rest |")
    print("|---|---|---|---|---|---|")
    for split in ("dev", "test"):
        rows = [(voices_of(pieces[i]), lv["expo"], lv["rest"]) for i, lv in levels.items()
                if split_of(pieces[i]) == split and lv["expo"] is not None and lv["rest"] is not None]
        groups = {nv: [r for r in rows if r[0] == nv] for nv in sorted({r[0] for r in rows})}
        centred = []
        for nv, g in groups.items():
            if len(g) < 4:
                continue
            me, mr = statistics.mean(r[1] for r in g), statistics.mean(r[2] for r in g)
            centred += [(r[1] - me, r[2] - mr) for r in g]
            print(f"| {split} | {nv} | {len(g)} | {spearman([r[1] for r in g], [r[2] for r in g]):+.2f} | {me:.2f} | {mr:.2f} |")
        print(f"| {split} | pooled | {len(centred)} | {spearman([c[0] for c in centred], [c[1] for c in centred]):+.2f} | | |")


if __name__ == "__main__":
    main()
