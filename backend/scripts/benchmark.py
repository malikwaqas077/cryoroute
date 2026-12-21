"""Benchmarks written to results/: ALNS vs exact MILP, adaptive vs uniform operator selection,
and the 28-day digital-twin comparison of ALNS against the re-order-point baseline.

Run:  uv run python scripts/benchmark.py
"""

from __future__ import annotations

import json
import random
import statistics
import time
from pathlib import Path

from cryoroute.optimise.alns import IRPSolver
from cryoroute.optimise.candidates import Locks
from cryoroute.optimise.evaluate import PlanningContext
from cryoroute.optimise.milp import objective_of, solve_cvrp
from cryoroute.services.planning import base_scenario, make_context
from cryoroute.twin.simulator import SCENARIOS, simulate

MILP_LIMIT = 300.0
OUT = Path(__file__).resolve().parents[1] / "results"
OUT.mkdir(exist_ok=True)


def milp_gap(n_instances: int = 10) -> dict:
    sc = base_scenario()
    rng = random.Random(5)
    rows = []
    for k in range(n_instances):
        product = rng.choice(["LIN", "LOX"])
        depot = rng.choice(["W", "E"])
        tankers = [t for t in sc.net.tankers if t.product == product and t.depot_id == depot
                   and t.vehicle.value == "artic"]
        if not tankers:
            continue
        tankers = tankers[:1] * 3  # three identical artics, so the MILP has a fleet-size choice
        ctx0 = make_context(sc, horizon=1)
        # relax rigid-only sites for this check, and make every tank low enough to need a drop today
        pool = [c for c in sc.net.customers if c.product == product]
        stops = rng.sample([c.id for c in pool], min(len(pool), rng.randint(9, 12)))
        levels = dict(ctx0.levels)
        for cid in stops:
            c = ctx0.customer(cid)
            levels[cid] = c.safety_kg + 0.55 * (c.fill_target_kg - c.safety_kg)
        ctx = PlanningContext(sc.net, levels, sc.forecasts, 1, ctx0.weekday0)
        qty = {cid: ctx.customer(cid).fill_target_kg - ctx.level_at(cid, 0, 720) for cid in stops}
        # keep the instance one load per tanker
        while sum(qty.values()) > 0.95 * 3 * tankers[0].capacity_kg:
            qty.pop(stops.pop())
        depot_node = ctx.depot_node(depot)
        t0 = time.perf_counter()
        exact = solve_cvrp(ctx, depot_node, stops, qty, tankers, time_limit=MILP_LIMIT)
        t_milp = time.perf_counter() - t0

        # ALNS on the same stops: a fresh solver restricted to these customers and two copies of the tanker
        from dataclasses import replace
        net2 = replace(sc.net, tankers=[replace(tankers[0], id=n, capacity_kg=1e9, shift_end=24 * 60 + 600)
                                        for n in "ABC"])
        net2.customers = [replace(c, max_vehicle=c.max_vehicle.__class__("artic")) for c in sc.net.customers]
        ctx2 = PlanningContext(net2, levels, sc.forecasts, 1, ctx0.weekday0, min_drop_fraction=0.0)
        locks = Locks(force_day={cid: 0 for cid in stops},
                      exclude={c.id for c in sc.net.customers if c.id not in stops})
        solver = IRPSolver(ctx2, locks, seed=k)
        solver.route_eval = _pure_cost_eval(solver, ctx2, depot_node, qty, tankers[0].capacity_kg)
        t1 = time.perf_counter()
        best, _ = solver.solve(400, 10)
        t_alns = time.perf_counter() - t1
        routes = [seq for seq in best.routes.values() if seq]
        a_obj = objective_of(ctx, depot_node, routes)
        rows.append({"instance": k, "product": product, "depot": depot, "stops": len(stops),
                     "milp_status": exact["status"], "proven": t_milp < MILP_LIMIT * 0.98, "milp_obj": round(exact["objective"], 2),
                     "alns_obj": round(a_obj, 2), "gap_pct": round(100 * (a_obj - exact["objective"]) / exact["objective"], 3),
                     "milp_s": round(t_milp, 2), "alns_s": round(t_alns, 2), "unassigned": len(best.unassigned)})
        print(rows[-1])
    proven = [r for r in rows if r["proven"]]
    return {"rows": rows, "proven": len(proven), "time_limit_s": MILP_LIMIT,
            "mean_gap_pct_proven": round(statistics.mean(r["gap_pct"] for r in proven), 3) if proven else None,
            "mean_gap_pct": round(statistics.mean(r["gap_pct"] for r in rows), 3),
            "max_gap_pct": max(r["gap_pct"] for r in rows),
            "optimal_found": sum(1 for r in rows if r["gap_pct"] < 0.01)}


def _pure_cost_eval(solver, ctx, depot_node, qty, cap):
    """Score routes exactly as the MILP does (no time windows, fixed drop sizes, capacity)."""
    from cryoroute.optimise.evaluate import RouteResult

    def ev(key, seq):
        if not seq:
            return RouteResult(True, "", 0, 0, 0, 0, 0, 0, [], 0, 0, 0)
        if sum(qty[c] for c in seq) > cap + 1e-6:
            return RouteResult(False, "cap", float("inf"), 0, 0, 0, 0, 0, [], 0, 0, 0)
        return RouteResult(True, "", objective_of(ctx, depot_node, [seq]), 0, 0, 0, 0, 0, [], 0, 0, 0)

    return ev


def operator_ablation(seeds: int = 6) -> dict:
    sc = base_scenario()
    ctx = make_context(sc)
    out = {}
    for adaptive in (True, False):
        costs = []
        for s in range(seeds):
            _best, st = IRPSolver(ctx, seed=s, adaptive=adaptive).solve(500, 30)
            costs.append(st.best_cost)
        out["adaptive" if adaptive else "uniform"] = {"mean": round(statistics.mean(costs), 1),
                                                       "sd": round(statistics.pstdev(costs), 1), "runs": costs}
        print(out)
    return out


def twin_all() -> dict:
    sc = base_scenario()
    out = {}
    for name in SCENARIOS:
        out[name] = {}
        for pol in ("baseline", "alns"):
            r = simulate(sc, pol, name)
            out[name][pol] = {"summary": r.summary(), "days": [d.__dict__ for d in r.days]}
            print(name, pol, out[name][pol]["summary"])
    return out


if __name__ == "__main__":
    (OUT / "milp_gap.json").write_text(json.dumps(milp_gap(), indent=1))
    (OUT / "operator_ablation.json").write_text(json.dumps(operator_ablation(), indent=1))
    (OUT / "twin.json").write_text(json.dumps(twin_all(), indent=1))
