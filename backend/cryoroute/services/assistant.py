"""Planner's assistant: answers questions about the current plan in plain English.

Claude is used when ANTHROPIC_API_KEY is set, capped per day for the public demo; otherwise
(or when the cap is hit) a deterministic answer is built from the same plan facts. The model
sees only the plan JSON and is told not to invent numbers or override the optimiser.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import date

from cryoroute.config import settings

log = logging.getLogger(__name__)
SYSTEM = (
    "You help a bulk industrial-gas transport planner understand a delivery plan produced by an "
    "optimiser. Answer only from the JSON facts given (routes, stops, reasons, KPIs, unassigned tanks). "
    "Be concise: at most 6 short sentences or bullets, plain text, UK English. Quote tank IDs and times "
    "exactly. If the facts do not answer the question, say what the planner should check. Never invent "
    "numbers and never claim a plan is safe without saying it rests on the forecast. The data is synthetic."
)


def _counter_path():
    return settings.results_dir / ".assistant_calls.json"


def take_quota() -> bool:
    today = date.today().isoformat()
    p = _counter_path()
    try:
        data = json.loads(p.read_text())
    except Exception:  # noqa: BLE001 - a corrupt counter file just resets the count
        data = {}
    n = data.get(today, 0)
    if n >= settings.assistant_daily_limit:
        return False
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({today: n + 1}))
    return True


def compact_plan(plan: dict) -> dict:
    days = []
    for d in plan["days"]:
        days.append({
            "day": d["label"], "kpis": d["kpis"],
            "routes": [{"tanker": r["tanker_id"], "product": r["product"], "end": r["end"], "km": r["km"],
                        "stops": [{"id": s["customer_id"], "name": s["name"], "arrive": s["arrive"],
                                   "kg": s["qty_kg"], "before_pct": s["level_before_pct"], "why": s["why"],
                                   "p90_below_safety": s["p90_below_safety"]} for s in r["stops"]]}
                       for r in d["routes"]],
        })
    return {"days": days, "unassigned": plan["unassigned"], "kpis": plan["kpis"]}


def offline_answer(question: str, plan: dict) -> str:
    q = question.lower()
    k = plan["kpis"]
    risky = [(d["label"], s) for d in plan["days"] for r in d["routes"] for s in r["stops"] if s["p90_below_safety"]]
    must_left = [u for u in plan["unassigned"] if u["must"]]
    lines = []
    for d in plan["days"]:
        for r in d["routes"]:
            for s in r["stops"]:
                if s["customer_id"].lower() in q:
                    lines.append(f"{s['customer_id']} ({s['name']}): {d['label']}, {r['tanker_id']} arrives "
                                 f"{s['arrive']}, drops {s['qty_kg']:,} kg. {s['why']}")
    for u in plan["unassigned"]:
        if u["customer_id"].lower() in q:
            lines.append(f"{u['customer_id']} is not in this plan. {u['reason']}")
    if lines:
        return "\n".join(lines)
    if "risk" in q or "safety" in q or "run" in q:
        if not risky and not must_left:
            return ("No stop is forecast (P90) to be below safety stock on arrival and every tank that needs a "
                    "drop in the horizon has one. This rests on the consumption forecast; check the Tanks view "
                    "for sites with a wide P10-P90 band.")
        out = [f"{lbl}: {s['customer_id']} may be below safety stock at {s['arrive']} (P90)." for lbl, s in risky[:5]]
        out += [f"{u['customer_id']} needs a drop but has no slot: {u['reason']}" for u in must_left[:3]]
        return "\n".join(out)
    return (f"The plan makes {k['deliveries']} deliveries over {len(plan['days'])} days using {k['tanker_days']} "
            f"tanker-days: {k['km']:,} km for {k['tonnes']} t, {k['km_per_tonne']} km per tonne, about "
            f"£{k['cost_gbp']:,}. {len(must_left)} tank(s) that need a drop have no slot. Ask about a tank ID "
            f"(e.g. 'Why is C07 on day 2?') or about risk.")


def answer(question: str, plan: dict) -> tuple[str, str]:
    fallback = offline_answer(question, plan)
    if not os.environ.get("ANTHROPIC_API_KEY") or not take_quota():
        return fallback, "offline"
    try:
        import anthropic

        msg = anthropic.Anthropic().messages.create(
            model=settings.assistant_model, max_tokens=500, system=SYSTEM,
            messages=[{"role": "user", "content": json.dumps({"question": question, "plan": compact_plan(plan)})}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
        return (text, "claude") if text else (fallback, "offline")
    except Exception as exc:  # noqa: BLE001 - network, quota, model errors: never break the planner's screen
        log.warning("assistant fallback: %s", exc)
        return fallback, "offline"
