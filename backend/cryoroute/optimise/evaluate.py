"""Route timing, delivery quantities and cost: the single source of truth for feasibility.

Both the ALNS and the baseline call ``evaluate_route``; the digital twin calls it with
``actual`` levels and noisy travel times to "drive" a plan through a simulated day.

A route is one tanker's day: depot -> stops -> depot. Reloads at the home depot are
inserted automatically when the next drop will not fit, and a 45-minute break is taken
before any leg that would push continuous driving past 4 h 30 (UK/EU drivers' hours, simplified).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

from cryoroute.domain.models import Customer, Network, Tanker, VehicleClass
from cryoroute.forecast.consumption import TankForecast

INF = math.inf


@dataclass
class PlanningContext:
    net: Network
    levels: dict[str, float]  # kg at 00:00 on day 0
    forecasts: dict[str, TankForecast]
    horizon: int = 3
    weekday0: int = 0
    min_drop_fraction: float = 0.3
    tanker_available: dict[tuple[int, str], bool] = field(default_factory=dict)
    travel_factor: float = 1.0

    def __post_init__(self) -> None:
        self._cust = {c.id: c for c in self.net.customers}
        self._depot_node = {d.id: d.node for d in self.net.depots}

    def customer(self, cid: str) -> Customer:
        return self._cust[cid]

    def depot_node(self, depot_id: str) -> int:
        return self._depot_node[depot_id]

    def available(self, day: int, tanker_id: str) -> bool:
        return self.tanker_available.get((day, tanker_id), True)

    def level_at(self, cid: str, day: int, minute: float, quantile: float = 0.5) -> float:
        fc = self.forecasts[cid]
        return self.levels[cid] - fc.cumulative(day + minute / 1440.0, quantile)

    def min_drop(self, c: Customer) -> float:
        return max(800.0, self.min_drop_fraction * c.capacity_kg)


def vehicle_fits(c: Customer, t: Tanker) -> bool:
    return c.product == t.product and not (c.max_vehicle == VehicleClass.RIGID and t.vehicle == VehicleClass.ARTIC)


@dataclass
class StopResult:
    customer_id: str
    arrive: float
    start: float
    depart: float
    qty_kg: float
    level_before_p50: float
    level_before_p90: float
    reload_before: bool
    break_before: bool
    km_from_prev: float


@dataclass
class RouteResult:
    feasible: bool
    reason: str
    cost: float
    km: float
    duty_min: float
    drive_min: float
    delivered_kg: float
    end: float
    stops: list[StopResult]
    reloads: int
    breaks: int
    risk_penalty: float


EMPTY = RouteResult(True, "", 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, [], 0, 0, 0.0)


def evaluate_route(
    ctx: PlanningContext,
    day: int,
    tanker: Tanker,
    seq: list[str],
    *,
    level_fn: Callable[[str, float], float] | None = None,
    travel_noise: Callable[[float], float] | None = None,
    enforce: bool = True,
) -> RouteResult:
    """Simulate one tanker-day. ``level_fn(cid, minute)`` overrides forecast levels (digital twin)."""
    if not seq:
        return EMPTY
    net, cm = ctx.net, ctx.net.costs
    D, T = net.dist_km, net.time_min
    depot = ctx.depot_node(tanker.depot_id)
    t = float(tanker.shift_start)
    pos, load = depot, tanker.capacity_kg
    since_break = drive = km = delivered = risk = 0.0
    reloads = breaks = 0
    stops: list[StopResult] = []

    def leg(a: int, b: int) -> float:
        base = T[a][b] * ctx.travel_factor
        return travel_noise(base) if travel_noise else base

    def drive_leg(a: int, b: int) -> bool:
        nonlocal t, since_break, drive, km, breaks
        lt = leg(a, b)
        took_break = False
        if since_break + lt > cm.break_after_drive_min:
            t += cm.break_minutes
            since_break = 0.0
            breaks += 1
            took_break = True
        t += lt
        since_break += lt
        drive += lt
        km += D[a][b]
        return took_break

    for cid in seq:
        c = ctx.customer(cid)
        if enforce and not vehicle_fits(c, tanker):
            return _infeasible(f"{tanker.id} cannot serve {cid}")
        # estimate the drop on arrival to decide whether we need to reload first
        eta = max(t + leg(pos, c.node), c.open_min)
        lvl_est = level_fn(cid, eta) if level_fn else ctx.level_at(cid, day, eta)
        need = c.fill_target_kg - lvl_est
        reloaded = False
        if need > load + 1e-6 and pos != depot:
            drive_leg(pos, depot)
            t += cm.reload_minutes
            load, pos, reloads, reloaded = tanker.capacity_kg, depot, reloads + 1, True
        km_before = km
        brk = drive_leg(pos, c.node)
        arrive = t
        if t < c.open_min:
            t = float(c.open_min)
        if enforce and t > c.close_min - cm.unload_fixed_min:
            return _infeasible(f"{cid} reached after access window closes")
        lvl50 = level_fn(cid, t) if level_fn else ctx.level_at(cid, day, t)
        lvl90 = lvl50 if level_fn else ctx.level_at(cid, day, t, 0.9)
        qty = max(0.0, min(load, c.fill_target_kg - max(lvl50, 0.0)))
        if enforce and qty < ctx.min_drop(c) * 0.5:
            return _infeasible(f"{cid}: drop too small ({qty:.0f} kg)")
        weight = 3.0 if c.priority == "critical" else 1.0
        if lvl90 < c.safety_kg:
            risk += weight * 0.25 * (c.safety_kg - lvl90)
        if lvl50 < 0:
            risk += weight * 4.0 * (-lvl50)
        start = t
        t += cm.unload_fixed_min + qty / cm.unload_kg_per_min
        load -= qty
        delivered += qty
        stops.append(StopResult(cid, arrive, start, t, qty, lvl50, lvl90, reloaded, brk, km - km_before))
        pos = c.node
    drive_leg(pos, depot)
    if enforce and t > tanker.shift_end:
        return _infeasible(f"{tanker.id} back at {t / 60:.1f}h, after shift end")
    if enforce and drive > cm.max_drive_min:
        return _infeasible(f"{tanker.id} exceeds 9 h driving")
    duty = t - tanker.shift_start
    cost = (
        cm.per_km * km
        + cm.per_hour * duty / 60.0
        + cm.per_tanker_day
        - cm.delivery_value_per_t * delivered / 1000.0
        + risk
    )
    return RouteResult(True, "", cost, km, duty, drive, delivered, t, stops, reloads, breaks, risk)


def _infeasible(reason: str) -> RouteResult:
    return RouteResult(False, reason, INF, 0, 0, 0, 0, 0, [], 0, 0, 0)
