import unittest

from fugue_research.entries import analyze, compare, dpitch

Q = 24  # ticks per quarter
C = {"tonic": 0, "mode": "major"}
SUBJECT = [60, 67, 69, 67, 65, 64, 62, 60]  # C G A G F E D C, in quarters
TONAL = [67, 72, 76, 74, 72, 71, 69, 67]  # G C (a fourth, not a fifth), then exactly a fifth up: E D C B A G
CS = [64, 62, 64, 65, 67, 65, 64, 62]


def line(pitches, start, dur=Q):
    return [{"pitch": p, "start": start + i * dur, "dur": dur} for i, p in enumerate(pitches)]


def piece(voices, pid="test"):
    return {"id": pid, "voices": voices}


class CompareTest(unittest.TestCase):
    def test_tonal_answer_matches_with_a_head_change(self):
        m = compare(line(SUBJECT, 0), line(TONAL, 0), 0, 1)
        self.assertTrue(m.ok)
        self.assertEqual((m.head_changes, m.body_errors, m.exact), (2, 0, False))

    def test_late_mutation_as_in_bwv_847(self):
        # C minor: C B C G Ab ... answered G F# G C Eb ...: the 3rd and 4th intervals change.
        subj = line([72, 71, 72, 67, 68, 72, 71, 72, 74], 0)
        ans = line([79, 78, 79, 72, 75, 79, 78, 79, 81], 0)
        m = compare(subj, ans, 0, 1)
        self.assertTrue(m.ok)
        self.assertEqual((m.head_changes, m.body_errors), (2, 0))

    def test_too_many_head_changes_fail(self):
        subj = line([60, 62, 64, 65, 67, 69], 0)
        self.assertFalse(compare(subj, line([60, 63, 67, 69, 72, 74], 0), 0, 1).ok)

    def test_real_transposition_is_exact(self):
        m = compare(line(SUBJECT, 0), line([p + 7 for p in SUBJECT], 96), 0, 1)
        self.assertTrue(m.ok and m.exact)

    def test_other_rhythm_or_melody_fails(self):
        other = line(SUBJECT, 0)
        other[3]["start"] += 12  # one onset moved: one rhythm error
        self.assertEqual(compare(line(SUBJECT, 0), other, 0, 1).body_errors, 2)
        self.assertFalse(compare(line(SUBJECT, 0), line([60, 64, 65, 72, 71, 60, 59, 57], 0), 0, 1).ok)

    def test_dpitch(self):
        self.assertEqual([dpitch(p, 0) for p in (60, 62, 64, 65, 67, 69, 71, 72)], [35, 36, 37, 38, 39, 40, 41, 42])


class AnalyzeTest(unittest.TestCase):
    def three_voices(self, cs_returns=True):
        alto = line(SUBJECT, 0) + line(CS, 8 * Q) + line([60] * 8, 16 * Q)
        sop = line(TONAL, 8 * Q) + line([p + 12 for p in CS] if cs_returns else [76, 79, 72, 71, 81, 76, 74, 79], 16 * Q)
        bass = line([p - 12 for p in SUBJECT], 16 * Q)
        return [sop, alto, bass]

    def test_exposition(self):
        a = analyze(piece(self.three_voices()), C)
        self.assertEqual([n["pitch"] for n in a.subject], SUBJECT)
        self.assertEqual(a.subject_voice, 1)
        self.assertTrue(a.complete, a.warnings)
        self.assertEqual([(e.voice, e.role, e.kind, e.transposition) for e in a.exposition], [(1, "subject", "real", 0), (0, "answer", "tonal", 7), (2, "subject", "real", -12)])
        self.assertEqual(a.exposition_end, 24 * Q)
        self.assertTrue(a.countersubject["recurs"])

    def test_countersubject_that_does_not_return(self):
        a = analyze(piece(self.three_voices(cs_returns=False)), C)
        self.assertFalse(a.countersubject["recurs"])

    def test_codetta_is_not_part_of_the_subject(self):
        alto = line(SUBJECT + [62, 64], 0) + line(CS, 10 * Q)
        sop = line(TONAL, 10 * Q)
        a = analyze(piece([sop, alto]), C)
        self.assertEqual(len(a.subject), 8)
        self.assertTrue(a.complete)

    def test_inverted_and_augmented_entries_in_the_exposition(self):
        alto = line(SUBJECT, 0)
        inv = [67 - (p - 60) for p in SUBJECT]  # mirrored around G
        sop = line(inv, 8 * Q)
        bass = line([p - 12 for p in SUBJECT], 16 * Q, 2 * Q)  # augmentation
        a = analyze(piece([sop, alto, bass]), C)
        self.assertTrue(a.complete, a.warnings)
        self.assertEqual([e.kind for e in a.exposition], ["real", "inverted", "augmented"])

    def test_partial_entry_with_an_altered_end(self):
        alto = line(SUBJECT, 0)
        sop = line(TONAL, 8 * Q)  # the answer fixes the subject's length (8 notes)
        bass = line([p - 12 for p in SUBJECT[:4]] + [40, 43, 47, 50], 16 * Q)  # first four notes, then something else
        a = analyze(piece([sop, alto, bass]), C)
        self.assertTrue(a.complete, a.warnings)
        self.assertEqual(len(a.subject), 8)
        self.assertEqual(a.exposition[2].kind, "partial")

    def test_missing_entry_is_reported(self):
        alto = line(SUBJECT, 0)
        sop = line([72, 71, 69, 67, 65, 64, 62, 60], 8 * Q)  # enters with something else
        a = analyze(piece([sop, alto]), C)
        self.assertFalse(a.complete)
        self.assertTrue(a.warnings)


if __name__ == "__main__":
    unittest.main()
