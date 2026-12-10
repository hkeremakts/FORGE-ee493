"""The experimental strapdown algorithm and the accelerometer calibrations. Synthetic data.

The readings come from analytic trajectories (R = Rz(yaw) Ry(pitch) Rx(roll), specific force R^T (a + g), body
rates from the Euler derivatives). Neither simulate.py nor the estimator's rotations are used, so a sign or frame
error in them cannot cancel out. Passing says that the equations are right, not that the sensor is good enough.
"""
import math
import unittest

from calibrate_faces import fit as fit_faces
from calibrate_spin import combine, fit as fit_spin
from odometry import ACC_RAIL_G, G, GYRO_RAIL_DPS, Params, Sample, create

DT = 0.01
T0 = 4.99            # s, last calibration sample


def measurement(t, angles=(0, 0, 0), rates=(0, 0, 0), acceleration=(0, 0, 0), bias=(0, 0, 0)):
    """Reading at roll, pitch, yaw (rad), their derivatives (rad/s), world acceleration (m/s^2), offset (g)."""
    r, p, y = angles
    rd, pd, yd = rates
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    R = ((cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr),
         (sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr),
         (-sp, cp * sr, cp * cr))
    f = (acceleration[0] / G, acceleration[1] / G, 1 + acceleration[2] / G)
    body = [sum(R[j][i] * f[j] for j in range(3)) + bias[i] for i in range(3)]
    gyro = (rd - yd * sp, pd * cr + yd * sr * cp, -pd * sr + yd * cr * cp)
    return Sample(t, *body, *(math.degrees(v) for v in gyro))


def rest(angles=(0, 0, 0), bias=(0, 0, 0)):
    return [measurement(i * DT, angles, bias=bias) for i in range(500)]


def started(angles=(0, 0, 0), bias=(0, 0, 0), **params):
    return create(rest(angles, bias), Params(algorithm="strapdown", **params))


class MotionTests(unittest.TestCase):
    def test_static_tilt_with_a_measured_offset(self):
        angles, bias = (0.2, -0.15, 0), (0.04, -0.03, 0.05)
        odometry = started(angles, bias, accel_bias_g=bias)
        for i in range(1, 1001):
            state = odometry.update(measurement(T0 + i * DT, angles, bias=bias))
        self.assertLess(math.hypot(state.x, state.y), 1e-10)
        self.assertAlmostEqual(state.roll, math.degrees(0.2), places=8)
        self.assertAlmostEqual(state.pitch, math.degrees(-0.15), places=8)

    def test_roll_pitch_and_yaw_change_at_a_fixed_position(self):
        # Simultaneous yaw above the turn gate of the tilt algorithm and changing roll and pitch.
        odometry = started()
        for i in range(1, 1001):
            t, mid = i * DT, (i - 0.5) * DT
            angles = (0.2 * math.sin(t), 0.15 * math.sin(0.7 * t), 0.5 * t)
            middle = (0.2 * math.sin(mid), 0.15 * math.sin(0.7 * mid), 0.5 * mid)
            rates = (0.2 * math.cos(mid), 0.105 * math.cos(0.7 * mid), 0.5)
            gyro = measurement(T0 + t, middle, rates)[4:]
            state = odometry.update(measurement(T0 + t, angles)._replace(gx=gyro[0], gy=gyro[1], gz=gyro[2]))
        self.assertLess(math.hypot(state.x, state.y), 0.12)
        self.assertAlmostEqual(state.roll, math.degrees(angles[0]), delta=0.1)
        self.assertAlmostEqual(state.pitch, math.degrees(angles[1]), delta=0.1)
        self.assertAlmostEqual(state.yaw, math.degrees(angles[2]), delta=0.1)

    def test_vertical_lift_of_a_tilted_sensor_is_not_horizontal_motion(self):
        angles = (0.3, -0.2, 0)
        odometry = started(angles)
        for i in range(1, 801):
            state = odometry.update(measurement(T0 + i * DT, angles, acceleration=(0, 0, 2 * math.sin(math.pi * i * DT))))
        self.assertLess(math.hypot(state.x, state.y), 1e-10)
        self.assertLess(math.hypot(state.vx, state.vy), 1e-10)

    def test_accelerate_cruise_brake_stop_preserves_the_distance(self):
        # 0.05 m/s^2 is below the rest thresholds, then 4 s at constant speed: nothing of it may be suppressed.
        odometry, states = started(), []
        for i in range(1, 1001):
            t = (i - 0.5) * DT
            a = 0.05 if t < 2 else (-0.05 if 6 <= t < 8 else 0)
            states.append(odometry.update(measurement(T0 + i * DT, acceleration=(a, 0, 0))))
        self.assertAlmostEqual(states[599].vx, 0.1, places=10)
        self.assertAlmostEqual(states[-1].x, 0.6, places=9)
        self.assertAlmostEqual(states[-1].vx, 0, places=9)
        self.assertFalse(any(s.still for s in states))
        self.assertTrue(odometry.quiet_candidate)               # quiet, and not taken for a rest

    def test_horizontal_motion_with_tilt_and_vertical_acceleration(self):
        odometry = started()
        for i in range(1, 601):
            t = i * DT
            state = odometry.update(measurement(T0 + t, (0.15 * math.sin(t), 0, 0), (0.15 * math.cos(t - DT / 2), 0, 0),
                                                (0.4, 0, math.sin(t))))
        self.assertAlmostEqual(state.x, 0.5 * 0.4 * 6 ** 2, delta=0.01)
        self.assertAlmostEqual(state.vx, 0.4 * 6, delta=0.005)
        self.assertLess(abs(state.y), 0.03)

    def test_vibration_and_an_impulse_are_integrated(self):
        odometry = started()
        for i in range(1, 201):
            a = 2 if i == 100 else 0.1 * (-1) ** i
            state = odometry.update(measurement(T0 + i * DT, acceleration=(a, 0, 0)))
        self.assertAlmostEqual(state.vx, 0.019, places=9)
        self.assertFalse(state.still)

    def test_constant_velocity_is_unobservable(self):
        """Documented limit: rest and a constant 0.7 m/s from before the start give the same readings."""
        odometry = started()
        for i in range(1, 101):
            state = odometry.update(measurement(T0 + i * DT))
        self.assertTrue(odometry.quiet_candidate)
        self.assertFalse(state.still)
        self.assertEqual(state.x, 0)

    def test_a_wrong_offset_leaks_gravity_in_a_turn(self):
        """Why strapdown is not the default: 40 mg of unmeasured offset is invisible until the vehicle turns."""
        bias, end = (0.04, 0.0, 0.0), {}
        for name, known in (("unknown", (0.0, 0.0, 0.0)), ("measured", bias)):
            odometry = started(bias=bias, accel_bias_g=known)
            for i in range(1, 1001):
                yaw = min(i * DT, 2.0) * math.pi / 4             # 90 deg left in 2 s, then at rest
                rate = math.pi / 4 if i <= 200 else 0.0
                state = odometry.update(measurement(T0 + i * DT, (0, 0, yaw), (0, 0, rate), bias=bias))
            end[name] = math.hypot(state.x, state.y)
        self.assertGreater(end["unknown"], 10.0)
        self.assertLess(end["measured"], 1e-6)


class RestTests(unittest.TestCase):
    def moving(self):
        """An odometry at 1 m/s whose attitude is 4 deg wrong (a tilt the gyro did not see), now quiet."""
        odometry = started()
        for i in range(1, 101):
            odometry.update(measurement(T0 + i * DT, acceleration=(1, 0, 0)))
        self.tilt = (math.radians(4), 0, 0)
        for i in range(101, 201):
            state = odometry.update(measurement(T0 + i * DT, self.tilt))
        self.assertGreater(math.hypot(*odometry.horizontal_accel), odometry.params.acc_horizontal_max * G)
        return odometry, state

    def test_a_confirmed_rest_holds_in_spite_of_an_attitude_error(self):
        # After the recorded 90 deg turns the attitude is about 4 deg off. The horizontal acceleration that this
        # shows must not end the rest: it is an error of the estimate, not motion.
        odometry, before = self.moving()
        self.assertTrue(odometry.confirm_rest(True))
        for i in range(201, 701):
            state = odometry.update(measurement(T0 + i * DT, self.tilt))
            self.assertTrue(state.still)
        self.assertEqual((state.vx, state.vy), (0, 0))
        self.assertEqual((state.x, state.y), (before.x, before.y))   # the causal position does not jump
        self.assertAlmostEqual(state.roll, 4.0, delta=0.1)           # and gravity levels the attitude

    def test_a_launch_ends_the_rest_at_once_and_keeps_the_distance(self):
        odometry, before = self.moving()
        odometry.confirm_rest(True)
        for i in range(201, 701):
            before = odometry.update(measurement(T0 + i * DT, self.tilt))
        for i in range(701, 801):
            state = odometry.update(measurement(T0 + i * DT, self.tilt, acceleration=(0.5, 0, 0)))
            self.assertFalse(state.still)
        self.assertIn("ended", odometry.rest_note)
        self.assertAlmostEqual(state.x - before.x, 0.25, delta=0.01)
        for i in range(801, 1001):                                   # quiet again: no new rest by itself
            self.assertFalse(odometry.update(measurement(T0 + i * DT, self.tilt)).still)

    def test_confirmation_is_refused_while_shaking_and_can_be_withdrawn(self):
        odometry = started()
        for i in range(1, 101):
            odometry.update(measurement(T0 + i * DT, acceleration=(0.5 * (-1) ** i, 0, 0)))
        self.assertFalse(odometry.confirm_rest(True))
        self.assertIn("refused", odometry.rest_note)
        for i in range(101, 201):
            odometry.update(measurement(T0 + i * DT))
        self.assertTrue(odometry.confirm_rest(True))
        self.assertFalse(odometry.confirm_rest(False))
        self.assertFalse(odometry.update(measurement(T0 + 2.01)).still)

    def test_the_retrospective_position_stays_separate(self):
        odometry = started()
        for i in range(1, 101):
            odometry.update(measurement(T0 + i * DT, acceleration=(0.1, 0, 0)))
        for i in range(101, 201):
            before = odometry.update(measurement(T0 + i * DT))
        odometry.confirm_rest(True)
        after = odometry.update(measurement(T0 + 201 * DT))
        self.assertTrue(after.still)
        self.assertEqual(after.x, before.x)
        self.assertNotEqual(after.cx, after.x)


class BadDataTests(unittest.TestCase):
    def test_gap_repeat_invalid_value_and_clipped_gyro_need_a_restart(self):
        next_t = T0 + DT
        for name, sample in (("gap", measurement(T0 + 0.2)), ("repeat", measurement(T0)),
                             ("nan", measurement(next_t)._replace(ax=float("nan"))),
                             ("gyro", measurement(next_t)._replace(gz=-GYRO_RAIL_DPS))):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "restart required"):
                started().update(sample)

    def test_a_clipped_accelerometer_sample_is_flagged_and_only_a_long_run_stops(self):
        odometry = started()
        odometry.update(measurement(T0 + DT)._replace(ax=ACC_RAIL_G))
        self.assertTrue(odometry.clipped)
        state = odometry.update(measurement(T0 + 2 * DT))
        self.assertFalse(odometry.clipped)
        self.assertEqual(odometry.clipped_samples, 1)
        self.assertAlmostEqual(state.vx, ACC_RAIL_G * G * DT, places=9)      # the reading is used, not dropped
        with self.assertRaisesRegex(ValueError, "clipped for too long"):
            for i in range(3, 12):
                odometry.update(measurement(T0 + i * DT)._replace(az=-2.0))
        self.assertLessEqual(odometry.clipped_samples, 6)                    # 50 ms at 100 Hz

    def test_calibration_refuses_motion_on_any_gyro_axis_and_clipping(self):
        params = Params(algorithm="strapdown")
        for axis in ("gx", "gy", "gz"):
            samples = [s._replace(**{axis: (-1) ** i}) for i, s in enumerate(rest())]
            with self.subTest(axis=axis), self.assertRaisesRegex(ValueError, "calibration moved"):
                create(samples, params)
        samples = rest()
        samples[200] = samples[200]._replace(az=ACC_RAIL_G)
        with self.assertRaisesRegex(ValueError, "clipped during the calibration"):
            create(samples, params)


class CalibrationTests(unittest.TestCase):
    def test_six_faces(self):
        bias, scale, faces = (0.04, -0.03, 0.05), (1.02, 0.99, 1.03), {}
        for i, axis in enumerate("xyz"):
            for sign in "+-":
                row = list(bias)
                row[i] += scale[i] * (1 if sign == "+" else -1)
                faces[sign + axis] = [row[:] for _ in range(100)]
        result = fit_faces(faces)["imu"]
        for a, b in zip(result["accel_bias_g"] + result["accel_scale"], bias + scale):
            self.assertAlmostEqual(a, b)
        faces["+x"] = faces["+z"]
        with self.assertRaises(ValueError):
            fit_faces(faces)

    def spin(self, degrees=360, rate=30, bias=(0.044, 0.017, 0.05), mount=(0.03, -0.02), back=0):
        """A sensor mounted with a small roll and pitch on a level vehicle that turns in place."""
        samples, yaw, t = [], 0.0, T0
        for part, direction in ((degrees, 1), (back, -1)):
            for _ in range(round(part / rate / DT)):
                t += DT
                yaw += direction * math.radians(rate) * DT
                samples.append(measurement(t, (*mount, yaw), (0, 0, direction * math.radians(rate)), bias=bias))
        return rest((*mount, 0), bias), samples

    def test_a_spin_gives_the_offset_and_not_the_mounting_tilt(self):
        bias = (0.044, 0.017, 0.05)
        for rate in (30, -30):
            calibration, samples = self.spin()
            if rate < 0:
                samples = [s._replace(gx=-s.gx, gy=-s.gy, gz=-s.gz) for s in samples]     # to the right
            offset, angle = fit_spin(calibration, samples)
            self.assertAlmostEqual(angle, 360, delta=1)
            for a, b in zip(offset, bias):
                self.assertAlmostEqual(a, b, places=6)

    def test_a_spin_cannot_tell_a_skewed_gyro_from_an_offset(self):
        """Documented limit: the result is right for turns, not a property of the accelerometer alone."""
        calibration, samples = self.spin(bias=(0, 0, 0), mount=(0, 0))
        skewed = [s._replace(gx=s.gx + 0.025 * s.gz) for s in samples]
        offset, _ = fit_spin(calibration, skewed)
        self.assertAlmostEqual(offset[0], -0.025, places=3)

    def test_unusable_spins_are_refused(self):
        with self.assertRaisesRegex(ValueError, "at least 300"):
            fit_spin(*self.spin(degrees=180))
        with self.assertRaisesRegex(ValueError, "both directions"):
            fit_spin(*self.spin(back=180))
        calibration, samples = self.spin()
        with self.assertRaisesRegex(ValueError, "moved during the rest"):
            fit_spin([s._replace(gx=(-1) ** i) for i, s in enumerate(calibration)], samples)
        samples[50] = samples[50]._replace(gz=GYRO_RAIL_DPS)
        with self.assertRaisesRegex(ValueError, "measuring range"):
            fit_spin(calibration, samples)

    def test_combining_turns_reports_their_spread(self):
        mean, spread = combine([(0.04, 0.01, 0.05), (0.06, 0.02, 0.05)])
        self.assertAlmostEqual(mean[0], 0.05)
        self.assertAlmostEqual(spread, 0.02)


if __name__ == "__main__":
    unittest.main()
