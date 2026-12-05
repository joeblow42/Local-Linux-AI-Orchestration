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
