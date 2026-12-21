"""The decision per instance, the report totals and the text rendering."""


import unittest

from shapefit.recommend import (
    BURSTY,
    DOWNSIZE,
    FIXED_SHAPE,
    INSUFFICIENT_DATA,
    NO_CHANGE,
    SCALE_UP,
    UNKNOWN_SHAPE,
    Policy,
    ceil_to,
    recommend,
    required_size,
)

from .helpers import CATALOG, E5, usage


class CeilToTest(unittest.TestCase):
    def test_rounds_up_to_the_next_step(self):
        self.assertEqual(ceil_to(3.2, 1), 4)

    def test_leaves_an_exact_multiple_alone(self):
        self.assertEqual(ceil_to(4, 1), 4)

    def test_handles_a_fractional_step(self):
        self.assertEqual(ceil_to(2.1, 0.5), 2.5)

    def test_rejects_a_zero_step(self):
        with self.assertRaises(ValueError):
            ceil_to(1, 0)


class PolicyTest(unittest.TestCase):
    def test_defaults_are_usable(self):
        policy = Policy()
        self.assertEqual(policy.target_utilization, 0.60)

    def test_zero_target_is_rejected(self):
        with self.assertRaises(ValueError):
            Policy(target_utilization=0)

    def test_negative_minimum_saving_is_rejected(self):
        with self.assertRaises(ValueError):
            Policy(min_savings_monthly=-1)


class RecommendTest(unittest.TestCase):
    def test_idle_instance_downsizes(self):
        result = recommend(usage(cpu=10.0, mem=20.0), CATALOG)
        self.assertEqual(result.status, DOWNSIZE)
        self.assertEqual((result.target_ocpus, result.target_memory_gb), (2.0, 22.0))
        self.assertGreater(result.savings_monthly, 0)
        self.assertEqual(result.savings_annual, round(result.savings_monthly * 12, 2))

    def test_saving_uses_the_billing_hours(self):
        result = recommend(usage(cpu=10.0, mem=20.0), CATALOG, Policy(billing_hours=100.0))
        self.assertAlmostEqual(
            result.savings_monthly,
            round(result.current_monthly - result.target_monthly, 2),
        )
        self.assertLess(result.current_monthly, 100.0)

    def test_memory_heavy_instance_is_limited_by_memory(self):
        result = recommend(usage(cpu=10.0, mem=40.0, memory_gb=128), CATALOG)
        self.assertEqual(result.status, DOWNSIZE)
        self.assertGreater(result.target_memory_gb, result.target_ocpus * 8)

    def test_overloaded_instance_scales_up(self):
        result = recommend(usage(cpu=90.0, mem=90.0), CATALOG)
        self.assertEqual(result.status, SCALE_UP)
        self.assertGreater(result.target_ocpus, result.current_ocpus)
        self.assertLess(result.savings_monthly, 0)

    def test_bursty_instance_is_left_alone(self):
        instance = usage(cpu=12.0)
        for index in range(0, 5):
            instance.samples[index] = type(instance.samples[index])(
                ts=instance.samples[index].ts, cpu_pct=95.0, mem_pct=30.0
            )
        result = recommend(instance, CATALOG)
        self.assertEqual(result.status, BURSTY)
        self.assertEqual(result.severity, "high")
        self.assertEqual(result.savings_monthly, 0.0)

    def test_short_window_is_refused(self):
        result = recommend(usage(window_hours=48, count=48), CATALOG)
        self.assertEqual(result.status, INSUFFICIENT_DATA)
        self.assertEqual(result.severity, "medium")

    def test_fixed_shape_is_refused(self):
        result = recommend(usage(shape="VM.Standard2.4", ocpus=4, memory_gb=64), CATALOG)
        self.assertEqual(result.status, FIXED_SHAPE)

    def test_unknown_shape_is_refused(self):
        result = recommend(usage(shape="VM.Standard.Z9.Flex"), CATALOG)
        self.assertEqual(result.status, UNKNOWN_SHAPE)
        self.assertEqual(result.current_monthly, 0.0)

    def test_right_sized_instance_is_left_alone(self):
        # 58% of 4 OCPU at a 60% target still needs 4 OCPU, and 56% of 32 GB
        # needs 30 GB, a saving below the default 5.00/month threshold.
        result = recommend(usage(cpu=58.0, mem=56.0, ocpus=4, memory_gb=32), CATALOG)
        self.assertEqual(result.status, NO_CHANGE)

    def test_small_saving_below_the_threshold_is_skipped(self):
        result = recommend(
            usage(cpu=10.0, mem=20.0), CATALOG, Policy(min_savings_monthly=1000.0)
        )
        self.assertEqual(result.status, NO_CHANGE)
        self.assertIn("under the", result.reason)

    def test_confidence_is_high_after_a_full_week(self):
        result = recommend(usage(cpu=10.0, mem=20.0), CATALOG)
        self.assertEqual(result.confidence, "high")

    def test_confidence_drops_with_a_short_but_valid_window(self):
        result = recommend(usage(cpu=10.0, mem=20.0, window_hours=96, count=96), CATALOG)
        self.assertEqual(result.status, DOWNSIZE)
        self.assertEqual(result.confidence, "medium")

    def test_a1_shape_keeps_its_own_price(self):
        result = recommend(
            usage(cpu=10.0, mem=20.0, shape="VM.Standard.A1.Flex", ocpus=8, memory_gb=64),
            CATALOG,
        )
        self.assertEqual(result.status, DOWNSIZE)
        self.assertAlmostEqual(result.current_monthly, round(8 * 0.01 * 730 + 64 * 0.0015 * 730, 2))

    def test_required_size_never_goes_below_the_shape_minimum(self):
        tiny = usage(cpu=1.0, mem=1.0, ocpus=1, memory_gb=1)
        ocpus, memory = required_size(tiny, tiny.stats(), E5, Policy())
        self.assertEqual((ocpus, memory), (1.0, 1.0))

    def test_required_size_is_capped_by_the_shape_maximum(self):
        small = type(E5)(**{**E5.__dict__, "max_ocpus": 2, "max_memory_gb": 4})
        ocpus, memory = required_size(usage(cpu=95.0, mem=95.0), usage(cpu=95.0, mem=95.0).stats(), small, Policy())
        self.assertEqual((ocpus, memory), (2.0, 4.0))

    def test_recommendation_serialises(self):
        payload = recommend(usage(cpu=10.0, mem=20.0), CATALOG).as_dict()
        self.assertEqual(payload["status"], DOWNSIZE)
        self.assertEqual(payload["stats"]["sample_count"], 168)


import unittest

from shapefit.report import build_report, render_text

from .helpers import CATALOG, usage


def _sample_instances():
    return [
        usage(cpu=10.0, mem=20.0, name="web-01"),
        usage(cpu=90.0, mem=90.0, name="batch-01"),
        usage(cpu=10.0, mem=20.0, shape="VM.Standard.Z9.Flex", name="ghost-01"),
    ]


class BuildReportTest(unittest.TestCase):
    def setUp(self):
        self.report = build_report(_sample_instances(), CATALOG, collected_at="2026-12-21T00:00:00Z")

    def test_counts_every_status(self):
        self.assertEqual(self.report["summary"]["instances"], 3)
        self.assertEqual(self.report["summary"]["counts"]["downsize"], 1)
        self.assertEqual(self.report["summary"]["counts"]["scale_up"], 1)
        self.assertEqual(self.report["summary"]["counts"]["unknown_shape"], 1)

    def test_savings_only_count_downsizes(self):
        downsize = [
            item for item in self.report["recommendations"] if item["status"] == "downsize"
        ][0]
        self.assertAlmostEqual(
            self.report["summary"]["savings_monthly"], downsize["savings_monthly"]
        )

    def test_target_spend_is_current_minus_savings(self):
        summary = self.report["summary"]
        self.assertAlmostEqual(
            summary["target_monthly"], round(summary["current_monthly"] - summary["savings_monthly"], 2)
        )

    def test_annual_saving_is_twelve_months(self):
        summary = self.report["summary"]
        self.assertAlmostEqual(
            summary["savings_annual"], round(summary["savings_monthly"] * 12, 2)
        )

    def test_findings_are_ordered_by_severity(self):
        severities = [finding["severity"] for finding in self.report["findings"]]
        self.assertEqual(severities, sorted(severities, key=["high", "medium", "low"].index))

    def test_high_findings_are_counted(self):
        self.assertEqual(self.report["summary"]["high_findings"], 1)

    def test_policy_is_carried_into_the_report(self):
        self.assertEqual(self.report["policy"]["target_utilization"], 0.60)

    def test_collected_at_is_kept(self):
        self.assertEqual(self.report["collected_at"], "2026-12-21T00:00:00Z")


class RenderTextTest(unittest.TestCase):
    def setUp(self):
        self.text = render_text(build_report(_sample_instances(), CATALOG))

    def test_header_carries_the_instance_count(self):
        self.assertIn("instances: 3", self.text)

    def test_table_lists_each_instance(self):
        for name in ("web-01", "batch-01", "ghost-01"):
            self.assertIn(name, self.text)

    def test_missing_target_renders_as_a_dash(self):
        line = [row for row in self.text.splitlines() if row.startswith("ghost-01")][0]
        self.assertIn("  -  ", line.replace("VM.Standard.Z9.Flex", ""))

    def test_findings_section_lists_a_reason(self):
        self.assertIn("findings:", self.text)
        self.assertIn("is not in the shape catalog", self.text)
