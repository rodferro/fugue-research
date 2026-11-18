"""Find a fugue's subject, its entries, the exposition and the countersubject.

Works on voice-separated pieces (ingest JSONL), in the spirit of Giraud,
Groult & Levé (CMMR 2012; CMJ 2015): notes are compared by diatonic interval,
so a tonal answer, which changes a fifth into a fourth near the start, still
matches its subject.

1. Subject: the first voice plays alone until the second voice enters with
   the answer. The subject is the longest prefix of the first voice that the
   second voice repeats (intervals and rhythm), which drops a codetta and
   allows an answer that enters before the subject has ended.
2. Entries: every place in any voice where the subject's pattern recurs, with
   a little tolerance in the head (tonal answers) and in the body.
3. Exposition: the first entry of each voice, in order. Its end is the end of
   the last voice's first entry.
4. Countersubject: what the previous voice plays during the second entry,
   and whether it comes back during the third.
"""
from __future__ import annotations

import statistics
from dataclasses import asdict, dataclass, field

# Semitones above the tonic -> scale degree (chromatic notes take the nearest
# degree below, except the tritone, which counts as a raised fourth).
DEGREE = [0, 1, 1, 2, 2, 3, 3, 4, 5, 5, 6, 6]
HEAD = 4  # intervals at the start where a tonal answer may differ (C minor, BWV 847, mutates at the 3rd)
MAX_HEAD_CHANGES = 2


def dpitch(pitch: int, tonic: int) -> int:
    octave, rel = divmod(pitch - tonic, 12)
    return 7 * octave + DEGREE[rel]


@dataclass
class Match:
    ok: bool
    head_changes: int = 0  # head intervals that differ (allowed: tonal mutation)
    body_errors: int = 0  # body intervals or rhythms that differ
    exact: bool = False  # every interval equal in semitones (a real transposition)


def _shape(notes: list[dict], tonic: int) -> tuple[list[int], list[int], list[int]]:
    """Semitone intervals, diatonic intervals and inter-onset intervals of a melodic line."""
    si = [b["pitch"] - a["pitch"] for a, b in zip(notes, notes[1:])]
    di = [dpitch(b["pitch"], tonic) - dpitch(a["pitch"], tonic) for a, b in zip(notes, notes[1:])]
    ioi = [b["start"] - a["start"] for a, b in zip(notes, notes[1:])]
    return si, di, ioi


def compare(subject: list[dict], cand: list[dict], tonic: int, tolerance: int, invert: bool = False, scale: float = 1.0) -> Match:
    """Does `cand` (same number of notes) state the subject's pattern?

    `invert` mirrors the intervals (an inverted entry); `scale` stretches the
    rhythm (2 = augmentation, 0.5 = diminution).
    """
    n = len(subject)
    if len(cand) != n or n < 2:
        return Match(False)
    ssi, sdi, sioi = _shape(subject, tonic)
    csi, cdi, cioi = _shape(cand, tonic)
    sign = -1 if invert else 1
    head = body = 0
    exact = True
    for k in range(n - 1):
        semis_eq = sign * ssi[k] == csi[k]
        dia_eq = sign * sdi[k] == cdi[k]
        exact &= semis_eq
        if not (semis_eq or dia_eq):
            if k < HEAD and abs(sign * sdi[k] - cdi[k]) <= 1:
                head += 1
                if head > MAX_HEAD_CHANGES:
                    return Match(False)
            elif k < HEAD:
                return Match(False)
            else:
                body += 1
        # Rhythm: inter-onset intervals, except the first note (a tonal answer may
        # lengthen or shorten it) and the last (it has no successor).
        if 1 <= k < n - 1 and sioi[k] * scale != cioi[k]:
            body += 1
    return Match(body <= tolerance, head, body, exact)


def tolerance_for(n: int) -> int:
    return max(1, round(0.12 * (n - 1)))


@dataclass
class Entry:
    voice: int
    index: int  # index of the first note in the voice
    start: int
    end: int
    transposition: int  # semitones from the subject (median over the body)
    role: str  # "subject" (tonic), "answer" (dominant), or "other"
    kind: str  # "real", "tonal" (only head intervals changed) or "modified"
    errors: int


@dataclass
class Analysis:
    id: str
    key: dict | None
    subject: list[dict] = field(default_factory=list)
    subject_voice: int = -1
    entries: list[Entry] = field(default_factory=list)
    exposition: list[Entry] = field(default_factory=list)
    exposition_end: int | None = None
    complete: bool = False  # every voice has a first entry, starting with its first note
    countersubject: dict | None = None
    warnings: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        d = asdict(self)
        return d


def _prefix(cand: list[dict], other: list[dict], tonic: int, tol: int, min_notes: int) -> int | None:
    for L in range(min(len(cand), len(other)), min_notes - 1, -1):
        if compare(cand[:L], other[:L], tonic, tol).ok:
            return L
    return None


def find_subject(voices: list[list[dict]], tonic: int, min_notes: int = 4) -> tuple[int, list[dict], int, str | None]:
    """(subject voice, subject notes, answer voice, warning).

    The subject is the longest prefix of the first voice that the answer
    repeats. When a third voice enters, it must repeat it too: the answer
    often keeps imitating past the subject's end, and the shorter of the two
    matches is closer to the end analysts mark (Algomus WTC I: 14 of 23 ends
    within a beat, against 12 with the answer alone). A third entry that
    repeats less than three quarters of the answer's match is treated as
    altered and ignored.
    """
    firsts = sorted((v[0]["start"], i) for i, v in enumerate(voices) if v)
    if len(firsts) < 2:
        return -1, [], -1, "fewer than two voices"
    (t1, v1), (t2, v2) = firsts[0], firsts[1]
    if t1 == t2:
        return -1, [], -1, "two voices start together; no solo subject"
    span = t2 - t1
    cand = [n for n in voices[v1] if n["start"] < t2 + span // 2]
    warn = None
    L = _prefix(cand, voices[v2], tonic, 0, min_notes)
    if L is None:
        L = _prefix(cand, voices[v2], tonic, 1, min_notes)
        warn = "subject found only with one mismatch against the answer"
    if L is None:
        sub = [n for n in voices[v1] if n["start"] < t2]
        return v1, sub, v2, "the answer does not repeat the subject's opening; using everything before the second entry"
    if len(firsts) > 2:
        L3 = _prefix(cand[:L], voices[firsts[2][1]], tonic, 1, min_notes)
        if L3 is not None and L3 >= 0.75 * L:
            L = L3
    return v1, cand[:L], v2, warn


def find_entries(voices: list[list[dict]], subject: list[dict], tonic: int) -> list[Entry]:
    n = len(subject)
    tol = tolerance_for(n)
    out: list[Entry] = []
    for vi, v in enumerate(voices):
        j = 0
        while j + n <= len(v):
            m = compare(subject, v[j:j + n], tonic, tol)
            if m.ok:
                diffs = [v[j + k]["pitch"] - subject[k]["pitch"] for k in range(HEAD, n)] or [v[j]["pitch"] - subject[0]["pitch"]]
                tr = int(statistics.median(diffs))
                role = {0: "subject", 7: "answer", 5: "answer"}.get(tr % 12, "other")
                if role == "answer" and tr % 12 == 5 and tr > 0:
                    role = "other"  # a fourth up is a subdominant entry, not the answer
                kind = "real" if m.exact else ("tonal" if m.body_errors == 0 and m.head_changes > 0 else "modified")
                last = v[j + n - 1]
                out.append(Entry(vi, j, v[j]["start"], last["start"] + last["dur"], tr, role, kind, m.body_errors))
                j += n - 1
            else:
                j += 1
    out.sort(key=lambda e: (e.start, e.voice))
    return out


VARIANTS = [  # (kind, invert, scale), tried in order where a voice enters
    ("inverted", True, 1.0),
    ("augmented", False, 2.0),
    ("diminished", False, 0.5),
    ("inverted-augmented", True, 2.0),
    ("inverted-diminished", True, 0.5),
]


def entry_at_first_note(line: list[dict], voice: int, subject: list[dict], tonic: int) -> Entry | None:
    """The entry a voice opens with, when the plain search found none there.

    Tries the subject transformed (inversion, augmentation, diminution), then a
    partial entry: only the first half of the subject (at least 4 notes), which
    catches exposition entries whose end Bach alters.
    """
    n = len(subject)

    def make(kind: str, m_len: int, errors: int, tr: int) -> Entry:
        last = line[m_len - 1]
        role = {0: "subject", 7: "answer", 5: "answer"}.get(tr % 12, "other") if not kind.startswith("inverted") else "inversion"
        return Entry(voice, 0, line[0]["start"], last["start"] + last["dur"], tr, role, kind, errors)

    for kind, inv, scale in VARIANTS:
        if len(line) >= n:
            m = compare(subject, line[:n], tonic, tolerance_for(n), inv, scale)
            if m.ok:
                return make(kind, n, m.body_errors, line[0]["pitch"] - subject[0]["pitch"])
    half = max(4, n // 2)
    if len(line) >= half and half < n:
        m = compare(subject[:half], line[:half], tonic, tolerance_for(half))
        if m.ok:
            diffs = [line[k]["pitch"] - subject[k]["pitch"] for k in range(min(HEAD, half - 1), half)]
            return make("partial", half, m.body_errors, int(statistics.median(diffs)))
    return None


def _segment(line: list[dict], start: int, end: int) -> list[dict]:
    return [n for n in line if start <= n["start"] < end]


def similarity(a: list[dict], b: list[dict], tonic: int) -> float:
    """Share of matching intervals (diatonic or exact) between two melodic fragments, aligned note by note."""
    m = min(len(a), len(b))
    if m < 3:
        return 0.0
    same = 0
    for k in range(m - 1):
        sa, sb = a[k + 1]["pitch"] - a[k]["pitch"], b[k + 1]["pitch"] - b[k]["pitch"]
        da = dpitch(a[k + 1]["pitch"], tonic) - dpitch(a[k]["pitch"], tonic)
        db = dpitch(b[k + 1]["pitch"], tonic) - dpitch(b[k]["pitch"], tonic)
        same += sa == sb or da == db
    return same / (m - 1)


def analyze(piece: dict, key: dict | None) -> Analysis:
    a = Analysis(piece["id"], key)
    voices = piece["voices"]
    tonic = key["tonic"] if key else 0
    if key is None:
        a.warnings.append("no key; intervals read in C")
    sv, subject, av, warn = find_subject(voices, tonic)
    if warn:
        a.warnings.append(warn)
    if not subject:
        return a
    a.subject, a.subject_voice = subject, sv
    a.entries = find_entries(voices, subject, tonic)
    firsts = {i: v[0]["start"] for i, v in enumerate(voices) if v}
    seen: set[int] = set()
    for e in a.entries:
        if e.voice not in seen:
            if e.start != firsts[e.voice]:
                alt = entry_at_first_note(voices[e.voice], e.voice, subject, tonic)
                if alt is not None:
                    e = alt
            seen.add(e.voice)
            a.exposition.append(e)
        if len(seen) == len(firsts):
            break
    for vi in sorted(set(firsts) - seen):
        alt = entry_at_first_note(voices[vi], vi, subject, tonic)
        if alt is not None:
            seen.add(vi)
            a.exposition.append(alt)
    a.exposition.sort(key=lambda e: (e.start, e.voice))
    order_ok = all(e.start == firsts[e.voice] for e in a.exposition)
    a.complete = len(seen) == len(firsts) and order_ok
    if len(seen) < len(firsts):
        a.warnings.append(f"no entry found for voice(s) {sorted(set(firsts) - seen)}")
    elif not order_ok:
        late = [e.voice for e in a.exposition if e.start != firsts[e.voice]]
        a.warnings.append(f"voice(s) {late} enter before their first entry is found")
    if a.complete:
        a.exposition_end = max(e.end for e in a.exposition)
        if len(a.exposition) >= 3:
            e1, e2, e3 = a.exposition[:3]
            cs = _segment(voices[e1.voice], e2.start, e2.end)
            cs2 = _segment(voices[e2.voice], e3.start, e3.end)
            sim = similarity(cs, cs2, tonic)
            a.countersubject = {"voice": e1.voice, "notes": len(cs), "similarityAtThirdEntry": round(sim, 3), "recurs": sim >= 0.75}
    return a


def answer_check(analyses: list[Analysis], fugue_lab: str, cli: str) -> list[dict]:
    """Compare each Bach answer (second exposition entry) with Fugue Lab's own answer to the same subject.

    The engine decides real vs tonal and the mutation point itself
    (`fugue-cli answer`, type tonal, automatic mutation), so this measures
    how often Fugue Lab would answer the subject the way Bach did.
    Pitch classes are compared, since the answer's octave depends on the voice.
    """
    from .rates import run_cli

    todo = [a for a in analyses if a.complete and len(a.exposition) >= 2 and a.exposition[1].role == "answer" and a.key]
    reqs = []
    for a in todo:
        t0 = a.subject[0]["start"]
        reqs.append({"subject": [{"pitch": n["pitch"], "start": n["start"] - t0, "dur": n["dur"]} for n in a.subject], "key": a.key, "type": "tonal"})
    res = run_cli(reqs, fugue_lab, cli, "answer") if reqs else []
    out = []
    for a, r, req in zip(todo, res, reqs):
        e = a.exposition[1]
        bach = [n["pitch"] % 12 for n in a.voices_cache[e.voice][e.index:e.index + len(a.subject)]]
        real = [(n["pitch"] + 7) % 12 for n in a.subject]
        engine = [n["pitch"] % 12 for n in r.get("notes", [])][: len(bach)]
        out.append({
            "id": a.id,
            "bach": "real" if bach == real else ("tonal" if e.kind == "tonal" else e.kind),
            "engineType": "real" if engine == real else "tonal",
            "agree": engine == bach,
            "error": r.get("error", ""),
        })
    return out


def run(pieces: list[dict], out_path: str, fugue_lab: str | None, cli: str) -> str:
    """Analyze every piece, write JSONL, and return a text summary."""
    import json
    import os
    from collections import Counter

    from .keys import key_from_title

    analyses = []
    for p in pieces:
        if "error" in p:
            continue
        a = analyze(p, key_from_title(p.get("title", ""), p.get("collection", "")))
        a.voices_cache = p["voices"]  # type: ignore[attr-defined]
        analyses.append(a)
    checks = answer_check(analyses, fugue_lab, cli) if fugue_lab else []
    by_id = {c["id"]: c for c in checks}
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        for a in analyses:
            d = a.to_json()
            d["answerCheck"] = by_id.get(a.id)
            f.write(json.dumps(d) + "\n")
    n = len(analyses)
    complete = [a for a in analyses if a.complete]
    lines = [f"{n} pieces; complete expositions: {len(complete)} ({100 * len(complete) / max(n, 1):.0f}%)"]
    lines.append("second entry roles: " + ", ".join(f"{k} {v}" for k, v in Counter(a.exposition[1].role for a in complete if len(a.exposition) > 1).most_common()))
    lines.append("second entry kinds: " + ", ".join(f"{k} {v}" for k, v in Counter(a.exposition[1].kind for a in complete if len(a.exposition) > 1).most_common()))
    lines.append("subject length (notes): median " + str(statistics.median(len(a.subject) for a in analyses if a.subject)))
    cs = [a.countersubject for a in complete if a.countersubject]
    if cs:
        lines.append(f"countersubject returns at the third entry: {sum(c['recurs'] for c in cs)} of {len(cs)}")
    if checks:
        ok = [c for c in checks if not c["error"]]
        lines.append(f"Fugue Lab answers like Bach: {sum(c['agree'] for c in ok)} of {len(ok)} "
                     f"(Bach real {sum(c['bach'] == 'real' for c in ok)}, tonal {sum(c['bach'] == 'tonal' for c in ok)}; "
                     f"disagreements: " + ", ".join(f"{c['id']} (Bach {c['bach']}, engine {c['engineType']})" for c in ok if not c["agree"]) + ")")
    bad = [a for a in analyses if not a.complete]
    if bad:
        lines.append("incomplete: " + "; ".join(f"{a.id}: {a.warnings[-1] if a.warnings else '?'}" for a in bad))
    return "\n".join(lines)
