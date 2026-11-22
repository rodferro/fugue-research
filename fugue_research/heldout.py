"""Held-out test: Fugue Lab's engine on Bach's own subjects, compared exposition by exposition.

For every fugue with a complete exposition, take Bach's subject (length from
Algomus's reference analysis where there is one, otherwise from the
entry-finder), generate an exposition with the same number of voices and the
same entry order, and rate both with Fugue Lab's report. Tune only on the
development split (WTC II + Art of Fugue); WTC I is the test set.

Time is rescaled so Bach's beat is the engine's (see `engine_meter`), and
the subject is passed on the coarsest grid that holds it. Skipped: 5-voice
fugues (the engine writes 2-4) and meters the engine can't express.
"""
from __future__ import annotations

import json
import os
import re
import statistics

from .keys import key_from_title
from .rates import DEFAULT_CLI, DISSONANCE_KINDS, RateOptions, build_request, compute_rates, run_cli
from .voices import meter_for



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


GRIDS = (4, 8, 12, 24, 48)  # ticks per quarter the engine accepts, coarsest first


def engine_meter(num: int, den: int) -> tuple[int, int, float] | None:
    """The engine meter for a Bach meter, and the factor that rescales time so Bach's beat is the engine's.

    The engine beats in quarters (x/4) or dotted quarters (x/8). Half-note meters
    are halved (2/2 -> 2/4: the half-note beat becomes a quarter), 16th meters
    doubled (6/16 -> 6/8), and 6/4 becomes 6/8. Bars and strong beats then match
    how Bach's side is rated (on the meter's beat).
    """
    if den == 2:
        num, den, f = num, 4, 0.5
    elif den == 16:
        num, den, f = num, 8, 2.0
    elif den == 4 and num > 3 and num % 3 == 0:
        num, den, f = num, 8, 0.5
    else:
        f = 1.0
    if den == 4 and 1 <= num <= 12:
        return num, den, f
    if den == 8 and num % 3 == 0 and num <= 12:
        return num, den, f
    return None


def subject_request(piece: dict, analysis: dict, ref_len: float | None, seed: int, rewards: dict | None = None) -> tuple[dict | None, str]:
    """The engine request for one piece, or (None, reason it was skipped)."""
    m = piece["meter"]
    q = piece["ticksPerQuarter"]
    nv = len([v for v in piece["voices"] if v])
    if nv not in (2, 3, 4):
        return None, f"{nv} voices"
    em = engine_meter(m["numerator"], m["denominator"])
    if em is None:
        return None, f"meter {m['numerator']}/{m['denominator']}"
    enum, eden, f = em
    voice = piece["voices"][analysis["subject_voice"]]
    first = analysis["subject"][0]["start"]
    if ref_len is not None:
        notes = [n for n in voice if first <= n["start"] < first + ref_len * q - 1e-9]
    else:
        notes = analysis["subject"]
    if len(notes) < 3:
        return None, "subject too short"
    bar = m["beatTicks"] * m["beatsPerBar"]
    offset = first % bar  # keep the subject's place in the bar (an upbeat stays an upbeat)
    raw = [(n["pitch"], n["start"] - first + offset, n["dur"]) for n in notes]
    for tq in GRIDS:
        k = f * tq / q  # Bach ticks -> engine ticks
        if all(abs(s * k - round(s * k)) < 1e-9 and abs(d * k - round(d * k)) < 1e-9 for _, s, d in raw) and abs(bar * k - round(bar * k)) < 1e-9:
            break
    else:
        return None, "subject finer than the engine's grids"
    subject = [{"pitch": p, "start": round(s * k), "dur": round(d * k)} for p, s, d in raw]
    key = key_from_title(piece.get("title", ""), piece.get("collection", ""))
    order = [e["voice"] for e in analysis["exposition"]]
    settings = {"voices": nv, "seed": seed, "meter": f"{enum}/{eden}", "ticksPerQuarter": tq, "entryOrder": order, "cadence": False, "codettaBars": 0}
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
    tq = res["ticksPerBeat"]
    num, den = (int(x) for x in res["settingsMeter"].split("/"))
    mt = meter_for(num, den, tq)
    return {
        "id": f"{src['id']}-engine-s{seed}",
        "source": src["id"],
        "collection": src.get("collection", ""),
        "title": src.get("title", ""),
        "ticksPerQuarter": tq,
        "meter": {"numerator": num, "denominator": den, "beatTicks": mt.beat_ticks, "beatsPerBar": mt.beats_per_bar, "changes": 0},
        "length": end,
        "voices": voices,
        "keyPlan": res.get("keys"),
        "warnings": [],
        "stats": {},
    }


def split_of(piece: dict) -> str:
    """Development/test split: Book I of the Well-Tempered Clavier (validated against Algomus) is the test set."""
    return "test" if piece.get("collection", "").endswith("book_I") else "dev"


def bach_levels(pieces: list[dict], expo_ends: dict, fugue_lab: str, cli: str, rest: bool = True) -> dict[str, dict]:
    """Bach's strong-beat dissonance per bar, per piece.

    "expo": the exposition, cropped and rated exactly as the held-out test rates it (None if it has no bars).
    "rest": the rest of the fugue, from the full piece's report: issues at or after the exposition's end tick,
    over the bars after it (None when fewer than 4 bars follow, or with rest=False). Pieces the report
    fails on are left out."""
    reqs, ids = [], []
    for p in pieces:
        if p["id"] not in expo_ends:
            continue
        reqs.append(build_request(p, RateOptions(exposition=expo_ends))[0])
        if rest:
            reqs.append(build_request(p, RateOptions())[0])
        ids.append(p)
    res = run_cli(reqs, fugue_lab, cli)
    step = 2 if rest else 1
    out = {}
    for i, p in enumerate(ids):
        er = res[step * i]
        if "error" in er:
            continue
        e = er["summary"]
        lv = {"expo": sum(e["counts"].get(k, 0) for k in DISSONANCE_KINDS) / e["bars"] if e["bars"] else None, "rest": None}
        if rest and "error" not in res[step * i + 1]:
            fr = res[step * i + 1]
            end = expo_ends[p["id"]]
            m = p["meter"]
            bar = m["beatTicks"] * m["beatsPerBar"]
            rest_bars = fr["summary"]["bars"] - end / bar
            n = sum(1 for x in fr["issues"] if x["kind"] in DISSONANCE_KINDS and x["tick"] >= end)
            lv["rest"] = n / rest_bars if rest_bars >= 4 else None
        out[p["id"]] = lv
    return out


def voices_of(piece: dict) -> int:
    return len([v for v in piece["voices"] if v])


def rest_ratio(levels: dict[str, dict], pieces: dict[str, dict], pid: str, nv: int, split: str = "dev") -> float | None:
    """Mean exposition level over mean rest-of-fugue level for nv voices, on the dev split only, leaving out
    `pid` itself, so a dev piece's target doesn't contain its own exposition. None if undefined."""
    xs = [(lv["expo"], lv["rest"]) for q, lv in levels.items()
          if q != pid and lv["expo"] is not None and lv["rest"] is not None
          and split_of(pieces[q]) == split and voices_of(pieces[q]) == nv]
    if not xs:
        return None
    rest_mean = statistics.mean(r for _, r in xs)
    return statistics.mean(e for e, _ in xs) / rest_mean if rest_mean > 0 else None


def build_requests(pieces: dict[str, dict], analyses: dict[str, dict], ref_lens: dict, seeds: int, split: str = "all",
                   rewards: dict | None = None) -> tuple[list[dict], list[tuple[dict, int]], dict]:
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
    return reqs, srcs, skipped


def save_requests(path: str, reqs: list[dict], srcs: list[tuple[dict, int]]) -> None:
    """One line per generated exposition: {"id", "seed", "request"}, the exact input given to fugue-cli."""
    with open(path, "w", encoding="utf-8") as f:
        for req, (p, seed) in zip(reqs, srcs):
            f.write(json.dumps({"id": p["id"], "seed": seed, "request": req}) + "\n")


def load_requests(path: str, pieces: dict[str, dict], split: str = "all") -> tuple[list[dict], list[tuple[dict, int]], dict]:
    """Requests saved by save_requests, paired with their pieces; ids missing from the corpus are skipped."""
    reqs, srcs, skipped = [], [], {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            p = pieces.get(row["id"])
            if p is None:
                skipped[row["id"]] = "not in corpus"
                continue
            if split != "all" and split_of(p) != split:
                continue
            reqs.append(row["request"])
            srcs.append((p, row["seed"]))
    return reqs, srcs, skipped


def run(pieces_path: str, entries_path: str, refs: str | None, fugue_lab: str, cli: str, seeds: int, out_prefix: str,
        split: str = "all", rewards: dict | None = None, requests_path: str | None = None,
        arm: str = "soft", target: str | None = None, target_control: str = "offset",
        target_tolerance: float | None = None) -> tuple[str, dict, dict]:
    """arm "hard" asks the engine for its hard-constraint baseline (settings.constraints); saved requests keep their own arm."""
    from .ingest import read_pieces

    pieces = {p["id"]: p for p in read_pieces(pieces_path) if "error" not in p}
    analyses = {a["id"]: a for a in read_pieces(entries_path)}
    ref_lens = reference_lengths(refs)
    if requests_path:
        reqs, srcs, skipped = load_requests(requests_path, pieces, split)
    else:
        reqs, srcs, skipped = build_requests(pieces, analyses, ref_lens, seeds, split, rewards)
        if arm != "soft":
            for req in reqs:
                req["settings"]["constraints"] = arm
        if target:
            # Bach's level as the target: "expo" = his exposition's own (the ceiling), "rest" = the rest of the
            # same fugue, scaled by the dev split's exposition/rest ratio (what the piece's character implies).
            expo_all = {a["id"]: a["exposition_end"] for a in analyses.values() if a.get("complete")}
            wanted = {p["id"] for p, _ in srcs}
            if target == "rest":  # the ratio needs every dev piece, whatever the split being run
                wanted |= {pid for pid, p in pieces.items() if split_of(p) == "dev"}
            levels = bach_levels([pieces[i] for i in sorted(wanted) if i in pieces], expo_all, fugue_lab, cli, rest=target == "rest")
            keep_r, keep_s = [], []
            for req, (p, seed) in zip(reqs, srcs):
                lv, nv = levels.get(p["id"]), req["settings"]["voices"]
                if lv is None:
                    t = None
                elif target == "expo":
                    t = lv["expo"]
                else:
                    ratio = rest_ratio(levels, pieces, p["id"], nv)
                    t = lv["rest"] * ratio if lv["rest"] is not None and ratio is not None else None
                if t is None:
                    skipped[p["id"]] = f"no {target} target"
                    continue
                req["settings"].update({"targetDissonance": round(t, 4), "targetControl": target_control})
                if target_tolerance is not None:
                    req["settings"]["targetTolerance"] = target_tolerance
                keep_r.append(req)
                keep_s.append((p, seed))
            reqs, srcs = keep_r, keep_s
    os.makedirs(os.path.dirname(os.path.abspath(out_prefix)), exist_ok=True)
    save_requests(out_prefix + "-requests.jsonl", reqs, srcs)
    res = run_cli(reqs, fugue_lab, cli, "generate")
    eng, failed = [], {}
    relax: dict[int, list[int]] = {}
    steer: list[tuple[int, dict]] = []
    for (p, seed), r, req in zip(srcs, res, reqs):
        if "error" in r:
            failed[p["id"]] = r["error"]
            continue
        r["settingsMeter"] = req["settings"]["meter"]
        relax.setdefault(req["settings"]["voices"], []).append(r.get("hardRelaxations", 0))
        if r.get("dissonance"):
            steer.append((req["settings"]["voices"], r["dissonance"]))
        eng.append(engine_piece(p, r, seed))
    used = sorted({e["source"] for e in eng})
    with open(out_prefix + "-engine.jsonl", "w", encoding="utf-8") as f:
        for e in eng:
            f.write(json.dumps(e) + "\n")
    expo = {a["id"]: a["exposition_end"] for a in analyses.values() if a.get("complete")}
    bach = [pieces[i] for i in used]
    sb = compute_rates(bach, fugue_lab, out_prefix + "-bach", RateOptions(exposition=expo), cli, "Bach's expositions (held-out set)")
    arms = sorted({req["settings"].get("constraints", "soft") for req in reqs}) or ["soft"]
    se = compute_rates(eng, fugue_lab, out_prefix + "-engine", RateOptions(keys="plan"), cli, f"Engine ({'/'.join(arms)}) on Bach's subjects ({len({sd for _, sd in srcs})} seeds)")
    lines = [f"split {split}: {len(used)} subjects ({sum(1 for i in used if i in ref_lens)} with Algomus subject lengths), {len(eng)} generated expositions"]
    if skipped:
        reasons: dict[str, int] = {}
        for w in skipped.values():
            reasons[w] = reasons.get(w, 0) + 1
        lines.append("skipped: " + ", ".join(f"{k} {v}" for k, v in sorted(reasons.items(), key=lambda kv: -kv[1])))
    if any(sum(v) for v in relax.values()):
        lines.append("hard-rule relaxations per exposition: " + ", ".join(
            f"{nv} voices {sum(v) / len(v):.2f} ({sum(1 for x in v if x)} of {len(v)} with any)" for nv, v in sorted(relax.items())))
    for nv in sorted({v for v, _ in steer}):
        ds = [d for v, d in steer if v == nv]
        t, a = [d["target"] for d in ds], [d["achieved"] for d in ds]
        r = statistics.correlation(t, a) if len(ds) > 2 and statistics.pstdev(t) and statistics.pstdev(a) else float("nan")
        lines.append(f"target, {nv} voices: hit {sum(1 for d in ds if d['hit'])} of {len(ds)}, mean |achieved - target| "
                     f"{statistics.mean(abs(x - y) for x, y in zip(a, t)):.2f}, r(target, achieved) {r:.2f}, mean tries "
                     f"{statistics.mean(d['tries'] for d in ds):.1f} (engine's own measure)")
    if failed:
        lines.append(f"engine failed on {len(failed)}: " + "; ".join(f"{k}: {v}" for k, v in list(failed.items())[:5]))
    return "\n".join(lines), sb, se
