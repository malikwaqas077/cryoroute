import math

from cryoroute.forecast.consumption import forecast_tank, runout_day


def test_network_shape(sc):
    n = sc.net
    assert len(n.customers) == 54 and len(n.depots) == 2 and len(n.tankers) == 10
    size = len(n.depots) + len(n.customers)
    assert len(n.dist_km) == size and all(len(r) == size for r in n.dist_km)
    assert all(n.dist_km[i][i] == 0 for i in range(size))
    assert "OSRM" in n.matrix_source  # real road matrix is cached in the repo


def test_customers_are_consistent(sc):
    for c in sc.net.customers:
        assert 0 < c.safety_kg < c.fill_target_kg <= c.capacity_kg
        assert c.safety_kg <= c.level_kg <= c.capacity_kg
        assert c.open_min < c.close_min


def test_forecast_beats_naive_on_average(sc):
    m = [f.mape_model for f in sc.forecasts.values()]
    n = [f.mape_naive for f in sc.forecasts.values()]
    assert sum(m) / len(m) < sum(n) / len(n)


def test_forecast_recovers_weekly_pattern():
    weekday = [1000.0] * 5 + [300.0, 300.0]
    hist = [weekday[i % 7] for i in range(56)]
    fc = forecast_tank("X", hist, weekday_today=0)
    assert fc.daily_mean[0] > 900 and fc.daily_mean[5] < 400
    assert fc.mape_model < 0.01


def test_p90_runs_out_sooner_than_p50(sc):
    c = sc.net.customers[0]
    fc = sc.forecasts[c.id]
    r50 = runout_day(c.level_kg, c.safety_kg, fc, 0.5)
    r90 = runout_day(c.level_kg, c.safety_kg, fc, 0.9)
    assert r90 <= r50
    assert runout_day(c.safety_kg - 1, c.safety_kg, fc) == 0.0
    assert math.isinf(runout_day(1e9, 0, fc))
