# First reference rates: Bach vs the engine (2026-11-17)

Corpus: MCMA, 63 fugues: Well-Tempered Clavier I and II (48) and the Art of
Fugue (15, without the canons and alternative versions). Engine: Fugue Lab at
commit `8d1fedd` plus the MIDI header fix, 4 example subjects × 20 seeds, 3 and
4 voices (160 expositions). Every row is from `fugue-cli report` with
`suspensions: true`, strong points on **every quarter note** (`--beat quarter`).

Bach's first 12 bars are the closest stand-in for an exposition until the
entry-finder exists. Rates are pooled (total issues / total bars).

| per bar | engine 3v | Bach 3v, first 12 bars | engine 4v | Bach 4v, first 12 bars | Bach 4v, whole fugues |
|---|---|---|---|---|---|
| suspensions | 0.27 | 0.40 | 0.53 | 0.53 | 0.82 |
| other strong-beat dissonances | 0.05 | 0.48 | 0.11 | 0.68 | 1.62 |
| crossings | 0.00 | 0.04 | 0.02 | 0.19 | 0.35 |
| parallel 5ths + 8ves | 0 | 0.003 | 0 | 0.008 | 0.011 |

Files: `bach-reference-rates-quarter-12bars.*`, `engine-rates-quarter.*`,
`bach-reference-rates-quarter.*` (whole fugues) and `bach-reference-rates.*`
(whole fugues, strong points on the meter's beat).

## Reading

1. **Suspensions: the hand-set reward is about right for 4 voices** (0.53 vs
   0.53 per bar) and low for 3 voices (0.27 vs 0.40). The earlier judgement
   that 0.7 per bar in 4 voices is "too many" holds for openings, but Bach's
   whole fugues run at 0.82. The engine's 0.1–0.8 test bound contains Bach.
2. **"Other strong-beat dissonances" is not an error rate.** Bach has 5–10×
   more than the engine. The report counts every dissonant interval on a beat
   that isn't a prepared suspension, so chordal sevenths, accented passing
   tones and appoggiaturas all land here. Before this can be the paper's
   violation metric, the report needs to classify strong-beat dissonances
   (suspension, passing, neighbour, appoggiatura, chordal seventh,
   unexplained), and only "unexplained" should count as an error. Read
   literally, the current numbers say the engine is *more consonant than
   Bach*, which may also mean blander.
3. **Crossings**: Bach crosses voices about 10× more often than the engine,
   mostly in 4 voices. The engine penalizes crossings (cost 24); Bach treats
   them as normal.
4. **Parallels** are near zero for both. BWV 855 (the only 2-voice fugue)
   scores 0.65 parallel octaves per bar over the whole piece: that's its
   well-known passage in octaves, a real feature the metric picked up.

## Caveats

- Per-bar rates mix meters: a 3/8 bar holds 1.5 quarters and a 4/2 bar 8.
  A per-beat normalization would compare more fairly.
- First 12 bars ≠ exposition: some expositions are shorter, many longer.
- Voices that rest still count as pairs in the per-pair rates.
