"""Check passive backup failure paths and independent heartbeat timing."""
from contextlib import redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from host_vitals.__main__ import collect
from host_vitals.backup import BackupSender, ssh_command
from host_vitals.config import load
from host_vitals.journal import journal_command, selected_event
from host_vitals.records import encode, read_summary
from test_host_vitals import EXAMPLE, fixture_record

RECEIVER = [sys.executable, "-B", "-m", "host_vitals", "receive"]


class BackupCase(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        remote = self.root / "remote"
        remote.mkdir()
        raw = json.loads(EXAMPLE.read_text())
        raw["host"]["metric_groups"] = ["cpu"]
        raw["collection"].update(interval_seconds=0.05, duration_seconds=0.5)
        raw["remote_backup"].update(enabled=True, output_directory=str(remote))
        raw["remote_backup"]["heartbeat"].update(enabled=True, interval_seconds=0.07)
        raw["remote_backup"]["ssh"].update(write_timeout_seconds=0.1)
        config = self.root / "config.json"
        config.write_text(json.dumps(raw))
        self.config = load(config)

    def capture(self, **kw):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(collect(self.config, Event(), **kw), 0)
        run = Path(output.getvalue().strip())
        return read_summary(run), self.config.backup.output / run.name

    def test_heartbeat_continues_while_sensor_is_stalled(self):
        release = Event()

        class Stalled:
            def sample(self, groups):
                release.wait(timeout=3)
                return {}

        try:
            local, remote_path = self.capture(sensors=Stalled(), backup_command=RECEIVER)
        finally:
            release.set()
        remote = read_summary(remote_path)
        self.assertEqual(local["backup"]["status"], "completed")
        self.assertEqual(remote["outcome"], "completed")
        self.assertEqual(remote["interior_sequence_gaps"], 0)
        self.assertGreaterEqual(remote["counts"]["heartbeat"], 3)
        self.assertNotIn("sample", remote["counts"])
        self.assertIsNotNone(remote["last_received_utc"])
        self.assertEqual(local["backup"]["last_acknowledged_sequence"], remote["last_sequence"])

    def test_failed_receiver_preserves_local_collection(self):
        blocked = [sys.executable, "-c",
                   'import sys,time; sys.stdin.readline(); print("READY",flush=True); time.sleep(3)']
        local, _ = self.capture(backup_command=blocked)
        self.assertEqual(local["backup"]["status"], "failed")
        self.assertGreater(local["counts"]["sample"], 2)
        self.assertEqual(local["outcome"], "completed")

    def test_heartbeat_disabled_and_ssh_options(self):
        self.config = replace(self.config, backup=replace(self.config.backup, heartbeat_interval=None))
        local, remote_path = self.capture(backup_command=RECEIVER)
        remote = read_summary(remote_path)
        self.assertNotIn("heartbeat", remote["counts"])
        self.assertGreaterEqual(remote["counts"]["sample"], 2)
        self.assertEqual(local["backup"]["status"], "completed")
        command = ssh_command(self.config.backup)
        self.assertIn("StrictHostKeyChecking=yes", command)
        self.assertIn("bodhi-basement", command)
        self.assertEqual(command[-2], "basement")

    def test_receiver_rejects_missing_target_and_retains_before_partial_record(self):
        settings = replace(self.config.backup, output=self.root / "missing")
        sender = BackupSender(settings, "a" * 32, 1, RECEIVER)
        self.assertEqual(sender.close()["status"], "failed")
        self.assertFalse(settings.output.exists())
        with subprocess.Popen(RECEIVER, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as child:
            setup = {"schema_version": "1.0", "run_id": "a" * 32,
                     "output": str(self.config.backup.output), "sync_interval": 30, "duration": 3,
                     "rotation": {"max_segment_bytes": 4096, "max_segments": 2, "max_total_bytes": 8192}}
            record = {**fixture_record(1), "boot_id": "test", "elapsed_seconds": 0}
            result, error = child.communicate(encode(setup) + encode(record) + b'{"part":', timeout=4)
            self.assertEqual(child.returncode, 1, error)
            self.assertEqual(result, b"READY\nACK 1\n")
        remote = read_summary(self.config.backup.output / ("a" * 32))
        self.assertEqual(remote["last_sequence"], 1)
        self.assertEqual(remote["outcome"], "interrupted")

    def test_sudo_wraps_only_kernel_journalctl(self):
        self.assertEqual(journal_command(False)[0], "journalctl")
        command = journal_command(True)
        self.assertEqual(command[:6],
                         ["/usr/bin/sudo", "-n", "-u", "root", "--", "/usr/bin/journalctl"])
        self.assertEqual(command[6:], ["-k", "-b", "-q", "--no-pager", "-o", "json"])

    def test_kernel_events_are_categorized_without_reporting_raw_messages(self):
        event = selected_event('{"MESSAGE":"i915 GPU hang with extra details","__REALTIME_TIMESTAMP":"123"}')
        self.assertEqual(event["category"], "graphics_hang_or_reset")
        self.assertEqual(event["journal_realtime_us"], "123")
        self.assertNotIn("MESSAGE", event)
        self.assertIsNone(selected_event('{"MESSAGE":"normal startup response"}'))


if __name__ == "__main__":
    unittest.main()
