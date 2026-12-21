"""Turn recommendations into the report the tool prints."""

from __future__ import annotations

from .catalog import Catalog
from .metrics import InstanceUsage
from .recommend import DOWNSIZE, Policy, Recommendation, recommend

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "none": 3}


def build_report(
    instances: list[InstanceUsage],
    catalog: Catalog,
    policy: Policy | None = None,
    collected_at: str | None = None,
) -> dict:
    """Recommend for every instance and total the savings."""
    policy = policy or Policy()
    recommendations = [recommend(instance, catalog, policy) for instance in instances]

    counts: dict[str, int] = {}
    for item in recommendations:
        counts[item.status] = counts.get(item.status, 0) + 1

    current = round(sum(item.current_monthly for item in recommendations), 2)
    savings = round(
        sum(item.savings_monthly for item in recommendations if item.status == DOWNSIZE), 2
    )
    findings = sorted(
        (
            {
                "instance": item.name,
                "instance_id": item.instance_id,
                "status": item.status,
                "severity": item.severity,
                "reason": item.reason,
            }
            for item in recommendations
            if item.status not in ("no_change", "downsize")
        ),
        key=lambda finding: (SEVERITY_ORDER[finding["severity"]], finding["instance"]),
    )

    return {
        "collected_at": collected_at,
        "policy": {
            "target_utilization": policy.target_utilization,
            "min_window_hours": policy.min_window_hours,
            "confidence_window_hours": policy.confidence_window_hours,
            "max_burst_ratio": policy.max_burst_ratio,
            "burst_threshold_pct": policy.burst_threshold_pct,
            "billing_hours": policy.billing_hours,
            "min_savings_monthly": policy.min_savings_monthly,
        },
        "summary": {
            "instances": len(recommendations),
            "counts": counts,
            "current_monthly": current,
            "target_monthly": round(current - savings, 2),
            "savings_monthly": savings,
            "savings_annual": round(savings * 12.0, 2),
            "high_findings": sum(1 for item in recommendations if item.severity == "high"),
        },
        "recommendations": [item.as_dict() for item in recommendations],
        "findings": findings,
    }


def _table(rows_in: list[dict]) -> list[str]:
    header = f"{'instance':<20}{'shape':<22}{'now':>10}{'target':>12}{'save/mo':>10}  status"
    rows = [header, "-" * len(header)]
    for item in rows_in:
        size_now = f"{item['current_ocpus']:g}/{item['current_memory_gb']:g}G"
        if item["target_ocpus"] is None:
            size_target = "-"
        else:
            size_target = f"{item['target_ocpus']:g}/{item['target_memory_gb']:g}G"
        rows.append(
            f"{item['name'][:19]:<20}{item['shape'][:21]:<22}{size_now:>10}{size_target:>12}"
            f"{item['savings_monthly']:>10.2f}  {item['status']}"
        )
    return rows


def render_text(report: dict) -> str:
    """Render the report as the plain text the CLI prints."""
    summary = report["summary"]
    counts = ", ".join(f"{name}={count}" for name, count in sorted(summary["counts"].items()))
    lines = [
        "compute shape rightsizing report",
        f"instances: {summary['instances']} ({counts})",
        f"current spend: {summary['current_monthly']:.2f}/month",
        f"after changes: {summary['target_monthly']:.2f}/month",
        f"savings: {summary['savings_monthly']:.2f}/month, {summary['savings_annual']:.2f}/year",
        "",
    ]
    lines.extend(_table(report["recommendations"]))
    if report["findings"]:
        lines.append("")
        lines.append("findings:")
        for finding in report["findings"]:
            lines.append(
                f"  [{finding['severity']}] {finding['instance']}: {finding['reason']}"
            )
    return "\n".join(lines)
