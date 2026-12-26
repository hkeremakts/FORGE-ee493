"""Raised RAPTOR platform: the arena editor and the live range message."""
import unittest

from fusion.tests.helpers import ARENA, load_config, make_packet
from fusion.uwb_adapter import FixKeepingEstimator
from livemap.editor import build, form_values


class MobileTagTest(unittest.TestCase):
    def test_height_changes_slant_but_not_floor_distance(self):
        base = load_config(ARENA)
        for cm, slant in [(35, 1.25), (110, 1.0), (185, 1.25)]:
            with self.subTest(cm=cm):
                form = form_values(base)
                form['tag_z'] = cm
                _, cfg, _ = build(base, form, 'demo')
                self.assertAlmostEqual(cfg.tag_z, cm / 100)
                self.assertEqual(form_values(cfg)['anchors'], form_values(base)['anchors'])
                engine = FixKeepingEstimator(cfg, method='raw')
                a = cfg.anchors[1]
                for drop in ({}, {2: 1, 3: 1, 4: 1}):
                    seq = 2 if drop else 1
                    packet = make_packet(cfg, a.x - 1, a.y, seq, seq * 200, drop=drop)
                    msg = engine.message(engine.process(packet, 'test'), seq * .2)
                    links = msg['details']['anchors']
                    self.assertAlmostEqual(links['1']['raw'], slant)
                    self.assertAlmostEqual(links['1']['floor_radius'], 1.)
                    if drop:
                        self.assertEqual(msg['status'], 'NO_FIX')
                        self.assertIsNone(links['2']['floor_radius'])
                    else:
                        self.assertAlmostEqual(msg['pose']['x'], a.x - 1, delta=.005)
                        self.assertAlmostEqual(msg['pose']['y'], a.y, delta=.005)
