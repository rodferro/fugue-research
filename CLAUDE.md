# fugue-research — notes for Claude Code

Python research harness for Fugue Lab (sibling repo `../fugue-lab`). Read
`../fugue-lab/docs/RESEARCH.md` (plan, metrics, milestones) and
`../fugue-lab/docs/decisions.md` before changing direction; log new decisions
there, not here.

## Layout

```
fugue_research/
  smf.py        Standard MIDI File reader (formats 0/1), stdlib only
  musicxml.py   MusicXML reader (.mxl/.musicxml), one voice per part; MCMA's format
  voices.py     Line/Piece, finish_piece (quantize, order, stats), Meter; MIDI → Piece
  ingest.py     scan / ingest a dataset folder → JSONL (one piece per line)
  entries.py    entry-finder: subject, entries, exposition, countersubject; answer check vs makeAnswer
  keys.py       key plans (title key, bar-by-bar estimate) for the report's interval spelling
  rates.py      reference rates: build report requests, run fugue-cli --jsonl, summarize
  __main__.py   python -m fugue_research <scan|ingest|rates>
tests/          unittest; midiwriter.py / musicxmlwriter.py build test scores, fake_cli.py stands in for fugue-cli
data/raw/       downloaded datasets (not committed)
data/processed/ JSONL exports (not committed)
results/        rate tables (commit the .md/.json you cite; CSVs are optional)
```

## Conventions

- Notes are `{pitch, start, dur}` in integer ticks, voices ordered top (0) to
  bottom, exactly as in Fugue Lab's engine. Default grid: 24 ticks per quarter.
- **Don't reimplement the voice-leading report in Python.** Metrics come from
  `fugue-cli report` so the generator and the reference use one implementation.
  If a metric needs changing, change `../fugue-lab/src/engine/report.ts`.
- The data pipeline stays dependency-free (stdlib only). Training code, when it
  arrives, can add dependencies as an optional extra in `pyproject.toml`.
- Every rate table records its options (`beat`, `bars`, `suspensions`) in the
  `.json`; quote them with any number you report.

## Checks

`python -m unittest discover -s tests -t .`, plus the engine round trip with
`FUGUE_LAB=../fugue-lab` (needs `npm install` there). The round trip is the
guard that ingest + rates reproduce the engine's own report tick for tick.

## Next

1. Done 2026-11-17: first reference rates (`results/2026-11-17-first-reference-rates.md`).
2. Classify strong-beat dissonances in `../fugue-lab/src/engine/report.ts`
   (passing, neighbour, appoggiatura, chordal seventh, unexplained) so the
   violation metric stops counting Bach's normal dissonance as errors.
3. Entry-finder/labeler: find subject and answer entries (transposed interval
   patterns; real vs tonal), which also gives exposition boundaries for
   exposition-only rates.
4. Calibrate `SUSP_REWARD` in `../fugue-lab/src/engine/counterpoint.ts` and the
   0.1–0.8 suspensions-per-bar test bound against the Bach rates (4 voices
   already match Bach's openings; 3 voices are low).
