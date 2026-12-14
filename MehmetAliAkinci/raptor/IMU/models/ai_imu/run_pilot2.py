"""Reproducible command of the S5 pilot-2 training (run from raptor/IMU):  python models/ai_imu/run_pilot2.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

if __name__ == "__main__":
    from algorithms.ai_imu import train as T
    from analysis.ai_imu_evaluation import dataset as ds
    T.train(ds.DATA_ROOT / "family_v1", Path(__file__).resolve().parent / "aiimu_family_v1_pilot2", max_epochs=24,
            patience=5, workers=8, lr_scale=10.0, seed=20261214, time_limit_s=7200.0,
            resume="--resume" in sys.argv, progress=lambda s: print(s, flush=True))
