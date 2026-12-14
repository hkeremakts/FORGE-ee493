"""Selectable inertial estimators (IMU stages S0-S6) behind one small interface.

ESKF family (S1, S2, S3 variants, S6): one HybridNavigationPipeline (raptor/IMU/algorithms/hybrid_ins) with the S3
core re-moded. Its 15-state error covariance is the single filter that UWB updates enter (apply_measurement), so
the fused estimate is ONE consistent ESKF, never a second filter fed with IMU-only output. With S3 gating the S6
pipeline reproduces the S1/S2/S3 numerics (hybrid_ins README). Default: S3 NHC-only (configs/ins/hybrid_ins_s3_nhc.yaml),
the recommended IMU core of the S6 report.

S4 RINS-W and S5 AI-IMU use their own invariant filters; they have no error-state measurement interface, so they
are offered for IMU-only operation only (fused operation with them is refused, not approximated).
"""
from dataclasses import replace

from .. import paths  # noqa: F401  (puts the UWB / IMU-odometry code on sys.path)

IMU_ROOT = paths.ROOT / 'raptor' / 'IMU'
if str(IMU_ROOT) not in __import__('sys').path:
    __import__('sys').path.insert(0, str(IMU_ROOT))

S3_GATING = dict(nhc_schedule='defer_to_detector', zaru_gate='detector')
ESKF = {   # name: (config file, constraint switches or None = as in the file, S3 gating)
    'S1_strapdown': ('hybrid_ins_s3_nhc.yaml', dict(nhc=False, zupt=False, zaru=False), True),
    'S2_zupt_zaru': ('hybrid_ins_s3_nhc.yaml', dict(nhc=False, zupt=True, zaru=True), True),
    'S3_nhc': ('hybrid_ins_s3_nhc.yaml', None, False),
    'S3_nhc_zupt_zaru': ('hybrid_ins_s3_nhc.yaml', dict(nhc=True, zupt=True, zaru=True), True),
    'S6_deterministic': ('hybrid_ins.yaml', None, False),
}
IMU_ONLY = ('S4_heuristic', 'S4_learned', 'S5_fixed', 'S5_learned')
ALGORITHMS = tuple(ESKF) + IMU_ONLY
INTEGRATED = ('initial', 'propagated', 'propagated_gap')


def load_profile(name):
    from calibration import profiles
    return profiles.load_profile({'A': 'raw_baseline', 'B': 'validated_default'}[name])


def eskf_config(name, lever_arm_m=(0.0, 0.0, 0.0)):
    from algorithms.hybrid_ins import load_config
    from algorithms.hybrid_ins.config import ZuptGuard
    path, switches, s3_gating = ESKF[name]
    cfg = load_config(IMU_ROOT / 'configs' / 'ins' / path)
    if switches is not None:
        changes = dict(switches)
        if s3_gating:
            changes.update(S3_GATING, guard=replace(ZuptGuard(), mode='s3'))
        cfg = cfg.with_changes(**changes)
    return cfg.with_lever(lever_arm_m) if any(lever_arm_m) and cfg.core.nhc_enabled else cfg


def make(name, profile, period_ns, lever_arm_m=(0.0, 0.0, 0.0), mounting=None):
    """(pipeline, supports_updates). pipeline.process(RawImuSample) -> output or None (S0 front end included)."""
    if name in ESKF:
        from algorithms.hybrid_ins import HybridNavigationPipeline
        kw = {} if mounting is None else {'mounting': mounting}
        return HybridNavigationPipeline(profile, config=eskf_config(name, lever_arm_m), period_ns=period_ns, **kw), True
    if name not in IMU_ONLY:
        raise ValueError(f'unknown inertial algorithm {name!r}; choose one of {", ".join(ALGORITHMS)}')
    if mounting is not None:
        raise ValueError(f'{name}: a non-identity mounting is only supported for the ESKF family')
    try:
        if name.startswith('S4'):
            from analysis.comparative_evaluation.study import SharedStartS4
            return SharedStartS4(profile, period_ns, lever_arm_m, name == 'S4_learned'), False
        from types import SimpleNamespace
        from analysis.ai_imu_evaluation import study as s5
        return s5.make_pipeline(name, SimpleNamespace(period_ns=period_ns), lever_arm_m, profile=profile), False
    except (ImportError, OSError, FileNotFoundError) as exc:
        raise ValueError(f'{name} is not available here: {exc} (needs torch and the local model weights)') from exc
