import pytest
from fastapi.testclient import TestClient

from cryoroute.api.app import app
from cryoroute.twin.simulator import simulate

client = TestClient(app)
B = "/cryoroute/api"


def test_twin_runs_and_uses_common_random_numbers(sc):
    a = simulate(sc, "baseline", "base", days=3, iterations=40)
    b = simulate(sc, "baseline", "base", days=3, iterations=40)
    assert [d.__dict__ for d in a.days] == [d.__dict__ for d in b.days]
    s = a.summary()
    assert s["deliveries"] > 0 and s["km"] > 0


def test_twin_outage_removes_tanker(sc):
    r = simulate(sc, "baseline", "tanker_down", days=4, iterations=40)
    assert "W-LOX-1" in r.days[3].tankers_out


def test_health_and_network():
    assert client.get(f"{B}/health").json() == {"status": "ok"}
    n = client.get(f"{B}/network").json()
    assert n["synthetic"] is True and len(n["tankers"]) == 10


def test_tanks_endpoint():
    t = client.get(f"{B}/tanks").json()
    assert len(t) == 54
    assert {"runout_p90", "projection", "history"} <= set(t[0])


@pytest.mark.parametrize("policy", ["alns", "baseline"])
def test_plan_endpoint(policy):
    r = client.post(f"{B}/plan", json={"policy": policy, "iterations": 60})
    assert r.status_code == 200
    j = r.json()
    assert j["policy"] == policy and j["plan_id"]
    assert j["kpis"]["deliveries"] > 0
    for day in j["days"]:
        for route in day["routes"]:
            assert all(s["why"] for s in route["stops"])


def test_plan_rejects_unknown_ids_and_bad_days():
    assert client.post(f"{B}/plan", json={"locks": {"exclude": ["NOPE"]}}).status_code == 422
    assert client.post(f"{B}/plan", json={"locks": {"force_day": {"C01": 9}}}).status_code == 422
    assert client.post(f"{B}/plan", json={"unavailable": [[0, "TRUCK"]]}).status_code == 422


def test_plan_with_force_and_assistant():
    j = client.post(f"{B}/plan", json={"locks": {"force_day": {"C10": 0}}, "iterations": 60}).json()
    on_day0 = [s["customer_id"] for r in j["days"][0]["routes"] for s in r["stops"]]
    unassigned = [u["customer_id"] for u in j["unassigned"]]
    assert "C10" in on_day0 or "C10" in unassigned
    a = client.post(f"{B}/assistant", json={"question": "Why is C10 on day 1?", "plan_id": j["plan_id"]}).json()
    assert "C10" in a["answer"] and a["engine"] in ("offline", "claude")


def test_assistant_unknown_plan():
    assert client.post(f"{B}/assistant", json={"question": "hi there", "plan_id": "x"}).status_code == 404


def test_twin_scenarios_listed():
    s = client.get(f"{B}/twin/scenarios").json()
    assert set(s) == {"base", "surge", "tanker_down", "winter"}
    assert client.get(f"{B}/twin/nope").status_code == 404


def test_root_redirects():
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/cryoroute/"
