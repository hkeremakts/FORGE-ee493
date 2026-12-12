"""Figures of the characterization (PNG). Lines may be thinned for display; all numbers come from full-rate data."""
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                             # noqa: E402
from matplotlib.colors import LinearSegmentedColormap                       # noqa: E402
import numpy as np                                                          # noqa: E402

from analysis.characterization import AXES                                  # noqa: E402
from analysis.characterization import allan as allan_module                 # noqa: E402
from analysis.characterization.thermal import exponential                   # noqa: E402

COLOR = dict(zip(AXES, ("#257de0", "#f47230", "#00b894") * 2))             # x, y, z keep their colour everywhere
INK, SOFT, GRID, MUTED = "#191919", "#666666", "#e7e7e7", "#b5b5b5"
WINDOW_RAMP = ("#84b9f3", "#257de0", "#0e3d7e")                            # short -> long window
DIVERGING = LinearSegmentedColormap.from_list("blue_red", ["#257de0", "#efefef", "#dc3c3d"])
SEQUENTIAL = LinearSegmentedColormap.from_list("blue", ["#b6d5f8", "#257de0", "#0e3d7e"])
METHOD_STYLE = {"A": ("#257de0", "o"), "B": ("#f47230", "s"), "B2": ("#00b894", "^"), "C": ("#f2a600", "D"),
                "D": ("#ee7fac", "v"), "E": ("#6a4ce2", "P")}
METHOD_LABEL = {"A": "A raw", "B": "B constant bias", "B2": "B2 bias re-measured before the window",
                "C": "C warm-up model", "D": "D temperature model", "E": "E aligned INS + B2 bias"}
plt.rcParams.update({
    "figure.facecolor": "white", "axes.facecolor": "white", "axes.edgecolor": MUTED, "axes.labelcolor": SOFT,
    "xtick.color": SOFT, "ytick.color": SOFT, "text.color": INK, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.7, "axes.spines.top": False, "axes.spines.right": False, "font.size": 9,
    "axes.titlesize": 10, "axes.titlelocation": "left", "legend.frameon": False, "legend.fontsize": 8,
    "lines.linewidth": 1.4, "axes.axisbelow": True})
UNIT = {**{a: "m/s²" for a in AXES[:3]}, **{a: "deg/s" for a in AXES[3:]}}
FACTOR = {**{a: 1.0 for a in AXES[:3]}, **{a: 180 / math.pi for a in AXES[3:]}}
NAME = {a: f"{'accel' if a[0] == 'a' else 'gyro'} {a[1].upper()}" for a in AXES}
SENSORS = (("accel", AXES[:3], "Accelerometer"), ("gyro", AXES[3:], "Gyroscope"))


class Figures:
    def __init__(self, folder, rec, region, dpi=110):
        self.folder, self.rec, self.region, self.dpi = folder, rec, region, dpi
        self.saved = []
        folder.mkdir(parents=True, exist_ok=True)

    def _save(self, fig, name, title, caption):
        sensor = self.rec.metadata["sensor"]["model_detected"]
        fig.suptitle(f"{title}\n{self.rec.id}  ({sensor})", x=0.01, ha="left", fontsize=11, color=INK)
        fig.tight_layout(rect=(0, 0, 1, 1))
        fig.savefig(self.folder / f"{name}.png", dpi=self.dpi)
        plt.close(fig)
        self.saved.append({"file": f"figures/{name}.png", "title": title, "caption": caption})

    def _regions(self, ax, label=False):
        """Grey: warm-up. Dashed line: start of the region called thermally steady."""
        warm, steady = self.region
        if warm:
            ax.axvspan(0, warm, color="#f2f2f2", lw=0, zorder=0)
        if steady:
            ax.axvline(steady, color=SOFT, lw=0.9, ls=(0, (4, 3)), zorder=1)
        if label and steady:
            ax.annotate("warm-up", (0, 1), xycoords=("data", "axes fraction"), xytext=(2, -10),
                        textcoords="offset points", fontsize=7.5, color=SOFT)
            ax.annotate("thermally steady →", (steady, 1), xycoords=("data", "axes fraction"), xytext=(3, -10),
                        textcoords="offset points", fontsize=7.5, color=SOFT)

    def _thin(self, y, block_s=10):
        size = int(round(block_s * self.rec.fs))
        m = len(y) // size
        b = y[:m * size].reshape(m, size)
        return (np.arange(m) + 0.5) * size / self.rec.fs / 60, b.min(axis=1), b.max(axis=1), b.mean(axis=1)

    def raw_axes(self):
        for key, axes, title in SENSORS:
            fig, panels = plt.subplots(3, 1, figsize=(10, 7.5), sharex=True)
            for panel, a in zip(panels, axes):
                t, low, high, mean = self._thin(self.rec.x[:, AXES.index(a)] * FACTOR[a])
                self._regions(panel, label=panel is panels[0])
                panel.fill_between(t, low, high, color=COLOR[a], alpha=0.25, lw=0, label="min–max of 10 s blocks")
                panel.plot(t, mean, color=COLOR[a], lw=1.2, label="10 s mean")
                panel.set_ylabel(f"{NAME[a]} ({UNIT[a]})")
                panel.legend(loc="upper right", ncols=2)
            panels[-1].set_xlabel("time since first sample (min)")
            self._save(fig, f"{key}_xyz_time", f"{title} output versus time",
                       "Raw output without any correction. The band shows the extreme samples of each 10 s block "
                       "(display thinning); the line is the block mean."
                       + (" The accelerometer contains gravity." if key == "accel" else ""))

    def magnitudes(self):
        for key, axes, title in SENSORS:
            i = AXES.index(axes[0])
            norm = np.linalg.norm(self.rec.x[:, i:i + 3], axis=1) * FACTOR[axes[0]]
            t, low, high, mean = self._thin(norm)
            fig, panel = plt.subplots(figsize=(10, 3.8))
            self._regions(panel, label=True)
            panel.fill_between(t, low, high, color=COLOR["ax"], alpha=0.25, lw=0, label="min–max of 10 s blocks")
            panel.plot(t, mean, color=COLOR["ax"], lw=1.2, label="10 s mean")
            if key == "accel":
                panel.axhline(9.80665, color=INK, lw=1, ls=":", label="standard gravity 9.80665 m/s²")
            panel.set_xlabel("time since first sample (min)")
            panel.set_ylabel(f"|{'a' if key == 'accel' else 'ω'}| ({UNIT[axes[0]]})")
            panel.legend(loc="center right")
            self._save(fig, f"{key}_magnitude_time", f"{title} magnitude versus time",
                       "Norm of the uncalibrated three axes. Its distance from standard gravity is an offset/scale error "
                       "that one pose cannot split." if key == "accel" else
                       "Norm of the uncalibrated three axes: the zero-rate offset, not a rotation.")

    def temperature(self, thermal, series):
        fig, panels = plt.subplots(2, 1, figsize=(10, 6), sharex=True, height_ratios=(2, 1))
        self._regions(panels[0], label=True)
        self._regions(panels[1])
        panels[0].plot(series["t10_min"], series["temp10"], color=COLOR["ax"], label="die temperature, 10 s mean")
        fit = thermal.get("temperature_exponential")
        if fit:
            t = np.linspace(*fit["fit_range_min"], 200)
            panels[0].plot(t, exponential(t, fit), color=INK, lw=1.1, ls="--",
                           label=f"exponential fit, τ = {fit['tau']:.1f} min")
        panels[0].set_ylabel("temperature (°C)")
        panels[0].legend(loc="lower right")
        limit = thermal["settling"]["criterion_threshold_c_per_min"]
        panels[1].plot(series["t10_min"], series["temp_slope"], color=COLOR["ax"], lw=1)
        for s in (-limit, limit):
            panels[1].axhline(s, color=INK, lw=0.9, ls=":")
        panels[1].set_ylim(-4 * limit, 4 * limit)
        panels[1].set_ylabel("dT/dt (°C/min)")
        panels[1].set_xlabel("time since first sample (min)")
        self._save(fig, "temperature_time", "Sensor die temperature and its slope",
                   "Top: die temperature. Bottom: least-squares slope over 10 min (clipped for display), dotted lines = "
                   "limit of 'approximately stable'.")

    def rolling(self, data, windows):
        for which, label in (("mean", "Rolling mean"), ("std", "Rolling standard deviation")):
            for key, axes, title in SENSORS:
                fig, panels = plt.subplots(3, 1, figsize=(10, 7.5), sharex=True)
                for panel, a in zip(panels, axes):
                    self._regions(panel)
                    for w, color in zip(windows, WINDOW_RAMP):
                        t, mean, std = data[a][w]
                        panel.plot(t, (mean if which == "mean" else std) * FACTOR[a], color=color,
                                   lw=0.9 if w == windows[0] else 1.6, label=f"{w / 60:g} min window")
                    panel.set_ylabel(f"{NAME[a]} ({UNIT[a]})")
                panels[0].legend(loc="upper right", ncols=3)
                panels[-1].set_xlabel("window centre, time since first sample (min)")
                self._save(fig, f"rolling_{which}_{key}", f"{label}: {title.lower()}, 1 / 5 / 30 min windows",
                           "Every window uses all 100 Hz samples; it is evaluated every 10 s."
                           + ("" if which == "mean" else " Long windows also contain the drift inside the window."))

    def bias_variation(self, series, thermal):
        fig, panels = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
        for panel, (key, axes, _) in zip(panels, (SENSORS[1], SENSORS[0])):
            self._regions(panel, label=panel is panels[0])
            for a in axes:
                i = AXES.index(a)
                reference = thermal["axes"][a]["steady_mean"]
                panel.plot(series["t_min"], (series["y"][:, i] - reference) * FACTOR[a], color=COLOR[a], label=NAME[a])
            panel.axhline(0, color=MUTED, lw=0.8)
            panel.set_ylabel("gyro bias − steady mean (deg/s)" if key == "gyro" else "static output − steady mean (m/s²)")
            panel.legend(loc="upper right", ncols=3)
        panels[-1].set_xlabel("time since first sample (min)")
        self._save(fig, "bias_variation_time", "Change of the static output versus time (1 min means)",
                   "Zero = mean of the thermally steady region. The accelerometer panel shows changes of gravity + bias + "
                   "scale error + tilt, not a bias.")

    def output_temperature(self, series, thermal):
        fig, panels = plt.subplots(2, 3, figsize=(11, 7))
        t, temp = series["t_min"], series["temp"]
        warm, steady = self.region
        for panel, a in zip(panels.flat, AXES):
            i = AXES.index(a)
            points = panel.scatter(temp, series["y"][:, i] * FACTOR[a], c=t, cmap=SEQUENTIAL, s=9, lw=0)
            for part, mask, style in (("warmup", t <= warm, "-"), ("steady", t >= steady, "--")):
                r = thermal["axes"][a]["regression"][part]
                if r:
                    x = np.array(r["temperature_range_c"])
                    y = r["value_at_reference"] + r["slope_per_c"] * (x - r["reference_temperature_c"])
                    panel.plot(x, y * FACTOR[a], color=INK, lw=1.3, ls=style,
                               label=f"{'warm-up' if part == 'warmup' else 'steady'}: "
                                     f"{r['slope_per_c'] * FACTOR[a]:+.4f} /°C")
            panel.set_title(NAME[a])
            panel.set_ylabel(UNIT[a])
            panel.legend(loc="best", fontsize=7.5)
        for panel in panels[1]:
            panel.set_xlabel("die temperature (°C)")
        fig.suptitle(" ")
        bar = fig.colorbar(points, ax=panels, fraction=0.025, pad=0.02)
        bar.set_label("time since first sample (min)")
        bar.outline.set_visible(False)
        sensor = self.rec.metadata["sensor"]["model_detected"]
        fig.suptitle(f"Static output versus die temperature (1 min means)\n{self.rec.id}  ({sensor})", x=0.01, ha="left",
                     fontsize=11)
        fig.savefig(self.folder / "output_vs_temperature.png", dpi=self.dpi, bbox_inches="tight")
        plt.close(fig)
        self.saved.append({"file": "figures/output_vs_temperature.png",
                           "title": "Static output versus die temperature",
                           "caption": "Dots: 1 min means, coloured by time. Two lines with different slopes in one panel mean "
                                      "that temperature alone does not explain the change."})

    def allan(self, curves, params, reliable_fraction):
        for key, axes, title in SENSORS:
            fig, panels = plt.subplots(1, 3, figsize=(12, 4.6), sharey=True)
            for panel, a in zip(panels, axes):
                f = FACTOR[a]
                whole = curves["full"][a]
                panel.loglog(whole["tau"], whole["sigma"] * f, color=MUTED, lw=1.6, label="whole recording")
                c = curves.get("steady", curves["full"])[a]
                p = params.get("steady", params["full"])[a]
                panel.fill_between(c["tau"], c["low"] * f, c["high"] * f, color=COLOR[a], alpha=0.25, lw=0)
                panel.loglog(c["tau"], c["sigma"] * f, color=COLOR[a], lw=1.8, label="steady region (68 % interval)")
                if p["white"]["identifiable"]:
                    n = p["white"]["value"] * f
                    t = np.array([0.05, 30])
                    panel.loglog(t, n / np.sqrt(t), color=INK, lw=1, ls="--", label=f"N = {n:.3g} {UNIT[a]}/√Hz")
                if p["flicker"]["identifiable"]:
                    b = p["flicker"]["value"] * f
                    panel.loglog(p["flicker"]["tau_range_s"], [b * allan_module.FLICKER] * 2, color=INK, lw=2.2,
                                 solid_capstyle="butt", label=f"0.664·B, B = {b:.3g} {UNIT[a]}")
                panel.axvspan(reliable_fraction * c["duration"], c["tau"][-1] * 1.3, color="#f2f2f2", lw=0, zorder=0)
                panel.set_title(NAME[a])
                panel.set_xlabel("averaging time τ (s)")
                panel.grid(True, which="major")
                panel.legend(loc="upper right", fontsize=7.5)
            panels[0].set_ylabel(f"overlapping Allan deviation ({UNIT[axes[0]]})")
            self._save(fig, f"allan_{key}", f"{title}: overlapping Allan deviation",
                       "Grey area: τ above one tenth of the record, few independent clusters, not used for parameters. "
                       "τ = m / effective sample rate.")

    def allan_slopes(self, curves):
        fig, panels = plt.subplots(1, 2, figsize=(11, 4.4), sharey=True)
        for panel, (key, axes, title) in zip(panels, SENSORS):
            for level, name in ((-0.5, "white"), (0, "flicker"), (0.5, "random walk"), (1, "ramp")):
                panel.axhline(level, color=MUTED, lw=0.9, ls=":")
                panel.annotate(name, (0.015, level), fontsize=7.5, color=SOFT, va="bottom")
            for a in axes:
                c = curves.get("steady", curves["full"])[a]
                panel.semilogx(c["tau"], c["slope"], color=COLOR[a], label=NAME[a])
            panel.set_title(title)
            panel.set_xlabel("averaging time τ (s)")
            panel.set_ylim(-1.1, 1.2)
            panel.legend(loc="lower right")
        panels[0].set_ylabel("local slope d log σ / d log τ")
        self._save(fig, "allan_slope", "Local slope of the Allan deviation, steady region",
                   "A noise parameter is reported only where this curve stays near the slope of that noise type.")

    def psd(self, fine, long, density, lines):
        for key, axes, title in SENSORS:
            fig, panels = plt.subplots(1, 3, figsize=(12, 4.4), sharey=True)
            for panel, a in zip(panels, axes):
                i, f = AXES.index(a), FACTOR[a]
                split = 0.1
                fl, pl = long[0], long[1][i]
                ff, pf = fine[0], fine[1][i]
                use_long, use_fine = (fl > 0) & (fl <= split), ff >= split
                panel.loglog(fl[use_long], np.sqrt(pl[use_long]) * f, color=COLOR[a], lw=0.8, alpha=0.8)
                panel.loglog(ff[use_fine], np.sqrt(pf[use_fine]) * f, color=COLOR[a], lw=1)
                panel.axhline(density[a] * f, color=INK, lw=1, ls="--", label=f"1–10 Hz level {density[a] * f:.3g} {UNIT[a]}/√Hz")
                for line in lines.get(a, [])[:2]:
                    panel.annotate(f"{line['frequency_hz']:.1f} Hz", (line["frequency_hz"], 1), fontsize=7.5, color=SOFT,
                                   xycoords=("data", "axes fraction"), ha="right", va="top")
                panel.set_title(NAME[a])
                panel.set_xlabel("frequency (Hz)")
                panel.legend(loc="lower left", fontsize=7.5)
            panels[0].set_ylabel(f"amplitude spectral density, one-sided ({UNIT[axes[0]]}/√Hz)")
            self._save(fig, f"psd_{key}", f"{title}: power spectral density (Welch)",
                       "Square root of the one-sided PSD, Hann window, 50 % overlap; long windows below 0.1 Hz, short ones "
                       "above. The fall above 30 Hz is the sensor's 41 Hz low-pass filter.")

    def autocorrelation(self, short, long):
        fig, panels = plt.subplots(2, 2, figsize=(11, 6.5))
        for row, (key, axes, title) in zip(panels, SENSORS):
            for a in axes:
                row[0].plot(short[0] * 1000, short[1][a], color=COLOR[a], label=NAME[a])
                row[1].plot(long[0] / 60, long[1][a], color=COLOR[a], label=NAME[a])
            for panel in row:
                panel.axhline(0, color=MUTED, lw=0.8)
                panel.set_ylabel("autocorrelation (–)")
            row[0].set_title(f"{title}: single samples, 60 s means removed")
            row[1].set_title(f"{title}: 10 s means")
            row[0].legend(loc="upper right")
            row[0].set_xlim(0, 200)
        panels[1][0].set_xlabel("lag (ms)")
        panels[1][1].set_xlabel("lag (min)")
        self._save(fig, "autocorrelation", "Autocorrelation in the steady region",
                   "Left: short-term noise, correlated over a few samples by the low-pass filter (and by vibration). Right: "
                   "slow drift.")

    def correlation(self, matrices):
        fig, panels = plt.subplots(1, len(matrices), figsize=(5.2 * len(matrices), 5))
        for panel, (title, m) in zip(np.atleast_1d(panels), matrices):
            panel.imshow(m, cmap=DIVERGING, vmin=-1, vmax=1)
            panel.set_xticks(range(6), AXES)
            panel.set_yticks(range(6), AXES)
            panel.grid(False)
            for i in range(6):
                for j in range(6):
                    panel.text(j, i, f"{m[i][j]:+.2f}", ha="center", va="center", fontsize=8,
                               color="white" if abs(m[i][j]) > 0.75 else INK)
            panel.set_title(title)
        self._save(fig, "cross_axis_correlation", "Cross-axis correlation (dimensionless)",
                   "Left: noise of single samples. Right: slow changes of the 1 min means; with few independent values, "
                   "large numbers there are common drift, not proof of coupling.")

    def histograms(self, residual):
        fig, panels = plt.subplots(2, 3, figsize=(11, 6.5))
        for panel, a in zip(panels.flat, AXES):
            i = AXES.index(a)
            x = residual[:, i] * FACTOR[a]
            sd = x.std()
            lsb = self.rec.scale[i] * FACTOR[a]
            edges = np.arange(-5 * sd, 5 * sd + lsb, max(lsb, 10 * sd / 120))
            panel.hist(x, edges, density=True, color=COLOR[a], alpha=0.55, lw=0)
            grid = np.linspace(-5 * sd, 5 * sd, 300)
            panel.semilogy(grid, np.exp(-0.5 * (grid / sd) ** 2) / (sd * math.sqrt(2 * math.pi)), color=INK, lw=1.1, ls="--")
            panel.set_ylim(1e-6 / sd, 1 / sd)
            panel.set_title(f"{NAME[a]}, std {sd:.4g} {UNIT[a]}")
            panel.set_xlabel(UNIT[a])
            panel.set_ylabel(f"probability density (1/({UNIT[a]}))")
        self._save(fig, "histograms", "Short-term noise, steady region (60 s means removed), with a normal curve of equal std",
                   "Logarithmic vertical axis: tails that leave the dashed curve are rare disturbances.")

    def vibration(self, t_min, levels, intervals, band):
        fig, panel = plt.subplots(figsize=(10, 3.8))
        for a0, a1 in intervals:
            panel.axvspan(a0, a1, color="#f2f2f2", lw=0, zorder=0)
        for a in AXES[:3]:
            panel.plot(t_min, levels[a], color=COLOR[a], lw=1, label=NAME[a])
        panel.set_ylabel("band RMS (m/s²)")
        panel.set_xlabel("time since first sample (min)")
        panel.legend(loc="upper right", ncols=3)
        self._save(fig, "vibration_band_time", f"Accelerometer RMS in the {band[0]:.1f}–{band[1]:.1f} Hz band (10 s blocks)",
                   "Grey: intervals classified as 'vibration on'.")

    def step_events(self, events, fs):
        shown = [(a, e) for a, items in events.items() for e in items][:4]
        if not shown:
            return
        fig, panels = plt.subplots(1, len(shown), figsize=(3 * len(shown) + 1, 3.8), squeeze=False)
        for panel, (a, e) in zip(panels[0], shown):
            i0, i1 = self.rec.slice(max(0, e["start_s"] - 30), e["start_s"] + e["duration_s"] + 30)
            size = int(round(fs))
            m = (i1 - i0) // size
            y = self.rec.x[i0:i0 + m * size, AXES.index(a)].reshape(m, size).mean(axis=1) * FACTOR[a]
            panel.axvspan(0, e["duration_s"], color="#f2f2f2", lw=0)
            panel.plot(self.rec.t[i0:i0 + m * size:size] + 0.5 - e["start_s"], y, color=COLOR[a], marker="o", ms=2.5, lw=1)
            panel.set_title(f"{NAME[a]}, {e['start_s'] / 60:.1f} min")
            panel.set_xlabel("time from event (s)")
        panels[0][0].set_ylabel(f"1 s mean ({UNIT[shown[0][0]]})")
        self._save(fig, "step_events", "Isolated steps of the static output",
                   "Short two-level offsets of one axis (first four). For gyro X/Y the report compares them with the "
                   "accelerometer to exclude real rotation.")

    def timing(self, rec):
        fig, panels = plt.subplots(1, 2, figsize=(11, 3.9))
        panels[0].hist(np.clip(rec.host_interval_ms, 0, 60), np.arange(0, 60.5, 0.5), color=COLOR["ax"], lw=0)
        panels[0].set_yscale("log")
        panels[0].set_xlabel("interval between FIFO reads on the Pi (ms, clipped at 60)")
        panels[0].set_ylabel("number of reads")
        local = rec.timing["local_rate_10min"]
        panels[1].plot([b["t_mid_min"] for b in local], [b["rate_hz"] for b in local], color=COLOR["ax"], marker="o", ms=4)
        panels[1].axhline(rec.fs, color=INK, lw=1, ls="--", label=f"whole recording {rec.fs:.4f} Hz")
        panels[1].ticklabel_format(useOffset=False)
        panels[1].set_xlabel("time since first sample (min)")
        panels[1].set_ylabel("sample rate, 10 min fits (Hz)")
        panels[1].legend()
        self._save(fig, "timing", "Pi read intervals (left) and sensor clock rate against the Pi clock (right)",
                   "Left: polling behaviour of the Pi, NOT sampling jitter. Right: the sensor oscillator changes slowly, most "
                   "during warm-up.")

    def drift(self, rows, regime, name, title):
        fig, panels = plt.subplots(1, 2, figsize=(11.5, 4.8))
        for panel, key, label in zip(panels, ("attitude_deg_median", "position_3d_m_median"),
                                     ("attitude error (deg)", "position error, 3D (m)")):
            for m, (color, marker) in METHOD_STYLE.items():
                points = [(r["duration_s"], r[key]) for r in rows if r["regime"] == regime and r["method"] == m]
                if points:
                    x, y = zip(*sorted(points))
                    panel.loglog(x, y, color=color, marker=marker, ms=5, lw=1.6, label=METHOD_LABEL[m])
            panel.set_xlabel("integration time (s)")
            panel.set_ylabel(f"median {label}")
        panels[0].legend(loc="upper left", fontsize=7.5)
        self._save(fig, name, title,
                   "Error of pure integration while the sensor does not move (true motion zero). In A–D the board is assumed "
                   "level and gravity nominal, so their position error is dominated by the uncalibrated accelerometer.")
