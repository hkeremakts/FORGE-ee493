"""Overlapping Allan deviation, confidence intervals and slope-based noise parameters.

Conventions (IEEE Std 952): for a rate signal y (rad/s, m/s^2) with integral theta,
    sigma^2(tau) = 1 / (2 tau^2 (N - 2m)) * sum (theta[k+2m] - 2 theta[k+m] + theta[k])^2,   tau = m / fs.
    quantization  sigma = sqrt(3) Q / tau            slope -1
    white (N)     sigma = N / sqrt(tau)              slope -1/2     N = sigma(1 s); two-sided rate PSD = N^2
    flicker (B)   sigma = sqrt(2 ln2 / pi) B         slope  0       0.664 B
    random walk   sigma = K sqrt(tau / 3)            slope +1/2     K = sigma(3 s)
    ramp (R)      sigma = R tau / sqrt(2)            slope +1
Confidence: chi-squared with the equivalent degrees of freedom of NIST SP 1065, Table 5.
"""
import math

import numpy as np

FLICKER = math.sqrt(2 * math.log(2) / math.pi)        # 0.664
SLOPES = {"quantization": -1.0, "white": -0.5, "flicker": 0.0, "random_walk": 0.5, "ramp": 1.0}


def averaging_factors(n, points_per_decade=12, max_fraction=0.333):
    top = min(max(1, int(n * max_fraction)), n // 2)
    count = max(2, int(math.log10(max(top, 2)) * points_per_decade) + 1)
    return np.unique(np.round(np.logspace(0, math.log10(top), count)).astype(int))


def oadev(segments, fs, factors):
    """(tau, sigma, pairs). `segments`: list of gap-free 1-D arrays; second differences never cross a gap."""
    mean = np.concatenate(segments).mean()
    thetas = [np.concatenate(([0.0], np.cumsum(s - mean))) / fs for s in segments]
    tau, sigma, count = [], [], []
    for m in factors:
        total, number = 0.0, 0
        for th in thetas:
            if len(th) > 2 * m:
                d = th[2 * m:] - 2 * th[m:-m] + th[:-2 * m]
                total += float(d @ d)
                number += len(d)
        if number:
            t = m / fs
            tau.append(t)
            sigma.append(math.sqrt(total / (2 * t * t * number)))
            count.append(number)
    return np.array(tau), np.array(sigma), np.array(count)


def edf(n_phase, m, noise):
    """Equivalent degrees of freedom of the overlapping Allan variance (NIST SP 1065, Table 5)."""
    n = float(n_phase)
    if noise == "white":
        value = (3 * (n - 1) / (2 * m) - 2 * (n - 2) / n) * 4 * m * m / (4 * m * m + 5)
    elif noise == "flicker":
        value = 2 * (n - 2) ** 2 / (2.3 * n - 4.9) if m == 1 else 5 * n * n / (4 * m * (n + 3 * m))
    else:
        value = (n - 2) / m * ((n - 1) ** 2 - 3 * m * (n - 1) + 4 * m * m) / (n - 3) ** 2
    return max(1.0, value)


def normal_quantile(p):
    """Inverse standard normal CDF by bisection of math.erf (no scipy)."""
    low, high = -10.0, 10.0
    for _ in range(80):
        mid = (low + high) / 2
        if 0.5 * (1 + math.erf(mid / math.sqrt(2))) < p:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def _gamma_cdf(a, x):
    """Regularized lower incomplete gamma function P(a, x): series below a + 1, continued fraction above."""
    if x <= 0:
        return 0.0
    log_front = a * math.log(x) - x - math.lgamma(a)
    if x < a + 1:
        term = total = 1.0 / a
        n = a
        while abs(term) > abs(total) * 1e-14:
            n += 1
            term *= x / n
            total += term
        return total * math.exp(log_front)
    b = x + 1 - a
    c = 1e300
    d = 1 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2
        d = 1 / ((an * d + b) or 1e-300)
        c = (b + an / c) or 1e-300
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-14:
            break
    return 1 - math.exp(log_front) * h


def chi2_quantile(p, k):
    if k > 2000:                                        # Wilson-Hilferty: accurate to better than 1e-5 here
        z = normal_quantile(p)
        return k * (1 - 2 / (9 * k) + z * math.sqrt(2 / (9 * k))) ** 3
    low, high = 0.0, k + 20 * math.sqrt(2 * k) + 50
    for _ in range(100):
        mid = (low + high) / 2
        if _gamma_cdf(k / 2, mid / 2) < p:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def local_slopes(tau, sigma, half_window):
    x, y = np.log10(tau), np.log10(sigma)
    out = np.full(len(x), np.nan)
    for i in range(len(x)):
        near = np.abs(x - x[i]) <= half_window + 1e-9
        if near.sum() >= 3 and np.ptp(x[near]) >= 0.6 * half_window:
            out[i] = np.polyfit(x[near], y[near], 1)[0]
    return out


def noise_type(slope):
    return "white" if not slope > -0.25 else ("flicker" if slope < 0.25 else "random_walk")


def curve(segments, fs, cfg):
    """The Allan deviation of one axis with slopes, edf and confidence limits."""
    n = sum(len(s) for s in segments)
    factors = averaging_factors(n, cfg["points_per_decade"], cfg["max_tau_fraction"])
    tau, sigma, count = oadev(segments, fs, factors)
    slope = local_slopes(tau, sigma, cfg["slope_half_window_decades"])
    dof = np.array([edf(n + 1, max(1, round(t * fs)), noise_type(s)) for t, s in zip(tau, slope)])
    alpha = 1 - cfg["confidence"]
    low = sigma * np.sqrt([d / chi2_quantile(1 - alpha / 2, d) for d in dof])
    high = sigma * np.sqrt([d / chi2_quantile(alpha / 2, d) for d in dof])
    limit = sigma * np.sqrt([d / chi2_quantile(1 - cfg["bound_confidence"], d) for d in dof])
    return {"tau": tau, "sigma": sigma, "low": low, "high": high, "bound": limit, "slope": slope, "edf": dof,
            "pairs": count, "duration": n / fs}


def find_region(c, kind, cfg, tau_min, tau_max):
    """(slice, width in decades) of the longest run of taus whose local slope matches `kind`; None if too short."""
    ok = (np.abs(c["slope"] - SLOPES[kind]) <= cfg["slope_tolerance"][kind]) & (c["tau"] >= tau_min * 0.999) \
        & (c["tau"] <= tau_max * 1.001)
    best, start = None, None
    for i in range(len(ok) + 1):
        if i < len(ok) and ok[i]:
            start = i if start is None else start
        elif start is not None:
            width = math.log10(c["tau"][i - 1] / c["tau"][start])
            if best is None or width > best[2]:
                best = (start, i, width)
            start = None
    if best is None or best[2] < cfg["min_region_decades"][kind]:
        return None
    return slice(best[0], best[1]), best[2]


def _level(c, region, transform):
    """edf-weighted log-mean of transform(tau, sigma) and its relative 1-sigma (chi-squared part and scatter)."""
    values = transform(c["tau"][region], c["sigma"][region])
    weight = c["edf"][region]
    value = math.exp(np.average(np.log(values), weights=weight))
    statistical = 1 / math.sqrt(2 * weight.max())
    scatter = float(np.sqrt(np.average((np.log(values) - math.log(value)) ** 2, weights=weight)))
    return value, math.hypot(statistical, scatter)


def _white(c, region):
    """N from sigma^2 = N^2/tau + c0 (c0 >= 0) inside the slope -1/2 region: the flicker floor that already bends the
    curve there does not inflate N. Returns (N, relative 1-sigma, c0)."""
    t, v, dof = c["tau"][region], c["sigma"][region] ** 2, np.minimum(c["edf"][region], 1e4)
    w = np.sqrt(dof / 2) / v
    a = np.column_stack([1 / t, np.ones_like(t)])
    (n2, floor), *_ = np.linalg.lstsq(a * w[:, None], v * w, rcond=None)
    if floor < 0:
        floor, n2 = 0.0, float(((v * w) @ (w / t)) / ((w / t) @ (w / t)))
    residual = np.sqrt((n2 / t + floor) / v) - 1
    return math.sqrt(n2), math.hypot(1 / math.sqrt(2 * dof.max()), float(np.sqrt(np.mean(residual ** 2)))), float(floor)


def parameters(c, cfg):
    """Noise parameters from slope regions, in the unit of the input signal (per s). Missing = not identifiable."""
    reliable = cfg["reliable_tau_fraction"] * c["duration"]
    out = {"reliable_tau_max_s": reliable}

    def entry(kind, transform, tau_min, **extra):
        found = find_region(c, kind, cfg, tau_min, reliable)
        if not found:
            return None
        region, width = found
        value, rel = _level(c, region, transform)
        dof = float(c["edf"][region].min())
        confidence = "high" if width >= 1 and rel < 0.05 and dof > 50 else \
            ("medium" if rel < 0.15 and dof > 10 else "low")
        return {"identifiable": True, "value": value, "relative_uncertainty_1sigma": rel,
                "tau_range_s": [float(c["tau"][region][0]), float(c["tau"][region][-1])],
                "width_decades": width, "min_edf_in_range": dof, "confidence": confidence, **extra}

    t0 = cfg["min_tau_fit_s"]
    white = entry("white", lambda t, s: s * np.sqrt(t), t0,
                  method="fit of sigma^2 = N^2/tau + c0 in the slope -1/2 region; N = sigma(1 s) of the white part")
    if white:
        white["sigma_sqrt_tau_mean"] = white["value"]                       # the plain textbook reading
        region, width = find_region(c, "white", cfg, t0, reliable)
        white["value"], rel, _ = _white(c, region)
        white["relative_uncertainty_1sigma"] = rel
        white["confidence"] = "high" if width >= 1 and rel < 0.05 else ("medium" if rel < 0.15 else "low")
    out["white"] = white or {"identifiable": False, "reason": "no slope -1/2 region"}
    out["quantization"] = entry("quantization", lambda t, s: s * t / math.sqrt(3), c["tau"][0],
                                method="sigma*tau/sqrt(3), slope -1 region") \
        or {"identifiable": False, "reason": "no slope -1 region at short tau"}

    inside = (c["tau"] >= t0) & (c["tau"] <= reliable)
    usable = np.flatnonzero(inside)
    i_min = usable[np.argmin(c["sigma"][inside])]
    minimum = {"sigma": float(c["sigma"][i_min]), "tau_s": float(c["tau"][i_min]), "low": float(c["low"][i_min]),
               "high": float(c["high"][i_min]), "bound": float(c["bound"][i_min]), "edf": float(c["edf"][i_min]),
               "at_longest_reliable_tau": bool(i_min == usable[-1])}
    out["minimum"] = minimum
    flat = entry("flicker", lambda t, s: s / FLICKER, t0, method="plateau level / 0.664")
    if flat:
        flat["allan_minimum_over_0_664"] = minimum["sigma"] / FLICKER
        if minimum["sigma"] < 0.8 * flat["value"] * FLICKER:
            flat["confidence"] = "low"
            flat["remark"] = "the curve falls again after this plateau: a local shelf, not a clean flicker floor"
    out["flicker"] = flat or {
        "identifiable": False, "upper_bound": minimum["bound"] / FLICKER, "tau_of_bound_s": minimum["tau_s"],
        "reason": "no flat region; the minimum only bounds B from above"}

    walk = entry("random_walk", lambda t, s: s * np.sqrt(3 / t), minimum["tau_s"],
                 method="sigma*sqrt(3/tau), slope +1/2 region")
    ramp = entry("ramp", lambda t, s: s * math.sqrt(2) / t, minimum["tau_s"], method="sigma*sqrt(2)/tau, slope +1 region")
    # The smallest of many limits: a 68 % interval would exclude the true K in about 3 of 10 recordings (checked with
    # synthetic noise), therefore the stricter one-sided `bound_confidence`.
    bounds = c["bound"][usable] * np.sqrt(3 / c["tau"][usable])
    j = int(np.argmin(bounds))
    bound = {"upper_bound": float(bounds[j]), "tau_of_bound_s": float(c["tau"][usable][j]),
             "upper_bound_meaning": "a random walk with a larger coefficient would exceed the measured curve (one-"
                                    f"sided {100 * cfg['bound_confidence']:g} % limit) at this tau"}
    if walk and walk["value"] > bound["upper_bound"]:
        walk = {"identifiable": False, "apparent_value": walk["value"], "apparent_tau_range_s": walk["tau_range_s"],
                "reason": "slope +1/2 appears only locally: at longer tau the curve lies below this line, which a random "
                          "walk cannot do (typical of a transient such as warm-up)"}
    out["random_walk"] = {**(walk or {"identifiable": False,
                                      "reason": "no slope +1/2 region within the reliable taus"}), **bound}
    out["ramp"] = ramp or {"identifiable": False, "reason": "no slope +1 region within the reliable taus"}
    out["component_fit"] = component_fit(c, t0, reliable)
    return out


def component_fit(c, tau_min, tau_max):
    """Non-negative least squares of sigma^2 = N^2/tau + (0.664 B)^2 + K^2 tau/3 + R^2 tau^2/2. A cross-check only:
    it always returns numbers, also for components that the data do not show."""
    use = (c["tau"] >= tau_min) & (c["tau"] <= tau_max)
    t, v = c["tau"][use], c["sigma"][use] ** 2
    weight = np.sqrt(np.minimum(c["edf"][use], 200) / 2) / v
    basis = np.column_stack([1 / t, np.full_like(t, FLICKER ** 2), t / 3, t * t / 2])
    best = None
    for mask in range(1, 16):                           # all subsets: exact non-negative solution for 4 terms
        cols = [j for j in range(4) if mask >> j & 1]
        a = basis[:, cols] * weight[:, None]
        scale = np.abs(a).max(axis=0)
        coefficient = np.linalg.lstsq(a / scale, weight * v, rcond=None)[0] / scale
        if (coefficient < 0).any():
            continue
        cost = float(((a @ coefficient - weight * v) ** 2).sum())
        if best is None or cost < best[0]:
            full = np.zeros(4)
            full[cols] = coefficient
            best = (cost, full)
    if best is None:
        return None
    share = basis * best[1] / v[:, None]
    names = ("white", "flicker", "random_walk", "ramp")
    return {"tau_range_s": [float(t[0]), float(t[-1])],
            "values": {k: float(math.sqrt(x)) for k, x in zip(names, best[1])},
            "max_share_of_variance": {k: float(s) for k, s in zip(names, share.max(axis=0))},
            "rms_relative_error_of_sigma": float(np.sqrt(np.mean((np.sqrt((basis @ best[1]) / v) - 1) ** 2))),
            "use": "cross-check only; a component with a small share is not evidence that it exists"}


def model(tau, values):
    return np.sqrt(values["white"] ** 2 / tau + (FLICKER * values["flicker"]) ** 2
                   + values["random_walk"] ** 2 * tau / 3 + values["ramp"] ** 2 * tau ** 2 / 2)
