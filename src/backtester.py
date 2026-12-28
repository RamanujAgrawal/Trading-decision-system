"""Event-driven multi-stock long/short backtester with trading costs and IS/OOS splitting."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional
import numpy as np
import pandas as pd

from src.config import SystemConfig
from src.decision_engine import (
    ACTION_BUY,
    ACTION_SELL,
    ACTION_STAY_OUT,
    evaluate_row,
    score_dataframe,
)
from src.factors import (
    FACTOR_NAMES,
    compute_attention_series,
    compute_macro_series,
    compute_stock_factors,
)
from src.risk_manager import (
    PortfolioRiskState,
    calculate_position_size,
    check_stop_hit,
    compute_stop_price,
    passes_liquidity_and_sector_limits,
    update_drawdown_circuit_breaker,
)


@dataclass
class Position:
    ticker: str
    side: str  # "BUY" (Long) or "SELL" (Short)
    shares: int
    entry_date: pd.Timestamp
    entry_price: float
    stop_price: float
    entry_reason: str
    composite_score: float
    factor_scores: Dict[str, float]


@dataclass
class ClosedTrade:
    ticker: str
    side: str
    shares: int
    entry_date: pd.Timestamp
    exit_date: pd.Timestamp
    entry_price: float
    exit_price: float
    gross_pnl: float
    costs: float
    net_pnl: float
    return_pct: float
    exit_reason: str
    entry_reason: str
    composite_score: float


@dataclass
class BacktestResult:
    period_name: str
    equity_curve: pd.DataFrame
    trades: List[ClosedTrade]
    metrics: Dict[str, float]
    monthly_returns: pd.DataFrame
    halt_count: int = 0


def precompute_scored_universe(
    equities: Dict[str, pd.DataFrame],
    macro: Dict[str, pd.DataFrame],
    wiki: pd.DataFrame,
    cfg: SystemConfig,
) -> Dict[str, pd.DataFrame]:
    """Compute all 5 factors and composite action scores for every stock in the universe."""
    if not equities:
        return {}

    # Build unified trading calendar from all stocks
    all_dates = pd.DatetimeIndex(sorted({d for df in equities.values() for d in df.index}))
    macro_series = compute_macro_series(macro, all_dates)
    attention_series = compute_attention_series(wiki, all_dates)

    scored: Dict[str, pd.DataFrame] = {}
    for ticker, df in equities.items():
        fdf = compute_stock_factors(ticker, df, macro, macro_series, attention_series)
        sdf = score_dataframe(
            fdf,
            cfg.factors,
            cfg.decision,
            allow_short=cfg.strategy.allow_short,
        )
        scored[ticker] = sdf
    return scored


def _compute_metrics(
    equity_df: pd.DataFrame,
    trades: List[ClosedTrade],
    initial_capital: float,
    monthly_target: float,
) -> tuple[Dict[str, float], pd.DataFrame]:
    """Compute summary performance metrics and monthly return table vs. target."""
    if equity_df.empty:
        return {}, pd.DataFrame()

    eq = equity_df["equity"]
    daily_ret = eq.pct_change().fillna(0.0)
    total_return = (eq.iloc[-1] / initial_capital) - 1.0

    n_days = max(1, len(eq))
    cagr = (eq.iloc[-1] / initial_capital) ** (252.0 / n_days) - 1.0 if eq.iloc[-1] > 0 else -1.0
    vol_ann = float(daily_ret.std() * np.sqrt(252.0))
    sharpe = float((daily_ret.mean() * 252.0) / vol_ann) if vol_ann > 1e-9 else 0.0

    downside = daily_ret[daily_ret < 0]
    downside_vol = float(downside.std() * np.sqrt(252.0)) if len(downside) > 1 else 0.0
    sortino = float((daily_ret.mean() * 252.0) / downside_vol) if downside_vol > 1e-9 else 0.0

    roll_max = eq.cummax()
    dd = (roll_max - eq) / roll_max.replace(0, np.nan)
    max_dd = float(dd.max()) if not dd.empty else 0.0
    calmar = float(cagr / max_dd) if max_dd > 1e-9 else 0.0

    n_trades = len(trades)
    wins = [t for t in trades if t.net_pnl > 0]
    losses = [t for t in trades if t.net_pnl <= 0]
    win_rate = len(wins) / n_trades if n_trades > 0 else 0.0
    gross_win = sum(t.net_pnl for t in wins)
    gross_loss = abs(sum(t.net_pnl for t in losses))
    profit_factor = (gross_win / gross_loss) if gross_loss > 1e-9 else (float("inf") if gross_win > 0 else 0.0)
    total_costs = sum(t.costs for t in trades)

    avg_win = (gross_win / len(wins)) if wins else 0.0
    avg_loss = (-gross_loss / len(losses)) if losses else 0.0
    expectancy = (sum(t.net_pnl for t in trades) / n_trades) if n_trades > 0 else 0.0
    avg_holding = (
        sum((t.exit_date - t.entry_date).days for t in trades) / n_trades
        if n_trades > 0
        else 0.0
    )

    max_consec_losses = 0
    cur_streak = 0
    for t in trades:
        if t.net_pnl <= 0:
            cur_streak += 1
            max_consec_losses = max(max_consec_losses, cur_streak)
        else:
            cur_streak = 0

    long_trades = [t for t in trades if t.side == ACTION_BUY]
    short_trades = [t for t in trades if t.side == ACTION_SELL]
    long_wins = sum(1 for t in long_trades if t.net_pnl > 0)
    short_wins = sum(1 for t in short_trades if t.net_pnl > 0)

    exposure_pct = (
        float((equity_df["open_positions"] > 0).mean() * 100.0)
        if "open_positions" in equity_df.columns
        else 0.0
    )
    total_traded_notional = sum(abs(t.entry_price * t.shares) + abs(t.exit_price * t.shares) for t in trades)
    avg_eq = float(eq.mean()) if not eq.empty and eq.mean() > 0 else initial_capital
    turnover_pct = float((total_traded_notional / avg_eq) * 100.0)

    # Monthly returns vs. target
    monthly_eq = eq.resample("ME").last()
    monthly_prev = monthly_eq.shift(1).fillna(initial_capital)
    monthly_ret = (monthly_eq / monthly_prev) - 1.0
    monthly_df = pd.DataFrame({
        "Month": monthly_ret.index.strftime("%Y-%m"),
        "End_Equity": monthly_eq.values,
        "Monthly_Return_Pct": (monthly_ret.values * 100.0),
        "Target_Pct": monthly_target * 100.0,
        "Met_Target": monthly_ret.values >= monthly_target,
    })

    months_hit = int(monthly_df["Met_Target"].sum()) if not monthly_df.empty else 0
    total_months = len(monthly_df)

    metrics = {
        "initial_capital": initial_capital,
        "final_equity": float(eq.iloc[-1]),
        "total_return_pct": float(total_return * 100.0),
        "cagr_pct": float(cagr * 100.0),
        "annual_volatility_pct": float(vol_ann * 100.0),
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "calmar_ratio": calmar,
        "max_drawdown_pct": float(max_dd * 100.0),
        "total_trades": float(n_trades),
        "win_rate_pct": float(win_rate * 100.0),
        "profit_factor": float(profit_factor),
        "avg_winning_trade": float(avg_win),
        "avg_losing_trade": float(avg_loss),
        "expectancy_per_trade": float(expectancy),
        "avg_holding_days": float(avg_holding),
        "max_consecutive_losses": float(max_consec_losses),
        "exposure_pct": exposure_pct,
        "turnover_pct": turnover_pct,
        "trading_sessions": float(n_days),
        "total_costs": float(total_costs),
        "long_trades": float(len(long_trades)),
        "long_win_rate_pct": float(long_wins / len(long_trades) * 100.0) if long_trades else 0.0,
        "long_net_pnl": float(sum(t.net_pnl for t in long_trades)),
        "short_trades": float(len(short_trades)),
        "short_win_rate_pct": float(short_wins / len(short_trades) * 100.0) if short_trades else 0.0,
        "short_net_pnl": float(sum(t.net_pnl for t in short_trades)),
        "months_hit_target": float(months_hit),
        "total_months": float(total_months),
    }
    return metrics, monthly_df


def run_backtest(
    scored_universe: Dict[str, pd.DataFrame],
    cfg: SystemConfig,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    period_name: str = "Full",
) -> BacktestResult:
    """Run bar-by-bar event-driven simulation using t-1 signals executed at t Open."""
    all_dates = sorted({d for df in scored_universe.values() for d in df.index})
    if start_date:
        all_dates = [d for d in all_dates if d >= pd.Timestamp(start_date)]
    if end_date:
        all_dates = [d for d in all_dates if d <= pd.Timestamp(end_date)]

    if len(all_dates) < 2:
        return BacktestResult(period_name, pd.DataFrame(), [], {}, pd.DataFrame())

    # Pre-index each ticker's prior-day row for fast O(1) lookup
    shifted_universe: Dict[str, pd.DataFrame] = {
        t: df.shift(1) for t, df in scored_universe.items()
    }

    cash = cfg.strategy.initial_capital
    positions: Dict[str, Position] = {}
    trades: List[ClosedTrade] = []
    risk_state = PortfolioRiskState(peak_equity=cash)

    cost_rate = cfg.costs.commission_pct + cfg.costs.slippage_pct
    daily_borrow = cfg.costs.short_borrow_annual_pct / 252.0
    equity_records = []
    prev_eod_equity = cash

    for dt in all_dates:
        # 1. Intraday Stop-Loss Check on open positions
        to_close_stop: List[tuple[str, float, str]] = []
        for ticker, pos in positions.items():
            df = scored_universe[ticker]
            if dt not in df.index:
                continue
            bar = df.loc[dt]
            bar_open = float(bar["Open"])
            bar_high = float(bar["High"])
            bar_low = float(bar["Low"])

            # Gap-through stop at open
            if pos.side == ACTION_BUY and bar_open <= pos.stop_price:
                to_close_stop.append((ticker, bar_open, "STOP_LOSS_GAP"))
            elif pos.side == ACTION_SELL and bar_open >= pos.stop_price:
                to_close_stop.append((ticker, bar_open, "STOP_LOSS_GAP"))
            elif check_stop_hit(pos.side, bar_high, bar_low, pos.stop_price):
                to_close_stop.append((ticker, pos.stop_price, "STOP_LOSS"))

        for ticker, raw_exit_px, exit_reason in to_close_stop:
            pos = positions.pop(ticker)
            slip = cfg.costs.slippage_pct
            exit_px = raw_exit_px * (1 - slip) if pos.side == ACTION_BUY else raw_exit_px * (1 + slip)
            gross_pnl = (
                (exit_px - pos.entry_price) * pos.shares
                if pos.side == ACTION_BUY
                else (pos.entry_price - exit_px) * pos.shares
            )
            exit_fee = abs(exit_px * pos.shares) * cfg.costs.commission_pct
            entry_fee = abs(pos.entry_price * pos.shares) * cfg.costs.commission_pct
            cash += gross_pnl - exit_fee
            notional = pos.entry_price * pos.shares
            net_pnl = gross_pnl - exit_fee - entry_fee
            trades.append(
                ClosedTrade(
                    ticker=ticker,
                    side=pos.side,
                    shares=pos.shares,
                    entry_date=pos.entry_date,
                    exit_date=dt,
                    entry_price=pos.entry_price,
                    exit_price=exit_px,
                    gross_pnl=gross_pnl,
                    costs=exit_fee + entry_fee,
                    net_pnl=net_pnl,
                    return_pct=(net_pnl / notional) * 100.0 if notional > 0 else 0.0,
                    exit_reason=exit_reason,
                    entry_reason=pos.entry_reason,
                    composite_score=pos.composite_score,
                )
            )

        # 2. Signal-based Exits at today's Open (using yesterday's t-1 signal)
        to_close_signal: List[tuple[str, float, str]] = []
        for ticker, pos in positions.items():
            df = scored_universe[ticker]
            sdf_prev = shifted_universe[ticker]
            if dt not in df.index or dt not in sdf_prev.index:
                continue
            prev_row = sdf_prev.loc[dt]
            sig = prev_row.get("action")
            if pd.isna(sig):
                continue
            bar_open = float(df.loc[dt, "Open"])
            if pos.side == ACTION_BUY and sig == ACTION_SELL:
                to_close_signal.append((ticker, bar_open, "SIGNAL_REVERSE"))
            elif pos.side == ACTION_SELL and sig == ACTION_BUY:
                to_close_signal.append((ticker, bar_open, "SIGNAL_REVERSE"))
            elif cfg.strategy.holding_exit_on_neutral and sig == ACTION_STAY_OUT:
                to_close_signal.append((ticker, bar_open, "SIGNAL_NEUTRAL"))

        for ticker, raw_exit_px, exit_reason in to_close_signal:
            pos = positions.pop(ticker)
            slip = cfg.costs.slippage_pct
            exit_px = raw_exit_px * (1 - slip) if pos.side == ACTION_BUY else raw_exit_px * (1 + slip)
            gross_pnl = (
                (exit_px - pos.entry_price) * pos.shares
                if pos.side == ACTION_BUY
                else (pos.entry_price - exit_px) * pos.shares
            )
            exit_fee = abs(exit_px * pos.shares) * cfg.costs.commission_pct
            entry_fee = abs(pos.entry_price * pos.shares) * cfg.costs.commission_pct
            cash += gross_pnl - exit_fee
            notional = pos.entry_price * pos.shares
            net_pnl = gross_pnl - exit_fee - entry_fee
            trades.append(
                ClosedTrade(
                    ticker=ticker,
                    side=pos.side,
                    shares=pos.shares,
                    entry_date=pos.entry_date,
                    exit_date=dt,
                    entry_price=pos.entry_price,
                    exit_price=exit_px,
                    gross_pnl=gross_pnl,
                    costs=exit_fee + entry_fee,
                    net_pnl=net_pnl,
                    return_pct=(net_pnl / notional) * 100.0 if notional > 0 else 0.0,
                    exit_reason=exit_reason,
                    entry_reason=pos.entry_reason,
                    composite_score=pos.composite_score,
                )
            )

        # 3. Compute current equity & buying power before new entries
        unrealized = 0.0
        used_notional = 0.0
        for ticker, pos in positions.items():
            df = scored_universe[ticker]
            px = float(df.loc[dt, "Open"]) if dt in df.index else pos.entry_price
            used_notional += abs(pos.entry_price * pos.shares)
            if pos.side == ACTION_BUY:
                unrealized += (px - pos.entry_price) * pos.shares
            else:
                unrealized += (pos.entry_price - px) * pos.shares

        current_equity_open = cash + unrealized
        available_bp = max(0.0, current_equity_open * cfg.strategy.max_portfolio_leverage - used_notional)

        # 4. New Entries (only if not halted and daily loss limit not hit)
        if not risk_state.halted and not risk_state.daily_loss_triggered and len(positions) < cfg.strategy.max_open_positions:
            candidates = []
            for ticker, df in scored_universe.items():
                if ticker in positions or dt not in df.index:
                    continue
                prev_row = shifted_universe[ticker].loc[dt]
                sig = prev_row.get("action")
                if sig in (ACTION_BUY, ACTION_SELL):
                    score = float(prev_row.get("composite_score", 0.0))
                    if not pd.isna(score):
                        candidates.append((abs(score), ticker, sig, prev_row))

            # Highest conviction signals first
            candidates.sort(key=lambda x: x[0], reverse=True)

            for _, ticker, sig, prev_row in candidates:
                if len(positions) >= cfg.strategy.max_open_positions or available_bp <= 0:
                    break
                bar_open = float(scored_universe[ticker].loc[dt, "Open"])
                if pd.isna(bar_open) or bar_open <= 0:
                    continue

                prev_close = float(prev_row.get("Close", bar_open))
                prev_vol = float(prev_row.get("Volume", np.nan))
                if not passes_liquidity_and_sector_limits(
                    ticker, prev_close, prev_vol, positions, cfg.targets_and_limits
                ):
                    continue

                slip = cfg.costs.slippage_pct
                entry_px = bar_open * (1 + slip) if sig == ACTION_BUY else bar_open * (1 - slip)
                atr_val = float(prev_row.get("atr_14", np.nan))
                shares, stop_dist = calculate_position_size(
                    equity=current_equity_open,
                    available_cash=available_bp,
                    entry_price=entry_px,
                    atr_14=atr_val,
                    strategy_cfg=cfg.strategy,
                    consecutive_losses=risk_state.consecutive_losses,
                    max_consecutive_losses=cfg.targets_and_limits.max_consecutive_losses,
                )
                if shares <= 0:
                    continue

                notional = entry_px * shares
                entry_fee = notional * cfg.costs.commission_pct
                cash -= entry_fee
                available_bp -= notional

                decision = evaluate_row(
                    prev_row, cfg.factors, cfg.decision, allow_short=cfg.strategy.allow_short
                )
                stop_px = compute_stop_price(sig, entry_px, stop_dist)
                positions[ticker] = Position(
                    ticker=ticker,
                    side=sig,
                    shares=shares,
                    entry_date=dt,
                    entry_price=entry_px,
                    stop_price=stop_px,
                    entry_reason=decision.reason,
                    composite_score=decision.composite_score,
                    factor_scores=decision.factor_scores,
                )

        # 5. End-of-day mark-to-market & short borrow cost
        eod_unrealized = 0.0
        short_notional = 0.0
        for ticker, pos in positions.items():
            df = scored_universe[ticker]
            px = float(df.loc[dt, "Close"]) if dt in df.index else pos.entry_price
            if pos.side == ACTION_BUY:
                eod_unrealized += (px - pos.entry_price) * pos.shares
            else:
                eod_unrealized += (pos.entry_price - px) * pos.shares
                short_notional += px * pos.shares

        cash -= short_notional * daily_borrow
        eod_equity = cash + eod_unrealized

        # 6. Portfolio Drawdown Circuit Breaker
        was_halted = risk_state.halted
        is_halted = update_drawdown_circuit_breaker(risk_state, eod_equity, cfg.targets_and_limits)
        if is_halted and not was_halted and positions:
            # Liquidate all open positions at EOD Close due to max drawdown halt
            for ticker, pos in list(positions.items()):
                df = scored_universe[ticker]
                raw_px = float(df.loc[dt, "Close"]) if dt in df.index else pos.entry_price
                slip = cfg.costs.slippage_pct
                exit_px = raw_px * (1 - slip) if pos.side == ACTION_BUY else raw_px * (1 + slip)
                gross_pnl = (
                    (exit_px - pos.entry_price) * pos.shares
                    if pos.side == ACTION_BUY
                    else (pos.entry_price - exit_px) * pos.shares
                )
                exit_fee = abs(exit_px * pos.shares) * cfg.costs.commission_pct
                entry_fee = abs(pos.entry_price * pos.shares) * cfg.costs.commission_pct
                cash += gross_pnl - exit_fee
                notional = pos.entry_price * pos.shares
                net_pnl = gross_pnl - exit_fee - entry_fee
                trades.append(
                    ClosedTrade(
                        ticker=ticker,
                        side=pos.side,
                        shares=pos.shares,
                        entry_date=pos.entry_date,
                        exit_date=dt,
                        entry_price=pos.entry_price,
                        exit_price=exit_px,
                        gross_pnl=gross_pnl,
                        costs=exit_fee + entry_fee,
                        net_pnl=net_pnl,
                        return_pct=(net_pnl / notional) * 100.0 if notional > 0 else 0.0,
                        exit_reason="DRAWDOWN_HALT",
                        entry_reason=pos.entry_reason,
                        composite_score=pos.composite_score,
                    )
                )
            positions.clear()
            eod_equity = cash

        # Daily loss limit check (if today's loss >= max_daily_loss_pct, pause new entries next day)
        day_ret = (eod_equity - prev_eod_equity) / prev_eod_equity if prev_eod_equity > 0 else 0.0
        risk_state.daily_loss_triggered = day_ret <= -cfg.targets_and_limits.max_daily_loss_pct
        prev_eod_equity = eod_equity

        # Update consecutive loss streak from trades closed today
        if trades:
            streak = 0
            for t in reversed(trades):
                if t.net_pnl <= 0:
                    streak += 1
                else:
                    break
            risk_state.consecutive_losses = streak

        equity_records.append({
            "date": dt,
            "equity": eod_equity,
            "open_positions": len(positions),
            "halted": is_halted,
        })

    equity_df = pd.DataFrame(equity_records).set_index("date")
    metrics, monthly_df = _compute_metrics(
        equity_df,
        trades,
        cfg.strategy.initial_capital,
        cfg.targets_and_limits.monthly_profit_target_pct,
    )
    return BacktestResult(
        period_name=period_name,
        equity_curve=equity_df,
        trades=trades,
        metrics=metrics,
        monthly_returns=monthly_df,
        halt_count=risk_state.halt_count,
    )
