"""Adaptive Large Neighbourhood Search for the multi-period inventory routing problem.

Solution = for every (day, tanker) an ordered list of customers, plus an unassigned pool.
Each iteration picks a destroy and a repair heuristic by roulette over adaptive weights
(a selection hyper-heuristic: the search learns which low-level heuristics pay off on
this instance) and accepts by simulated annealing. ``adaptive=False`` freezes weights
at uniform for the ablation in the benchmark.
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field

from cryoroute.optimise.candidates import Candidate, Locks, build_candidates
from cryoroute.optimise.evaluate import EMPTY, PlanningContext, RouteResult, evaluate_route, vehicle_fits

MISS_PENALTY = 6000.0
MISS_PENALTY_CRITICAL = 25000.0

DESTROY = ("random", "worst", "related", "route", "day")
REPAIR = ("greedy", "regret2")
SCORES = (33.0, 9.0, 13.0)  # new best, better than current, accepted
REACTION = 0.15
SEGMENT = 40


@dataclass
class Solution:
    routes: dict[tuple[int, str], list[str]]
    results: dict[tuple[int, str], RouteResult]
    unassigned: set[str]

    def copy(self) -> Solution:
        return Solution({k: list(v) for k, v in self.routes.items()}, dict(self.results), set(self.unassigned))

    def where(self) -> dict[str, tuple[int, str]]:
        return {cid: key for key, seq in self.routes.items() for cid in seq}


@dataclass
class SearchStats:
    iterations: int = 0
    seconds: float = 0.0
    history: list[float] = field(default_factory=list)
    weights_destroy: dict[str, float] = field(default_factory=dict)
    weights_repair: dict[str, float] = field(default_factory=dict)
    usage_destroy: dict[str, int] = field(default_factory=dict)
    initial_cost: float = 0.0
    best_cost: float = 0.0


class IRPSolver:
    def __init__(self, ctx: PlanningContext, locks: Locks | None = None, seed: int = 1, adaptive: bool = True):
        self.ctx = ctx
        self.locks = locks or Locks()
        self.rng = random.Random(seed)
        self.adaptive = adaptive
        self.cands: dict[str, Candidate] = build_candidates(ctx, self.locks)
        self.keys = [
            (d, t.id) for d in range(ctx.horizon) for t in ctx.net.tankers if ctx.available(d, t.id)
        ]
        self.tankers = {t.id: t for t in ctx.net.tankers}
        self.pinned = set(self.locks.pin)
        self._eval_cache: dict[tuple, RouteResult] = {}

    # ---------- cost ----------
    def route_eval(self, key: tuple[int, str], seq: list[str]) -> RouteResult:
        ck = (key, tuple(seq))
        r = self._eval_cache.get(ck)
        if r is None:
            r = evaluate_route(self.ctx, key[0], self.tankers[key[1]], seq)
            if len(self._eval_cache) > 400_000:
                self._eval_cache.clear()
            self._eval_cache[ck] = r
        return r

    def miss_cost(self, cid: str) -> float:
        cand = self.cands[cid]
        if not cand.must:
            return 0.0
        return MISS_PENALTY_CRITICAL if self.ctx.customer(cid).priority == "critical" else MISS_PENALTY

    def total(self, s: Solution) -> float:
        return sum(r.cost for r in s.results.values()) + sum(self.miss_cost(c) for c in s.unassigned)

    # ---------- insertion ----------
    def _options(self, s: Solution, cid: str) -> list[tuple[float, tuple[int, str], int, RouteResult]]:
        c = self.ctx.customer(cid)
        cand = self.cands[cid]
        out = []
        pin = self.locks.pin.get(cid)
        for key in self.keys:
            d, tid = key
            if d not in cand.allowed_days or not vehicle_fits(c, self.tankers[tid]):
                continue
            if pin and key != pin:
                continue
            seq = s.routes[key]
            old = s.results[key].cost
            for i in range(len(seq) + 1):
                new_seq = seq[:i] + [cid] + seq[i:]
                r = self.route_eval(key, new_seq)
                if r.feasible:
                    out.append((r.cost - old, key, i, r))
        return out

    def _apply(self, s: Solution, cid: str, key: tuple[int, str], i: int, r: RouteResult) -> None:
        s.routes[key].insert(i, cid)
        s.results[key] = r
        s.unassigned.discard(cid)

    def _worth(self, cid: str, delta: float) -> bool:
        return self.cands[cid].must or delta < 0

    def repair_greedy(self, s: Solution) -> None:
        pool = sorted(s.unassigned, key=lambda c: (not self.cands[c].must, self.cands[c].deadline, self.rng.random()))
        for cid in pool:
            opts = self._options(s, cid)
            if not opts:
                continue
            best = min(opts, key=lambda o: o[0])
            if self._worth(cid, best[0]):
                self._apply(s, cid, best[1], best[2], best[3])

    def repair_regret2(self, s: Solution) -> None:
        pool = set(s.unassigned)
        while pool:
            best_pick = None
            for cid in pool:
                opts = self._options(s, cid)
                if not opts:
                    continue
                # best option per route, then regret between best and second-best route
                per_route: dict = {}
                for o in opts:
                    if o[1] not in per_route or o[0] < per_route[o[1]][0]:
                        per_route[o[1]] = o
                ranked = sorted(per_route.values(), key=lambda o: o[0])
                if not self._worth(cid, ranked[0][0]):
                    continue
                regret = (ranked[1][0] - ranked[0][0]) if len(ranked) > 1 else 1e6
                score = regret + (1e5 if self.cands[cid].must else 0)
                if best_pick is None or score > best_pick[0]:
                    best_pick = (score, cid, ranked[0])
            if best_pick is None:
                break
            _, cid, o = best_pick
            self._apply(s, cid, o[1], o[2], o[3])
            pool.discard(cid)

    # ---------- removal ----------
    def _remove(self, s: Solution, cids: list[str]) -> None:
        where = s.where()
        touched = set()
        for cid in cids:
            if cid in self.pinned or cid not in where:
                continue
            key = where[cid]
            s.routes[key].remove(cid)
            s.unassigned.add(cid)
            touched.add(key)
        for key in touched:
            s.results[key] = self.route_eval(key, s.routes[key])

    def _n_remove(self, s: Solution) -> int:
        assigned = sum(len(v) for v in s.routes.values())
        return max(2, min(18, int(assigned * self.rng.uniform(0.1, 0.3))))

    def destroy(self, s: Solution, op: str) -> None:
        assigned = [c for seq in s.routes.values() for c in seq if c not in self.pinned]
        if not assigned:
            return
        n = min(self._n_remove(s), len(assigned))
        if op == "random":
            self._remove(s, self.rng.sample(assigned, n))
        elif op == "worst":
            gains = []
            for key, seq in s.routes.items():
                base = s.results[key].cost
                for i, cid in enumerate(seq):
                    if cid in self.pinned:
                        continue
                    r = self.route_eval(key, seq[:i] + seq[i + 1:])
                    gains.append((base - r.cost if r.feasible else 0.0, cid))
            gains.sort(reverse=True)
            # randomised worst removal (Ropke & Pisinger, p = 3)
            picked = []
            while gains and len(picked) < n:
                j = int(len(gains) * self.rng.random() ** 3)
                picked.append(gains.pop(j)[1])
            self._remove(s, picked)
        elif op == "related":
            seed = self.rng.choice(assigned)
            sc = self.ctx.customer(seed)
            D = self.ctx.net.dist_km
            where = s.where()
            rel = sorted(
                assigned,
                key=lambda c: D[sc.node][self.ctx.customer(c).node] + 40 * abs(where[c][0] - where[seed][0]),
            )
            self._remove(s, rel[:n])
        elif op == "route":
            used = [k for k, v in s.routes.items() if v]
            key = self.rng.choice(used)
            self._remove(s, list(s.routes[key]))
        elif op == "day":
            day = self.rng.randrange(self.ctx.horizon)
            on_day = [c for k, v in s.routes.items() if k[0] == day for c in v]
            self._remove(s, self.rng.sample(on_day, min(n, len(on_day))) if on_day else [])

    # ---------- local search ----------
    def improve_routes(self, s: Solution) -> None:
        """Intra-route 2-opt and relocate until no move improves (first improvement)."""
        for key, seq in s.routes.items():
            if len(seq) < 2:
                continue
            best_seq, best_cost = list(seq), s.results[key].cost
            improved = True
            while improved:
                improved = False
                n = len(best_seq)
                moves = [best_seq[:i] + best_seq[i:j + 1][::-1] + best_seq[j + 1:]
                         for i in range(n - 1) for j in range(i + 1, n)]
                for i in range(n):
                    rest = best_seq[:i] + best_seq[i + 1:]
                    moves += [rest[:k] + [best_seq[i]] + rest[k:] for k in range(n) if k != i]
                for cand in moves:
                    r = self.route_eval(key, cand)
                    if r.feasible and r.cost < best_cost - 1e-6:
                        best_seq, best_cost, improved = cand, r.cost, True
                        break
            if best_seq != seq:
                s.routes[key] = best_seq
                s.results[key] = self.route_eval(key, best_seq)

    # ---------- main loop ----------
    def initial(self) -> Solution:
        s = Solution({k: [] for k in self.keys}, {k: EMPTY for k in self.keys}, set(self.cands))
        self.repair_greedy(s)
        return s

    def solve(self, iterations: int = 600, time_limit: float = 6.0) -> tuple[Solution, SearchStats]:
        t0 = time.perf_counter()
        cur = self.initial()
        self.improve_routes(cur)
        best = cur.copy()
        cur_cost = best_cost = self.total(cur)
        stats = SearchStats(initial_cost=cur_cost)
        wd = {o: 1.0 for o in DESTROY}
        wr = {o: 1.0 for o in REPAIR}
        sd = {o: 0.0 for o in DESTROY}
        sr = {o: 0.0 for o in REPAIR}
        nd = {o: 0 for o in DESTROY}
        nr = {o: 0 for o in REPAIR}
        usage = {o: 0 for o in DESTROY}
        temp0 = max(1.0, 0.03 * abs(cur_cost) / math.log(2))
        it = 0
        while it < iterations and time.perf_counter() - t0 < time_limit:
            it += 1
            temp = temp0 * (1 - it / iterations) + 1e-3
            dop = self._roulette(wd)
            rop = self._roulette(wr)
            usage[dop] += 1
            cand = cur.copy()
            self.destroy(cand, dop)
            (self.repair_greedy if rop == "greedy" else self.repair_regret2)(cand)
            cost = self.total(cand)
            score = 0.0
            if cost < best_cost - 1e-6:
                self.improve_routes(cand)
                cost = self.total(cand)
                best, best_cost, score = cand.copy(), cost, SCORES[0]
                cur, cur_cost = cand, cost
            elif cost < cur_cost - 1e-6:
                cur, cur_cost, score = cand, cost, SCORES[1]
            elif self.rng.random() < math.exp(-(cost - cur_cost) / temp):
                cur, cur_cost, score = cand, cost, SCORES[2]
            sd[dop] += score
            sr[rop] += score
            nd[dop] += 1
            nr[rop] += 1
            if self.adaptive and it % SEGMENT == 0:
                for w, sc, n in ((wd, sd, nd), (wr, sr, nr)):
                    for o in w:
                        if n[o]:
                            w[o] = (1 - REACTION) * w[o] + REACTION * sc[o] / n[o]
                        w[o] = max(w[o], 0.05)
                        sc[o], n[o] = 0.0, 0
            if it % 10 == 0:
                stats.history.append(round(best_cost, 1))
        stats.iterations = it
        stats.seconds = round(time.perf_counter() - t0, 2)
        stats.weights_destroy = {k: round(v, 3) for k, v in wd.items()}
        stats.weights_repair = {k: round(v, 3) for k, v in wr.items()}
        stats.usage_destroy = usage
        stats.best_cost = round(best_cost, 1)
        return best, stats

    def _roulette(self, w: dict[str, float]) -> str:
        if not self.adaptive:
            return self.rng.choice(list(w))
        r = self.rng.random() * sum(w.values())
        for k, v in w.items():
            r -= v
            if r <= 0:
                return k
        return k
