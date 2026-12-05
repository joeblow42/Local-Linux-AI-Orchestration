"""Local collection and report-only commands."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import signal
import sys
from threading import Event
import time
from uuid import uuid4

from .config import load
from .records import RunWriter, SCHEMA, read_summary, utc
from .sensors import Sensors


def collect(config, stopped):
    if config.backup is not None:
        raise ValueError("SSH backup is unavailable in this increment")
    run_id = uuid4().hex
    boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    config.output.mkdir(parents=True, exist_ok=True)
    sensors = Sensors(storage=config.output)
    start = time.monotonic()
    sequence = 0
    with RunWriter(config.output, run_id, config.rotation, config.sync_interval) as writer:
        def emit(kind, payload):
            nonlocal sequence
            sequence += 1
            writer.append({"schema_version": SCHEMA, "kind": kind, "run_id": run_id,
                           "sequence": sequence, "boot_id": boot_id, "utc": utc(),
                           "elapsed_seconds": round(time.monotonic() - start, 6), "payload": payload})

        emit("header", {"host_label": config.label, "groups": config.groups, "kernel": os.uname().release,
                        "interval_seconds": config.interval, "duration_seconds": config.duration,
                        "rotation": asdict(config.rotation), "sync_interval_seconds": config.sync_interval})
        print(writer.path, flush=True)
        tick = start
        previous = None
        skipped = 0
        while not stopped.is_set() and tick < start + config.duration:
            if stopped.wait(max(0, tick - time.monotonic())):
                break
            observed_at = time.monotonic()
            if observed_at >= start + config.duration:
                break
            emit("sample", {"metrics": sensors.sample(config.groups), "skipped_ticks": skipped,
                            "interval_seconds": None if previous is None else observed_at - previous})
            previous = observed_at
            tick += config.interval
            skipped = max(0, int((time.monotonic() - tick) // config.interval) + 1)
            tick += skipped * config.interval
        emit("outcome", {"status": "stopped" if stopped.is_set() else "completed"})
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="vitals")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("collect").add_argument("--config", required=True, type=Path)
    commands.add_parser("summarize").add_argument("run", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "summarize":
            print(json.dumps(read_summary(args.run), indent=2))
            return 0
        stop = Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
        return collect(load(args.config), stop)
    except (OSError, ValueError) as error:
        print(f"vitals: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
