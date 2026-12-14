"""Causal per-sample wrapper of the upstream RINS-W invariant EKF (upstream/iekf.py, BaseIEKF; torch, CPU, double).

Upstream runs a whole recorded sequence in BaseIEKF.forward(ts, us, zupts, covs). Each step there only uses sample
i and the state of step i-1, so the filter is already causal; StreamingIEKF exposes that loop one sample at a time:

    kf = StreamingIEKF(iekf_params, Q=..., P0=..., lever_arm_m=(0, 0, 0))
    kf.start(us_init)                      # N_init stationary samples (N x 6: gyro rad/s, specific force m/s^2)
    kf.step(dt, u, zupt, cov)              # per sample: upstream propagate() + update() unchanged

State and frames (upstream convention, kept): Rot = R_NB (body -> navigation), navigation z up with g = (0, 0, -g);
body = vehicle frame x forward, y left, z up (what calibration.MountingTransform produces). Error retraction
(upstream state_update): Rot <- Exp(xi_R) Rot, v <- Exp(xi_R) v + J xi_v, p <- Exp(xi_R) p + J xi_p, biases additive.

RAPTOR adaptations (everything else is the upstream code path):
  * position buffer of 2 rows instead of N (streaming); the upstream index i is always 1.
  * instance copies of the class-level Jacobian buffers F, G, H (upstream shares them between instances).
  * process noise Q and the initial bias block of P0 can come from the MPU6500 noise model (see q_from_noise_model).
  * optional lever arm l (constraint point - IMU, body frame). Upstream constrains the IMU velocity R^T v. With l
    the constrained velocity is the one of the constraint point, v_c = R^T v + w x l, w = u_gyro - b_omega, and

        h(x) = R^T v + w x l,  H[:, v] = R^T,  H[:, b_omega] = [l x],  H[:, Rot] = 0 (invariance),
        R += [l x] Q_gyro [l x]^T  (gyro white noise enters through the lever arm).

    With l = 0 the upstream update() is called unchanged (bit-identical; tested).
"""
import torch

from algorithms.rins_w.upstream.iekf import BaseIEKF

DTYPE = torch.float64


def q_from_noise_model(nm, dt_s):
    """Upstream Q (12 x 12: gyro, accel, gyro-bias, accel-bias) from Allan densities: per-sample variance N^2/dt for
    the white noise, K^2/dt for the bias random walk (upstream adds dt^2 G Q G^T per step)."""
    kg = nm.recommended_value("gyro_bias_random_walk_K_rad_s_per_sqrt_s")
    ka = nm.recommended_value("accel_bias_random_walk_K_m_s2_per_sqrt_s")
    diag = ([n * n / dt_s for n in nm.gyro_N] + [n * n / dt_s for n in nm.accel_N]
            + [k * k / dt_s for k in kg] + [k * k / dt_s for k in ka])
    return torch.diag(torch.tensor(diag, dtype=DTYPE))


def p0_from_noise_model(P0_upstream, nm):
    """Upstream P0 with the bias block replaced by the noise model's initial bias sigmas (attitude block kept)."""
    P0 = P0_upstream.clone()
    bg = nm.recommended_value("gyro_initial_bias_sigma_rad_s")
    ba = nm.recommended_value("accel_initial_bias_sigma_m_s2")
    P0[9:12, 9:12] = torch.diag(torch.tensor([s * s for s in bg], dtype=DTYPE))
    P0[12:15, 12:15] = torch.diag(torch.tensor([s * s for s in ba], dtype=DTYPE))
    return P0


class StreamingIEKF(BaseIEKF):
    def __init__(self, iekf_params, Q=None, P0=None, lever_arm_m=(0.0, 0.0, 0.0)):
        super().__init__(**iekf_params)
        self.F, self.G, self.H = self.F.clone(), self.G.clone(), self.H.clone()
        if Q is not None:
            self.Q = Q.to(DTYPE)
        if P0 is not None:
            self.P0 = P0.to(DTYPE)
        self.lever = torch.tensor(lever_arm_m, dtype=DTYPE)
        self.use_lever = bool(torch.any(self.lever != 0))
        self.L = self.SO3.wedge(self.lever)
        self.steps = 0
        self.started = False
        self.last_zupt_applied = False

    # --- start (upstream init_bias + init_trajectory, streaming buffer) -----------------------------------------------

    def start(self, us_init):
        """Upstream initialization from N stationary samples (forced ZUPT, as upstream init_zupt does)."""
        us_init = torch.as_tensor(us_init, dtype=DTYPE)
        n = us_init.shape[0]
        self.N_init = n
        zupts = torch.ones(n, dtype=DTYPE)
        self.init_bias(None, us_init, zupts)
        self.v = us_init.new_zeros(3)
        self.ps = us_init.new_zeros(2, 3)
        self.started = True

    def step(self, dt, u, zupt, cov):
        """One upstream filter step. u: 6 values; zupt: 0 or 1 (already thresholded); cov: 3 variances (m^2/s^2)."""
        u = torch.as_tensor(u, dtype=DTYPE)
        cov = torch.as_tensor(cov, dtype=DTYPE)
        zupt = 1 if zupt else 0
        self.ps[0] = self.ps[1]
        self.propagate(1, float(dt), u, zupt)
        self.update(1, u, cov, zupt)
        self.steps += 1
        if self.steps % self.N_normalize == 0:
            self.normalize_rotation_matrix(1)

    # --- update ------------------------------------------------------------------------------------------------------

    def update(self, i, u, cov, zupt):
        if not self.use_lever:
            return super().update(i, u, cov, zupt)
        return self.update_lever(i, u, cov, zupt)

    def update_lever(self, i, u, cov, zupt):
        """Upstream BaseIEKF.update with the lever-arm terms added (marked LEVER); identical to it for l = 0."""
        H = self.H
        if zupt == 1:
            z = 1
            cov = cov[0] * cov.new_ones(3)
        else:
            z = 0
        H[:3, 3:6] = self.Rot.t()
        H[0, 3:6] *= z
        H[:3, 9:12] = self.L                                   # LEVER: d(w x l)/d b_omega = [l x]
        H[0, 9:12] *= z
        w = u[:3] - self.b_omega
        v_c = self.Rot.t().mv(self.v) + torch.linalg.cross(w, self.lever)   # LEVER
        self.r = torch.cat((-v_c, u[:3] - self.b_omega, u[3:6] - self.b_acc + self.Rot.t().mv(self.g)))
        self.r[0] *= z

        z *= self.r[3:6].norm() < self.max_omega_norm
        z *= self.r[3:6].abs().max() < self.max_omega
        z *= self.r[6:9].norm() < self.max_acc_norm
        z *= self.r[6:9].abs().max() < self.max_acc
        self.r[3:9] *= z

        H[3:6, 9:12] = z * self.Id3
        H[6:9, 12:15] = z * self.Id3
        H[6:9, :3] = -z * self.Rot.t().mm(self.Wg)

        R = torch.diag(torch.cat((cov, self.zupt_omega_cov, self.zupt_acc_cov), 0))
        Rl = self.L.mm(self.Q[:3, :3]).mm(self.L.t())          # LEVER: gyro noise through the lever arm
        mask = H.new_tensor([float(zupt == 1), 1.0, 1.0])
        R[:3, :3] += Rl * mask.outer(mask)
        S = H.mm(self.P).mm(H.t()) + R
        K = torch.linalg.solve(S, self.P.mm(H.t()).t()).t()
        self.xi = K.mv(self.r)
        self.state_update(i)
        self.covariance_update(i, K, H, R)

    # --- outputs ------------------------------------------------------------------------------------------------------

    @property
    def p(self):
        return self.ps[1]

    def standard_covariance(self):
        """P in additive (attitude, v, p, biases) coordinates.

        Exp(dtheta) x = x - [x] dtheta: the upstream dump uses the opposite
        sign, inconsistent with its own left-multiplicative state_update.
        This changes reported uncertainty only, never the filter state or P.
        """
        J = torch.eye(15, dtype=DTYPE)
        J[3:6, :3] = -self.SO3.wedge(self.v)
        J[6:9, :3] = -self.SO3.wedge(self.ps[1])
        return J.mm(self.P).mm(J.t())
