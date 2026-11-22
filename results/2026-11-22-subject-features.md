# Does the subject predict Bach's dissonance? (2026-11-22)

Every arm so far matches Bach's dissonance on average and misses it subject
by subject (per-subject correlations between −0.5 and 0.6). Before making
the engine subject-aware, two questions: (1) does the subject itself
predict how dissonant Bach's exposition is, and (2) is that dissonance a
property of the piece at all, or local noise?

Target: strong-beat dissonance per bar in Bach's exposition (every treated
kind plus unexplained), centred within each voice count. Features come
from the subject alone, as the engine gets it (`runs/arm-*-soft-requests.jsonl`).
Development split only for the fit (36 subjects).

    python scripts/subject_features.py --split dev runs/arm-dev-soft
    python scripts/exposition_vs_rest.py

## 1. Subject features don't predict it

## Spearman with Bach's exposition dissonance per bar, centred within voice count (dev, 36 subjects)

| feature | bach total | bach suspensions | engine total |
|---|---|---|---|
| beats | +0.03 | +0.05 | +0.23 |
| notesPerBeat | -0.10 | +0.23 | -0.21 |
| syncopated | -0.24 | +0.10 | -0.30 |
| heldOverBeat | +0.12 | -0.02 | +0.12 |
| longShare | +0.10 | -0.04 | +0.09 |
| shortShare | -0.12 | +0.40 | -0.33 |
| chromatic | -0.06 | -0.07 | +0.31 |
| semitones | +0.00 | +0.05 | +0.02 |
| leaps | +0.03 | +0.02 | -0.21 |
| meanInterval | +0.02 | -0.11 | -0.17 |
| range | -0.09 | +0.19 | +0.05 |
| compound | +0.16 | +0.20 | -0.12 |
| upbeat | -0.03 | -0.08 | +0.21 |

engine vs Bach per subject (centred, 36 subjects): +0.27

model on ['syncopated', 'compound']: weights [-0.067, 0.015]; leave-one-out Spearman on dev (features re-chosen in each fold): -0.40

No feature reaches |ρ| = 0.25 against the total, and a two-feature ridge
model does worse than chance in leave-one-out (ρ = −0.40, with the
features re-chosen and re-scaled inside each fold). Neither mode
(major/minor: ρ ≈ 0 on dev) nor collection (Art of Fugue vs WTC II: −0.23)
helps. The one hint: the share of short notes in the subject goes with
more **suspensions** (+0.40), though not with more dissonance overall.
With 13 features and 36 subjects that is not robust.

## 2. But it is a property of the piece

Dissonance per bar in the exposition against the rest of the same fugue
(`heldout.bach_levels`: the exposition as the held-out test rates it, and
the full piece's issues after the exposition's end; every fugue with a
complete exposition and at least 4 bars after it; Spearman within voice
count, then pooled after centring):

| split | voices | fugues | Spearman | mean exposition | mean rest |
|---|---|---|---|---|---|
| dev | 3 | 17 | +0.79 | 0.58 | 1.40 |
| dev | 4 | 20 | +0.51 | 0.86 | 1.94 |
| dev | pooled | 37 | +0.66 | | |
| test | 3 | 10 | +0.54 | 0.84 | 1.66 |
| test | 4 | 9 | +0.40 | 1.37 | 2.68 |
| test | pooled | 19 | +0.46 | | |

A fugue that is dissonant in its exposition stays dissonant: ρ = 0.66
(development) and 0.46 (test), pooled. So the level is a stable choice
Bach makes for the piece, not noise, and a fair target for a generator. It
just isn't written on the subject's surface in any way these features see
(rhythm, intervals, chromaticism, range, meter, mode). It may belong to
character or tempo, which the score doesn't state.

## What this means for the method

- A hand-written subject-aware reward (scale rewards by subject features)
  has nothing to work with. Drop it.
- Since the user writes the subject, the level can be **the user's
  choice**: a dissonance-density control. The question for the engine
  becomes controllability: told a target density, can it hit it subject
  by subject? Test with Bach's own exposition density as the target (an
  oracle, giving the ceiling), then with the rest-of-fugue density (what
  the piece's character implies, without the exposition itself).
- A learned subject representation could still find what these features
  miss; this note doesn't rule that out.

## Options

Options for every table here: `beat` = the meter's beat, `bars` = none (the
whole exposition), `suspensions` on, dissonances classified. Bach (and any
language-model reply) is cropped to its exposition and read with the local
key plan; engine expositions end at their last entry and use their own key
plan. The rate summaries, with these options recorded, are in
`results/arms/arm-<split>-<arm>-{bach,engine}.json`.
