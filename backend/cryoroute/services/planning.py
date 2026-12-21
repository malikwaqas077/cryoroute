"""Planning service: builds the context from telemetry, runs a policy and explains the result."""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

from cryoroute.data.generator import Telemetry, build_network
from cryoroute.domain.models import Network
from cryoroute.forecast.consumption import TankForecast, forecast_all
from cryoroute.optimise.alns import IRPSolver, SearchStats, Solution
from cryoroute.optimise.baseline import baseline_plan
from cryoroute.optimise.candidates import Candidate, Locks, build_candidates
from cryoroute.optimise.evaluate import PlanningContext, evaluate_route, vehicle_fits

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


@dataclass
class Scenario:
    net: Network
    telemetry: Telemetry
    forecasts: dict[str, TankForecast]
    true_rate: dict[str, float]


@lru_cache(maxsize=1)
def base_scenario() -> Scenario:
    net, tel, rate = build_network()
    return Scenario(net, tel, forecast_all(tel.daily_kg, tel.weekday_of_today), rate)


def hhmm(minute: float) -> str:
    m = round(minute)
    return f"{m // 60:02d}:{m % 60:02d}"


def when(days: float, weekday0: int) -> str:
    if not math.isfinite(days):
        return "beyond 14 days"
    d = int(days)
    return f"{DAYS[(weekday0 + d) % 7]} {hhmm((days - d) * 1440)}"


def make_context(sc: Scenario, horizon: int = 3, unavailable: list[tuple[int, str]] | None = None) -> PlanningContext:
    levels = {c.id: c.level_kg for c in sc.net.customers}
    avail = {k: False for k in (unavailable or [])}
    return PlanningContext(sc.net, levels, sc.forecasts, horizon, sc.telemetry.weekday_of_today,
                           tanker_available=avail)


def run_policy(ctx: PlanningContext, policy: str, locks: Locks | None = None, seed: int = 1,
               iterations: int = 600, time_limit: float = 6.0, adaptive: bool = True
               ) -> tuple[Solution, SearchStats | None, dict[str, Candidate]]:
    locks = locks or Locks()
    cands = build_candidates(ctx, locks)
    if policy == "baseline":
        return baseline_plan(ctx, locks), None, cands
    solver = IRPSolver(ctx, locks, seed=seed, adaptive=adaptive)
    best, stats = solver.solve(iterations, time_limit)
    return best, stats, solver.cands


def kpis(ctx: PlanningContext, sol: Solution, day: int | None = None) -> dict:
    rs = [r for (d, _), r in sol.results.items() if (day is None or d == day) and r.stops]
    km = sum(r.km for r in rs)
    t = sum(r.delivered_kg for r in rs) / 1000
    cm = ctx.net.costs
    cost = sum(cm.per_km * r.km + cm.per_hour * r.duty_min / 60 + cm.per_tanker_day for r in rs)
    return {
        "deliveries": sum(len(r.stops) for r in rs),
        "tanker_days": len(rs),
        "km": round(km, 1),
        "tonnes": round(t, 1),
        "km_per_tonne": round(km / t, 2) if t else None,
        "cost_gbp": round(cost),
        "cost_per_tonne": round(cost / t, 2) if t else None,
        "co2_kg": round(km * cm.co2_kg_per_km),
        "driver_hours": round(sum(r.duty_min for r in rs) / 60, 1),
        "reloads": sum(r.reloads for r in rs),
        "risk_flags": sum(1 for r in rs for s in r.stops if s.level_before_p90 < ctx.customer(s.customer_id).safety_kg),
    }


def explain(ctx: PlanningContext, sol: Solution, cands: dict[str, Candidate], locks: Locks) -> dict:
    w0 = ctx.weekday0
    net = ctx.net
    tankers = {t.id: t for t in net.tankers}
    days = []
    for d in range(ctx.horizon):
        routes = []
        for (dd, tid), seq in sol.routes.items():
            if dd != d or not seq:
                continue
            r = sol.results[(dd, tid)]
            stops = []
            for i, s in enumerate(r.stops):
                c = ctx.customer(s.customer_id)
                cand = cands.get(c.id)
                without = evaluate_route(ctx, d, tankers[tid], [x for x in seq if x != c.id])
                detour = r.km - without.km if without.feasible else None
                after = s.level_before_p50 + s.qty_kg
                if c.id in locks.pin or c.id in locks.force_day:
                    why = "Planner override: kept on this day."
                elif cand and cand.must:
                    why = (f"P90 forecast reaches safety stock {when(cand.runout_p90_days, w0)}; "
                           f"latest day to deliver is {DAYS[(w0 + cand.deadline) % 7]}.")
                else:
                    why = (f"Early drop: room for {s.qty_kg / 1000:.1f} t and the stop adds only "
                           f"{detour:.0f} km to a route already out." if detour is not None else "Early drop.")
                stops.append({
                    "seq": i + 1, "customer_id": c.id, "name": c.name, "lat": c.lat, "lon": c.lon,
                    "arrive": hhmm(s.arrive), "start": hhmm(s.start), "depart": hhmm(s.depart),
                    "qty_kg": round(s.qty_kg), "level_before_pct": round(100 * s.level_before_p50 / c.capacity_kg, 1),
                    "level_after_pct": round(100 * after / c.capacity_kg, 1),
                    "p90_below_safety": s.level_before_p90 < c.safety_kg,
                    "reload_before": s.reload_before, "break_before": s.break_before,
                    "detour_km": None if detour is None else round(detour, 1), "why": why,
                    "must": bool(cand and cand.must), "pinned": c.id in locks.pin, "priority": c.priority,
                })
            t = tankers[tid]
            dep = net.depot(t.depot_id)
            routes.append({
                "tanker_id": tid, "product": t.product.value, "vehicle": t.vehicle.value, "depot": dep.id,
                "depot_lat": dep.lat, "depot_lon": dep.lon, "capacity_kg": t.capacity_kg,
                "start": hhmm(t.shift_start), "end": hhmm(r.end), "km": round(r.km, 1),
                "duty_h": round(r.duty_min / 60, 2), "drive_h": round(r.drive_min / 60, 2),
                "delivered_kg": round(r.delivered_kg), "reloads": r.reloads, "breaks": r.breaks,
                "stops": stops,
            })
        routes.sort(key=lambda x: x["tanker_id"])
        days.append({"day": d, "label": f"Day {d + 1} ({DAYS[(w0 + d) % 7]})", "routes": routes,
                     "kpis": kpis(ctx, sol, d)})

    left_out = []
    for cid in sorted(sol.unassigned):
        cand = cands[cid]
        c = ctx.customer(cid)
        left_out.append({"customer_id": cid, "name": c.name, "must": cand.must,
                         "reason": _why_unassigned(ctx, sol, cand), "runout_p90": when(cand.runout_p90_days, w0)})
    return {"days": days, "unassigned": left_out, "kpis": kpis(ctx, sol)}


def _why_unassigned(ctx: PlanningContext, sol: Solution, cand: Candidate) -> str:
    c = ctx.customer(cand.customer_id)
    if not cand.must:
        return (f"Not needed yet (P90 safety stock {when(cand.runout_p90_days, ctx.weekday0)}); an early drop "
                f"would cost more than it saves, so it stays for a later plan.")
    fits = [t for t in ctx.net.tankers if vehicle_fits(c, t)]
    if not fits:
        return f"No tanker carries {c.product} in a vehicle the site can take ({c.max_vehicle.value} only)."
    reasons = set()
    for d in cand.allowed_days:
        for t in fits:
            if not ctx.available(d, t.id):
                reasons.add(f"{t.id} unavailable on day {d + 1}")
                continue
            r = evaluate_route(ctx, d, t, [c.id])
            if not r.feasible:
                reasons.add(r.reason)
    if reasons:
        return "No feasible slot: " + "; ".join(sorted(reasons)[:3]) + "."
    return ("Every compatible tanker is full on the allowed days. Planner action: add a shift, "
            "allow overtime or force another drop later.")


def tank_view(sc: Scenario) -> list[dict]:
    from cryoroute.forecast.consumption import runout_day

    w0 = sc.telemetry.weekday_of_today
    out = []
    for c in sc.net.customers:
        fc = sc.forecasts[c.id]
        r90 = runout_day(c.level_kg, c.safety_kg, fc, 0.9)
        r50 = runout_day(c.level_kg, c.safety_kg, fc, 0.5)
        proj = []
        for h in range(10 * 4 + 1):
            dd = h / 4
            proj.append({"t": dd, "p50": round(c.level_kg - fc.cumulative(dd, 0.5)),
                         "p90": round(c.level_kg - fc.cumulative(dd, 0.9)),
                         "p10": round(c.level_kg - fc.cumulative(dd, 0.1))})
        out.append({
            "id": c.id, "name": c.name, "sector": c.sector, "town": c.town, "lat": c.lat, "lon": c.lon,
            "product": c.product.value, "capacity_kg": c.capacity_kg, "safety_kg": c.safety_kg,
            "level_kg": c.level_kg, "level_pct": round(100 * c.level_kg / c.capacity_kg, 1),
            "fill_target_kg": c.fill_target_kg,
            "access": f"{hhmm(c.open_min)}-{hhmm(c.close_min)}" if c.close_min < 1440 else "24 h",
            "max_vehicle": c.max_vehicle.value, "priority": c.priority,
            "daily_use_kg": round(sum(fc.daily_mean[:7]) / 7),
            "runout_p90_days": None if not math.isfinite(r90) else r90,
            "runout_p50_days": None if not math.isfinite(r50) else r50,
            "runout_p90": when(r90, w0), "mape_model": round(fc.mape_model, 3), "mape_naive": round(fc.mape_naive, 3),
            "history": sc.telemetry.daily_kg[c.id][-28:], "projection": proj,
        })
    return out
