"""Recount: does the current engine answer each held-out subject the way Bach did?

For each of the held-out subjects (seed 1 of the saved requests, so the same
subject notes, key and meter the generator got), ask `fugue-cli answer` for
the answer the engine writes (type tonal, automatic mutation: what
generateFugue does with default settings) and compare its pitch classes with
Bach's second exposition entry, note by note over the subject's length.

    python scripts/answer_recount.py runs/arm-dev-soft-requests.jsonl runs/arm-test-soft-requests.jsonl \
        --out results/answers-recount.json
"""
import argparse
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fugue_research.rates import DEFAULT_CLI, run_cli  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("requests", nargs="+")
    ap.add_argument("--entries", default=os.path.join(HERE, "..", "data/processed/mcma-entries.jsonl"))
    ap.add_argument("--pieces", default=os.path.join(HERE, "..", "data/processed/mcma-fugues.jsonl"))
    ap.add_argument("--fugue-lab", default=os.environ.get("FUGUE_LAB", os.path.join(HERE, "..", "..", "fugue-lab")))
    ap.add_argument("--cli", default=DEFAULT_CLI)
    ap.add_argument("--out")
    a = ap.parse_args()

    entries = {d["id"]: d for d in load(a.entries)}
    pieces = {d["id"]: d for d in load(a.pieces)}
    subs = {}
    for path in a.requests:
        split = "test" if "-test-" in os.path.basename(path) else "dev"
        for r in load(path):
            if r["id"] not in subs:
                subs[r["id"]] = (split, r["request"])

    ids = list(subs)
    reqs = []
    for pid in ids:
        _, req = subs[pid]
        q = {"subject": req["subject"], "type": "tonal"}
        if "key" in req["settings"]:
            q["key"] = req["settings"]["key"]
        reqs.append(q)
    res = run_cli(reqs, os.path.abspath(a.fugue_lab), a.cli, "answer")

    rows = []
    for pid, r in zip(ids, res):
        split, req = subs[pid]
        e = entries[pid]
        subj = [n["pitch"] for n in sorted(req["subject"], key=lambda n: n["start"])]
        second = e["exposition"][1] if len(e["exposition"]) > 1 else None
        row = {"id": pid, "split": split, "voices": req["settings"]["voices"], "error": r.get("error", "")}
        if second is None or row["error"]:
            row["status"] = "no second entry" if second is None else "cli error"
            rows.append(row)
            continue
        voice = sorted(pieces[pid]["voices"][second["voice"]], key=lambda n: n["start"])
        bach_notes = [n for n in voice[second["index"]:] if n["start"] < second["end"]]
        n = min(len(subj), len(bach_notes))
        bach = [p["pitch"] % 12 for p in bach_notes[:n]]
        real = [(p + 7) % 12 for p in subj[:n]]
        eng = [p["pitch"] % 12 for p in r["notes"]][:n]
        diff = [i for i in range(n) if eng[i] != bach[i]]
        # Bach's answer note by note against the subject: D = a fifth up (real), S = a fourth up (mutated), ? = altered
        offsets = "".join({7: "D", 5: "S"}.get((bach[i] - subj[i]) % 12, "?") for i in range(n))
        bach_type = "real" if bach == real else (second["kind"] if second["kind"] != "real" else "modified")
        if second["role"] != "answer":
            bach_type = f"{second['role']} entry ({second['kind']})"
        row.update({
            "status": "ok", "notesCompared": n, "bach": bach_type,
            "engine": "real" if eng == real else "tonal", "mutation": r.get("mutation"),
            "agree": eng == bach, "agreeButLast": diff in ([], [n - 1]), "differAt": diff, "bachOffsets": offsets,
            "before": (e.get("answerCheck") or {}).get("agree"),
        })
        rows.append(row)

    ok = [r for r in rows if r["status"] == "ok"]
    print(f"{len(rows)} subjects; compared {len(ok)}; skipped: " + ", ".join(f"{r['id']} ({r['status']})" for r in rows if r["status"] != "ok"))
    for split in ("dev", "test", None):
        s = [r for r in ok if split is None or r["split"] == split]
        print(f"{split or 'all'}: engine answers like Bach {sum(r['agree'] for r in s)} of {len(s)}; all but the last note {sum(r['agreeButLast'] for r in s)}")
        print("   ", dict(Counter((r["bach"], r["engine"], "same" if r["agree"] else "different") for r in s)))
    print("changed since the 2026-11-18 entry-finder count:",
          [(r["id"], r["before"], r["agree"]) for r in ok if r["before"] is not None and r["before"] != r["agree"]])
    print("disagreements:")
    for r in ok:
        if not r["agree"]:
            print(f"   {r['split']} {r['id']} {r['voices']}v: Bach {r['bach']}, engine {r['engine']} (mutation {r['mutation']}), differ at notes {r['differAt']} of {r['notesCompared']}; Bach {r['bachOffsets']}")
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump({"options": {"requests": a.requests, "type": "tonal", "mutation": "auto", "compare": "pitch classes, note by note over the subject's length"}, "rows": rows}, f, indent=1)


if __name__ == "__main__":
    main()
