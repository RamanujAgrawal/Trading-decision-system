"""Pytest suite verifying no-lookahead bias, factor bounds, risk limits, and cost accounting."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.analytics import compute_benchmarks, compute_factor_correlation, compute_regime_performance
from src.backtester import precompute_scored_universe, run_backtest
from src.config import StrategyConfig, SystemConfig, TargetsAndLimitsConfig
from src.decision_engine import (
    ACTION_BUY,
    ACTION_SELL,
    ACTION_STAY_OUT,
    classify_signal_strength,
    evaluate_row,
)
from src.factors import FACTOR_NAMES, compute_attention_series, compute_macro_series, compute_stock_factors
from src.risk_manager import (
    PortfolioRiskState,
    calculate_position_size,
    check_stop_hit,
    compute_stop_price,
    passes_liquidity_and_sector_limits,
    update_drawdown_circuit_breaker,
)


def _make_synthetic_ohlcv(n_days: int = 120, drift: float = 0.001, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2024-01-01", periods=n_days)
    returns = drift + rng.normal(0, 0.012, size=n_days)
    close = 1000.0 * np.cumprod(1.0 + returns)
    open_px = close * (1.0 + rng.normal(0, 0.003, size=n_days))
    high = np.maximum(open_px, close) * 1.01
    low = np.minimum(open_px, close) * 0.99
    vol = rng.integers(100_000, 500_000, size=n_days).astype(float)
    return pd.DataFrame(
        {"Open": open_px, "High": high, "Low": low, "Close": close, "Volume": vol},
        index=dates,
    )


def test_factors_bounded_and_non_nan():
    df = _make_synthetic_ohlcv(120, drift=0.002)
    macro = {
        "^NSEI": _make_synthetic_ohlcv(120, drift=0.0005, seed=1),
        "GOLDBEES.NS": _make_synthetic_ohlcv(120, drift=0.0002, seed=2),
        "NIFTYBEES.NS": _make_synthetic_ohlcv(120, drift=0.0005, seed=3),
        "^INDIAVIX": _make_synthetic_ohlcv(120, drift=0.0, seed=4),
    }
    wiki = pd.DataFrame({"Stock_market_crash": np.full(120, 100.0)}, index=df.index)
    m_series = compute_macro_series(macro, df.index)
    a_series = compute_attention_series(wiki, df.index)
    fdf = compute_stock_factors("RELIANCE.NS", df, macro, m_series, a_series)

    for col in FACTOR_NAMES:
        assert fdf[col].notna().all()
        assert (fdf[col] >= -1.0).all() and (fdf[col] <= 1.0).all()


def test_decision_engine_buy_sell_stay_out():
    cfg = SystemConfig()
    bull_row = pd.Series({k: 0.8 for k in FACTOR_NAMES})
    bear_row = pd.Series({k: -0.8 for k in FACTOR_NAMES})
    flat_row = pd.Series({k: 0.0 for k in FACTOR_NAMES})

    assert evaluate_row(bull_row, cfg.factors, cfg.decision, allow_short=True).action == ACTION_BUY
    assert evaluate_row(bear_row, cfg.factors, cfg.decision, allow_short=True).action == ACTION_SELL
    assert evaluate_row(bear_row, cfg.factors, cfg.decision, allow_short=False).action == ACTION_STAY_OUT
    assert evaluate_row(flat_row, cfg.factors, cfg.decision, allow_short=True).action == ACTION_STAY_OUT


def test_position_sizing_and_stop_loss():
    scfg = StrategyConfig(initial_capital=1_000_000, risk_per_trade_pct=0.01, max_position_pct=0.10, atr_stop_multiplier=2.0, max_trade_loss_pct=0.03)
    shares, stop_dist = calculate_position_size(
        equity=1_000_000, available_cash=500_000, entry_price=1000.0, atr_14=10.0, strategy_cfg=scfg
    )
    assert shares > 0
    assert shares * 1000.0 <= 100_000.0  # Max 10% position cap respected
    assert stop_dist == 20.0

    long_stop = compute_stop_price("BUY", 1000.0, 20.0)
    short_stop = compute_stop_price("SELL", 1000.0, 20.0)
    assert check_stop_hit("BUY", 1010.0, 979.0, long_stop) is True
    assert check_stop_hit("SELL", 1021.0, 990.0, short_stop) is True


def test_drawdown_circuit_breaker():
    limits = TargetsAndLimitsConfig(max_portfolio_drawdown_pct=0.10, cooldown_days_after_halt=2)
    state = PortfolioRiskState(peak_equity=100_000.0)
    assert update_drawdown_circuit_breaker(state, 95_000.0, limits) is False
    assert update_drawdown_circuit_breaker(state, 89_000.0, limits) is True  # 11% DD -> halt
    assert state.halt_count == 1
    assert update_drawdown_circuit_breaker(state, 89_000.0, limits) is True  # Cooldown day 1
    assert update_drawdown_circuit_breaker(state, 89_000.0, limits) is False  # Resumes


def test_backtest_no_lookahead_and_costs():
    cfg = SystemConfig()
    equities = {
        "STOCKA.NS": _make_synthetic_ohlcv(100, drift=0.003, seed=10),
        "STOCKB.NS": _make_synthetic_ohlcv(100, drift=-0.003, seed=11),
    }
    macro = {"^NSEI": _make_synthetic_ohlcv(100, drift=0.0005, seed=12)}
    wiki = pd.DataFrame({"Stock_market_crash": np.full(100, 100.0)}, index=equities["STOCKA.NS"].index)

    scored = precompute_scored_universe(equities, macro, wiki, cfg)
    res = run_backtest(scored, cfg, period_name="Test")
    assert not res.equity_curve.empty
    for t in res.trades:
        assert t.costs > 0
        assert t.entry_date < t.exit_date or t.exit_reason.startswith("STOP_LOSS")


def test_signal_confidence_and_conflict_filter():
    assert classify_signal_strength(0.10) == "Weak"
    assert classify_signal_strength(0.35) == "Moderate"
    assert classify_signal_strength(-0.60) == "Strong"
    assert classify_signal_strength(0.85) == "Very Strong"

    cfg = SystemConfig()
    # 2 bullish + 2 bearish factors with borderline score -> conflict filter forces STAY OUT
    conflict_row = pd.Series({
        "trend_momentum": 0.5,
        "mean_reversion": -0.5,
        "volatility_regime": 0.5,
        "volume_confirmation": -0.5,
        "relative_flow": 0.2,
    })
    dec = evaluate_row(conflict_row, cfg.factors, cfg.decision, allow_short=True)
    assert dec.action == ACTION_STAY_OUT


def test_sector_liquidity_and_streak_limits():
    limits = TargetsAndLimitsConfig(max_sector_positions=2, min_daily_turnover_inr=50_000_000.0)
    # 2 Banking stocks already open -> 3rd Banking stock blocked
    open_pos = {"HDFCBANK.NS": True, "ICICIBANK.NS": True}
    assert passes_liquidity_and_sector_limits("SBIN.NS", 800.0, 1_000_000.0, open_pos, limits) is False
    # Non-banking liquid stock passes
    assert passes_liquidity_and_sector_limits("TCS.NS", 4000.0, 500_000.0, open_pos, limits) is True
    # Illiquid stock blocked
    assert passes_liquidity_and_sector_limits("TCS.NS", 100.0, 1000.0, {}, limits) is False

    scfg = StrategyConfig(initial_capital=1_000_000, risk_per_trade_pct=0.01, max_position_pct=0.50, atr_stop_multiplier=2.0, max_trade_loss_pct=0.05)
    normal_shares, _ = calculate_position_size(1_000_000, 1_000_000, 1000.0, 10.0, scfg, consecutive_losses=0, max_consecutive_losses=4)
    streak_shares, _ = calculate_position_size(1_000_000, 1_000_000, 1000.0, 10.0, scfg, consecutive_losses=4, max_consecutive_losses=4)
    assert streak_shares < normal_shares


def test_benchmarks_and_correlation_analytics():
    cfg = SystemConfig()
    equities = {
        "RELIANCE.NS": _make_synthetic_ohlcv(100, drift=0.002, seed=21),
        "TCS.NS": _make_synthetic_ohlcv(100, drift=0.001, seed=22),
    }
    macro = {"^NSEI": _make_synthetic_ohlcv(100, drift=0.001, seed=23)}
    wiki = pd.DataFrame(index=equities["RELIANCE.NS"].index)
    scored = precompute_scored_universe(equities, macro, wiki, cfg)
    res = run_backtest(scored, cfg, period_name="Test")

    corr = compute_factor_correlation(scored)
    assert corr.shape == (5, 5)

    bench_tbl, curves = compute_benchmarks(res, equities, macro, cfg, "2024-01-01", "2024-06-01")
    assert not bench_tbl.empty
    assert "NIFTY 50 (Buy & Hold)" in curves.columns

    reg_df = compute_regime_performance(res, macro)
    assert not reg_df.empty


def test_strict_no_lookahead_in_factors():
    """Mutating future bars must not alter historical factor values."""
    df_orig = _make_synthetic_ohlcv(120, drift=0.002, seed=99)
    df_mut = df_orig.copy()
    df_mut.iloc[-5:, df_mut.columns.get_loc("Close")] *= 2.5
    df_mut.iloc[-5:, df_mut.columns.get_loc("High")] *= 2.5
    df_mut.iloc[-5:, df_mut.columns.get_loc("Volume")] *= 10.0

    macro = {"^NSEI": _make_synthetic_ohlcv(120, drift=0.001, seed=100)}
    m_s = compute_macro_series(macro, df_orig.index)
    a_s = compute_attention_series(pd.DataFrame(index=df_orig.index), df_orig.index)

    f_orig = compute_stock_factors("RELIANCE.NS", df_orig, macro, m_s, a_s)
    f_mut = compute_stock_factors("RELIANCE.NS", df_mut, macro, m_s, a_s)

    pd.testing.assert_frame_equal(f_orig.iloc[:-5][FACTOR_NAMES], f_mut.iloc[:-5][FACTOR_NAMES])


def test_fastapi_endpoints():
    from fastapi.testclient import TestClient
    from api import app as fastapi_app

    client = TestClient(fastapi_app)
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_overview = client.get("/api/market/overview")
    assert r_overview.status_code == 200
    assert r_overview.json()["universe_count"] >= 50

    r_search = client.get("/api/stocks/search?q=tata")
    assert r_search.status_code == 200
    assert len(r_search.json()) >= 1

    r_risk = client.get("/api/risk/overview")
    assert r_risk.status_code == 200
    assert "limits" in r_risk.json()

    r_alerts = client.get("/api/alerts")
    assert r_alerts.status_code == 200
    assert "alerts" in r_alerts.json()

    r_paper = client.get("/api/paper/state")
    assert r_paper.status_code == 200
    assert "cash" in r_paper.json()


def test_config_validation_and_version():
    from src.config import SystemConfig, validate_config
    cfg = SystemConfig()
    assert cfg.strategy_version == "2.0.0"
    validate_config(cfg)

    bad_cfg = SystemConfig()
    bad_cfg.decision.buy_threshold = -0.1
    with pytest.raises(ValueError):
        validate_config(bad_cfg)


def test_missing_data_and_freshness_checks():
    from src.data_loader import check_data_freshness, validate_market_data
    df = _make_synthetic_ohlcv(100, drift=0.002, seed=55)
    assert validate_market_data(df)["valid"] is True

    df_bad = df.copy()
    df_bad.iloc[-1, df_bad.columns.get_loc("Close")] = np.nan
    assert validate_market_data(df_bad)["valid"] is False

    fresh = check_data_freshness(df, max_age_days=2000)
    assert fresh["fresh"] is True

    # Zero volume triggers data_quality_ok = False -> decision engine stays out
    df_zero_vol = df.copy()
    df_zero_vol.iloc[-1, df_zero_vol.columns.get_loc("Volume")] = 0.0
    macro = {"^NSEI": _make_synthetic_ohlcv(100, drift=0.001, seed=56)}
    m_s = compute_macro_series(macro, df_zero_vol.index)
    a_s = compute_attention_series(pd.DataFrame(index=df_zero_vol.index), df_zero_vol.index)
    fdf = compute_stock_factors("RELIANCE.NS", df_zero_vol, macro, m_s, a_s)
    assert bool(fdf["data_quality_ok"].iloc[-1]) is False


def test_individual_factor_directions():
    up_df = _make_synthetic_ohlcv(100, drift=0.008, seed=71)
    dn_df = _make_synthetic_ohlcv(100, drift=-0.008, seed=72)
    macro = {"^NSEI": _make_synthetic_ohlcv(100, drift=0.0, seed=73)}
    m_s = compute_macro_series(macro, up_df.index)
    a_s = compute_attention_series(pd.DataFrame(index=up_df.index), up_df.index)

    f_up = compute_stock_factors("TCS.NS", up_df, macro, m_s, a_s)
    f_dn = compute_stock_factors("TCS.NS", dn_df, macro, m_s, a_s)
    assert f_up["trend_momentum"].iloc[-1] > 0
    assert f_dn["trend_momentum"].iloc[-1] < 0
