import os
import tempfile
import unittest

from fugue_research.heldout import build_requests, load_requests, rest_ratio, save_requests, subject_request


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
        self.assertEqual((s["voices"], s["seed"], s["meter"], s["ticksPerQuarter"], s["entryOrder"], s["cadence"]), (3, 3, "4/4", 4, [0, 1, 2], False))
        self.assertEqual(s["key"], {"tonic": 0, "mode": "major"})

    def test_reference_length_trims_the_subject(self):
        p = piece()
        req, _ = subject_request(p, analysis(p), 0.75, 1)  # three 16ths
        self.assertEqual(len(req["subject"]), 3)

    def test_meters_and_grids(self):
        # 3/8: engine meter 3/8, subject in 16ths stays on the 4-tick grid.
        p38 = piece(3, 8, 12, 3)
        req, why = subject_request(p38, analysis(p38), None, 1)
        self.assertEqual((why, req["settings"]["meter"], req["settings"]["ticksPerQuarter"]), ("", "3/8", 4))
        # 2/2: halved to 2/4, so the half-note beat becomes the engine's quarter; 16ths become 32nds (grid 8).
        p22 = piece(2, 2, 48, 2)
        req, _ = subject_request(p22, analysis(p22), None, 1)
        self.assertEqual((req["settings"]["meter"], req["settings"]["ticksPerQuarter"]), ("2/4", 8))
        self.assertEqual(req["subject"][1], {"pitch": 61, "start": 3, "dur": 1})
        # 32nds in 4/4 need the 8-tick grid; triplet 16ths need 12.
        fine = piece(notes=[{"pitch": 60 + i, "start": 3 * i, "dur": 3} for i in range(6)])
        self.assertEqual(subject_request(fine, analysis(fine), None, 1)[0]["settings"]["ticksPerQuarter"], 8)
        trip = piece(notes=[{"pitch": 60 + i, "start": 4 * i, "dur": 4} for i in range(6)])
        self.assertEqual(subject_request(trip, analysis(trip), None, 1)[0]["settings"]["ticksPerQuarter"], 12)
        # 6/16 doubled to 6/8; 6/4 to 6/8 halved.
        p616 = piece(6, 16, 18, 2)
        self.assertEqual(subject_request(p616, analysis(p616), None, 1)[0]["settings"]["meter"], "6/8")
        p64 = piece(6, 4, 72, 2)
        self.assertEqual(subject_request(p64, analysis(p64), None, 1)[0]["settings"]["meter"], "6/8")

    def test_skips(self):
        self.assertEqual(subject_request(piece(voices=5), analysis(piece(voices=5)), None, 1)[1], "5 voices")
        self.assertEqual(subject_request(piece(5, 8, 12, 5), analysis(piece()), None, 1)[1], "meter 5/8")


class SavedRequestsTest(unittest.TestCase):
    def test_saved_requests_reload_exactly(self):
        p = piece()
        a = dict(analysis(p), id="x", complete=True)
        reqs, srcs, skipped = build_requests({"x": p}, {"x": a}, {}, 2)
        self.assertEqual(([s for _, s in srcs], skipped), ([1, 2], {}))
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "r.jsonl")
            save_requests(path, reqs, srcs)
            back, bsrcs, bskipped = load_requests(path, {"x": p})
            self.assertEqual(back, reqs)
            self.assertEqual([(q["id"], s) for q, s in bsrcs], [("x", 1), ("x", 2)])
            self.assertEqual(load_requests(path, {"x": p}, "test")[0], [])  # "" collection is dev
            self.assertEqual(load_requests(path, {})[2], {"x": "not in corpus"})


class RestRatioTest(unittest.TestCase):
    def test_leaves_the_piece_out_and_guards_zero(self):
        v3 = [[{"pitch": 60, "start": 0, "dur": 1}]] * 3
        pieces = {i: {"id": i, "collection": "wtc_ii", "voices": v3} for i in "abc"}
        pieces["t"] = {"id": "t", "collection": "the_well-tempered_clavier_book_I", "voices": v3}
        levels = {"a": {"expo": 1.0, "rest": 2.0}, "b": {"expo": 3.0, "rest": 2.0}, "c": {"expo": 0.5, "rest": None},
                  "t": {"expo": 9.0, "rest": 9.0}}
        self.assertEqual(rest_ratio(levels, pieces, "t", 3), 1.0)   # test piece: all dev pieces, (1+3)/2 / 2
        self.assertEqual(rest_ratio(levels, pieces, "a", 3), 1.5)   # dev piece: itself left out, 3 / 2
        self.assertIsNone(rest_ratio(levels, pieces, "a", 4))       # no dev pieces with 4 voices
        zero = {"a": {"expo": 1.0, "rest": 0.0}, "b": {"expo": 1.0, "rest": 0.0}}
        self.assertIsNone(rest_ratio(zero, pieces, "t", 3))


if __name__ == "__main__":
    unittest.main()
