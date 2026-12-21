"""Shape catalog: the flexible compute shapes and the price basis used."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

REQUIRED_FIELDS = (
    "name",
    "family",
    "flexible",
    "min_ocpus",
    "max_ocpus",
    "ocpu_step",
    "min_memory_gb",
    "max_memory_gb",
    "price_per_ocpu_hour",
    "price_per_gb_hour",
)


class CatalogError(ValueError):
    """The catalog file is missing a shape or carries an unusable field."""


@dataclass(frozen=True)
class Shape:
    """One entry of the shape catalog."""

    name: str
    family: str
    flexible: bool
    min_ocpus: float
    max_ocpus: float
    ocpu_step: float
    min_memory_gb: float
    max_memory_gb: float
    price_per_ocpu_hour: float
    price_per_gb_hour: float

    def monthly(self, ocpus: float, memory_gb: float, hours: float) -> float:
        """Monthly list price for this many OCPUs and GBs of memory."""
        return round(
            ocpus * self.price_per_ocpu_hour * hours
            + memory_gb * self.price_per_gb_hour * hours,
            2,
        )

    def allows(self, ocpus: float, memory_gb: float) -> bool:
        """Whether a flexible shape can be built at this size."""
        if not self.flexible:
            return ocpus == self.min_ocpus and memory_gb == self.min_memory_gb
        within_ocpus = self.min_ocpus <= ocpus <= self.max_ocpus
        within_memory = self.min_memory_gb <= memory_gb <= self.max_memory_gb
        on_step = abs((ocpus - self.min_ocpus) % self.ocpu_step) < 1e-9
        return within_ocpus and within_memory and on_step


@dataclass(frozen=True)
class Catalog:
    """The shapes the advisor may choose from."""

    shapes: dict[str, Shape]

    def get(self, name: str) -> Shape | None:
        return self.shapes.get(name)

    def names(self) -> list[str]:
        return sorted(self.shapes)


def _number(entry: dict, field: str, shape_name: str) -> float:
    value = entry.get(field)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise CatalogError(f"shape {shape_name}: {field} must be a number")
    if value < 0:
        raise CatalogError(f"shape {shape_name}: {field} must not be negative")
    return float(value)


def _shape(entry: dict) -> Shape:
    missing = [field for field in REQUIRED_FIELDS if field not in entry]
    if missing:
        raise CatalogError(f"shape entry is missing {', '.join(missing)}")
    name = entry["name"]
    if not isinstance(name, str) or not name:
        raise CatalogError("every shape needs a name")
    flexible = entry["flexible"]
    if not isinstance(flexible, bool):
        raise CatalogError(f"shape {name}: flexible must be true or false")
    shape = Shape(
        name=name,
        family=str(entry["family"]),
        flexible=flexible,
        min_ocpus=_number(entry, "min_ocpus", name),
        max_ocpus=_number(entry, "max_ocpus", name),
        ocpu_step=_number(entry, "ocpu_step", name),
        min_memory_gb=_number(entry, "min_memory_gb", name),
        max_memory_gb=_number(entry, "max_memory_gb", name),
        price_per_ocpu_hour=_number(entry, "price_per_ocpu_hour", name),
        price_per_gb_hour=_number(entry, "price_per_gb_hour", name),
    )
    if shape.min_ocpus <= 0 or shape.max_ocpus < shape.min_ocpus:
        raise CatalogError(f"shape {name}: ocpu bounds are not usable")
    if shape.min_memory_gb <= 0 or shape.max_memory_gb < shape.min_memory_gb:
        raise CatalogError(f"shape {name}: memory bounds are not usable")
    if shape.flexible and shape.ocpu_step <= 0:
        raise CatalogError(f"shape {name}: a flexible shape needs a positive ocpu_step")
    return shape


def load_catalog(path: str | Path) -> Catalog:
    """Read a catalog file and return it keyed by shape name."""
    try:
        raw = json.loads(Path(path).read_text())
    except OSError as exc:
        raise CatalogError(f"cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise CatalogError(f"{path} is not valid JSON: {exc}") from exc

    entries = raw.get("shapes") if isinstance(raw, dict) else None
    if not isinstance(entries, list) or not entries:
        raise CatalogError(f"{path} needs a non-empty shapes list")

    shapes: dict[str, Shape] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise CatalogError(f"{path} has a shape entry that is not an object")
        shape = _shape(entry)
        if shape.name in shapes:
            raise CatalogError(f"shape {shape.name} is listed twice")
        shapes[shape.name] = shape
    return Catalog(shapes=shapes)
