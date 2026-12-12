"""Welch power spectral density (one-sided), autocorrelation, narrowband vibration lines."""
import numpy as np


def hann(n):
    return 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)


def welch(segments, fs, nperseg):
    """One-sided PSD, Hann window, 50 % overlap, per-window mean removed. segments: list of (n, channels) arrays.
    The integral of the PSD over frequency is the variance. Returns (f, psd (channels, f), windows)."""
    nperseg = min(nperseg, max(len(s) for s in segments))
    window = hann(nperseg)
    norm = 2.0 / (fs * (window ** 2).sum())
    total, count = 0.0, 0
    for s in segments:
        for a in range(0, len(s) - nperseg + 1, max(1, nperseg // 2)):
            block = s[a:a + nperseg]
            spectrum = np.fft.rfft((block - block.mean(axis=0)) * window[:, None], axis=0)
            total = total + np.abs(spectrum) ** 2
            count += 1
    psd = total / count * norm
    psd[0] /= 2
    if nperseg % 2 == 0:
        psd[-1] /= 2
    return np.fft.rfftfreq(nperseg, 1 / fs), psd.T, count


def autocorrelation(x, max_lag):
    """Biased sample autocorrelation, lags 0..max_lag."""
    x = x - x.mean()
    size = 1 << int(np.ceil(np.log2(len(x) + max_lag + 1)))
    r = np.fft.irfft(np.abs(np.fft.rfft(x, size)) ** 2, size)[:max_lag + 1]
    return r / r[0]


def local_median(values, half):
    padded = np.pad(values, half, mode="reflect")
    return np.median(np.lib.stride_tricks.sliding_window_view(padded, 2 * half + 1), axis=1)


def find_lines(f, psd, threshold_db, f_min=1.0):
    """Narrowband peaks above the local median: [{frequency, height, rms, band}] in the signal unit."""
    floor = local_median(psd, 100)
    ratio_db = 10 * np.log10(psd / floor)
    hot = (ratio_db > threshold_db) & (f >= f_min)
    lines, i = [], 0
    df = f[1] - f[0]
    while i < len(f):
        if not hot[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(f) and hot[j + 1:j + 5].any():
            j += 1
        a, b = max(0, i - 3), min(len(f), j + 4)
        peak = i + int(np.argmax(psd[i:j + 1]))
        lines.append({"frequency_hz": float(f[peak]), "height_db": float(ratio_db[peak]),
                      "rms": float(np.sqrt(max(0.0, (psd[a:b] - floor[a:b]).sum() * df))),
                      "band_hz": [float(f[a]), float(f[b - 1])]})
        i = j + 1
    return lines


def band_rms(x, fs, block, band):
    """RMS inside a frequency band for consecutive blocks of `block` samples (Hann window)."""
    m = len(x) // block
    y = x[:m * block].reshape(m, block)
    window = hann(block)
    power = np.abs(np.fft.rfft((y - y.mean(axis=1, keepdims=True)) * window, axis=1)) ** 2
    f = np.fft.rfftfreq(block, 1 / fs)
    use = (f >= band[0]) & (f <= band[1])
    return np.sqrt(2 * power[:, use].sum(axis=1) / (block * (window ** 2).sum()))


def on_intervals(level, t_mid, min_ratio=2.0):
    """Two-state split of a block RMS series: (mask, threshold, intervals), or (None, None, []) if not two-state."""
    low, high = np.percentile(level, [10, 95])
    if high < min_ratio * low or len(level) < 10:
        return None, None, []
    threshold = float(np.sqrt(low * high))
    on = (level > threshold).astype(float)
    on = np.convolve(np.pad(on, 2, mode="edge"), np.ones(5), "valid") > 2.5        # majority of 5 blocks
    half = (t_mid[1] - t_mid[0]) / 2
    intervals, start = [], None
    for i in range(len(on) + 1):
        if i < len(on) and on[i]:
            start = i if start is None else start
        elif start is not None:
            intervals.append([float(t_mid[start] - half), float(t_mid[i - 1] + half)])
            start = None
    return on, threshold, intervals
