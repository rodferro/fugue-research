# fugue-research

Research harness for [Fugue Lab](../fugue-lab): data pipeline, reference
rates and (later) model experiments for a paper on subject-conditioned fugue
expositions. The plan and the decisions behind it live in Fugue Lab:
`../fugue-lab/docs/RESEARCH.md` and `../fugue-lab/docs/decisions.md`.

The data pipeline has no third-party dependencies (Python 3.10+). The
voice-leading report is not reimplemented here: it runs in Fugue Lab's
TypeScript engine through `fugue-cli`, so reference rates and generator scores
come from the same code.

## The story so far (notebook)

`notebooks/fugue-research-story.ipynb` walks through the findings in order:
the held-out test, Bach's dissonance, the baselines, why the subject doesn't
predict the level, the dissonance control with bootstrap intervals, and the
answer recount. It reads only committed files under `results/`, so it needs
neither fugue-lab nor the MCMA data:

```bash
pip install -e '.[notebook]'
jupyter lab notebooks/fugue-research-story.ipynb
```

## Reference rates from Bach (milestone 3)

1. **Get MCMA** (Multitrack Contrapuntal Music Archive: compressed MusicXML,
   one part per voice, a `metadata.csv` per collection). Download the zip from
   <https://mcma.readthedocs.io/en/latest/docs/download.html> and unzip it into
   `data/raw/mcma/`. Data is not committed.

2. **Look before ingesting**, to check what the fugue filter selects:

   ```bash
   python -m fugue_research scan data/raw/mcma
   ```

   Selection uses each piece's metadata title and its path. The defaults
   (`--include '(?i)(fug|contrapunctus)'`, `--exclude '(?i)(canon|alternative)'`)
   pick 63 of MCMA's 475 scores: the 48 Well-Tempered Clavier fugues and 15 Art
   of Fugue movements (no canons, no alternative versions). Pass `''` to either
   flag to switch it off.

3. **Ingest** to voice-separated JSONL on a 24-ticks-per-quarter grid (exact
   for 32nds, 16th-note triplets and compound meters; quantization error is
   recorded per piece). MusicXML (`.mxl`, `.musicxml`) and multitrack MIDI both
   work:

   ```bash
   python -m fugue_research ingest data/raw/mcma --out data/processed/mcma-fugues.jsonl
   ```

4. **Rates** via fugue-cli (needs `npm install` in `../fugue-lab`; pass
   `--fugue-lab` or set `FUGUE_LAB` if it lives elsewhere):

   ```bash
   python -m fugue_research rates data/processed/mcma-fugues.jsonl --out results/bach-reference-rates
   ```

   This writes `.csv` (one row per piece), `.json` and `.md` (pooled rates
   overall, by voice count and by collection). Rates are per bar and per bar
   per voice pair, since more voices means more pairs to go wrong.

Useful variants:

- `--beat quarter`: check every quarter note, as the engine does in 4/4,
  instead of the meter's beat (half notes in 2/2, dotted quarters in 12/8).
- `--bars 8`: only the first bars of each piece, a rough stand-in for the
  exposition until the entry-finder exists.
- `--no-suspensions`: count suspensions as strong-beat dissonances.
- `--keys local|title|detect`: key plan the report spells intervals in (default
  `local`, a bar-by-bar estimate starting from the title's key; see
  `fugue_research/keys.py` and `results/2026-11-18-spelled-intervals.md`).
- `--meter 4/4`: only pieces in that time signature (repeatable). Use it to
  compare with the engine, which writes 4/4.
- `--no-classify`: one `strongDissonance` count instead of the six kinds
  (suspension, passing, neighbour, appoggiatura, chordal seventh,
  unexplained); reproduces rate tables from before 2026-11-18.

Results and how to read them: `results/2026-11-17-first-reference-rates.md`,
`results/2026-11-18-classified-dissonances.md`.

## Expositions (entry-finder)

```bash
python -m fugue_research entries data/processed/mcma-fugues.jsonl      # → data/processed/mcma-entries.jsonl
python -m fugue_research rates data/processed/mcma-fugues.jsonl --exposition data/processed/mcma-entries.jsonl
```

`entries` finds each fugue's subject (what the second voice repeats of the
first), its entries (diatonic interval matching, so tonal answers match;
inversion, augmentation and diminution where a voice enters), the exposition
and the countersubject, and compares Bach's answers with Fugue Lab's
`makeAnswer`. `rates --exposition` rates only each complete exposition.
See `results/2026-11-18-entry-finder.md`.

## Held-out test (engine on Bach's subjects)

```bash
python -m fugue_research heldout            # → runs/heldout-{requests.jsonl,engine.jsonl,bach.*,engine.*} (gitignored)
python -m fugue_research heldout --requests runs/heldout-requests.jsonl --out results/heldout   # rerun the same inputs, keep the tables
python -m fugue_research heldout --arm hard --out runs/heldout-hard   # baseline: rules as hard constraints, no rewards
python scripts/compare_arms.py --split dev runs/heldout runs/heldout-hard   # arms side by side
```

Generates an exposition from each of Bach's subjects (same voices and entry
order; subject lengths from Algomus where available) and rates both sides
with the same report. See `results/2026-11-18-heldout.md`.

Language-model arm: the same saved requests, asked in ABC (`fugue_research/llm.py`, `abc.py`).
`ask` is resumable and can run anywhere with a backend: a shell command that reads the prompt on stdin
(`claude -p`), or the Anthropic API (`--backend anthropic --target <model>`, needs `ANTHROPIC_API_KEY`).

```bash
python -m fugue_research llm prompts --requests runs/heldout-requests.jsonl --out runs/arm-llm
python -m fugue_research llm ask --out runs/arm-llm --target "cd /tmp && claude -p" --jobs 4 --limit 5
python -m fugue_research llm rate --out runs/arm-llm   # parse, check the subject, find the exposition, rate like Bach
python scripts/compare_arms.py --split all runs/heldout runs/arm-llm
```

## How scores are read

MusicXML (`fugue_research/musicxml.py`): one voice per part, in sounding
pitch; ties merged; grace and cue notes skipped; only a chord's main note
kept; pickup bars aligned to the bar line; repeats not unfolded. Voice
numbers are decided per measure, because editors renumber them freely: a
measure with one voice keeps it whatever its number, and where a part has
two voices at once only its dominant voice is kept (in MCMA's fugues, 194 of
75,583 notes, mostly final-chord divisi).

MIDI (`smf.py`, `voices.py`): one voice per (track, channel); drums dropped;
tick 0 is taken as the first downbeat, so a file that starts with an upbeat
and no padding rest gets shifted bar lines.

## Caveats

- Rates cover **whole fugues** (or the first N bars), not expositions.
- Strong-beat dissonances are classified by Fugue Lab's report (needs its
  `classify-dissonances` change or later); only `unexplainedDissonance` is an
  error-like count, and even that should be read against Bach's own rate.
- Only the first time signature is used. Changes are counted in `warnings`.
- Voices are ordered top to bottom by mean pitch, matching the engine.
- The report does not yet recognize retardations, ornamented resolutions or
  4ths against the bass (see `../fugue-lab/CLAUDE.md`).

## Tests

```bash
python -m unittest discover -s tests -t .
FUGUE_LAB=../fugue-lab python -m unittest discover -s tests -t .   # adds an engine round trip
```

The round trip generates fugues with the engine, writes MIDI, ingests it and
checks that the report matches the engine's own, tick for tick.

## License and data

Code: MIT, see [LICENSE](LICENSE). MCMA itself is not committed (download it
as described above). The committed files that contain note data adapted from
MCMA (`listening/examples/` and the `results/heldout-*.jsonl` files) are under
CC BY-NC-SA 4.0, like MCMA; see [DATA_LICENSE.md](DATA_LICENSE.md) for the
list, the attribution and what was changed.
