import unittest

from fugue_research.smf import read_midi
from fugue_research.voices import extract_piece, meter_for
from tests.midiwriter import conductor, notes_track, smf


class MeterTest(unittest.TestCase):
    # The shared table: fugue-lab's src/engine/engine.test.ts ("meter table matches
    # fugue-research") checks the x/4 and x/8 rows against the engine's timeGrid.
    # Keep the two in step: (numerator, denominator) -> (beat ticks, beats per bar)
    # at 24 ticks per quarter.
    SHARED_TABLE = {
        (2, 2): (48, 2), (3, 2): (48, 3),
        (2, 4): (24, 2), (3, 4): (24, 3), (4, 4): (24, 4),
        (3, 8): (36, 1), (6, 8): (36, 2), (9, 8): (36, 3), (12, 8): (36, 4),
        (6, 16): (18, 2), (12, 16): (18, 4),
    }

    def test_shared_meter_table(self):
        for (n, d), want in self.SHARED_TABLE.items():
            m = meter_for(n, d, 24)
            self.assertEqual((m.beat_ticks, m.beats_per_bar), want, f"{n}/{d}")

    def test_simple_and_compound_meters(self):
        cases = {(3, 16): (18, 1), (9, 16): (18, 3), (6, 4): (72, 2), (4, 2): (48, 4), (2, 8): (12, 2)}
        for (n, d), want in cases.items():
            m = meter_for(n, d, 24)
            self.assertEqual((m.beat_ticks, m.beats_per_bar), want, f"{n}/{d}")

    def test_beat_must_fit_the_grid(self):
        with self.assertRaises(ValueError):
            meter_for(4, 64, 8)


class ExtractTest(unittest.TestCase):
    def test_orders_voices_top_to_bottom_and_quantizes(self):
        bass = notes_track([(48, 0, 960), (43, 960, 1920)], channel=1, name="Bass")
        sop = notes_track([(72, 0, 480), (74, 480, 960), (76, 960, 1920)], channel=0, name="Soprano")
        p = extract_piece(read_midi(smf([conductor(), bass, sop])), tpq=24)
        self.assertEqual(p.voice_names, ["Soprano", "Bass"])
        self.assertEqual(p.voices[0][0], {"pitch": 72, "start": 0, "dur": 24})
        self.assertEqual(p.voices[1][1], {"pitch": 43, "start": 48, "dur": 48})
        self.assertEqual((p.meter.beat_ticks, p.meter.beats_per_bar), (24, 4))
        self.assertEqual(p.length, 96)
        self.assertEqual(p.stats["quantMaxError"], 0.0)
        self.assertEqual(p.warnings, [])

    def test_quantization_error_is_measured(self):
        # 480 ppq on a 24-tick grid: one grid tick = 20 MIDI ticks; 5 MIDI ticks late = 0.25 grid tick.
        a = notes_track([(72, 5, 485)])
        b = notes_track([(60, 0, 480)], channel=1)
        p = extract_piece(read_midi(smf([conductor(), a, b])), tpq=24)
        self.assertEqual(p.voices[0][0], {"pitch": 72, "start": 0, "dur": 24})
        self.assertAlmostEqual(p.stats["quantMaxError"], 0.25)
        self.assertEqual(p.stats["quantMovedEdges"], 2)

    def test_format_0_splits_by_channel_and_drops_drums(self):
        from tests.midiwriter import track
        ev = []
        for ch, pitch in ((0, 72), (1, 55), (9, 36)):
            ev += [(0, bytes([0x90 | ch, pitch, 80])), (480, bytes([0x80 | ch, pitch, 0]))]
        p = extract_piece(read_midi(smf([track(ev)], fmt=0)))
        self.assertEqual([v[0]["pitch"] for v in p.voices], [72, 55])
        self.assertTrue(any("drum" in w for w in p.warnings))
        self.assertTrue(any("no time signature" in w for w in p.warnings))

    def test_overlaps_inside_a_voice_are_counted(self):
        a = notes_track([(72, 0, 600), (74, 480, 960)])
        b = notes_track([(60, 0, 960)], channel=1)
        p = extract_piece(read_midi(smf([conductor(), a, b])))
        self.assertEqual(p.stats["overlaps"], 1)


if __name__ == "__main__":
    unittest.main()
