"""Sample ids, nominal sample times, gap accounting and the effective sample rate. Standard library only.

Definitions (also in schema.TIMESTAMP_CONVENTION and datasets/README.md):
  sample_id      0, 1, 2, ... for every sample WRITTEN, with no holes. A hole in the file means rows were lost.
  tick           the sample's index on the sensor clock. Equal to sample_id until the first gap; after a gap it
                 jumps by the estimated number of samples the sensor produced but nobody received.
  t_nominal_ns   tick * nominal period.
  est_sample_ns  host-clock estimate of when the sample was taken, used ONLY for gap estimation and the
                 effective rate. It is not written to the CSV.

Inside one segment (between two FIFO resets) the FIFO hands over every sample in order, so ticks are exact.
Across a gap the tick jump is an estimate from host time; it is recorded together with its inputs.
"""


class TimestampManager:
    def __init__(self, nominal_period_ns, max_listed=5000):
        self.period_ns = int(nominal_period_ns)
        self.max_listed = max_listed      # gaps/segments listed individually; beyond that only counted
        self.gap_count = 0
        self.missing_total = 0
        self.segment_count = 0
        self.next_sample_id = 0
        self.tick = 0
        self.segments = []            # {"index", "first_sample_id", "first_tick", "samples", "reason"}
        self.gaps = []
        self.pending = None           # discontinuity waiting for the next sample
        self.last_est_ns = None
        self.first_est_ns = None
        self.last_host_ns = None
        self.monotonic_violations = 0
        # Exact integer sums for the least-squares fit est_sample_ns = a + b * tick (b = effective period).
        self._n = 0
        self._sk = self._st = self._skk = self._skt = 0
        self._t0 = None

    # -- discontinuities --
    def mark_discontinuity(self, reason, host_ns, detail=None):
        """The FIFO was reset (or the sensor restarted): the next sample starts a new segment."""
        if self.segment_count == 0:
            return                    # nothing received yet: no gap to account for
        if self.pending is None:
            self.pending = {"reasons": [], "host_ns": host_ns, "details": []}
        self.pending["reasons"].append(reason)
        if detail:
            self.pending["details"].append(detail)

    def effective_period_ns(self):
        """Least-squares sensor period in host nanoseconds, or None before 1000 samples."""
        if self._n < 1000:
            return None
        n = self._n
        den = n * self._skk - self._sk * self._sk
        if den <= 0:
            return None
        return (n * self._skt - self._sk * self._st) / den

    def _gap_period(self):
        eff = self.effective_period_ns()
        return eff if eff and 0.5 * self.period_ns < eff < 1.5 * self.period_ns else float(self.period_ns)

    # -- assignment --
    def assign(self, packets, read_end_ns, count_ns, packets_in_fifo):
        """packets: raw 7-tuples oldest first; read_end_ns: per-packet host time at the end of its block read;
        count_ns: host time right after FIFO_COUNT was read; packets_in_fifo: complete packets it reported.
        Returns CSV row tuples (sample_id, t_nominal_ns, t_host_read_ns, ax, ay, az, temp, gx, gy, gz)."""
        rows = []
        p = self.period_ns
        for j, packet in enumerate(packets):
            # The newest complete packet was sampled within one period before the count was read.
            est = count_ns - (packets_in_fifo - 1 - j) * p - p // 2
            if self.segment_count == 0:
                self._new_segment({"index": 0, "first_sample_id": 0, "first_tick": 0, "samples": 0,
                                   "reason": "start"})
                self.first_est_ns = est
            elif self.pending is not None:
                self._close_gap(est)
            host = read_end_ns[j]
            if self.last_host_ns is not None and host < self.last_host_ns:
                self.monotonic_violations += 1
            self.last_host_ns = host
            rows.append((self.next_sample_id, self.tick * p, host, *packet))
            self._fit(self.tick, est)
            if len(self.segments) == self.segment_count:
                self.segments[-1]["samples"] += 1
            self.last_est_ns = est
            self.next_sample_id += 1
            self.tick += 1
        return rows

    def _close_gap(self, est):
        period = self._gap_period()
        interval = est - self.last_est_ns
        missing = max(0, int(round(interval / period)) - 1)
        gap = {
            "after_sample_id": self.next_sample_id - 1,
            "before_sample_id": self.next_sample_id,
            "tick_before": self.tick - 1,
            "estimated_missing_samples": missing,
            "host_interval_ns": int(interval),
            "period_used_ns": round(period, 3),
            "reasons": self.pending["reasons"],
            "uncertainty_samples": 1 if missing else 0,
        }
        if self.pending["details"]:
            gap["details"] = self.pending["details"][:5]
        self.gap_count += 1
        self.missing_total += missing
        if len(self.gaps) < self.max_listed:
            self.gaps.append(gap)
        self.tick += missing
        self._new_segment({"index": self.segment_count, "first_sample_id": self.next_sample_id,
                           "first_tick": self.tick, "samples": 0, "reason": ",".join(self.pending["reasons"])})
        self.pending = None

    def _new_segment(self, segment):
        self.segment_count += 1
        if len(self.segments) < self.max_listed:
            self.segments.append(segment)

    def _fit(self, tick, est):
        if self._t0 is None:
            self._t0 = est
        t = est - self._t0
        self._n += 1
        self._sk += tick
        self._st += t
        self._skk += tick * tick
        self._skt += tick * t

    # -- results --
    @property
    def samples(self):
        return self.next_sample_id

    @property
    def estimated_missing(self):
        return self.missing_total

    def report(self):
        eff = self.effective_period_ns()
        span_s = (self.last_est_ns - self.first_est_ns) / 1e9 if self.samples > 1 else None
        simple = (self.tick - 1) / span_s if span_s else None
        return {
            "nominal_period_ns": self.period_ns,
            "nominal_rate_hz": 1e9 / self.period_ns,
            "samples_received": self.samples,
            "last_tick": self.tick - 1 if self.samples else None,
            "estimated_missing_samples": self.estimated_missing,
            "effective_rate_hz_fit": (1e9 / eff) if eff else None,
            "effective_rate_hz_span": simple,
            "effective_rate_method": ("least-squares slope of host-estimated sample time against sensor tick "
                                      "(fit) and (ticks)/(host time span) (span); both in Pi CLOCK_MONOTONIC"),
            "rate_ratio_to_nominal": ((1e9 / eff) / (1e9 / self.period_ns)) if eff else None,
            "host_time_span_s": span_s,
            "segment_count": self.segment_count,
            "gap_count": self.gap_count,
            "segments": self.segments,
            "gaps": self.gaps,
            "gaps_listed": len(self.gaps),
            "segments_listed": len(self.segments),
            "t_host_read_monotonic_violations": self.monotonic_violations,
        }
