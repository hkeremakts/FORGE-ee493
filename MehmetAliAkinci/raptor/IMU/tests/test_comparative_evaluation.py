"""Small regression proofs for the unified evaluation and corrected S4 covariance."""
import unittest
try:
    import numpy as np
    import torch
except ImportError:
    np = None
if np is not None:
    from analysis.comparative_evaluation.study import wrapped_heading, SEED_BASE, COUNT


@unittest.skipIf(np is None, "comparative evaluation requires numpy and torch")
class Metrics(unittest.TestCase):
    def test_wrapped_heading_is_yaw_not_rotation_vector_z(self):
        from analysis.rins_w_evaluation.study import _rz
        from analysis.aided_evaluation.metrics import so3_log
        Rx = np.array([[1.,0,0],[0,0,-1],[0,1,0]])
        truth = _rz(np.deg2rad(-179)) @ Rx
        est = _rz(np.deg2rad(179))
        self.assertAlmostEqual(wrapped_heading(truth[None],est[None])[0],2.)
        self.assertGreater(abs(np.degrees(so3_log(truth@est.T)[2])-2),.1)

    def test_seeds_disjoint_from_both_training_sets(self):
        from analysis.rins_w_evaluation.trajectories import seed_of, DEFAULT_COUNTS
        from analysis.ai_imu_evaluation.dataset import FAMILY_SEED_BASE, DEFAULT_SPLIT
        used={seed_of(part,i) for part,n in DEFAULT_COUNTS.items() for i in range(n)}
        used.update(range(FAMILY_SEED_BASE,FAMILY_SEED_BASE+sum(DEFAULT_SPLIT.values())))
        self.assertFalse(used.intersection(range(SEED_BASE,SEED_BASE+COUNT)))

    def test_s4_covariance_matches_finite_difference_retraction(self):
        import torch
        from algorithms.rins_w.filter import StreamingIEKF
        from algorithms.rins_w import load_config
        k=StreamingIEKF(load_config().iekf)
        k.start(torch.tensor([[0.,0.,0.,0.,0.,9.80665]],dtype=torch.float64))
        v=torch.tensor([.2,-.4,.3],dtype=torch.float64)
        p=torch.tensor([2.,3.,-1.],dtype=torch.float64)
        base=torch.cat((torch.zeros(3,dtype=torch.float64),v,p,torch.zeros(6,dtype=torch.float64)))
        J=np.zeros((15,15)); eps=1e-7
        for j in range(15):
            k.Rot=torch.eye(3,dtype=torch.float64);k.v=v.clone();k.ps[1]=p.clone()
            k.b_omega.zero_();k.b_acc.zero_();k.xi=torch.zeros(15,dtype=torch.float64);k.xi[j]=eps
            k.state_update(1)
            from analysis.aided_evaluation.metrics import so3_log
            got=np.concatenate((so3_log(k.Rot.numpy()),k.v.numpy(),k.ps[1].numpy(),k.b_omega.numpy(),k.b_acc.numpy()))
            J[:,j]=(got-base.numpy())/eps
        rng=np.random.default_rng(42);A=rng.normal(size=(15,15));P=A@A.T
        k.v=v;k.ps[1]=p;k.P=torch.tensor(P,dtype=torch.float64)
        before=k.P.clone()
        np.testing.assert_allclose(k.standard_covariance().numpy(),J@P@J.T,atol=2e-5,rtol=1e-6)
        self.assertTrue(torch.equal(before,k.P))


if __name__=='__main__': unittest.main()
