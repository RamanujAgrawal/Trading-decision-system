"""Typed configuration loader for the 5-Factor Trading Decision System."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict
import yaml


@dataclass
class DataConfig:
    start_date: str = "2022-01-01"
    end_date: str = "2026-12-20"
    in_sample_end: str = "2025-12-31"
    out_of_sample_start: str = "2026-01-01"
    min_history_days: int = 500
    cache_dir: str = "data"


@dataclass
class FactorsConfig:
    weights: Dict[str, float] = field(default_factory=lambda: {
        "trend_momentum": 0.25,
        "mean_reversion": 0.15,
        "volatility_regime": 0.20,
        "volume_confirmation": 0.15,
        "relative_flow": 0.25,
    })

    def normalized_weights(self) -> Dict[str, float]:
        """Return weights normalized to sum to 1.0 (while preserving zeroed-out weights for ablation)."""
        total = sum(abs(v) for v in self.weights.values())
        if total == 0:
            return {k: 0.0 for k in self.weights}
        return {k: v / total for k, v in self.weights.items()}


@dataclass
class DecisionConfig:
    buy_threshold: float = 0.25
    sell_threshold: float = -0.25


@dataclass
class StrategyConfig:
    initial_capital: float = 1_000_000.0
    max_open_positions: int = 10
    max_position_pct: float = 0.12
    max_portfolio_leverage: float = 1.0
    risk_per_trade_pct: float = 0.01
    allow_short: bool = True
    atr_stop_multiplier: float = 2.0
    max_trade_loss_pct: float = 0.03
    holding_exit_on_neutral: bool = False


@dataclass
class TargetsAndLimitsConfig:
    monthly_profit_target_pct: float = 0.025
    max_portfolio_drawdown_pct: float = 0.12
    cooldown_days_after_halt: int = 10
    max_daily_loss_pct: float = 0.03
    max_sector_positions: int = 3
    max_consecutive_losses: int = 4
    min_daily_turnover_inr: float = 50_000_000.0


@dataclass
class CostsConfig:
    commission_pct: float = 0.0005
    slippage_pct: float = 0.0005
    short_borrow_annual_pct: float = 0.02


@dataclass
class SystemConfig:
    strategy_version: str = "2.0.0"
    data: DataConfig = field(default_factory=DataConfig)
    factors: FactorsConfig = field(default_factory=FactorsConfig)
    decision: DecisionConfig = field(default_factory=DecisionConfig)
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    targets_and_limits: TargetsAndLimitsConfig = field(default_factory=TargetsAndLimitsConfig)
    costs: CostsConfig = field(default_factory=CostsConfig)


def validate_config(cfg: SystemConfig) -> None:
    """Validate strategy configuration invariants at startup."""
    if not cfg.factors.weights or sum(abs(v) for v in cfg.factors.weights.values()) <= 0:
        raise ValueError("At least one factor weight must be positive.")
    if cfg.decision.buy_threshold <= 0:
        raise ValueError("buy_threshold must be > 0.")
    if cfg.decision.sell_threshold >= 0:
        raise ValueError("sell_threshold must be < 0.")
    if not (0 < cfg.strategy.risk_per_trade_pct <= 0.10):
        raise ValueError("risk_per_trade_pct must be in (0, 0.10].")
    if not (0 < cfg.targets_and_limits.max_portfolio_drawdown_pct <= 0.50):
        raise ValueError("max_portfolio_drawdown_pct must be in (0, 0.50].")
    if cfg.strategy.max_portfolio_leverage <= 0:
        raise ValueError("max_portfolio_leverage must be > 0.")


def load_config(path: str | Path = "config.yaml") -> SystemConfig:
    """Load and validate SystemConfig from a YAML file."""
    cfg_path = Path(path)
    if not cfg_path.exists():
        cfg = SystemConfig()
        validate_config(cfg)
        return cfg

    with open(cfg_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    cfg = SystemConfig(
        strategy_version=str(raw.get("strategy_version", "2.0.0")),
        data=DataConfig(**raw.get("data", {})),
        factors=FactorsConfig(**raw.get("factors", {})),
        decision=DecisionConfig(**raw.get("decision", {})),
        strategy=StrategyConfig(**raw.get("strategy", {})),
        targets_and_limits=TargetsAndLimitsConfig(**raw.get("targets_and_limits", {})),
        costs=CostsConfig(**raw.get("costs", {})),
    )
    validate_config(cfg)
    return cfg
