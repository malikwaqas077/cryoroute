"""Core domain objects for bulk industrial-gas distribution.

Plain dataclasses keep the solver fast; the API layer maps them to Pydantic schemas.
Units: mass in kg, time in minutes from midnight, distance in km.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Product(StrEnum):
    LIN = "LIN"  # liquid nitrogen
    LOX = "LOX"  # liquid oxygen
    LAR = "LAR"  # liquid argon


class VehicleClass(StrEnum):
    RIGID = "rigid"
    ARTIC = "artic"


@dataclass(frozen=True)
class Depot:
    id: str
    name: str
    lat: float
    lon: float
    node: int  # index into the distance matrix


@dataclass
class Customer:
    """A customer site with one telemetered bulk tank (vendor-managed inventory)."""

    id: str
    name: str
    sector: str
    town: str
    lat: float
    lon: float
    node: int
    product: Product
    capacity_kg: float
    safety_kg: float  # planners must not let the tank fall below this
    max_fill: float  # fraction of capacity a drop may fill to
    level_kg: float  # latest telemetry reading
    open_min: int  # delivery access window
    close_min: int
    max_vehicle: VehicleClass  # rigid-only sites cannot take an articulated tanker
    priority: str = "standard"  # "critical" for hospitals (medical oxygen)

    @property
    def fill_target_kg(self) -> float:
        return self.capacity_kg * self.max_fill


@dataclass(frozen=True)
class Tanker:
    id: str
    depot_id: str
    product: Product
    capacity_kg: float
    vehicle: VehicleClass
    shift_start: int = 6 * 60
    shift_end: int = 19 * 60  # 13 h duty limit


@dataclass(frozen=True)
class CostModel:
    per_km: float = 1.65  # £/km fuel, tyres, maintenance (assumption)
    per_hour: float = 32.0  # £/h driver (assumption)
    per_tanker_day: float = 140.0  # fixed cost of putting a tanker out
    reload_minutes: int = 50
    unload_fixed_min: int = 30
    unload_kg_per_min: float = 450.0
    break_after_drive_min: int = 270  # 4 h 30 driving
    break_minutes: int = 45
    max_drive_min: int = 540  # 9 h daily driving
    delivery_value_per_t: float = 14.0  # credit for kg delivered: favours full drops
    co2_kg_per_km: float = 0.95  # loaded HGV, assumption for illustration


@dataclass
class Network:
    depots: list[Depot]
    customers: list[Customer]
    tankers: list[Tanker]
    dist_km: list[list[float]]
    time_min: list[list[float]]
    matrix_source: str
    costs: CostModel = field(default_factory=CostModel)

    def depot(self, depot_id: str) -> Depot:
        return next(d for d in self.depots if d.id == depot_id)

    def customer(self, customer_id: str) -> Customer:
        return next(c for c in self.customers if c.id == customer_id)
