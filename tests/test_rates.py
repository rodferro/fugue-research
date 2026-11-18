import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest

from fugue_research.ingest import ingest, read_pieces
from fugue_research.rates import RateOptions, build_request, compute_rates, crop, run_cli

HERE = os.path.dirname(os.path.abspath(__file__))
FAKE = f"{shlex.quote(sys.executable)} {shlex.quote(os.path.join(HERE, 'fake_cli.py'))}"


def piece(pid, voices, num=4, den=4, beat=24, beats=4, collection="C"):
    return {"id": pid, "collection": collection, "ticksPerQuarter": 24, "meter": {"numerator": num, "denominator": den, "beatTicks": beat, "beatsPerBar": beats, "changes": 0}, "voices": voices, "stats": {"quantMaxError": 0.0}, "warnings": []}


def line(*rows):
    return [{"pitch": p, "start": s, "dur": d} for p, s, d in rows]


class BuildTest(unittest.TestCase):
    def test_request_uses_the_meter_beat(self):
        p = piece("a", [line((72, 0, 96)), line((60, 0, 96))], 12, 8, 36, 4)
        req, notes = build_request(p, RateOptions())
        self.assertEqual((req["ticksPerBeat"], req["beatsPerBar"], req["strongEvery"], req["suspensions"]), (36, 4, 36, True))
        self.assertTrue(req["classify"])
        self.assertFalse(build_request(p, RateOptions(classify=False))[0]["classify"])
        self.assertNotIn("meters", req)
        req, notes = build_request(p, RateOptions(beat="quarter"))
        self.assertEqual((req["ticksPerBeat"], req["beatsPerBar"]), (24, 6))
        p38 = piece("b", [line((72, 0, 36)), line((60, 0, 36))], 3, 8, 12, 3)
        req, notes = build_request(p38, RateOptions(beat="quarter"))
        self.assertEqual(req["ticksPerBeat"], 12)
        self.assertTrue(notes)

    def test_key_plans(self):
        p = piece("a", [line((72, 0, 96)), line((60, 0, 96))])
        p["title"] = "Fugue N.1 in C major, BWV 846"
        self.assertEqual(build_request(p, RateOptions(keys="title"))[0]["keys"], [{"start": 0, "key": {"tonic": 0, "mode": "major"}}])
        self.assertEqual(build_request(p, RateOptions(keys="local"))[0]["keys"][0]["key"], {"tonic": 0, "mode": "major"})
        self.assertNotIn("keys", build_request(p, RateOptions(keys="detect"))[0])

    def test_crop_cuts_at_the_bar(self):
        v = crop([line((72, 0, 90), (74, 90, 20), (76, 120, 10))], 96)
        self.assertEqual(v, [line((72, 0, 90), (74, 90, 6))])


class HarnessTest(unittest.TestCase):
    def test_rows_and_summary_through_a_cli(self):
        pieces = [
            piece("a", [line((72, 0, 192)), line((60, 0, 192))], collection="X"),  # 2 bars, 2 voices
            piece("b", [line((72, 0, 96)), line((67, 0, 96)), line((60, 0, 96))], collection="X"),  # 1 bar, 3 voices
            piece("c", [[], line((60, 0, 96))], collection="Y"),  # one voice left after dropping the empty one: the CLI rejects it
            {"id": "d", "collection": "Y", "error": "not a Standard MIDI File"},
        ]
        with tempfile.TemporaryDirectory() as d:
            prefix = os.path.join(d, "r", "rates")
            s = compute_rates(pieces, HERE, prefix, cli=FAKE)
            self.assertEqual(s["all"]["pieces"], 2)
            self.assertEqual(s["all"]["bars"], 3)
            p5 = s["all"]["kinds"]["parallel5"]
            self.assertEqual(p5["count"], 5)
            self.assertAlmostEqual(p5["perBar"], round(5 / 3, 4))
            self.assertAlmostEqual(p5["perPairBar"], round(5 / (2 * 1 + 1 * 3), 4))
            self.assertEqual(p5["meanPerBar"], round((1 + 3) / 2, 4))
            self.assertEqual(sorted(s["byVoices"]), ["2", "3"])
            self.assertEqual(sorted(s["failed"]), ["c", "d"])
            with open(prefix + ".csv") as f:
                header = f.readline()
            self.assertIn("perPairBar_crossing", header)
            with open(prefix + ".md") as f:
                self.assertIn("| all | 2 | 3.0 | 1.667 |", f.read())

    def test_meter_filter(self):
        pieces = [piece("a", [line((72, 0, 96)), line((60, 0, 96))]), piece("b", [line((72, 0, 96)), line((60, 0, 96))], 2, 2, 48, 2)]
        with tempfile.TemporaryDirectory() as d:
            s = compute_rates(pieces, HERE, os.path.join(d, "m"), RateOptions(meters=("4/4",)), cli=FAKE)
        self.assertEqual(s["all"]["pieces"], 1)
        self.assertEqual(s["options"]["meters"], ["4/4"])

    def test_exposition_crop(self):
        pieces = [piece("a", [line((72, 0, 192)), line((60, 0, 192))]), piece("b", [line((72, 0, 96)), line((60, 0, 96))])]
        with tempfile.TemporaryDirectory() as d:
            s = compute_rates(pieces, HERE, os.path.join(d, "x"), RateOptions(exposition={"a": 96}), cli=FAKE)
        self.assertEqual((s["all"]["pieces"], s["all"]["bars"]), (1, 1.0))

    def test_bad_cli_raises(self):
        from fugue_research.rates import CliError
        with self.assertRaises(CliError):
            run_cli([{"voices": []}], HERE, f"{shlex.quote(sys.executable)} -c 'import sys; sys.exit(3)'")


@unittest.skipUnless(os.environ.get("FUGUE_LAB"), "set FUGUE_LAB (and FUGUE_CLI if tsx is unavailable) to run against the real engine")
class EngineRoundTripTest(unittest.TestCase):
    """Generate a fugue with the engine, write MIDI, ingest it, and check the report matches the engine's own."""

    def test_round_trip_matches_engine_report(self):
        lab = os.environ["FUGUE_LAB"]
        cli = os.environ.get("FUGUE_CLI", "npx tsx src/cli/fugue-cli.ts")
        subject = [[62, 0, 4], [69, 4, 4], [70, 8, 2], [69, 10, 2], [67, 12, 2], [65, 14, 2], [64, 16, 2], [62, 18, 2], [61, 20, 2], [64, 22, 2], [62, 24, 8]]
        with tempfile.TemporaryDirectory() as d:
            midi = os.path.join(d, "gen", "Fuga-test.mid")
            os.makedirs(os.path.dirname(midi))
            for voices in (3, 4):
                req = {"subject": [{"pitch": p, "start": s, "dur": du} for p, s, du in subject], "settings": {"voices": voices, "seed": 4}, "report": {"suspensions": True}, "midi": midi}
                out = subprocess.run(shlex.split(cli) + ["generate", "-"], cwd=lab, input=json.dumps(req), capture_output=True, text=True, check=True)
                gen = json.loads(out.stdout)
                ingest(os.path.join(d, "gen"), os.path.join(d, "p.jsonl"))
                p = read_pieces(os.path.join(d, "p.jsonl"))[0]
                scale = p["ticksPerQuarter"] // gen["ticksPerBeat"]
                want_voices = [[{"pitch": n["pitch"], "start": n["start"] * scale, "dur": n["dur"] * scale} for n in v] for v in gen["notes"]]
                self.assertEqual(p["voices"], want_voices)
                req2, _ = build_request(p, RateOptions())
                got = run_cli([req2], lab, cli)[0]
                want = [{"kind": i["kind"], "tick": i["tick"] * scale, "voices": i["voices"]} for i in gen["issues"]]
                self.assertEqual(got["issues"], want)
                self.assertEqual(got["summary"]["counts"], gen["report"]["counts"])


if __name__ == "__main__":
    unittest.main()
