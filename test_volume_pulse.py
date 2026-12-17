import unittest
from datetime import datetime

from volume_pulse import Pulse, TIMES, snapshot


class PulseTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 17, 9, 36)
        self.sh = {'20261217': {t: i + int(i >= 6) * 2 for i, t in enumerate(TIMES)}}
        self.sz = {'20261217': {t: i for i, t in enumerate(TIMES)}}

    def test_alignment_and_threshold(self):
        d = snapshot(self.sh, self.sz, self.now)[0]
        self.assertEqual(d['spikes'], {6: 2})
        self.assertIsNone(d['bars'][7])
        self.assertEqual(d['total'][6], 14)

    def test_missing_market(self):
        del self.sz['20261217']['0933']
        d = snapshot(self.sh, self.sz, self.now)[0]
        self.assertIsNone(d['bars'][4])
        self.assertFalse(d['spikes'])
        with self.assertRaises(ValueError):
            snapshot(self.sh, {}, self.now)

    def test_lunch(self):
        self.sh['20261217']['1301'] += 100
        d = snapshot(self.sh, self.sz, self.now.replace(hour=15))[0]
        self.assertEqual(len(d['bars']), 241)
        self.assertEqual(TIMES[121], '1301')
        self.assertNotIn(121, d['spikes'])

    def test_live_only_and_mute(self):
        d = snapshot(self.sh, self.sz, self.now)[0]
        p = Pulse()
        self.assertIsNone(p.alert(d, self.now.replace(day=18)))
        self.assertIsNone(p.alert(d, self.now.replace(minute=37)))
        self.assertIn('2.00', p.alert(d, self.now))
        self.assertIsNone(p.alert(d, self.now))
        p = Pulse()
        p.toggle()
        self.assertIsNone(p.alert(d, self.now))
        p.toggle()
        self.assertIsNone(p.alert(d, self.now))
