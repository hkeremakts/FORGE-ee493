import math
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from uwb import UWBModel
A={'A1':[0,0,2],'A2':[4,0,2],'A3':[4,4,2],'A4':[0,4,2]}
class UWBTests(unittest.TestCase):
    def model(self,**kw): return UWBModel(A,{'sigma':0,'bias':{},'failed':[],**kw},42)
    def packet(self,m,t=0): m.sample(t,[1,1,0]); return m.receive(t)
    def test_nominal(self):
        p=self.packet(self.model())[0]; self.assertEqual(len(p['ranges']),4)
        self.assertAlmostEqual(p['ranges'][0]['range_m'],math.sqrt(6))
        self.assertEqual(set(p),{'stamp','received_stamp','ranges'})
    def test_noise(self):
        m=self.model(sigma=0.1); values=[self.packet(m,t)[0]['ranges'][0]['range_m']-math.sqrt(6) for t in range(2000)]
        self.assertLess(abs(sum(values)/len(values)),0.01)
        self.assertAlmostEqual((sum(x*x for x in values)/len(values))**0.5,0.1,delta=0.01)
    def test_failed_anchor(self):
        self.assertEqual([r['anchor_id'] for r in self.packet(self.model(failed=['A2']))[0]['ranges']],['A1','A3','A4'])
    def test_biased_anchor(self):
        self.assertAlmostEqual(self.packet(self.model(bias={'A1':1.2}))[0]['ranges'][0]['range_m'],math.sqrt(6)+1.2)
    def test_temporary_packet_loss(self):
        m=self.model(faults=[{'start':1,'end':3,'packet_loss':1}])
        self.assertTrue(self.packet(m,0)); self.assertFalse(self.packet(m,1)); self.assertFalse(self.packet(m,2)); self.assertTrue(self.packet(m,3))
    def test_latency(self):
        m=self.model(latency=0.2); self.assertFalse(self.packet(m)); self.assertFalse(m.receive(0.199)); p=m.receive(0.2)[0]; self.assertEqual(p['stamp'],0); self.assertEqual(p['received_stamp'],0.2)
    def test_dropout(self): self.assertEqual(self.packet(self.model(dropout=1))[0]['ranges'],[])
    def test_timed_anchor_fault(self):
        m=self.model(faults=[{'start':1,'end':2,'anchor':'A3','failed':True}]); self.assertEqual(len(self.packet(m,1)[0]['ranges']),3); self.assertEqual(len(self.packet(m,2)[0]['ranges']),4)
    def test_nlos(self): self.assertAlmostEqual(self.packet(self.model(nlos_bias=0.7))[0]['ranges'][0]['range_m'],math.sqrt(6)+0.7)
    def test_repeatable(self): self.assertEqual(self.packet(self.model(sigma=0.1)),self.packet(self.model(sigma=0.1)))
if __name__=='__main__': unittest.main()
