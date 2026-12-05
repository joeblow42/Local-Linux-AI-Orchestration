"""Read-only host measurements with injectable Linux filesystem roots."""
import math
import os
from pathlib import Path
import re
import time


def cpu_ticks(path):
    with path.open(encoding="ascii") as source:
        name, *columns = source.readline().split()
        processes = {}
        for line in source:
            key, _, value = line.partition(" ")
            if key in ("procs_running", "procs_blocked"):
                processes[key] = int(value)
    if name != "cpu" or len(columns) < 5:
        raise ValueError("Malformed aggregate CPU counters")
    ticks = [int(column) for column in columns[:8]]
    if min(ticks) < 0:
        raise ValueError("Negative CPU counter")
    return (sum(ticks), ticks[3], ticks[4]), processes


def pressure(path):
    values = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        category, *pairs = line.split()
        fields = dict(pair.split("=", 1) for pair in pairs)
        avg, total = float(fields["avg10"]), int(fields["total"])
        if not math.isfinite(avg) or not 0 <= avg <= 100 or total < 0:
            raise ValueError("Out-of-range pressure data")
        values[category] = {"avg10_percent": avg, "total_us": total}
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


def integer(path):
    return int(path.read_text().strip())


def keyed_ints(path, keys, *, kilobytes=False):
    result = {}
    for line in path.read_text().splitlines():
        fields = line.split()
        if not fields or (key := fields[0].rstrip(":")) not in keys:
            continue
        if len(fields) < 2 or (kilobytes and fields[2:] != ["kB"]):
            raise ValueError(f"Malformed {key}")
        result[key] = int(fields[1]) * (1024 if kilobytes else 1)
    if result.keys() != set(keys) or min(result.values()) < 0:
        raise ValueError("Missing or invalid counters")
    return result


def connector_status(path):
    state = path.read_text().strip()
    if state not in ("connected", "disconnected", "unknown"):
        raise ValueError("Unknown DRM connector status")
    return state


class Sensors:
    def __init__(self, proc=Path("/proc"), sys=Path("/sys"), storage=Path("/"),
                 clock=time.monotonic):
        self.proc = proc
        self.sys = sys
        self.storage = storage
        self.clock = clock
        self.previous_cpu = None
        self.previous_swap = None
        self.previous_throttle = {}
        self.thermal_sources = None
        self.throttle_sources = None
        self.graphics_sources = ()
        self.graphics_refresh = float("-inf")
        self.storage_refresh = float("-inf")
        self.storage_free = None

    def sample(self, groups):
        readers = {"cpu": self.cpu, "thermal": self.thermal, "memory": self.memory,
                   "storage": self.io, "graphics": self.graphics}
        return {
            group: observed(readers[group]) if group in readers else
            {"status": "unavailable", "reason": "collector_pending"}
            for group in groups
        }

    def cpu(self):
        raw = observed(lambda: cpu_ticks(self.proc / "stat"))
        ticks, processes = raw.pop("value", (None, {}))
        raw["value"] = ticks
        utilization = {"status": "unavailable", "reason": "initial_or_reset"}
        prior, self.previous_cpu = self.previous_cpu, ticks
        if ticks and prior:
            total, idle, wait = (a - b for a, b in zip(ticks, prior))
            if total > 0 and idle >= 0 and wait >= 0 and idle + wait <= total:
                utilization = {
                    "status": "available",
                    "busy_percent": 100 * (total - idle - wait) / total,
                    "iowait_percent": 100 * wait / total,
                }
        return {"ticks": raw, "utilization": utilization, "processes": processes,
                "pressure": observed(lambda: pressure(self.proc / "pressure/cpu"))}

    def discover_thermal(self):
        candidates = {"package": [], "core": []}
        for device in sorted((self.sys / "class/hwmon").glob("hwmon*")):
            if observed(lambda: (device / "name").read_text().strip()).get("value") != "coretemp":
                continue
            for label in sorted(device.glob("temp*_label")):
                name = observed(lambda: label.read_text().strip()).get("value", "")
                if name.startswith(("Package id ", "Core ")):
                    kind = "package" if name.startswith("Package") else "core"
                    candidates[kind].append((name, label.with_name(label.name.replace("_label", "_input"))))
        if not candidates["package"]:
            for zone in sorted((self.sys / "class/thermal").glob("thermal_zone*")):
                kind = observed(lambda: (zone / "type").read_text().strip()).get("value")
                if kind in {"x86_pkg_temp", "cpu-thermal", "cpu_thermal", "soc_thermal"}:
                    candidates["package"].append((kind, zone / "temp"))
        return candidates

    def discover_throttle(self):
        packages = {}
        for cpu in sorted((self.sys / "devices/system/cpu").glob("cpu[0-9]*")):
            counter = cpu / "thermal_throttle/package_throttle_count"
            if not counter.exists():
                continue
            package = observed(lambda: integer(cpu / "topology/physical_package_id")).get("value")
            if package is not None:
                packages.setdefault(package, []).append(counter)
        return packages

    def thermal(self):
        if self.thermal_sources is None:
            self.thermal_sources = self.discover_thermal()
            self.throttle_sources = self.discover_throttle()
        temperatures = []
        for kind, sources in self.thermal_sources.items():
            for label, path in sources:
                value = observed(lambda: integer(path) / 1000)
                temperatures.append({"kind": kind, "label": label, "source": str(path), "celsius": value})
        counts = []
        for package, candidates in self.throttle_sources.items():
            path = candidates[0]
            reading = observed(lambda: integer(path))
            for fallback in candidates[1:]:
                if reading["status"] == "available":
                    break
                path = fallback
                reading = observed(lambda: integer(path))
            value = reading.get("value")
            prior = self.previous_throttle.pop(package, None)
            delta = None
            if value is not None:
                if prior is not None and prior[0] == path and value >= prior[1]:
                    delta = value - prior[1]
                self.previous_throttle[package] = (path, value)
            counts.append({"package": package, "source": str(path), "count": reading, "delta": delta})
        return {"temperatures": temperatures, "package_throttles": counts,
                "temperature_sources": "available" if temperatures else "unavailable",
                "throttle_sources": "available" if counts else "unavailable"}

    def memory(self):
        gauges = observed(lambda: keyed_ints(self.proc / "meminfo",
                                              ("MemAvailable", "SwapTotal", "SwapFree"), kilobytes=True))
        counters = observed(lambda: keyed_ints(self.proc / "vmstat", ("pswpin", "pswpout")))
        stamp = self.clock()
        current = counters.get("value")
        prior = self.previous_swap
        self.previous_swap = (stamp, current) if current else None
        rates = None
        if current and prior and stamp > prior[0] and all(current[k] >= prior[1][k] for k in current):
            rates = {k: (current[k] - prior[1][k]) / (stamp - prior[0]) for k in current}
        return {"gauges_bytes": gauges, "swap_counters_pages": counters, "swap_pages_per_second": rates,
                "pressure": observed(lambda: pressure(self.proc / "pressure/memory"))}

    def io(self):
        now = self.clock()
        if now >= self.storage_refresh:
            def free():
                fs = os.statvfs(self.storage)
                return fs.f_bavail * fs.f_frsize

            self.storage_free = observed(free)
            self.storage_refresh = now + 60
        return {"output_free_bytes": self.storage_free,
                "pressure": observed(lambda: pressure(self.proc / "pressure/io"))}

    def graphics(self):
        now = self.clock()
        root = self.sys / "class/drm"
        if now >= self.graphics_refresh:
            self.graphics_sources = tuple(sorted(root.glob("card*")))
            self.graphics_refresh = now + 30
        cards = []
        for card in self.graphics_sources:
            if not re.fullmatch(r"card\d+", card.name):
                continue
            device = card / "device"
            identity = observed(lambda: device.resolve(strict=True).name)
            driver = observed(lambda: (device / "driver").resolve(strict=True).name)
            connectors = {}
            for entry in self.graphics_sources:
                prefix = card.name + "-"
                if entry.name.startswith(prefix):
                    status = observed(lambda: connector_status(entry / "status"))
                    connectors[entry.name.removeprefix(prefix)] = status
                    if status.get("reason") == "missing":
                        self.graphics_refresh = now
            frequency = {"status": "unavailable", "reason": "unsupported_driver"}
            if driver.get("value") == "i915":
                path = card / "gt_cur_freq_mhz"
                if not path.exists():
                    path = device / "gt_cur_freq_mhz"
                frequency = observed(lambda: integer(path))
            cards.append({"card": card.name, "device": identity, "driver": driver,
                          "frequency_mhz": frequency, "connectors": connectors})
        return {"devices": cards, "sources": "available" if cards else "unavailable"}
