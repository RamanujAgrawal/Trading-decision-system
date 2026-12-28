"""Five normalized trading factors (bounded in [-1.0, +1.0]) and ATR calculation.

Factors:
1. trend_momentum     : Dual EMA spread (12/36) + 20-day price momentum.
2. volatility_regime  : 14-day ATR% relative to its 60-day rolling baseline (calm vs. stress).
3. cross_asset_macro  : Bonus 1 - Equity/Gold risk-appetite ratio (NIFTYBEES/GOLDBEES) + India VIX regime.
4. attention_fear     : Bonus 2 - Wikimedia daily pageviews panic/attention z-score (lagged 1d).
5. relative_flow      : Bonus 3 - Stock excess return vs. NIFTY50/Bank weighted by volume surge.
"""

from __future__ import annotations

from typing import Dict
import numpy as np
import pandas as pd

from src.universe import (
    BENCHMARK_NIFTY50,
    BENCHMARK_NIFTYBANK,
    MACRO_GOLD_ETF,
    MACRO_INDIA_VIX,
    MACRO_NIFTY_ETF,
)

FACTOR_NAMES = [
    "trend_momentum",
    "mean_reversion",
    "volatility_regime",
    "volume_confirmation",
    "relative_flow",
]

ALL_EVALUATED_FACTORS = [
    "trend_momentum",
    "mean_reversion",
    "volatility_regime",
    "volume_confirmation",
    "cross_asset_macro",
    "attention_fear",
    "relative_flow",
]

BANK_TICKERS = {
    "HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "KOTAKBANK.NS", "AXISBANK.NS",
    "INDUSINDBK.NS", "BANKBARODA.NS", "PNB.NS", "FEDERALBNK.NS",
    "IDFCFIRSTB.NS", "AUBANK.NS", "CANBK.NS", "BANDHANBNK.NS",
}


def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Compute Average True Range (ATR) strictly from historical OHLC."""
    high = df["High"]
    low = df["Low"]
    prev_close = df["Close"].shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.rolling(window=period, min_periods=period).mean()


def compute_macro_series(
    macro: Dict[str, pd.DataFrame], index: pd.DatetimeIndex
) -> pd.Series:
    """Factor 3 (Bonus 1): Cross-Asset Risk-Appetite Spread (NIFTY/Gold + India VIX)."""
    nifty_etf = macro.get(MACRO_NIFTY_ETF, macro.get(BENCHMARK_NIFTY50))
    gold_etf = macro.get(MACRO_GOLD_ETF)
    vix = macro.get(MACRO_INDIA_VIX)

    score = pd.Series(0.0, index=index)

    if nifty_etf is not None and gold_etf is not None:
        n_close = nifty_etf["Close"].reindex(index).ffill()
        g_close = gold_etf["Close"].reindex(index).ffill()
        ratio = (n_close / g_close.replace(0, np.nan)).ffill()
        ratio_mom = ratio.pct_change(20).fillna(0.0)
        score = score + 0.6 * np.tanh(ratio_mom / 0.05)

    if vix is not None:
        vix_close = vix["Close"].reindex(index).ffill()
        vix_mean = vix_close.rolling(60, min_periods=20).mean()
        vix_std = vix_close.rolling(60, min_periods=20).std().replace(0, np.nan)
        vix_z = ((vix_close - vix_mean) / vix_std).fillna(0.0)
        # High/spiking VIX is bearish (-), calm/low VIX is bullish (+)
        score = score - 0.4 * np.tanh(vix_z / 1.5)

    return score.clip(-1.0, 1.0).fillna(0.0)


def compute_attention_series(
    wiki: pd.DataFrame, index: pd.DatetimeIndex
) -> pd.Series:
    """Factor 4 (Bonus 2): Wikipedia daily pageview fear/attention z-score (1-day lagged)."""
    if wiki is None or wiki.empty:
        return pd.Series(0.0, index=index)

    # Lag by 1 day so UTC daily pageviews are strictly known before market open
    w = wiki.shift(1).reindex(index).ffill().fillna(0.0)
    crash_views = w.get("Stock_market_crash", pd.Series(0.0, index=index))
    rbi_views = w.get("Reserve_Bank_of_India", pd.Series(0.0, index=index))
    panic_proxy = np.log1p(crash_views) + 0.3 * np.log1p(rbi_views)

    roll_mean = panic_proxy.rolling(30, min_periods=10).mean()
    roll_std = panic_proxy.rolling(30, min_periods=10).std().replace(0, np.nan)
    z = ((panic_proxy - roll_mean) / roll_std).fillna(0.0)

    # Spike in crash/panic attention -> negative (risk-off); calm attention -> mildly positive
    return (-np.tanh(z / 1.5)).clip(-1.0, 1.0).fillna(0.0)


def compute_stock_factors(
    ticker: str,
    df: pd.DataFrame,
    macro: Dict[str, pd.DataFrame],
    macro_factor_series: pd.Series,
    attention_factor_series: pd.Series,
) -> pd.DataFrame:
    """Compute all 7 normalized factors [-1, +1] and ATR(14) for a single stock."""
    close = df["Close"]
    volume = df["Volume"].replace(0, np.nan)

    # Factor 1: Trend & Momentum
    ema_fast = close.ewm(span=12, adjust=False).mean()
    ema_slow = close.ewm(span=36, adjust=False).mean()
    ema_spread = ((ema_fast - ema_slow) / close).fillna(0.0)
    mom_20 = close.pct_change(20).fillna(0.0)
    f_trend = (0.6 * np.tanh(ema_spread / 0.03) + 0.4 * np.tanh(mom_20 / 0.08)).clip(-1.0, 1.0)

    # Factor 2: Mean-Reversion (RSI-14 + 20-day price Z-score; avoids chasing overextended moves)
    delta = close.diff()
    gain = delta.clip(lower=0.0).rolling(14, min_periods=5).mean()
    loss = (-delta.clip(upper=0.0)).rolling(14, min_periods=5).mean().replace(0, np.nan)
    rs = (gain / loss).fillna(1.0)
    rsi_14 = 100.0 - (100.0 / (1.0 + rs))
    rsi_score = -np.tanh((rsi_14 - 50.0) / 15.0)

    sma_20 = close.rolling(20, min_periods=10).mean()
    std_20 = close.rolling(20, min_periods=10).std().replace(0, np.nan)
    price_z = ((close - sma_20) / std_20).fillna(0.0)
    z_score = -np.tanh(price_z / 1.5)
    f_mean_rev = (0.5 * rsi_score + 0.5 * z_score).clip(-1.0, 1.0).fillna(0.0)

    # Factor 3: Volatility Regime (calm trending = high conviction; vol spike = pull toward STAY OUT)
    atr_14 = compute_atr(df, period=14)
    atr_pct = (atr_14 / close).fillna(0.0)
    vol_mean = atr_pct.rolling(60, min_periods=20).mean()
    vol_std = atr_pct.rolling(60, min_periods=20).std().replace(0, np.nan)
    vol_z = ((atr_pct - vol_mean) / vol_std).fillna(0.0)
    calmness = (-np.tanh(vol_z / 1.5)).clip(0.0, 1.0)
    f_vol = (np.sign(ema_spread) * calmness).clip(-1.0, 1.0)

    # Factor 4: Volume Confirmation (Volume ratio vs 20d avg + OBV 10d trend)
    vol_sma_20 = volume.rolling(20, min_periods=5).mean()
    vol_ratio = (volume / vol_sma_20).clip(0.5, 2.5).fillna(1.0)
    obv = (np.sign(close.diff().fillna(0.0)) * volume.fillna(0.0)).cumsum()
    obv_std = obv.rolling(20, min_periods=5).std().replace(0, np.nan)
    obv_slope = ((obv - obv.shift(10)) / obv_std).fillna(0.0)
    price_dir = np.sign(close.diff().fillna(0.0))
    f_vol_conf = (0.5 * np.tanh(obv_slope / 1.5) + 0.5 * price_dir * np.tanh((vol_ratio - 1.0) / 0.8)).clip(-1.0, 1.0).fillna(0.0)

    # Factor 5 (Bonus 1): Cross-Asset Macro
    f_macro = macro_factor_series.reindex(df.index).ffill().fillna(0.0)

    # Factor 6 (Bonus 2): Wikipedia Attention / Fear
    f_attention = attention_factor_series.reindex(df.index).ffill().fillna(0.0)

    # Factor 7 (Bonus 3): Relative Strength & Volume Flow vs. NIFTY 50 / NIFTY Bank
    bench_key = BENCHMARK_NIFTYBANK if ticker in BANK_TICKERS else BENCHMARK_NIFTY50
    bench_df = macro.get(bench_key, macro.get(BENCHMARK_NIFTY50))
    if bench_df is not None and not bench_df.empty:
        bench_close = bench_df["Close"].reindex(df.index).ffill()
        excess_ret_10 = (close.pct_change(10) - bench_close.pct_change(10)).fillna(0.0)
    else:
        excess_ret_10 = close.pct_change(10).fillna(0.0)

    f_rel_flow = np.tanh((excess_ret_10 * vol_ratio) / 0.05).clip(-1.0, 1.0)

    # Explicit Data Quality indicator (requires valid Close, ATR_14, and positive Volume)
    data_quality_ok = (
        close.notna()
        & atr_14.notna()
        & (df["Volume"].fillna(0.0) > 0)
        & (vol_z.abs() < 3.5)
    )
    abnormal_vol = vol_z > 2.5

    out = pd.DataFrame(
        {
            "trend_momentum": f_trend,
            "mean_reversion": f_mean_rev,
            "volatility_regime": f_vol,
            "volume_confirmation": f_vol_conf,
            "cross_asset_macro": f_macro,
            "attention_fear": f_attention,
            "relative_flow": f_rel_flow,
            "atr_14": atr_14,
            "ema_12": ema_fast,
            "ema_36": ema_slow,
            "rsi_14": rsi_14,
            "vol_ratio": vol_ratio,
            "data_quality_ok": data_quality_ok,
            "abnormal_vol": abnormal_vol,
            "Close": close,
            "Open": df["Open"],
            "High": df["High"],
            "Low": df["Low"],
            "Volume": df["Volume"],
        },
        index=df.index,
    )
    return out
