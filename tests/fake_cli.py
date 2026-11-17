"""Stand-in for `fugue-cli report <file|-> --jsonl` in tests: deterministic, no Node needed.

parallel5 = number of voices, crossing = 1 per request, bars = length / bar.
A request with fewer than two voices gets an error line, as in the real CLI.
"""
import json
import sys

KINDS = ["parallel5", "parallel8", "strongDissonance", "suspension", "crossing"]
assert len(sys.argv) == 4 and sys.argv[1] == "report" and sys.argv[3] == "--jsonl", sys.argv
source = sys.stdin if sys.argv[2] == "-" else open(sys.argv[2], encoding="utf-8")
failed = 0
for line in source:
    if not line.strip():
        continue
    req = json.loads(line)
    voices = req["voices"]
    if len(voices) < 2:
        failed += 1
        print(json.dumps({"error": "voices must be an array of at least two note arrays"}))
        continue
    length = max(n["start"] + n["dur"] for v in voices for n in v)
    bars = length / (req["ticksPerBeat"] * req["beatsPerBar"])
    counts = {k: 0 for k in KINDS}
    counts["parallel5"] = len(voices)
    counts["crossing"] = 1
    per = {k: round(c / bars, 3) for k, c in counts.items()}
    print(json.dumps({"summary": {"length": length, "bars": bars, "counts": counts, "perBar": per}, "issues": [], "overlapsTrimmed": 0, "echo": req}))
sys.exit(1 if failed else 0)
