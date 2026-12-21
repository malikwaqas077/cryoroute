# CryoRoute

**Inventory routing, run-out forecasting and a digital twin for bulk industrial-gas deliveries.**

A self-initiated demo by Waqas Ahmad for the University of Manchester × BOC KTP, *AI & Optimisation Research Engineer (Logistics)*, ref HUM-032864.
It is not affiliated with or endorsed by BOC or Linde, and it uses no BOC data.

- **Live demo:** https://waqas-thinkcentre-m91p.tail92ae0.ts.net/cryoroute/
- **Walkthrough video (100 s):** [docs/CryoRoute_Demo_Waqas_Ahmad.mp4](docs/CryoRoute_Demo_Waqas_Ahmad.mp4), also attached to the [v0.1.0 release](https://github.com/malikwaqas077/cryoroute/releases/tag/v0.1.0)
- **API docs:** `/cryoroute/api/docs` on the live site

![Delivery plan](docs/screenshots/03-plan.png)

## The problem

A bulk gas supplier that manages its customers' tanks (vendor-managed inventory) has to decide every day which tanks get a delivery, on which day, on which tanker, in what order, and how much to drop.
Tanks must never run dry, and hospitals' medical oxygen least of all.
Tankers are product-specific, some sites take only rigid vehicles, sites have delivery windows, and drivers have shift and driving-hour limits.
Planners also need to trust and overrule the tool.
This is the inventory routing problem (IRP), and it is the core of the KTP brief: optimisation algorithms, a digital-twin simulation and a decision-support interface fit for industrial use.

## What CryoRoute does

| Screen | What it shows |
|---|---|
| **Overview** | Estate map coloured by how soon each tank reaches safety stock, today's plan compared with a re-order-point rule, and the 28-day twin headline. |
| **Tanks & forecasts** | For each tank: a weekday-profile forecast with a P10–P90 band and the P90 time to safety stock, backtested against a naive 7-day average. |
| **Delivery plan** | A 2–5 day rolling plan from ALNS, with a route map, tanker timelines and a reason for every stop and every tank left out. The planner can force, pin or exclude a stop, or put a tanker off the road, and then re-optimise. |
| **Digital twin** | 28 simulated days under 4 scenarios (normal, +25% demand surge, tanker outage, winter roads). Both policies face exactly the same random draws. |
| **Method & evidence** | ALNS compared with an exact MILP, an operator-selection ablation, convergence, model rules and honest limits. |
| **Planner's assistant** | Plain-English answers about the current plan, from Claude (capped per day) or a rules-based fallback. It reads the plan and cannot change it. |

## Results (synthetic estate: 54 tanks, 10 tankers, 2 depots)

All numbers below come from `backend/scripts/benchmark.py`; the outputs are saved in `backend/results/`.

**28-day digital twin, CryoRoute vs a re-order-point policy, same random draws:**

| Scenario | Tank run-outs (tank-days) | Cost per tonne | Km driven |
|---|---|---|---|
| Normal month | 9 → **0** | £47.04 → **£35.09** (−25%) | 25,358 → **19,571** (−23%) |
| Demand surge +25% | 56 → **8** | £45.46 → **£35.68** | 27,763 → **23,733** |
| Tanker off the road for 10 days | 9 → **0** | £47.13 → **£36.55** | 25,365 → **20,353** |
| Winter roads | 27 → **4** | £46.42 → **£37.56** | 26,000 → **21,212** |

- **Forecasting:** the mean backtest error (MAPE) is 13.4%, against 33.4% for a 7-day moving average.
- **Exact check:** on 10 single-day routing sub-problems (9 to 11 sites, up to 3 tankers), HiGHS proved the optimum in 4 to 193 s. ALNS matched it on 8 of 10 and averaged 0.24% above it (worst 1.8%), in about 0.1 s each (`backend/results/milp_gap.json`).
- **Ablation:** on this instance size, adaptive operator selection gives no measurable gain over a uniform choice. That is reported as-is; whether it helps at real fleet scale is a research question for the KTP.

The surge result shows a real limit: the forecast lags a sudden 25% jump in demand. In a KTP, customer production plans and telemetry anomaly detection would feed in here.

## How it works

```mermaid
flowchart LR
  T[Tank telemetry<br/>8 weeks daily use] --> F[Forecast<br/>weekday profile x smoothed level<br/>P10/P50/P90]
  F --> C[Candidates<br/>must-visit by day d<br/>optional early drops]
  C --> A[ALNS<br/>5 destroy x 2 repair<br/>adaptive weights, SA, 2-opt]
  L[Planner locks<br/>force / pin / exclude<br/>tankers off road] --> A
  E[Route evaluator<br/>windows, shifts, 9 h driving,<br/>breaks, reloads, rigid-only] --- A
  A --> X[Explanations<br/>why each stop / omission]
  X --> UI[React UI + assistant]
  A --> TW[Digital twin<br/>28 days, hidden demand,<br/>noisy roads, defects]
  M[Exact MILP<br/>HiGHS] -. validates .-> A
  R[OSM road matrix<br/>OSRM, cached] --> E
```

**Layers (backend/cryoroute):**

- `domain/`: plain dataclasses (Customer, Tanker, Depot, Network, CostModel).
- `data/`: the synthetic estate generator and the cached road matrix (OpenStreetMap via OSRM, HGV time ×1.18).
- `forecast/`: per-tank consumption model, backtest and run-out quantiles.
- `optimise/`
  - `evaluate.py` is the single source of truth for feasibility and cost.
  - `candidates.py` works out deadlines and handles locks.
  - `alns.py` holds the search (strategy-style destroy and repair heuristics, roulette selection, simulated annealing, 2-opt/relocate on new bests).
  - `baseline.py` is the re-order-point policy.
  - `milp.py` is the exact MTZ CVRP solved with HiGHS.
- `twin/`: day-by-day stochastic simulator using common random numbers.
- `services/`: the planning service (context, explanations, KPIs) and the assistant with its daily cap and offline fallback.
- `api/`: the FastAPI routers and Pydantic schemas. The built React app is served under the same base path.

**Why this stack:** the optimisation and simulation belong in Python, next to the OR and ML libraries a research team uses (HiGHS, NumPy). A typed FastAPI service can be plugged into existing planning and telemetry systems. A React front end gives planners a responsive, map-based tool rather than a notebook.

## Run it

```bash
# backend (Python 3.12, uv)
cd backend && uv sync && uv run uvicorn cryoroute.api.app:app --port 8513
# frontend
cd frontend && npm ci && npm run build      # served by the API at http://127.0.0.1:8513/cryoroute/
# or everything in Docker
docker compose up --build
```

Set `ANTHROPIC_API_KEY` to enable Claude in the assistant. Without it, the rules-based answers are used.

**Tests:** 32 backend tests (pytest, 90% coverage) cover feasibility rules, locks, determinism, the MILP against brute force, the twin and the API. There are also frontend unit tests (Vitest) and 6 Playwright end-to-end journeys, including an axe accessibility check. CI runs everything and builds the Docker image.

```bash
cd backend && uv run pytest --cov=cryoroute
cd frontend && npm test && PW_CHROME=/usr/bin/google-chrome npx playwright test
uv run python scripts/benchmark.py   # regenerates backend/results/*
```

## What is real and what is not

- **Real:** UK towns and OpenStreetMap road distances and times; the algorithms, solver, simulator and tests; the benchmark numbers on this estate.
- **Synthetic:** every customer, tank size, consumption history, cost rate and depot location. Drivers' hours rules are simplified (one break rule, no weekly limits). There is one tank per site and one product per tanker; plant production limits and multi-compartment vehicles are not modelled.

## Roadmap a KTP would follow

1. Requirements with BOC planners and IT; a data audit of telemetry, orders and historic plans.
2. Replay historic weeks through the twin to calibrate demand, travel and service times against what actually happened.
3. Extend the model to multi-compartment tankers, plant capacity, driver rosters and full drivers'-hours rules, and add rolling-horizon terminal costs.
4. Research hyper-heuristics that learn operator selection across days and regions, then benchmark against the current tool and exact bounds.
5. Co-design the decision-support screens with planners, log their overrides, and learn from them.
6. Pilot in one region, measure km per tonne, run-outs and planner time, then roll out.

## Licence

MIT. Map tiles © OpenStreetMap contributors.
