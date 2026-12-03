from collections import OrderedDict
from .linear_least_squares import prepare,evaluate

class PrecomputedSolver:
    def __init__(self,capacity=32):
        self.cache=OrderedDict(); self.capacity=capacity; self.hits=0; self.misses=0
    def clear(self): self.cache.clear()
    def solve(self,anchors,ranges,height,max_condition=1e5):
        key=(tuple(anchors),height,max_condition)
        if key not in self.cache:
            self.cache[key]=prepare(anchors,height,max_condition); self.misses+=1
            if len(self.cache)>self.capacity: self.cache.popitem(last=False)
        else:
            self.hits+=1; self.cache.move_to_end(key)
        return evaluate(self.cache[key],ranges),self.cache[key][2]
