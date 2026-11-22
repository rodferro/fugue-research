"""Command line: python -m fugue_research <scan|ingest|rates> ..."""
from __future__ import annotations

import argparse
import os
import sys

from .ingest import DEFAULT_EXCLUDE, DEFAULT_INCLUDE, ingest, read_pieces, scan
from .rates import DEFAULT_CLI, CliError, RateOptions, compute_rates, markdown
from .voices import DEFAULT_TPQ

DEFAULT_FUGUE_LAB = os.environ.get("FUGUE_LAB", os.path.join(os.path.dirname(__file__), "..", "..", "fugue-lab"))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="fugue_research")
    sub = p.add_subparsers(dest="cmd", required=True)

    def filters(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--include", default=DEFAULT_INCLUDE, help="regex on the path or metadata title; '' selects every score")
        sp.add_argument("--exclude", default=DEFAULT_EXCLUDE, help="regex on the path or metadata title; '' excludes nothing")

    s = sub.add_parser("scan", help="show what a dataset folder contains and what the filter selects")
    s.add_argument("root")
    filters(s)
    s.add_argument("--show", type=int, default=15)

    i = sub.add_parser("ingest", help="export selected scores (MusicXML or MIDI) as voice-separated JSONL")
    i.add_argument("root")
    i.add_argument("--out", default="data/processed/mcma-fugues.jsonl")
    i.add_argument("--tpq", type=int, default=DEFAULT_TPQ, help="grid ticks per quarter note")
    filters(i)

    r = sub.add_parser("rates", help="voice-leading reference rates via fugue-cli")
    r.add_argument("pieces", help="JSONL from `ingest`")
    r.add_argument("--out", default="results/bach-reference-rates", help="output prefix for .csv/.json/.md")
    r.add_argument("--fugue-lab", default=DEFAULT_FUGUE_LAB, help="path to the fugue-lab repo (or set FUGUE_LAB)")
    r.add_argument("--cli", default=DEFAULT_CLI, help="command that runs fugue-cli, executed in --fugue-lab")
    r.add_argument("--beat", choices=["meter", "quarter"], default="meter", help="strong points: the meter's beat or every quarter")
    r.add_argument("--bars", type=int, default=None, help="only the first N bars of each piece (rough exposition proxy)")
    r.add_argument("--no-suspensions", action="store_true", help="count suspensions as strong-beat dissonances")
    r.add_argument("--meter", action="append", default=[], help="only pieces in this time signature, e.g. 4/4 (repeatable)")
    r.add_argument("--keys", choices=["local", "title", "detect"], default="local", help="key plan for interval spelling (see fugue_research/keys.py)")
    r.add_argument("--exposition", default=None, help="entries JSONL from `entries`: rate only each complete exposition")
    r.add_argument("--no-classify", action="store_true", help="one strongDissonance count instead of the six kinds (reproduces rates before 2026-11-18)")
    r.add_argument("--title", default="Reference rates")

    e = sub.add_parser("entries", help="find subject, entries, exposition and countersubject in each piece")
    e.add_argument("pieces", help="JSONL from `ingest`")
    e.add_argument("--out", default="data/processed/mcma-entries.jsonl")
    e.add_argument("--fugue-lab", default=DEFAULT_FUGUE_LAB, help="compare Bach's answers with Fugue Lab's (needs fugue-cli)")
    e.add_argument("--cli", default=DEFAULT_CLI)
    e.add_argument("--no-answer-check", action="store_true")

    h = sub.add_parser("heldout", help="engine on Bach's subjects vs Bach's expositions")
    h.add_argument("pieces", nargs="?", default="data/processed/mcma-fugues.jsonl")
    h.add_argument("--entries", default="data/processed/mcma-entries.jsonl")
    h.add_argument("--refs", default="data/raw/algomus/fugues/bach-wtc-i", help="Algomus .dez folder for subject lengths (optional)")
    h.add_argument("--seeds", type=int, default=5)
    h.add_argument("--out", default="runs/heldout", help="output prefix; runs/ is gitignored, pass results/... to keep a run")
    h.add_argument("--requests", default=None, help="reuse a saved <out>-requests.jsonl instead of building requests (ignores --seeds and --rewards)")
    h.add_argument("--fugue-lab", default=DEFAULT_FUGUE_LAB)
    h.add_argument("--split", choices=["all", "dev", "test"], default="all", help="test = WTC I, dev = the rest")
    h.add_argument("--rewards", default=None, help='JSON overrides per voice count, e.g. {"3": {"suspension": 2}}')
    h.add_argument("--arm", choices=["soft", "hard"], default="soft", help="hard = the engine's hard-constraint baseline, no rewards")
    h.add_argument("--target", choices=["expo", "rest"], default=None, help="steer to Bach's level: his exposition's (ceiling) or the rest of the fugue's")
    h.add_argument("--target-control", choices=["offset", "scale"], default="offset")
    h.add_argument("--target-tolerance", type=float, default=None)
    h.add_argument("--cli", default=DEFAULT_CLI)

    lm = sub.add_parser("llm", help="language-model arm: prompts from saved heldout requests, ask, rate")
    lm.add_argument("step", choices=["prompts", "revise", "ask", "rate"])
    lm.add_argument("--style", choices=["plain", "guided"], default="plain", help="prompts: guided adds a style guide and a self-check")
    lm.add_argument("--guide", default=None, help="Bach rates summary for the guide's figures (use the dev split's -bach.json)")
    lm.add_argument("--from", dest="from_prefix", default=None, help="revise: the arm whose replies get the checker's feedback")
    lm.add_argument("--out", default="runs/arm-llm", help="prefix for <out>-prompts/-responses/-checks.jsonl and the tables")
    lm.add_argument("--requests", default="runs/heldout-requests.jsonl", help="prompts: a heldout requests file")
    lm.add_argument("--backend", choices=["command", "anthropic", "openai"], default="command")
    lm.add_argument("--target", default="claude -p", help='command: shell command reading the prompt on stdin; anthropic/openai: model name')
    lm.add_argument("--jobs", type=int, default=1)
    lm.add_argument("--limit", type=int, default=None, help="ask: at most this many prompts this run")
    lm.add_argument("--seeds", default=None, help="ask: only these samples, e.g. 1,2 (the default asks seed 1 for every subject first)")
    lm.add_argument("pieces", nargs="?", default="data/processed/mcma-fugues.jsonl")
    lm.add_argument("--entries", default="data/processed/mcma-entries.jsonl")
    lm.add_argument("--fugue-lab", default=DEFAULT_FUGUE_LAB)
    lm.add_argument("--cli", default=DEFAULT_CLI)

    a = p.parse_args(argv)
    if a.cmd == "scan":
        print(scan(a.root, a.include or None, a.exclude or None, a.show))
    elif a.cmd == "ingest":
        res = ingest(a.root, a.out, a.include or None, a.exclude or None, a.tpq)
        print(f"{a.out}: {res['ok']} pieces written, {res['failed']} failed, of {res['selected']} selected")
    elif a.cmd == "entries":
        from .entries import run as run_entries
        print(run_entries(read_pieces(a.pieces), a.out, None if a.no_answer_check else os.path.abspath(a.fugue_lab), a.cli))
    elif a.cmd == "llm":
        from . import llm
        if a.step == "prompts":
            print(f"{llm.write_prompts(a.requests, a.out, a.style, a.guide)} prompts -> {a.out}-prompts.jsonl")
        elif a.step == "revise":
            n = llm.write_revisions(a.from_prefix, a.out, a.pieces, os.path.abspath(a.fugue_lab), a.cli, a.guide)
            print(f"{n} revision prompts -> {a.out}-prompts.jsonl")
        elif a.step == "ask":
            print(llm.ask(a.out, a.backend, a.target, a.jobs, a.limit, {int(x) for x in a.seeds.split(',')} if a.seeds else None))
        else:
            txt, sb, se = llm.rate(a.out, a.pieces, a.entries, os.path.abspath(a.fugue_lab), a.cli)
            print(txt)
            if se:
                print(markdown(sb, "Bach's expositions"))
                print(markdown(se, "Language model on Bach's subjects"))
    elif a.cmd == "heldout" and a.requests and (a.target or a.arm != "soft" or a.rewards):
        p.error("--requests reruns saved requests as they are; --target, --arm and --rewards only apply when "
                "requests are built (they are recorded in the saved file)")
    elif a.cmd == "heldout":
        from .heldout import run as run_heldout
        import json as _json
        rw = {int(k): v for k, v in _json.loads(a.rewards).items()} if a.rewards else None
        txt, sb, se = run_heldout(a.pieces, a.entries, a.refs, os.path.abspath(a.fugue_lab), a.cli, a.seeds, a.out, a.split, rw, a.requests, a.arm, a.target, a.target_control, a.target_tolerance)
        print(txt)
        print(markdown(sb, "Bach's expositions"))
        print(markdown(se, "Engine on Bach's subjects"))
    elif a.cmd == "rates":
        expo = None
        if a.exposition:
            import json as _json
            with open(a.exposition, encoding="utf-8") as f:
                expo = {d["id"]: d["exposition_end"] for d in map(_json.loads, f) if d.get("complete")}
        opts = RateOptions(beat=a.beat, bars=a.bars, suspensions=not a.no_suspensions, classify=not a.no_classify, meters=tuple(a.meter), keys=a.keys, exposition=expo)
        try:
            summary = compute_rates(read_pieces(a.pieces), os.path.abspath(a.fugue_lab), a.out, opts, a.cli, a.title)
        except CliError as e:
            print(f"fugue-cli failed: {e}", file=sys.stderr)
            return 1
        print(markdown(summary, a.title))
        print(f"wrote {a.out}.csv, {a.out}.json, {a.out}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
