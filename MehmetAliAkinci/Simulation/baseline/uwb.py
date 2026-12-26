"""Supervisor-only geometry model. Output packets contain ranges, never tag position."""
import math
import random

class UWBModel:
    def __init__(self, anchors, config, seed=42):
        self.anchors, self.config = anchors, config
        self.rng = random.Random(seed)
        self.pending = []

    def sample(self, now, position):
        c = dict(self.config)
        c['bias'] = dict(c.get('bias', {}))
        c['failed'] = list(c.get('failed', []))
        for fault in c.get('faults', []):
            if fault['start'] <= now < fault['end']:
                anchor = fault.get('anchor')
                if fault.get('failed'): c['failed'].append(anchor)
                if 'bias' in fault: c['bias'][anchor] = fault['bias']
                for key in ('packet_loss', 'dropout', 'latency', 'nlos_bias'):
                    if key in fault: c[key] = fault[key]
        if self.rng.random() < c.get('packet_loss', 0): return
        measurements = []
        for anchor, xyz in self.anchors.items():
            if anchor in c['failed'] or self.rng.random() < c.get('dropout', 0): continue
            distance = math.dist(position, xyz)
            value = max(0, distance + c['bias'].get(anchor, 0) + c.get('nlos_bias', 0) + self.rng.gauss(0, c.get('sigma', 0)))
            measurements.append({'anchor_id': anchor, 'range_m': value, 'sigma_m': c.get('sigma', 0)})
        self.pending.append((now + c.get('latency', 0), {'stamp': now, 'ranges': measurements}))

    def receive(self, now):
        ready = [dict(packet, received_stamp=now) for due, packet in self.pending if due <= now + 1e-9]
        self.pending = [(due, packet) for due, packet in self.pending if due > now + 1e-9]
        return ready
