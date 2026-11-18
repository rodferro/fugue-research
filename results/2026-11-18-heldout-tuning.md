# Development/test split, answer fix and reward retuning (2026-11-18)

Split: **development** = WTC II + Art of Fugue (28 subjects usable by the
engine: 9 three-voice, 19 four-voice), **test** = WTC I (14: 6 and 7, all
with Algomus subject lengths). Fugue Lab branch `heldout-tuning`.

## Answers (`autoMutation`)

New rule: a subject that starts on ^1 and leaps from ^1 to a ^5 within its
first 5 notes gets a tonal answer through that ^5 (BWV 847 C B C G; BWV 880
F E F C). Bach's real answers to BWV 846 (^5 by step), 882 (starts on ^7) and
887 (^5 leapt to from ^2) stay real. A looser first version (any leap to
^5) fixed two and broke two on the development set, and was dropped.

| | before | after |
|---|---|---|
| development: Fugue Lab answers like Bach | 16 / 30 | 17 / 30 |
| test | 13 / 20 | 14 / 20 |

## Rewards (`scripts/tune_rewards.py`, coordinate search, 2 seeds, development only)

Loss: squared error per bar over suspension, ornamented suspension,
retardation, passing tone, neighbour tone, chordal seventh, plus total
strong-beat dissonance. Logs: `tuning-3v.jsonl`, `tuning-4v.jsonl`.

| | start | best on development | development, engine / Bach |
|---|---|---|---|
| 3 voices | loss 0.069 | 0.007: suspension 4 → 2.5 | total 0.48 / 0.48 |
| 4 voices | loss 0.061 | 0.015: suspension 2.1 → 3.6, ornamented 3.3 → 6.3, retardation −4.2 → −1.2, passing −3.7 → −2.2 | total 0.87 / 0.89 |

Test set, 5 seeds (`heldout-test-old-*`, `heldout-test-new-*`):

| test (WTC I) | old rewards | development-tuned | Bach |
|---|---|---|---|
| 4v total strong-beat dissonance | 1.08 | **1.49** | 1.64 |
| 4v suspension | 0.53 | **0.80** | 0.80 |
| 4v loss | 0.40 | **0.06** | |
| 3v total | 0.82 | 0.73 | 0.90 |
| 3v loss | **0.022** | 0.061 | |
| per subject, engine above Bach | 7 / 14 | 7 / 14 | |
| per subject, mean absolute difference | 0.44 | 0.55 | |

Adopted: the 4-voice values. The 3-voice value was rejected because it
breaks Fugue Lab's regression test for the D minor default (an augmented
second on bar 6 beat 2); see `fugue-lab/docs/decisions.md`.

## Reading

- **Four voices transfer:** tuned on WTC II and the Art of Fugue, the engine
  lands near Bach on WTC I subjects it never saw.
- **Three voices don't:** the development set's 3-voice fugues are about half
  as dissonant as WTC I's (0.48 vs 0.90 per bar), so a value that fits one
  misses the other. Small samples (9 and 6 subjects) make this noisy.
- **Per-subject tracking didn't improve** (mean absolute difference 0.44 →
  0.55): uniform rewards move the average, not the response to each subject.
  That is the gap a learned, subject-aware score would address.
