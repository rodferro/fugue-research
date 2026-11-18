import unittest

from fugue_research.keys import key_from_title, local_key_plan


def scale(tonic_pc: int, start: int, octave: int = 60, major: bool = True) -> list[dict]:
    steps = [0, 2, 4, 5, 7, 9, 11, 12] if major else [0, 2, 3, 5, 7, 8, 11, 12]
    return [{"pitch": octave + tonic_pc + s, "start": start + 12 * i, "dur": 12} for i, s in enumerate(steps)]


class KeysTest(unittest.TestCase):
    def test_titles(self):
        self.assertEqual(key_from_title("Fugue N.3 in C# major, BWV 848"), {"tonic": 1, "mode": "major"})
        self.assertEqual(key_from_title("Fugue N.7 in Eb major, BWV 852"), {"tonic": 3, "mode": "major"})
        self.assertEqual(key_from_title("Fugue N.24 in B minor, BWV 869"), {"tonic": 11, "mode": "minor"})
        self.assertEqual(key_from_title("Kunst der Fuge, BWV 1080 – Contrapunctus I", "bach_js/kunst_der_fuge"), {"tonic": 2, "mode": "minor"})
        self.assertIsNone(key_from_title("Invention N.1"))

    def test_local_plan_follows_a_modulation(self):
        # Two bars (96 ticks each) of C major, then two of A major (3 sharps: unmistakable).
        notes = scale(0, 0) + scale(0, 96) + scale(9, 192) + scale(9, 288)
        plan = local_key_plan([notes, [{"pitch": 48, "start": 0, "dur": 192}, {"pitch": 45, "start": 192, "dur": 192}]], 96, home={"tonic": 0, "mode": "major"})
        self.assertEqual(plan[0], {"start": 0, "key": {"tonic": 0, "mode": "major"}})
        self.assertEqual(plan[-1]["key"], {"tonic": 9, "mode": "major"})
        self.assertGreaterEqual(plan[-1]["start"], 192 - 96)


if __name__ == "__main__":
    unittest.main()
