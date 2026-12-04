"""Read recorded RAPTOR captures as the same packet stream the live serial path produces.

Accepted inputs:
- raw serial logs (``*.log``) and JSON Lines (``*.jsonl``): one tag report per line,
  exactly as received from the tag (truncated first/last lines are counted as invalid);
- ``range_report.py`` JSON reports (``*.json``) whose ``packets`` list holds parsed reports.

Every line goes through :func:`communication.protocol.parse`, so recorded and live data
are validated by one parser. Firmware status lines (``{"error": ...}``) and boot
diagnostics are counted, not returned.
"""
from collections import Counter
import json
from pathlib import Path

from .protocol import parse


class CaptureStats:
    """Counters for one pass over a capture."""

    def __init__(self):
        self.lines = 0
        self.packets = 0
        self.invalid_lines = 0
        self.firmware_events = 0
        self.invalid_reasons = Counter()

    def as_dict(self):
        return dict(lines=self.lines, packets=self.packets, invalid_lines=self.invalid_lines,
                    firmware_events=self.firmware_events,
                    invalid_reasons=dict(self.invalid_reasons))


def iter_lines(path):
    """Yield raw byte lines from a capture file."""
    path = Path(path)
    if path.suffix.lower() == '.json':
        document = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(document, dict) or not isinstance(document.get('packets'), list):
            raise ValueError(f'{path}: JSON capture must be a range report with a "packets" list')
        for packet in document['packets']:
            yield json.dumps(packet, separators=(',', ':')).encode('utf-8')
        return
    with path.open('rb') as source:
        for line in source:
            yield line


def parse_line(line, stats):
    """Parse one line; return a ranging packet or None. Updates ``stats``."""
    stats.lines += 1
    if not line.strip():
        return None
    try:
        packet = parse(line)
    except (ValueError, TypeError, KeyError, UnicodeError) as exc:
        stats.invalid_lines += 1
        stats.invalid_reasons[type(exc).__name__ if not str(exc) else str(exc)[:80]] += 1
        return None
    if 'ranges' not in packet:
        stats.firmware_events += 1
        return None
    stats.packets += 1
    return packet


def read_packets(path, stats=None):
    """Yield validated ranging packets from ``path`` in file order."""
    stats = CaptureStats() if stats is None else stats
    for line in iter_lines(path):
        packet = parse_line(line, stats)
        if packet is not None:
            yield packet
