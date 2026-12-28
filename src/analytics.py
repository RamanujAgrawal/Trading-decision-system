"""Advanced analytics: Benchmarks, Market Regimes, Factor Correlation, and Cost Sensitivity."""

from __future__ import annotations

from copy import deepcopy
from typing import Dict
import numpy as np
import pandas as pd

from src.backtester import BacktestResult, precompute_scored_universe, run_backtest
from src.config import SystemConfig
from src.factors import ALL_EVALUATED_FACTORS, FACTOR_NAMES
from src.universe import BENCHMARK_NIFTY50


def compute_factor_correlation(
    scored_universe: Dict[str, pd.DataFrame],
    end_date: str | None = None,
    use_all_7: bool = False,
) -> pd.DataFrame:
    """Compute Pearson correlation matrix across factors on the In-Sample universe."""
    cols = ALL_EVALUATED_FACTORS if use_all_7 else FACTOR_NAMES
    frames = []
    for df in scored_universe.values():
        sub = df.loc[:end_date] if end_date else df
        available = [c for c in cols if c in sub.columns]
        if available:
            frames.append(sub[available])
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames).corr().round(3)


def _series_metrics(eq: pd.Series, name: str, initial_capital: float) -> Dict[str, float | str]:
    if eq.empty or len(eq) < 2:
        return {"Strategy": name, "Total_Return_Pct": 0.0, "CAGR_Pct": 0.0, "Sharpe_Ratio": 0.0, "Max_Drawdown_Pct": 0.0}
    daily_ret = eq.pct_change().fillna(0.0)
    tot = (eq.iloc[-1] / initial_capital - 1.0) * 100.0
    cagr = ((eq.iloc[-1] / initial_capital) ** (252.0 / max(1, len(eq))) - 1.0) * 100.0
    vol = float(daily_ret.std() * np.sqrt(252.0))
    sharpe = float((daily_ret.mean() * 252.0) / vol) if vol > 1e-9 else 0.0
    dd = ((eq.cummax() - eq) / eq.cummax().replace(0, np.nan)).max() * 100.0
    return {
        "Strategy": name,
        "Total_Return_Pct": round(float(tot), 2),
        "CAGR_Pct": round(float(cagr), 2),
        "Sharpe_Ratio": round(sharpe, 2),
        "Max_Drawdown_Pct": round(float(dd), 2),
    }


def compute_benchmarks(
    strategy_res: BacktestResult,
    equities: Dict[str, pd.DataFrame],
    macro: Dict[str, pd.DataFrame],
    cfg: SystemConfig,
    start_date: str,
    end_date: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compare 5-Factor Strategy vs. NIFTY 50, Equal-Weight Universe, and Simple EMA 12/36 Crossover.

    Returns:
        (comparison_table_df, equity_curves_df)
    """
    init_cap = cfg.strategy.initial_capital
    strat_eq = strategy_res.equity_curve["equity"] if not strategy_res.equity_curve.empty else pd.Series(dtype=float)
    if strat_eq.empty:
        return pd.DataFrame(), pd.DataFrame()

    idx = strat_eq.index
    curves = {"5-Factor Strategy": strat_eq}
    rows = [_series_metrics(strat_eq, "5-Factor Strategy", init_cap)]

    # 1. Buy-and-Hold NIFTY 50
    nifty = macro.get(BENCHMARK_NIFTY50)
    if nifty is not None and not nifty.empty:
        n_close = nifty["Close"].reindex(idx).ffill().bfill()
        n_eq = init_cap * (n_close / n_close.iloc[0])
        curves["NIFTY 50 (Buy & Hold)"] = n_eq
        rows.append(_series_metrics(n_eq, "NIFTY 50 (Buy & Hold)", init_cap))

    # 2. Equal-Weight Universe Buy & Hold
    ret_cols = []
    for df in equities.values():
        c = df["Close"].reindex(idx).ffill()
        r = c.pct_change().fillna(0.0)
        ret_cols.append(r)
    if ret_cols:
        ew_ret = pd.concat(ret_cols, axis=1).mean(axis=1).fillna(0.0)
        ew_eq = init_cap * (1.0 + ew_ret).cumprod()
        ew_eq.iloc[0] = init_cap
        curves["Equal-Weight Universe"] = ew_eq
        rows.append(_series_metrics(ew_eq, "Equal-Weight Universe", init_cap))

    # 3. Simple EMA 12/36 Crossover on NIFTY 50 (t-1 signal)
    if nifty is not None and not nifty.empty:
        n_full = nifty["Close"].ffill()
        ema12 = n_full.ewm(span=12, adjust=False).mean()
        ema36 = n_full.ewm(span=36, adjust=False).mean()
        sig = (ema12 > ema36).astype(float).shift(1).reindex(idx).fillna(0.0)
        n_ret = n_full.pct_change().reindex(idx).fillna(0.0)
        ema_eq = init_cap * (1.0 + sig * n_ret).cumprod()
        ema_eq.iloc[0] = init_cap
        curves["Simple EMA 12/36 (NIFTY 50)"] = ema_eq
        rows.append(_series_metrics(ema_eq, "Simple EMA 12/36 (NIFTY 50)", init_cap))

    return pd.DataFrame(rows), pd.DataFrame(curves)


def compute_regime_performance(
    strategy_res: BacktestResult,
    macro: Dict[str, pd.DataFrame],
) -> pd.DataFrame:
    """Break down strategy daily returns across Bull / Bear / Sideways and High / Low Volatility regimes."""
    if strategy_res.equity_curve.empty:
        return pd.DataFrame()
    nifty = macro.get(BENCHMARK_NIFTY50)
    if nifty is None or nifty.empty:
        return pd.DataFrame()

    eq = strategy_res.equity_curve["equity"]
    strat_ret = eq.pct_change().fillna(0.0)

    n_close = nifty["Close"].ffill()
    sma50 = n_close.rolling(50, min_periods=20).mean()
    ret20 = n_close.pct_change(20)
    vol20 = n_close.pct_change().rolling(20, min_periods=10).std() * np.sqrt(252.0)

    idx = strat_ret.index
    n_c = n_close.reindex(idx).ffill()
    s50 = sma50.reindex(idx).ffill()
    r20 = ret20.reindex(idx).fillna(0.0)
    v20 = vol20.reindex(idx).ffill().fillna(0.0)
    v_med = float(v20.median()) if not v20.empty else 0.15

    trend_regime = np.where(
        (n_c > s50) & (r20 > 0.01),
        "Bull Market",
        np.where((n_c < s50) & (r20 < -0.01), "Bear Market", "Sideways Market"),
    )
    vol_regime = np.where(v20 > v_med, "High Volatility", "Low Volatility")

    df = pd.DataFrame({
        "ret": strat_ret,
        "Trend_Regime": trend_regime,
        "Vol_Regime": vol_regime,
    })

    rows = []
    for col in ("Trend_Regime", "Vol_Regime"):
        for label, grp in df.groupby(col):
            r = grp["ret"]
            ann_ret = float(r.mean() * 252.0 * 100.0)
            vol = float(r.std() * np.sqrt(252.0))
            sharpe = float((r.mean() * 252.0) / vol) if vol > 1e-9 else 0.0
            win_days = float((r > 0).mean() * 100.0)
            rows.append({
                "Regime_Type": col.replace("_", " "),
                "Regime": label,
                "Trading_Days": len(grp),
                "Ann_Return_Pct": round(ann_ret, 2),
                "Sharpe_Ratio": round(sharpe, 2),
                "Positive_Days_Pct": round(win_days, 1),
            })

    return pd.DataFrame(rows)


def run_cost_sensitivity(
    scored_universe: Dict[str, pd.DataFrame],
    cfg: SystemConfig,
    start_date: str,
    end_date: str,
) -> pd.DataFrame:
    """Test sensitivity across 0x, 1x (base), 2x, and 3x transaction cost assumptions."""
    rows = []
    for mult in (0.0, 1.0, 2.0, 3.0):
        c_cfg = deepcopy(cfg)
        c_cfg.costs.commission_pct = cfg.costs.commission_pct * mult
        c_cfg.costs.slippage_pct = cfg.costs.slippage_pct * mult
        res = run_backtest(scored_universe, c_cfg, start_date=start_date, end_date=end_date, period_name=f"{mult}x")
        m = res.metrics
        rows.append({
            "Cost_Multiplier": f"{mult:.0f}x",
            "Per_Side_Bps": round((c_cfg.costs.commission_pct + c_cfg.costs.slippage_pct) * 10000, 1),
            "Total_Return_Pct": round(m.get("total_return_pct", 0.0), 2),
            "Sharpe_Ratio": round(m.get("sharpe_ratio", 0.0), 2),
            "Max_Drawdown_Pct": round(m.get("max_drawdown_pct", 0.0), 2),
            "Total_Costs_INR": round(m.get("total_costs", 0.0), 2),
        })
    return pd.DataFrame(rows)


def run_rolling_yearly_backtests(
    scored_universe: Dict[str, pd.DataFrame],
    cfg: SystemConfig,
    years: list[int] | None = None,
) -> pd.DataFrame:
    """Run rolling calendar-year walk-forward windows to test period consistency."""
    target_years = years or [2022, 2023, 2024, 2025]
    rows = []
    for yr in target_years:
        res = run_backtest(
            scored_universe,
            cfg,
            start_date=f"{yr}-01-01",
            end_date=f"{yr}-12-31",
            period_name=str(yr),
        )
        m = res.metrics
        if m:
            rows.append({
                "Year": str(yr),
                "Sessions": int(m.get("trading_sessions", 0)),
                "Return_Pct": round(m.get("total_return_pct", 0.0), 2),
                "Sharpe": round(m.get("sharpe_ratio", 0.0), 2),
                "Max_DD_Pct": round(m.get("max_drawdown_pct", 0.0), 2),
                "Trades": int(m.get("total_trades", 0)),
                "Win_Rate_Pct": round(m.get("win_rate_pct", 0.0), 1),
            })
    return pd.DataFrame(rows)


def run_monte_carlo_trades(
    strategy_res: BacktestResult,
    initial_capital: float,
    n_sims: int = 500,
    seed: int = 42,
) -> Dict[str, float]:
    """Bootstrap trade PnLs (with replacement) to estimate return & drawdown distribution."""
    if not strategy_res.trades:
        return {}
    pnls = np.array([t.net_pnl for t in strategy_res.trades], dtype=float)
    rng = np.random.default_rng(seed)
    final_rets = []
    max_dds = []

    for _ in range(n_sims):
        sample = rng.choice(pnls, size=len(pnls), replace=True)
        eq = initial_capital + np.cumsum(sample)
        eq_with_start = np.insert(eq, 0, initial_capital)
        peaks = np.maximum.accumulate(eq_with_start)
        dd = np.max((peaks - eq_with_start) / np.where(peaks > 0, peaks, 1.0)) * 100.0
        final_rets.append((eq_with_start[-1] / initial_capital - 1.0) * 100.0)
        max_dds.append(dd)

    return {
        "mc_p5_return_pct": round(float(np.percentile(final_rets, 5)), 2),
        "mc_median_return_pct": round(float(np.percentile(final_rets, 50)), 2),
        "mc_p95_return_pct": round(float(np.percentile(final_rets, 95)), 2),
        "mc_median_dd_pct": round(float(np.percentile(max_dds, 50)), 2),
        "mc_p95_dd_pct": round(float(np.percentile(max_dds, 95)), 2),
    }
