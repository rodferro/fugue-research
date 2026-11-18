# Classified strong-beat dissonances: Bach vs the engine (2026-11-18)

Same corpora and settings as `2026-11-17-first-reference-rates.md` (63 MCMA
fugues; engine 4 examples × 20 seeds; `suspensions: true`, strong points on
every quarter), with Fugue Lab's report from branch `classify-dissonances`,
which sorts every strong-beat dissonance into suspension, passing tone,
neighbour tone, appoggiatura, chordal seventh or unexplained.
`--no-classify` reproduces the 2026-11-17 numbers exactly.

Pooled rates per bar. Bach = first 12 bars, the stand-in for the exposition.

| per bar | engine 3v | Bach 3v | engine 4v | Bach 4v | Bach 4v, whole fugues |
|---|---|---|---|---|---|
| suspension | 0.268 | 0.402 | 0.533 | 0.529 | 0.818 |
| passing tone | 0.004 | 0.158 | 0.024 | 0.294 | 0.714 |
| neighbour tone | 0.029 | 0.069 | 0.056 | 0.094 | 0.206 |
| appoggiatura | 0.011 | 0.057 | 0.011 | 0.062 | 0.134 |
| chordal seventh | 0.000 | 0.122 | 0.004 | 0.141 | 0.365 |
| **unexplained** | **0.002** | **0.074** | **0.013** | **0.091** | **0.200** |
| crossing | 0.000 | 0.036 | 0.015 | 0.193 | 0.351 |

Files: `bach-reference-rates-quarter-12bars-classified.*`,
`bach-reference-rates-quarter-classified.*`, `engine-rates-quarter-classified.*`.

## Reading

1. **The classifier explains 87% of what the old metric called Bach's
   strong-beat dissonance** in 4-voice openings (0.59 of 0.68 per bar; 85% in
   3 voices). The old 5–10× gap was mostly the metric.
2. **Bach still has about 7× (4v) to 35× (3v) more unexplained dissonance than
   the engine** (0.09 vs 0.013 per bar). This is a floor, not an error rate:
   it holds the licences the classifier doesn't know yet (escape tones,
   anticipations, cambiatas, pedal points, retardations) plus whatever the
   voice extraction gets wrong. A generator below Bach's rate isn't better
   than Bach; one far above it is worse.
3. **The real gap is style, not correctness.** The engine almost never puts a
   passing tone (12× fewer) or a chordal seventh (35× fewer) on a beat, while
   Bach does so routinely. The suspension rate matches Bach in 4 voices, the
   one dissonance the engine was taught to reward. This supports the
   "more consonant than Bach, maybe blander" reading, now with a breakdown.
4. Crossings: unchanged from 2026-11-17 (engine ~10× fewer).

## What this suggests

- Reward accented passing tones and chordal sevenths in `generateLine` the way
  suspensions are rewarded, and calibrate against these Bach rates
  (4 voices: ~0.29 and ~0.14 per bar in openings).
- Spot-check a sample of Bach's "unexplained" events to see which licences to
  add next, and to catch extraction artefacts.
- Use `unexplainedDissonance` relative to Bach's rate as the paper's
  violation metric, as `docs/RESEARCH.md` now says.

## Spot-check of Bach's unexplained dissonances

`scripts/unexplained.py` sorts all 806 unexplained strong-beat dissonances in
the 63 whole fugues (every-quarter strong points) by what the two notes and
their neighbours do, and prints examples with bar numbers. Spot-checked
examples (e.g. BWV 890 bar 63, a 9–8 whose resolution is decorated by a
repeated note) confirm the main categories.

| share | category | classifier fix |
|---|---|---|
| 29.3% | suspension resolving down after one decorating note | allow one note between suspension and resolution, within 3 beats |
| 16.9% | prepared, no step resolution | partly the script blaming the held note when the moving voice is the dissonance; partly free treatment |
| 9.3% | pedal (other voice holds ≥ 1 bar) | pedal-point rule |
| 7.7% | a rest next to the note breaks passing/neighbour | allow a short rest |
| 6.3% | escape tone | new rule |
| 5.5% | suspension shape, preparation dissonant | chains of suspensions |
| 5.3% | leap in, leap out | (free / chordal skips) |
| 5.3% | suspension with late or rest-broken resolution | wider resolution window |
| 5.1% | retardation (resolves up) | new rule |
| 4.3% | anticipation / repeated note | new rule |
| 6.0% | other small categories | |

Suspension variants alone are about 40%, and the standard licences (pedal,
escape tone, retardation, anticipation) another 25%.

**Measurement artifact:** checking every quarter treats beat 2 of an alla
breve bar as strong. In 2/2 fugues the unexplained rate drops from 0.235 to
0.161 per bar when strong points follow the meter, the same as 4/4 (0.158);
overall 806 → 673 events. For comparisons with the engine (which writes 4/4,
where both definitions agree), restrict Bach to the 29 fugues in 4/4.
