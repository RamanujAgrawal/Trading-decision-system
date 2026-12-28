"""Decision engine combining the 5 factors into BUY / SELL / STAY OUT with confidence & trade explanations."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List
import pandas as pd

from src.config import DecisionConfig, FactorsConfig
from src.factors import FACTOR_NAMES

ACTION_BUY = "BUY"
ACTION_SELL = "SELL"
ACTION_STAY_OUT = "STAY OUT"

FACTOR_LABELS = {
    "trend_momentum": "Trend Momentum",
    "mean_reversion": "Mean Reversion",
    "volatility_regime": "Volatility Regime",
    "volume_confirmation": "Volume Confirmation",
    "cross_asset_macro": "Cross-Asset Macro",
    "attention_fear": "Attention / Fear",
    "relative_flow": "Relative Flow",
}


def classify_signal_strength(score: float) -> str:
    """Classify signal magnitude into Weak / Moderate / Strong / Very Strong."""
    mag = abs(score)
    if mag < 0.25:
        return "Weak"
    if mag < 0.50:
        return "Moderate"
    if mag < 0.75:
        return "Strong"
    return "Very Strong"


@dataclass
class TradeDecision:
    action: str
    composite_score: float
    signal_strength: str
    bullish_count: int
    bearish_count: int
    factor_agreement: float
    factor_scores: Dict[str, float]
    weighted_contributions: Dict[str, float]
    bullish_reasons: List[str] = field(default_factory=list)
    bearish_reasons: List[str] = field(default_factory=list)
    reason: str = ""


def evaluate_row(
    row: pd.Series,
    factors_cfg: FactorsConfig,
    decision_cfg: DecisionConfig,
    allow_short: bool = True,
) -> TradeDecision:
    """Compute composite score, confidence, agreement, action (BUY/SELL/STAY OUT), and full explanation."""
    weights = factors_cfg.normalized_weights()
    active_factors = [f for f in weights if weights.get(f, 0.0) > 0]
    if not active_factors:
        active_factors = list(FACTOR_NAMES)

    factor_scores: Dict[str, float] = {}
    contributions: Dict[str, float] = {}
    composite = 0.0
    bullish_count = 0
    bearish_count = 0
    bullish_reasons: List[str] = []
    bearish_reasons: List[str] = []

    for name in active_factors:
        val = float(row.get(name, 0.0))
        if pd.isna(val):
            val = 0.0
        w = float(weights.get(name, 0.0))
        contrib = val * w
        factor_scores[name] = val
        contributions[name] = contrib
        composite += contrib

        label = FACTOR_LABELS.get(name, name)
        if val > 0.10:
            bullish_count += 1
            bullish_reasons.append(f"{label} ({val:+.2f}, contrib {contrib:+.3f})")
        elif val < -0.10:
            bearish_count += 1
            bearish_reasons.append(f"{label} ({val:+.2f}, contrib {contrib:+.3f})")

    n_active = max(1, len(active_factors))
    agreement = max(bullish_count, bearish_count) / n_active
    strength = classify_signal_strength(composite)

    # No-trade intelligence: avoid trades on factor conflict, abnormal vol, or poor data quality
    disagree_conflict = (bullish_count >= 2 and bearish_count >= 2 and abs(composite) < 0.35)
    data_ok = bool(row.get("data_quality_ok", True))
    abn_vol = bool(row.get("abnormal_vol", False))

    if disagree_conflict or not data_ok or abn_vol:
        action = ACTION_STAY_OUT
    elif composite >= decision_cfg.buy_threshold:
        action = ACTION_BUY
    elif composite <= decision_cfg.sell_threshold and allow_short:
        action = ACTION_SELL
    else:
        action = ACTION_STAY_OUT

    sorted_drivers = sorted(contributions.items(), key=lambda kv: abs(kv[1]), reverse=True)
    parts = [f"{FACTOR_LABELS.get(k, k)} ({factor_scores[k]:+.2f} -> {v:+.3f})" for k, v in sorted_drivers[:3]]
    filter_notes = []
    if disagree_conflict:
        filter_notes.append("Factor conflict")
    if not data_ok:
        filter_notes.append("Low data quality")
    if abn_vol:
        filter_notes.append("Abnormal volatility")
    conflict_note = f" [{' / '.join(filter_notes)} filter]" if filter_notes else ""
    reason = f"{action} [{strength}, Score {composite:+.3f}]{conflict_note}: " + ", ".join(parts)

    return TradeDecision(
        action=action,
        composite_score=composite,
        signal_strength=strength,
        bullish_count=bullish_count,
        bearish_count=bearish_count,
        factor_agreement=agreement,
        factor_scores=factor_scores,
        weighted_contributions=contributions,
        bullish_reasons=bullish_reasons,
        bearish_reasons=bearish_reasons,
        reason=reason,
    )


def score_dataframe(
    factor_df: pd.DataFrame,
    factors_cfg: FactorsConfig,
    decision_cfg: DecisionConfig,
    allow_short: bool = True,
) -> pd.DataFrame:
    """Vectorized scoring of a stock's factor DataFrame for fast backtesting."""
    weights = factors_cfg.normalized_weights()
    active_factors = [f for f in weights if weights.get(f, 0.0) > 0 and f in factor_df.columns]
    composite = pd.Series(0.0, index=factor_df.index)
    bull_cnt = pd.Series(0, index=factor_df.index)
    bear_cnt = pd.Series(0, index=factor_df.index)

    for name in active_factors:
        w = float(weights.get(name, 0.0))
        vals = factor_df[name].fillna(0.0)
        composite = composite + vals * w
        bull_cnt = bull_cnt + (vals > 0.10).astype(int)
        bear_cnt = bear_cnt + (vals < -0.10).astype(int)

    conflict = (bull_cnt >= 2) & (bear_cnt >= 2) & (composite.abs() < 0.35)
    data_ok = factor_df["data_quality_ok"].fillna(True).astype(bool) if "data_quality_ok" in factor_df.columns else pd.Series(True, index=factor_df.index)
    abn_vol = factor_df["abnormal_vol"].fillna(False).astype(bool) if "abnormal_vol" in factor_df.columns else pd.Series(False, index=factor_df.index)
    no_trade = conflict | (~data_ok) | abn_vol

    actions = pd.Series(ACTION_STAY_OUT, index=factor_df.index)
    actions[(composite >= decision_cfg.buy_threshold) & (~no_trade)] = ACTION_BUY
    if allow_short:
        actions[(composite <= decision_cfg.sell_threshold) & (~no_trade)] = ACTION_SELL

    out = factor_df.copy()
    out["composite_score"] = composite
    out["action"] = actions
    return out
