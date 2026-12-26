

from dataclasses import asdict
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from simulation_engine.models import Rules, SimSettings, Strategy
from simulation_engine.simulate import run_many

BASE_DIR = Path(__file__).resolve().parent
MAX_RUNS = 100_000          # защита от случайного запуска на миллионы прогонов

app = FastAPI(title="Monte Carlo equity simulator")

# страница может быть открыта через Live Server (другой порт) — разрешаем только локальные адреса
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["POST"],
    allow_headers=["Content-Type"],
)


class SimulationRequest(BaseModel):
    """Поля формы как в интерфейсе: проценты — в процентах (10 = 10%), перевод в доли — ниже."""

    # Strategy data
    win_rate_pct: float
    avg_win_r: float
    avg_loss_r: float
    trades_per_day: float
    n_trades_sample: Optional[int] = None
    avg_trade_duration_min: Optional[float] = None
    # Trading rules
    account_size: float
    profit_target_pct: float
    max_daily_loss_pct: float
    daily_loss_base: str = "start_of_day"     
    max_loss_pct: float
    max_loss_type: str = "static"            

    risk_per_trade_pct: float
    sizing: str = "fixed"                   
    model: str = "parametric"
    horizon_days: int = 60
    seed: int = 42
    n_runs: int = 10_000


@app.post("/api/simulate")
def simulate(req: SimulationRequest):
   
    if req.n_runs > MAX_RUNS:
        raise HTTPException(status_code=400, detail=f"n_runs должен быть не больше {MAX_RUNS}")
    try:
        
        strategy = Strategy(
            win_rate=req.win_rate_pct / 100,
            avg_win_r=req.avg_win_r,
            avg_loss_r=req.avg_loss_r,
            trades_per_day=req.trades_per_day,
            n_trades_sample=req.n_trades_sample,
            avg_trade_duration_min=req.avg_trade_duration_min,
        )
        rules = Rules(
            account_size=req.account_size,
            profit_target=req.profit_target_pct / 100,
            max_daily_loss=req.max_daily_loss_pct / 100,
            daily_loss_base=req.daily_loss_base,
            max_loss=req.max_loss_pct / 100,
            max_loss_type=req.max_loss_type,
        )
        settings = SimSettings(
            risk_per_trade=req.risk_per_trade_pct / 100,
            sizing=req.sizing,
            model=req.model,
            horizon_days=req.horizon_days,
            seed=req.seed,
            n_runs=req.n_runs,
        )
        summary = run_many(strategy, rules, settings)
    except ValueError as e:                    
        raise HTTPException(status_code=400, detail=str(e))
    except NotImplementedError as e:           
        raise HTTPException(status_code=501, detail=str(e))

    result = asdict(summary)
    result["final_balance_q"] = {f"p{round(q * 100)}": v for q, v in summary.final_balance_q.items()}
    result["expectancy_r"] = strategy.expectancy_r
    result["breakeven_win_rate"] = strategy.breakeven_win_rate
    return result


app.mount("/", StaticFiles(directory=BASE_DIR / "app_interface", html=True), name="interface")