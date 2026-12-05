"""One outbound SSH stream and its passive, bounded receiver."""
from dataclasses import asdict
import json
import math
import os
from pathlib import Path
from queue import Empty, Full, Queue
import select
import subprocess
from threading import Event, Lock, Thread
import time

from .config import Rotation, fields, positive, string
from .records import RunWriter, SCHEMA, RUN_ID, encode, utc

MAX_LINE = 64 * 1024
QUEUE_SIZE = 128
RECORD_KINDS = {"header", "sample", "event", "source_status", "heartbeat", "outcome"}


class Wire:
    def __init__(self, reader, writer):
        self.reader = reader
        self.writer = writer
        self.pending = bytearray()
        os.set_blocking(reader, False)
        os.set_blocking(writer, False)

    def read(self, deadline):
        while True:
            newline = self.pending.find(b"\n")
            if newline != -1:
                line = bytes(self.pending[:newline + 1])
                del self.pending[:newline + 1]
                return line
            if len(self.pending) >= MAX_LINE:
                raise ValueError("Backup record exceeds wire limit")
            if not select.select([self.reader], [], [], max(0, deadline - time.monotonic()))[0]:
                raise TimeoutError("Backup read deadline expired")
            try:
                chunk = os.read(self.reader, MAX_LINE - len(self.pending))
            except BlockingIOError:
                continue
            if not chunk:
                if self.pending:
                    raise EOFError("Interrupted backup record")
                return None
            self.pending.extend(chunk)

    def write(self, value, deadline):
        data = memoryview(value)
        if len(data) > MAX_LINE:
            raise ValueError("Backup record exceeds wire limit")
        while data:
            if not select.select([], [self.writer], [], max(0, deadline - time.monotonic()))[1]:
                raise TimeoutError("Backup write deadline expired")
            try:
                length = os.write(self.writer, data)
            except BlockingIOError:
                continue
            if length == 0:
                raise BrokenPipeError("Backup transport closed")
            data = data[length:]


def receiver(reader, writer):
    wire = Wire(reader, writer)
    setup = wire.read(time.monotonic() + 30)
    if setup is None:
        return 1
    info = fields(json.loads(setup), "schema_version run_id output rotation sync_interval duration", "backup setup")
    if info["schema_version"] != SCHEMA or not RUN_ID.fullmatch(string(info["run_id"], "run ID")):
        raise ValueError("Unsupported backup setup")
    root = Path(string(info["output"], "backup output"))
    if not root.is_absolute() or not root.is_dir():
        raise ValueError("Backup receiver needs an existing absolute output directory")
    rotation = Rotation.parse(info["rotation"])
    duration = positive(info["duration"], "receiver duration")
    sync = positive(info["sync_interval"], "receiver sync interval")
    deadline = time.monotonic() + duration
    previous = 0
    with RunWriter(root, info["run_id"], rotation, sync) as log:
        wire.write(b"READY\n", deadline)
        while time.monotonic() < deadline:
            line = wire.read(deadline)
            if line is None:
                break
            record = fields(json.loads(line), "schema_version kind run_id sequence boot_id utc elapsed_seconds payload",
                            "backup record")
            sequence = record["sequence"]
            elapsed = record["elapsed_seconds"]
            if (record["schema_version"] != SCHEMA or record["run_id"] != info["run_id"]
                    or type(sequence) is not int or sequence <= previous
                    or not isinstance(record["kind"], str) or record["kind"] not in RECORD_KINDS
                    or not isinstance(record["payload"], dict)
                    or type(elapsed) not in (int, float) or not 0 <= elapsed <= 2**31 + 60
                    or not math.isfinite(elapsed)):
                raise ValueError("Invalid backup record")
            string(record["utc"], "record UTC")
            string(record["boot_id"], "boot ID")
            log.append({**record, "received_utc": utc()})
            wire.write(f"ACK {sequence}\n".encode(), deadline)
            previous = sequence
    wire.write(f"DONE {previous}\n".encode(), time.monotonic() + 1)
    return 0


def ssh_command(backup):
    command = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
               "-o", "ClearAllForwardings=yes", "-o", f"ConnectTimeout={math.ceil(backup.connect_timeout)}"]
    if backup.username is not None:
        command.extend(("-l", backup.username))
    if backup.port is not None:
        command.extend(("-p", str(backup.port)))
    command.extend(("--", backup.host, "python3 -B -m host_vitals receive"))
    return command


class BackupSender:
    def __init__(self, settings, run_id, duration, command=None):
        self.settings = settings
        self.queue = Queue(maxsize=QUEUE_SIZE)
        self.finish = Event()
        self.abort = Event()
        self.lock = Lock()
        self.error = None
        self.acknowledged = 0
        self.process = None
        self.setup = {"schema_version": SCHEMA, "run_id": run_id, "output": str(settings.output),
                      "rotation": asdict(settings.rotation), "sync_interval": settings.sync_interval,
                      "duration": duration + max(15, settings.write_timeout + 2)}
        self.thread = Thread(target=self.transfer, args=(command or ssh_command(settings),), daemon=True)
        self.thread.start()

    def fail(self, reason):
        with self.lock:
            if self.error is None:
                self.error = reason
        self.abort.set()

    def offer(self, record):
        if self.abort.is_set():
            return
        try:
            self.queue.put_nowait(record)
        except Full:
            self.fail("backup queue exhausted")

    def transfer(self, command):
        try:
            self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.DEVNULL)
            with self.process as child:
                try:
                    self.exchange(child)
                finally:
                    if child.poll() is None:
                        child.kill()
        except (EOFError, OSError, ValueError, subprocess.TimeoutExpired) as error:
            self.fail(str(error))

    def exchange(self, child):
        wire = Wire(child.stdout.fileno(), child.stdin.fileno())
        connect = time.monotonic() + self.settings.connect_timeout
        wire.write(encode(self.setup), connect)
        if wire.read(connect) != b"READY\n":
            raise OSError("Backup receiver did not confirm readiness")
        while not self.abort.is_set():
            try:
                record = self.queue.get(timeout=0.05)
            except Empty:
                if self.finish.is_set():
                    break
                continue
            deadline = time.monotonic() + self.settings.write_timeout
            wire.write(encode(record), deadline)
            sequence = record["sequence"]
            if wire.read(deadline) != f"ACK {sequence}\n".encode():
                raise OSError("Backup receiver did not acknowledge the record")
            self.acknowledged = sequence
        if self.abort.is_set():
            return
        child.stdin.close()
        final = wire.read(time.monotonic() + self.settings.write_timeout)
        if final != f"DONE {self.acknowledged}\n".encode():
            raise OSError("Backup receiver did not confirm final sync")
        if child.wait(timeout=self.settings.write_timeout) != 0:
            raise OSError("Backup receiver exited unsuccessfully")

    def status(self):
        with self.lock:
            return {"status": "failed" if self.error else "completed" if self.finish.is_set()
                    and not self.thread.is_alive() else "streaming",
                    "reason": self.error, "last_acknowledged_sequence": self.acknowledged}

    def close(self):
        self.finish.set()
        self.thread.join(self.settings.connect_timeout + self.settings.write_timeout + 1)
        if self.thread.is_alive():
            self.fail("backup shutdown deadline expired")
            process = self.process
            if process is not None and process.poll() is None:
                process.kill()
            self.thread.join(timeout=1)
        return self.status()
