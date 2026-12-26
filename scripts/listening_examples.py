"""Listening-test examples: the same exposition from each arm, as MIDI and audio.

For each subject (WTC I test split), take Bach's exposition and seed 1 of
each generator (no cherry-picking), write a type-1 MIDI file per clip, and
render an MP3 preview with one synthesized harpsichord, the same tempo per
subject and the same loudness, so the clips differ only in the notes.

    python scripts/listening_examples.py --out listening/examples

Needs numpy and ffmpeg for the audio (MIDI needs neither; pass --no-audio).
The MIDI files are the ones to re-render with a sampled instrument.
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fugue_research.llm import reply_piece  # noqa: E402
from fugue_research.voices import meter_for  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")

# Subject -> quarter-note tempo. Lesser-known WTC I fugues, 3 and 4 voices, Bach's level low and high.
SUBJECTS = {
    "BachJS-BWV848-2": 80,   # C# major, 3 voices, Bach 1.09 per bar; untargeted engine 0.40
    "BachJS-BWV858-2": 72,   # F# major, 3 voices, Bach 0.33; untargeted 0.80
    "BachJS-BWV861-2": 66,   # G minor, 4 voices, Bach 0.84; untargeted 1.48
    "BachJS-BWV868-2": 63,   # B major, 4 voices, Bach 1.16; untargeted 1.73
}
ARMS = {
    "bach": "Bach",
    "tgtexpo": "Engine, target = Bach's level",
    "soft": "Engine, no target",
    "gptrevised": "GPT, guided + checker feedback",
}
SEED = 1
SR = 44100


def jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


# ---------- clips ----------

def bach_clip(piece, entries):
    """Bach's exposition: from the bar of the first entry to the exposition's end, notes cut at the end."""
    m = piece["meter"]
    bar = m["beatTicks"] * m["beatsPerBar"]
    first = entries["subject"][0]["start"]
    t0 = first - first % bar
    end = entries["exposition_end"]
    voices = []
    for v in piece["voices"]:
        out = [{"pitch": n["pitch"], "start": n["start"] - t0, "dur": min(n["start"] + n["dur"], end) - n["start"]}
               for n in v if t0 <= n["start"] < end]
        voices.append(out)
    return {"tpq": piece["ticksPerQuarter"], "meter": (m["numerator"], m["denominator"]), "voices": voices}


def piece_clip(p):
    return {"tpq": p["ticksPerQuarter"], "meter": (p["meter"]["numerator"], p["meter"]["denominator"]),
            "voices": [[dict(n) for n in v] for v in p["voices"]]}


def load_clips(split="test"):
    pieces = {p["id"]: p for p in jsonl(os.path.join(ROOT, "data/processed/mcma-fugues.jsonl"))}
    entries = {e["id"]: e for e in jsonl(os.path.join(ROOT, "data/processed/mcma-entries.jsonl"))}
    runs = os.path.join(ROOT, "runs")
    clips = {}
    for sid in SUBJECTS:
        c = {"bach": bach_clip(pieces[sid], entries[sid])}
        for arm in ("tgtexpo", "soft"):
            want = f"{sid}-engine-s{SEED}"
            p = next(p for p in jsonl(f"{runs}/arm-{split}-{arm}-engine.jsonl") if p["id"] == want)
            c[arm] = piece_clip(p)
        prompts = {(p["id"], p["seed"]): p for p in jsonl(f"{runs}/arm-{split}-gptrevised-prompts.jsonl")}
        resp = {(r["id"], r["seed"]): r for r in jsonl(f"{runs}/arm-{split}-gptrevised-responses.jsonl") if "response" in r}
        p, why = reply_piece(pieces[sid], prompts[(sid, SEED)]["request"], SEED, resp[(sid, SEED)]["response"])
        if p is None:
            print(f"  {sid}: GPT reply not usable ({why}); skipped", file=sys.stderr)
        else:
            c["gptrevised"] = piece_clip(p)
        clips[sid] = c
    return clips


# ---------- MIDI ----------

def vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def track(events):
    body, last = b"", 0
    for t, data in sorted(events, key=lambda e: (e[0], e[1][0] & 0xF0 == 0x90)):  # note-offs before note-ons
        body += vlq(t - last) + data
        last = t
    body += vlq(0) + b"\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(body)) + body


def write_midi(path, clip, qbpm, name, program=6):
    tpq = clip["tpq"]
    num, den = clip["meter"]
    tempo = round(60_000_000 / qbpm)
    meta = [(0, b"\xff\x03" + vlq(len(name.encode())) + name.encode()),
            (0, b"\xff\x51\x03" + tempo.to_bytes(3, "big")),
            # Clocks per metronome click = one metric beat (36 for the dotted quarter of x/8, as the engine writes).
            (0, b"\xff\x58\x04" + bytes([num, den.bit_length() - 1, 24 * meter_for(num, den, tpq).beat_ticks // tpq, 8]))]
    tracks = [track(meta)]
    for ch, v in enumerate(clip["voices"]):
        ev = [(0, bytes([0xC0 | ch, program]))]
        for n in v:
            if n["dur"] <= 0:
                continue
            ev.append((n["start"], bytes([0x90 | ch, n["pitch"], 80])))
            ev.append((n["start"] + n["dur"], bytes([0x80 | ch, n["pitch"], 0])))
        tracks.append(track(ev))
    with open(path, "wb") as f:
        f.write(b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), tpq) + b"".join(tracks))


# ---------- audio ----------

def render(clip, qbpm, np):
    """A plucked, two-choir harpsichord (8' and a quieter 4'), damped at note-off, in a small room."""
    spt = 60 / qbpm / clip["tpq"]
    n_voices = len(clip["voices"])
    end = max((n["start"] + n["dur"] for v in clip["voices"] for n in v), default=0) * spt
    total = int((end + 2.0) * SR)
    out = np.zeros((2, total))
    rng = np.random.default_rng(0)
    pans = np.linspace(-0.45, 0.45, n_voices) if n_voices > 1 else [0.0]
    for vi, v in enumerate(clip["voices"]):
        gl, gr = np.cos((pans[vi] + 1) * np.pi / 4), np.sin((pans[vi] + 1) * np.pi / 4)
        for n in v:
            if n["dur"] <= 0:
                continue
            f0 = 440 * 2 ** ((n["pitch"] - 69) / 12)
            on = n["start"] * spt
            hold = max(0.05, n["dur"] * spt * 0.93)  # slightly detached, as a player would
            length = hold + 0.25
            t = np.arange(int(length * SR)) / SR
            sig = np.zeros_like(t)
            for choir, gain, det in ((1, 1.0, 1.0), (2, 0.35, 1.0007)):
                f = f0 * choir * det
                kmax = int(min(40, (SR / 2.2) / f))
                for k in range(1, kmax + 1):
                    fk = f * k * (1 + 0.00008 * k * k)               # slight string stiffness
                    amp = abs(np.sin(np.pi * k * 0.12)) / k            # plucked near the end of the string
                    tau = 1.8 / (1 + 0.35 * k) * (220 / max(f, 110)) ** 0.5
                    sig += gain * amp * np.exp(-t / tau) * np.sin(2 * np.pi * fk * t + rng.uniform(0, 6.3))
            pluck = rng.standard_normal(int(0.006 * SR)) * np.exp(-np.arange(int(0.006 * SR)) / (0.0015 * SR))
            sig[:len(pluck)] += 0.25 * pluck
            env = np.ones_like(t)
            env[: int(0.002 * SR)] = np.linspace(0, 1, int(0.002 * SR))
            rel = t >= hold
            env[rel] = np.exp(-(t[rel] - hold) / 0.035)                 # the damper
            sig *= env
            i = int(on * SR)
            j = min(total, i + len(sig))
            out[0, i:j] += gl * sig[: j - i]
            out[1, i:j] += gr * sig[: j - i]
    # room: decaying, darkening noise
    ir_len = int(1.4 * SR)
    tt = np.arange(ir_len) / SR
    ir = rng.standard_normal((2, ir_len)) * np.exp(-tt / 0.32)
    ir = np.cumsum(ir, axis=1) * 0.02
    ir -= ir.mean(axis=1, keepdims=True)
    ir *= np.exp(-tt / 0.32)
    ir[:, 0] = 0
    nfft = 1 << int(np.ceil(np.log2(total + ir_len)))
    wet = np.fft.irfft(np.fft.rfft(out, nfft) * np.fft.rfft(ir, nfft), nfft)[:, :total]
    wet *= np.sqrt((out ** 2).mean() / max((wet ** 2).mean(), 1e-12))
    mix = out + 0.28 * wet
    # same loudness for every clip, then a soft peak limit
    mix *= 10 ** (-20 / 20) / max(np.sqrt((mix ** 2).mean()), 1e-9)
    mix = np.tanh(mix * 1.2) / np.tanh(1.2)
    return mix


def write_audio(path, mix, np):
    pcm = (np.clip(mix, -1, 1).T * 32767).astype("<i2")
    with tempfile.NamedTemporaryFile(suffix=".raw", delete=False) as f:
        f.write(pcm.tobytes())
        raw = f.name
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", raw,
                    "-codec:a", "libmp3lame", "-q:a", "2", path], check=True)
    os.unlink(raw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "listening/examples"))
    ap.add_argument("--no-audio", action="store_true")
    a = ap.parse_args()
    np = None
    if not a.no_audio:
        import numpy as np  # noqa: F811
    clips = load_clips()
    manifest = []
    for sid, arms in clips.items():
        bwv = sid.split("-")[1]
        os.makedirs(os.path.join(a.out, bwv), exist_ok=True)
        for arm, clip in arms.items():
            base = os.path.join(a.out, bwv, arm)
            write_midi(base + ".mid", clip, SUBJECTS[sid], f"{bwv} {ARMS[arm]}")
            secs = max((n["start"] + n["dur"] for v in clip["voices"] for n in v), default=0) * 60 / SUBJECTS[sid] / clip["tpq"]
            notes = sum(len(v) for v in clip["voices"])
            if np is not None:
                write_audio(base + ".mp3", render(clip, SUBJECTS[sid], np), np)
            manifest.append({"subject": sid, "bwv": bwv, "arm": arm, "label": ARMS[arm], "seed": None if arm == "bach" else SEED,
                             "voices": len(clip["voices"]), "notes": notes, "seconds": round(secs, 1), "quarterBpm": SUBJECTS[sid],
                             "midi": f"{bwv}/{arm}.mid", "audio": None if np is None else f"{bwv}/{arm}.mp3"})
            print(f"{bwv} {arm:10s} {len(clip['voices'])}v {notes:4d} notes {secs:5.1f} s")
    with open(os.path.join(a.out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1)


if __name__ == "__main__":
    main()
