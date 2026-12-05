"""Bounded capture of selected kernel event categories."""
import json
from queue import Empty, Full, Queue
import re
import subprocess
from threading import Thread
import time

MATCHES = (
    ("graphics_hang_or_reset", r"(?:i915|\bdrm\b|\bGPU\b).*(?:hang|reset|wedged)"),
    ("display_link_or_underrun", r"(?:display|i915|\bdrm\b|\beDP\b|\bHDMI\b).*(?:underrun|link.*(?:fail|error))"),
    ("thermal", r"(?:thermal|temperature).*(?:throttl|critical|threshold)"),
    ("hardware_error", r"(?:hardware error|machine check|\bMCE\b)"),
    ("out_of_memory", r"(?:out of memory|oom-kill|invoked oom-killer)"),
    ("storage_error", r"(?:I/O error|EXT4-fs error|nvme.*(?:timeout|reset|error))"),
)
PATTERNS = tuple((name, re.compile(pattern, re.I)) for name, pattern in MATCHES)
JOURNAL_FLAGS = ["-k", "-b", "-q", "--no-pager", "-o", "json"]


def journal_command(via_sudo):
    if via_sudo:
        return ["/usr/bin/sudo", "-n", "-u", "root", "--", "/usr/bin/journalctl", *JOURNAL_FLAGS]
    return ["journalctl", *JOURNAL_FLAGS]


def selected_event(raw):
    entry = json.loads(raw)
    message = entry.get("MESSAGE")
    if not isinstance(message, str):
        return None
    for name, pattern in PATTERNS:
        if pattern.search(message):
            return {"category": name, "journal_realtime_us": entry.get("__REALTIME_TIMESTAMP"),
                    "journal_monotonic_us": entry.get("__MONOTONIC_TIMESTAMP")}
    return None


class KernelJournal:
    def __init__(self, via_sudo=False):
        self.queue = Queue(maxsize=32)
        access = "sudo_journalctl" if via_sudo else "operator"
        self.status = {"status": "unavailable", "reason": "no_visible_kernel_records", "access": access}
        command = journal_command(via_sudo)
        self.child = None
        self.thread = None
        try:
            probe = subprocess.run([*command, "-n", "1"], capture_output=True, timeout=2, check=True)
            if not probe.stdout:
                return
            self.child = subprocess.Popen([*command, "-n", "0", "-f"], stdout=subprocess.PIPE,
                                          stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            self.status["reason"] = "journal_probe_failed"
            return
        self.status = {"status": "available", "access": access}
        self.thread = Thread(target=self.read, daemon=True)
        self.thread.start()

    def read(self):
        last = float("-inf")
        dropped = 0
        oversized = False
        while line := self.child.stdout.readline(65537):
            complete = line.endswith(b"\n")
            if oversized or not complete:
                oversized = not complete
                continue
            try:
                event = selected_event(line)
            except (ValueError, AttributeError):
                continue
            if event is None:
                continue
            now = time.monotonic()
            if now - last < 1:
                dropped += 1
                continue
            try:
                self.queue.put_nowait({**event, "prior_suppressed_events": dropped})
            except Full:
                dropped += 1
            else:
                dropped = 0
                last = now
        if dropped:
            try:
                self.queue.put_nowait({"category": "suppression", "prior_suppressed_events": dropped})
            except Full:
                pass

    def drain(self):
        while True:
            try:
                yield self.queue.get_nowait()
            except Empty:
                return

    def close(self):
        if self.child is None:
            return
        if self.child.poll() is None:
            self.child.terminate()
            try:
                self.child.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait()
        self.thread.join(timeout=1)
        self.child.stdout.close()
