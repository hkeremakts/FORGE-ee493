"""Targeted GUI diagnostics regression; fabricated estimates, no hardware or evaluation."""
import json
import math
from pathlib import Path
import shutil
import subprocess
import unittest
from types import SimpleNamespace

from fusion.config import FusionConfig
from fusion.status import conditions, empty_facts
from fusion.uwb_ins.gui_core import UwbInsCore


class DiagnosticTest(unittest.TestCase):
    def setUp(self):
        self.core = UwbInsCore.__new__(UwbInsCore)
        self.core.config = FusionConfig()
        self.core.mode = 'live'
        self.record = dict(status='INVALID', data_t_s=10.0, tag_x=2.0, tag_y=3.0,
                           yaw_deg=45.0, sigma_h_m=1.2, sigma_yaw_deg=4.0,
                           reasons=['position sigma 1.20 m > 1.0 m'])

    def test_invalid_is_diagnostic_not_navigation(self):
        for source in ('imu', 'fused'):
            p = self.core._pose(source, 10.1, self.record)
            self.assertEqual(p['status'], 'NO_FIX')
            self.assertIsNone(p['pose'])
            self.assertFalse(p['details']['valid'])
            self.assertEqual(p['details']['diagnostic_pose'], dict(x=2., y=3., heading=math.pi/4))
            self.assertEqual(p['details']['sigma']['h_m'], 1.2)
            self.assertIn('position sigma', p['reason'])

    def test_stale_and_nonfinite_never_become_diagnostic(self):
        for changes, now in (({}, 11), ({'reasons': ['imu_stale']}, 10.1),
                             ({'tag_x': float('nan')}, 10.1), ({'tag_y': None}, 10.1),
                             ({'yaw_deg': float('inf')}, 10.1)):
            p = self.core._pose('imu', now, dict(self.record, **changes))
            self.assertIsNone(p['pose'])
            self.assertNotIn('diagnostic_pose', p['details'])
            self.assertEqual(p['t'], 10.)

    def test_valid_and_degraded_stay_navigation(self):
        for state, status in (('VALID', 'FIX'), ('DEGRADED', 'DEGRADED')):
            p = self.core._pose('fused', 10.1, dict(self.record, status=state))
            self.assertEqual(p['status'], status)
            self.assertEqual(p['pose']['x'], 2.)
            self.assertNotIn('diagnostic_pose', p['details'])

    def test_engine_clock_converted_once_not_retimestamped(self):
        self.core.t0_ns = 1_000_000_000
        self.core.latest = {}
        record = dict(self.record, t_s=2., type='estimate')
        self.core.engines = {'imu': SimpleNamespace(t0_ns=9_000_000_000, submit=lambda e: [record])}
        self.core.output = lambda r: None
        self.core._feed({'t_ns': 11_100_000_000}, ('imu',))
        self.assertEqual(self.core.latest['imu']['data_t_s'], 10.)

    def test_status_rows_agree_and_sources_are_independent(self):
        f = empty_facts()
        f['now_s'] = 10.1
        f['experiment']['phase'] = 'running'
        f['estimates'] = {k: self.core._pose(k, 10.1, dict(self.record, status=state))
                          for k, state in (('imu', 'INVALID'), ('fused', 'VALID'))}
        rows = {r['key']: r for r in conditions(f, 'live')}
        self.assertEqual(rows['imu_pose']['level'], 'error')
        self.assertIn('INVALID', rows['imu_pose']['text'])
        self.assertIn('1.20 m', rows['imu_pose']['text'])
        self.assertIn('45.0', rows['imu_pose']['text'])
        self.assertEqual(rows['fusion']['level'], 'ok')
        f['now_s'] = 11.
        rows = {r['key']: r for r in conditions(f, 'live')}
        self.assertIn('eski veri', rows['fusion']['text'])

    @unittest.skipUnless(shutil.which('node'), 'Node needed for page behavior checks')
    def test_page_transitions_and_details(self):
        page = (Path(__file__).parents[1] / 'web/index.html').read_text(encoding='utf-8')
        script = page.split('<script>')[1].split('</script>')[0]
        syntax = subprocess.run(['node', '--check'], input=script, text=True, encoding='utf-8', capture_output=True)
        self.assertEqual(syntax.returncode, 0, syntax.stderr)
        def section(start, end):
            return script[script.index(start):script.index(end)]
        js = """
const assert = require('node:assert/strict');
let poses={}, valid={}, trails={}, broken={}, arrivals={}, pageUp=true, now=10.1, status=null;
const MAX_TRAIL=100, render=()=>{}, piUp=()=>true, age=p=>now-p.t, staleS=()=>0.5, gapS=()=>0.5;
const fmt=(v,n=2)=>Number.isFinite(v)?v.toFixed(n):'—', wrapDeg=v=>v;
"""
        js += section('function onPose(', 'function onStatus(')
        js += section('function diagnostic(', 'function readoutState(')
        js += section('function techRows(', 'const REST =')
        js += section('function startRow(', 'function detailRows(')
        p = self.core._pose('imu', 10.1, self.record)
        js += 'const bad=' + json.dumps(p) + ';\n'
        js += """
const legacy = JSON.parse(JSON.stringify(bad));
delete legacy.details.diagnostic_pose; delete legacy.details.diagnostics_contract;
onPose(legacy);
assert.equal(diagnostic('imu'), null);
assert.ok(techRows('imu').some(r=>r[1].includes('backend omits')));
onPose({...bad,details:{...bad.details,motion:{stationary:false,detector_reason:'accel_norm_dev',velocity_mps:[1,2,3],speed_mps:3.742,zupt:{enabled:true,accepted:false,reason:'skip:speed_guard'},zaru:{enabled:true,accepted:true,reason:'accepted'}}}});
assert.ok(techRows('imu').some(r=>r[1].includes('skip:speed_guard')));
assert.ok(techRows('imu').some(r=>r[1].includes('accel_norm_dev')));
onPose(bad);
assert.equal(rowState('imu')[0], 'bad');
assert.equal(displayPose('imu').pose.x, 2);
assert.equal(valid.imu, undefined);
assert.equal(trails.imu, undefined);
assert.ok(techRows('imu').some(r=>r[1].includes('1.20 m')));
assert.ok(techRows('imu').some(r=>r[1].includes('45.0')));
assert.ok(techRows('imu').some(r=>r[1].includes('position sigma')));
onPose({...bad,t:10.2,details:{...bad.details,diagnostic_pose:{x:4,y:5,heading:1}}});
assert.equal(displayPose('imu').pose.x, 4);
now=11; assert.equal(rowState('imu')[0], 'old');
pageUp=false; assert.equal(rowState('imu')[0], 'cut'); pageUp=true;
now=11.1;
const good={...bad,t:11.1,status:'FIX',pose:{x:6,y:7,heading:0},details:{valid:true}};
onPose(good); assert.equal(rowState('imu')[0], 'ok'); assert.equal(valid.imu,good);
onPose({...bad,t:11.2}); assert.equal(valid.imu,good); assert.equal(trails.imu.length,1);
onPose({...good,t:11.3}); assert.equal(trails.imu[1].brk,true);
onPose({...bad,t:11.4,details:{...bad.details,diagnostic_pose:{x:NaN,y:1,heading:0}}});
assert.equal(diagnostic('imu'),null);
status={experiment:{start:{source:'manual',imu_estimator:['S3','nhc']}}};
assert.equal(startRow(),null);
"""
        result = subprocess.run(['node'], input=js, text=True, encoding='utf-8', capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
