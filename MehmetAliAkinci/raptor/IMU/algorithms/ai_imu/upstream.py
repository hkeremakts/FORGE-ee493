"""Access to the UNMODIFIED upstream AI-IMU source (third_party/ai-imu-dr, MIT license, Copyright (c) 2019 Martin
Brossard; https://github.com/mbrossar/ai-imu-dr; M. Brossard, A. Barrau, S. Bonnabel, "AI-IMU Dead-Reckoning",
IEEE T-IV 2020).

Reused as is (never copied into RAPTOR code):
  * utils_numpy_filter.NUMPYIEKF: the invariant EKF (state Rot, v, p, b_omega, b_acc, Rot_c_i, t_c_i; 21-state error
    covariance), its per-step propagate / propagate_cov / update / state_and_cov_update and the Lie-group helpers
    so3exp, sen3exp, normalize_rot, skew, from_rpy.
  * utils_torch_filter.TORCHIEKF, MesNet, InitProcessCovNet: the differentiable filter and the covariance networks.
  * train_torch_filter: precompute_lost, criterion, max_loss, max_grad_norm and the optimizer settings.

The upstream modules import matplotlib, termcolor, scipy and (through utils.py) torch at module level although the
numpy filter only needs numpy. A dependency that is NOT installed is replaced, only during the import, by a
placeholder module that raises ImportError when the upstream code actually touches it (termcolor.cprint prints
plainly). This keeps the numpy runtime importable on a Raspberry Pi without torch / matplotlib / scipy. Installed
packages are always used as they are.
"""
import importlib
import importlib.util
import subprocess
import sys
import types
from pathlib import Path

IMU_ROOT = Path(__file__).resolve().parents[2]
UPSTREAM_DIR = IMU_ROOT / "third_party" / "ai-imu-dr"
UPSTREAM_SRC = UPSTREAM_DIR / "src"
UPSTREAM_URL = "https://github.com/mbrossar/ai-imu-dr"
PINNED_COMMIT = "32967812139af82cf12654c93438bf9065b7a241"   # 2025-01-08 "Update README.md" (master)
LICENSE = "MIT (third_party/ai-imu-dr/LICENSE, Copyright (c) 2019 Martin Brossard)"
_OPTIONAL = ("matplotlib", "matplotlib.pyplot", "termcolor", "scipy", "scipy.linalg", "torch")


class UpstreamMissing(ImportError):
    pass


def _placeholder(name):
    mod = types.ModuleType(name)
    mod.__raptor_placeholder__ = True
    if name == "termcolor":
        mod.cprint = lambda text, *a, **k: print(text)
    else:
        def missing(attr, _n=name):
            if attr.startswith("__"):
                raise AttributeError(attr)
            raise ImportError(f"{_n} is not installed; the upstream AI-IMU code tried to use {_n}.{attr}")
        mod.__getattr__ = missing
    return mod


def _check_tree():
    if not (UPSTREAM_SRC / "utils_numpy_filter.py").is_file():
        raise UpstreamMissing(f"{UPSTREAM_SRC} missing: clone {UPSTREAM_URL} into {UPSTREAM_DIR} "
                              f"(git clone {UPSTREAM_URL} third_party/ai-imu-dr; git checkout {PINNED_COMMIT})")


def _import(name):
    """Import an upstream module from UPSTREAM_SRC with placeholders for absent optional dependencies."""
    if name in sys.modules:
        return sys.modules[name]
    _check_tree()
    added = []
    for dep in _OPTIONAL:
        if dep in sys.modules:
            continue
        try:
            found = importlib.util.find_spec(dep.split(".")[0]) is not None
        except (ImportError, ValueError):
            found = False
        if not found:
            sys.modules[dep] = _placeholder(dep)
            added.append(dep)
    if "scipy.linalg" in added and "scipy" in added:
        sys.modules["scipy"].linalg = sys.modules["scipy.linalg"]
    if "matplotlib.pyplot" in added and "matplotlib" in added:
        sys.modules["matplotlib"].pyplot = sys.modules["matplotlib.pyplot"]
    src = str(UPSTREAM_SRC)
    inserted = src not in sys.path
    if inserted:
        sys.path.insert(0, src)
    try:
        if "matplotlib" in sys.modules and not getattr(sys.modules["matplotlib"], "__raptor_placeholder__", False):
            import matplotlib
            matplotlib.use("Agg", force=False)       # never open a window from an upstream import
        return importlib.import_module(name)
    finally:
        if inserted:
            sys.path.remove(src)
        for dep in added:                            # the upstream modules keep their own reference
            sys.modules.pop(dep, None)


def numpy_iekf():
    """The upstream NUMPYIEKF class (numpy only at run time)."""
    return _import("utils_numpy_filter").NUMPYIEKF


def _torch_compat(torch):
    """The upstream torch filter (written for torch 0.4/1.0) calls torch.gesv(B, A), removed in torch 1.2. Add the
    legacy alias only when it is absent: gesv(B, A) = (solution X of A X = B, unused LU). Nothing else is patched."""
    if not hasattr(torch, "gesv"):
        def gesv(B, A):
            return torch.linalg.solve(A, B), None
        torch.gesv = gesv


def torch_modules():
    """(TORCHIEKF, MesNet, InitProcessCovNet, train_torch_filter module). Needs torch."""
    try:
        import torch  # noqa: F401
    except ImportError as exc:
        raise ImportError("training and the torch reference path need torch (pip install torch)") from exc
    _torch_compat(torch)
    tf = _import("utils_torch_filter")
    tr = _import("train_torch_filter")
    return tf.TORCHIEKF, tf.MesNet, tf.InitProcessCovNet, tr


def provenance():
    """Upstream identity: URL, pinned commit, checked-out commit and whether the working tree is unmodified."""
    info = {"url": UPSTREAM_URL, "path": "third_party/ai-imu-dr", "pinned_commit": PINNED_COMMIT,
            "license": LICENSE, "checked_out_commit": None, "tree_modified": None}
    try:
        head = subprocess.run(["git", "-C", str(UPSTREAM_DIR), "rev-parse", "HEAD"], capture_output=True,
                              text=True, timeout=10)
        dirty = subprocess.run(["git", "-C", str(UPSTREAM_DIR), "status", "--porcelain", "--", "src", "LICENSE"],
                               capture_output=True, text=True, timeout=10)
        if head.returncode == 0:
            info["checked_out_commit"] = head.stdout.strip()
            info["tree_modified"] = bool(dirty.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return info
