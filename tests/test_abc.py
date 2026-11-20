import unittest

from fugue_research.abc import AbcError, extract, key_fifths, key_name, parse, signature, spell, write_voice
from fugue_research.llm import feedback, prompt_for, reply_piece, subject_kept


SUBJECT = [{"pitch": 62, "start": 2, "dur": 2}, {"pitch": 69, "start": 4, "dur": 4}, {"pitch": 70, "start": 8, "dur": 2},
           {"pitch": 73, "start": 10, "dur": 6}, {"pitch": 74, "start": 16, "dur": 4}]
REQ = {"subject": SUBJECT, "settings": {"voices": 2, "seed": 1, "meter": "4/4", "ticksPerQuarter": 4,
                                        "entryOrder": [1, 0], "key": {"tonic": 2, "mode": "minor"}}}


class AbcTest(unittest.TestCase):
    def test_keys(self):
        self.assertEqual((key_fifths("C"), key_fifths("Am"), key_fifths("F#m"), key_fifths("Bb"), key_fifths("Ebm")), (0, 0, 3, -2, -6))
        self.assertEqual(key_name({"tonic": 1, "mode": "minor"}), "C#m")
        self.assertEqual(signature(-2), {"C": 0, "D": 0, "E": -1, "F": 0, "G": 0, "A": 0, "B": -1})
        self.assertEqual(spell(73, signature(-1), True), ("C", 1, 5))  # C# in D minor

    def test_write_then_read(self):
        text = write_voice(SUBJECT, 16, 2, -1, True)
        self.assertEqual(text, "z D A2 B ^c3 | d2")  # gap as rest, B flat from the key, C sharp marked
        notes = parse("L:1/8\nK:Dm\n" + text, 4)["voices"][0]
        self.assertEqual(notes, SUBJECT)

    def test_ties_bars_and_accidentals(self):
        v = parse("M:3/4\nL:1/8\nK:C\n^F2 F2- F2 | F2 z4 |", 12)["voices"][0]
        self.assertEqual(v, [{"pitch": 66, "start": 0, "dur": 12}, {"pitch": 66, "start": 12, "dur": 24}, {"pitch": 65, "start": 36, "dur": 12}])

    def test_tuplets_broken_rhythm_and_voices(self):
        r = parse("X:1\nM:2/4\nL:1/16\nK:G\nV:2\n(3ABc2 F>G G<A |\nV:1\n[V:1] d8 |\nV:2\nZ |", 48)
        self.assertEqual(r["ids"], ["1", "2"])
        v2 = r["voices"][1]
        self.assertEqual([(n["pitch"], n["dur"]) for n in v2], [(69, 8), (71, 8), (72, 16), (66, 18), (67, 6), (67, 6), (69, 18)])
        self.assertEqual(r["lengths"], [96, 176])

    def test_refusals(self):
        with self.assertRaises(AbcError):
            parse("K:C\n[CEG]2 |", 4)
        with self.assertRaises(AbcError):
            parse("K:C\n|: C2 D2 :|", 4)
        with self.assertRaises(AbcError):
            parse("L:1/32\nK:C\nC D", 4)  # a 32nd is off a 4-tick grid

    def test_extract(self):
        self.assertEqual(extract("Here:\n```abc\nK:C\nC\n```\nDone"), "K:C\nC\n")
        self.assertEqual(extract("draft\n```\nK:C\nC\n```\nfixed\n```abc\nK:C\nD\n```"), "K:C\nD\n")  # the last block


class ReplyTest(unittest.TestCase):
    def test_prompt_holds_the_subject(self):
        p = prompt_for(REQ)
        self.assertIn("K:Dm", p)
        self.assertIn("Entry order: V:2, V:1. Voice 2", p)
        self.assertTrue(subject_kept(parse(extract(p), 48)["voices"][0], REQ))

    def test_guided_prompt(self):
        targets = {3: {"total": 0.5, "susp": 0.3}}
        p3 = prompt_for(dict(REQ, settings=dict(REQ["settings"], voices=3, entryOrder=[1, 0, 2])), "guided", targets)
        self.assertIn("about 0.50 treated strong-beat\n  dissonances per bar, about 0.30 of them suspensions", p3)
        self.assertIn("In the final ABC block, use exactly", p3)
        p2 = prompt_for(REQ, "guided", targets)  # no figures for 2 voices: the sentence goes, the rest stays
        self.assertNotIn("Bach's own", p2)
        self.assertIn("No parallel fifths", p2)

    def test_feedback(self):
        piece = {"meter": {"beatTicks": 48, "beatsPerBar": 4}, "length": 192 * 2}
        issues = [{"kind": "parallel8", "tick": 192 + 72, "voices": [1, 3]}, {"kind": "suspension", "tick": 0, "voices": [0, 1]},
                  {"kind": "passingTone", "tick": 192, "voices": [0, 1]}]
        fb = feedback(piece, "", issues, {4: {"total": 0.9, "susp": 0.5}}, 4)
        self.assertEqual(fb.splitlines(), ["- parallel octaves between V:2 and V:4 at bar 2, beat 2.5",
                                           "- Treated strong-beat dissonance: 1.00 per bar (0.50 suspensions); Bach averages 0.90 (0.50 suspensions)."])
        self.assertEqual(feedback(None, "subject changed", [], None, 4), "- It could not be used: subject changed.")

    def test_subject_check(self):
        k = [{"pitch": n["pitch"] - 12, "start": n["start"] * 12, "dur": n["dur"] * 12} for n in SUBJECT]
        self.assertTrue(subject_kept(k, REQ))  # an octave lower is fine
        k[-1]["dur"] += 24
        self.assertTrue(subject_kept(k, REQ))  # the last note may be held
        k[1]["pitch"] += 1
        self.assertFalse(subject_kept(k, REQ))

    def test_reply_piece(self):
        src = {"id": "x", "title": "Fugue in D minor", "collection": "", "voices": []}
        good = "```\nX:1\nM:4/4\nL:1/8\nK:Dm\nV:1\nz8 | z8 | z4\nV:2\nz D A2 B ^c3 | d2 z6 | z4\n```"
        piece, why = reply_piece(src, REQ, 1, good)
        self.assertEqual(why, "")
        self.assertEqual(piece["voices"][1][0], {"pitch": 62, "start": 24, "dur": 24})
        self.assertEqual(reply_piece(src, REQ, 1, "K:Dm\nV:1\nA,8")[1], "1 voices, not 2")
        self.assertEqual(reply_piece(src, REQ, 1, good.replace("^c3", "c3"))[1], "subject changed")
        self.assertTrue(reply_piece(src, REQ, 1, good.replace("z8 | z8", "[DF]8 | z8"))[1].startswith("ABC"))


if __name__ == "__main__":
    unittest.main()
