"""RAPTOR package JSONL protocol; no RF command/firmware assumptions."""
import json
import math

STATUSES = {'OK', 'TIMEOUT', 'INVALID', 'RADIO_ERROR', 'SYNC_LOST'}

def integer(value, low=0, high=0xffffffff):
    return type(value) is int and low <= value <= high

def parse(line):
    obj = json.loads(line)
    if not isinstance(obj, dict):
        raise ValueError('packet must be object')
    if 'error' in obj or obj.get('diag') == 'boot':
        return obj
    if not integer(obj.get('tag_id'), 1, 8) or not integer(obj.get('sequence')) or not integer(obj.get('timestamp_ms')):
        raise ValueError('invalid header')
    set_id = obj.get('set_id')
    ids = list(range(1, 7)) if set_id is None else list(range(4*set_id-3, 4*set_id+1)) if integer(set_id, 1, 2) else []
    ranges = obj.get('ranges')
    if not ids or not isinstance(ranges, list) or len(ranges) != len(ids):
        raise ValueError('invalid set/range count')
    for expected, r in zip(ids, ranges):
        if not isinstance(r, dict) or type(r.get('anchor_id')) is not int or r['anchor_id'] != expected or r.get('status') not in STATUSES:
            raise ValueError('invalid anchor/status')
        if r['status'] == 'OK':
            if not integer(r.get('distance_mm'), 0, 100000) or not integer(r.get('timestamp_ms')):
                raise ValueError('invalid distance/timestamp')
            if (obj['timestamp_ms'] - r['timestamp_ms']) & 0xffffffff >= 100:
                raise ValueError('stale device result')
        elif r.get('distance_mm') is not None or r.get('timestamp_ms') is not None:
            raise ValueError('unavailable result must be null')
    return obj

class SequenceTracker:
    def __init__(self):
        self.previous = None
        self.missing = self.resets = self.duplicates = 0

    def update(self, sequence, timestamp):
        if self.previous is not None:
            old_seq, old_t = self.previous
            delta = (sequence - old_seq) & 0xffffffff
            if delta == 0:
                self.duplicates += 1
                return False
            if delta > 0x7fffffff or ((timestamp-old_t) & 0xffffffff) > 0x7fffffff:
                self.resets += 1
            else:
                self.missing += delta-1
        self.previous = (sequence, timestamp)
        return True
