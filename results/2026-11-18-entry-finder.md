# Entry-finder: Bach's expositions and answers (2026-11-18)

`python -m fugue_research entries data/processed/mcma-fugues.jsonl` finds
each fugue's subject, its entries, the exposition and the countersubject
(`fugue_research/entries.py`), and compares Bach's answers with Fugue Lab's
`makeAnswer`. Output: `data/processed/mcma-entries.jsonl`.

## How well it finds expositions (63 fugues)

(Numbers below are after the subject-length refinement from the validation.)

- **59 of 63 complete** (94%): every voice has a first entry starting on its
  first note. Incomplete: Contrapunctus VII (augmentation and diminution at
  once), BWV 862, BWV 866, and BWV 878 (two MCMA parts start together on the
  same notes, so there is no solo subject).
- Spot-checked against known analyses: BWV 846 (alto, soprano, tenor, bass in
  bars 1, 2, 4, 5), BWV 847 (20-note subject, tonal answer in the soprano in
  bar 3, bass in bar 7), BWV 849 (five voices, bars 1, 4, 7, 12, 14), BWV 850
  and Contrapunctus I: all right. Contrapunctus V's answer is found as an
  inversion, which is how Bach wrote it.
- Exposition entries: 32 tonal answers, 18 real, 6 modified, 3 inverted; plus
  "partial" entries (only the first half of the subject matches) where Bach
  alters an exposition entry's end.
- The countersubject returns at the third entry in 14 of 58 expositions. That
  check (`similarity` ≥ 0.75, note by note) is crude and unvalidated.
- **Validated against Algomus's reference analyses** of WTC I (see below).

## Does Fugue Lab answer like Bach? 29 of 50

| | count | examples |
|---|---|---|
| both real, same | 16 | BWV 846, 849, 850, 859, 860, 865, 873, Contrapunctus VIII |
| both tonal, same | 13 | BWV 848, 852, 856, 858, 861, 867, 883, Contrapunctus XIX, ... |
| both tonal, different | 11 | Contrapunctus I, II, IV, XVIII; BWV 853, 857, 869, 870, ... |
| Bach modified, engine real | 6 | BWV 851, 854, 855, 891; Contrapunctus IX, X |
| Bach tonal, engine real | 3 | BWV 847, 864, 880 |
| Bach real, engine tonal | 1 | Contrapunctus XI |

Two fixable patterns in `makeAnswer` (`fugue-lab/src/engine/answer.ts`):

1. **Mutation only at an opening run of ^1/^5.** BWV 847's subject is
   C B C **G**: Bach answers the first ^5 with ^1 (G F# G **C**); Fugue Lab
   sees no ^1/^5 run at the start and answers really (G F# G **D**).
2. **Minor-key answers keep home-key notes in the tail.** Contrapunctus I:
   Bach answers ...F E D with ...C B♭ A (B♭ from D minor), Fugue Lab with
   ...C B A. BWV 853 has the same one-note difference.

## Expositions only: the 12-bar stand-in was misleading in 3 voices

Bach's 4/4 fugues, rates over each detected exposition (`rates --exposition`,
median 7.5 bars, 1.9–25.5; 11 three-voice and 16 four-voice pieces), next to
the first-12-bars stand-in and the current engine (per bar):

| per bar | engine 3v | Bach 3v exposition | Bach 3v 12 bars | engine 4v | Bach 4v exposition | Bach 4v 12 bars |
|---|---|---|---|---|---|---|
| suspension | 0.541 | 0.368 | 0.523 | 0.592 | 0.516 | 0.583 |
| ornamented suspension | 0.130 | 0.096 | 0.136 | 0.117 | 0.119 | 0.162 |
| retardation | 0.032 | 0.014 | 0.038 | 0.035 | 0.091 | 0.093 |
| passing tone | 0.229 | 0.123 | 0.197 | 0.172 | 0.278 | 0.227 |
| neighbour tone | 0.005 | 0.041 | 0.045 | 0.021 | 0.085 | 0.106 |
| appoggiatura | 0.037 | 0.041 | 0.083 | 0.074 | 0.051 | 0.056 |
| chordal seventh | 0 | 0.014 | 0.076 | 0.008 | 0.023 | 0.056 |
| unexplained | 0 | 0.055 | 0.045 | 0 | 0.062 | 0.018 |
| **total dissonance** | **0.98** | **0.75** | **1.20** | **1.03** | **1.25** | **1.33** |
| crossing | 0 | 0.014 | 0.053 | 0.025 | 0.170 | 0.204 |

Bach's 3-voice expositions are much leaner than his first 12 bars (which
already run into the first episode): the engine's 3-voice rewards, tuned to
the stand-in, now overshoot (suspensions 0.54 vs 0.37). In 4 voices the
engine is close to Bach's expositions. Caveats: small samples (11 and 16
pieces), and the engine's output includes its codetta and closing cadence,
while Bach's is cropped at the end of the last entry.

## Validation against Algomus (WTC I, 23 fugues with a `.dez` reference)

`python scripts/validate_algomus.py` (output: `2026-11-18-algomus-validation.txt`).
Reference: Giraud, Groult, Leguy & Levé, *Computational Fugue Analysis*, CMJ
39(2), 2015, data from `algomus-data/fugues` (BWV 856 has no `.dez`).
An occurrence matches if it is in the same voice and starts within a quarter.

| measure | result | Giraud et al. |
|---|---|---|
| exposition entries | 78 / 82; whole exposition right in 21 / 23 | — |
| subject occurrences found (recall) | 234 / 282 = 83% | 85% |
| our entries that are reference entries (precision) | 234 / 241 = 97% | "almost no false positive" |
| subject end within a beat | 14 / 23 (61%) | 66% "musically relevant end" |
| countersubject returns at the third entry | agrees in 17 / 20 | — |

The subject end was the weak spot (12 / 23 with the answer alone): the answer
often keeps imitating past the subject's end. Requiring the third entry to
repeat the subject too (`find_subject`) gave 14 / 23, and raised Fugue Lab's
agreement with Bach's answers from 26 to 29 of 50, since it then answers the
right subject. Remaining misses: too long in BWV 848, 849, 851, 853, 854,
859, 862; too short in BWV 852, 868.

Exposition-only rates barely moved: Bach's 4/4 expositions, 3 voices 0.75
strong-beat dissonances per bar (suspensions 0.37), 4 voices 1.27 (0.54).
