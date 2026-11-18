import unittest

from fugue_research.heldout import subject_request


def piece(num=4, den=4, beat=24, beats=4, voices=3, notes=None):
    notes = notes or [{"pitch": 60 + i, "start": 12 + 6 * i, "dur": 6} for i in range(6)]
    vs = [notes] + [[{"pitch": 48, "start": 200, "dur": 24}] for _ in range(voices - 1)]
    return {"id": "x", "title": "Fugue N.1 in C major", "collection": "", "ticksPerQuarter": 24,
            "meter": {"numerator": num, "denominator": den, "beatTicks": beat, "beatsPerBar": beats}, "voices": vs}


def analysis(p):
    return {"subject_voice": 0, "subject": p["voices"][0], "exposition": [{"voice": i} for i in range(len(p["voices"]))]}


class SubjectRequestTest(unittest.TestCase):
    def test_request_keeps_the_subject_and_its_place_in_the_bar(self):
        p = piece()
        req, why = subject_request(p, analysis(p), None, 3)
        self.assertEqual(why, "")
        self.assertEqual(req["subject"][0], {"pitch": 60, "start": 2, "dur": 1})  # an eighth into the bar stays there
        s = req["settings"]
        self.assertEqual((s["voices"], s["seed"], s["beatsPerBar"], s["entryOrder"], s["cadence"]), (3, 3, 4, [0, 1, 2], False))
        self.assertEqual(s["key"], {"tonic": 0, "mode": "major"})

    def test_reference_length_trims_the_subject(self):
        p = piece()
        req, _ = subject_request(p, analysis(p), 0.75, 1)  # three 16ths
        self.assertEqual(len(req["subject"]), 3)

    def test_skips(self):
        self.assertEqual(subject_request(piece(3, 8, 12, 3), analysis(piece()), None, 1)[1], "meter 3/8")
        self.assertEqual(subject_request(piece(voices=5), analysis(piece(voices=5)), None, 1)[1], "5 voices")
        fine = piece(notes=[{"pitch": 60 + i, "start": 3 * i, "dur": 3} for i in range(6)])  # 32nds
        self.assertEqual(subject_request(fine, analysis(fine), None, 1)[1], "notes finer than a 16th")
        p22 = piece(2, 2, 48, 2)
        self.assertEqual(subject_request(p22, analysis(p22), None, 1)[0]["settings"]["beatsPerBar"], 4)


if __name__ == "__main__":
    unittest.main()
