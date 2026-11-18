# Classifier v2: Bach's 4/4 fugues vs the engine (2026-11-18)

Fugue Lab report from branch `classify-more-dissonances`: adds ornamented
suspension, retardation, escape tone, anticipation and pedal point, and lets
passing and neighbour tones sit next to a rest of up to an eighth. Bach is
restricted to the **29 fugues in 4/4** (`--meter 4/4`), where every-quarter
and meter-beat strong points agree and the engine's 4/4 output compares like
for like. Engine: 4 examples × 20 seeds. Pooled rates per bar; Bach = first
12 bars (stand-in for the exposition).

| per bar | engine 3v | Bach 3v | engine 4v | Bach 4v |
|---|---|---|---|---|
| suspension | 0.268 | 0.515 | 0.533 | 0.565 |
| ornamented suspension | 0.002 | 0.136 | 0.007 | 0.162 |
| retardation | 0.004 | 0.038 | 0.006 | 0.083 |
| passing tone | 0.004 | 0.197 | 0.022 | 0.190 |
| neighbour tone | 0.027 | 0.045 | 0.053 | 0.083 |
| appoggiatura | 0.007 | 0.076 | 0.007 | 0.046 |
| escape tone | 0.002 | 0.053 | 0.011 | 0.009 |
| anticipation | 0 | 0.008 | 0 | 0.018 |
| pedal point | 0 | 0 | 0 | 0.005 |
| chordal seventh | 0 | 0.068 | 0 | 0.046 |
| **unexplained** | **0** | **0.045** | **0.001** | **0.018** |
| all strong-beat dissonance | 0.31 | 1.18 | 0.64 | 1.23 |
| crossing | 0 | 0.053 | 0.015 | 0.204 |

Files: `bach-4-4-12bars-v2.*`, `bach-4-4-v2.*` (whole fugues),
`bach-all-v2.*` (all 63, meter beat), `engine-rates-v2.*`.

## Reading

1. **Bach's unexplained floor is now small.** In 4-voice openings 0.018 per
   bar, down from 0.091 with the first classifier. Over all 63 fugues (meter
   beat) the unexplained count fell from 673 to 193 (−71%).
2. **The engine writes about half of Bach's strong-beat dissonance, and of a
   narrower kind.** 4 voices: 0.64 vs 1.23 per bar; 3 voices: 0.31 vs 1.18.
   83% of the engine's is plain suspension, against 46% of Bach's. The
   engine almost never writes ornamented suspensions (23× fewer),
   retardations (14×), passing tones on the beat (9×), appoggiaturas (7×) or
   chordal sevenths (none).
3. **3-voice suspensions are half of Bach's** (0.27 vs 0.52); 4 voices match.
4. **Calibration targets** for the engine's rewards, 4/4 openings:
   suspension ~0.55, ornamented suspension ~0.15, passing tone ~0.19,
   retardation ~0.04–0.08, chordal seventh ~0.05–0.07 per bar, with
   unexplained staying at or below Bach's 0.02–0.05.

## What's left unexplained (`scripts/unexplained.py --beat meter`)

193 events: 44% "prepared, no step resolution" (partly the script blaming
the held note when the moving voice makes the dissonance), 16% suspension
chains (the preparation is itself dissonant), 11% suspensions decorated by
more than one note or resolved after more than three beats, 8% leap-in
leap-out. Little is worth adding to the classifier now; these are rare and
partly ambiguous.
