"""Движок Монте-Карло: один прогон челленджа (run_one) и серия прогонов (run_many).

Правила проверяются после каждой закрытой сделки:
- дневной лимит: убыток от баланса на начало дня; процент берётся от этого же баланса
  ("start_of_day") или от начального счёта ("initial");
- максимальный убыток: "static" — от начального счёта, "trailing" — от пика баланса;
  размер лимита в обоих случаях — процент от начального счёта;
- касание лимита считается нарушением, касание цели — прохождением;
- если одна сделка нарушила оба лимита, исход — "fail_max".
"""
import random
from typing import List

from simulation_engine.models import RunResult, Rules, SimSettings, Strategy, Summary

SAMPLE_PATHS = 180          # сколько кривых капитала сохранять для графика


def _trades_on_day(day: int, trades_per_day: float) -> int:
    """Дробное число сделок распределяется по дням: 2.5 в день -> 2, 3, 2, 3, ..."""
    return int(day * trades_per_day + 1e-9) - int((day - 1) * trades_per_day + 1e-9)


def run_one(
    strategy: Strategy,
    rules: Rules,
    settings: SimSettings,
    rng: random.Random,
    keep_equity: bool = False,
) -> RunResult:
    if settings.model != "parametric":
        raise NotImplementedError("Модель bootstrap пока не реализована: нужен импорт сделок")

    account = rules.account_size
    eps = account * 1e-9    # запас на погрешность float при сравнении с лимитами
    target = account * (1 + rules.profit_target)
    max_loss = account * rules.max_loss
    fixed_risk = account * settings.risk_per_trade
    progressive = settings.sizing == "progressive"
    trailing = rules.max_loss_type == "trailing"

    balance = peak = account
    max_drawdown = 0.0
    n_trades = 0
    equity: List[float] = [balance] if keep_equity else []

    def result(outcome: str, day: int) -> RunResult:
        return RunResult(outcome, day, n_trades, balance, max_drawdown, equity)

    for day in range(1, settings.horizon_days + 1):
        day_start = balance
        daily_base = day_start if rules.daily_loss_base == "start_of_day" else account
        daily_floor = day_start - daily_base * rules.max_daily_loss

        for _ in range(_trades_on_day(day, strategy.trades_per_day)):
            risk = balance * settings.risk_per_trade if progressive else fixed_risk
            r = strategy.avg_win_r if rng.random() < strategy.win_rate else -strategy.avg_loss_r
            balance = max(0.0, balance + risk * r)      # счёт не уходит в минус
            n_trades += 1
            if keep_equity:
                equity.append(balance)

            peak = max(peak, balance)
            max_drawdown = max(max_drawdown, (peak - balance) / peak)

            max_floor = (peak if trailing else account) - max_loss
            if balance <= max_floor + eps:
                return result("fail_max", day)
            if balance <= daily_floor + eps:
                return result("fail_daily", day)
            if balance >= target - eps:
                return result("pass", day)

    return result("timeout", settings.horizon_days)


def run_many(strategy: Strategy, rules: Rules, settings: SimSettings) -> Summary:
    """n_runs независимых прогонов; одинаковый seed даёт одинаковый результат."""
    rng = random.Random(settings.seed)
    return Summary.from_results([
        run_one(strategy, rules, settings, rng, keep_equity=i < SAMPLE_PATHS)
        for i in range(settings.n_runs)
    ])
