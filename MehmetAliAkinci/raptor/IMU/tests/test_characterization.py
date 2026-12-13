"""Static characterization: every estimator against a known answer, then the whole command on a synthetic recording.

Needs requirements-analysis.txt; skipped on the Raspberry Pi, where these packages are not installed.
"""
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import unittest

import tests.helpers  # noqa: F401

try:
    import matplotlib  # noqa: F401
    import numpy as np
    import pandas  # noqa: F401
    import yaml
    from analysis import characterize
    from analysis.characterization import allan, dataset, descriptive, drift, spectral, thermal
    MISSING = None
except ImportError as error:
    MISSING = str(error)

from acquisition import recorder, schema
from analysis.validate_dataset import sha256_file

CONFIG = Path(__file__).resolve().parent.parent / "configs" / "characterization.yaml"


def load_config():
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


@unittest.skipIf(MISSING, MISSING)
class Allan(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(493)
        self.cfg = load_config()["allan"]

    def test_definition(self):
        """The fast form equals the textbook sum over cluster means."""
        x, fs, m = self.rng.normal(size=400), 50.0, 7
        means = np.array([x[k:k + m].mean() for k in range(len(x) - m + 1)])
        expected = math.sqrt(0.5 * np.mean((means[m:] - means[:-m]) ** 2))
        tau, sigma, count = allan.oadev([x], fs, [m])
        self.assertAlmostEqual(tau[0], m / fs)
        self.assertAlmostEqual(sigma[0], expected, places=12)
        self.assertEqual(count[0], len(x) - 2 * m + 1)

    def test_against_allantools(self):
        try:
            import allantools
        except ImportError:
            self.skipTest("allantools not installed")
        x, fs = np.cumsum(self.rng.normal(size=20000)) * 0.01 + self.rng.normal(size=20000), 100.0
        factors = allan.averaging_factors(len(x))
        tau, sigma, _ = allan.oadev([x], fs, factors)
        _, reference, _, _ = allantools.oadev(x, rate=fs, data_type="freq", taus=tau)
        np.testing.assert_allclose(sigma, reference, rtol=1e-9)

    def test_gap_is_not_crossed(self):
        """A step between two segments must not appear in the result."""
        a, b = self.rng.normal(size=3000), self.rng.normal(size=3000)
        _, plain, _ = allan.oadev([a, b], 100.0, [10, 100])
        _, stepped, _ = allan.oadev([a, b + 50.0], 100.0, [10, 100])
        np.testing.assert_allclose(plain, stepped, rtol=1e-9)

    def test_white_noise(self):
        fs, n_true = 100.0, 0.005
        x = self.rng.normal(size=400000) * n_true * math.sqrt(fs)
        p = allan.parameters(allan.curve([x], fs, self.cfg), self.cfg)
        self.assertAlmostEqual(p["white"]["value"] / n_true, 1, delta=0.02)
        self.assertEqual(p["white"]["confidence"], "high")
        for absent in ("random_walk", "quantization", "ramp"):            # nothing is invented
            self.assertFalse(p[absent]["identifiable"], absent)

    def test_white_noise_and_random_walk(self):
        fs, n_true, k_true = 10.0, 0.005, 0.001
        x = self.rng.normal(size=400000) * n_true * math.sqrt(fs) \
            + np.cumsum(self.rng.normal(size=400000)) * k_true / math.sqrt(fs)
        p = allan.parameters(allan.curve([x], fs, self.cfg), self.cfg)
        self.assertAlmostEqual(p["white"]["value"] / n_true, 1, delta=0.05)
        self.assertTrue(p["random_walk"]["identifiable"])
        self.assertAlmostEqual(p["random_walk"]["value"] / k_true, 1, delta=0.2)
        self.assertGreater(p["random_walk"]["upper_bound"], 0.9 * k_true)

    def test_upper_bound_rarely_excludes_the_true_random_walk(self):
        """Regression: the minimum over many 68 % limits excluded the true K in about 3 of 10 recordings."""
        fs, n_true, k_true, missed = 10.0, 0.005, 0.001, 0
        for seed in range(25):
            r = np.random.default_rng(seed)
            x = r.normal(size=100000) * n_true * math.sqrt(fs) + np.cumsum(r.normal(size=100000)) * k_true / math.sqrt(fs)
            walk = allan.parameters(allan.curve([x], fs, self.cfg), self.cfg)["random_walk"]
            missed += walk["upper_bound"] < k_true
        self.assertLessEqual(missed, 1)

    def test_transient_is_not_a_random_walk(self):
        """A warm-up exponential makes a local slope +1/2; it must not be reported as a parameter."""
        fs = 10.0
        t = np.arange(180000) / fs
        x = self.rng.normal(size=len(t)) * 0.01 + 0.05 * np.exp(-t / 360)
        p = allan.parameters(allan.curve([x], fs, self.cfg), self.cfg)
        self.assertFalse(p["random_walk"]["identifiable"])

    def test_chi_squared(self):
        for p, k, expected in ((0.95, 1, 3.841459), (0.5, 10, 9.341818), (0.1585, 5, 2.017527), (0.975, 100, 129.5612),
                               (0.025, 3000, 2850.0)):
            value = allan.chi2_quantile(p, k)
            self.assertAlmostEqual(allan._gamma_cdf(k / 2, value / 2), p, places=4)
            if k != 5 and k != 3000:
                self.assertAlmostEqual(value, expected, places=3)

    def test_interval_covers_the_truth(self):
        """68.3 % limits contain the true value in roughly 68 % of independent trials."""
        hits = 0
        for _ in range(400):
            x = self.rng.normal(size=600)
            _, sigma, _ = allan.oadev([x], 1.0, [60])
            dof = allan.edf(601, 60, "white")
            low = sigma[0] * math.sqrt(dof / allan.chi2_quantile(0.8415, dof))
            high = sigma[0] * math.sqrt(dof / allan.chi2_quantile(0.1585, dof))
            hits += low <= 1 / math.sqrt(60) <= high
        self.assertAlmostEqual(hits / 400, 0.683, delta=0.08)


@unittest.skipIf(MISSING, MISSING)
class Spectrum(unittest.TestCase):
    def test_density_and_variance(self):
        """White noise N: one-sided density sqrt(2) N; the integral of the PSD is the variance."""
        fs, n_true = 100.0, 0.005
        x = np.random.default_rng(1).normal(size=(200000, 1)) * n_true * math.sqrt(fs)
        f, psd, windows = spectral.welch([x], fs, 1024)
        self.assertAlmostEqual(np.sqrt(psd[0][5:-5].mean()) / (math.sqrt(2) * n_true), 1, delta=0.02)
        self.assertAlmostEqual(psd[0].sum() * (f[1] - f[0]) / x.var(), 1, delta=0.02)
        self.assertGreater(windows, 300)

    def test_line(self):
        fs, t = 100.0, np.arange(200000) / 100.0
        x = np.random.default_rng(2).normal(size=len(t)) * 0.01 + 0.005 * math.sqrt(2) * np.sin(2 * np.pi * 37.3 * t)
        f, psd, _ = spectral.welch([x[:, None]], fs, 4096)
        [line] = spectral.find_lines(f, psd[0], 10)
        self.assertAlmostEqual(line["frequency_hz"], 37.3, delta=0.05)
        self.assertAlmostEqual(line["rms"] / 0.005, 1, delta=0.05)
        rms = spectral.band_rms(x, fs, 1000, [36.8, 37.8])
        self.assertAlmostEqual(rms.mean() / 0.005, 1, delta=0.1)

    def test_autocorrelation(self):
        x = np.random.default_rng(3).normal(size=100001)
        r = spectral.autocorrelation(x[1:] + x[:-1], 5)                   # moving average: 1, 1/2, 0, 0 ...
        np.testing.assert_allclose(r, [1, 0.5, 0, 0, 0, 0], atol=0.02)


@unittest.skipIf(MISSING, MISSING)
class Thermal(unittest.TestCase):
    def test_exponential_and_settling(self):
        cfg = load_config()["thermal"]
        t = (np.arange(720) + 0.5) / 6                                    # 2 h of 10 s means, in minutes
        y = 30 - 5 * np.exp(-t / 6)
        fit = thermal.exponential_fit(t, y)
        self.assertAlmostEqual(fit["tau"], 6, delta=0.1)
        self.assertAlmostEqual(fit["level"], 30, delta=0.01)
        first, last, _ = thermal.settling(y, 1 / 6, cfg, 0.05)
        exact = 6 * math.log(5 / 6 / 0.05)                                # |dT/dt| = 5/6 exp(-t/6) = 0.05
        self.assertAlmostEqual(first, exact, delta=0.8)                   # the 10 min window smooths the slope
        self.assertLessEqual(last, first)
        rising, _, _ = thermal.settling(25 + 0.1 * t, 1 / 6, cfg, 0.05)
        self.assertIsNone(rising)

    def test_newey_west(self):
        """Independent errors: both standard errors agree. Correlated errors: the naive one is too small."""
        rng = np.random.default_rng(4)
        x = np.linspace(0, 1, 3000)
        beta, naive, hac, _ = thermal.ols_hac([x], 2 + 3 * x + rng.normal(size=3000) * 0.1, 10)
        np.testing.assert_allclose(beta, [2, 3], atol=0.03)
        self.assertAlmostEqual(hac[1] / naive[1], 1, delta=0.25)
        slow = np.convolve(rng.normal(size=3099), np.ones(100) / 10, "valid")
        _, naive, hac, _ = thermal.ols_hac([x], slow, 100)
        self.assertGreater(hac[1], 3 * naive[1])


@unittest.skipIf(MISSING, MISSING)
class Strapdown(unittest.TestCase):
    class Constant:
        def __init__(self, value, steps):
            self.value, self.steps = np.asarray(value, float), steps

        def __call__(self, k):
            return self.value

    def test_rotation_vector(self):
        r = drift.exp_so3(np.array([0, 0, math.pi / 2]))
        np.testing.assert_allclose(r @ [1, 0, 0], [0, 1, 0], atol=1e-12)
        small = drift.exp_so3(np.array([1e-9, 0, 0]))
        np.testing.assert_allclose(small, [[1, 0, 0], [0, 1, -1e-9], [0, 1e-9, 1]], atol=1e-15)

    def test_level_attitude(self):
        f = drift.exp_so3(np.array([0.1, -0.2, 0])).T @ [0, 0, 9.8]
        np.testing.assert_allclose(drift.level_attitude(f) @ f, [0, 0, 9.8], atol=1e-12)

    def test_constant_rate(self):
        r, _, _ = drift.integrate(self.Constant([0, 0, 0.1], 1000), self.Constant([0, 0, 9.8], 1000), 0.01, np.eye(3), 9.8)
        self.assertAlmostEqual(math.atan2(r[1, 0], r[0, 0]), 1.0, places=9)

    def test_constant_acceleration(self):
        _, v, p = drift.integrate(self.Constant([0, 0, 0], 1000), self.Constant([0.2, 0, 9.8], 1000), 0.01, np.eye(3), 9.8)
        np.testing.assert_allclose(v, [2, 0, 0], atol=1e-9)
        np.testing.assert_allclose(p, [10, 0, 0], atol=1e-9)

    def test_gyro_bias_gives_cubic_position_error(self):
        """Tilt error b t leaks gravity: position error g b t^3 / 6."""
        b, t = 1e-5, 60.0
        _, _, p = drift.integrate(self.Constant([0, b, 0], 6000), self.Constant([0, 0, 9.8], 6000), 0.01, np.eye(3), 9.8)
        self.assertAlmostEqual(p[0] / (9.8 * b * t ** 3 / 6), 1, delta=0.001)


@unittest.skipIf(MISSING, MISSING)
class Windows(unittest.TestCase):
    def test_rolling(self):
        x = np.random.default_rng(5).normal(size=1000) + 10
        centre, mean, std = descriptive.rolling(x, 100, 50)
        self.assertAlmostEqual(mean[3], x[150:250].mean(), places=10)
        self.assertAlmostEqual(std[3], x[150:250].std(ddof=1), places=10)
        self.assertEqual(centre[3], 200)

    def test_step_event(self):
        fs, rng = 20.0, np.random.default_rng(6)
        t = np.arange(int(1200 * fs)) / fs
        x = rng.normal(size=len(t)) * 0.02
        x[(t >= 600) & (t < 610)] -= 0.1
        [event], _ = descriptive.step_events(x, t, fs, load_config()["events"])
        self.assertAlmostEqual(event["start_s"], 600, delta=1.5)
        self.assertAlmostEqual(event["duration_s"], 10, delta=2.1)
        self.assertAlmostEqual(event["mean_offset"], -0.1, delta=0.02)


# Guarded: without the analysis dependencies np is undefined and the module must still import (the classes skip).
TRUE_N = np.array([2e-3, 2e-3, 3e-3, 2e-4, 2e-4, 2.5e-4]) if not MISSING else None  # m/s^2/sqrt(Hz), rad/s/sqrt(Hz)
TRUE_MEAN = np.array([0.05, 0.2, 10.2, 0.015, -0.002, -0.02]) if not MISSING else None
TRUE_RATE = 20.02                                                         # nominal 20 Hz, sensor clock 1000 ppm fast


def synthetic_recording(root, minutes):
    """A folder with the recorder's format: white noise, a constant offset and an exponential warm-up."""
    recorder.main(["--duration-s", "1", "--simulate", "--tag", "TEST", "--out-root", str(root / "base"), "--no-run-files"])
    [base] = list((root / "base" / "static").iterdir())
    metadata = json.loads((base / schema.METADATA_NAME).read_text(encoding="utf-8"))
    period = 50_000_000
    metadata["sampling"].update(nominal_period_ns=period, nominal_rate_hz=20.0)
    n = int(minutes * 60 * TRUE_RATE)
    rng = np.random.default_rng(7)
    t = np.arange(n) / TRUE_RATE
    warm = np.exp(-t / 300)
    si = TRUE_MEAN + rng.normal(size=(n, 6)) * TRUE_N * math.sqrt(TRUE_RATE) + warm[:, None] * [0.04, 0, 0.05, 0, 0.001, 0]
    scales = schema.Scales.from_metadata(metadata)
    raw = np.rint(si / ([scales.accel] * 3 + [scales.gyro] * 3)).astype(int)
    raw_t = np.rint((30 - 5 * warm - scales.temp_offset_c) * scales.temp_lsb_per_c).astype(int)
    folder = root / "SMOKE_SYNTHETIC"
    folder.mkdir()
    host = (1e9 + (np.arange(n) // 2 * 2 + 1) / TRUE_RATE * 1e9).astype(np.int64)
    with open(folder / schema.CSV_NAME, "w", encoding="ascii", newline="") as f:
        f.write(",".join(schema.CSV_HEADER) + "\n")
        for i, (r, temp) in enumerate(zip(raw.tolist(), raw_t.tolist())):
            f.write(scales.line(i, i * period, int(host[i]), r[0], r[1], r[2], temp, r[3], r[4], r[5]))
    (folder / schema.METADATA_NAME).write_text(json.dumps(metadata), encoding="utf-8")
    (folder / schema.SUMMARY_NAME).write_text(json.dumps({"samples_written": n}), encoding="utf-8")
    names = (schema.CSV_NAME, schema.METADATA_NAME, schema.SUMMARY_NAME)
    (folder / schema.CHECKSUMS_NAME).write_text("".join(f"{sha256_file(folder / x)}  {x}\n" for x in names), encoding="ascii")
    return folder


@unittest.skipIf(MISSING, MISSING)
class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.folder = synthetic_recording(root, 70)
        cls.before = {p.name: sha256_file(p) for p in cls.folder.iterdir()}
        cls.out_dir, cls.out = characterize.run(cls.folder, CONFIG, root / "out", figures=True, progress=lambda *_: None)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_effective_rate_is_used(self):
        timing = json.loads((self.out_dir / "statistics.json").read_text(encoding="utf-8"))["timing"]
        self.assertAlmostEqual(timing["effective_rate_hz"], TRUE_RATE, delta=0.001)
        self.assertEqual(timing["t_nominal_distinct_steps_ns"], [50_000_000])

    def test_known_parameters_are_recovered(self):
        model = yaml.safe_load((self.out_dir / "noise_model.yaml").read_text(encoding="utf-8"))
        for sensor, part in (("accelerometer", slice(0, 3)), ("gyroscope", slice(3, 6))):
            m = model[sensor]
            np.testing.assert_allclose(m["measurement_noise_density_continuous"]["value"], TRUE_N[part], rtol=0.06)
            np.testing.assert_allclose(m["measurement_noise_sigma_discrete"]["value"], TRUE_N[part] * math.sqrt(TRUE_RATE),
                                       rtol=0.06)
            self.assertEqual(m["bias_process_noise_continuous"]["identified_as_random_walk"], [False] * 3)
            k = np.array(m["bias_process_noise_continuous"]["value"])
            np.testing.assert_allclose(m["bias_process_noise_step_discrete"]["value"], k / math.sqrt(TRUE_RATE), rtol=0.01)
            np.testing.assert_allclose(m["published_code_convention"]["sigma_bias_walk"], k * math.sqrt(TRUE_RATE), rtol=0.01)
        np.testing.assert_allclose(model["gyroscope"]["initial_bias_estimate"]["thermally_steady_mean"], TRUE_MEAN[3:], atol=3e-5)

    def test_accelerometer_mean_is_not_called_bias(self):
        accel = yaml.safe_load((self.out_dir / "noise_model.yaml").read_text(encoding="utf-8"))["accelerometer"]
        self.assertIsNone(accel["initial_bias_estimate"]["value"])
        self.assertIn("not identifiable", accel["initial_bias_estimate"]["reason"])

    def test_warm_up(self):
        thermal_result = json.loads((self.out_dir / "temperature_analysis.json").read_text(encoding="utf-8"))
        self.assertAlmostEqual(thermal_result["temperature_exponential"]["tau"], 5, delta=0.3)
        self.assertAlmostEqual(thermal_result["axes"]["ax"]["warmup_exponential"]["tau"], 5, delta=0.6)
        self.assertGreater(thermal_result["steady_region_min"][0], 10)

    def test_drift(self):
        """Constant true bias: correcting it must help; the error of the raw integration is the bias times time."""
        rows = {(r["regime"], r["method"], r["duration_s"]): r for r in self.out["drift_rows"]}
        expected = math.degrees(np.linalg.norm(TRUE_MEAN[3:]) * 10)
        self.assertAlmostEqual(rows["steady_holdout", "A", 10]["attitude_deg_median"] / expected, 1, delta=0.02)
        self.assertLess(rows["steady_holdout", "B", 60]["attitude_deg_median"],
                        rows["steady_holdout", "A", 60]["attitude_deg_median"] / 50)
        setup = self.out["drift_setup"]["regimes"]["steady_holdout"]
        self.assertEqual(setup["calibration_min"][1], setup["evaluation_min"][0])

    def test_outputs_complete_and_raw_data_untouched(self):
        manifest = json.loads((self.out_dir / "analysis_manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(manifest["input"]["unchanged_after_analysis"])
        for name, entry in manifest["outputs"].items():
            self.assertEqual(sha256_file(self.out_dir / name), entry["sha256"], name)
        self.assertEqual({p.name: sha256_file(p) for p in self.folder.iterdir()}, self.before)
        report = (self.out_dir / "report.md").read_text(encoding="utf-8")
        for link in re.findall(r"\]\((figures/[^)]+)\)", report):
            self.assertTrue((self.out_dir / link).exists(), link)
        self.assertNotIn("nan", re.findall(r"\| *(nan) *\|", report))

    def test_changed_file_is_refused(self):
        path = self.folder / schema.SUMMARY_NAME
        original = path.read_bytes()
        try:
            path.write_bytes(original + b" ")
            self.assertFalse(dataset.checksum_report(self.folder)["all_ok"])
            with self.assertRaises(SystemExit):
                characterize.run(self.folder, CONFIG, Path(self.tmp.name) / "never", progress=lambda *_: None)
            self.assertFalse((Path(self.tmp.name) / "never").exists())
        finally:
            path.write_bytes(original)

    def test_output_inside_raw_folder_is_refused(self):
        with self.assertRaises(SystemExit):
            characterize.run(self.folder, CONFIG, self.folder / "analysis", progress=lambda *_: None)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0,
                     "running as root: permission bits do not make a file read-only, the check is meaningless")
    def test_read_only_state_is_reported_not_changed(self):
        path = self.folder / schema.CSV_NAME
        mode = path.stat().st_mode
        try:
            os.chmod(path, stat.S_IREAD)
            self.assertFalse(os.access(path, os.W_OK))
            dataset.checksum_report(self.folder)
            self.assertFalse(os.access(path, os.W_OK))
        finally:
            os.chmod(path, mode)


if __name__ == "__main__":
    unittest.main()
