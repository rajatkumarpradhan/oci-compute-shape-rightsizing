"""Small builders shared by the tests."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from shapefit.catalog import Catalog, Shape
from shapefit.metrics import InstanceUsage, Sample

E5 = Shape(
    name="VM.Standard.E5.Flex",
    family="E5",
    flexible=True,
    min_ocpus=1,
    max_ocpus=64,
    ocpu_step=1,
    min_memory_gb=1,
    max_memory_gb=1024,
    price_per_ocpu_hour=0.03,
    price_per_gb_hour=0.002,
)
A1 = Shape(
    name="VM.Standard.A1.Flex",
    family="A1",
    flexible=True,
    min_ocpus=1,
    max_ocpus=80,
    ocpu_step=1,
    min_memory_gb=1,
    max_memory_gb=512,
    price_per_ocpu_hour=0.01,
    price_per_gb_hour=0.0015,
)
FIXED = Shape(
    name="VM.Standard2.4",
    family="Standard2",
    flexible=False,
    min_ocpus=4,
    max_ocpus=4,
    ocpu_step=4,
    min_memory_gb=64,
    max_memory_gb=64,
    price_per_ocpu_hour=0.03,
    price_per_gb_hour=0.002,
)
CATALOG = Catalog(shapes={shape.name: shape for shape in (E5, A1, FIXED)})

START = datetime(2026, 12, 14, tzinfo=timezone.utc)


def flat_samples(count: int, cpu: float, mem: float) -> list[Sample]:
    return [
        Sample(ts=START + timedelta(hours=index), cpu_pct=cpu, mem_pct=mem)
        for index in range(count)
    ]


def usage(
    cpu: float = 10.0,
    mem: float = 20.0,
    ocpus: float = 8,
    memory_gb: float = 64,
    window_hours: float = 168,
    count: int = 168,
    shape: str = "VM.Standard.E5.Flex",
    name: str = "web-01",
) -> InstanceUsage:
    return InstanceUsage(
        instance_id=f"ocid1.instance.oc1.test.{name}",
        name=name,
        shape=shape,
        ocpus=ocpus,
        memory_gb=memory_gb,
        window_hours=window_hours,
        samples=flat_samples(count, cpu, mem),
    )


def write_json(path: Path, payload: dict) -> Path:
    path.write_text(json.dumps(payload))
    return path
