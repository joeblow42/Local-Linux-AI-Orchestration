"""Bounded run files and readback without a final manifest."""
from collections import Counter, deque
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time

SEGMENT = re.compile(r"part-[0-9]{8,}\.jsonl")
RUN_ID = re.compile(r"[a-f0-9]{32}")
SCHEMA = "1.0"


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def encode(record):
    return (json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n").encode()


class RunWriter:
    def __init__(self, root, run_id, rotation, sync_interval):
        if not RUN_ID.fullmatch(run_id):
            raise ValueError("Invalid run ID")
        self.path = root / run_id
        self.path.mkdir(mode=0o700)
        self.rotation = rotation
        self.sync_interval = sync_interval
        self.last_sync = time.monotonic()
        self.parts = deque()
        self.total = 0
        self.size = 0
        self.index = 0
        self.file = None
        self.current = None
        self.directory_dirty = True

    def sync(self):
        if self.file is not None:
            os.fdatasync(self.file.fileno())
        if self.directory_dirty:
            directory = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
            self.directory_dirty = False
        self.last_sync = time.monotonic()

    def close(self):
        if self.file is not None:
            try:
                self.sync()
            finally:
                self.file.close()
                self.file = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def append(self, record):
        data = encode(record)
        length = len(data)
        limits = self.rotation
        if length > limits.max_segment_bytes:
            raise ValueError("Record exceeds the segment byte limit")

        rotate = self.file is None or self.size + length > limits.max_segment_bytes
        if rotate and self.file is not None:
            self.close()
            self.parts.append((self.current, self.size))
        active = 1
        while (len(self.parts) + active > limits.max_segments
               or self.total + length > limits.max_total_bytes):
            path, size = self.parts.popleft()
            path.unlink()
            self.directory_dirty = True
            self.total -= size
        if rotate:
            self.index += 1
            self.current = self.path / f"part-{self.index:08}.jsonl"
            self.file = self.current.open("xb", buffering=0)
            self.directory_dirty = True
            self.size = 0

        written = self.file.write(data)
        if written != length:
            raise OSError("Short write to run file")
        self.size += length
        self.total += length
        if time.monotonic() - self.last_sync >= self.sync_interval:
            self.sync()


def read_summary(path):
    parts = sorted((p for p in path.iterdir() if SEGMENT.fullmatch(p.name) and p.is_file()),
                   key=lambda p: int(p.stem[5:]))
    if not parts:
        raise ValueError("No run segments found")
    counts = Counter()
    first = last = outcome = header = None
    backup_status = None
    gaps = 0
    truncated = False
    for part in parts:
        with part.open("rb") as stream:
            for number, line in enumerate(stream, 1):
                if not line.endswith(b"\n") and part == parts[-1]:
                    truncated = True
                    break
                try:
                    record = json.loads(line)
                    if not line.endswith(b"\n") or record["schema_version"] != SCHEMA:
                        raise ValueError
                    sequence = record["sequence"]
                    kind = record["kind"]
                    if (type(sequence) is not int or sequence < 1 or not isinstance(kind, str)
                            or not isinstance(record["utc"], str) or not isinstance(record["run_id"], str)
                            or not RUN_ID.fullmatch(record["run_id"]) or not isinstance(record["payload"], dict)):
                        raise ValueError
                    if kind == "outcome" and not isinstance(record["payload"].get("status"), str):
                        raise ValueError
                    if last and (sequence <= last["sequence"] or record["run_id"] != last["run_id"]):
                        raise ValueError
                    if last:
                        gaps += sequence - last["sequence"] - 1
                except (ValueError, UnicodeError, KeyError, TypeError) as error:
                    raise ValueError(f"Invalid record in {part.name}, line {number}") from error
                counts[kind] += 1
                first = first or record
                last = record
                if kind == "header":
                    header = record
                elif kind == "outcome":
                    outcome = record
                elif kind == "backup_status":
                    backup_status = record["payload"]
    return {
        "run_id": last["run_id"] if last else None,
        "first_sequence": first["sequence"] if first else None,
        "last_sequence": last["sequence"] if last else None,
        "last_utc": last["utc"] if last else None,
        "last_received_utc": last.get("received_utc") if last else None,
        "counts": dict(counts), "interior_sequence_gaps": gaps,
        "partial_final_line": truncated, "header_retained": header is not None,
        "outcome": outcome["payload"]["status"] if outcome else "interrupted",
        "backup": backup_status,
    }
