"""Stage 2: time base, re-ordering, session files, reader threads, live -> replay equality.

All data here is synthetic (fake sensors); it checks the software, not the hardware.
"""
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock
import queue

from fusion import config as fconfig
from fusion import frames
from fusion.reorder import ReorderBuffer
from fusion.runtime import Inbox, Runtime, compare_outputs, replay_inputs, replay_session
from fusion.sensors import ImuReader, UwbReader
from fusion.session import SessionWriter, list_sessions, load_session, read_jsonl, save_reference
from fusion.timebase import control_event, imu_event, problem, tick_event, uwb_event
from livemap.server import Hub

from .helpers import ARENA, FakeImu, fake_serial, imu_events, live_arena, merged, uwb_events

MS = 1_000_000


def ev(kind, t_ms, seq=1, arrival=None):
    event = {'kind': kind, 'seq': seq, 't_ns': t_ms * MS, 't_recv_ns': t_ms * MS}
    if arrival is not None:
        event['arrival'] = arrival
    return event


class TimeBaseTests(unittest.TestCase):
    def test_imu_time_is_read_midpoint_minus_correction(self):
        event = imu_event(7, 1000, 3000, (0, 0, 1), (0, 0, 0), latency_ns=500)
        self.assertEqual(event['t_ns'], 1500)
        self.assertEqual(event['t_recv_ns'], 3000)
        self.assertEqual(event['time_source'], 'pi_monotonic_read_midpoint')

    def test_uwb_keeps_device_clock_raw_and_uses_receive_time(self):
        event = uwb_event(3, 9_000_000, {'timestamp_ms': 4294967290, 'ranges': []}, latency_ns=0)
        self.assertEqual(event['device_time_ms'], 4294967290)
        self.assertEqual(event['t_ns'], 9_000_000)
        self.assertEqual(event['latency_corr_ns'], 0)

    def test_malformed_events_are_named(self):
        self.assertEqual(problem({'kind': 'imu'}), 'time_missing')
        bad = imu_event(1, 0, 10, (0, float('nan'), 1), (0, 0, 0))
        self.assertEqual(problem(bad), 'imu_values_not_finite')
        self.assertEqual(problem({'kind': 'gps', 't_ns': 1}), "unknown_kind 'gps'")
        self.assertIsNone(problem(tick_event(5)))

    def test_latency_above_hold_is_refused(self):
        with self.assertRaises(ValueError):
            fconfig.apply_overrides(fconfig.FusionConfig(), ['timing.uwb_latency_s=0.2'])
        with self.assertRaises(ValueError):
            fconfig.apply_overrides(fconfig.FusionConfig(), ['timing.imu_gap_s=-1'])
        with self.assertRaises(ValueError):
            fconfig.apply_overrides(fconfig.FusionConfig(), ['nope.x=1'])


class ReorderTests(unittest.TestCase):
    def test_releases_in_time_order_after_hold(self):
        buffer = ReorderBuffer(100 * MS)
        released = []
        for e in (ev('imu', 0), ev('uwb', 30), ev('imu', 10), ev('imu', 20)):
            out, late = buffer.push(e)
            self.assertIsNone(late)
            released += out
        self.assertEqual(released, [])            # nothing is older than newest - hold yet
        out, _ = buffer.push(ev('imu', 125))
        self.assertEqual([e['t_ns'] // MS for e in out], [0, 10, 20])
        self.assertEqual([e['t_ns'] // MS for e in buffer.flush()], [30, 125])

    def test_equal_times_imu_before_uwb_and_controls_first(self):
        buffer = ReorderBuffer(50 * MS)
        buffer.push(ev('imu', 0))
        out = []
        for e in (ev('uwb', 10), ev('imu', 10), ev('control', 10)):
            out += buffer.push(e)[0]
        out += buffer.flush()
        self.assertEqual([e['kind'] for e in out], ['imu', 'control', 'imu', 'uwb'])

    def test_late_events_are_not_inserted(self):
        buffer = ReorderBuffer(50 * MS)
        buffer.push(ev('imu', 0))
        buffer.push(ev('imu', 100))               # releases 0
        released, late = buffer.push(ev('uwb', -5))
        self.assertEqual(released, [])
        self.assertEqual(late['t_ns'], -5 * MS)
        self.assertEqual(buffer.late, 1)

    def test_tick_releases_without_new_data(self):
        buffer = ReorderBuffer(100 * MS)
        buffer.push(ev('uwb', 0))
        self.assertEqual(buffer.push(tick_event(50 * MS))[0], [])
        self.assertEqual(len(buffer.push(tick_event(100 * MS))[0]), 1)


class SessionFileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_never_reuses_a_folder_and_marks_clean_end(self):
        a = SessionWriter(self.root, 'static', 1, {'test': {'name': 'static', 'repeat': 1}}, arena_path=ARENA)
        b = SessionWriter(self.root, 'static', 1, {'test': {'name': 'static', 'repeat': 1}}, arena_path=ARENA)
        self.assertNotEqual(a.folder, b.folder)
        a.input({'kind': 'tick', 't_ns': 1})
        a.output({'kind': 'event', 't_ns': 1, 'what': 'x'})
        a.raw(b'{"a":1}\n')
        a.close('test done')
        b.close('aborted', complete=False)
        data = load_session(a.folder)
        self.assertTrue(data.meta['complete'])
        self.assertEqual(data.inputs, [{'kind': 'tick', 't_ns': 1}])
        self.assertEqual((a.folder / 'uwb_serial_raw.log').read_bytes(), b'{"a":1}\n')
        self.assertEqual(data.problems, [])
        self.assertTrue((a.folder / 'arena.yaml').is_file())
        self.assertIn('complete is false', load_session(b.folder).problems[0])
        self.assertEqual(len(list_sessions(self.root)), 2)

    def test_killed_session_is_readable_and_flagged(self):
        writer = SessionWriter(self.root, 'straight', 2, {}, flush_period_s=0.05)
        for i in range(5):
            writer.input({'kind': 'tick', 't_ns': i})
        time.sleep(0.3)                           # flushed, but never closed: like a killed process
        with (writer.folder / 'inputs.jsonl').open('ab') as handle:
            handle.write(b'{"kind":"tick","t_')    # power lost in the middle of a line
            handle.flush()
        data = load_session(writer.folder)
        self.assertEqual(len(data.inputs), 5)
        self.assertTrue(any('cut off' in p for p in data.problems))
        self.assertTrue(any('did not end cleanly' in p for p in data.problems))
        writer.close('cleanup', complete=False)

    def test_damaged_line_in_the_middle_is_reported(self):
        path = self.root / 'x.jsonl'
        path.write_bytes(b'{"a":1}\n{bad\n{"a":2}\n')
        records, problems = read_jsonl(path)
        self.assertEqual(records, [{'a': 1}, {'a': 2}])
        self.assertIn('line 2 is damaged', problems[0])

    def test_reference_never_touches_raw_data(self):
        writer = SessionWriter(self.root, 'lturn', 1, {'reference': {'nominal': {'x_m': 1, 'y_m': 1}}})
        writer.input({'kind': 'tick', 't_ns': 1})
        writer.close('done')
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in writer.folder.glob('*.jsonl')}
        save_reference(writer.folder, {'nominal': {'x_m': 1, 'y_m': 1}, 'end': {'x_m': 1.02, 'measured': ['x_m']}})
        after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in writer.folder.glob('*.jsonl')}
        self.assertEqual(before, after)
        meta = json.loads((writer.folder / 'session.json').read_text(encoding='utf-8'))
        self.assertEqual(meta['reference']['end']['measured'], ['x_m'])
        self.assertEqual(len(meta['reference_history']), 1)

    def test_full_writer_queue_drops_and_counts(self):
        writer = SessionWriter(self.root, 'q', 1, {})
        with mock.patch.object(writer.queue, 'put_nowait', side_effect=queue.Full):   # a stuck SD card
            accepted = sum(writer.input({'kind': 'tick', 't_ns': i}) for i in range(50))
        self.assertEqual(accepted, 0)
        self.assertEqual(writer.dropped['inputs'], 50)
        writer.close('done')
        self.assertEqual(load_session(writer.folder).meta['dropped_lines']['inputs'], 50)


class FramesUnitTests(unittest.TestCase):
    def test_uwb_record_converted_from_cm_once(self):
        from localization.localization_engine import LocalizationEngine
        from localization.simulation import make_packet
        from .helpers import arena_config
        config = arena_config()
        record = LocalizationEngine(config).process_packet(make_packet(config, 1.25, -0.40, 1, 1000))
        self.assertEqual(record['units'], 'cm')
        fix = frames.uwb_fix_m(record)
        self.assertAlmostEqual(fix['x_m'], 1.25, places=3)
        self.assertAlmostEqual(fix['y_m'], -0.40, places=3)
        self.assertAlmostEqual(record['x'], 125.0, places=1)
        self.assertEqual(len(fix['ranges_used_m']), 4)

    def test_body_from_sensor(self):
        identity = frames.body_from_sensor()
        self.assertEqual(identity((1, 2, 3)), (1, 2, 3))
        turned = frames.body_from_sensor(('-y', '+x', '+z'))     # sensor X points left on the robot
        self.assertEqual(turned((1, 2, 3)), (-2, 1, 3))
        flipped = frames.body_from_sensor(('+x', '-y', '-z'))    # upside down
        self.assertEqual(flipped((0, 0, 1)), (0, 0, -1))
        with self.assertRaises(ValueError):
            frames.body_from_sensor(('+x', '+y', '-z'))          # a mirror image
        with self.assertRaises(ValueError):
            frames.body_from_sensor(('+x', '+x', '+z'))

    def test_yaw_sign_wrap_and_offset(self):
        self.assertAlmostEqual(frames.yaw_error_deg(359.0, 1.0), -2.0)
        self.assertAlmostEqual(frames.yaw_error_deg(-179.0, 179.0), 2.0)
        self.assertAlmostEqual(frames.wrap_deg(540.0), 180.0)
        x, y = frames.rotate(frames.math.radians(90), 1.0, 0.0)  # counter-clockwise: +x turns to +y
        self.assertAlmostEqual(x, 0.0)
        self.assertAlmostEqual(y, 1.0)
        tag = frames.tag_position(2.0, 1.0, frames.math.radians(90), (0.2, 0.0))
        self.assertAlmostEqual(tag[0], 2.0)
        self.assertAlmostEqual(tag[1], 1.2)
        back = frames.imu_position(*tag, frames.math.radians(90), (0.2, 0.0))
        self.assertAlmostEqual(back[0], 2.0)
        self.assertAlmostEqual(back[1], 1.0)
        wx, wy, wyaw = frames.odometry_to_world((1.0, 2.0, 90.0), 1.0, 0.0, 10.0)
        self.assertAlmostEqual(wx, 1.0)
        self.assertAlmostEqual(wy, 3.0)
        self.assertEqual(wyaw, 100.0)


def wait_for(condition, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.02)
    return False


class LiveToReplayTests(unittest.TestCase):
    """Real threads with fake sensors -> session -> replay must give the same outputs."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.config = fconfig.FusionConfig()

    def runtime(self):
        return Runtime(self.config, live_arena(self.root), 'live', Hub(), sessions_root=self.root / 'sessions',
                       live_ticks=True)

    def test_threads_record_and_replay_matches(self):
        from fusion.acquisition import LiveAcquisition
        runtime = self.runtime()
        acquisition = LiveAcquisition(runtime, imu_opener=FakeImu, serial=fake_serial(errors_at=(4,)))
        acquisition.start()
        runtime.start()
        runtime.control('session_start', {'name': 'static', 'repeat': 1})
        self.assertTrue(wait_for(lambda: runtime.session is not None))
        runtime.control('marker', {'label': 'K1'})
        self.assertTrue(wait_for(lambda: runtime.core.stats['uwb_packets'] >= 5, 6))
        runtime.control('session_stop', {'reason': 'test'})
        self.assertTrue(wait_for(lambda: runtime.session is None))
        acquisition.stop()
        runtime.stop()
        folder = next((self.root / 'sessions').iterdir())
        data = load_session(folder)
        self.assertTrue(data.meta['complete'])
        self.assertEqual(data.problems, [])
        kinds = {e['kind'] for e in data.inputs}
        self.assertTrue({'imu', 'uwb', 'control', 'uwb_link'} <= kinds)
        self.assertTrue(all(e['session'] == data.meta['session_id'] for e in data.inputs))
        self.assertEqual([e['arrival'] for e in data.inputs], list(range(1, len(data.inputs) + 1)))
        self.assertEqual(data.meta['imu_sensor']['model'], 'FAKE')
        self.assertGreater((folder / 'uwb_serial_raw.log').stat().st_size, 0)
        outputs, _, _ = replay_session(folder)
        self.assertIsNone(compare_outputs(data.outputs, outputs))
        self.assertTrue(any(o.get('what') == 'marker' for o in data.outputs))
        self.assertTrue(any(o.get('what') == 'uwb_link' and o['state'] == 'reset' for o in data.outputs))

    def test_threads_with_estimators_replay_identically(self):
        from fusion.acquisition import LiveAcquisition
        self.config = fconfig.apply_overrides(fconfig.FusionConfig(), ['init.calibration_s=2.0'])
        runtime = self.runtime()
        acquisition = LiveAcquisition(runtime, imu_opener=FakeImu, serial=fake_serial())
        acquisition.start()
        runtime.start()
        runtime.control('session_start', {'name': 'static', 'repeat': 2,
                                          'init': {'mode': 'manual', 'x0_m': 0.5, 'y0_m': 0.2, 'yaw0_deg': 30.0}})
        self.assertTrue(wait_for(lambda: runtime.session is not None))
        self.assertTrue(wait_for(lambda: runtime.core.stats['fused_uwb_accepted'] >= 3, 10))
        runtime.control('uwb_fusion', {'enabled': False})
        runtime.control('session_stop', {'reason': 'test'})
        self.assertTrue(wait_for(lambda: runtime.session is None))
        acquisition.stop()
        runtime.stop()
        folder = next((self.root / 'sessions').iterdir())
        data = load_session(folder)
        self.assertEqual(data.meta['init'], {'mode': 'manual', 'x0_m': 0.5, 'y0_m': 0.2, 'yaw0_deg': 30.0})
        self.assertEqual(data.meta['params']['init']['calibration_s'], 2.0)
        sources = {o['source'] for o in data.outputs if o.get('kind') == 'estimate'}
        self.assertEqual(sources, {'uwb', 'imu', 'fused'})
        outputs, core, _ = replay_session(folder)           # parameters come from session.json
        self.assertIsNone(compare_outputs(data.outputs, outputs))
        self.assertFalse(core.use_uwb)

    def test_imu_reader_reports_failure_and_reopens(self):
        events, opened = [], []

        def opener():
            imu = FakeImu(fail_after=3, fail_count=25) if not opened else FakeImu()
            opened.append(imu)
            return imu
        reader = ImuReader(opener, events.append, period_s=0.001, max_failures=20, reopen_s=0.01)
        reader.start()
        self.assertTrue(wait_for(lambda: reader.stats['reopened'] >= 1 and reader.stats['samples'] > 10))
        reader.stop()
        reader.join(2)
        states = [e['state'] for e in events if e['kind'] == 'imu_link']
        self.assertEqual(states[:3], ['up', 'down', 'up'])
        self.assertTrue(opened[0].closed)
        self.assertGreaterEqual(reader.stats['read_errors'], 20)

    def test_uwb_reader_stops_and_closes_the_source(self):
        events = []
        reader = UwbReader(fake_serial(rate_hz=50), events.append)
        reader.start()
        self.assertTrue(wait_for(lambda: reader.stats['packets'] >= 3))
        reader.stop()
        reader.join(2)
        self.assertFalse(reader.is_alive())
        self.assertTrue(reader.source.closed.is_set())

    def test_inbox_never_blocks_and_counts_drops(self):
        inbox = Inbox(100)
        accepted = sum(inbox.emit({'kind': 'imu'}) for _ in range(150))
        self.assertEqual(accepted, 100)
        self.assertEqual(inbox.dropped['imu'], 50)


class CoreTimingPolicyTests(unittest.TestCase):
    def run_core(self, events):
        outputs, core = replay_inputs(fconfig.FusionConfig(), ARENA, events)
        return outputs, core

    def test_duplicate_same_time_and_old_imu_rejected(self):
        events = imu_events(40)
        duplicate = dict(events[10])
        same_time = dict(events[12], seq=999)
        very_old = dict(events[0], seq=1000)                 # 300 ms older than what was processed
        stream = events[:11] + [duplicate] + events[11:13] + [same_time] + events[13:35] + [very_old] + events[35:]
        outputs, core = self.run_core(stream)
        reasons = [o['reason'] for o in outputs if o.get('kind') == 'decision' and o['result'] == 'rejected']
        self.assertIn('duplicate_sequence', reasons)
        self.assertIn('time_not_increasing', reasons)
        self.assertIn('late', reasons)
        self.assertEqual(core.stats['imu_samples'], 40)
        self.assertEqual(core.stats['late_imu'], 1)

    def test_out_of_order_within_hold_is_sorted_and_late_is_counted(self):
        imu = imu_events(100)
        uwb = uwb_events(3)
        stream = merged(imu, uwb)
        # deliver the second UWB packet 60 ms after it was received (within the 150 ms hold)
        delayed = stream.index(uwb[1])
        item = stream.pop(delayed)
        stream.insert(delayed + 6, item)
        # deliver the third one 400 ms late: beyond the hold, so it is late
        late = stream.pop(stream.index(uwb[2]))
        stream.append(late)
        for i, e in enumerate(stream, 1):
            e['arrival'] = i
        outputs, core = self.run_core(stream + imu_events(30, start_ns=10**12 + 10**9))
        self.assertEqual(core.stats['late_uwb'], 1)
        self.assertEqual(core.stats['uwb_packets'], 3)   # UWB-only still shows the late packet
        uwb_times = [o['t_ns'] for o in outputs if o.get('source') == 'uwb']
        self.assertEqual(uwb_times[:2], sorted(uwb_times[:2]))

    def test_imu_gap_is_counted(self):
        events = imu_events(10) + imu_events(10, start_ns=10**12 + 10**9)
        for i, e in enumerate(events[10:], 11):
            e['seq'] = i
        _, core = self.run_core(events)
        self.assertEqual(core.stats['imu_gaps'], 1)

    def test_replay_twice_is_identical(self):
        stream = merged(imu_events(300), uwb_events(15))
        stream.insert(0, control_event(1, stream[0]['t_ns'], 'marker', {'label': 'A'}))
        first, _ = self.run_core([dict(e) for e in stream])
        second, _ = self.run_core([dict(e) for e in stream])
        self.assertIsNone(compare_outputs(first, second))


if __name__ == '__main__':
    unittest.main()
