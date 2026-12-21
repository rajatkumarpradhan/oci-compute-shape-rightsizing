"""Command line entry point: analyze a metrics snapshot against the catalog."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalog import CatalogError, load_catalog
from .metrics import MetricsError, load_metrics
from .recommend import Policy
from .report import build_report, render_text

SEVERITIES = ("high", "medium", "low")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shapefit",
        description="Recommend compute shape changes from OCI Monitoring samples.",
    )
    parser.add_argument(
        "metrics",
        help="metrics snapshot JSON (see docs/metrics-schema.md)",
    )
    parser.add_argument(
        "--catalog",
        default="samples/catalog.json",
        help="shape catalog JSON (default: samples/catalog.json)",
    )
    parser.add_argument("--target-utilization", type=float, default=0.60)
    parser.add_argument("--min-window-hours", type=float, default=72.0)
    parser.add_argument("--min-savings", type=float, default=5.0)
    parser.add_argument(
        "--fail-on",
        choices=("none",) + SEVERITIES,
        default="none",
        help="exit 2 when a finding at this severity or worse is present",
    )
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--out", help="write the report to this path as JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        policy = Policy(
            target_utilization=args.target_utilization,
            min_window_hours=args.min_window_hours,
            min_savings_monthly=args.min_savings,
        )
        catalog = load_catalog(args.catalog)
        collected_at, instances = load_metrics(args.metrics)
    except (CatalogError, MetricsError, ValueError) as exc:
        print(f"shapefit: {exc}", file=sys.stderr)
        return 1

    report = build_report(instances, catalog, policy, collected_at=collected_at)
    text = render_text(report)
    print(json.dumps(report, indent=2) if args.json else text)

    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2) + "\n")

    if args.fail_on != "none":
        limit = SEVERITIES.index(args.fail_on)
        hit = [
            finding
            for finding in report["findings"]
            if SEVERITIES.index(finding["severity"]) <= limit
        ]
        if hit:
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
