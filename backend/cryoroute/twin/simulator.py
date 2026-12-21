"""Digital twin: a day-by-day stochastic simulation of the tank estate and the fleet.

Every simulated morning the policy sees only telemetry (levels and past use), plans a
rolling horizon and commits day 1. The twin then "drives" that day with the hidden true
demand (weekday profile x noise x scenario factor), noisy road times and random tanker
defects found at the walk-round check. Levels, run-outs, kilometres and driver hours are
recorded, so two policies can be compared on the same random draws (common random numbers).
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field

from cryoroute.forecast.consumption import forecast_all
from cryoroute.optimise.candidates import Locks
from cryoroute.optimise.evaluate import PlanningContext, evaluate_route
from cryoroute.services.planning import Scenario, run_policy

SCENARIOS = {
    "base": {"label": "Normal month", "demand": 1.0, "surge_from": None, "travel": 1.0, "travel_cv": 0.10,
             "breakdown_p": 0.02, "outage": None},
    "surge": {"label": "Demand surge: +25% from day 8", "demand": 1.25, "surge_from": 7, "travel": 1.0,
              "travel_cv": 0.10, "breakdown_p": 0.02, "outage": None},
    "tanker_down": {"label": "W-LOX-1 off the road for days 3-12", "demand": 1.0, "surge_from": None,
                    "travel": 1.0, "travel_cv": 0.10, "breakdown_p": 0.02, "outage": ("W-LOX-1", 2, 11)},
    "winter": {"label": "Winter roads: +20% drive time, more variance", "demand": 1.05, "surge_from": 0,
               "travel": 1.2, "travel_cv": 0.2, "breakdown_p": 0.03, "outage": None},
}


@dataclass
class DayRecord:
    day: int
    km: float
    tonnes: float
    deliveries: int
    driver_hours: float
    overtime_min: float
    cost: float
    below_safety: int
    runouts: int
    short_kg: float
    min_level_pct: float
    tankers_out: list[str]


@dataclass
class TwinResult:
    policy: str
    scenario: str
    days: list[DayRecord] = field(default_factory=list)
    levels_pct: dict[str, list[float]] = field(default_factory=dict)

    def summary(self) -> dict:
        km = sum(d.km for d in self.days)
        t = sum(d.tonnes for d in self.days)
        cost = sum(d.cost for d in self.days)
        return {
            "km": round(km), "tonnes": round(t, 1), "km_per_tonne": round(km / t, 3) if t else None,
            "cost_gbp": round(cost), "cost_per_tonne": round(cost / t, 2) if t else None,
            "deliveries": sum(d.deliveries for d in self.days),
            "driver_hours": round(sum(d.driver_hours for d in self.days)),
            "overtime_hours": round(sum(d.overtime_min for d in self.days) / 60, 1),
            "below_safety_tank_days": sum(d.below_safety for d in self.days),
            "runout_tank_days": sum(d.runouts for d in self.days),
            "short_kg": round(sum(d.short_kg for d in self.days)),
            "co2_t": round(km * 0.95 / 1000, 1),
        }


def simulate(sc: Scenario, policy: str, scenario: str = "base", days: int = 28, seed: int = 11,
             iterations: int = 250, time_limit: float = 2.5,
             progress: Callable[[int], None] | None = None) -> TwinResult:
    cfg = SCENARIOS[scenario]
    net = sc.net
    prof = sc.telemetry.true_profile or {}
    rng_demand = random.Random(seed)  # same draws for every policy
    rng_travel = random.Random(seed + 1)
    rng_break = random.Random(seed + 2)
    levels = {c.id: c.level_kg for c in net.customers}
    history = {k: list(v) for k, v in sc.telemetry.daily_kg.items()}
    wd = sc.telemetry.weekday_of_today
    res = TwinResult(policy, scenario, levels_pct={c.id: [] for c in net.customers})

    # pre-draw randomness so policies face identical days
    demand_noise = [{c.id: rng_demand.gauss(1.0, 0.14) for c in net.customers} for _ in range(days)]
    defects = [{t.id: rng_break.random() < cfg["breakdown_p"] for t in net.tankers} for _ in range(days)]

    for day in range(days):
        wday = (wd + day) % 7
        out = [tid for tid, bad in defects[day].items() if bad]
        if cfg["outage"]:
            tid, a, b = cfg["outage"]
            if a <= day <= b and tid not in out:
                out.append(tid)
        unavailable = {(0, tid): False for tid in out}
        if cfg["outage"]:  # a known outage is visible for the rest of the horizon too
            tid, a, b = cfg["outage"]
            for h in range(1, 3):
                if a <= day + h <= b:
                    unavailable[(h, tid)] = False
        fcs = forecast_all(history, wday)
        ctx = PlanningContext(net, dict(levels), fcs, 3, wday, tanker_available=unavailable,
                              travel_factor=cfg["travel"])
        sol, _, _ = run_policy(ctx, policy, Locks(), seed=seed + day, iterations=iterations, time_limit=time_limit)

        demand_mult = cfg["demand"] if (cfg["surge_from"] is not None and day >= cfg["surge_from"]) else 1.0
        use = {
            c.id: max(0.0, sc.true_rate[c.id] * prof.get(c.id, [1.0] * 7)[wday] * demand_noise[day][c.id] * demand_mult)
            for c in net.customers
        }
        start = dict(levels)
        delivered: dict[str, tuple[float, float]] = {}

        def level_fn(cid: str, minute: float, start=start, use=use) -> float:
            return start[cid] - use[cid] * minute / 1440.0

        def noise(base: float) -> float:
            return base * math.exp(rng_travel.gauss(0, cfg["travel_cv"]))

        km = t = hours = overtime = cost = 0.0
        n_del = 0
        tankers = {x.id: x for x in net.tankers}
        cm = net.costs
        for (d, tid), seq in sol.routes.items():
            if d != 0 or not seq or tid in out:
                continue
            r = evaluate_route(ctx, 0, tankers[tid], seq, level_fn=level_fn, travel_noise=noise, enforce=False)
            km += r.km
            hours += r.duty_min / 60
            overtime += max(0.0, r.end - tankers[tid].shift_end)
            cost += cm.per_km * r.km + cm.per_hour * r.duty_min / 60 + cm.per_tanker_day
            for s in r.stops:
                delivered[s.customer_id] = (s.start, s.qty_kg)
                t += s.qty_kg / 1000
                n_del += 1

        below = runouts = 0
        short = 0.0
        min_pct = 100.0
        for c in net.customers:
            lvl0 = start[c.id]
            if c.id in delivered:
                at, qty = delivered[c.id]
                pre = lvl0 - use[c.id] * at / 1440
                low = min(pre, lvl0)
                end = pre + qty - use[c.id] * (1440 - at) / 1440
                low = min(low, end)
            else:
                end = lvl0 - use[c.id]
                low = end
            if low < c.safety_kg:
                below += 1
            if low < 0:
                runouts += 1
                short += -low
            end = max(end, 0.0)
            levels[c.id] = end
            history[c.id].append(round(use[c.id], 1))
            pct = 100 * end / c.capacity_kg
            min_pct = min(min_pct, 100 * max(low, 0) / c.capacity_kg)
            res.levels_pct[c.id].append(round(pct, 1))
        res.days.append(DayRecord(day, round(km, 1), round(t, 2), n_del, round(hours, 2), round(overtime, 1),
                                  round(cost, 1), below, runouts, round(short), round(min_pct, 1), out))
        if progress:
            progress(day + 1)
    return res
