# Dissonance control: can the engine hit a target subject by subject? (2026-11-22)

Fugue Lab branch `dissonance-target` (on `hard-constraint-arm`):
`settings.targetDissonance` searches a constant offset on every dissonance
reward (the default control), up to 8 full generations per request, and
keeps the attempt closest to the target. It stops early within half a
dissonance over the exposition, max(0.05, 0.5 / bars). The engine counts with the
report's own measure (12 strong-beat kinds over the exposition, own key
plan).

`2026-11-22-subject-features.md` found that the subject doesn't predict
Bach's level, but the level is a stable property of each fugue. So the
level becomes an input, and the test is controllability. Two targets per
subject, nothing tuned on the test split:

- **expo**: Bach's own exposition level. An oracle; it gives the ceiling.
- **rest**: the level of the rest of the same fugue (its issues after the
  exposition's end, over the bars after it), times the development split's
  exposition/rest ratio per voice count. On the development split the ratio
  leaves out the piece itself. This stands for a composer stating the
  piece's character without the exposition itself.

    python -m fugue_research heldout --split test --target expo --out runs/arm-test-tgtexpo
    python -m fugue_research heldout --split test --target rest --out runs/arm-test-tgtrest
    python scripts/compare_arms.py --split test runs/arm-test-soft runs/arm-test-tgtexpo runs/arm-test-tgtrest

## On the engine's own measure

| | dev 3v | dev 4v | test 3v | test 4v |
|---|---|---|---|---|
| expo: r(target, achieved) | 0.90 | 0.95 | 0.72 | 0.98 |
| expo: mean abs error per bar | 0.11 | 0.05 | 0.20 | 0.10 |
| expo: hit (within half a dissonance) | 49/85 | 64/95 | 23/50 | 21/45 |
| rest: r(target, achieved) | 0.86 | 0.97 | 0.62 | 0.95 |

About 4 to 5.5 generations per request on average. Most misses are the count's granularity
(one dissonance is about 0.07 per bar in a 15-bar exposition) or, in 3
voices, targets above what the engine can reach for that subject (a later
sweep, 2026-12-20, found the highest reachable level in 3 voices ranges from
0.67 to 2.61 per bar across subjects, median about 1.5).

## Against Bach

## development

Pooled per bar (engine arms / Bach). `total` sums every dissonance kind.

| voices | subjects | kind | soft | tgtexpo | tgtrest | Bach |
|---|---|---|---|---|---|---|
| 3 | 17 | total | 0.56 | 0.57 | 0.61 | 0.54 |
| 3 | 17 | suspension | 0.29 | 0.19 | 0.24 | 0.25 |
| 3 | 17 | passingTone | 0.10 | 0.12 | 0.11 | 0.10 |
| 3 | 17 | retardation | 0.06 | 0.08 | 0.08 | 0.00 |
| 3 | 17 | unexplainedDissonance | 0.01 | 0.00 | 0.00 | 0.04 |
| 4 | 19 | total | 0.99 | 0.89 | 0.88 | 0.89 |
| 4 | 19 | suspension | 0.50 | 0.39 | 0.40 | 0.34 |
| 4 | 19 | passingTone | 0.16 | 0.19 | 0.18 | 0.17 |
| 4 | 19 | retardation | 0.05 | 0.05 | 0.06 | 0.07 |
| 4 | 19 | unexplainedDissonance | 0.00 | 0.00 | 0.00 | 0.02 |

Per subject (total dissonance per bar, seeds pooled):

| voices | arm | above Bach | median diff | mean abs diff | correlation | kind-profile loss |
|---|---|---|---|---|---|---|
| 3 | soft | 9 of 17 | +0.00 | 0.26 | 0.42 | 0.007 |
| 3 | tgtexpo | 6 of 17 | -0.01 | 0.07 | 0.96 | 0.012 |
| 3 | tgtrest | 9 of 17 | +0.03 | 0.21 | 0.66 | 0.013 |
| 4 | soft | 12 of 19 | +0.07 | 0.33 | 0.16 | 0.047 |
| 4 | tgtexpo | 7 of 19 | -0.01 | 0.04 | 0.98 | 0.009 |
| 4 | tgtrest | 9 of 19 | -0.00 | 0.21 | 0.51 | 0.009 |

## test (WTC I)

Pooled per bar (engine arms / Bach). `total` sums every dissonance kind.

| voices | subjects | kind | soft | tgtexpo | tgtrest | Bach |
|---|---|---|---|---|---|---|
| 2 | 1 | total | 0.33 | 0.17 | 0.00 | 0.23 |
| 2 | 1 | suspension | 0.00 | 0.00 | 0.00 | 0.23 |
| 2 | 1 | passingTone | 0.00 | 0.00 | 0.00 | 0.00 |
| 2 | 1 | retardation | 0.17 | 0.00 | 0.00 | 0.00 |
| 2 | 1 | unexplainedDissonance | 0.00 | 0.00 | 0.00 | 0.00 |
| 3 | 10 | total | 0.71 | 0.74 | 0.68 | 0.83 |
| 3 | 10 | suspension | 0.32 | 0.34 | 0.28 | 0.36 |
| 3 | 10 | passingTone | 0.17 | 0.17 | 0.15 | 0.21 |
| 3 | 10 | retardation | 0.02 | 0.02 | 0.02 | 0.02 |
| 3 | 10 | unexplainedDissonance | 0.00 | 0.00 | 0.00 | 0.06 |
| 4 | 9 | total | 1.42 | 1.48 | 1.23 | 1.55 |
| 4 | 9 | suspension | 0.70 | 0.58 | 0.56 | 0.78 |
| 4 | 9 | passingTone | 0.28 | 0.44 | 0.29 | 0.23 |
| 4 | 9 | retardation | 0.07 | 0.06 | 0.06 | 0.09 |
| 4 | 9 | unexplainedDissonance | 0.01 | 0.01 | 0.00 | 0.11 |

Per subject (total dissonance per bar, seeds pooled):

| voices | arm | above Bach | median diff | mean abs diff | correlation | kind-profile loss |
|---|---|---|---|---|---|---|
| 2 | soft | 1 of 1 | +0.10 | 0.10 | nan | 0.119 |
| 2 | tgtexpo | 0 of 1 | -0.06 | 0.06 | nan | 0.085 |
| 2 | tgtrest | — | — | — | — | — |
| 3 | soft | 4 of 10 | -0.09 | 0.33 | -0.11 | 0.023 |
| 3 | tgtexpo | 4 of 10 | -0.03 | 0.14 | 0.79 | 0.013 |
| 3 | tgtrest | 4 of 10 | -0.21 | 0.29 | 0.23 | 0.039 |
| 4 | soft | 6 of 9 | +0.22 | 0.58 | 0.14 | 0.055 |
| 4 | tgtexpo | 6 of 9 | +0.03 | 0.06 | 0.99 | 0.121 |
| 4 | tgtrest | 5 of 9 | +0.04 | 0.39 | 0.54 | 0.175 |

Voice leading doesn't suffer: no parallel fifths in any arm; parallel
octaves 0.002 per bar at most; unexplained dissonance at or below 0.007;
crossings within the soft arm's range.

## Reading

1. **The engine is controllable.** With the oracle target, per-subject
   correlation with Bach goes from 0.42 / 0.16 (development, 3 / 4 voices)
   to 0.96 / 0.98, and on the test set from −0.11 / 0.14 to 0.79 / 0.99.
   The mean absolute gap falls to 0.04–0.14 per bar. The pooled totals stay
   on Bach's.
2. **With the rest-of-fugue target, the gain is real but bounded**:
   0.66 / 0.51 (development), 0.23 / 0.54 (test). That's about the ceiling
   such a target allows: the exposition and the rest of a fugue correlate
   only 0.66 (development) and 0.46 (test).
3. **The cost is the mix in 4 voices on the test set.** The offset raises
   passing tones more than suspensions (oracle: 0.44 vs Bach's 0.23
   passing tones, 0.58 vs 0.78 suspensions), so the kind-profile loss rises
   from 0.055 to 0.12–0.18. On the development split the mix holds or
   improves (0.047 → 0.009). Steering kinds separately, e.g. a suspension
   target alongside the total, is the obvious next refinement.
4. For the paper, the claim becomes: no feature of the subject sets Bach's
   level, but given the level, the engine reproduces it subject by subject
   with Bach's voice leading. The language-model baselines were only given
   Bach's average level, not a per-subject target, so they are not a
   like-for-like comparison with this arm.

## Options

Options for every table here: `beat` = the meter's beat, `bars` = none (the
whole exposition), `suspensions` on, dissonances classified. Bach (and any
language-model reply) is cropped to its exposition and read with the local
key plan; engine expositions end at their last entry and use their own key
plan. The rate summaries, with these options recorded, are in
`results/arms/arm-<split>-<arm>-{bach,engine}.json`.
