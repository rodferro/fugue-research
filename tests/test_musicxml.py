import os
import tempfile
import unittest
import xml.etree.ElementTree as ET

from fugue_research.musicxml import MusicXmlError, read_musicxml, read_musicxml_file
from tests.musicxmlwriter import attributes, backup, measure, mxl, note, rest, score


def piece(parts, tpq=24):
    return read_musicxml(ET.fromstring(score(parts)), tpq)


TWO_PART = [
    ("Upper", [measure("1", attributes(2, 4, 4), note("C", 5, 4), note("D", 5, 2), note("E", 5, 2))]),
    ("Lower", [measure("1", attributes(2, 4, 4), note("C", 4, 8))]),
]


class MusicXmlTest(unittest.TestCase):
    def test_parts_become_voices_in_sounding_order(self):
        p = piece(list(reversed(TWO_PART)))  # lower part listed first: still ordered top to bottom
        self.assertEqual(p.voice_names, ["Upper", "Lower"])
        self.assertEqual(p.voices[0], [{"pitch": 72, "start": 0, "dur": 48}, {"pitch": 74, "start": 48, "dur": 24}, {"pitch": 76, "start": 72, "dur": 24}])
        self.assertEqual(p.voices[1], [{"pitch": 60, "start": 0, "dur": 96}])
        self.assertEqual((p.meter.numerator, p.meter.beat_ticks, p.meter.beats_per_bar), (4, 24, 4))
        self.assertEqual(p.warnings, [])

    def test_ties_merge_across_bar_lines(self):
        upper = [measure("1", attributes(1, 2, 4), note("G", 4, 1), note("A", 4, 1, tie="start")), measure("2", note("A", 4, 1, tie="stop"), note("F", 4, 1, alter=1))]
        lower = [measure("1", attributes(1, 2, 4), note("C", 4, 2)), measure("2", note("D", 4, 2))]
        p = piece([("U", upper), ("L", lower)])
        self.assertEqual([(n["pitch"], n["start"], n["dur"]) for n in p.voices[0]], [(67, 0, 24), (69, 24, 48), (66, 72, 24)])
        self.assertEqual(p.stats["tiesMerged"], 1)

    def test_chords_second_voices_and_grace_notes(self):
        upper = [measure("1", attributes(1, 4, 4), note("C", 5, 2), note("E", 5, 2, chord=True), note("D", 5, 1, grace=True), note("D", 5, 2), backup(4), note("G", 4, 4, voice="2"))]
        lower = [measure("1", attributes(1, 4, 4), note("C", 3, 4))]
        p = piece([("U", upper), ("L", lower)])
        self.assertEqual([(n["pitch"], n["start"], n["dur"]) for n in p.voices[0]], [(72, 0, 48), (74, 48, 48)])
        self.assertEqual((p.stats["chordNotesDropped"], p.stats["extraVoiceNotesDropped"], p.stats["graceNotesSkipped"]), (1, 1, 1))
        self.assertTrue(any("two voices at once" in w for w in p.warnings))

    def test_voice_numbers_can_change_between_measures(self):
        # The editor tags the line as voice 2 in bar 1 and voice 1 in bars 2-3; nothing is dropped.
        upper = [measure("1", attributes(1, 2, 4), note("C", 5, 2, voice="2")), measure("2", note("D", 5, 2)), measure("3", note("E", 5, 2))]
        lower = [measure("1", attributes(1, 2, 4), note("C", 4, 2)), measure("2", note("B", 3, 2)), measure("3", note("C", 4, 2))]
        p = piece([("U", upper), ("L", lower)])
        self.assertEqual([n["pitch"] for n in p.voices[0]], [72, 74, 76])
        self.assertEqual(p.stats["extraVoiceNotesDropped"], 0)

    def test_ties_merge_when_the_voice_number_changes(self):
        upper = [measure("1", attributes(1, 2, 4), note("C", 5, 1), note("D", 5, 1, voice="1", tie="start")), measure("2", note("D", 5, 1, voice="2", tie="stop"), note("C", 5, 1, voice="2"))]
        lower = [measure("1", attributes(1, 2, 4), note("C", 4, 2)), measure("2", note("C", 4, 2))]
        p = piece([("U", upper), ("L", lower)])
        self.assertEqual([(n["pitch"], n["start"], n["dur"]) for n in p.voices[0]], [(72, 0, 24), (74, 24, 48), (72, 72, 24)])

    def test_rests_and_divisions_changes(self):
        upper = [measure("1", attributes(2, 2, 4), rest(2), note("C", 5, 2)), measure("2", attributes(6), note("D", 5, 2), note("E", 5, 2), note("F", 5, 2), note("G", 5, 6))]
        lower = [measure("1", attributes(1, 2, 4), note("C", 4, 2)), measure("2", note("G", 3, 2))]
        p = piece([("U", upper), ("L", lower)])
        # Triplet eighths (2 of 6 divisions) are 8 ticks on a 24-tick grid.
        self.assertEqual([(n["start"], n["dur"]) for n in p.voices[0]], [(24, 24), (48, 8), (56, 8), (64, 8), (72, 24)])

    def test_pickup_measure_is_aligned_to_the_bar(self):
        upper = [measure("0", attributes(1, 4, 4), note("G", 4, 1), implicit=True), measure("1", note("C", 5, 4))]
        lower = [measure("0", attributes(1, 4, 4), rest(1), implicit=True), measure("1", note("C", 4, 4))]
        p = piece([("U", upper), ("L", lower)])
        self.assertEqual([(n["pitch"], n["start"]) for n in p.voices[0]], [(67, 72), (72, 96)])
        self.assertEqual(p.stats["pickupShift"], 3.0)

    def test_transposing_part_is_read_in_sounding_pitch(self):
        upper = [measure("1", attributes(1, 4, 4, transpose=-12), note("C", 6, 4))]
        p = piece([("U", upper), ("L", [measure("1", attributes(1, 4, 4), note("C", 3, 4))])])
        self.assertEqual(p.voices[0][0]["pitch"], 72)

    def test_compound_meter_beats(self):
        parts = [(n, [measure("1", attributes(2, 12, 16), note("C", o, 6))]) for n, o in (("U", 5), ("L", 4))]
        m = piece(parts).meter
        self.assertEqual((m.beat_ticks, m.beats_per_bar), (18, 4))

    def test_reads_mxl_archives(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.mxl")
            with open(path, "wb") as f:
                f.write(mxl(score(TWO_PART), "inner/BachJS-X.xml"))
            self.assertEqual(len(read_musicxml_file(path).voices), 2)
            bad = os.path.join(d, "bad.mxl")
            with open(bad, "wb") as f:
                f.write(b"not a zip")
            with self.assertRaises(MusicXmlError):
                read_musicxml_file(bad)

    def test_rejects_timewise_scores(self):
        with self.assertRaises(MusicXmlError):
            read_musicxml(ET.fromstring("<score-timewise/>"))


if __name__ == "__main__":
    unittest.main()
