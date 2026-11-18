"""Held-out test: Fugue Lab's engine on Bach's own subjects, compared exposition by exposition.

For every fugue with a complete exposition, take Bach's subject (length from
Algomus's reference analysis where there is one, otherwise from the
entry-finder), generate an exposition with the same number of voices and the
same entry order, and rate both with Fugue Lab's report. None of these
subjects were used to tune the engine.

Skipped: 5-voice fugues (the engine writes 2-4), meters whose bar is not a
whole number of quarters (3/8, 6/8, 9/8, 6/16, 12/16), and subjects with
notes finer than a 16th (the engine's grid).
"""
from __future__ import annotations

import json
import os
import re
import statistics

from .keys import key_from_title
from .rates import DEFAULT_CLI, RateOptions, compute_rates, run_cli
from .voices import meter_for

ENGINE_TPQ = 4  # Fugue Lab's grid: 16ths


def reference_lengths(folder: str | None) -> dict[str, float]:
    """Piece id -> subject duration in quarters, from Algomus .dez files (most common S duration)."""
    out: dict[str, float] = {}
    if not folder or not os.path.isdir(folder):
        return out
    for f in sorted(os.listdir(folder)):
        m = re.search(r"bwv(\d+)-ref\.dez$", f)
        if not m:
            continue
        labels = json.load(open(os.path.join(folder, f), encoding="utf-8"))["labels"]
        durs = [float(l["duration"]) for l in labels if l["type"] == "S" and "duration" in l]
        if durs:
            out[f"BachJS-BWV{m.group(1)}-2"] = statistics.mode(durs)
    return out


def subject_request(piece: dict, analysis: dict, ref_len: float | None, seed: int, rewards: dict | None = None) -> tuple[dict | None, str]:
    """The engine request for one piece, or (None, reason it was skipped)."""
    m = piece["meter"]
    q = piece["ticksPerQuarter"]
    nv = len([v for v in piece["voices"] if v])
    if nv not in (2, 3, 4):
        return None, f"{nv} voices"
    bar_q = m["numerator"] * 4 / m["denominator"]
    if bar_q != int(bar_q) or (m["denominator"] >= 8 and m["numerator"] % 3 == 0):
        return None, f"meter {m['numerator']}/{m['denominator']}"
    voice = piece["voices"][analysis["subject_voice"]]
    first = analysis["subject"][0]["start"]
    if ref_len is not None:
        notes = [n for n in voice if first <= n["start"] < first + ref_len * q - 1e-9]
    else:
        notes = analysis["subject"]
    if len(notes) < 3:
        return None, "subject too short"
    scale = q // ENGINE_TPQ
    bar = int(bar_q) * q
    offset = first % bar  # keep the subject's place in the bar (an upbeat stays an upbeat)
    subject = []
    for n in notes:
        s, d = n["start"] - first + offset, n["dur"]
        if s % scale or d % scale:
            return None, "notes finer than a 16th"
        subject.append({"pitch": n["pitch"], "start": s // scale, "dur": d // scale})
    key = key_from_title(piece.get("title", ""), piece.get("collection", ""))
    order = [e["voice"] for e in analysis["exposition"]]
    settings = {"voices": nv, "seed": seed, "beatsPerBar": int(bar_q), "entryOrder": order, "cadence": False, "codettaBars": 0}
    if key:
        settings["key"] = key
    if rewards and rewards.get(nv):
        settings["rewards"] = rewards[nv]
    return {"subject": subject, "settings": settings}, ""


def engine_piece(src: dict, res: dict, seed: int) -> dict:
    """A generated exposition as an ingest-style piece, cropped at the end of its last entry."""
    end = max(e["end"] for e in res["entries"])
    voices = []
    for line in res["notes"]:
        v = [{"pitch": n["pitch"], "start": n["start"], "dur": min(n["dur"], end - n["start"])} for n in line if n["start"] < end]
        voices.append(v)
    m = src["meter"]
    mt = meter_for(m["numerator"], m["denominator"], ENGINE_TPQ)
    return {
        "id": f"{src['id']}-engine-s{seed}",
        "source": src["id"],
        "collection": src.get("collection", ""),
        "title": src.get("title", ""),
        "ticksPerQuarter": ENGINE_TPQ,
        "meter": {"numerator": m["numerator"], "denominator": m["denominator"], "beatTicks": mt.beat_ticks, "beatsPerBar": mt.beats_per_bar, "changes": 0},
        "length": end,
        "voices": voices,
        "keyPlan": res.get("keys"),
        "warnings": [],
        "stats": {},
    }


def split_of(piece: dict) -> str:
    """Development/test split: Book I of the Well-Tempered Clavier (validated against Algomus) is the test set."""
    return "test" if piece.get("collection", "").endswith("book_I") else "dev"


def run(pieces_path: str, entries_path: str, refs: str | None, fugue_lab: str, cli: str, seeds: int, out_prefix: str,
        split: str = "all", rewards: dict | None = None) -> tuple[str, dict, dict]:
    from .ingest import read_pieces

    pieces = {p["id"]: p for p in read_pieces(pieces_path) if "error" not in p}
    analyses = {a["id"]: a for a in read_pieces(entries_path)}
    ref_lens = reference_lengths(refs)
    reqs, srcs, skipped = [], [], {}
    for pid, a in analyses.items():
        p = pieces.get(pid)
        if not p or not a.get("complete") or (split != "all" and split_of(p) != split):
            continue
        for seed in range(1, seeds + 1):
            req, why = subject_request(p, a, ref_lens.get(pid), seed, rewards)
            if req is None:
                skipped[pid] = why
                break
            reqs.append(req)
            srcs.append((p, seed))
    res = run_cli(reqs, fugue_lab, cli, "generate")
    eng, failed = [], {}
    for (p, seed), r in zip(srcs, res):
        if "error" in r:
            failed[p["id"]] = r["error"]
            continue
        eng.append(engine_piece(p, r, seed))
    used = sorted({e["source"] for e in eng})
    os.makedirs(os.path.dirname(os.path.abspath(out_prefix)), exist_ok=True)
    with open(out_prefix + "-engine.jsonl", "w", encoding="utf-8") as f:
        for e in eng:
            f.write(json.dumps(e) + "\n")
    expo = {a["id"]: a["exposition_end"] for a in analyses.values() if a.get("complete")}
    bach = [pieces[i] for i in used]
    sb = compute_rates(bach, fugue_lab, out_prefix + "-bach", RateOptions(exposition=expo), cli, "Bach's expositions (held-out set)")
    se = compute_rates(eng, fugue_lab, out_prefix + "-engine", RateOptions(keys="plan"), cli, f"Engine on Bach's subjects ({seeds} seeds)")
    lines = [f"split {split}: {len(used)} subjects ({sum(1 for i in used if i in ref_lens)} with Algomus subject lengths), {len(eng)} generated expositions"]
    if skipped:
        reasons: dict[str, int] = {}
        for w in skipped.values():
            reasons[w] = reasons.get(w, 0) + 1
        lines.append("skipped: " + ", ".join(f"{k} {v}" for k, v in sorted(reasons.items(), key=lambda kv: -kv[1])))
    if failed:
        lines.append(f"engine failed on {len(failed)}: " + "; ".join(f"{k}: {v}" for k, v in list(failed.items())[:5]))
    return "\n".join(lines), sb, se
