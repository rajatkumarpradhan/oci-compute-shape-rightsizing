"""Catalog and metrics loading: every rejection path."""


import tempfile
import unittest
from pathlib import Path

from shapefit.catalog import CatalogError, Shape, load_catalog

from .helpers import E5

ENTRY = {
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


class MonthlyPriceTest(unittest.TestCase):
    def test_price_adds_ocpu_and_memory(self):
        self.assertEqual(E5.monthly(4, 64, 730), round(4 * 0.03 * 730 + 64 * 0.002 * 730, 2))

    def test_price_of_zero_size_is_zero(self):
        self.assertEqual(E5.monthly(0, 0, 730), 0.0)

    def test_price_scales_with_hours(self):
        self.assertAlmostEqual(E5.monthly(2, 16, 1), 2 * 0.03 + 16 * 0.002, places=2)


class AllowsTest(unittest.TestCase):
    def test_accepts_a_size_inside_the_bounds(self):
        self.assertTrue(E5.allows(8, 64))

    def test_rejects_more_memory_than_the_shape_allows(self):
        self.assertFalse(E5.allows(8, 2048))

    def test_rejects_an_ocpu_count_below_the_minimum(self):
        self.assertFalse(E5.allows(0, 16))

    def test_rejects_a_size_off_the_ocpu_step(self):
        shape = Shape(**{**E5.__dict__, "ocpu_step": 2})
        # steps are counted from the shape minimum, so 1, 3 and 5 are valid
        self.assertTrue(shape.allows(3, 32))
        self.assertFalse(shape.allows(4, 32))

    def test_fixed_shape_only_allows_its_own_size(self):
        from .helpers import FIXED

        self.assertTrue(FIXED.allows(4, 64))
        self.assertFalse(FIXED.allows(8, 64))


class LoadCatalogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "catalog.json"

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, payload):
        import json

        self.path.write_text(json.dumps(payload))
        return self.path

    def test_reads_a_shape(self):
        catalog = load_catalog(self._write({"shapes": [ENTRY]}))
        self.assertEqual(catalog.names(), ["VM.Standard.E5.Flex"])
        self.assertEqual(catalog.get("VM.Standard.E5.Flex").family, "E5")

    def test_missing_file_is_a_catalog_error(self):
        with self.assertRaises(CatalogError):
            load_catalog(Path(self.tmp.name) / "absent.json")

    def test_broken_json_is_a_catalog_error(self):
        self.path.write_text("{not json")
        with self.assertRaises(CatalogError):
            load_catalog(self.path)

    def test_empty_shape_list_is_rejected(self):
        with self.assertRaises(CatalogError):
            load_catalog(self._write({"shapes": []}))

    def test_missing_field_is_named(self):
        entry = {key: value for key, value in ENTRY.items() if key != "ocpu_step"}
        with self.assertRaises(CatalogError) as caught:
            load_catalog(self._write({"shapes": [entry]}))
        self.assertIn("ocpu_step", str(caught.exception))

    def test_duplicate_shape_is_rejected(self):
        with self.assertRaises(CatalogError):
            load_catalog(self._write({"shapes": [ENTRY, ENTRY]}))

    def test_negative_price_is_rejected(self):
        entry = {**ENTRY, "price_per_ocpu_hour": -1}
        with self.assertRaises(CatalogError):
            load_catalog(self._write({"shapes": [entry]}))

    def test_unknown_shape_lookup_returns_none(self):
        catalog = load_catalog(self._write({"shapes": [ENTRY]}))
        self.assertIsNone(catalog.get("VM.Standard.Z9.Flex"))


import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from shapefit.metrics import MetricsError, load_metrics, percentile

from .helpers import usage


def _snapshot(instances):
    return {"collected_at": "2026-12-21T00:00:00Z", "instances": instances}


def _instance(**overrides):
    base = {
        "instance_id": "ocid1.instance.oc1.test.a",
        "name": "web-01",
        "shape": "VM.Standard.E5.Flex",
        "ocpus": 8,
        "memory_gb": 64,
        "window_hours": 168,
        "samples": [
            {"ts": "2026-12-14T00:00:00Z", "cpu_pct": 10.0, "mem_pct": 20.0},
            {"ts": "2026-12-14T01:00:00Z", "cpu_pct": 30.0, "mem_pct": 40.0},
        ],
    }
    base.update(overrides)
    return base


class PercentileTest(unittest.TestCase):
    def test_single_value(self):
        self.assertEqual(percentile([7.0], 95), 7.0)

    def test_median_of_two_values_interpolates(self):
        self.assertAlmostEqual(percentile([10.0, 20.0], 50), 15.0)

    def test_p95_of_a_hundred_values(self):
        values = [float(index) for index in range(1, 101)]
        self.assertAlmostEqual(percentile(values, 95), 95.05)

    def test_rank_outside_the_range_is_rejected(self):
        with self.assertRaises(MetricsError):
            percentile([1.0], 101)

    def test_empty_input_is_rejected(self):
        with self.assertRaises(MetricsError):
            percentile([], 95)


class StatsTest(unittest.TestCase):
    def test_p95_and_max_come_from_the_cpu_series(self):
        stats = usage(cpu=10.0, mem=20.0, count=10).stats()
        self.assertEqual(stats.sample_count, 10)
        self.assertEqual(stats.max_cpu_pct, 10.0)
        self.assertEqual(stats.p95_mem_pct, 20.0)

    def test_burst_ratio_counts_samples_at_or_above_the_threshold(self):
        instance = usage(count=10)
        instance.samples[0] = type(instance.samples[0])(
            ts=instance.samples[0].ts, cpu_pct=90.0, mem_pct=20.0
        )
        stats = instance.stats(burst_threshold_pct=85.0)
        self.assertAlmostEqual(stats.burst_ratio, 0.1)

    def test_threshold_is_configurable(self):
        instance = usage(count=4, cpu=70.0)
        self.assertEqual(instance.stats(burst_threshold_pct=90.0).burst_ratio, 0.0)
        self.assertEqual(instance.stats(burst_threshold_pct=65.0).burst_ratio, 1.0)


class LoadMetricsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "metrics.json"

    def tearDown(self):
        self.tmp.cleanup()

    def _load(self, payload):
        import json

        self.path.write_text(json.dumps(payload))
        return load_metrics(self.path)

    def test_reads_collected_at_and_instances(self):
        collected_at, instances = self._load(_snapshot([_instance()]))
        self.assertEqual(collected_at, "2026-12-21T00:00:00Z")
        self.assertEqual(len(instances), 1)
        self.assertEqual(instances[0].name, "web-01")
        self.assertEqual(instances[0].samples[0].ts.tzinfo, timezone.utc)

    def test_missing_instances_is_rejected(self):
        with self.assertRaises(MetricsError):
            self._load({"collected_at": "2026-12-21T00:00:00Z"})

    def test_empty_samples_is_rejected(self):
        with self.assertRaises(MetricsError):
            self._load(_snapshot([_instance(samples=[])]))

    def test_percentage_above_hundred_is_rejected(self):
        sample = {"ts": "2026-12-14T00:00:00Z", "cpu_pct": 140.0, "mem_pct": 10.0}
        with self.assertRaises(MetricsError):
            self._load(_snapshot([_instance(samples=[sample])]))

    def test_bad_timestamp_is_rejected(self):
        sample = {"ts": "yesterday", "cpu_pct": 10.0, "mem_pct": 10.0}
        with self.assertRaises(MetricsError):
            self._load(_snapshot([_instance(samples=[sample])]))

    def test_zero_ocpus_is_rejected(self):
        with self.assertRaises(MetricsError):
            self._load(_snapshot([_instance(ocpus=0)]))

    def test_duplicate_instance_is_rejected(self):
        with self.assertRaises(MetricsError):
            self._load(_snapshot([_instance(), _instance()]))

    def test_missing_name_is_rejected(self):
        entry = _instance()
        del entry["name"]
        with self.assertRaises(MetricsError):
            self._load(_snapshot([entry]))

    def test_broken_json_is_rejected(self):
        self.path.write_text("[]")
        with self.assertRaises(MetricsError):
            load_metrics(self.path)
