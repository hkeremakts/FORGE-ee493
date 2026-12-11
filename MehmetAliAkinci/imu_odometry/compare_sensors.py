"""Offline comparison of the MPU6500 and the LIS2DW12 of one recording (record_sensors.py). On the PC; needs numpy.

    python compare_sensors.py data/raw/titresim_20261211_203000
    python compare_sensors.py RECORDING --mpu-profile profiles/MPU-A.json --lis-profile profiles/LIS-A.json

Writes next to the recording, into RECORDING/karsilastirma/ (--out to change):
    rapor.md, ozet.json        tables and limits of what they mean, Turkish
    axes.png                   ax, ay, az and |a| of each sensor, raw and calibrated
    difference.png             LIS - MPU after the axis transform and the time alignment, 0 to --band Hz
    spectrum.png               spectra from each sensor's own samples, not resampled
    yeniden_orneklenmis.csv    the only resampled data: LIS interpolated at the MPU's times, both low-passed

The recording itself is only read. Neither sensor is the truth: a difference says that they disagree, not which one
is wrong. A profile is used only if it is named here and belongs to the recorded sensor.
"""
import argparse
import csv
import json
import math
from pathlib import Path
import sys

import numpy as np

import accel_profile
from odometry import Params
import raw_recording

NAMES = {"mpu": "MPU6500", "lis": "LIS2DW12"}
BLUE, ORANGE, INK, MUTED, GRID = "#2a78d6", "#eb6834", "#0b0b0b", "#52514e", "#e4e3df"      # as analyze.py
COLORS = {"mpu": BLUE, "lis": ORANGE}
BIN_S, MIN_STILL_S, SAME_POSE_G = 0.5, 2.0, 0.010
GAP_PERIODS = 2.5                # a longer step between two samples is a gap
KERNEL_S = 0.2                   # length of the common low-pass
MAX_LAG_S, LAG_STEP_S = 0.1, 0.002
MIN_MOVING_S, MOVING_G, MIN_CORRELATION = 2.0, 0.020, 0.7
BANDS = ((1, 5), (5, 10), (10, 20), (20, 40))


class Sensor:
    """One sensor as arrays in the MPU's axes: t in s from the start of the recording, raw and calibrated in g."""

    def __init__(self, data, t0_ns, axes, profile):
        self.name, self.data = data.name, data
        to_mpu = accel_profile.axis_map(axes)
        self.t = (np.array(data.times_ns, dtype=np.int64) - t0_ns) / 1e9
        self.raw = np.array([to_mpu(v) for v in data.acc_g])
        self.cal = None
        if profile is not None:
            correct = accel_profile.corrector(profile)           # in the sensor's own axes, before the transform
            self.cal = np.array([to_mpu(correct(v)) for v in data.acc_g])
        self.best = self.raw if self.cal is None else self.cal
        self.gyro = None if data.gyro_dps is None else np.array(data.gyro_dps)
        self.rate = data.timing["rate_hz"] or data.description["nominal_rate_hz"]
        self.gaps = np.flatnonzero(np.diff(self.t) > GAP_PERIODS / self.rate) + 1
        cuts = sorted({0, len(self.t), *self.gaps.tolist(), *data.breaks})
        self.parts = list(zip(cuts, cuts[1:]))                   # index ranges without a gap inside
        self.usable_hz = min(0.45 * self.rate, data.description.get("accel_bandwidth_hz") or math.inf)

    def facts(self):
        d, steps, counters = self.data.description, np.diff(self.t), self.data.entry.get("counters", {})
        reason = self.data.columns.index("discontinuity") if "discontinuity" in self.data.columns else None
        return {
            "id": self.data.id, "model": d["model"], "who_am_i": d["who_am_i"], "samples": len(self.t),
            "duration_s": float(self.t[-1] - self.t[0]), "nominal_rate_hz": d["nominal_rate_hz"],
            "measured_rate_hz": self.rate,
            "gaps": [{"at_s": round(float(self.t[i - 1]), 3), "length_ms": round(float(steps[i - 1]) * 1e3, 1)}
                     for i in self.gaps],
            "longest_step_ms": float(steps.max() * 1e3) if len(steps) else None,
            "discontinuities": [self.data.rows[i][reason] for i in self.data.breaks],
            "saturated_samples": len(self.data.saturated), "read_errors": counters.get("read_errors"),
            "lost": counters.get("lost"), "range_g": d["range_g"], "bandwidth_hz": d.get("accel_bandwidth_hz"),
            "filter_delay_ms": d.get("accel_delay_ms"), "time_source": d["time_source"],
            "time_half_width_ms": self.data.timing["half_width_ms"], "file_problems": self.data.problems}


# ---- still segments
def still_segments(sensors):
    """[(start, end)] in s where every sensor that has data is quiet and the pose does not change."""
    params = Params()
    end = max(s.t[-1] for s in sensors)
    segments, start, reference = [], None, {}
    count = int(end / BIN_S) + 1
    for k in range(count):
        means, quiet = {}, True
        for s in sensors:
            i, j = np.searchsorted(s.t, (k * BIN_S, (k + 1) * BIN_S))
            if i == j:
                continue                                         # no data: this sensor is not asked
            quiet = quiet and j - i >= 0.5 * BIN_S * s.rate and s.raw[i:j].std(axis=0).max() <= params.acc_std and (
                s.gyro is None or s.gyro[i:j].std(axis=0).max() <= params.gyro_std)
            means[s.name] = s.raw[i:j].mean(axis=0)
        quiet = quiet and bool(means)
        same = all(np.abs(means[n] - reference[n]).max() < SAME_POSE_G for n in means if n in reference)
        if start is not None and not (quiet and same):
            segments.append((start, k * BIN_S))
            start = None
        if quiet and start is None:
            start, reference = k * BIN_S, means
    if start is not None:
        segments.append((start, count * BIN_S))
    # The outer bins may contain the end of a movement and are left out.
    return [(a + BIN_S, b - BIN_S) for a, b in segments if b - a >= MIN_STILL_S + 2 * BIN_S]


def still_table(sensors, segments):
    rows = []
    for a, b in segments:
        row = {"start_s": a, "end_s": b, "sensors": {}}
        for s in sensors:
            i, j = np.searchsorted(s.t, (a, b))
            if j - i < 10:
                continue
            entry = {"samples": int(j - i)}
            for kind, values in (("raw", s.raw), ("calibrated", s.cal)):
                if values is not None:
                    mean = values[i:j].mean(axis=0)
                    entry[kind] = {"mean_g": mean.tolist(), "std_g": values[i:j].std(axis=0, ddof=1).tolist(),
                                   "norm_of_mean_g": float(np.linalg.norm(mean))}
            row["sensors"][s.name] = entry
        if len(row["sensors"]) == 2:
            for kind in ("raw", "calibrated"):
                pair = [row["sensors"][n].get(kind) for n in ("mpu", "lis")]
                if all(pair):
                    m, l = (np.array(p["mean_g"]) for p in pair)
                    cos = m @ l / np.linalg.norm(m) / np.linalg.norm(l)
                    row[f"{kind}_lis_minus_mpu_g"] = (l - m).tolist()
                    row[f"{kind}_angle_deg"] = math.degrees(math.acos(min(1.0, max(-1.0, cos))))
        rows.append(row)
    return rows


# ---- comparison in a common band
def low_pass(sensor, band_hz):
    """The sensor's samples through a windowed-sinc low-pass of KERNEL_S, at its own times; NaN next to gaps."""
    half = max(1, round(KERNEL_S / 2 * sensor.rate))
    lag = np.arange(-half, half + 1) / sensor.rate
    kernel = np.sinc(2 * band_hz * lag) * np.hamming(2 * half + 1)
    kernel /= kernel.sum()
    out = np.full_like(sensor.best, np.nan)
    for a, b in sensor.parts:
        if b - a > 2 * half:
            for axis in range(3):
                out[a + half:b - half, axis] = np.convolve(sensor.best[a:b, axis], kernel, "valid")
    return out


def interpolate(sensor, values, t):
    """Cubic interpolation at the times t; NaN where one of the four neighbours is missing or behind a gap."""
    out = np.full((len(t), 3), np.nan)
    part = np.zeros(len(sensor.t), dtype=int)
    for number, (a, b) in enumerate(sensor.parts):
        part[a:b] = number
    k = np.searchsorted(sensor.t, t) - 1
    good = (k >= 1) & (k < len(sensor.t) - 2)
    good[good] = part[k[good] - 1] == part[k[good] + 2]
    k, x = k[good], t[good]
    total = np.zeros((len(k), 3))
    for i in range(-1, 3):
        weight = np.ones(len(k))
        for j in range(-1, 3):
            if j != i:
                weight *= (x - sensor.t[k + j]) / (sensor.t[k + i] - sensor.t[k + j])
        total += weight[:, None] * values[k + i]
    out[good] = total
    return out


def moving_mask(sensor):
    """Samples around which the acceleration varies by more than MOVING_G (RMS over half a second)."""
    half = max(1, round(0.25 * sensor.rate))
    box = np.ones(2 * half + 1) / (2 * half + 1)
    mask = np.zeros(len(sensor.t), dtype=bool)
    for a, b in sensor.parts:
        if b - a > 4 * half:
            power = sum(np.convolve(v ** 2, box, "valid") - np.convolve(v, box, "valid") ** 2 for v in sensor.raw[a:b].T)
            mask[a + half:b - half] = power > MOVING_G ** 2
    return mask


def spans(sensor, mask):
    edges = np.flatnonzero(np.diff(np.concatenate(([0], mask.astype(int), [0]))))
    return [(float(sensor.t[a]), float(sensor.t[b - 1])) for a, b in zip(edges[::2], edges[1::2])]


def align(mpu, lis, mpu_lp, lis_lp):
    """Time shift found from the movement itself: {"lag_ms", "correlation", "why"}; lag_ms > 0: the MPU shows it later.

    It is the difference of everything that delays the two (filters, read-out, the estimated times), not a delay of
    one sensor. lag_ms is None without enough movement or without a clear maximum.
    """
    use = np.flatnonzero(moving_mask(mpu) & np.isfinite(mpu_lp).all(axis=1))[:20000]
    if len(use) < MIN_MOVING_S * mpu.rate:
        return {"lag_ms": None, "correlation": None,
                "why": f"hareketli bölüm {len(use) / mpu.rate:.1f} s, en az {MIN_MOVING_S:.0f} s gerekli"}

    def correlation(lag):
        other = interpolate(lis, lis_lp, mpu.t[use] - lag)
        ok = np.isfinite(other).all(axis=1)
        if ok.sum() < MIN_MOVING_S * mpu.rate:
            return -1.0
        a, b = mpu_lp[use][ok], other[ok]
        a, b = a - a.mean(axis=0), b - b.mean(axis=0)
        return float((a * b).sum() / math.sqrt((a * a).sum() * (b * b).sum()))

    steps = round(MAX_LAG_S / LAG_STEP_S)
    lags = np.arange(-steps, steps + 1) * LAG_STEP_S
    values = np.array([correlation(lag) for lag in lags])
    k = int(values.argmax())
    if values[k] < MIN_CORRELATION:
        return {"lag_ms": None, "correlation": float(values[k]),
                "why": "iki sensör aynı hareketi göstermiyor (eksen dönüşümü, gevşek montaj ya da veri kaybı)"}
    if k in (0, len(lags) - 1):
        return {"lag_ms": None, "correlation": float(values[k]), "why": "en iyi eşleşme arama aralığının ucunda"}
    below, top, above = values[k - 1:k + 2]
    shift = 0.5 * (below - above) / (below - 2 * top + above)        # parabola through the three best
    return {"lag_ms": float(lags[k] + LAG_STEP_S * shift) * 1e3, "correlation": float(top), "why": None}


# ---- vibration
def spectrum(sensor, parts_s):
    """Welch spectrum summed over the axes (frequencies, g^2/Hz) of the sensor's own samples in the time spans."""
    size = int(2 * sensor.rate)
    window = np.hanning(size)
    total, count = 0.0, 0
    for a, b in sensor.parts:
        for start, end in parts_s:
            i, j = max(a, np.searchsorted(sensor.t, start)), min(b, np.searchsorted(sensor.t, end))
            for k in range(i, j - size + 1, size // 2):
                block = sensor.best[k:k + size]
                block = (block - block.mean(axis=0)) * window[:, None]
                total = total + (np.abs(np.fft.rfft(block, axis=0)) ** 2).sum(axis=1)
                count += 1
    if not count:
        return None
    return np.fft.rfftfreq(size, 1 / sensor.rate), 2 * total / count / (sensor.rate * (window ** 2).sum())


def band_rms(spectra, limit_hz):
    """RMS in g per band, only for bands that both sensors can measure."""
    return {f"{low}-{high} Hz": {name: float(math.sqrt(p[(f >= low) & (f < high)].sum() * (f[1] - f[0])))
                                 for name, (f, p) in spectra.items()}
            for low, high in BANDS if high <= limit_hz}


# ---- everything together
def compare(folder, profiles=None, lis_axes=None, band_hz=20.0):
    """(summary for JSON, arrays for the plots and the resampled file)."""
    meta, data, events = raw_recording.load(folder)
    if not data:
        raise ValueError("kayıtta hiçbir sensörün örneği yok")
    synthetic, profiles = bool(meta["synthetic"]), profiles or {}
    for name, profile in profiles.items():
        if name not in data:
            raise ValueError(f"{NAMES[name]} bu kayıtta yok ama profili verildi")
        if bool(profile.get("synthetic")) != synthetic:
            raise ValueError("sentetik profil gerçek kayda (ya da tersi) uygulanamaz")
        accel_profile.check(profile, data[name].description, data[name].id)
    axes = {"mpu": accel_profile.IDENTITY,
            "lis": accel_profile.parse_axes(lis_axes or (meta.get("axes") or {}).get("lis") or accel_profile.IDENTITY)}
    t0 = min(d.times_ns[0] for d in data.values())
    sensors = [Sensor(data[n], t0, axes[n], profiles.get(n)) for n in ("mpu", "lis") if n in data]
    segments = still_segments(sensors)
    out = {
        "recording": meta["name"], "synthetic": synthetic, "recorded_local": meta["started_local"],
        "complete": meta["complete"], "note": meta.get("note", ""), "lis_axes": list(axes["lis"]),
        "profiles": {n: {"file": p.get("file"), "sha256": p.get("sha256"), "check": (p.get("validation") or {}).get("status")}
                     for n, p in profiles.items()},
        "sensors": {s.name: s.facts() for s in sensors}, "missing": [n for n in ("mpu", "lis") if n not in data],
        "markers": [{"at_s": (e["t_ns"] - t0) / 1e9, "label": e.get("label")} for e in events if e["what"] == "marker"],
        "still": still_table(sensors, segments), "band_hz": band_hz}
    arrays = {"sensors": sensors, "segments": segments, "spectra": {}}

    limit = min(s.usable_hz for s in sensors)
    out["vibration"] = {"compared_up_to_hz": limit}
    moving = moving_mask(sensors[0])                             # of the MPU if there is one
    for kind, parts_s in (("still", segments), ("moving", spans(sensors[0], moving))):
        spectra = {s.name: spectrum(s, parts_s) for s in sensors}
        if all(value is not None for value in spectra.values()):
            arrays["spectra"][kind] = spectra
            out["vibration"][kind] = band_rms(spectra, limit)

    if len(sensors) == 2:
        if not 1 <= band_hz <= limit:
            raise ValueError(f"--band {band_hz:g} Hz: 1 ile iki sensörün ortak sınırı {limit:.0f} Hz arasında olmalı")
        mpu, lis = sensors
        mpu_lp, lis_lp = low_pass(mpu, band_hz), low_pass(lis, band_hz)
        lag = align(mpu, lis, mpu_lp, lis_lp)
        lis_at_mpu = interpolate(lis, lis_lp, mpu.t - (lag["lag_ms"] or 0) / 1e3)
        difference = lis_at_mpu - mpu_lp
        ok = np.isfinite(difference).all(axis=1)
        still = np.zeros(len(mpu.t), dtype=bool)
        for a, b in segments:
            still |= (mpu.t >= a) & (mpu.t <= b)
        out["alignment"], out["difference"] = lag, {}
        for kind, mask in (("still", ok & still), ("moving", ok & moving), ("all", ok)):
            if mask.sum() > 10:
                part = difference[mask]
                out["difference"][kind] = {
                    "samples": int(mask.sum()), "mean_g": part.mean(axis=0).tolist(), "std_g": part.std(axis=0).tolist(),
                    "rms_g": np.sqrt((part ** 2).mean(axis=0)).tolist()}
        out["not_compared_s"] = float((~ok).sum() / mpu.rate)
        arrays.update(mpu_lp=mpu_lp, lis_at_mpu=lis_at_mpu, difference=difference)
    out["warnings"] = find_warnings(out)
    return out, arrays


def find_warnings(out):
    found = []
    if not out["complete"]:
        found.append("Kayıt düzgün kapanmamış; son saniyeler eksik olabilir.")
    for name in out["missing"]:
        found.append(f"{NAMES[name]} verisi yok; karşılaştırma yapılmadı, yerine bir şey konmadı.")
    for name, s in out["sensors"].items():
        if s["gaps"] or s["discontinuities"]:
            reasons = ", ".join(sorted(set(s["discontinuities"]))) or "-"
            found.append(f"{NAMES[name]}: {len(s['gaps'])} zaman boşluğu, {len(s['discontinuities'])} kopma ({reasons}). "
                         "Boşluklar doldurulmadı.")
        if s["saturated_samples"]:
            found.append(f"{NAMES[name]}: {s['saturated_samples']} örnek ölçüm sınırında; gerçek değer daha büyük olabilir.")
        if name not in out["profiles"]:
            found.append(f"{NAMES[name]}: kalibrasyon profili verilmedi, yalnız ham değerler var.")
    angles = [row["raw_angle_deg"] for row in out["still"] if "raw_angle_deg" in row]
    if angles and max(angles) > 10:
        found.append(f"Sabit bölümde iki sensörün yerçekimi yönü {max(angles):.0f}° ayrı: eksen dönüşümü (--lis-axes) "
                     "yanlış ya da kartlar paralel değil. Fark değerleri bu hâliyle anlamsız.")
    if "alignment" in out and out["alignment"]["lag_ms"] is None:
        found.append(f"Zaman farkı hesaplanamadı ({out['alignment']['why']}); 0 ms alındı.")
    return found


# ---- output
def number(value, form="{:.1f}"):
    return "bilinmiyor" if value is None else form.format(value)


def mg(values, form="{:+.1f}"):
    return " / ".join(form.format(v * 1e3) for v in values)


def report(out):
    names = list(out["sensors"])
    rule = "|---" * (len(names) + 1) + "|"
    lines = [f"# MPU6500 – LIS2DW12 karşılaştırması: {out['recording']}", ""]
    if out["synthetic"]:
        lines += ["> **SENTETİK VERİ.** Bu çıktı benzetimdir; gerçek sensörler hakkında hiçbir şey söylemez.", ""]
    lines += [f"Kayıt: {out['recorded_local']}. Eksenler MPU kartının eksenleridir. LIS dönüşümü (kullanıcı beyanı): "
              f"`{','.join(out['lis_axes'])}`. Not: {out['note'] or '-'}", "", "## Uyarılar", ""]
    lines += [f"- {w}" for w in out["warnings"] or ["Yok."]]

    lines += ["", "## Kayıt kalitesi", "", "| | " + " | ".join(NAMES[n] for n in names) + " |", rule]
    for title, f in (
            ("Sensör etiketi", lambda s: s["id"] or "-"),
            ("Örnek / süre", lambda s: f"{s['samples']} / {s['duration_s']:.1f} s"),
            ("Örnekleme hızı: ayar / ölçülen", lambda s: f"{s['nominal_rate_hz']:g} / {s['measured_rate_hz']:.2f} Hz"),
            ("En uzun adım", lambda s: number(s["longest_step_ms"]) + " ms"),
            ("Zaman boşluğu / kopma", lambda s: f"{len(s['gaps'])} / {len(s['discontinuities'])}"),
            ("Doygun örnek", lambda s: s["saturated_samples"]),
            ("Okuma hatası / bağlantı kaybı", lambda s: f"{number(s['read_errors'], '{}')} / {number(s['lost'], '{}')}"),
            ("Ölçüm aralığı", lambda s: f"±{s['range_g']} g"),
            ("Bant genişliği", lambda s: number(s["bandwidth_hz"], "{:g} Hz")),
            ("Filtre gecikmesi (veri sayfası)", lambda s: number(s["filter_delay_ms"], "{:g} ms")),
            ("Örnek zamanı sınırı (FIFO sayımından, filtre gecikmesi hariç)", lambda s: "-" if s["time_half_width_ms"] is None else
             f"±{s['time_half_width_ms']:.1f} ms")):
        lines.append(f"| {title} | " + " | ".join(str(f(out["sensors"][n])) for n in names) + " |")
    lines += ["", "Zamanlar Pi'nin okuma saatidir, sensörün örnekleme anı değildir:"]
    lines += [f"- {NAMES[n]}: {out['sensors'][n]['time_source']}" for n in names]

    lines += ["", "## Sabit bölümler (mg, x / y / z)", ""]
    if out["still"]:
        lines += ["| Süre (s) | Sensör | Değer | Ortalama | Std | Ortalamanın büyüklüğü |", "|---|---|---|---|---|---|"]
        for row in out["still"]:
            for n, entry in row["sensors"].items():
                for kind, word in (("raw", "ham"), ("calibrated", "kalibreli")):
                    if kind in entry:
                        e = entry[kind]
                        lines.append(f"| {row['start_s']:.1f}–{row['end_s']:.1f} | {NAMES[n]} | {word} | {mg(e['mean_g'])} | "
                                     f"{mg(e['std_g'], '{:.2f}')} | {e['norm_of_mean_g'] * 1e3:.1f} |")
        lines += ["", "Ortalama = yerçekimi izdüşümü + ofset + ölçek hatası + montaj eğimi. **Tek sabit pozun ortalaması "
                  "bias değildir**; ofset ve ölçek için altı yön kalibrasyonu gerekir. Std, sensörün kendi bant "
                  "genişliğindeki gürültüdür; bantlar farklı olduğu için iki sensörün std değeri doğrudan kıyaslanamaz."]
    else:
        lines.append("Sabit bölüm bulunamadı.")

    if "difference" in out:
        a = out["alignment"]
        if a["lag_ms"] is None:
            text = f"yapılamadı: {a['why']}."
        else:
            text = (f"{a['lag_ms']:+.1f} ms (artı: MPU hareketi daha geç gösteriyor), korelasyon {a['correlation']:.3f}. "
                    "Bu, iki sensörün filtre ve okuma gecikmelerinin farkıdır.")
        lines += ["", f"## Fark: LIS − MPU (0–{out['band_hz']:g} Hz, mg, x / y / z)", "", "Zaman eşleştirme: " + text, "",
                  "| Bölüm | Örnek | Ortalama fark | Std | RMS |", "|---|---|---|---|---|"]
        for kind, word in (("still", "sabit"), ("moving", "hareketli"), ("all", "hepsi")):
            if kind in out["difference"]:
                d = out["difference"][kind]
                lines.append(f"| {word} | {d['samples']} | {mg(d['mean_g'])} | {mg(d['std_g'], '{:.1f}')} | "
                             f"{mg(d['rms_g'], '{:.1f}')} |")
        lines += ["", f"Karşılaştırılamayan süre (boşluk ve kenarlar): {out['not_compared_s']:.1f} s. LIS değerleri MPU "
                  "zamanlarına ara değerle taşındı; bu veri yalnız `yeniden_orneklenmis.csv` içindedir, ham dosyalar "
                  "değişmedi.", "Kartlar aynı noktada değilse dönmede gerçek bir ivme farkı oluşur; bu sensör hatası değildir."]

    v = out["vibration"]
    lines += ["", f"## Titreşim: bant başına RMS (mg, üç eksen birlikte, ortak sınır {v['compared_up_to_hz']:.0f} Hz)", "",
              "Her sensörün kendi örneklerinden, yeniden örnekleme olmadan. Yalnız ikisinin de ölçebildiği bantlar "
              "gösterilir; filtrelerin kesim yakınındaki zayıflatması düzeltilmedi."]
    for kind, word in (("still", "Sabit"), ("moving", "Hareketli")):
        if v.get(kind):
            lines += ["", f"| {word} | " + " | ".join(NAMES[n] for n in names) + " |", rule]
            lines += [f"| {band} | " + " | ".join(f"{values[n] * 1e3:.2f}" for n in names) + " |"
                      for band, values in v[kind].items()]
    lines += ["", "## Bu rapor neyi söylemez", "",
              "- Hiçbir sensör doğru kabul edilmedi. Fark, hangisinin hatalı olduğunu göstermez.",
              "- Konum hatası hakkında sonuç yoktur; LIS verisi konumlandırmaya ya da EKF'ye verilmedi.",
              "- LIS2DW12 jiroskop içermez; dönüş hatası bu karşılaştırmayla incelenemez.", ""]
    return "\n".join(lines)


def write_resampled(path, out, arrays):
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(f"# {'SYNTHETIC. ' if out['synthetic'] else ''}RESAMPLED, NOT RAW: both low-passed to {out['band_hz']:g} Hz; "
                f"LIS cubic-interpolated at the MPU times, shifted by {out['alignment']['lag_ms'] or 0:.2f} ms; g, MPU axes; "
                "empty = no data\n")
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["t_s", *(f"{n}_{a}_g" for n in ("mpu_lowpass", "lis_resampled") for a in "xyz")])
        for t, a, b in zip(arrays["sensors"][0].t, arrays["mpu_lp"], arrays["lis_at_mpu"]):
            writer.writerow([f"{t:.6f}", *("" if math.isnan(v) else f"{v:.6f}" for v in (*a, *b))])


def plots(folder, out, arrays):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED,
        "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
        "axes.axisbelow": True, "legend.frameon": False})
    sensors = arrays["sensors"]

    def save(fig, name, title):
        if out["synthetic"]:
            title += "\nSENTETİK / SYNTHETIC: simulated, not measured"
            fig.text(0.5, 0.5, "SENTETİK", fontsize=60, color=MUTED, alpha=0.13, ha="center", va="center", rotation=25)
        fig.suptitle(title, color=INK, fontsize=11)
        fig.savefig(folder / name, dpi=130)
        plt.close(fig)

    def line(ax, sensor, values, **style):
        cuts = [a for a, _ in sensor.parts[1:]]                   # a NaN at every gap: no line across it
        ax.plot(np.insert(sensor.t, cuts, np.nan), np.insert(values, cuts, np.nan), color=COLORS[sensor.name], **style)

    fig, axes = plt.subplots(4, len(sensors), figsize=(5.5 * len(sensors), 8.5), sharex=True, sharey="row",
                             squeeze=False, constrained_layout=True)
    for column, s in enumerate(sensors):
        for i, label in enumerate(("ax", "ay", "az", "|a|")):
            for values, kind, style in ((s.raw, "raw", {"linewidth": 0.8} if s.cal is None else {"alpha": 0.4, "linewidth": 1.8}),
                                        (s.cal, "calibrated", {"linewidth": 0.8})):
                if values is not None:
                    line(axes[i][column], s, np.linalg.norm(values, axis=1) if i == 3 else values[:, i], label=kind, **style)
            if column == 0:
                axes[i][column].set_ylabel(f"{label} (g)")
        axes[0][column].set_title(f"{NAMES[s.name]} {s.data.id or ''}, {s.rate:.1f} Hz", color=INK, fontsize=10)
        axes[0][column].legend(loc="upper right", ncols=2)
        axes[3][column].set_xlabel("time (s)")
    save(fig, "axes.png", "Acceleration in the MPU's axes, each sensor at its own rate")

    if "difference" in arrays:
        fig, axes = plt.subplots(3, 1, figsize=(10, 6.5), sharex=True, sharey=True, constrained_layout=True)
        for i, ax in enumerate(axes):
            for a, b in arrays["segments"]:
                ax.axvspan(a, b, color=GRID, alpha=0.6, linewidth=0)
            ax.axhline(0, color=MUTED, linewidth=0.8)
            ax.plot(sensors[0].t, arrays["difference"][:, i] * 1e3, color=INK, linewidth=0.9)
            ax.set_ylabel(f"{'xyz'[i]}: LIS - MPU (mg)")
        axes[-1].set_xlabel("time (s); grey: still segments; breaks in the line: no data")
        kind = ("raw", "one sensor calibrated", "both calibrated")[len(out["profiles"])]
        save(fig, "difference.png", f"Difference between the sensors, 0-{out['band_hz']:g} Hz, {kind}; neither is the truth")

    if arrays["spectra"]:
        fig, axes = plt.subplots(1, len(arrays["spectra"]), figsize=(5.5 * len(arrays["spectra"]), 4.5), sharey=True,
                                 squeeze=False, constrained_layout=True)
        limit = out["vibration"]["compared_up_to_hz"]
        for ax, (kind, spectra) in zip(axes[0], arrays["spectra"].items()):
            for name, (f, p) in spectra.items():
                ax.loglog(f[1:], np.sqrt(p[1:]) * 1e6, color=COLORS[name], linewidth=1.4, label=NAMES[name])
            ax.axvline(limit, color=MUTED, linestyle="--", linewidth=1)
            ax.annotate(f"compared up to {limit:.0f} Hz", (limit, 0.02), xycoords=("data", "axes fraction"), ha="right",
                        xytext=(-4, 0), textcoords="offset points", color=MUTED, fontsize=8)
            ax.set_title({"still": "Still segments", "moving": "Moving segments"}[kind], color=INK, fontsize=10)
            ax.set_xlabel("frequency (Hz)")
            ax.legend(loc="upper right")
        axes[0][0].set_ylabel("amplitude density (µg/√Hz)")
        save(fig, "spectrum.png", "Spectra from each sensor's own samples, three axes together")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recording", type=Path)
    parser.add_argument("--mpu-profile", type=Path)
    parser.add_argument("--lis-profile", type=Path)
    parser.add_argument("--lis-axes", metavar="X,Y,Z", help="instead of the axes stored with the recording")
    parser.add_argument("--band", type=float, default=20.0, help="Hz, common low-pass for the difference (default 20)")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--no-plot", action="store_true")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        profiles = {n: accel_profile.load(p) for n, p in (("mpu", args.mpu_profile), ("lis", args.lis_profile)) if p}
        out, arrays = compare(args.recording, profiles, args.lis_axes, args.band)
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        sys.exit(f"Karşılaştırma yapılamadı: {error}")
    folder = args.out or args.recording / "karsilastirma"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ozet.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (folder / "rapor.md").write_text(report(out), encoding="utf-8")
    if "difference" in arrays:
        write_resampled(folder / "yeniden_orneklenmis.csv", out, arrays)
    if not args.no_plot:
        plots(folder, out, arrays)
    if out["synthetic"]:
        print("SENTETİK VERİ: gerçek sensörler hakkında sonuç çıkarılamaz.")
    for warning in out["warnings"]:
        print(f"Uyarı: {warning}")
    print(f"Yazıldı: {folder}")


if __name__ == "__main__":
    main()
