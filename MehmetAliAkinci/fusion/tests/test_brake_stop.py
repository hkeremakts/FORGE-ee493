"""Causal post-braking evidence and the operator's research data boundary."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fusion.uwb_ins import inertial  # activate IMU package imports
from fusion.imu_research import sessions
from algorithms.hybrid_ins.navigator import BrakeStop


class BrakeTests(unittest.TestCase):
    def test_reverse_growth_needs_recent_peak_rejection_and_full_quiet_second(self):
        for sign in (-1, 1):
            for speed, growth, rejects, gap, expected in [
                (.21, .035, 1, 0, True), (.21, .035, 1, 1, True),
                (.21, .035, 1, 2, False), (.21, .035, 0, 0, False),
                (.21, 0, 1, 0, False), (-.21, -.035, 1, 0, False)]:
                with self.subTest(sign=sign, speed=speed, growth=growth, rejects=rejects, gap=gap):
                    gate = BrakeStop()
                    gate.update(0, (-sign*.4, 0), False, False, 7, 0)
                    gate.update(10**9, (sign*speed, 0), True, False, 7, 0)
                    if gap:
                        gate.update(1500000000, (0, 0), False, False, 8, gap)
                        gate.update(2*10**9, (sign*speed, 0), True, False, 8, 0)
                    end = (3 if gap else 2)*10**9
                    for t in (end-1, end):
                        gate.update(t, (sign*(speed+growth), 0), True, False, 7+rejects, 0)
                        self.assertEqual(gate.active, expected and t == end)
                    gate.update(end+1, (0, 0), False, False, 8, 0)
                    self.assertFalse(gate.active)

    def test_old_or_settled_leg_cannot_release(self):
        for settled, delay in [(False, 7), (True, 2)]:
            gate = BrakeStop()
            gate.update(0, (.45, 0), False, False, 1, 0)
            gate.update(10**9, (0, 0), settled, settled, 1, 0)
            gate.update(delay*10**9, (-.21, 0), True, False, 2, 0)
            gate.update((delay+1)*10**9, (-.26, 0), True, False, 2, 0)
            self.assertFalse(gate.active)

    def test_cutoff_relative_to_session_start(self):
        name = 'denemesel2_r1_20261215_131537'
        with tempfile.TemporaryDirectory() as tmp, patch.object(sessions, 'ROOT', Path(tmp)):
            folder = Path(tmp) / name
            folder.mkdir()
            (folder / 'session.json').write_text('{}')
            rows = [json.dumps(dict(t_ns=123+t)) for t in (0, 94*10**9, 94*10**9+1)]
            (folder / 'inputs.jsonl').write_text('\n'.join(rows))
            _, events = sessions.load(name)
            self.assertEqual(len(events), 2)
