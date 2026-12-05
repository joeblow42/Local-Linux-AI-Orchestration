"""Foreground capture, report-only readback and passive receiver commands."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
from queue import Empty, Full, Queue
import signal
import sys
from threading import Event, Thread
import time
from uuid import uuid4

from .backup import BackupSender, receiver
from .config import load
from .journal import KernelJournal
from .records import RunWriter, SCHEMA, read_summary, utc
from .sensors import Sensors

VERSION = "0.1.0"


class Sampler:
    def __init__(self, sensors, groups):
        self.sensors = sensors
        self.groups = groups
        self.requests = Queue(maxsize=1)
        self.stopped = Event()
        self.results = Queue(maxsize=1)
        self.thread = Thread(target=self.read, daemon=True)
        self.thread.start()

    def read(self):
        while not self.stopped.is_set():
            request = self.requests.get()
            if request is None or self.stopped.is_set():
                return
            try:
                result = self.sensors.sample(self.groups)
            except Exception:
                result = {group: {"status": "failed", "reason": "reader_error"} for group in self.groups}
            self.results.put((request, result))

    def close(self):
        self.stopped.set()
        try:
            self.requests.put_nowait(None)
        except Full:
            pass


def collect(config, stopped, *, sensors=None, backup_command=None):
    run_id = uuid4().hex
    boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    config.output.mkdir(parents=True, exist_ok=True)
    sensors = sensors or Sensors(storage=config.output)
    groups = tuple(group for group in config.groups if group != "kernel_events")
    start = time.monotonic()
    sequence = 0
    backup = journal = sampler = None
    with RunWriter(config.output, run_id, config.rotation, config.sync_interval) as writer:
        def emit(kind, payload, *, mirror=True):
            nonlocal sequence
            sequence += 1
            record = {"schema_version": SCHEMA, "kind": kind, "run_id": run_id,
                      "sequence": sequence, "boot_id": boot_id, "utc": utc(),
                      "elapsed_seconds": round(time.monotonic() - start, 6), "payload": payload}
            writer.append(record)
            if backup is not None and mirror:
                backup.offer(record)
            return record

        try:
            heartbeat_interval = config.backup.heartbeat_interval if config.backup else None
            header = emit("header", {"collector_version": VERSION, "host_label": config.label, "groups": config.groups,
                            "kernel": os.uname().release, "interval_seconds": config.interval,
                            "duration_seconds": config.duration, "rotation": asdict(config.rotation),
                            "sync_interval_seconds": config.sync_interval, "backup_enabled": config.backup is not None,
                            "heartbeat_interval_seconds": heartbeat_interval})
            if config.backup is not None:
                backup = BackupSender(config.backup, run_id, config.duration, backup_command)
                backup.offer(header)
            print(writer.path, flush=True)
            if "kernel_events" in config.groups:
                journal = KernelJournal(via_sudo=config.kernel_journal_via_sudo)
                emit("source_status", {"source": "kernel_events", **journal.status})
            sampler = Sampler(sensors, groups) if groups else None
            missed, pending = run_loop(config, stopped, journal, sampler, backup, emit, start)
            if journal is not None:
                journal.close()
                for event in journal.drain():
                    emit("event", event)
                if journal.status["status"] == "available" and journal.child.returncode not in (0, -15):
                    emit("source_status", {"source": "kernel_events", "status": "failed",
                                           "reason": "journal_follower_exited"})
                journal = None
            emit("outcome", {"status": "stopped" if stopped.is_set() else "completed",
                             "skipped_ticks_total": missed, "sample_pending_at_stop": pending})
            if backup is not None:
                emit("backup_status", backup.close(), mirror=False)
                backup = None
        finally:
            if sampler is not None:
                sampler.close()
            if journal is not None:
                journal.close()
            if backup is not None:
                backup.close()
    return 0


def run_loop(config, stopped, journal, sampler, backup, emit, start):
    end = start + config.duration
    interval = config.backup.heartbeat_interval if config.backup else None
    heartbeat = start + interval if interval else float("inf")
    tick = start if sampler is not None else float("inf")
    previous = None
    busy = False
    skipped = missed = 0
    beat_sequence = 0
    reported_backup_failure = False
    while True:
        now = time.monotonic()
        if busy:
            try:
                (observed_at, issue_utc, queued_skips), metrics = sampler.results.get_nowait()
            except Empty:
                pass
            else:
                emit("sample", {"metrics": metrics, "observed_utc": issue_utc,
                                "observed_elapsed_seconds": observed_at - start,
                                "skipped_ticks": queued_skips,
                                "interval_seconds": None if previous is None else observed_at - previous})
                busy = False
                previous = observed_at
        if stopped.is_set() or now >= end:
            return missed, busy
        if backup is not None and backup.abort.is_set() and not reported_backup_failure:
            emit("backup_status", backup.status(), mirror=False)
            reported_backup_failure = True
        if now >= heartbeat:
            beat_sequence += 1
            emit("heartbeat", {"heartbeat_sequence": beat_sequence})
            heartbeat += (int((now - heartbeat) // interval) + 1) * interval
        if journal is not None:
            for event in journal.drain():
                emit("event", event)
        if now >= tick:
            elapsed_ticks = int((now - tick) // config.interval) + 1
            tick += elapsed_ticks * config.interval
            skipped += elapsed_ticks - 1
            missed += elapsed_ticks - 1
            if busy:
                skipped += 1
                missed += 1
            else:
                sampler.requests.put_nowait((now, utc(), skipped))
                skipped = 0
                busy = True
        # Checking worker results at 10 Hz avoids coupling deadlines to kernel or SSH reads.
        stopped.wait(max(0, min(end, tick, heartbeat, time.monotonic() + 0.1) - time.monotonic()))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="vitals")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("collect").add_argument("--config", required=True, type=Path)
    summary = commands.add_parser("summarize")
    summary.add_argument("run", type=Path)
    summary.add_argument("--backup", type=Path)
    commands.add_parser("receive", help="read a monitor stream on the receiving host")
    args = parser.parse_args(argv)
    try:
        if args.command == "receive":
            return receiver(sys.stdin.fileno(), sys.stdout.fileno())
        if args.command == "summarize":
            result = read_summary(args.run)
            if args.backup:
                backed_up = read_summary(args.backup)
                if result["run_id"] != backed_up["run_id"]:
                    raise ValueError("Backup run ID does not match the local run")
                result = {"local": result, "backup": backed_up}
            print(json.dumps(result, indent=2))
            return 0
        stop = Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
        return collect(load(args.config), stop)
    except (EOFError, OSError, ValueError) as error:
        print(f"vitals: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
