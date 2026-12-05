"""Witnesses for the standalone monitor."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from host_vitals.config import Rotation, load
from host_vitals.records import RunWriter, encode, read_summary
from host_vitals.sensors import Sensors

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "docs/monitoring/host-vitals-config.example.json"
RUN = "a" * 32


def fixture_record(sequence, kind="sample"):
    return {"schema_version": "1.0", "kind": kind, "sequence": sequence,
            "run_id": RUN, "utc": "2026-12-05T00:00:00Z",
            "payload": {"status": "completed"} if kind == "outcome" else {}}


class FixtureCase(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def config(self, value=None):
        path = self.root / "config.json"
        path.write_text(EXAMPLE.read_text() if value is None else json.dumps(value))
        return path

    def test_config_and_relative_output(self):
        config = load(self.config())
        self.assertIsNone(config.backup)
        self.assertFalse(config.kernel_journal_via_sudo)
        self.assertEqual(config.output, self.root / "host-vitals-results")
        raw = json.loads(EXAMPLE.read_text())
        raw["remote_backup"]["enabled"] = True
        raw["remote_backup"]["output_directory"] = None
        with self.assertRaises(ValueError):
            load(self.config(raw))
        raw["remote_backup"]["enabled"] = False
        raw["collection"]["duration_seconds"] = True
        with self.assertRaises(ValueError):
            load(self.config(raw))
        raw["collection"]["duration_seconds"] = 1
        raw["host"]["unexpected"] = True
        with self.assertRaises(ValueError):
            load(self.config(raw))

    def test_opt_in_sudo_journal_config(self):
        raw = json.loads(EXAMPLE.read_text())
        raw["host"].pop("kernel_journal_via_sudo")
        self.assertFalse(load(self.config(raw)).kernel_journal_via_sudo)
        raw["host"]["kernel_journal_via_sudo"] = True
        self.assertTrue(load(self.config(raw)).kernel_journal_via_sudo)
        raw["host"]["kernel_journal_via_sudo"] = "true"
        with self.assertRaises(ValueError):
            load(self.config(raw))

    def test_cpu_known_percentages_and_reset(self):
        (self.root / "pressure").mkdir()
        (self.root / "pressure/cpu").write_text("some avg10=2.25 avg60=0.50 avg300=0.10 total=42\n")
        stat = self.root / "stat"
        sampler = Sensors(proc=self.root)
        stat.write_text("cpu 10 10 10 100 10 0 0 0 50 50\n")
        self.assertEqual(sampler.cpu()["utilization"]["status"], "unavailable")
        stat.write_text("cpu 40 10 10 160 20 0 0 0 80 50\n")
        sample = sampler.cpu()
        self.assertEqual(sample["utilization"], {"status": "available", "busy_percent": 30, "iowait_percent": 10})
        self.assertEqual(sample["pressure"]["value"]["some"], {"avg10_percent": 2.25, "total_us": 42})
        stat.write_text("cpu 1 1 1 1 1\n")
        self.assertEqual(sampler.cpu()["utilization"]["status"], "unavailable")

    def test_memory_rates_and_thermal_package_deduplication(self):
        def write(name, value):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value)

        write("meminfo", "MemAvailable: 4096 kB\nSwapTotal: 2048 kB\nSwapFree: 1024 kB\n")
        write("vmstat", "pswpin 10\npswpout 20\n")
        write("class/hwmon/hwmon0/name", "coretemp")
        write("class/hwmon/hwmon0/temp1_label", "Package id 0")
        write("class/hwmon/hwmon0/temp1_input", "47250")
        for number in range(2):
            base = f"devices/system/cpu/cpu{number}"
            write(f"{base}/topology/physical_package_id", "0")
            write(f"{base}/thermal_throttle/package_throttle_count", "7")
        times = iter((10, 12, 14))
        sensor = Sensors(proc=self.root, sys=self.root, clock=lambda: next(times))
        first = sensor.memory()
        self.assertEqual(first["gauges_bytes"]["value"]["MemAvailable"], 4194304)
        self.assertIsNone(first["swap_pages_per_second"])
        write("vmstat", "pswpin 14\npswpout 26\n")
        self.assertEqual(sensor.memory()["swap_pages_per_second"], {"pswpin": 2, "pswpout": 3})
        write("vmstat", "pswpin 1\npswpout 1\n")
        self.assertIsNone(sensor.memory()["swap_pages_per_second"])
        thermal = sensor.thermal()
        self.assertEqual(thermal["temperatures"][0]["celsius"]["value"], 47.25)
        self.assertEqual(len(thermal["package_throttles"]), 1)
        self.assertEqual(thermal["package_throttles"][0]["count"]["value"], 7)

    def test_drm_identity_and_no_fixed_card_number(self):
        root = self.root / "class/drm"
        card = root / "card3"
        device = self.root / "pci/0000:00:02.0"
        driver = self.root / "drivers/i915"
        for path in (card, device, driver, root / "card3-eDP-1"):
            path.mkdir(parents=True)
        (card / "device").symlink_to(device)
        (device / "driver").symlink_to(driver)
        (card / "gt_cur_freq_mhz").write_text("700")
        status = root / "card3-eDP-1/status"
        status.write_text("connected")
        sensor = Sensors(proc=self.root, sys=self.root)
        gpu, = sensor.graphics()["devices"]
        self.assertEqual(gpu["device"]["value"], "0000:00:02.0")
        self.assertEqual(gpu["driver"]["value"], "i915")
        self.assertEqual(gpu["frequency_mhz"]["value"], 700)
        self.assertEqual(gpu["connectors"]["eDP-1"]["value"], "connected")
        status.unlink()
        self.assertEqual(sensor.graphics()["devices"][0]["connectors"]["eDP-1"]["reason"], "missing")
        self.assertEqual(sensor.sample(("cpu",))["cpu"]["value"]["ticks"]["reason"], "missing")

    def test_rotation_boundary_total_and_unrelated_file(self):
        records = [fixture_record(i) for i in range(1, 6)]
        size = len(encode(records[0]))
        with RunWriter(self.root, RUN, Rotation(2 * size, 4, 3 * size), 30) as writer:
            unrelated = writer.path / "operator-note.txt"
            unrelated.touch()
            for record in records[:2]:
                writer.append(record)
            self.assertEqual(writer.current.stat().st_size, 2 * size)
            self.assertEqual(writer.index, 1)
            for record in records[2:]:
                writer.append(record)
            with self.assertRaisesRegex(ValueError, "segment byte limit"):
                writer.append({"text": "x" * (2 * size)})
        summary = read_summary(self.root / RUN)
        self.assertEqual((summary["first_sequence"], summary["last_sequence"]), (3, 5))
        self.assertEqual(summary["outcome"], "interrupted")
        self.assertTrue(unrelated.is_file())

    def test_rotation_segment_count_and_summary_corruption(self):
        size = len(encode(fixture_record(1)))
        with RunWriter(self.root, RUN, Rotation(size, 1, 4 * size), 30) as writer:
            writer.append(fixture_record(1))
            writer.append(fixture_record(2))
        self.assertEqual(read_summary(writer.path)["first_sequence"], 2)
        with writer.current.open("ab") as stream:
            stream.write(b'{"fragment":')
        self.assertTrue(read_summary(writer.path)["partial_final_line"])
        with writer.current.open("ab") as stream:
            stream.write(b'\n')
        with self.assertRaisesRegex(ValueError, "Invalid record"):
            read_summary(writer.path)

    def test_interrupted_disposable_capture(self):
        raw = json.loads(EXAMPLE.read_text())
        raw["host"]["metric_groups"] = ["cpu"]
        raw["collection"].update(interval_seconds=0.05, duration_seconds=10)
        command = [sys.executable, "-B", "-m", "host_vitals", "collect",
                   "--config", str(self.config(raw))]
        with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, cwd=ROOT) as proc:
            try:
                run = Path(proc.stdout.readline().strip())
                self.assertTrue(run.is_dir())
            finally:
                proc.kill()
                proc.wait(timeout=3)
        result = read_summary(run)
        self.assertEqual(result["outcome"], "interrupted")
        self.assertTrue(result["header_retained"])


if __name__ == "__main__":
    unittest.main()
