"""Read-only host measurements with injectable Linux filesystem roots."""
from pathlib import Path


def cpu_ticks(path):
    with path.open(encoding="ascii") as source:
        name, *columns = source.readline().split()
    if name != "cpu" or len(columns) < 5:
        raise ValueError("Malformed aggregate CPU counters")
    ticks = [int(column) for column in columns[:8]]
    if min(ticks) < 0:
        raise ValueError("Negative CPU counter")
    return sum(ticks), ticks[3], ticks[4]


def pressure(path):
    values = {}
    for line in path.read_text().splitlines():
        category, *pairs = line.split()
        fields = dict(pair.split("=", 1) for pair in pairs)
        values[category] = {
            "avg10_percent": float(fields["avg10"]),
            "total_us": int(fields["total"]),
        }
    if "some" not in values:
        raise ValueError("Missing pressure counters")
    return values


def observed(read):
    try:
        return {"status": "available", "value": read()}
    except FileNotFoundError:
        return {"status": "unavailable", "reason": "missing"}
    except PermissionError:
        return {"status": "unavailable", "reason": "permission_denied"}
    except (OSError, ValueError, KeyError):
        return {"status": "failed", "reason": "unreadable_or_malformed"}


class Sensors:
    def __init__(self, proc=Path("/proc"), sys=Path("/sys")):
        self.proc = proc
        self.sys = sys
        self.previous_cpu = None

    def sample(self, groups):
        readers = {"cpu": self.cpu}
        return {
            group: observed(readers[group]) if group in readers else
            {"status": "unavailable", "reason": "collector_pending"}
            for group in groups
        }

    def cpu(self):
        raw = observed(lambda: cpu_ticks(self.proc / "stat"))
        utilization = {"status": "unavailable", "reason": "initial_or_reset"}
        current = raw.get("value")
        prior, self.previous_cpu = self.previous_cpu, current
        if current and prior:
            total, idle, wait = (a - b for a, b in zip(current, prior))
            if total > 0 and idle >= 0 and wait >= 0 and idle + wait <= total:
                utilization = {
                    "status": "available",
                    "busy_percent": 100 * (total - idle - wait) / total,
                    "iowait_percent": 100 * wait / total,
                }
        return {"ticks": raw, "utilization": utilization,
                "pressure": observed(lambda: pressure(self.proc / "pressure/cpu"))}
