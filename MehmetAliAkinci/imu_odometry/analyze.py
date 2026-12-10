"""Recompute recorded IMU odometry tests with the new (tilt, default) or also the old (yaw only) algorithm,
with and without ZUPT, and with ZUPT also with each stop correction (see odometry.StopCorrection).
Summary rows give the mean, the median and the min-max range of each test.

    python analyze.py data/*.csv
    python analyze.py data/straight_r1_....csv --acc-std 0.012
    python analyze.py data/*.csv --algorithm both            # old (yaw only) as well, for comparison
    python analyze.py data/*.csv --stop-correction rewind    # the correction drawn in the plots (default both)

Plots need matplotlib; --no-plot runs without it. Console output is Turkish, plot text English.
"""
import argparse
import csv
from dataclasses import fields, replace
import glob
import math
from pathlib import Path
from statistics import mean, median
import sys

from odometry import ALGORITHMS, STOP_CORRECTIONS, Params, calibrate, replay, stop_corrected
from recording import TESTS, calibration_warnings, load, make_truth, sensor_name

BLUE, ORANGE, INK, MUTED, GRID = "#2a78d6", "#eb6834", "#0b0b0b", "#52514e", "#e4e3df"
MODES = ((True, "ZUPT'lu", "with ZUPT", BLUE), (False, "ZUPT'suz", "without ZUPT", ORANGE))
NAMES = {"tilt": ("yeni", "new (tilt)"), "yaw": ("eski", "old (yaw only)"),           # console, plot
         "strapdown": ("strapdown", "strapdown (experimental)")}
CORRECTION_NAMES = {"off": ("nedensel", "causal"), "rewind": ("(a) geri sarma", "(a) rewind"),
                    "debias": ("(b) sabit ivme", "(b) debias"), "both": ("(a)+(b)", "(a)+(b)")}


def speed(state):
    return math.hypot(state.vx, state.vy)


def evaluate(states, truth, algorithm, corrected=None):
    """Errors are None without ground truth; roll and pitch are None for the yaw-only algorithm.

    corrected: {stop correction mode: states}, for the ZUPT runs.
    """
    end = states[-1]
    tilt = algorithm != "yaw"
    stop = {mode: math.hypot(c[-1].cx - truth["x_m"], c[-1].cy - truth["y_m"]) if truth else None
            for mode, c in (corrected or {}).items()}
    return {
        "stop": stop,
        "x": end.x, "y": end.y, "yaw": end.yaw, "end_speed": speed(end),
        "roll": end.roll if tilt else None, "pitch": end.pitch if tilt else None,
        "max_speed": max(map(speed, states)),
        "max_distance": max(math.hypot(s.x, s.y) for s in states),
        "position_error": math.hypot(end.x - truth["x_m"], end.y - truth["y_m"]) if truth else None,
        "yaw_error": end.yaw - truth["yaw_deg"] if truth else None,
    }


def still_intervals(states, start):
    spans = []
    for s in states:
        if s.still and spans and spans[-1][2]:
            spans[-1][1] = s.t - start
        elif s.still:
            spans.append([s.t - start, s.t - start, True])
        elif spans:
            spans[-1][2] = False
    return [(a, b) for a, b, _ in spans]


def measured(truth):
    return bool(truth) and {"x_m", "y_m"} <= set(truth.get("measured", ()))


def check(recording, states, truth):
    """Reasons to distrust this recording."""
    meta, samples = recording.meta, recording.samples
    warnings = calibration_warnings(calibrate(recording.calibration))
    everything = recording.calibration + samples
    if any(max(map(abs, s[1:4])) >= 1.9999 or max(map(abs, s[4:])) >= 250 for s in everything):
        warnings.append("sensör sınırına ulaşılmış (2 g veya 250 derece/s); daha yavaş hareket ettir.")
    gap = max(b.t - a.t for a, b in zip(everything, everything[1:]))
    if gap > 0.05:
        warnings.append(f"veride {gap * 1000:.0f} ms boşluk var.")
    longest = same = 0
    for a, b in zip(everything, everything[1:]):
        same = same + 1 if a[1:] == b[1:] else 0
        longest = max(longest, same)
    if longest >= 20:
        warnings.append("okumalar bir süre hiç değişmemiş; sensör kablosunu kontrol et.")
    if not states[-1].still:
        warnings.append("kayıt, IMU durmadan (veya durduğu algılanmadan) bitmiş.")
    sensor = meta.get("sensor", {})
    if not meta.get("synthetic") and "readback" not in sensor:
        warnings.append("sensör yazmaçları kayıtta yok: ivmeölçer süzgeci ayarlanmadan (9 Aralık 2026 öncesi "
                        "düzenle) yapılmış; yeni kayıtlarla karşılaştırılamaz.")
    warnings += ["sensör ayarı: " + warning for warning in sensor.get("setup_warnings", [])]
    if "who_am_i" in sensor and sensor.get("model") != sensor_name(sensor["who_am_i"]):
        warnings.append(f"JSON'daki sensör adı {sensor.get('model')} ama WHO_AM_I {sensor['who_am_i']}: "
                        f"{sensor_name(sensor['who_am_i'])}.")
    if meta.get("error"):
        warnings.append("kayıt hatayla bitmiş: " + meta["error"])
    if meta.get("i2c_errors"):
        warnings.append(f"{meta['i2c_errors']} I2C okuma hatası.")
    if not truth:
        warnings.append("gerçek bitiş konumu yok; --truth X Y YAW ile ver.")
    elif not {"x_m", "y_m"} <= set(truth.get("measured", ())):
        warnings.append("bitiş konumu ölçülmemiş; hata planlanan (nominal) konuma göre.")
    if "live" in meta:
        live = meta["live"]
        # Recordings made before 2026-12-09 have no "algorithm": they used the yaw-only algorithm.
        fault = meta.get("estimator_fault")      # strapdown: the live state is the last one before it
        valid = [s for s in samples if s.t < fault["t"]] if fault else samples
        end = replay(recording.calibration, valid, Params(**{"algorithm": "yaw", **live["params"]}))[-1]
        if fault:
            warnings.append(f"canlı konum hesabı {fault['t'] - samples[0].t:.1f}. saniyede durmuş: {fault['text']}.")
        if any(abs(getattr(end, k) - live["state"][k]) > 1e-6 for k in ("x", "y", "yaw", "cx", "cy")
               if k in live["state"]):
            warnings.append("yeniden hesap canlı sonuçtan farklı; odometry.py değişmiş olabilir.")
    return warnings


def setup(meta):
    """The sensor set-up of a recording, for the report and for telling set-ups apart."""
    if meta.get("synthetic"):
        return "sentetik"
    sensor = meta.get("sensor", {})
    if "readback" not in sensor:
        name = sensor_name(sensor["who_am_i"]) if "who_am_i" in sensor else "?"
        return f"{name} (WHO_AM_I {sensor.get('who_am_i', '?')}), yazmaçlar kaydedilmemiş"
    return (f"{sensor['model']} (WHO_AM_I {sensor['who_am_i']}), "
            + ", ".join(f"{name} {value}" for name, value in sensor["readback"].items()))


def number(value, format_spec):
    return "-" if value is None else format(value, format_spec)


def summary(columns, formats):
    """(name, cells) of the mean, median and min-max rows; one value list and one format per column.

    The median and the range are there because one bad run (for example a slow turn) can move the mean far.
    """
    return (("ortalama", [format(mean(c), f) for c, f in zip(columns, formats)]),
            ("ortanca", [format(median(c), f) for c, f in zip(columns, formats)]),
            ("min–maks", [f"{min(c):{f}}–{max(c):{f}}" for c, f in zip(columns, formats)]))


def report(recording, runs, results, warnings, start, algorithms, corrected, mode):
    meta, samples = recording.meta, recording.samples
    print(f"\n{recording.path.name}" + ("   [SENTETİK VERİ]" if meta.get("synthetic") else ""))
    duration = samples[-1].t - start
    print(f"  süre {duration:.1f} s, {(len(samples) - 1) / duration:.1f} Hz" + (f", {setup(meta)}" if "sensor" in meta else ""))
    for warning in warnings:
        print("  UYARI:", warning)
    columns = [(algorithm, zupt) for algorithm in algorithms for zupt, *_ in MODES]
    print("  %-26s" % "" + "".join("%15s" % f"{NAMES[a][0]} {label}" for a in algorithms for _, label, _, _ in MODES))
    for key, label, format_spec in (
            ("x", "son x (m)", ".3f"), ("y", "son y (m)", ".3f"), ("yaw", "son yaw (derece)", ".1f"),
            ("position_error", "konum hatası (m)", ".3f"), ("yaw_error", "yaw hatası (derece)", "+.1f"),
            ("roll", "roll değişimi (derece)", "+.2f"), ("pitch", "pitch değişimi (derece)", "+.2f"),
            ("max_distance", "başlangıçtan en uzak (m)", ".3f"),
            ("max_speed", "en yüksek hız (m/s)", ".2f"), ("end_speed", "son hız (m/s)", ".2f")):
        print("  %-26s" % label + "".join("%15s" % number(results[c][key], format_spec) for c in columns))
    for other in STOP_CORRECTIONS[1:]:
        print("  %-26s" % f"konum hatası, {CORRECTION_NAMES[other][0]}"
              + "".join("%15s" % number(results[c]["stop"].get(other), ".3f") for c in columns))
    for algorithm in algorithms:
        spans = still_intervals(runs[algorithm, True], start)
        print(f"  duruyor algılanan, {NAMES[algorithm][0]} (s): "
              + (", ".join(f"{a:.1f}-{b:.1f}" for a, b in spans) or "yok"))
    for algorithm in algorithms:
        if mode == "off":
            break
        jumps = [e for e in corrected[algorithm, mode][1] if math.hypot(e["dx"], e["dy"]) >= 0.001]
        print(f"  durma düzeltmesi {CORRECTION_NAMES[mode][0]}, {NAMES[algorithm][0]}: "
              + (", ".join(f"{e['t'] - start:.1f} s'de {math.hypot(e['dx'], e['dy']):.3f} m "
                           f"(sessiz aralık {e['quiet_start'] - start:.1f} s'de başladı, hız {e['end_speed']:.2f} m/s)"
                           for e in jumps) or "1 mm'den büyük sıçrama yok"))


def markdown(rows):
    """Results table in the column order of README.md, then the mean, median and range of the absolute errors
    of each test and algorithm."""
    print("\n| Test | Tekrar | Algoritma | Ölçülen x / y / yaw | Tahmin x / y / yaw | Konum hatası ZUPT'lu (m) "
          "| Konum hatası ZUPT'suz (m) | Yaw hatası ZUPT'lu (°) | Yaw hatası ZUPT'suz (°) |")
    print("|---|---|---|---|---|---|---|---|---|")
    groups = {}
    for test, run, truth, algorithm, results in rows:
        on, off = results[algorithm, True], results[algorithm, False]
        errors = (on["position_error"], off["position_error"], on["yaw_error"], off["yaw_error"])
        groups.setdefault((test, algorithm), []).append(errors)
        measured = "{x_m:.2f} / {y_m:.2f} / {yaw_deg:.0f}".format(**truth) if truth else "-"
        print(f"| {test} | {run} | {NAMES[algorithm][0]} | {measured} | {on['x']:.2f} / {on['y']:.2f} / {on['yaw']:.0f} | "
              + " | ".join(number(e, s) for e, s in zip(errors, (".3f", ".3f", "+.1f", "+.1f"))) + " |")
    for (test, algorithm), errors in groups.items():
        errors = [e for e in errors if e[0] is not None]
        if len(errors) > 1:
            columns = [[abs(e) for e in column] for column in zip(*errors)]
            for name, cells in summary(columns, (".3f", ".3f", ".1f", ".1f")):
                label = f"{name} mutlak" + (f", n={len(errors)}" if name == "ortalama" else "")
                print(f"| **{test}** | {label} | {NAMES[algorithm][0]} | | | " + " | ".join(cells) + " |")


def stop_table(rows):
    """Old (causal) against the stop corrections, recordings with a measured end position only.

    rows: (test, name, truth, algorithm, results, sensor set-up), in table order. Summary rows per test, and
    for all tests together when there are several: mean always, median and min-max range from two runs on.
    """
    rows = [row for row in rows if measured(row[2])]
    if not rows:
        print("\nDurma düzeltmesi tablosu: ölçülmüş bitiş konumu olan kayıt yok.")
        return
    print("\nDurma düzeltmesi, konum hatası ZUPT'lu (m); yalnız bitişi ölçülmüş kayıtlar:\n")
    print("| Kayıt | Algoritma | Ölçülen x / y | " + " | ".join(CORRECTION_NAMES[m][0] for m in STOP_CORRECTIONS) + " |")
    print("|---|---|---|" + "---|" * len(STOP_CORRECTIONS))
    groups = {}
    tests = list(dict.fromkeys(row[0] for row in rows))
    for test, name, truth, algorithm, results, sensor_setup in rows:
        errors = [results[algorithm, True]["stop"][m] for m in STOP_CORRECTIONS]
        for group in [test] + (["hepsi"] if len(tests) > 1 else []):
            groups.setdefault((group, algorithm, sensor_setup), []).append(errors)
        print(f"| {name} | {NAMES[algorithm][0]} | {truth['x_m']:.3f} / {truth['y_m']:.3f} | "
              + " | ".join(f"{e:.3f}" for e in errors) + " |")
    several = len({sensor_setup for _, _, sensor_setup in groups}) > 1
    order = tests + ["hepsi"]
    for group, algorithm, sensor_setup in sorted(groups, key=lambda k: (order.index(k[0]), ALGORITHMS.index(k[1]))):
        errors = groups[group, algorithm, sensor_setup]
        for name, cells in summary(list(zip(*errors)), [".3f"] * len(STOP_CORRECTIONS)):
            if name != "ortalama" and len(errors) < 2:
                continue
            label = f"{group}, {name}" + (f", n={len(errors)}" if name == "ortalama" else "")
            label += f", {sensor_setup}" if several else ""
            print(f"| **{label}** | {NAMES[algorithm][0]} | | " + " | ".join(cells) + " |")
    if several:
        print("\nÖzetler sensör ayarına göre ayrı: farklı ayarla yapılan kayıtlar karşılaştırılamaz.")


def plot(recording, runs, results, truth, start, path, plt, algorithms, corrected, mode):
    """The first algorithm in detail; the others only as errors in the title."""
    plt.rcParams.update({
        "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED,
        "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
        "axes.axisbelow": True, "legend.frameon": False, "lines.linewidth": 2})
    shown = algorithms[0]
    fig = plt.figure(figsize=(11, 9), constrained_layout=True)
    grid = fig.add_gridspec(11, 2, width_ratios=(1, 1.5))
    top, bottom = fig.add_subplot(grid[:6, 0]), fig.add_subplot(grid[6:, 0])
    speed_ax = fig.add_subplot(grid[:3, 1])
    yaw_ax = fig.add_subplot(grid[3:6, 1], sharex=speed_ax)
    tilt_ax = fig.add_subplot(grid[6:9, 1], sharex=speed_ax)
    still_ax = fig.add_subplot(grid[9:, 1], sharex=speed_ax)

    for ax, title, modes in ((top, "Path, with ZUPT", MODES[:1]), (bottom, "Path, with and without ZUPT", MODES)):
        xs, ys = [0.0], [0.0]
        for zupt, _, _, color in reversed(modes):
            x, y = [s.x for s in runs[shown, zupt]], [s.y for s in runs[shown, zupt]]
            ax.plot(x, y, color=color, label="causal" if ax is top and mode != "off" else None)
            ax.plot(x[-1], y[-1], "o", color=color, markersize=8, markeredgecolor="white")
            xs += x
            ys += y
        if ax is top and mode != "off":
            # Same run as the blue line; the dashed style marks the stop correction.
            x, y = [s.cx for s in corrected], [s.cy for s in corrected]
            ax.plot(x, y, color=BLUE, linestyle="--", linewidth=1.5, label=f"stop correction {CORRECTION_NAMES[mode][1]}")
            ax.plot(x[-1], y[-1], "o", color=BLUE, markersize=8, markerfacecolor="white")
            xs += x
            ys += y
        ax.plot(0, 0, "s", color=MUTED, markersize=6, label="start")
        if truth:
            ax.plot(truth["x_m"], truth["y_m"], "x", color=INK, markersize=9, markeredgewidth=2, label="true end")
            xs.append(truth["x_m"])
            ys.append(truth["y_m"])
        # Square panel, at least 20 cm wide, so millimetres of noise do not fill it.
        half = max(0.1, 0.58 * max(max(xs) - min(xs), max(ys) - min(ys)))
        for limits, values in ((ax.set_xlim, xs), (ax.set_ylim, ys)):
            middle = (max(values) + min(values)) / 2
            limits(middle - half, middle + half)
        ax.set(title=title, xlabel="x, forward (m)", ylabel="y, left (m)", aspect="equal")
    top.legend(loc="best")

    t = [s.t - start for s in runs[shown, True]]
    for zupt, _, label, color in reversed(MODES):
        speed_ax.plot(t, [speed(s) for s in runs[shown, zupt]], color=color, label=label)
        yaw_ax.plot(t, [s.yaw for s in runs[shown, zupt]], color=color)
    if truth:
        yaw_ax.axhline(truth["yaw_deg"], color=INK, linestyle="--", linewidth=1, label="true end")
        yaw_ax.legend(loc="best")
    handles, labels = speed_ax.get_legend_handles_labels()
    speed_ax.legend(handles[::-1], labels[::-1], loc="best")
    if shown == "tilt":
        # Same run as the blue lines, so the same color; line style and end labels tell roll from pitch.
        for key, style in (("roll", "-"), ("pitch", "--")):
            values = [getattr(s, key) for s in runs[shown, True]]
            tilt_ax.plot(t, values, color=BLUE, linestyle=style)
            tilt_ax.annotate(key, (t[-1], values[-1]), xytext=(4, 0), textcoords="offset points",
                             va="center", color=INK)
        tilt_ax.set(title="Tilt change since calibration, with ZUPT (deg)")
    else:
        tilt_ax.text(0.5, 0.5, "the yaw-only algorithm does not estimate tilt", transform=tilt_ax.transAxes,
                     ha="center", va="center", color=MUTED)
        tilt_ax.set(title="Tilt change (deg)", yticks=())
    still_ax.fill_between(t, [int(s.still) for s in runs[shown, True]], step="post", color=MUTED, linewidth=0)
    speed_ax.set(title="Speed (m/s)")
    yaw_ax.set(title="Yaw (deg)")
    still_ax.set(title="Stationary flag", ylim=(0, 1.1), yticks=(0, 1), yticklabels=("moving", "still"),
                 xlabel="Time since start (s)")
    for ax in (speed_ax, yaw_ax, tilt_ax):
        ax.tick_params(labelbottom=False)

    title = f"{recording.path.stem}: {NAMES[shown][1]} algorithm"
    title += "  -  SYNTHETIC DATA" if recording.meta.get("synthetic") else ""
    if truth:
        for algorithm in algorithms:
            title += f"\nFinal position error, {NAMES[algorithm][1]}: " + ", ".join(
                f"{results[algorithm, zupt]['position_error']:.3f} m {label}" for zupt, _, label, _ in MODES)
            if mode != "off":
                title += f", {results[algorithm, True]['stop'][mode]:.3f} m with stop correction {CORRECTION_NAMES[mode][1]}"
    fig.suptitle(title, x=0.01, ha="left", fontsize=11)
    fig.savefig(path, dpi=150)


def analyze(path, params, truth, algorithms=ALGORITHMS):
    """corrected[algorithm, mode]: (states, jumps) of the ZUPT run with each stop correction."""
    recording = load(path)
    runs = {(a, zupt): replay(recording.calibration, recording.samples, replace(params, algorithm=a, zupt=zupt))
            for a in algorithms for zupt, *_ in MODES}
    truth = truth or recording.meta.get("truth")
    start_t = recording.calibration[-1].t
    corrected = {(a, m): stop_corrected(runs[a, True], m, params.window, start_t)
                 for a in algorithms for m in STOP_CORRECTIONS}
    results = {(a, zupt): evaluate(states, truth, a, {m: corrected[a, m][0] for m in STOP_CORRECTIONS} if zupt else None)
               for (a, zupt), states in runs.items()}
    return recording, runs, results, truth, corrected


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")     # old Windows code pages
    parser = argparse.ArgumentParser(
        description="Kayıtları yeni (eğimli) algoritmayla, istenirse eski (yalnız yaw) ile de, ZUPT'lu ve ZUPT'suz "
                    "yeniden hesaplar.")
    parser.add_argument("files", nargs="+", help="kayıt CSV dosyaları, örneğin data/*.csv")
    parser.add_argument("--algorithm", choices=ALGORITHMS + ("both", "all"), default=Params().algorithm,
                        help="tilt: yeni (varsayılan); yaw: eski; both: ikisi, karşılaştırma için; "
                             "strapdown: deneysel; all: üçü")
    for field in fields(Params):
        if field.name == "stop_correction":
            parser.add_argument("--stop-correction", choices=STOP_CORRECTIONS, default=field.default,
                                help=f"grafikte ve sıçrama listesinde gösterilen durma düzeltmesi (varsayılan "
                                     f"{field.default}); tablolarda hepsi var")
        elif field.name in ("accel_bias_g", "accel_scale"):
            parser.add_argument("--" + field.name.replace("_", "-"), type=float, nargs=3, default=field.default)
        elif field.name not in ("zupt", "algorithm"):
            parser.add_argument("--" + field.name.replace("_", "-"), type=field.type, default=field.default,
                                help=f"varsayılan {field.default}")
    parser.add_argument("--truth", type=float, nargs=3, metavar=("X", "Y", "YAW"), help="ölçülen bitiş: m m derece")
    parser.add_argument("--out", help="grafik klasörü (varsayılan: CSV'nin yanı)")
    parser.add_argument("--no-plot", action="store_true")
    parser.add_argument("--show", action="store_true", help="grafikleri ekranda da göster")
    args = parser.parse_args(argv)
    # PowerShell does not expand *.csv.
    files = [f for pattern in args.files for f in (sorted(glob.glob(pattern)) or [pattern])]
    if args.truth and len(files) > 1:
        parser.error("--truth yalnız tek dosyayla kullanılır")
    if args.window < 2:
        parser.error("--window en az 2 olmalı")
    params = Params(**{f.name: getattr(args, f.name) for f in fields(Params) if f.name not in ("zupt", "algorithm")})
    algorithms = {"both": ("tilt", "yaw"), "all": ALGORITHMS}.get(args.algorithm, (args.algorithm,))
    truth = make_truth(args.truth, ("x_m", "y_m", "yaw_deg")) if args.truth else None

    plt = None
    if not args.no_plot:
        try:
            import matplotlib
        except ImportError:
            sys.exit("matplotlib yok: python -m pip install matplotlib   (veya --no-plot kullan)")
        if not args.show:
            matplotlib.use("Agg")
        import matplotlib.pyplot as plt

    rows, stop_rows, failed, setups = [], [], False, {}
    for file in files:
        try:
            recording, runs, results, run_truth, corrected = analyze(file, params, truth, algorithms)
        except (OSError, ValueError, csv.Error) as error:
            print(f"\nHATA: {file}: {error}")
            failed = True
            continue
        start = recording.samples[0].t
        setups.setdefault(setup(recording.meta), []).append(recording.path.name)
        report(recording, runs, results, check(recording, runs[algorithms[0], True], run_truth), start, algorithms,
               corrected, params.stop_correction)
        rows += [(recording.meta.get("test", recording.path.stem), recording.meta.get("run", "-"), run_truth, a, results)
                 for a in algorithms]
        stop_rows += [(recording.meta.get("test", recording.path.stem), recording.path.stem, run_truth, a, results,
                       setup(recording.meta)) for a in algorithms]
        if plt:
            folder = Path(args.out) if args.out else recording.path.parent
            folder.mkdir(parents=True, exist_ok=True)
            image = folder / (recording.path.stem + ".png")
            plot(recording, runs, results, run_truth, start, image, plt, algorithms,
                 corrected[algorithms[0], params.stop_correction][0], params.stop_correction)
            if not args.show:
                plt.close("all")
            print("  grafik:", image)
    if len(setups) > 1:
        print("\nUYARI: kayıtlar farklı sensör ayarlarıyla yapılmış; sonuçları birlikte karşılaştırma:")
        for description, names in setups.items():
            print(f"  {description}: {', '.join(names)}")
    if rows:
        order = list(TESTS)      # the order of the README table

        def place(test):
            return order.index(test) if test in order else len(order), test

        rows.sort(key=lambda row: (place(row[0]), str(row[1]), ALGORITHMS.index(row[3])))
        stop_rows.sort(key=lambda row: (place(row[0]), row[1], ALGORITHMS.index(row[3])))
        markdown(rows)
        stop_table(stop_rows)
    if plt and args.show:
        plt.show()
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
