"""Offline smoke test of the `live` command: fake static MPU + fake UWB tag through the REAL reader threads
(fusion/sensors.py), inbox and recording. Checks the plumbing only; the fake data say nothing about sensors.

    python fusion/uwb_ins/live_smoke.py SECONDS OUT_DIR        (from MehmetAliAkinci/; needs about 45 s)

Then replay OUT_DIR/<time>/ with `python -m fusion.uwb_ins replay`: the records must be identical.
The fake readings are uncorrected values, so the raw profile A is used (profile B would reject them, as it should);
profile A has no startup gyro-bias estimate, so the heading of S3 NHC-only drifts at rest here - an IMU-stage
property, not a fusion result.
"""
import sys, threading, _thread, random, time
_c = [10**12]
def _clock():   # ideal sensor clock: IMU advances 5 ms per call (2 per sample); UWB reads it without advancing
    if threading.current_thread().name == 'uwb-reader':
        return _c[0]
    _c[0] += 5_000_000
    return _c[0]
time.monotonic_ns = _clock
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import fusion.acquisition as A
from fusion.uwb_ins import inertial  # noqa  (paths)
from localization.coordinate_system import load_config
from localization.simulation import make_packet
cfg = load_config(ROOT / 'raptor' / 'UWB' / 'config' / 'arena_demo.yaml')
class FakeMpu:
    def description(self): return {'model': 'FAKE (offline smoke test)'}
    def read(self):
        r = random.gauss
        return (r(0, 0.002), r(0, 0.002), 1.0 + r(0, 0.002), r(0, 0.05), r(0, 0.05), r(0, 0.05))
    def close(self): pass
class FakeTag:
    seconds = 0.0
    raw = None
    def packets(self):
        rng = random.Random(1)
        for i in range(10**6):
            time.sleep(0.2)
            yield make_packet(cfg, 0.5, 0.2, i, 200 * i, rng=rng, noise_m=0.03), None
    def close(self): pass
    def summary(self): return {}
A.mpu_opener = lambda *a, **k: (lambda: FakeMpu())
A.serial_opener = lambda port, stats: (lambda on_reconnect, on_error: FakeTag())
threading.Timer(float(sys.argv[1]), _thread.interrupt_main).start()
from fusion.uwb_ins import __main__ as M
M.main(['live', '--arena', str(ROOT / 'raptor' / 'UWB' / 'config' / 'arena_demo.yaml'), '--start', 'manual', '--x0', '0.5', '--y0', '0.2',
        '--yaw0', '10', '--set', 'inertial.profile=A', '--out-dir', sys.argv[2]])  # fake data is not this MPU: raw profile
