"""Text drive commands: "<seconds> <direction><power>", e.g. "5 f30" = 5 s forward at 30 %.

Directions: f (forward) and b (backward). Turns (r, l) are not supported yet.
Several commands may be given in one line, separated by "," or ";", e.g. "5 f30, 2 b20".
In a .txt file, each line holds one or more commands; "#" starts a comment.
Accepted spellings: "5 f30", "5 f 30", "5f30", "2.5 b20%", "5s f30".
"""
import re
from dataclasses import dataclass

_STEP = re.compile(r"^(\d+(?:\.\d+)?)\s*(?:s|sec)?\s*([A-Za-z])\s*(\d+)\s*%?$")


class CommandError(ValueError):
    pass


@dataclass(frozen=True)
class Step:
    seconds: float
    direction: str      # "f" or "b"
    power: int          # percent, 1..max

    @property
    def wheels(self):
        p = self.power if self.direction == "f" else -self.power
        return p, p

    def __str__(self):
        return "%g %s%d" % (self.seconds, self.direction, self.power)

    def describe(self):
        return "%s s %s at %d %%" % ("%g" % self.seconds, "forward" if self.direction == "f" else "backward",
                                     self.power)


def parse_one(text, max_power, max_seconds):
    t = text.strip()
    m = _STEP.match(t)
    if not m:
        raise CommandError('"%s" is not a command. Format: <seconds> <f|b><power>, e.g. 5 f30' % t)
    seconds, direction, power = float(m.group(1)), m.group(2).lower(), int(m.group(3))
    if direction in ("r", "l"):
        raise CommandError('"%s": turns (r/l) are not supported yet; use f (forward) or b (backward)' % t)
    if direction not in ("f", "b"):
        raise CommandError('"%s": unknown direction "%s"; use f (forward) or b (backward)' % (t, direction))
    if not 0 < seconds <= max_seconds:
        raise CommandError('"%s": time must be more than 0 and at most %g s' % (t, max_seconds))
    if not 1 <= power <= max_power:
        raise CommandError('"%s": power must be 1 to %d %% (limit set in Settings)' % (t, max_power))
    return Step(seconds, direction, power)


def parse_line(line, max_power, max_seconds):
    """All commands in one line (comments removed). Raises CommandError on the first bad one."""
    line = line.split("#", 1)[0]
    return [parse_one(part, max_power, max_seconds) for part in re.split(r"[,;]", line) if part.strip()]


def parse_text(text, max_power, max_seconds):
    """Commands from a whole file. The error message names the line."""
    steps = []
    for n, line in enumerate(text.splitlines(), 1):
        try:
            steps.extend(parse_line(line, max_power, max_seconds))
        except CommandError as e:
            raise CommandError("line %d: %s" % (n, e))
    return steps
