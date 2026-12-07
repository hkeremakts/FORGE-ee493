"""Recorded packet formats: the real T2 captures and malformed/stale packet handling."""
import json
from pathlib import Path
import tempfile
import unittest

from communication.capture import CaptureStats, read_packets
from communication.protocol import parse

DATA = Path(__file__).resolve().parent / 'uwb_single_distance'


def packet_line(sequence=1, timestamp=1000, ranges=None, tag=2, set_id=1):
    ranges = ranges if ranges is not None else [
        {'anchor_id': 1, 'distance_mm': 2000, 'status': 'OK', 'timestamp_ms': timestamp - 10},
        {'anchor_id': 2, 'distance_mm': None, 'status': 'TIMEOUT', 'timestamp_ms': None},
        {'anchor_id': 3, 'distance_mm': None, 'status': 'TIMEOUT', 'timestamp_ms': None},
        {'anchor_id': 4, 'distance_mm': None, 'status': 'TIMEOUT', 'timestamp_ms': None}]
    return json.dumps({'tag_id': tag, 'set_id': set_id, 'sequence': sequence, 'timestamp_ms': timestamp,
                       'ranges': ranges}).encode() + b'\n'


class RecordedCaptureTests(unittest.TestCase):
    def setUp(self):
        required = {
            'test_one_metre_capture_counts': ['T2_A1_01m_partial_20261203_210638.log'],
            'test_half_metre_jsonl_counts': ['2026-12-03_T2_A1_50cm.jsonl'],
            'test_report_json_matches_raw_log': ['T2_A1_03m_LOS_repeat_20261203_222145.log',
                                                'T2_A1_03m_LOS_repeat_20261203_222145.json'],
            'test_all_recorded_logs_parse': [p.name for p in DATA.glob('*.log')],
        }[self._testMethodName]
        if not required or not all((DATA / name).is_file() for name in required):
            self.skipTest('Physical captures are local-only datasets; see README.md')

    def test_one_metre_capture_counts(self):
        stats = CaptureStats()
        packets = list(read_packets(DATA / 'T2_A1_01m_partial_20261203_210638.log', stats))
        self.assertEqual(stats.invalid_lines, 2)  # truncated first fragment and last line
        self.assertEqual(len(packets), 299)
        self.assertEqual({p['tag_id'] for p in packets}, {2})
        self.assertEqual({p['set_id'] for p in packets}, {1})
        self.assertEqual([r['anchor_id'] for r in packets[0]['ranges']], [1, 2, 3, 4])
        a1 = [r['status'] for p in packets for r in p['ranges'] if r['anchor_id'] == 1]
        self.assertEqual(a1.count('OK'), 298)
        self.assertEqual(a1.count('TIMEOUT'), 1)
        others = {r['status'] for p in packets for r in p['ranges'] if r['anchor_id'] != 1}
        self.assertEqual(others, {'TIMEOUT'})

    def test_half_metre_jsonl_counts(self):
        packets = list(read_packets(DATA / '2026-12-03_T2_A1_50cm.jsonl'))
        a1 = [r['status'] for p in packets for r in p['ranges'] if r['anchor_id'] == 1]
        self.assertEqual(len(packets), 150)
        self.assertEqual((a1.count('OK'), a1.count('TIMEOUT'), a1.count('SYNC_LOST')), (146, 3, 1))

    def test_report_json_matches_raw_log(self):
        from_log = list(read_packets(DATA / 'T2_A1_03m_LOS_repeat_20261203_222145.log'))
        from_json = list(read_packets(DATA / 'T2_A1_03m_LOS_repeat_20261203_222145.json'))
        self.assertEqual(from_log, from_json)

    def test_all_recorded_logs_parse(self):
        for path in sorted(DATA.glob('*.log')):
            if path.stat().st_size == 0:
                continue  # an attempt that captured nothing, such as the first A_010, is kept as evidence
            stats = CaptureStats()
            packets = list(read_packets(path, stats))
            self.assertGreaterEqual(len(packets), 299, path.name)
            self.assertLessEqual(stats.invalid_lines, 2, path.name)


class MalformedPacketTests(unittest.TestCase):
    def check_rejected(self, line):
        with self.assertRaises((ValueError, TypeError, KeyError)):
            parse(line)

    def test_valid_packet(self):
        self.assertEqual(parse(packet_line())['sequence'], 1)

    def test_rejections(self):
        self.check_rejected(b'{"tag_id":2,"set_id":1,"seq')  # truncated
        self.check_rejected(b'[1, 2]')
        bad_anchor = json.loads(packet_line())
        bad_anchor['ranges'][1]['anchor_id'] = 7
        self.check_rejected(json.dumps(bad_anchor))
        ok_without_distance = json.loads(packet_line())
        ok_without_distance['ranges'][0]['distance_mm'] = None
        self.check_rejected(json.dumps(ok_without_distance))
        timeout_with_distance = json.loads(packet_line())
        timeout_with_distance['ranges'][1]['distance_mm'] = 1500
        self.check_rejected(json.dumps(timeout_with_distance))
        unknown_status = json.loads(packet_line())
        unknown_status['ranges'][0]['status'] = 'GOOD'
        self.check_rejected(json.dumps(unknown_status))

    def test_stale_result_rejected(self):
        stale = json.loads(packet_line(timestamp=5000))
        stale['ranges'][0]['timestamp_ms'] = 4900  # 100 ms older than the report
        self.check_rejected(json.dumps(stale))
        fresh = json.loads(packet_line(timestamp=5000))
        fresh['ranges'][0]['timestamp_ms'] = 4901
        parse(json.dumps(fresh))

    def test_capture_counts_invalid_and_firmware_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'mixed.log'
            path.write_bytes(packet_line(1) + b'{"error":"radio"}\n' + b'garbage\n' + packet_line(2))
            stats = CaptureStats()
            packets = list(read_packets(path, stats))
        self.assertEqual([p['sequence'] for p in packets], [1, 2])
        self.assertEqual((stats.invalid_lines, stats.firmware_events), (1, 1))


if __name__ == '__main__':
    unittest.main()
