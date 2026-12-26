"""Synthetic tests of the optional stationary display; no EKF feedback."""
import shutil
import subprocess
import unittest

from fusion import paths
from fusion.config import FusionConfig
from fusion.uwb_ins.gui_core import UwbInsCore
from fusion.uwb_ins.rest_display import RestDisplay


def fix(x=1., **kwargs):
    return dict(dict(status="FIX", flags=[], x_m=x, y_m=2., hdop=1.5,
                     residual_rms_m=.05, anchors_used=[1, 2, 3, 4], in_bounds=True), **kwargs)


class HoldTests(unittest.TestCase):
    def setUp(self):
        self.h = RestDisplay(1.)
        for i in range(10):
            self.h.add(i / 5, fix(1 + .02 * (i % 3 - 1)))

    def test_hold_outlier_and_timeout(self):
        h = self.h
        self.assertIsNone(h.lock)
        h.add(2, fix(9., status='DEGRADED'))
        self.assertAlmostEqual(h.lock[0], 1., places=3)
        lock = h.lock
        for i in range(11, 30):
            h.add(i / 5, fix(1.08))
            self.assertEqual(h.lock, lock)
        self.assertIsNone(h.snapshot(7)['xy'])
        h.add(7, fix())
        self.assertIsNone(h.lock)
        h.add(7.2, fix(status='NO_FIX'))
        self.assertFalse(h.points)

    def test_recenter_only_when_better_and_persistent(self):
        h = self.h
        h.add(2, fix())
        for i in range(11, 31):
            h.add(i / 5, fix(1.4, hdop=2.))
        self.assertAlmostEqual(h.lock[0], 1., places=3)
        for i in range(31, 56):
            h.add(i / 5, fix(1.4, hdop=1.))
        self.assertAlmostEqual(h.lock[0], 1.4)

    def test_motion_timeout_and_switch(self):
        c = UwbInsCore.__new__(UwbInsCore)
        c.config, c.mode, c.t0_ns = FusionConfig(), 'live', 0
        c.phase, c.use_uwb, c.rest_display = 'running', True, self.h
        self.h.add(2, fix())
        r = dict(status='VALID', data_t_s=2., tag_x=1.1, tag_y=2., yaw_deg=50.,
                 motion=dict(stationary=True))
        c.latest = dict(imu=r, fused=dict(r))
        m = c.messages(2000000000)[1]
        self.assertTrue(m['details']['rest_display']['xy'])
        self.assertEqual(m['pose']['x'], 1.1)
        self.assertNotIn('rest_display', c.messages(5000000000)[1]['details'])
        c.use_uwb = False
        self.assertNotIn('rest_display', c.messages(2000000000)[1]['details'])
        c.use_uwb = True
        r['motion']['stationary'] = False
        self.assertNotIn('rest_display', c.messages(2000000000)[1]['details'])

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_display_only(self):
        page = (paths.WEB / 'index.html').read_text('utf8')
        js = page[page.index('function displayFusion'):page.index('function onPose')]
        subprocess.run(['node'], input=js + """
const assert = require('node:assert/strict');
const m = {source:'fused', pose:{x:1.1,y:2,heading:.25},details:{rest_display:{xy:[1,2]}}};
assert.deepEqual(displayFusion(m,true).pose,{x:1,y:2,heading:.25});
assert.equal(displayFusion(m,false).pose.x,1.1);
for (const k of ['imu','uwb']) assert.equal(displayFusion({...m,source:k},true).pose.x,1.1);
assert.equal(displayFusion({...m,status:'NO_FIX'},true).held,undefined);
""", text=True, check=True)
