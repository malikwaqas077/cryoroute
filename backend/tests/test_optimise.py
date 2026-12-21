import itertools

from cryoroute.optimise.alns import IRPSolver
from cryoroute.optimise.baseline import baseline_plan
from cryoroute.optimise.candidates import Locks, build_candidates
from cryoroute.optimise.evaluate import PlanningContext, vehicle_fits
from cryoroute.optimise.milp import objective_of, solve_cvrp


def test_candidates_have_valid_deadlines(ctx):
    cands = build_candidates(ctx)
    assert any(c.must for c in cands.values())
    for c in cands.values():
        assert c.allowed_days and min(c.allowed_days) >= 0 and max(c.allowed_days) < ctx.horizon
        if c.must:
            assert c.deadline <= ctx.horizon - 1


def test_alns_serves_every_must_visit(ctx):
    solver = IRPSolver(ctx, seed=3)
    best, stats = solver.solve(300, 20)
    missed = [c for c in best.unassigned if solver.cands[c].must]
    assert missed == []
    assert stats.best_cost <= stats.initial_cost
    for (d, tid), seq in best.routes.items():
        r = best.results[(d, tid)]
        assert r.feasible
        for cid in seq:
            assert d in solver.cands[cid].allowed_days


def test_alns_is_deterministic_for_a_seed(ctx):
    a, _ = IRPSolver(ctx, seed=9).solve(80, 20)
    b, _ = IRPSolver(ctx, seed=9).solve(80, 20)
    assert a.routes == b.routes


def test_locks_are_respected(ctx):
    cands = build_candidates(ctx)
    optional = next(c for c in cands.values() if not c.must)
    must = next(c for c in cands.values() if c.must)
    tid = next(t.id for t in ctx.net.tankers if vehicle_fits(ctx.customer(must.customer_id), t))
    locks = Locks(force_day={optional.customer_id: ctx.horizon - 1}, exclude={"C01"},
                  pin={must.customer_id: (must.allowed_days[0], tid)})
    best, _ = IRPSolver(ctx, locks, seed=2).solve(150, 20)
    where = best.where()
    assert where.get(must.customer_id) == (must.allowed_days[0], tid)
    assert "C01" not in where
    if optional.customer_id in where:
        assert where[optional.customer_id][0] == ctx.horizon - 1


def test_unavailable_tanker_gets_no_route(sc):
    from cryoroute.services.planning import make_context

    ctx = make_context(sc, 3, unavailable=[(0, "W-LOX-1"), (1, "W-LOX-1"), (2, "W-LOX-1")])
    best, _ = IRPSolver(ctx, seed=1).solve(100, 20)
    assert not any(tid == "W-LOX-1" and seq for (d, tid), seq in best.routes.items())


def test_adaptive_weights_move(ctx):
    _, stats = IRPSolver(ctx, seed=4).solve(200, 20)
    assert len(set(stats.weights_destroy.values())) > 1


def test_baseline_plans_day_one_only(ctx):
    sol = baseline_plan(ctx)
    assert all(d == 0 for (d, _) in sol.routes)
    assert all(r.feasible for r in sol.results.values())


def test_milp_matches_brute_force(sc):
    ctx = PlanningContext(sc.net, {c.id: c.level_kg for c in sc.net.customers}, sc.forecasts, 1)
    stops = [c.id for c in sc.net.customers if c.product.value == "LOX"][:5]
    qty = {c: 1000.0 for c in stops}
    t = next(t for t in sc.net.tankers if t.id == "W-LOX-1")
    depot = ctx.depot_node("W")
    res = solve_cvrp(ctx, depot, stops, qty, [t])
    assert res["status"] == "Optimal"
    brute = min(objective_of(ctx, depot, [list(p)]) for p in itertools.permutations(stops))
    assert abs(res["objective"] - brute) < 1e-3
    assert abs(objective_of(ctx, depot, res["routes"]) - brute) < 1e-3
