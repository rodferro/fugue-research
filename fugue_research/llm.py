"""Language-model arm of the held-out test: the same requests the engine gets, asked in ABC.

Three steps, so the slow and paid one can be resumed and run anywhere:

    prompts  saved heldout requests -> <out>-prompts.jsonl  {id, seed, prompt}
    ask      prompts -> <out>-responses.jsonl  {id, seed, response}   (skips pairs already answered)
    rate     responses -> parse, check, find the exposition, rate like Bach -> <out>-engine.* and <out>-bach.*

A reply is rated only if it parses, has the right number of voices and states the subject unchanged in
the first voice to enter. The exposition is then found with the same entry-finder that was run on Bach,
and both are rated with the same options (title key, local key plan, cropped to the exposition).
"""
from __future__ import annotations

import json
import os
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction

from .abc import AbcError, extract, key_fifths, key_name, parse, write_voice
from .voices import meter_for

TPQ = 48  # replies are read on a 48-tick grid (32nd-note triplets fit)

PROMPT = """Write the exposition of a fugue in the style of J. S. Bach, in ABC notation.

The subject, as it must appear in the first voice to enter (it starts at this point in the bar):

```
M:{meter}
L:1/8
K:{key}
{subject}
```

- {n} voices, numbered from the highest: V:1 is the highest voice, V:{n} the lowest.
- Entry order: {order}. Voice {first} states the subject exactly as given above, at the very start
  (you may move it by whole octaves to suit the voice's range).
- Each other voice then enters in turn with the answer or the subject, as Bach would (real or tonal
  answer, at the usual intervals). Voices that have entered go on in counterpoint (a countersubject,
  free counterpoint); voices that have not entered yet are silent.
- Stop when the last voice has finished its entry: no episode and no extra cadence after it.

Reply with one ABC code block and nothing else. Use exactly these header lines: X:1, M:{meter}, L:1/8,
K:{key}, then for each voice a line `V:k` followed by that voice's music, from V:1 to V:{n}. One note at a
time in each voice (no chords), rests (z) for silence, bar lines in every voice, and every voice the same
total length. Don't use repeat signs.
"""


def prompt_for(req: dict) -> str:
    s = req["settings"]
    tq = s["ticksPerQuarter"]
    num, den = (int(x) for x in s["meter"].split("/"))
    bar = tq * 4 * num // den
    key = s.get("key") or {"tonic": 0, "mode": "major"}
    k = key_name(key)
    fifths = key_fifths(k)
    subject = write_voice(req["subject"], bar, tq // 2, fifths, key.get("mode") == "minor" or fifths >= 0)
    order = s["entryOrder"]
    return PROMPT.format(meter=s["meter"], key=k, subject=subject, n=s["voices"],
                         order=", ".join(f"V:{v + 1}" for v in order), first=order[0] + 1)


def write_prompts(requests_path: str, out_prefix: str) -> int:
    n = 0
    os.makedirs(os.path.dirname(os.path.abspath(out_prefix)), exist_ok=True)
    with open(requests_path, encoding="utf-8") as f, open(out_prefix + "-prompts.jsonl", "w", encoding="utf-8") as g:
        for line in f:
            if line.strip():
                row = json.loads(line)
                g.write(json.dumps({"id": row["id"], "seed": row["seed"], "request": row["request"], "prompt": prompt_for(row["request"])}) + "\n")
                n += 1
    return n


def _read_jsonl(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def ask_command(cmd: str, prompt: str, timeout: int = 900) -> str:
    r = subprocess.run(cmd, shell=True, input=prompt, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        msg = (r.stderr.strip() or r.stdout.strip())[:300]  # claude -p reports some errors on stdout
        raise RuntimeError(f"exit {r.returncode}: {msg}")
    return r.stdout


def ask_anthropic(model: str, prompt: str, max_tokens: int = 16000) -> str:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    body = json.dumps({"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", body, {
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        data = json.load(r)
    return "".join(b.get("text", "") for b in data.get("content", []))


def ask(out_prefix: str, backend: str, target: str, jobs: int = 1, limit: int | None = None) -> str:
    """Answer every prompt not answered yet. backend "command": `target` is a shell command reading the
    prompt on stdin (e.g. "claude -p"); backend "anthropic": `target` is a model name."""
    prompts = _read_jsonl(out_prefix + "-prompts.jsonl")
    done = {(r["id"], r["seed"]) for r in _read_jsonl(out_prefix + "-responses.jsonl") if "response" in r}
    todo = [p for p in prompts if (p["id"], p["seed"]) not in done][:limit]

    def one(p: dict) -> dict:
        try:
            text = ask_command(target, p["prompt"]) if backend == "command" else ask_anthropic(target, p["prompt"])
            return {"id": p["id"], "seed": p["seed"], "backend": backend, "target": target, "response": text}
        except Exception as e:  # noqa: BLE001 — recorded and retried on the next run
            return {"id": p["id"], "seed": p["seed"], "backend": backend, "target": target, "error": str(e)}

    ok = errors = streak = 0
    with open(out_prefix + "-responses.jsonl", "a", encoding="utf-8") as f, ThreadPoolExecutor(jobs) as ex:
        for i, r in enumerate(ex.map(one, todo), 1):
            f.write(json.dumps(r) + "\n")
            f.flush()
            ok += "response" in r
            errors += "error" in r
            streak = streak + 1 if "error" in r else 0
            print(f"[{i}/{len(todo)}] {r['id']} s{r['seed']}: " + ("ok" if "response" in r else r["error"][:120]), flush=True)
            if streak >= 5:
                print("5 errors in a row: stopping (usage limit, or a broken command?)", flush=True)
                ex.shutdown(cancel_futures=True)
                break
    return f"asked {ok + errors} ({ok} answered, {errors} errors); {len(done) + ok} of {len(prompts)} answered in all"


def subject_kept(voice: list[dict], req: dict) -> bool:
    """The first entry's opening notes equal the given subject, up to whole octaves (onsets, lengths; the last note may be longer)."""
    k = TPQ // req["settings"]["ticksPerQuarter"]
    want = [(n["pitch"], n["start"] * k, n["dur"] * k) for n in req["subject"]]
    if len(voice) < len(want):
        return False
    shift = voice[0]["pitch"] - want[0][0]  # whole octaves allowed, as the engine places entries by range
    if shift % 12:
        return False
    got = [(n["pitch"] - shift, n["start"], n["dur"]) for n in voice[:len(want)]]
    return got[:-1] == want[:-1] and got[-1][:2] == want[-1][:2] and got[-1][2] >= want[-1][2]


def reply_piece(src: dict, req: dict, seed: int, text: str) -> tuple[dict | None, str]:
    """The reply as an ingest-style piece, or (None, why it can't be rated)."""
    s = req["settings"]
    try:
        r = parse(extract(text), TPQ)
    except AbcError as e:
        return None, f"ABC: {e}"
    voices = r["voices"]
    if len(voices) != s["voices"]:
        return None, f"{len(voices)} voices, not {s['voices']}"
    if r["meter"].replace(" ", "") != s["meter"]:
        return None, f"meter {r['meter']}"
    first = s["entryOrder"][0]
    if not subject_kept(voices[first], req):
        return None, "subject changed"
    num, den = (int(x) for x in s["meter"].split("/"))
    mt = meter_for(num, den, TPQ)
    length = max((n["start"] + n["dur"] for v in voices for n in v), default=0)
    return {
        "id": f"{src['id']}-engine-s{seed}", "source": src["id"], "collection": src.get("collection", ""),
        "title": src.get("title", ""), "ticksPerQuarter": TPQ,
        "meter": {"numerator": num, "denominator": den, "beatTicks": mt.beat_ticks, "beatsPerBar": mt.beats_per_bar, "changes": 0},
        "length": length, "voices": voices, "warnings": [], "stats": {},
    }, ""


def copied_from_bach(piece: dict, bach: dict, bach_subject_start: int, bach_end: int | None, req: dict,
                     entries: list[tuple[int, int, int]] = ()) -> float:
    """Share of the reply's notes outside its exposition entries (voice, start, end) that are also in
    Bach's exposition (same pitch, same onset in the engine's time), any voice. Entries are left out
    because any correct exposition shares them; what is left (countersubject, free counterpoint) is
    the model's own. High values mean it recalled the piece."""
    from .heldout import engine_meter
    m = bach["meter"]
    f = Fraction(engine_meter(m["numerator"], m["denominator"])[2]).limit_denominator(16)
    q = bach["ticksPerQuarter"]
    sub = req["subject"]
    k = TPQ // req["settings"]["ticksPerQuarter"]
    sub_end = (sub[-1]["start"] + sub[-1]["dur"]) * k
    # Align on the subject: Bach's subject onset, mapped to engine time, is the reply's subject onset.
    shift = sub[0]["start"] * k - bach_subject_start * f * TPQ / q
    bset = {(n["pitch"], n["start"] * f * TPQ / q + shift) for v in bach["voices"] for n in v
            if bach_end is None or n["start"] < bach_end}
    first = req["settings"]["entryOrder"][0]
    spans = list(entries) or [(first, 0, sub_end)]
    mine = [(n["pitch"], Fraction(n["start"])) for i, v in enumerate(piece["voices"]) for n in v
            if not any(i == ev and es <= n["start"] < ee for ev, es, ee in spans)]
    return sum(1 for x in mine if x in bset) / len(mine) if mine else 0.0


def rate(out_prefix: str, pieces_path: str, entries_path: str, fugue_lab: str, cli: str) -> tuple[str, dict | None, dict | None]:
    from .entries import analyze
    from .ingest import read_pieces
    from .keys import key_from_title
    from .rates import RateOptions, compute_rates

    pieces = {p["id"]: p for p in read_pieces(pieces_path) if "error" not in p}
    analyses = {a["id"]: a for a in read_pieces(entries_path)}
    prompts = {(p["id"], p["seed"]): p for p in _read_jsonl(out_prefix + "-prompts.jsonl")}
    latest: dict[tuple[str, int], dict] = {}
    for r in _read_jsonl(out_prefix + "-responses.jsonl"):
        if "response" in r:
            latest[(r["id"], r["seed"])] = r
    rated, ends, why, copies, rows = [], {}, {}, [], []
    for (pid, seed), r in sorted(latest.items()):
        src, p = pieces.get(pid), prompts.get((pid, seed))
        if src is None or p is None:
            continue
        piece, reason = reply_piece(src, p["request"], seed, r["response"])
        if piece is not None:
            key = key_from_title(src.get("title", ""), src.get("collection", ""))
            a = analyze(piece, key)
            req = p["request"]
            k = TPQ // req["settings"]["ticksPerQuarter"]
            sub_len = (req["subject"][-1]["start"] + req["subject"][-1]["dur"] - req["subject"][0]["start"]) * k
            if not a.complete:
                piece, reason = None, "exposition not found" + (f" ({a.warnings[0]})" if a.warnings else "")
            elif any(e.start + sub_len > piece["length"] for e in a.exposition):
                piece, reason = None, "last entry cut off"  # the reply stops before an entry could finish
            else:
                ends[piece["id"]] = a.exposition_end
                order = [e.voice for e in a.exposition]
                an = analyses.get(pid, {})
                spans = [(e.voice, e.start, e.end) for e in a.exposition]
                cp = copied_from_bach(piece, src, an["subject"][0]["start"], an.get("exposition_end"), p["request"], spans) if an.get("subject") else 0.0
                copies.append(cp)
                rows.append({"id": piece["id"], "orderAsAsked": order == p["request"]["settings"]["entryOrder"], "copiedFromBach": round(cp, 3)})
                rated.append(piece)
        if piece is None:
            kind = "ABC error" if reason.startswith("ABC") else reason.split(" (")[0]
            why[kind] = why.get(kind, 0) + 1
            rows.append({"id": f"{pid}-engine-s{seed}", "failed": reason})
    with open(out_prefix + "-checks.jsonl", "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    lines = [f"{len(latest)} replies, {len(rated)} rated"]
    if why:
        lines.append("not rated: " + ", ".join(f"{k} {v}" for k, v in sorted(why.items(), key=lambda kv: -kv[1])))
    if copies:
        lines.append(f"notes copied from Bach's exposition: mean {sum(copies) / len(copies):.2f}, "
                     f"{sum(1 for c in copies if c >= 0.5)} replies at 0.5 or more")
        lines.append(f"entry order as asked: {sum(1 for r in rows if r.get('orderAsAsked'))} of {len(rated)}")
    if not rated:
        return "\n".join(lines), None, None
    used = sorted({p["source"] for p in rated})
    expo = {a["id"]: a["exposition_end"] for a in analyses.values() if a.get("complete")}
    sb = compute_rates([pieces[i] for i in used], fugue_lab, out_prefix + "-bach", RateOptions(exposition=expo), cli, "Bach's expositions (subjects the model answered)")
    se = compute_rates(rated, fugue_lab, out_prefix + "-engine", RateOptions(exposition=ends), cli, "Language model on Bach's subjects")
    return "\n".join(lines), sb, se
