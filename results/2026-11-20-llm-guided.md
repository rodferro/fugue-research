# Baseline 2, stronger: style guide, self-check and checker feedback (2026-11-20)

Erratum 2026-12-26: 3/8 now beats once per bar, as in the engine; numbers updated.

Follow-up to `2026-11-20-llm-arm.md`, so the language-model baseline is
not just a plain prompt. Model: GPT `gpt-6.2-astra` through the OpenAI API
(chat completions, default settings), test split, 20 subjects × 5 samples.

- **guided** (`llm prompts --style guided --guide runs/arm-dev-soft-bach.json`):
  the plain prompt plus a style guide (treated strong-beat dissonance,
  suspensions as the main kind, no parallel 5ths/8ves, independent rhythm),
  Bach's average density per voice count from the **development** split
  (3 voices: 0.50 treated dissonances per bar, 0.30 suspensions; 4 voices:
  0.86 and 0.47; no figures for the one 2-voice subject), and an
  instruction to check the draft before answering. These figures came from
  the old 3/8 reading; with 3/8 beating once per bar the development
  split's 3-voice figures are 0.42 and 0.28 (4 voices unchanged). The
  prompts were not re-sent, so the replies saw 0.50 and 0.30.
- **revised** (`llm revise --from runs/arm-test-gptguided`): a second call
  with the guided reply and the checker's findings: each parallel 5th/8ve,
  unexplained dissonance and chromatic clash by voices, bar and beat, and
  the reply's dissonance and suspension rates against Bach's. **This arm
  sees feedback from the same checker that scores it**; it is the most
  generous version of the baseline, not a blind one.

Validity: 100 of 100 replies rated in both arms, entry order as asked in
all; notes copied from Bach's exposition outside the entries 0.13 and 0.12
(engine 0.10 by chance), none at 0.5 or more.

## test (WTC I)

Pooled per bar (engine arms / Bach). `total` sums every dissonance kind.

| voices | subjects | kind | soft | llm | gptguided | gptrevised | Bach |
|---|---|---|---|---|---|---|---|
| 2 | 1 | total | 0.33 | 0.34 | 0.14 | 0.19 | 0.23 |
| 2 | 1 | suspension | 0.00 | 0.00 | 0.14 | 0.19 | 0.23 |
| 2 | 1 | passingTone | 0.00 | 0.04 | 0.00 | 0.00 | 0.00 |
| 2 | 1 | retardation | 0.17 | 0.00 | 0.00 | 0.00 | 0.00 |
| 2 | 1 | unexplainedDissonance | 0.00 | 0.21 | 0.00 | 0.00 | 0.00 |
| 3 | 10 | total | 0.58 | 0.14 | 0.47 | 0.48 | 0.72 |
| 3 | 10 | suspension | 0.29 | 0.04 | 0.39 | 0.40 | 0.36 |
| 3 | 10 | passingTone | 0.13 | 0.03 | 0.01 | 0.02 | 0.10 |
| 3 | 10 | retardation | 0.02 | 0.00 | 0.00 | 0.00 | 0.02 |
| 3 | 10 | unexplainedDissonance | 0.00 | 0.00 | 0.03 | 0.01 | 0.06 |
| 4 | 9 | total | 1.42 | 0.54 | 0.79 | 0.84 | 1.55 |
| 4 | 9 | suspension | 0.70 | 0.08 | 0.46 | 0.59 | 0.78 |
| 4 | 9 | passingTone | 0.28 | 0.11 | 0.07 | 0.06 | 0.23 |
| 4 | 9 | retardation | 0.07 | 0.01 | 0.01 | 0.00 | 0.09 |
| 4 | 9 | unexplainedDissonance | 0.01 | 0.01 | 0.02 | 0.01 | 0.11 |

Per subject (total dissonance per bar, seeds pooled):

| voices | arm | above Bach | median diff | mean abs diff | correlation | kind-profile loss |
|---|---|---|---|---|---|---|
| 2 | soft | 1 of 1 | +0.10 | 0.10 | nan | 0.119 |
| 2 | llm | 1 of 1 | +0.11 | 0.11 | nan | 0.069 |
| 2 | gptguided | 0 of 1 | -0.09 | 0.09 | nan | 0.015 |
| 2 | gptrevised | 0 of 1 | -0.04 | 0.04 | nan | 0.003 |
| 3 | soft | 4 of 10 | -0.09 | 0.33 | 0.27 | 0.033 |
| 3 | llm | 0 of 10 | -0.61 | 0.64 | 0.31 | 0.445 |
| 3 | gptguided | 2 of 10 | -0.40 | 0.48 | -0.24 | 0.073 |
| 3 | gptrevised | 2 of 10 | -0.40 | 0.45 | -0.10 | 0.069 |
| 4 | soft | 6 of 9 | +0.22 | 0.58 | 0.14 | 0.055 |
| 4 | llm | 0 of 9 | -0.75 | 0.89 | 0.89 | 1.542 |
| 4 | gptguided | 2 of 9 | -0.50 | 0.62 | 0.35 | 0.728 |
| 4 | gptrevised | 2 of 9 | -0.40 | 0.57 | 0.57 | 0.591 |

Voice-leading errors (pooled per bar):

| voices | | Opus plain | GPT guided | GPT revised | Bach |
|---|---|---|---|---|---|
| 3 | parallel 5ths | 0.062 | 0.043 | 0.014 | 0 |
| 3 | parallel 8ves | 0.023 | 0.006 | 0.006 | 0 |
| 4 | parallel 5ths | 0.045 | 0.208 | 0.012 | 0.011 |
| 4 | parallel 8ves | 0.075 | 0.040 | 0.010 | 0 |

(`llm` is plain-prompt Opus from the earlier note; the soft engine has no
parallels.)

## Reading

1. **The guide moves the style, not the rule-following.** Suspensions
   reach Bach's level in 3 voices (0.39 vs 0.36) and two-thirds of it in 4
   (0.46 vs 0.78), and the kind-profile loss falls from 0.45 to 0.07 (3
   voices). But accented passing tones nearly vanish (0.01–0.07 against
   0.10–0.23); the guide's "passing tones on weak beats" seems to have
   been read as "only on weak beats". Totals stay at 65% and 50% of
   Bach's. And parallel fifths in 4 voices get *worse* despite the rule and
   the self-check: about one every 5 bars.
2. **Feedback fixes the errors, not the style.** With the checker's
   bar-and-beat list, parallels drop to Bach's level (4 voices: 0.21 →
   0.012 fifths per bar). Suspensions rise a little in 4 voices (0.46 →
   0.59); totals, passing tones and the kind profile barely move (loss 0.07
   and 0.59, against the engine's 0.03 and 0.06).
3. Per-subject correlation stays weak and unstable (−0.24 to 0.57 across
   arms, 9–10 subjects each), as for every other arm.
4. Summary across baselines: given a checker, a frontier model can write
   a legal exposition; even with Bach's figures in the prompt it does not
   write Bach's mix of dissonance. The tuned engine is the only arm close
   to Bach on both totals and mix.

## Not run

Opus with the guided prompt, which would separate the model from the prompt
(plain Opus vs guided GPT changes both). It was started and stopped
(2026-11-21) after 15 replies: 5 prompts were refused by Claude Code's
safeguards (false positives on the first sample of BWV 858, 860, 863, 868
and 869), then the plan's session limit was hit. The 15 replies are kept in
`runs/arm-test-llmguided-responses.jsonl`; `llm ask` resumes it. The GPT
plain prompt was not run either.

## Options

Options for every table here: `beat` = the meter's beat, `bars` = none (the
whole exposition), `suspensions` on, dissonances classified. Bach (and any
language-model reply) is cropped to its exposition and read with the local
key plan; engine expositions end at their last entry and use their own key
plan. The rate summaries, with these options recorded, are in
`results/arms/arm-<split>-<arm>-{bach,engine}.json`.
