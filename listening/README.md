# Listening test: example clips

`examples/` holds the same exposition from four arms for four WTC I subjects
(the held-out test split), as MIDI and as an MP3 preview. Made by:

    python scripts/listening_examples.py --out listening/examples

The clips are adapted from MCMA and licensed CC BY-NC-SA 4.0; see
[DATA_LICENSE.md](../DATA_LICENSE.md).

| subject | voices | tempo (quarter) | Bach's level | untargeted engine | clip length |
|---|---|---|---|---|---|
| BWV 848, C♯ major | 3 | 80 | 1.09 per bar | 0.40 | 20–21 s |
| BWV 858, F♯ major | 3 | 72 | 0.33 | 0.80 | 22 s |
| BWV 861, G minor | 4 | 66 | 0.84 | 1.48 | 28–31 s |
| BWV 868, B major | 4 | 63 | 1.16 | 1.73 | 28–33 s |

Arms, one file each per subject: `bach` (Bach's exposition, from the first
entry's bar to the exposition's end), `tgtexpo` (engine given Bach's level as
target), `soft` (engine, no target), `gptrevised` (GPT, guided, after checker
feedback). Every generated clip is **seed 1**, not a chosen best.

The subjects are lesser-known fugues, so musicians are less likely to spot
Bach's original. Each subject's untargeted engine misses Bach's level by a lot
(two too sparse, two too dense), so the target should be audible if it matters.

## What's held equal

- One synthesized harpsichord (two choirs, plucked, damped at note-off, a small
  room), the same tempo per subject and the same loudness (−20 dBFS RMS, then a
  soft peak limit). The clips differ only in the notes.
- MIDI files carry the same tempo, General MIDI harpsichord (program 7), one
  track per voice, top voice first.

## Before running the test

- **Re-render with a sampled instrument.** The MP3s are previews from a numpy
  synth. For the test, import the MIDI files into GarageBand or Logic (or
  FluidSynth with a SoundFont), with one instrument and the same settings for
  every clip, and export.
- **Blind the files.** Rename the clips to random codes and keep the key
  separately (`manifest.json` lists subject and arm per file).
- **Lengths differ by arm** (the engine's exposition can run a bar or two past
  Bach's). Either fade every clip at Bach's length or tell listeners to judge
  the counterpoint, not the length.

## Attribution

The `bach` clips are cut from the Multitrack Contrapuntal Music Archive
(MCMA), © Aljanaki, Kalonaris, Micchi and Nichols, licensed CC BY 4.0
(<https://mcma.readthedocs.io>), cropped to each exposition and re-rendered.
