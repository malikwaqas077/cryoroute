"""The comparison policy: a re-order-point rule with nearest-neighbour routes.

This mirrors a common manual practice: each morning, any tank whose forecast level by
the end of tomorrow falls below a re-order point (safety stock + one day's use) goes on
today's list, most urgent first; each tanker then takes the nearest compatible site
that still fits its shift. Anything that does not fit rolls to tomorrow.
It plans day 0 only, so it cannot pull a cheap drop forward or push one back.
"""

from __future__ import annotations

from cryoroute.optimise.alns import Solution
from cryoroute.optimise.candidates import Locks
from cryoroute.optimise.evaluate import EMPTY, PlanningContext, evaluate_route, vehicle_fits


def baseline_plan(ctx: PlanningContext, locks: Locks | None = None) -> Solution:
    locks = locks or Locks()
    net = ctx.net
    keys = [(0, t.id) for t in net.tankers if ctx.available(0, t.id)]
    tankers = {t.id: t for t in net.tankers}
    due = []
    for c in net.customers:
        if c.id in locks.exclude:
            continue
        fc = ctx.forecasts[c.id]
        reorder = c.safety_kg + fc.daily_mean[0]
        if ctx.level_at(c.id, 2, 0) < reorder or locks.force_day.get(c.id) == 0:
            due.append(c.id)
    due.sort(key=lambda cid: ctx.level_at(cid, 1, 0) - ctx.customer(cid).safety_kg)
    routes = {k: [] for k in keys}
    results = {k: EMPTY for k in keys}
    left = list(due)
    for key in keys:
        t = tankers[key[1]]
        pos = ctx.depot_node(t.depot_id)
        while True:
            options = [cid for cid in left if vehicle_fits(ctx.customer(cid), t)]
            options.sort(key=lambda cid: net.dist_km[pos][ctx.customer(cid).node])
            placed = False
            for cid in options:
                r = evaluate_route(ctx, 0, t, routes[key] + [cid])
                if r.feasible:
                    routes[key].append(cid)
                    results[key] = r
                    left.remove(cid)
                    pos = ctx.customer(cid).node
                    placed = True
                    break
            if not placed:
                break
    return Solution(routes, results, set(left))
