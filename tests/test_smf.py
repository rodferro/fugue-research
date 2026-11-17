import unittest

from fugue_research.smf import MidiError, read_midi
from tests.midiwriter import conductor, meta, notes_track, smf, track, vlq


class SmfTest(unittest.TestCase):
    def test_reads_notes_names_and_meta(self):
        data = smf([conductor(3, 4, 600000), notes_track([(60, 0, 480), (64, 480, 960)], name="Soprano")])
        m = read_midi(data)
        self.assertEqual((m.format, m.ppq, len(m.tracks)), (1, 480, 2))
        self.assertEqual([(s.numerator, s.denominator) for s in m.time_signatures], [(3, 4)])
        self.assertEqual(m.tempos, [(0, 600000)])
        t = m.tracks[1]
        self.assertEqual(t.name, "Soprano")
        self.assertEqual([(n.pitch, n.start, n.end) for n in t.notes], [(60, 0, 480), (64, 480, 960)])

    def test_running_status_and_velocity_zero_offs(self):
        body = vlq(0) + bytes([0x90, 60, 80]) + vlq(240) + bytes([60, 0]) + vlq(0) + bytes([62, 70]) + vlq(240) + bytes([62, 0])
        body += vlq(0) + meta(0x2F, b"")
        data = smf([b"MTrk" + len(body).to_bytes(4, "big") + body], fmt=0)
        notes = read_midi(data).tracks[0].notes
        self.assertEqual([(n.pitch, n.start, n.end, n.velocity) for n in notes], [(60, 0, 240, 80), (62, 240, 480, 70)])

    def test_repeated_pitch_pairs_first_in_first_out(self):
        ev = [(0, bytes([0x90, 60, 80])), (240, bytes([0x90, 60, 80])), (480, bytes([0x80, 60, 0])), (720, bytes([0x80, 60, 0]))]
        notes = read_midi(smf([track(ev)])).tracks[0].notes
        self.assertEqual([(n.start, n.end) for n in notes], [(0, 480), (240, 720)])

    def test_dangling_and_zero_length_notes(self):
        ev = [(0, bytes([0x90, 60, 80])), (0, bytes([0x90, 64, 80])), (0, bytes([0x80, 64, 0])), (960, meta(0x01, b"x"))]
        t = read_midi(smf([track(ev)])).tracks[0]
        self.assertEqual(t.dangling, 1)
        self.assertEqual(t.zero_length, 1)
        self.assertEqual([(n.pitch, n.start, n.end) for n in t.notes], [(60, 0, 960)])

    def test_sysex_and_program_changes(self):
        ev = [(0, bytes([0xF0]) + vlq(3) + bytes([1, 2, 0xF7])), (0, bytes([0xC2, 19])), (0, bytes([0x92, 50, 80])), (480, bytes([0x82, 50, 0]))]
        t = read_midi(smf([track(ev)])).tracks[0]
        self.assertEqual(t.programs, {2: 19})
        self.assertEqual([(n.pitch, n.channel) for n in t.notes], [(50, 2)])

    def test_rejects_unsupported_files(self):
        with self.assertRaises(MidiError):
            read_midi(b"RIFF....")
        with self.assertRaises(MidiError):
            read_midi(smf([conductor()], fmt=2))
        smpte = bytearray(smf([conductor()]))
        smpte[12:14] = (0xE728).to_bytes(2, "big")
        with self.assertRaises(MidiError):
            read_midi(bytes(smpte))


if __name__ == "__main__":
    unittest.main()
