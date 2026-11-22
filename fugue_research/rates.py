"""Reference rates: run Fugue Lab's voice-leading report over ingested pieces.

The report itself lives in the TypeScript engine (fugue-lab/src/engine/report.ts)
and is reached through `fugue-cli report --jsonl`, so these numbers are
computed by exactly the code that scores the generator. Rates are per bar and,
because more voices means more voice pairs, also per bar per voice pair.
"""
from __future__ import annotations

import csv
import json
import os
import shlex
import statistics
import subprocess
import tempfile
from dataclasses import dataclass

from .keys import key_from_title, local_key_plan

DEFAULT_CLI = "npx tsx src/cli/fugue-cli.ts"


# Strong-beat dissonance as every rate table and target counts it: each treated kind, plus unexplained
# dissonance and chromatic clash. (fugue-lab's expositionDissonance counts the same 12.)
DISSONANCE_KINDS = ["suspension", "ornamentedSuspension", "retardation", "passingTone", "neighbourTone", "chordalSeventh",
                    "appoggiatura", "escapeTone", "anticipation", "pedalPoint", "chromaticClash", "unexplainedDissonance"]


class CliError(RuntimeError):
    pass


@dataclass
class RateOptions:
    beat: str = "meter"  # "meter": the time signature's beat; "quarter": every quarter note
    bars: int | None = None  # crop each piece to its first N bars
    suspensions: bool = True
    classify: bool = True  # False: one strongDissonance count, as before 2026-11-18
    meters: tuple[str, ...] = ()  # only pieces in these time signatures, e.g. ("4/4",); empty = all
    exposition: dict | None = None  # piece id -> exposition end tick (from `entries`); crop to it and skip pieces without one
    keys: str = "local"  # interval spelling: "local" (bar-by-bar estimate, starting from the title key), "title" (one key), "detect" (report detects one), "plan" (the piece's own keyPlan)


def crop(voices: list[list[dict]], end: int) -> list[list[dict]]:
    out = []
    for v in voices:
        line = []
        for n in v:
            if n["start"] >= end:
                continue
            line.append({"pitch": n["pitch"], "start": n["start"], "dur": min(n["dur"], end - n["start"])})
        out.append(line)
    return out


def build_request(piece: dict, opts: RateOptions) -> tuple[dict, list[str]]:
    notes = []
    m = piece["meter"]
    tpq = piece["ticksPerQuarter"]
    bar = m["beatTicks"] * m["beatsPerBar"]
    beat, beats = m["beatTicks"], m["beatsPerBar"]
    if opts.beat == "quarter":
        if bar % tpq == 0:
            beat, beats = tpq, bar // tpq
        else:
            notes.append(f"{m['numerator']}/{m['denominator']} bar is not a whole number of quarters; used the meter's beat")
    voices = [[{"pitch": n["pitch"], "start": n["start"], "dur": n["dur"]} for n in v] for v in piece["voices"]]
    if opts.bars:
        voices = crop(voices, opts.bars * bar)
    if opts.exposition is not None:
        voices = crop(voices, opts.exposition[piece["id"]])
    voices = [v for v in voices if v]
    req = {"voices": voices, "ticksPerBeat": beat, "beatsPerBar": beats, "strongEvery": beat, "suspensions": opts.suspensions, "classify": opts.classify}
    home = key_from_title(piece.get("title", ""), piece.get("collection", ""))
    if opts.keys == "plan" and piece.get("keyPlan"):
        req["keys"] = piece["keyPlan"]  # a generated piece's own key plan
    elif opts.keys == "title" and home:
        req["keys"] = [{"start": 0, "key": home}]
    elif opts.keys == "local" and voices:
        plan = local_key_plan(voices, bar, home=home)
        if plan:
            req["keys"] = plan
    if opts.keys != "detect" and "keys" not in req:
        notes.append("no key in the title; the report detected one")
    return req, notes


def run_cli(requests: list[dict], fugue_lab: str, cli: str = DEFAULT_CLI, command: str = "report") -> list[dict]:
    """Send every request through one `fugue-cli report <file> --jsonl` process.

    Requests go through a temporary file rather than stdin: a whole corpus is
    several MB, more than one synchronous read of a pipe returns.
    """
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "requests.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r) + "\n" for r in requests)
        cmd = shlex.split(cli) + [command, path, "--jsonl"]
        proc = subprocess.run(cmd, cwd=fugue_lab, capture_output=True, text=True)
    if proc.returncode not in (0, 1):  # 1 = some lines failed; they carry {"error": ...}
        raise CliError(f"{' '.join(cmd)} exited with {proc.returncode}: {proc.stderr.strip()[:500]}")
    lines = [json.loads(l) for l in proc.stdout.splitlines() if l.strip()]
    if len(lines) != len(requests):
        raise CliError(f"expected {len(requests)} responses from fugue-cli, got {len(lines)}: {proc.stderr.strip()[:500]}")
    return lines


def piece_rows(pieces: list[dict], responses: list[dict], notes: list[list[str]]) -> list[dict]:
    rows = []
    for p, r, extra in zip(pieces, responses, notes):
        row: dict = {"id": p["id"], "collection": p.get("collection", ""), "title": p.get("title", ""), "error": r.get("error", "")}
        if not row["error"]:
            s = r["summary"]
            v = len([x for x in p["voices"] if x])
            pairs = v * (v - 1) // 2
            m = p["meter"]
            row.update({"voices": v, "pairs": pairs, "meter": f"{m['numerator']}/{m['denominator']}", "bars": s["bars"]})
            for k, c in s["counts"].items():
                row[f"n_{k}"] = c
            for k, c in s["perBar"].items():
                row[f"perBar_{k}"] = c
            for k, c in s["counts"].items():
                row[f"perPairBar_{k}"] = round(c / s["bars"] / pairs, 4) if s["bars"] and pairs else 0.0
            row["overlapsTrimmed"] = r.get("overlapsTrimmed", 0)
            row["quantMaxError"] = p.get("stats", {}).get("quantMaxError", 0)
        row["notes"] = "; ".join(p.get("warnings", []) + extra)
        rows.append(row)
    return rows


def kinds_of(rows: list[dict]) -> list[str]:
    for r in rows:
        ks = [k[2:] for k in r if k.startswith("n_")]
        if ks:
            return ks
    return []


def summarize(rows: list[dict]) -> dict:
    """Pooled (total issues / total bars) and per-piece mean/median rates, overall and by group."""
    good = [r for r in rows if not r["error"]]
    kinds = kinds_of(good)

    def group(rs: list[dict]) -> dict:
        bars = sum(r["bars"] for r in rs)
        pair_bars = sum(r["bars"] * r["pairs"] for r in rs)
        out: dict = {"pieces": len(rs), "bars": round(bars, 3), "kinds": {}}
        for k in kinds:
            total = sum(r[f"n_{k}"] for r in rs)
            per = [r[f"perBar_{k}"] for r in rs]
            out["kinds"][k] = {
                "count": total,
                "perBar": round(total / bars, 4) if bars else 0.0,
                "perPairBar": round(total / pair_bars, 4) if pair_bars else 0.0,
                "meanPerBar": round(statistics.fmean(per), 4) if per else 0.0,
                "medianPerBar": round(statistics.median(per), 4) if per else 0.0,
            }
        return out

    by = lambda key: {str(v): group([r for r in good if r[key] == v]) for v in sorted({r[key] for r in good}, key=str)}
    return {"all": group(good), "byVoices": by("voices"), "byCollection": by("collection"), "failed": [r["id"] for r in rows if r["error"]]}


def markdown(summary: dict, title: str) -> str:
    kinds = list(summary["all"]["kinds"])
    head = "| group | pieces | bars | " + " | ".join(kinds) + " |"
    sep = "|" + "---|" * (3 + len(kinds))

    def row(name: str, g: dict, field: str) -> str:
        return f"| {name} | {g['pieces']} | {g['bars']} | " + " | ".join(f"{g['kinds'][k][field]:.3f}" for k in kinds) + " |"

    out = [f"# {title}", ""]
    if not kinds:
        return "\n".join(out + ["No pieces were measured. Check `scan` and the ingest output.", ""])
    for field, label in (("perBar", "Issues per bar (pooled: total issues / total bars)"), ("perPairBar", "Issues per bar per voice pair (pooled)")):
        out += [f"## {label}", "", head, sep, row("all", summary["all"], field)]
        out += [row(f"{v} voices", g, field) for v, g in summary["byVoices"].items()]
        out += [row(c or "(root)", g, field) for c, g in summary["byCollection"].items()]
        out.append("")
    if summary["failed"]:
        out += [f"Failed: {len(summary['failed'])} piece(s): " + ", ".join(summary["failed"][:20]), ""]
    return "\n".join(out)


def compute_rates(pieces: list[dict], fugue_lab: str, out_prefix: str, opts: RateOptions = RateOptions(), cli: str = DEFAULT_CLI, title: str = "Reference rates") -> dict:
    """Run the report over `pieces` and write <out_prefix>.csv, .json and .md."""
    def meter_ok(p: dict) -> bool:
        m = p.get("meter")
        return not opts.meters or (m is not None and f"{m['numerator']}/{m['denominator']}" in opts.meters)

    pieces = [p for p in pieces if "error" in p or meter_ok(p)]
    if opts.exposition is not None:
        pieces = [p for p in pieces if "error" in p or p["id"] in opts.exposition]
    usable = [p for p in pieces if "error" not in p]
    built = [build_request(p, opts) for p in usable]
    responses = run_cli([b[0] for b in built], fugue_lab, cli) if built else []
    rows = piece_rows(usable, responses, [b[1] for b in built])
    rows += [{"id": p["id"], "collection": p.get("collection", ""), "error": f"ingest: {p['error']}", "notes": ""} for p in pieces if "error" in p]
    summary = summarize(rows)
    summary["options"] = {"beat": opts.beat, "bars": opts.bars, "suspensions": opts.suspensions, "classify": opts.classify, "meters": list(opts.meters), "keys": opts.keys, "exposition": opts.exposition is not None}
    os.makedirs(os.path.dirname(os.path.abspath(out_prefix)), exist_ok=True)
    fields: list[str] = []
    for r in rows:
        fields += [k for k in r if k not in fields]
    with open(out_prefix + ".csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    with open(out_prefix + ".json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    with open(out_prefix + ".md", "w", encoding="utf-8") as f:
        f.write(markdown(summary, title) + "\n")
    return summary
