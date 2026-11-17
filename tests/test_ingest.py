import os
import tempfile
import unittest

from fugue_research.ingest import ingest, read_pieces, scan
from tests.midiwriter import conductor, notes_track, smf
from tests.musicxmlwriter import attributes, measure, mxl, note, score

TWO_VOICES = mxl(score([("Upper", [measure("1", attributes(1, 4, 4), note("C", 5, 4))]), ("Lower", [measure("1", attributes(1, 4, 4), note("C", 4, 4))])]))
ONE_VOICE = mxl(score([("Upper", [measure("1", attributes(1, 4, 4), note("C", 5, 4))])]))
MIDI_TWO = smf([conductor(), notes_track([(72, 0, 480)]), notes_track([(60, 0, 480)], channel=1)])

WTC_META = "ID,Last Name,Title,Catalog Number\nBachJS-BWV846-1,Bach,\"Prelude N.1 in C major, BWV 846\",BWV 846\nBachJS-BWV846-2,Bach,\"Fugue N.1 in C major, BWV 846\",BWV 846\nBachJS-BWV847-2,Bach,\"Fugue N.2 in C minor, BWV 847\",BWV 847\nBachJS-BWV848-2,Bach,\"Fugue N.3 in C# major, BWV 848\",BWV 848\n"
KDF_META = "ID,Title\nBachJS-BWV1080-C01,\"Kunst der Fuge, BWV 1080 – Contrapunctus I\"\nBachJS-BWV1080-C10A,\"Kunst der Fuge, BWV 1080 – Contrapunctus X (Alternative Version)\"\nBachJS-BWV1080-C12,\"Kunst der Fuge, BWV 1080 – Contrapunctus XII Canon at the Octave\"\n"


class IngestTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        root = self.root = self.dir.name
        files = {
            "bach_js/wtc1/metadata.csv": WTC_META.encode(),
            "bach_js/wtc1/BachJS-BWV846-1.mxl": TWO_VOICES,
            "bach_js/wtc1/BachJS-BWV846-2.mxl": TWO_VOICES,
            "bach_js/wtc1/BachJS-BWV847-2.mxl": b"not a zip",
            "bach_js/wtc1/BachJS-BWV848-2.mxl": ONE_VOICE,
            "bach_js/kunst_der_fuge/metadata.csv": KDF_META.encode(),
            "bach_js/kunst_der_fuge/BachJS-BWV1080-C01.mxl": TWO_VOICES,
            "bach_js/kunst_der_fuge/BachJS-BWV1080-C10A.mxl": TWO_VOICES,
            "bach_js/kunst_der_fuge/BachJS-BWV1080-C12.mxl": TWO_VOICES,
            "bach_js/inventions/BachJS-BWV772.mxl": TWO_VOICES,
            "midi/Fuga-1.mid": MIDI_TWO,
            "midi/notes.xml": b"<?xml version='1.0'?><catalog/>",
        }
        for rel, data in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)

    def tearDown(self):
        self.dir.cleanup()

    def test_default_filter_selects_fugues_by_title(self):
        out = os.path.join(self.root, "out", "pieces.jsonl")
        res = ingest(self.root, out)
        self.assertEqual(res, {"selected": 5, "ok": 3, "failed": 2})
        pieces = {p["id"]: p for p in read_pieces(out)}
        self.assertEqual(sorted(pieces), ["BachJS-BWV1080-C01", "BachJS-BWV846-2", "BachJS-BWV847-2", "BachJS-BWV848-2", "Fuga-1"])
        good = pieces["BachJS-BWV846-2"]
        self.assertEqual((good["collection"], good["title"], good["catalog"]), ("bach_js/wtc1", "Fugue N.1 in C major, BWV 846", "BWV 846"))
        self.assertEqual(good["voiceNames"], ["Upper", "Lower"])
        self.assertEqual(good["meter"], {"numerator": 4, "denominator": 4, "beatTicks": 24, "beatsPerBar": 4, "changes": 0})
        self.assertIn("cannot read", pieces["BachJS-BWV847-2"]["error"])
        self.assertIn("only 1 voice", pieces["BachJS-BWV848-2"]["error"])
        self.assertEqual(len(pieces["Fuga-1"]["voices"]), 2)  # MIDI still works

    def test_filters_can_be_widened(self):
        res = ingest(self.root, os.path.join(self.root, "all.jsonl"), include=None, exclude=None)
        self.assertEqual(res["selected"], 9)  # every score; the non-MusicXML .xml is skipped

    def test_scan_reports_types_titles_and_selection(self):
        text = scan(self.root)
        for part in (".mxl 8", ".csv 2", ".mid 1", ".xml 1"):
            self.assertIn(part, text)
        self.assertIn("5 of 9 scores", text)
        self.assertIn("+ bach_js/wtc1/BachJS-BWV846-2.mxl  (Fugue N.1 in C major, BWV 846)", text)
        self.assertIn("- bach_js/wtc1/BachJS-BWV846-1.mxl  (Prelude N.1 in C major, BWV 846)", text)
        self.assertIn("3 / 4    bach_js/wtc1", text)
        self.assertIn("1 / 3    bach_js/kunst_der_fuge", text)


if __name__ == "__main__":
    unittest.main()
