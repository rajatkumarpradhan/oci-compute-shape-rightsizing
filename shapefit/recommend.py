"""The rightsizing decision for one instance."""

from __future__ import annotations

from dataclasses import dataclass

from .catalog import Catalog, Shape
from .metrics import InstanceUsage, UsageStats

DOWNSIZE = "downsize"
SCALE_UP = "scale_up"
NO_CHANGE = "no_change"
INSUFFICIENT_DATA = "insufficient_data"
BURSTY = "bursty"
FIXED_SHAPE = "fixed_shape"
UNKNOWN_SHAPE = "unknown_shape"

SEVERITY = {
    DOWNSIZE: "low",
    SCALE_UP: "high",
    NO_CHANGE: "low",
    INSUFFICIENT_DATA: "medium",
    BURSTY: "high",
    FIXED_SHAPE: "medium",
    UNKNOWN_SHAPE: "medium",
}


@dataclass(frozen=True)
class Policy:
    """The thresholds a recommendation has to satisfy."""

    target_utilization: float = 0.60
    min_window_hours: float = 72.0
    confidence_window_hours: float = 168.0
    max_burst_ratio: float = 0.02
    burst_threshold_pct: float = 85.0
    billing_hours: float = 730.0
    min_savings_monthly: float = 5.0

    def __post_init__(self) -> None:
        if not 0.0 < self.target_utilization <= 1.0:
            raise ValueError("target_utilization must be greater than 0 and at most 1")
        if self.min_window_hours <= 0:
            raise ValueError("min_window_hours must be greater than zero")
        if self.billing_hours <= 0:
            raise ValueError("billing_hours must be greater than zero")
        if self.min_savings_monthly < 0:
            raise ValueError("min_savings_monthly must not be negative")


@dataclass(frozen=True)
class Recommendation:
    instance_id: str
    name: str
    shape: str
    status: str
    severity: str
    reason: str
    confidence: str
    current_ocpus: float
    current_memory_gb: float
    target_ocpus: float | None
    target_memory_gb: float | None
    current_monthly: float
    target_monthly: float
    savings_monthly: float
    savings_annual: float
    stats: UsageStats

    def as_dict(self) -> dict:
        return {
            "instance_id": self.instance_id,
            "name": self.name,
            "shape": self.shape,
            "status": self.status,
            "severity": self.severity,
            "reason": self.reason,
            "confidence": self.confidence,
            "current_ocpus": self.current_ocpus,
            "current_memory_gb": self.current_memory_gb,
            "target_ocpus": self.target_ocpus,
            "target_memory_gb": self.target_memory_gb,
            "current_monthly": self.current_monthly,
            "target_monthly": self.target_monthly,
            "savings_monthly": self.savings_monthly,
            "savings_annual": self.savings_annual,
            "stats": {
                "p95_cpu_pct": self.stats.p95_cpu_pct,
                "p95_mem_pct": self.stats.p95_mem_pct,
                "max_cpu_pct": self.stats.max_cpu_pct,
                "mean_cpu_pct": self.stats.mean_cpu_pct,
                "burst_ratio": self.stats.burst_ratio,
                "sample_count": self.stats.sample_count,
            },
        }


def ceil_to(value: float, step: float) -> float:
    """Round value up to the next multiple of step."""
    if step <= 0:
        raise ValueError("step must be greater than zero")
    steps = int(round(value / step + 0.499999999))
    if abs(steps * step - value) < 1e-9:
        return round(steps * step, 4)
    return round((int(value / step) + 1) * step, 4)


def required_size(
    usage: InstanceUsage, stats: UsageStats, shape: Shape, policy: Policy
) -> tuple[float, float]:
    """Smallest size on this shape that keeps the measured peak at target load."""
    wanted_ocpus = stats.p95_cpu_pct / 100.0 * usage.ocpus / policy.target_utilization
    wanted_memory = (
        stats.p95_mem_pct / 100.0 * usage.memory_gb / policy.target_utilization
    )
    ocpus = ceil_to(max(wanted_ocpus, shape.min_ocpus), shape.ocpu_step)
    memory = ceil_to(max(wanted_memory, shape.min_memory_gb), 1.0)
    ocpus = min(max(ocpus, shape.min_ocpus), shape.max_ocpus)
    memory = min(max(memory, shape.min_memory_gb), shape.max_memory_gb)
    return round(ocpus, 4), round(memory, 4)


def _result(
    usage: InstanceUsage,
    stats: UsageStats,
    status: str,
    reason: str,
    current_monthly: float,
    target_monthly: float,
    target: tuple[float, float] | None,
    confidence: str,
) -> Recommendation:
    savings = round(current_monthly - target_monthly, 2)
    return Recommendation(
        instance_id=usage.instance_id,
        name=usage.name,
        shape=usage.shape,
        status=status,
        severity=SEVERITY[status],
        reason=reason,
        confidence=confidence,
        current_ocpus=usage.ocpus,
        current_memory_gb=usage.memory_gb,
        target_ocpus=target[0] if target else None,
        target_memory_gb=target[1] if target else None,
        current_monthly=current_monthly,
        target_monthly=round(target_monthly, 2),
        savings_monthly=savings,
        savings_annual=round(savings * 12.0, 2),
        stats=stats,
    )


def recommend(
    usage: InstanceUsage, catalog: Catalog, policy: Policy | None = None
) -> Recommendation:
    """Decide whether this instance should change size, and by how much."""
    policy = policy or Policy()
    stats = usage.stats(burst_threshold_pct=policy.burst_threshold_pct)
    shape = catalog.get(usage.shape)

    if shape is None:
        return _result(
            usage, stats, UNKNOWN_SHAPE,
            f"{usage.shape} is not in the shape catalog, so no price or size bound is known",
            0.0, 0.0, None, "none",
        )

    current_monthly = shape.monthly(usage.ocpus, usage.memory_gb, policy.billing_hours)

    if usage.window_hours < policy.min_window_hours:
        return _result(
            usage, stats, INSUFFICIENT_DATA,
            f"{usage.window_hours:g}h of samples is under the {policy.min_window_hours:g}h minimum",
            current_monthly, current_monthly, None, "none",
        )

    if not shape.flexible:
        return _result(
            usage, stats, FIXED_SHAPE,
            f"{usage.shape} is a fixed shape; changing size means a shape change, not a resize",
            current_monthly, current_monthly, None, "none",
        )

    ocpus, memory = required_size(usage, stats, shape, policy)
    if not shape.allows(ocpus, memory):
        return _result(
            usage, stats, UNKNOWN_SHAPE,
            f"the required {ocpus:g} OCPU / {memory:g} GB is outside what {shape.name} allows",
            current_monthly, current_monthly, None, "none",
        )

    target_monthly = shape.monthly(ocpus, memory, policy.billing_hours)
    confidence = (
        "high"
        if usage.window_hours >= policy.confidence_window_hours and stats.burst_ratio == 0
        else "medium"
    )

    if ocpus > usage.ocpus or memory > usage.memory_gb:
        return _result(
            usage, stats, SCALE_UP,
            f"p95 CPU {stats.p95_cpu_pct:g}% and memory {stats.p95_mem_pct:g}% need "
            f"{ocpus:g} OCPU / {memory:g} GB at {policy.target_utilization:.0%} target load",
            current_monthly, target_monthly, (ocpus, memory), confidence,
        )

    # The burst guard only blocks a shrink. An instance that needs more room
    # gets the room even when its samples spike, because a spike is load.
    if stats.burst_ratio > policy.max_burst_ratio:
        return _result(
            usage, stats, BURSTY,
            f"{stats.burst_ratio:.1%} of samples are at or above "
            f"{policy.burst_threshold_pct:g}% CPU, over the {policy.max_burst_ratio:.0%} limit",
            current_monthly, current_monthly, None, "none",
        )

    savings = current_monthly - target_monthly
    if ocpus == usage.ocpus and memory == usage.memory_gb:
        return _result(
            usage, stats, NO_CHANGE,
            "the current size already matches the measured load",
            current_monthly, target_monthly, (ocpus, memory), confidence,
        )

    if savings < policy.min_savings_monthly:
        return _result(
            usage, stats, NO_CHANGE,
            f"the resize would save {savings:.2f}/month, under the "
            f"{policy.min_savings_monthly:.2f}/month threshold",
            current_monthly, target_monthly, (ocpus, memory), confidence,
        )

    return _result(
        usage, stats, DOWNSIZE,
        f"p95 CPU {stats.p95_cpu_pct:g}% and memory {stats.p95_mem_pct:g}% leave room for "
        f"{ocpus:g} OCPU / {memory:g} GB at {policy.target_utilization:.0%} target load",
        current_monthly, target_monthly, (ocpus, memory), confidence,
    )
