from dataclasses import replace

from cryoroute.domain.models import VehicleClass
from cryoroute.optimise.evaluate import EMPTY, evaluate_route, vehicle_fits


def _tanker(ctx, tid):
    return next(t for t in ctx.net.tankers if t.id == tid)


def _site(ctx, product, vehicle=None):
    for c in ctx.net.customers:
        if c.product.value == product and (vehicle is None or c.max_vehicle == vehicle):
            return c
    raise AssertionError("no site")


def test_empty_route_costs_nothing(ctx):
    assert evaluate_route(ctx, 0, ctx.net.tankers[0], []) is EMPTY


def test_product_mismatch_is_infeasible(ctx):
    lox = _site(ctx, "LOX")
    r = evaluate_route(ctx, 0, _tanker(ctx, "W-LIN-1"), [lox.id])
    assert not r.feasible and "cannot serve" in r.reason


def test_rigid_only_site_rejects_artic(ctx):
    c = _site(ctx, "LIN", VehicleClass.RIGID)
    assert not vehicle_fits(c, _tanker(ctx, "W-LIN-1"))
    assert vehicle_fits(c, _tanker(ctx, "W-LIN-R"))


def test_single_drop_fills_to_target(ctx):
    c = _site(ctx, "LIN", VehicleClass.RIGID)
    ctx.levels[c.id] = c.safety_kg + 200
    r = evaluate_route(ctx, 0, _tanker(ctx, "W-LIN-R"), [c.id])
    assert r.feasible
    s = r.stops[0]
    assert abs(s.level_before_p50 + s.qty_kg - c.fill_target_kg) < 1 or s.qty_kg == _tanker(ctx, "W-LIN-R").capacity_kg
    assert r.km > 0 and r.duty_min > 0


def test_reload_inserted_when_load_runs_out(ctx):
    t = _tanker(ctx, "W-LIN-R")
    sites = [c for c in ctx.net.customers if vehicle_fits(c, t)][:4]
    for c in sites:
        ctx.levels[c.id] = c.safety_kg
    r = evaluate_route(ctx, 0, t, [c.id for c in sites], enforce=False)
    assert r.reloads >= 1
    assert sum(s.qty_kg for s in r.stops) > t.capacity_kg


def test_break_after_long_driving(ctx):
    t = _tanker(ctx, "W-LIN-R")
    sites = [c for c in ctx.net.customers if vehicle_fits(c, t)]
    far = sorted(sites, key=lambda c: -ctx.net.time_min[0][c.node])[:3]
    r = evaluate_route(ctx, 0, t, [c.id for c in far], enforce=False)
    if r.drive_min > ctx.net.costs.break_after_drive_min:
        assert r.breaks >= 1


def test_access_window_enforced(ctx):
    c = _site(ctx, "LIN", VehicleClass.RIGID)
    closed = replace(c, open_min=6 * 60, close_min=6 * 60 + 31)
    ctx.net.customers[ctx.net.customers.index(c)] = closed
    ctx._cust[c.id] = closed
    try:
        r = evaluate_route(ctx, 0, _tanker(ctx, "W-LIN-R"), [c.id])
        assert not r.feasible and "window" in r.reason
    finally:
        ctx.net.customers[ctx.net.customers.index(closed)] = c
        ctx._cust[c.id] = c


def test_shift_end_enforced(ctx):
    t = replace(_tanker(ctx, "W-LIN-R"), shift_end=6 * 60 + 30)
    c = _site(ctx, "LIN", VehicleClass.RIGID)
    r = evaluate_route(ctx, 0, t, [c.id])
    assert not r.feasible and "shift" in r.reason
