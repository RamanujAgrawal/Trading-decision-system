"""Risk manager: ATR position sizing, stop-losses, sector/liquidity filters, and drawdown circuit breaker."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple
import math

from src.config import StrategyConfig, TargetsAndLimitsConfig
from src.universe import get_sector


@dataclass
class PortfolioRiskState:
    peak_equity: float
    halted: bool = False
    cooldown_remaining: int = 0
    halt_count: int = 0
    consecutive_losses: int = 0
    daily_loss_triggered: bool = False


def calculate_position_size(
    equity: float,
    available_cash: float,
    entry_price: float,
    atr_14: float,
    strategy_cfg: StrategyConfig,
    consecutive_losses: int = 0,
    max_consecutive_losses: int = 4,
) -> Tuple[int, float]:
    """Compute share quantity using Capital * Risk% / (Entry - Stop) + notional & streak caps."""
    if entry_price <= 0 or equity <= 0 or available_cash <= 0:
        return 0, 0.0

    effective_atr = atr_14 if (atr_14 is not None and not math.isnan(atr_14) and atr_14 > 0) else entry_price * 0.02

    atr_stop = strategy_cfg.atr_stop_multiplier * effective_atr
    hard_cap_stop = entry_price * strategy_cfg.max_trade_loss_pct
    stop_distance = min(atr_stop, hard_cap_stop)
    if stop_distance <= 0:
        return 0, 0.0

    # Consecutive loss protection: halve risk budget after a losing streak
    streak_scale = 0.5 if consecutive_losses >= max_consecutive_losses else 1.0
    risk_budget = equity * strategy_cfg.risk_per_trade_pct * streak_scale
    risk_shares = int(risk_budget // stop_distance)

    max_notional = min(equity * strategy_cfg.max_position_pct, available_cash)
    cap_shares = int(max_notional // entry_price)

    shares = max(0, min(risk_shares, cap_shares))
    return shares, stop_distance


def passes_liquidity_and_sector_limits(
    ticker: str,
    price: float,
    volume: float,
    open_tickers: Dict[str, object],
    limits_cfg: TargetsAndLimitsConfig,
) -> bool:
    """Enforce minimum daily turnover liquidity and max positions per sector."""
    if not math.isnan(volume) and volume > 0 and price > 0:
        turnover = price * volume
        if turnover < limits_cfg.min_daily_turnover_inr:
            return False

    sector = get_sector(ticker)
    sector_count = sum(1 for t in open_tickers if get_sector(t) == sector)
    if sector_count >= limits_cfg.max_sector_positions:
        return False

    return True


def compute_stop_price(side: str, entry_price: float, stop_distance: float) -> float:
    """Compute hard stop-loss price for LONG ('BUY') or SHORT ('SELL') position."""
    if side == "BUY":
        return entry_price - stop_distance
    return entry_price + stop_distance


def check_stop_hit(side: str, bar_high: float, bar_low: float, stop_price: float) -> bool:
    """Return True if intraday High/Low breached the stop-loss price."""
    if side == "BUY":
        return bar_low <= stop_price
    return bar_high >= stop_price


def update_drawdown_circuit_breaker(
    state: PortfolioRiskState,
    current_equity: float,
    limits_cfg: TargetsAndLimitsConfig,
) -> bool:
    """Update peak equity and check if portfolio max drawdown limit is breached."""
    if state.halted:
        if limits_cfg.cooldown_days_after_halt > 0:
            state.cooldown_remaining -= 1
            if state.cooldown_remaining <= 0:
                state.halted = False
                state.peak_equity = current_equity
                return False
        return True

    if current_equity > state.peak_equity:
        state.peak_equity = current_equity

    if state.peak_equity > 0:
        drawdown = (state.peak_equity - current_equity) / state.peak_equity
        if drawdown >= limits_cfg.max_portfolio_drawdown_pct:
            state.halted = True
            state.halt_count += 1
            state.cooldown_remaining = limits_cfg.cooldown_days_after_halt
            return True

    return False
