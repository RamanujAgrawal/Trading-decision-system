"""Leave-One-Out Factor Ablation Study to prove whether each of the 5 factors helped."""

from __future__ import annotations

from copy import deepcopy
from typing import Dict
import pandas as pd

from src.backtester import precompute_scored_universe, run_backtest
from src.config import SystemConfig
from src.factors import ALL_EVALUATED_FACTORS, FACTOR_NAMES


def run_factor_ablation(
    equities: Dict[str, pd.DataFrame],
    macro: Dict[str, pd.DataFrame],
    wiki: pd.DataFrame,
    cfg: SystemConfig,
    start_date: str | None = None,
    end_date: str | None = None,
    factor_list: list[str] | None = None,
) -> pd.DataFrame:
    """Compare Baseline model against Leave-One-Out variants."""
    target_factors = factor_list or FACTOR_NAMES
    rows = []

    # 1. Baseline
    base_scored = precompute_scored_universe(equities, macro, wiki, cfg)
    base_res = run_backtest(base_scored, cfg, start_date=start_date, end_date=end_date, period_name=f"All {len(target_factors)} Factors")
    base_m = base_res.metrics
    rows.append({
        "Variant": f"All {len(target_factors)} Factors (Baseline)",
        "Dropped_Factor": "None",
        "Total_Return_Pct": round(base_m.get("total_return_pct", 0.0), 2),
        "CAGR_Pct": round(base_m.get("cagr_pct", 0.0), 2),
        "Sharpe_Ratio": round(base_m.get("sharpe_ratio", 0.0), 2),
        "Max_Drawdown_Pct": round(base_m.get("max_drawdown_pct", 0.0), 2),
        "Profit_Factor": round(base_m.get("profit_factor", 0.0), 2),
        "Win_Rate_Pct": round(base_m.get("win_rate_pct", 0.0), 2),
        "Total_Trades": int(base_m.get("total_trades", 0)),
        "Helped_Return": "-",
    })

    # 2. Leave-One-Out: zero out each factor weight one at a time
    for factor in target_factors:
        abl_cfg = deepcopy(cfg)
        abl_cfg.factors.weights[factor] = 0.0
        scored = precompute_scored_universe(equities, macro, wiki, abl_cfg)
        res = run_backtest(scored, abl_cfg, start_date=start_date, end_date=end_date, period_name=f"No {factor}")
        m = res.metrics
        ret_diff = base_m.get("total_return_pct", 0.0) - m.get("total_return_pct", 0.0)
        sharpe_diff = base_m.get("sharpe_ratio", 0.0) - m.get("sharpe_ratio", 0.0)
        helped = "Yes" if (ret_diff > 0 or sharpe_diff > 0) else "No (Mixed)"
        rows.append({
            "Variant": f"Without {factor}",
            "Dropped_Factor": factor,
            "Total_Return_Pct": round(m.get("total_return_pct", 0.0), 2),
            "CAGR_Pct": round(m.get("cagr_pct", 0.0), 2),
            "Sharpe_Ratio": round(m.get("sharpe_ratio", 0.0), 2),
            "Max_Drawdown_Pct": round(m.get("max_drawdown_pct", 0.0), 2),
            "Profit_Factor": round(m.get("profit_factor", 0.0), 2),
            "Win_Rate_Pct": round(m.get("win_rate_pct", 0.0), 2),
            "Total_Trades": int(m.get("total_trades", 0)),
            "Helped_Return": f"{helped} (dRet {ret_diff:+.2f}%, dSharpe {sharpe_diff:+.2f})",
        })

    return pd.DataFrame(rows)
