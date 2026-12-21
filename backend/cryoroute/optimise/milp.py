"""Exact check: a capacitated VRP (MTZ formulation) solved to optimality with HiGHS.

Used only on small single-day sub-problems to measure how far the ALNS is from a proven
optimum on the same stops, tankers and objective (km cost + drive-time cost + fixed
cost per tanker used). Drop sizes are fixed at the midday fill-to-target quantity and
reloads are not modelled, so instances are drawn where one load per tanker is enough.
"""

from __future__ import annotations

import itertools

import pulp

from cryoroute.domain.models import Tanker
from cryoroute.optimise.evaluate import PlanningContext


def solve_cvrp(ctx: PlanningContext, depot_node: int, stops: list[str], qty: dict[str, float],
               tankers: list[Tanker], time_limit: float = 60.0) -> dict:
    cm = ctx.net.costs
    D, T = ctx.net.dist_km, ctx.net.time_min
    nodes = [depot_node] + [ctx.customer(c).node for c in stops]
    n = len(nodes)
    K = len(tankers)
    cap = tankers[0].capacity_kg
    q = [0.0] + [qty[c] for c in stops]

    def arc(i: int, j: int) -> float:
        return cm.per_km * D[nodes[i]][nodes[j]] + cm.per_hour * T[nodes[i]][nodes[j]] / 60

    m = pulp.LpProblem("cvrp", pulp.LpMinimize)
    x = {(i, j): pulp.LpVariable(f"x_{i}_{j}", cat="Binary") for i in range(n) for j in range(n) if i != j}
    u = {i: pulp.LpVariable(f"u_{i}", lowBound=q[i], upBound=cap) for i in range(1, n)}
    used = pulp.lpSum(x[0, j] for j in range(1, n))
    m += pulp.lpSum(arc(i, j) * v for (i, j), v in x.items()) + cm.per_tanker_day * used
    for j in range(1, n):
        m += pulp.lpSum(x[i, j] for i in range(n) if i != j) == 1
        m += pulp.lpSum(x[j, k] for k in range(n) if k != j) == 1
    m += used <= K
    m += pulp.lpSum(x[j, 0] for j in range(1, n)) == used
    for i in range(1, n):
        for j in range(1, n):
            if i != j:
                m += u[i] - u[j] + cap * x[i, j] <= cap - q[j]
    status = m.solve(pulp.HiGHS(msg=False, timeLimit=time_limit))
    routes = []
    succ = {i: j for (i, j), v in x.items() if v.value() and v.value() > 0.5}
    for j in [j for (i, j) in x if i == 0 and x[i, j].value() > 0.5]:
        r, cur = [], j
        while cur != 0:
            r.append(stops[cur - 1])
            cur = succ[cur]
        routes.append(r)
    return {"status": pulp.LpStatus[status], "objective": pulp.value(m.objective), "routes": routes}


def objective_of(ctx: PlanningContext, depot_node: int, routes: list[list[str]]) -> float:
    cm = ctx.net.costs
    D, T = ctx.net.dist_km, ctx.net.time_min
    total = 0.0
    for r in routes:
        if not r:
            continue
        path = [depot_node] + [ctx.customer(c).node for c in r] + [depot_node]
        total += cm.per_tanker_day + sum(cm.per_km * D[a][b] + cm.per_hour * T[a][b] / 60 for a, b in itertools.pairwise(path))
    return total
