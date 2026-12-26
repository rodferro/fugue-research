# Answers recounted, intervals for the controllability table, first figure (2026-11-23)

Erratum 2026-12-26: 3/8 now beats once per bar, as in the engine; numbers updated.

Engine: fugue-lab `0886250` (branch `ui-dissonance-control`; the uncommitted
UI work there is in `src/app` only). Run here from a `tsc` build of `src`,
since the checked-in `node_modules` holds macOS esbuild binaries:

    node node_modules/typescript/bin/tsc -p tsconfig.json --noEmit false --module commonjs \
        --moduleResolution node --outDir $BUILD --rootDir src
    python scripts/answer_recount.py runs/arm-dev-soft-requests.jsonl runs/arm-test-soft-requests.jsonl \
        --cli "node $BUILD/cli/fugue-cli.js" --out results/answers-recount.json
    python scripts/controllability_ci.py --out results/controllability
    python scripts/fig_controllability.py results/controllability-subjects.csv results/figures/controllability-test

## 1. Does the engine answer like Bach? 31 of 56

The 56 held-out subjects, exactly as the generator got them (seed 1 of the
saved requests: WTC I with Algomus's subject lengths). `fugue-cli answer`
with type tonal and automatic mutation is what `generateFugue` does by
default (same `analyzeSubject` → `autoMutation` → `makeAnswer`). Bach's answer
is his second exposition entry. Pitch classes are compared note by note over
the subject's length.

| | development (36) | test (20) | all (56) |
|---|---|---|---|
| same answer as Bach | 17 | 14 | **31** |
| same except the last note | 23 | 16 | 39 |

Replaces the 29 of 50 in `2026-11-18-entry-finder.md`, which predates the
tonal-answer fix and used the entry-finder's subject lengths. Two subjects
changed from different to same (BWV 851, 854); both come from the shorter
Algomus subject, not from the engine.

Where the 25 differ (Bach's answer note by note against the subject: D = a
fifth up, S = a fourth up, ? = altered; `bachOffsets` in the JSON):

| pattern | count | subjects |
|---|---|---|
| Bach answers by inversion (counter-fugue): out of `makeAnswer`'s scope | 3 | Contrapunctus V, VI, XVI |
| **Modulating subject**: the tail runs at a fourth (S) to bring the answer home; the engine mutates only the head | 6 | BWV 863, 868, 869, 872, 890; Contrapunctus III |
| One altered note in the tail, mostly the last (minor-key home notes, the subject-end cut) | 12 | Contrapunctus I, II, IV, IX, XVIII; BWV 853, 855, 876, 886, 889, 891, 893 |
| Head mutation wrong (too long, too short, or none) | 3 | BWV 864, 870; Contrapunctus XI |
| Modified at the subdominant level throughout | 1 | Contrapunctus X |

The modulating-subject case is the new fixable pattern: a subject that ends
on or moves to ^5 (BWV 863 G♯ minor, BWV 868 B major) is answered with its
tail transposed by a fourth. The entry-finder labels those second entries
"other" (transposition 5), since it reads the transposition from the first
note.

## 2. Controllability with 95% intervals

Bootstrap over subjects (10,000 resamples, percentile intervals, seed
20261123). Gain = r minus the untargeted arm's r on the same resample.
`results/controllability.{md,json}`.

| split | voices | arm | n | r [95% CI] | gain over no target | mean gap per bar |
|---|---|---|---|---|---|---|
| dev | 3 | no target | 17 | 0.47 [−0.13, 0.82] | — | 0.28 [0.17, 0.40] |
| dev | 3 | rest of fugue | 17 | 0.68 [0.44, 0.89] | +0.21 [−0.10, +0.75] | 0.20 [0.11, 0.30] |
| dev | 3 | Bach's exposition | 17 | 0.98 [0.92, 1.00] | +0.51 [+0.17, +1.08] | 0.05 [0.03, 0.08] |
| dev | 4 | no target | 19 | 0.16 [−0.25, 0.62] | — | 0.33 [0.21, 0.47] |
| dev | 4 | rest of fugue | 19 | 0.51 [0.04, 0.83] | +0.35 [−0.13, +0.85] | 0.21 [0.12, 0.32] |
| dev | 4 | Bach's exposition | 19 | 0.98 [0.95, 0.99] | +0.82 [+0.36, +1.23] | 0.04 [0.03, 0.05] |
| test | 3 | no target | 10 | 0.27 [−0.48, 0.76] | — | 0.33 [0.20, 0.46] |
| test | 3 | rest of fugue | 10 | 0.54 [−0.17, 0.86] | +0.26 [−0.02, +0.62] | 0.30 [0.19, 0.40] |
| test | 3 | Bach's exposition | 10 | 0.87 [0.67, 0.99] | +0.60 [+0.15, +1.32] | 0.13 [0.05, 0.23] |
| test | 4 | no target | 9 | 0.14 [−0.66, 0.77] | — | 0.58 [0.35, 0.88] |
| test | 4 | rest of fugue | 9 | 0.54 [−0.50, 0.95] | +0.41 [−0.21, +1.13] | 0.39 [0.16, 0.70] |
| test | 4 | Bach's exposition | 9 | 0.99 [0.81, 1.00] | +0.85 [+0.22, +1.50] | 0.06 [0.03, 0.11] |

Point estimates match `2026-11-22-dissonance-control.md`.

- The oracle-target gain excludes zero in all four cells.
- The rest-of-fugue gain excludes zero in no cell. Test 3 voices did before
  the 3/8 fix (+0.34 [+0.05, +0.68]); it is now +0.26 [−0.02, +0.62]. Its
  interval crosses zero everywhere, so the paper should call it suggestive.
- Test 4 voices leans on one subject: BWV 869 (Bach 3.04 per bar). Without
  it the oracle r is 0.94 [0.55, 1.00], the gap 0.07; the untargeted 0.25
  [−0.83, 0.95].

## 3. Figure

`results/figures/controllability-test.{pdf,png}`: target (Bach's exposition
level) against the engine's level per subject, test split, 3 and 4 voices.
Filled points are the targeted engine and hollow gray points the untargeted
one, with a segment per subject. The 3-voice misses on the right are
targets above the highest level the engine reaches for that subject (it
varies by subject: median about 1.5 per bar in 3 voices, 2026-12-20).
