"""Which tanks need a visit in the planning horizon, by when, and which may take one early."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from cryoroute.forecast.consumption import runout_day
from cryoroute.optimise.evaluate import PlanningContext

OPTIONAL_LOOKAHEAD_DAYS = 4


@dataclass
class Locks:
    """Planner overrides: these always win over the optimiser."""

    force_day: dict[str, int] = field(default_factory=dict)  # customer -> day it must be delivered
    exclude: set[str] = field(default_factory=set)  # do not deliver in this horizon
    pin: dict[str, tuple[int, str]] = field(default_factory=dict)  # customer -> (day, tanker) fixed


@dataclass
class Candidate:
    customer_id: str
    must: bool
    deadline: int  # last day index a visit is allowed / needed
    earliest: int
    allowed_days: list[int]
    runout_p90_days: float  # to safety stock
    runout_p50_days: float
    empty_p90_days: float  # to an empty tank
    note: str


def build_candidates(ctx: PlanningContext, locks: Locks | None = None) -> dict[str, Candidate]:
    locks = locks or Locks()
    out: dict[str, Candidate] = {}
    H = ctx.horizon
    for c in ctx.net.customers:
        if c.id in locks.exclude:
            continue
        fc = ctx.forecasts[c.id]
        lvl = ctx.levels[c.id]
        r90 = runout_day(lvl, c.safety_kg, fc, 0.9)
        r50 = runout_day(lvl, c.safety_kg, fc, 0.5)
        e90 = runout_day(lvl, 0.0, fc, 0.9)
        # earliest day with enough room in the tank for a worthwhile drop (checked at midday)
        earliest = next(
            (d for d in range(H) if c.fill_target_kg - ctx.level_at(c.id, d, 720) >= ctx.min_drop(c)), None
        )
        if c.id in locks.force_day or c.id in locks.pin:
            day = locks.pin[c.id][0] if c.id in locks.pin else locks.force_day[c.id]
            out[c.id] = Candidate(c.id, True, day, day, [day], r90, r50, e90, "planner override")
            continue
        if earliest is None:
            continue
        deadline = math.floor(r90) if math.isfinite(r90) else 10**6
        if deadline < H:
            deadline = max(deadline, earliest)
            days = list(range(earliest, deadline + 1))
            out[c.id] = Candidate(c.id, True, deadline, earliest, days, r90, r50, e90,
                                  "P90 forecast reaches safety stock inside the horizon")
        elif r90 <= H + OPTIONAL_LOOKAHEAD_DAYS:
            days = list(range(earliest, H))
            out[c.id] = Candidate(c.id, False, H - 1, earliest, days, r90, r50, e90,
                                  "could take an early drop if it rides along an existing route")
    return out
