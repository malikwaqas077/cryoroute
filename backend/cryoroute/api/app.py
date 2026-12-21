"""FastAPI application: JSON API under <base>/api and the built React app under <base>/."""

from __future__ import annotations

import json
import logging
import threading
import uuid
from collections import OrderedDict

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from cryoroute.api.schemas import AssistantRequest, PlanRequest, TwinRequest
from cryoroute.config import settings
from cryoroute.optimise.candidates import Locks
from cryoroute.services import assistant
from cryoroute.services.planning import base_scenario, explain, kpis, make_context, run_policy, tank_view
from cryoroute.twin.simulator import SCENARIOS, simulate

logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("cryoroute")

api = APIRouter(prefix="/api")
_plans: OrderedDict[str, dict] = OrderedDict()
_twin_jobs: dict[str, dict] = {}
_lock = threading.Lock()


def _remember(plan: dict) -> str:
    pid = uuid.uuid4().hex[:10]
    with _lock:
        _plans[pid] = plan
        while len(_plans) > 50:
            _plans.popitem(last=False)
    return pid


@api.get("/health")
def health() -> dict:
    return {"status": "ok"}


@api.get("/network")
def network() -> dict:
    sc = base_scenario()
    n = sc.net
    return {
        "matrix_source": n.matrix_source,
        "depots": [d.__dict__ for d in n.depots],
        "tankers": [{"id": t.id, "depot": t.depot_id, "product": t.product.value, "capacity_kg": t.capacity_kg,
                     "vehicle": t.vehicle.value, "shift": "06:00-19:00"} for t in n.tankers],
        "customers": len(n.customers),
        "costs": n.costs.__dict__,
        "weekday0": sc.telemetry.weekday_of_today,
        "synthetic": True,
    }


@api.get("/tanks")
def tanks() -> list[dict]:
    return tank_view(base_scenario())


@api.post("/plan")
def plan(req: PlanRequest) -> dict:
    sc = base_scenario()
    known = {c.id for c in sc.net.customers}
    tankers = {t.id for t in sc.net.tankers}
    bad = [c for c in [*req.locks.force_day, *req.locks.exclude, *req.locks.pin] if c not in known]
    bad += [t for _, t in req.unavailable if t not in tankers] + [t for _, t in req.locks.pin.values() if t not in tankers]
    if bad:
        raise HTTPException(422, f"unknown ids: {sorted(set(bad))}")
    for d in [*req.locks.force_day.values(), *(p[0] for p in req.locks.pin.values())]:
        if not 0 <= d < req.horizon:
            raise HTTPException(422, f"day {d} outside the {req.horizon}-day horizon")
    ctx = make_context(sc, req.horizon, req.unavailable)
    locks = Locks(dict(req.locks.force_day), set(req.locks.exclude), dict(req.locks.pin))
    sol, stats, cands = run_policy(ctx, req.policy, locks, req.seed, req.iterations, settings.plan_time_limit_s)
    out = explain(ctx, sol, cands, locks)
    out["policy"] = req.policy
    out["stats"] = stats.__dict__ if stats else None
    out["candidates"] = {"must": sum(c.must for c in cands.values()), "optional": sum(not c.must for c in cands.values())}
    out["plan_id"] = _remember(out)
    return out


@api.get("/compare")
def compare() -> dict:
    """Day-1 plans from both policies on today's telemetry."""
    sc = base_scenario()
    ctx = make_context(sc, 3)
    res = {}
    for pol in ("baseline", "alns"):
        sol, _, _ = run_policy(ctx, pol, Locks(), 1, 600, settings.plan_time_limit_s)
        res[pol] = kpis(ctx, sol, 0)
    return res


@api.get("/benchmarks")
def benchmarks() -> dict:
    out = {}
    for name in ("milp_gap", "operator_ablation"):
        p = settings.results_dir / f"{name}.json"
        out[name] = json.loads(p.read_text()) if p.exists() else None
    return out


@api.get("/twin/scenarios")
def twin_scenarios() -> dict:
    return {k: v["label"] for k, v in SCENARIOS.items()}


@api.get("/twin/{scenario}")
def twin(scenario: str) -> dict:
    if scenario not in SCENARIOS:
        raise HTTPException(404, "unknown scenario")
    p = settings.results_dir / "twin.json"
    if p.exists():
        data = json.loads(p.read_text())
        if scenario in data:
            return {"status": "done", "scenario": scenario, "label": SCENARIOS[scenario]["label"], **data[scenario]}
    job = _twin_jobs.get(scenario)
    if job is None:
        return {"status": "missing", "scenario": scenario}
    return {"scenario": scenario, "label": SCENARIOS[scenario]["label"], **job}


@api.post("/twin")
def run_twin(req: TwinRequest) -> dict:
    """Re-run a scenario live (about 15-30 s); poll GET /twin/{scenario}."""
    if _twin_jobs.get(req.scenario, {}).get("status") == "running":
        return _twin_jobs[req.scenario]

    job = {"status": "running", "progress": 0}
    _twin_jobs[req.scenario] = job

    def work() -> None:
        try:
            sc = base_scenario()
            out = {}
            for i, pol in enumerate(("baseline", "alns")):
                r = simulate(sc, pol, req.scenario,
                             progress=lambda d, i=i: job.__setitem__("progress", round((i * 28 + d) / 56 * 100)))
                out[pol] = {"summary": r.summary(), "days": [d.__dict__ for d in r.days]}
            job.update(status="done", progress=100, **out)
        except Exception as exc:  # surface to the UI instead of a silent dead thread
            log.exception("twin failed")
            job.update(status="error", error=str(exc))

    threading.Thread(target=work, daemon=True).start()
    return job


@api.post("/assistant")
def ask(req: AssistantRequest) -> dict:
    plan = _plans.get(req.plan_id)
    if plan is None:
        raise HTTPException(404, "plan expired: re-run the plan and ask again")
    text, engine = assistant.answer(req.question, plan)
    return {"answer": text, "engine": engine}


def create_app() -> FastAPI:
    base = settings.base_path.rstrip("/")
    app = FastAPI(title="CryoRoute", version="0.1.0", docs_url=f"{base}/api/docs",
                  openapi_url=f"{base}/api/openapi.json")
    app.include_router(api, prefix=base)
    dist = settings.frontend_dist
    if dist.exists():
        app.mount(f"{base}/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get(f"{base}/{{path:path}}", include_in_schema=False)
        def spa(path: str):
            f = dist / path
            if path and f.is_file() and dist in f.resolve().parents:
                return FileResponse(f)
            return FileResponse(dist / "index.html")

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse(f"{base}/")

    return app


app = create_app()
