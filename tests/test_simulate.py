import random

import pytest
from fastapi.testclient import TestClient

from app import app
from simulation_engine.models import Rules, SimSettings, Strategy
from simulation_engine.simulate import _trades_on_day, run_many, run_one


class Script:
    """Вместо random: заранее заданная последовательность сделок, W — прибыль, L — убыток."""

    def __init__(self, trades):
        self.values = iter(0.0 if t == "W" else 0.999 for t in trades)

    def random(self):
        return next(self.values)


def play(trades, tpd=1.0, win_r=1.0, risk=0.01, sizing="fixed", horizon=60, **rules):
    r = dict(account_size=100_000, profit_target=0.10, max_daily_loss=0.05,
             daily_loss_base="start_of_day", max_loss=0.10, max_loss_type="static")
    r.update(rules)
    return run_one(Strategy(0.5, win_r, 1.0, tpd), Rules(**r),
                   SimSettings(risk, sizing, "parametric", horizon, 1, 1), Script(trades), True)


def test_pass_on_target():
    res = play("W" * 10)
    assert (res.outcome, res.day, res.final_balance) == ("pass", 10, 110_000)
    assert len(res.equity) == 11


def test_static_max_loss():
    res = play("L" * 10)
    assert (res.outcome, res.day, res.final_balance) == ("fail_max", 10, 90_000)


def test_trailing_max_loss_follows_peak():
    trades = "W" * 5 + "L" * 10
    assert play(trades, max_loss_type="trailing").final_balance == 95_000
    assert play(trades, horizon=15).outcome == "timeout"


def test_daily_loss_resets_each_day():
    assert play("L" * 5, tpd=5.0).outcome == "fail_daily"
    assert play("L" * 8, tpd=4.0, horizon=2).outcome == "timeout"


def test_daily_loss_base():
    # день 1: 100k -> 104k; день 2: -5k. Лимит 5% от 104k = 5.2k, от начального счёта = 5k
    trades = "WWWWW" + "LLLLL"
    kw = dict(tpd=5.0, win_r=0.8, horizon=2)
    assert play(trades, **kw).outcome == "timeout"
    assert play(trades, daily_loss_base="initial", **kw).outcome == "fail_daily"


def test_progressive_sizing_compounds():
    assert play("WW", sizing="progressive", horizon=2).final_balance == pytest.approx(102_010)


def test_balance_never_negative():
    res = play("L", risk=0.9, tpd=1.0)
    assert res.final_balance == pytest.approx(10_000)
    big = run_one(Strategy(0.0, 1.0, 5.0, 1.0),
                  Rules(100_000, 0.1, 0.05, "initial", 0.1, "static"),
                  SimSettings(0.5, "fixed", "parametric", 10, 1, 1), random.Random(1))
    assert (big.final_balance, big.max_drawdown) == (0, 1)


def test_fractional_trades_per_day():
    assert [_trades_on_day(d, 2.5) for d in range(1, 5)] == [2, 3, 2, 3]


def test_matches_gamblers_ruin_formula():
    # +-1R, цель +10R, лимит -10R, дневной лимит не мешает: P = 1 / (1 + (q/p)^10)
    s = run_many(Strategy(0.55, 1.0, 1.0, 1.0),
                 Rules(100_000, 0.10, 0.5, "initial", 0.10, "static"),
                 SimSettings(0.01, "fixed", "parametric", 3000, 7, 4000))
    expected = 1 / (1 + (0.45 / 0.55) ** 10)
    assert abs(s.p_pass - expected) < 4 * s.p_pass_se


FORM = dict(win_rate_pct=40, avg_win_r=1.8, avg_loss_r=1, trades_per_day=2, account_size=100_000,
            profit_target_pct=10, max_daily_loss_pct=5, max_loss_pct=10, risk_per_trade_pct=1,
            horizon_days=60, seed=1, n_runs=300)


def test_cors_only_for_local_pages():
    client = TestClient(app)

    def allowed(origin):
        r = client.options("/api/simulate", headers={
            "Origin": origin, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type"})
        return r.headers.get("access-control-allow-origin") == origin

    assert allowed("http://127.0.0.1:5500") and allowed("http://localhost:5500")
    assert not allowed("http://example.com") and not allowed("http://localhost.example.com")


def test_api():
    client = TestClient(app)
    first = client.post("/api/simulate", json=FORM)
    assert first.status_code == 200
    data = first.json()
    assert data["n_runs"] == 300 and len(data["sample_paths"]) == len(data["sample_outcomes"]) == 180
    assert set(data["final_balance_q"]) == {"p5", "p25", "p50", "p75", "p95"}
    assert client.post("/api/simulate", json=FORM).json() == data      # тот же seed
    assert client.post("/api/simulate", json={**FORM, "trades_per_day": 2.5}).status_code == 200
    assert client.post("/api/simulate", json={**FORM, "win_rate_pct": 140}).status_code == 400
    assert client.post("/api/simulate", json={**FORM, "model": "bootstrap"}).status_code == 501
    assert client.get("/").status_code == 200
