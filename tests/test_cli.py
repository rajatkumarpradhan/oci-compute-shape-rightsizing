"""The command line: exit codes, JSON output and the written report."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from shapefit.cli import main


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.metrics = self.root / "metrics.json"
        self.catalog = self.root / "catalog.json"
        self.metrics.write_text(
            json.dumps(
                {
                    "collected_at": "2026-12-21T00:00:00Z",
                    "instances": [
                        {
                            "instance_id": "ocid1.instance.oc1.test.a",
                            "name": "web-01",
                            "shape": "VM.Standard.E5.Flex",
                            "ocpus": 8,
                            "memory_gb": 64,
                            "window_hours": 4,
                            "samples": [
                                {"ts": f"2026-12-14T0{hour}:00:00Z", "cpu_pct": 10.0, "mem_pct": 20.0}
                                for hour in range(4)
                            ],
                        }
                    ],
                }
            )
        )
        self.catalog.write_text(
            json.dumps(
                {
                    "shapes": [
                        {
                            "name": "VM.Standard.E5.Flex",
                            "family": "E5",
                            "flexible": True,
                            "min_ocpus": 1,
                            "max_ocpus": 64,
                            "ocpu_step": 1,
                            "min_memory_gb": 1,
                            "max_memory_gb": 1024,
                            "price_per_ocpu_hour": 0.03,
                            "price_per_gb_hour": 0.002,
                        }
                    ]
                }
            )
        )

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, *args):
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_text_report_exits_zero(self):
        code, out, _ = self._run(str(self.metrics), "--catalog", str(self.catalog))
        self.assertEqual(code, 0)
        self.assertIn("compute shape rightsizing report", out)

    def test_json_report_parses(self):
        code, out, _ = self._run(str(self.metrics), "--catalog", str(self.catalog), "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["summary"]["instances"], 1)

    def test_writes_the_report_to_a_file(self):
        target = self.root / "report.json"
        code, _, _ = self._run(
            str(self.metrics), "--catalog", str(self.catalog), "--out", str(target)
        )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(target.read_text())["summary"]["instances"], 1)

    def test_missing_metrics_file_is_a_usage_error(self):
        code, _, err = self._run(str(self.root / "absent.json"), "--catalog", str(self.catalog))
        self.assertEqual(code, 1)
        self.assertIn("cannot read", err)

    def test_missing_catalog_file_is_a_usage_error(self):
        code, _, err = self._run(str(self.metrics), "--catalog", str(self.root / "absent.json"))
        self.assertEqual(code, 1)
        self.assertIn("cannot read", err)

    def test_fail_on_high_with_only_medium_findings_exits_zero(self):
        # four samples under the 72 hour minimum means one medium finding
        code, _, _ = self._run(
            str(self.metrics), "--catalog", str(self.catalog), "--fail-on", "high"
        )
        self.assertEqual(code, 0)

    def test_fail_on_medium_with_a_medium_finding_exits_two(self):
        code, _, _ = self._run(
            str(self.metrics), "--catalog", str(self.catalog), "--fail-on", "medium"
        )
        self.assertEqual(code, 2)

    def test_min_window_flag_removes_the_finding(self):
        code, _, _ = self._run(
            str(self.metrics),
            "--catalog",
            str(self.catalog),
            "--min-window-hours",
            "1",
            "--fail-on",
            "medium",
        )
        self.assertEqual(code, 0)
