"""Data loader with local Parquet caching for NSE equities, macro benchmarks, and Wikipedia attention data."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import requests
import yfinance as yf

from src.config import DataConfig
from src.universe import (
    BENCHMARK_NIFTY50,
    BENCHMARK_NIFTYBANK,
    MACRO_GOLD_ETF,
    MACRO_INDIA_VIX,
    MACRO_NIFTY_ETF,
    WIKIPEDIA_ATTENTION_PAGES,
    get_equity_universe,
)

logger = logging.getLogger(__name__)


def _clean_yf_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize yfinance output to a clean single-level OHLCV DataFrame indexed by tz-naive date."""
    if df.empty:
        return df
    out = df.copy()
    if isinstance(out.columns, pd.MultiIndex):
        out.columns = out.columns.get_level_values(0)
    out.index = pd.to_datetime(out.index).tz_localize(None).normalize()
    out = out[~out.index.duplicated(keep="last")].sort_index()
    required = ["Open", "High", "Low", "Close", "Volume"]
    for col in required:
        if col not in out.columns:
            out[col] = np.nan
    return out[required].dropna(subset=["Close"])


def validate_market_data(df: pd.DataFrame) -> Dict[str, object]:
    """Validate OHLCV DataFrame completeness and return missing-data diagnostics."""
    if df is None or df.empty:
        return {"valid": False, "rows": 0, "missing_close": 0, "zero_volume": 0}
    missing_close = int(df["Close"].isna().sum())
    zero_vol = int((df["Volume"].fillna(0.0) <= 0).sum())
    return {
        "valid": len(df) >= 60 and missing_close == 0,
        "rows": len(df),
        "missing_close": missing_close,
        "zero_volume": zero_vol,
    }


def check_data_freshness(df: pd.DataFrame, max_age_days: int = 7) -> Dict[str, object]:
    """Check whether the latest bar is within max_age_days of today."""
    if df is None or df.empty:
        return {"fresh": False, "latest_date": None, "age_days": None}
    latest = pd.Timestamp(df.index[-1]).normalize()
    today = pd.Timestamp.now().normalize()
    age = int((today - latest).days)
    return {"fresh": age <= max_age_days, "latest_date": latest.strftime("%Y-%m-%d"), "age_days": age}


def _download_with_retry(fn, retries: int = 3, delay_sec: float = 1.0):
    """Execute a market data download callable with bounded exponential backoff."""
    last_exc = None
    for attempt in range(retries):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            logger.warning("Download attempt %d/%d failed: %s", attempt + 1, retries, exc)
            time.sleep(delay_sec * (attempt + 1))
    if last_exc:
        logger.error("All %d download attempts failed: %s", retries, last_exc)
    return pd.DataFrame()


def load_custom_tickers(cache_dir: str | Path) -> List[str]:
    """Load user-added custom tickers persisted in data/custom_tickers.json."""
    custom_file = Path(cache_dir) / "custom_tickers.json"
    if not custom_file.exists():
        return []
    try:
        data = json.loads(custom_file.read_text(encoding="utf-8"))
        return [str(t).strip().upper() for t in data if str(t).strip()]
    except Exception:
        return []


def _save_custom_tickers(cache_dir: str | Path, tickers: List[str]) -> None:
    cache_path = Path(cache_dir)
    cache_path.mkdir(parents=True, exist_ok=True)
    custom_file = cache_path / "custom_tickers.json"
    unique_sorted = sorted(set(t.strip().upper() for t in tickers if t.strip()))
    custom_file.write_text(json.dumps(unique_sorted, indent=2), encoding="utf-8")


def fetch_equities_data(
    cfg: DataConfig, force_refresh: bool = False
) -> Dict[str, pd.DataFrame]:
    """Fetch and cache daily OHLCV for 50+ Indian equities (NIFTY 50 + NIFTY Bank) plus custom tickers."""
    cache_dir = Path(cfg.cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / "equities.parquet"
    custom_tickers = set(load_custom_tickers(cache_dir))

    if cache_file.exists() and not force_refresh:
        combined = pd.read_parquet(cache_file)
        result: Dict[str, pd.DataFrame] = {}
        for ticker, grp in combined.groupby("Ticker"):
            t_str = str(ticker)
            df = grp.drop(columns=["Ticker"]).sort_index()
            min_days = 60 if t_str in custom_tickers else cfg.min_history_days
            if len(df) >= min_days:
                result[t_str] = df
        if len(result) >= 50:
            return result

    tickers = sorted(set(get_equity_universe()) | custom_tickers)
    raw = yf.download(
        tickers=tickers,
        start=cfg.start_date,
        end=cfg.end_date,
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=True,
    )

    frames = []
    result = {}
    for ticker in tickers:
        try:
            sub = raw[ticker] if isinstance(raw.columns, pd.MultiIndex) else raw
            cleaned = _clean_yf_dataframe(sub)
            if len(cleaned) >= cfg.min_history_days:
                result[ticker] = cleaned
                tagged = cleaned.copy()
                tagged["Ticker"] = ticker
                frames.append(tagged)
        except KeyError:
            logger.warning("Ticker %s missing from yfinance download.", ticker)

    if frames:
        pd.concat(frames).to_parquet(cache_file)

    return result


def fetch_macro_data(
    cfg: DataConfig, force_refresh: bool = False
) -> Dict[str, pd.DataFrame]:
    """Fetch and cache NIFTY 50, NIFTY Bank, India VIX, and Gold/NIFTY ETFs."""
    cache_dir = Path(cfg.cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / "macro.parquet"

    macro_tickers = [
        BENCHMARK_NIFTY50,
        BENCHMARK_NIFTYBANK,
        MACRO_INDIA_VIX,
        MACRO_GOLD_ETF,
        MACRO_NIFTY_ETF,
    ]

    if cache_file.exists() and not force_refresh:
        combined = pd.read_parquet(cache_file)
        result: Dict[str, pd.DataFrame] = {}
        for ticker, grp in combined.groupby("Ticker"):
            result[str(ticker)] = grp.drop(columns=["Ticker"]).sort_index()
        return result

    raw = yf.download(
        tickers=macro_tickers,
        start=cfg.start_date,
        end=cfg.end_date,
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=True,
    )

    frames = []
    result = {}
    for ticker in macro_tickers:
        try:
            sub = raw[ticker] if isinstance(raw.columns, pd.MultiIndex) else raw
            cleaned = _clean_yf_dataframe(sub)
            if not cleaned.empty:
                result[ticker] = cleaned
                tagged = cleaned.copy()
                tagged["Ticker"] = ticker
                frames.append(tagged)
        except KeyError:
            logger.warning("Macro ticker %s missing.", ticker)

    if frames:
        pd.concat(frames).to_parquet(cache_file)

    return result


def fetch_wikipedia_attention(
    cfg: DataConfig, force_refresh: bool = False
) -> pd.DataFrame:
    """Fetch daily Wikipedia pageviews for Indian market & crash/panic pages via Wikimedia REST API."""
    cache_dir = Path(cfg.cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / "wiki_attention.parquet"

    if cache_file.exists() and not force_refresh:
        return pd.read_parquet(cache_file)

    start_compact = cfg.start_date.replace("-", "")
    end_compact = cfg.end_date.replace("-", "")
    headers = {"User-Agent": "DumrooHackathon5FactorTrading/1.0 (educational-research)"}

    series_map: Dict[str, pd.Series] = {}
    for page in WIKIPEDIA_ATTENTION_PAGES:
        url = (
            "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
            f"en.wikipedia/all-access/user/{page}/daily/{start_compact}/{end_compact}"
        )
        try:
            resp = requests.get(url, headers=headers, timeout=15)
            resp.raise_for_status()
            items = resp.json().get("items", [])
            if items:
                dates = pd.to_datetime([it["timestamp"][:8] for it in items], format="%Y%m%d")
                views = [float(it["views"]) for it in items]
                series_map[page] = pd.Series(views, index=dates, name=page)
        except Exception as exc:
            logger.warning("Wikimedia API fetch failed for %s: %s", page, exc)

    if series_map:
        df = pd.DataFrame(series_map).sort_index().ffill().fillna(0.0)
    else:
        idx = pd.date_range(cfg.start_date, cfg.end_date, freq="D")
        df = pd.DataFrame(index=idx)
        for page in WIKIPEDIA_ATTENTION_PAGES:
            df[page] = 0.0

    df.to_parquet(cache_file)
    return df


def load_all_data(
    cfg: DataConfig, force_refresh: bool = False
) -> Tuple[Dict[str, pd.DataFrame], Dict[str, pd.DataFrame], pd.DataFrame]:
    """Load equities, macro benchmarks, and Wikipedia attention data."""
    equities = fetch_equities_data(cfg, force_refresh=force_refresh)
    macro = fetch_macro_data(cfg, force_refresh=force_refresh)
    wiki = fetch_wikipedia_attention(cfg, force_refresh=force_refresh)
    return equities, macro, wiki


def search_market_tickers(query: str, max_results: int = 10) -> List[Dict[str, str]]:
    """Search real-market stocks by company name or ticker symbol via Yahoo Finance."""
    q = (query or "").strip()
    if len(q) < 2:
        return []
    try:
        search = yf.Search(q, max_results=max_results)
        quotes = getattr(search, "quotes", []) or []
        results = []
        for item in quotes:
            sym = item.get("symbol")
            if not sym:
                continue
            qtype = item.get("quoteType", "")
            if qtype and qtype not in ("EQUITY", "ETF"):
                continue
            results.append({
                "symbol": str(sym).upper(),
                "name": str(item.get("shortname") or item.get("longname") or sym),
                "exchange": str(item.get("exchDisp") or item.get("exchange") or ""),
            })
        return results
    except Exception as exc:
        logger.warning("Market ticker search failed for '%s': %s", q, exc)
        return []


def add_stock_to_universe(ticker: str, cfg: DataConfig) -> Tuple[bool, str, pd.DataFrame]:
    """Download full history for a real-market stock and persist it to the program list & cache."""
    sym = ticker.strip().upper()
    if not sym:
        return False, "Empty ticker.", pd.DataFrame()

    raw = yf.download(
        tickers=sym,
        start=cfg.start_date,
        end=cfg.end_date,
        auto_adjust=True,
        progress=False,
    )
    cleaned = _clean_yf_dataframe(raw)
    if cleaned.empty or len(cleaned) < 60:
        return False, f"Insufficient historical data (< 60 trading days) for `{sym}`.", pd.DataFrame()

    cache_dir = Path(cfg.cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / "equities.parquet"

    tagged = cleaned.copy()
    tagged["Ticker"] = sym

    if cache_file.exists():
        existing = pd.read_parquet(cache_file)
        existing = existing[existing["Ticker"] != sym]
        combined = pd.concat([existing, tagged])
    else:
        combined = tagged
    combined.to_parquet(cache_file)

    custom = load_custom_tickers(cache_dir)
    if sym not in custom:
        custom.append(sym)
        _save_custom_tickers(cache_dir, custom)

    return True, f"Added `{sym}` ({len(cleaned)} trading days cached) to the program's stock list.", cleaned


_HISTORICAL_DAILY_CACHE: Dict[Tuple[str, str], pd.DataFrame] = {}


def fetch_live_stock_snapshot(
    ticker: str, start_date: str = "2022-01-01"
) -> Tuple[pd.DataFrame, Dict[str, float | str]]:
    """Fetch 3-4+ years of daily data (cached per day) merged with real-time 1m intraday quote."""
    sym = ticker.strip().upper()
    tk = yf.Ticker(sym)
    today_key = pd.Timestamp.now().strftime("%Y-%m-%d")

    cache_key = (sym, today_key)
    if cache_key not in _HISTORICAL_DAILY_CACHE:
        hist = tk.history(start=start_date, auto_adjust=True)
        cleaned = _clean_yf_dataframe(hist)
        if not cleaned.empty:
            _HISTORICAL_DAILY_CACHE[cache_key] = cleaned
    df = _HISTORICAL_DAILY_CACHE.get(cache_key, pd.DataFrame()).copy()
    if df.empty:
        return df, {}

    # Try fetching latest 1-minute intraday data for up-to-the-second OHLCV
    intraday = pd.DataFrame()
    try:
        intraday = tk.history(period="1d", interval="1m", auto_adjust=True)
    except Exception:
        intraday = pd.DataFrame()

    if not intraday.empty:
        intraday_clean = intraday.copy()
        intraday_clean.index = pd.to_datetime(intraday_clean.index).tz_localize(None)
        live_date = intraday_clean.index[-1].normalize()
        live_open = float(intraday_clean["Open"].iloc[0])
        live_high = float(intraday_clean["High"].max())
        live_low = float(intraday_clean["Low"].min())
        live_ltp = float(intraday_clean["Close"].iloc[-1])
        live_vol = float(intraday_clean["Volume"].sum())
        as_of = intraday_clean.index[-1].strftime("%Y-%m-%d %H:%M")

        # Update or append today's live bar into the 3-4 year daily DataFrame
        df.loc[live_date, ["Open", "High", "Low", "Close", "Volume"]] = [
            live_open,
            live_high,
            live_low,
            live_ltp,
            live_vol if live_vol > 0 else float(df.loc[live_date, "Volume"]) if live_date in df.index else 0.0,
        ]
        df = df.sort_index()
    else:
        last_bar = df.iloc[-1]
        live_open = float(last_bar["Open"])
        live_high = float(last_bar["High"])
        live_low = float(last_bar["Low"])
        live_ltp = float(last_bar["Close"])
        live_vol = float(last_bar["Volume"])
        as_of = df.index[-1].strftime("%Y-%m-%d")

    prev_close = float(df["Close"].iloc[-2]) if len(df) >= 2 else live_ltp
    change = live_ltp - prev_close
    change_pct = (change / prev_close * 100.0) if prev_close > 0 else 0.0

    # 52-week (~252 trading days) High / Low
    recent_252 = df.tail(252)
    week_52_high = float(recent_252["High"].max())
    week_52_low = float(recent_252["Low"].min())

    quote = {
        "ltp": live_ltp,
        "prev_close": prev_close,
        "change": change,
        "change_pct": change_pct,
        "open": live_open,
        "high": live_high,
        "low": live_low,
        "volume": live_vol,
        "week_52_high": week_52_high,
        "week_52_low": week_52_low,
        "as_of": as_of,
    }
    return df, quote


def fetch_chart_data(
    ticker: str, timeframe: str, daily_df: pd.DataFrame
) -> pd.DataFrame:
    """Fetch OHLCV candles for 1D, 5D, 1M, 3M, 6M, 1Y, or 5Y."""
    sym = ticker.strip().upper()
    tk = yf.Ticker(sym)

    if timeframe in ("Today", "1D"):
        try:
            intraday = tk.history(period="1d", interval="5m", auto_adjust=True)
            if not intraday.empty:
                out = intraday[["Open", "High", "Low", "Close", "Volume"]].copy()
                out.index = pd.to_datetime(out.index).tz_localize(None)
                return out.dropna(subset=["Close"])
        except Exception:
            pass
        return daily_df.tail(1)

    if timeframe in ("7 Days", "5D"):
        try:
            intraday = tk.history(period="5d", interval="30m", auto_adjust=True)
            if not intraday.empty:
                out = intraday[["Open", "High", "Low", "Close", "Volume"]].copy()
                out.index = pd.to_datetime(out.index).tz_localize(None)
                return out.dropna(subset=["Close"])
        except Exception:
            pass
        return daily_df.tail(5)

    tf_days = {
        "1 Month": 22, "1M": 22,
        "3M": 63,
        "6M": 126,
        "1 Year": 252, "1Y": 252,
        "5Y": 1260,
    }
    n_bars = tf_days.get(timeframe, 252)
    return daily_df.tail(n_bars)
