# Spelled intervals and the rewarded engine (2026-11-18)

Erratum 2026-12-26: 3/8 now beats once per bar, as in the engine; numbers updated.

Fugue Lab from branch `reward-treated-dissonances` (dissonance rewards tuned
toward Bach, then interval spelling: augmented/diminished intervals are
dissonant and `chromaticClash` is an error). The report now needs a key plan;
fugue-research passes one per piece (`--keys`, default `local`: a bar-by-bar
Krumhansl-Kessler estimate over a two-bar window, starting from the key in
the piece's title; the Art of Fugue is D minor).

## Which key plan spells Bach best

Bach's chromatic-clash rate should be near zero if notes are spelled right,
so it is the check (all 63 fugues, meter beat):

| key plan | chromatic clashes | per bar | unexplained per bar |
|---|---|---|---|
| detect (one key from all notes) | 10 | 0.002 | 0.048 |
| title (one key from the title) | 8 | 0.002 | 0.048 |
| local (bar by bar) | 6 | 0.001 | 0.046 |

Bach almost never writes a chromatic clash (6 in 4,611 bars), which supports
the generator's 30-point penalty. Spelling adds little unexplained dissonance
(0.042 → 0.046 per bar), so the earlier findings stand.

## Engine vs Bach's 4/4 openings (first 12 bars)

Engine: 4 examples × 20 seeds, `--keys detect` (the generator's key plan is
not in its MIDI export; its output stays near the home key). Bach: 29 fugues
in 4/4, local keys.

| per bar | engine 3v | Bach 3v | engine 4v | Bach 4v |
|---|---|---|---|---|
| suspension | 0.541 | 0.523 | 0.592 | 0.583 |
| ornamented suspension | 0.130 | 0.136 | 0.117 | 0.162 |
| retardation | 0.032 | 0.038 | 0.035 | 0.093 |
| passing tone | 0.229 | 0.197 | 0.172 | 0.227 |
| neighbour tone | 0.005 | 0.045 | 0.021 | 0.106 |
| appoggiatura | 0.037 | 0.083 | 0.074 | 0.056 |
| escape tone | 0 | 0.053 | 0.008 | 0.014 |
| anticipation | 0 | 0.008 | 0 | 0.018 |
| chordal seventh | 0 | 0.076 | 0.008 | 0.056 |
| chromatic clash | 0 | 0 | 0 | 0 |
| unexplained | 0 | 0.045 | 0 | 0.018 |
| **all strong-beat dissonance** | **0.98** | **1.20** | **1.03** | **1.34** |
| crossing | 0 | 0.053 | 0.025 | 0.204 |

The engine now writes about 80% of Bach's strong-beat dissonance (up from
26% / 48% before the rewards), in roughly Bach's proportions for suspensions
and passing tones. Remaining gaps: neighbour tones (5–9× fewer), escape tones,
chordal sevenths, and voice crossings (8× fewer in 4 voices).

**Caveat:** the engine's rewards were tuned on these same 4 subjects and
seeds. These numbers show the tuning worked; they are not a held-out result.
