from collections import deque

class BoundedMeasurements:
    def __init__(self,capacity=64):
        if capacity<1: raise ValueError('positive capacity required')
        self.queue=deque(maxlen=capacity); self.dropped=0
    def put(self,value):
        if len(self.queue)==self.queue.maxlen: self.dropped+=1
        self.queue.append(value)
    def get(self): return self.queue.popleft()

def from_packet(packet,received_monotonic):
    return [dict(anchor_id=r['anchor_id'],range_m=r['distance_mm']/1000 if r['status']=='OK' else None,
                 monotonic_s=received_monotonic-(((packet['timestamp_ms']-r['timestamp_ms']) & 0xffffffff)/1000) if r['timestamp_ms'] is not None else received_monotonic,
                 status=r['status']) for r in packet['ranges']]
