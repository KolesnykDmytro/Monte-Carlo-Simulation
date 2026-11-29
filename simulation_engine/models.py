#data models for the simulation engine
from dataclasses import dataclass
from typing import Dict, List, Optional
import statistics
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Strategy:

    win_rate: float             
    avg_win_r: float         
    avg_loss_r: float            
    trades_per_day: float                      
    n_trades_sample: Optional[int] = None        
    avg_trade_duration_min: Optional[float] = None  

    def __post_init__(self):
        if not 0.0 <= self.win_rate <= 1.0:
            raise ValueError(f"win_rate должен быть в [0, 1], получено {self.win_rate}")
        if self.avg_win_r <= 0:
            raise ValueError(f"avg_win_r должен быть > 0, получено {self.avg_win_r}")
        if self.avg_loss_r <= 0:
            raise ValueError(f"avg_loss_r должен быть > 0, получено {self.avg_loss_r}")
        if not isinstance(self.trades_per_day, float) or self.trades_per_day < 1:
            raise ValueError(f"trades_per_day должен быть числом >= 1, получено {self.trades_per_day}")
        if self.n_trades_sample is not None and self.n_trades_sample < 1:
            raise ValueError(f"n_trades_sample должен быть >= 1, получено {self.n_trades_sample}")

    @property
    def expectancy_r(self) -> float:
        return self.win_rate * self.avg_win_r - (1 - self.win_rate) * self.avg_loss_r

    @property
    def breakeven_win_rate(self) -> float:
        return self.avg_loss_r / (self.avg_win_r + self.avg_loss_r)

@dataclass(frozen=True)
class Rules:

    account_size: float
    profit_target: float
    max_daily_loss: float
    daily_loss_base: str        
    max_loss: float
    max_loss_type: str         

    def __post_init__(self):
        if self.account_size <= 0:
            raise ValueError(f"account_size должен быть > 0, получено {self.account_size}")
        if not 0 < self.profit_target < 1:
            raise ValueError(f"profit_target должен быть в (0, 1), получено {self.profit_target}")
        if not 0 < self.max_daily_loss < 1:
            raise ValueError(f"max_daily_loss должен быть в (0, 1), получено {self.max_daily_loss}")
        if not 0 < self.max_loss < 1:
            raise ValueError(f"max_loss должен быть в (0, 1), получено {self.max_loss}")
        if self.daily_loss_base not in ["start_of_day", "initial"]:
            raise ValueError(f"daily_loss_base должен быть 'start_of_day' или 'initial', получено {self.daily_loss_base}")
        if self.max_loss_type not in ["static", "trailing"]:   
            raise ValueError(f"max_loss_type должен быть 'static' или 'trailing', получено {self.max_loss_type}")


@dataclass(frozen=True)
class SimSettings:

    risk_per_trade: float
    sizing: str                
    model: str                  
    horizon_days: int
    seed: int
    n_runs: int

    def __post_init__(self):
        if not 0 < self.risk_per_trade < 1:
            raise ValueError(f"risk_per_trade должен быть в (0, 1), получено {self.risk_per_trade}")
        if self.sizing not in ["fixed", "progressive"]:
            raise ValueError(f"sizing должен быть 'fixed' или 'progressive', получено {self.sizing}")
        if self.model not in ["parametric", "bootstrap"]:
            raise ValueError(f"model должен быть 'parametric' или 'bootstrap', получено {self.model}")
        if not isinstance(self.horizon_days, int) or self.horizon_days <= 0:     
            raise ValueError(f"horizon_days должен быть целым > 0, получено {self.horizon_days}")
        if not isinstance(self.n_runs, int) or self.n_runs <= 0:  
            raise ValueError(f"n_runs должен быть целым > 0, получено {self.n_runs}")
        if not isinstance(self.seed, int):                                 
            raise ValueError(f"seed должен быть целым, получено {self.seed}")

OUTCOMES = ("pass", "fail_daily", "fail_max", "timeout")
QUANTILES = (0.05, 0.25, 0.50, 0.75, 0.95)

@dataclass(frozen=True)
class RunResult:

    outcome: str                  
    day: int                      
    n_trades: int               
    final_balance: float        
    max_drawdown: float          
    equity: List[float] = field(default_factory=list)  

    def __post_init__(self):
        if self.outcome not in OUTCOMES:
            raise ValueError(f"outcome должен быть одним из {OUTCOMES}, получено {self.outcome!r}")
        if self.day < 1:
            raise ValueError(f"day должен быть >= 1, получено {self.day}")
        if self.n_trades < 0:
            raise ValueError(f"n_trades должен быть >= 0, получено {self.n_trades}")
        if not 0 <= self.max_drawdown <= 1:
            raise ValueError(f"max_drawdown должен быть в [0, 1], получено {self.max_drawdown}")


def _quantiles(values: List[float]) -> Dict[float, float]:
    if len(values) == 1:                     
        return {q: values[0] for q in QUANTILES}
    cuts = statistics.quantiles(values, n=20, method="inclusive") 
    return {q: cuts[round(q * 20) - 1] for q in QUANTILES}


@dataclass(frozen=True)
class Summary:
    n_runs: int
    p_pass: float
    p_pass_se: float                        
    p_fail_daily: float
    p_fail_max: float
    p_timeout: float
    median_days_to_pass: Optional[float]     
    final_balance_q: Dict[float, float]       
    median_max_drawdown: float
    sample_paths: List[List[float]] = field(default_factory=list)
    sample_outcomes: List[str] = field(default_factory=list) 

    def __post_init__(self):
        if self.n_runs < 1:
            raise ValueError(f"n_runs должен быть >= 1, получено {self.n_runs}")
        total = self.p_pass + self.p_fail_daily + self.p_fail_max + self.p_timeout
        if abs(total - 1) > 1e-9:
            raise ValueError(f"доли исходов должны давать в сумме 1, получено {total}")

    @classmethod
    def from_results(cls, results: List[RunResult]) -> "Summary":
        if not results:
            raise ValueError("список результатов пуст")
        n = len(results)
        counts = {o: 0 for o in OUTCOMES}
        for r in results:
            counts[r.outcome] += 1
        p_pass = counts["pass"] / n
        days_pass = [r.day for r in results if r.outcome == "pass"]
        return cls(
            n_runs=n,
            p_pass=p_pass,
            p_pass_se=(p_pass * (1 - p_pass) / n) ** 0.5,
            p_fail_daily=counts["fail_daily"] / n,
            p_fail_max=counts["fail_max"] / n,
            p_timeout=counts["timeout"] / n,
            median_days_to_pass=statistics.median(days_pass) if days_pass else None,
            final_balance_q=_quantiles([r.final_balance for r in results]),
            median_max_drawdown=statistics.median(r.max_drawdown for r in results),
            sample_paths=[r.equity for r in results if r.equity],
            sample_outcomes=[r.outcome for r in results if r.equity],
        )