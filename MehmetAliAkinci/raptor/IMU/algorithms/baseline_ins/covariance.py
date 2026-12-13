"""15-state error covariance propagation of the strapdown INS (requires numpy; optional at run time).

Error state (true minus estimate, except the attitude):

    dx = [dp (3, N), dv (3, N), dtheta (3, N), dbg (3, B), dba (3, B)]
    C_true = (I + [dtheta x]) C_est            dtheta: small attitude error about the NAVIGATION axes
    w_cal = w + dbg + n_g,   f_cal = f + dba + n_a     residual errors of the CALIBRATED stream

The calibrator removes the nominal biases (startup gyro bias, accelerometer bias). The INS carries only the residual
errors dbg, dba (nominal residual corrections = 0 in this baseline), so no bias is subtracted twice.

Linearized continuous dynamics (Earth rate and transport rate neglected, as in the mechanization):

    dp_dot     = dv
    dv_dot     = -[f_N x] dtheta - C dba - C n_a          f_N = C f_B (specific force in N)
    dtheta_dot = -C dbg - C n_g
    dbg_dot    = w_bg,   dba_dot = w_ba                    bias random walks

Noise intensities (two-sided PSD): n_g ~ N_g^2, n_a ~ N_a^2 (white-noise coefficients of the 5 h Allan analysis,
sensor axes, rotated into the body frame by the mounting), w_bg ~ K_g^2, w_ba ~ K_a^2 (the noise model's
PROVISIONAL recommended K values: upper bounds, not identified). The Allan bias instability B is deliberately NOT
used as a driving noise: it describes a flicker floor, not a random walk.

Discretization over dt with F and Q = G Qc G^T held at the interval midpoint. F is nilpotent (longest chain
dbg -> dtheta -> dv -> dp, so F^4 = 0), hence exactly

    Phi = I + F dt + F^2 dt^2 / 2 + F^3 dt^3 / 6
    Qd  = int_0^dt e^(F s) Q e^(F^T s) ds = sum_{i,j=0..3} F^i Q F^jT dt^(i+j+1) / (i! j! (i+j+1))

(Van Loan's integral in closed form). P <- Phi P Phi^T + Qd, then symmetrized. There is NO measurement update in
this baseline: the covariance only describes how the unaided error is expected to grow.
"""
import math

import numpy as np

P_, V_, TH_, BG_, BA_ = slice(0, 3), slice(3, 6), slice(6, 9), slice(9, 12), slice(12, 15)
STATE_NAMES = ("dpx", "dpy", "dpz", "dvx", "dvy", "dvz", "dthx", "dthy", "dthz",
               "dbgx", "dbgy", "dbgz", "dbax", "dbay", "dbaz")
DEG = 180.0 / math.pi
_FACT = (1.0, 1.0, 2.0, 6.0)


def skew(v):
    return np.array([[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]])


class ErrorStateCovariance:
    """Covariance of the 15-state error model. All noise parameters in SI units, sensor axes."""

    def __init__(self, gyro_N, accel_N, gyro_K, accel_K, R_body_sensor=None):
        R = np.eye(3) if R_body_sensor is None else np.asarray(R_body_sensor, dtype=float)
        self.R_bs = R
        self.gyro_N, self.accel_N = tuple(gyro_N), tuple(accel_N)
        self.gyro_K, self.accel_K = tuple(gyro_K), tuple(accel_K)
        # Body-frame noise covariances (sensor diagonal rotated by the mounting)
        self.Sg = R @ np.diag(np.square(gyro_N)) @ R.T
        self.Sa = R @ np.diag(np.square(accel_N)) @ R.T
        self.Sbg = R @ np.diag(np.square(gyro_K)) @ R.T
        self.Sba = R @ np.diag(np.square(accel_K)) @ R.T
        self.P = np.zeros((15, 15))
        self.steps = 0
        self.max_asymmetry = 0.0

    # --- set-up ---------------------------------------------------------------------------------------------------

    @staticmethod
    def initial_covariance(C0, gravity, sigma_v0, sigma_bg0, sigma_ba0, leveling_noise_sigma=0.0):
        """P0 after a stationary leveling with a (residually) biased accelerometer.

        Leveling makes the estimated attitude map the mean measured specific force onto the vertical. A residual
        accelerometer bias dba (body) therefore tilts the estimate by dtheta_h = (1/g) M C0 dba with
        M = [[0,-1,0],[1,0,0],[0,0,0]]: at rest the tilt and the bias cancel in the horizontal acceleration. That
        correlation is part of P0 (otherwise a stationary IMU would be predicted to drift from a bias that leveling
        has already absorbed). Position: 0 (it defines the origin). Yaw: 0 (it defines the heading reference)."""
        C0 = np.asarray(C0, dtype=float)
        P = np.zeros((15, 15))
        P[V_, V_] = np.eye(3) * sigma_v0 ** 2
        Pbg = np.diag(np.square(sigma_bg0))
        Pba = np.diag(np.square(sigma_ba0))
        M = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 0.0]])
        J = (M @ C0) / gravity
        P[BG_, BG_] = Pbg
        P[BA_, BA_] = Pba
        P[TH_, TH_] = J @ Pba @ J.T + np.diag([leveling_noise_sigma ** 2] * 2 + [0.0])
        P[TH_, BA_] = J @ Pba
        P[BA_, TH_] = (J @ Pba).T
        return P

    def initialize(self, P0):
        P0 = np.asarray(P0, dtype=float)
        if P0.shape != (15, 15) or not np.all(np.isfinite(P0)):
            raise ValueError("P0 must be a finite 15x15 matrix")
        self.P = 0.5 * (P0 + P0.T)
        self.steps = 0

    # --- propagation ----------------------------------------------------------------------------------------------

    def matrices(self, C, f_nav, dt):
        """(F, Q) of the interval: continuous error dynamics and G Qc G^T."""
        C = np.asarray(C, dtype=float)
        F = np.zeros((15, 15))
        F[P_, V_] = np.eye(3)
        F[V_, TH_] = -skew(f_nav)
        F[V_, BA_] = -C
        F[TH_, BG_] = -C
        Q = np.zeros((15, 15))
        Q[V_, V_] = C @ self.Sa @ C.T
        Q[TH_, TH_] = C @ self.Sg @ C.T
        Q[BG_, BG_] = self.Sbg
        Q[BA_, BA_] = self.Sba
        return F, Q

    def transition(self, C, f_nav, dt):
        """(Phi, Qd) of one interval (exact for F, Q constant over the interval)."""
        F, Q = self.matrices(C, f_nav, dt)
        A = [np.eye(15), F * dt]
        A.append(A[1] @ A[1])
        A.append(A[2] @ A[1])
        Phi = A[0] + A[1] + A[2] / 2.0 + A[3] / 6.0
        # Qd = sum F^i Q F^jT dt^(i+j+1) / (i! j! (i+j+1)) with A[i] = (F dt)^i
        Qd = np.zeros((15, 15))
        AQ = [a @ Q for a in A]
        for i in range(4):
            for j in range(4):
                Qd += (AQ[i] @ A[j].T) * (dt / (_FACT[i] * _FACT[j] * (i + j + 1)))
        return Phi, Qd

    def propagate(self, C, f_nav, dt):
        Phi, Qd = self.transition(C, f_nav, dt)
        P = Phi @ self.P @ Phi.T + Qd
        asym = float(np.max(np.abs(P - P.T)))
        if asym > self.max_asymmetry:
            self.max_asymmetry = asym
        self.P = 0.5 * (P + P.T)
        self.steps += 1

    # --- results --------------------------------------------------------------------------------------------------

    def sigma_summary(self):
        """1-sigma of the 15 states in output units: m, m/s, deg (nav axes), deg/s (body), m/s^2 (body)."""
        d = np.sqrt(np.clip(np.diag(self.P), 0.0, None))
        d[6:12] *= DEG
        return d.tolist()

    def health(self):
        """Numerical validity: finiteness, symmetry, smallest eigenvalue relative to the largest."""
        P = self.P
        finite = bool(np.all(np.isfinite(P)))
        eig = np.linalg.eigvalsh(P) if finite else np.array([np.nan])
        scale = float(np.max(np.abs(eig))) if finite and eig.size else float("nan")
        return {"finite": finite, "symmetric_after_step": True, "max_asymmetry_before_symmetrization":
                self.max_asymmetry, "min_eigenvalue": float(eig.min()), "max_eigenvalue": float(eig.max()),
                "min_eigenvalue_relative": float(eig.min() / scale) if scale and scale > 0 else 0.0,
                "positive_semidefinite": bool(finite and eig.min() >= -1e-12 * max(scale, 1e-300)),
                "steps": self.steps}

    def metadata(self):
        return {"model": "error_state_15", "states": list(STATE_NAMES),
                "attitude_error_definition": "C_true = (I + [dtheta x]) C_est, dtheta about the navigation axes",
                "bias_states": "residual errors of the calibrated stream (body frame); nominal residual "
                               "corrections are zero, the calibrator's biases are not subtracted again",
                "discretization": "Phi = sum_{i<=3} (F dt)^i / i! (exact, F nilpotent); Qd closed-form Van Loan "
                                  "integral; F and Q at the interval midpoint",
                "measurement_update": "none (unaided baseline)",
                "gyro_white_noise_N_rad_s_per_sqrt_hz": list(self.gyro_N),
                "accel_white_noise_N_m_s2_per_sqrt_hz": list(self.accel_N),
                "gyro_bias_random_walk_K_rad_s_per_sqrt_s": list(self.gyro_K),
                "accel_bias_random_walk_K_m_s2_per_sqrt_s": list(self.accel_K),
                "K_status": "provisional (noise model upper bounds; not identified)",
                "not_modelled": ["scale-factor and misalignment errors", "g-sensitivity", "bias instability (flicker)",
                                 "temperature dependence", "vibration", "time-correlated bias wander",
                                 "steps bridged across missing or rejected samples"]}
