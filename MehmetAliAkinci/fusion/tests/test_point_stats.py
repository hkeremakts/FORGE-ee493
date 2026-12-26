"""Run the page's static-point statistics with deterministic pose messages."""
import shutil
import subprocess
import unittest

from fusion import paths


@unittest.skipUnless(shutil.which('node'), 'requires Node.js')
class PointStatistics(unittest.TestCase):
    def test_sources_reference_pause_and_wrap(self):
        page = (paths.WEB / 'index.html').read_text(encoding='utf-8')
        script = page.split('<script>')[1].split('</script>')[0]
        script = script[script.index('const wrapDeg'):script.index('const ageText')] + script[
            script.index('function newMoment'):script.index('const REF_KEY')]
        js = """
const assert = require('node:assert/strict');
const nodes = {}, $ = id => nodes[id] ||= {value:'',classList:{add(){},remove(){}}};
const READOUTS=['uwb','imu','fused'].map(key=>({key}));
const put=(e,v)=>e.textContent=v, piUp=()=>true, age=m=>m.age||0, staleS=()=>1;
const pageUp=true, poses={}, fusionInfo=()=>({no_uwb:onlyIMU});
let onlyIMU=false;
""" + script + """
const msg=(t,x,y,h)=>({source:'imu',t,pose:{x,y,heading:h*Math.PI/180}});
$('stat_x').value='1,0';
startStats(); assert.equal(statRun,null);
$('stat_y').value='2'; $('stat_yaw').value='180';
startStats();
const values=(key,rmse)=>statValues(statRun.rows[key],statRun.ref,rmse);
const close=(v,w)=>assert.ok(Math.abs(v-w)<1e-8, v+' vs '+w);
const first=msg(1,1.03,2.04,179);
collectStats(first); collectStats(first);
assert.equal(values('imu',false)[1],null);
for (const extra of [{status:'NO_FIX'},{details:{valid:false}},{details:{stale:true}},
                     {age:3},{pose:null},{pose:{x:NaN,y:1}}])
  collectStats({...first,t:2,...extra});
collectStats(msg(3,.97,1.96,-179));
const errors=values('imu',true);
[2,3,4,5,1].forEach((v,i)=>close(errors[i],v));
close(values('imu',false)[3],5*Math.SQRT2);
close(values('imu',false)[4],Math.SQRT2);
collectStats({...first,source:'uwb'});
assert.equal(values('uwb',true)[4],null);
assert.equal(values('fused',true)[0],0);
pauseStats(); collectStats(msg(4,5,8,0)); assert.equal(values('imu',true)[0],2);
resetStats(true); startStats(); onlyIMU=true;
collectStats({...first,source:'fused'}); assert.equal(values('fused',false)[0],0);
collectStats(first); collectStats(msg(3,1.03,2.04,179));
assert.deepEqual(values('imu',true),[2,null,null,null,null]);
assert.deepEqual(values('imu',false),[2,0,0,0,0]);
"""
        result = subprocess.run(['node'], input=js, text=True, encoding='utf-8', capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
