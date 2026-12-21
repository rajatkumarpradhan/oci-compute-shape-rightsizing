"""Utilisation samples for the instances under review."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

BURST_THRESHOLD_PCT = 85.0


class MetricsError(ValueError):
    """The metrics snapshot is malformed or not usable for a decision."""


@dataclass(frozen=True)
class Sample:
    ts: datetime
    cpu_pct: float
    mem_pct: float


@dataclass(frozen=True)
class UsageStats:
    """What the samples say about one instance."""

    p95_cpu_pct: float
    p95_mem_pct: float
    max_cpu_pct: float
    mean_cpu_pct: float
    burst_ratio: float
    sample_count: int


@dataclass
class InstanceUsage:
    instance_id: str
    name: str
    shape: str
    ocpus: float
    memory_gb: float
    window_hours: float
    samples: list[Sample] = field(default_factory=list)

    def stats(self, burst_threshold_pct: float = BURST_THRESHOLD_PCT) -> UsageStats:
        cpu = [sample.cpu_pct for sample in self.samples]
        mem = [sample.mem_pct for sample in self.samples]
        bursts = sum(1 for value in cpu if value >= burst_threshold_pct)
        return UsageStats(
            p95_cpu_pct=round(percentile(cpu, 95.0), 2),
            p95_mem_pct=round(percentile(mem, 95.0), 2),
            max_cpu_pct=round(max(cpu), 2),
            mean_cpu_pct=round(sum(cpu) / len(cpu), 2),
            burst_ratio=round(bursts / len(cpu), 4),
            sample_count=len(cpu),
        )


def percentile(values: list[float], rank: float) -> float:
    """Linear-interpolated percentile, rank in 0..100."""
    if not values:
        raise MetricsError("percentile of an empty sample set")
    if not 0.0 <= rank <= 100.0:
        raise MetricsError(f"percentile rank {rank} is outside 0..100")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * rank / 100.0
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    weight = position - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


def _positive(raw: dict, field_name: str, where: str) -> float:
    value = raw.get(field_name)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise MetricsError(f"{where}: {field_name} must be a number")
    if value <= 0:
        raise MetricsError(f"{where}: {field_name} must be greater than zero")
    return float(value)


def _sample(raw: dict, where: str) -> Sample:
    if not isinstance(raw, dict):
        raise MetricsError(f"{where}: each sample must be an object")
    stamp = raw.get("ts")
    if not isinstance(stamp, str):
        raise MetricsError(f"{where}: each sample needs an ISO timestamp in ts")
    try:
        ts = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError as exc:
        raise MetricsError(f"{where}: ts {stamp!r} is not ISO 8601") from exc
    values = []
    for key in ("cpu_pct", "mem_pct"):
        value = raw.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise MetricsError(f"{where}: {key} must be a number")
        if not 0.0 <= float(value) <= 100.0:
            raise MetricsError(f"{where}: {key} must be between 0 and 100")
        values.append(float(value))
    return Sample(ts=ts, cpu_pct=values[0], mem_pct=values[1])


def _instance(raw: dict, index: int) -> InstanceUsage:
    where = f"instance {index}"
    if not isinstance(raw, dict):
        raise MetricsError(f"{where} is not an object")
    for key in ("instance_id", "name", "shape"):
        if not isinstance(raw.get(key), str) or not raw[key]:
            raise MetricsError(f"{where}: {key} is required")
    where = f"instance {raw['instance_id']}"
    samples_raw = raw.get("samples")
    if not isinstance(samples_raw, list) or not samples_raw:
        raise MetricsError(f"{where}: samples must be a non-empty list")
    samples = [_sample(entry, where) for entry in samples_raw]
    return InstanceUsage(
        instance_id=raw["instance_id"],
        name=raw["name"],
        shape=raw["shape"],
        ocpus=_positive(raw, "ocpus", where),
        memory_gb=_positive(raw, "memory_gb", where),
        window_hours=_positive(raw, "window_hours", where),
        samples=samples,
    )


def load_metrics(path: str | Path) -> tuple[str | None, list[InstanceUsage]]:
    """Read a metrics snapshot. Returns (collected_at, instances)."""
    try:
        raw = json.loads(Path(path).read_text())
    except OSError as exc:
        raise MetricsError(f"cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise MetricsError(f"{path} is not valid JSON: {exc}") from exc

    if not isinstance(raw, dict):
        raise MetricsError(f"{path} must hold a JSON object")
    entries = raw.get("instances")
    if not isinstance(entries, list) or not entries:
        raise MetricsError(f"{path} needs a non-empty instances list")
    collected_at = raw.get("collected_at")
    if collected_at is not None and not isinstance(collected_at, str):
        raise MetricsError(f"{path}: collected_at must be a string")

    instances = [_instance(entry, index) for index, entry in enumerate(entries)]
    seen: set[str] = set()
    for instance in instances:
        if instance.instance_id in seen:
            raise MetricsError(f"{path}: {instance.instance_id} appears twice")
        seen.add(instance.instance_id)
    return collected_at, instances
