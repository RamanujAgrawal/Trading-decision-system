"""QuantEdge FastAPI Backend — REST + WebSocket API for React + TypeScript + Vite Terminal."""

from __future__ import annotations

import asyncio
import logging
import re
from copy import deepcopy
from datetime import datetime, time as dtime
from functools import lru_cache
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

import yfinance as yf
from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.ablation import run_factor_ablation
from src.analytics import (
    compute_benchmarks,
    compute_factor_correlation,
    compute_regime_performance,
    run_cost_sensitivity,
    run_monte_carlo_trades,
    run_rolling_yearly_backtests,
)
from src.backtester import precompute_scored_universe, run_backtest
from src.config import load_config
from src.data_loader import (
    add_stock_to_universe,
    fetch_chart_data,
    fetch_live_stock_snapshot,
    load_all_data,
    search_market_tickers,
)
from src.decision_engine import FACTOR_LABELS, evaluate_row
from src.factors import FACTOR_NAMES, compute_attention_series, compute_macro_series, compute_stock_factors
from src.reporting import trades_to_dataframe
from src.risk_manager import calculate_position_size, compute_stop_price
from src.storage import QuantEdgeStore
from src.universe import NIFTY_50, get_company_name, get_sector
from src.factors import BANK_TICKERS

logger = logging.getLogger("quantedge.api")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

app = FastAPI(
    title="QuantEdge Trading Decision API",
    description="Explainable 5-Factor Algorithmic Trading & Backtesting REST + WebSocket API",
    version="2.0.0",
)


@app.exception_handler(Exception)
async def centralized_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Centralized exception handler returning structured JSON errors."""
    logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(status_code=500, content={"error": "Internal server error", "detail": str(exc)})

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = QuantEdgeStore()


class BacktestRequest(BaseModel):
    start_date: str = "2022-01-01"
    end_date: str = "2025-12-31"
    initial_capital: float = 1_000_000.0
    per_side_bps: float = 10.0
    allow_short: bool = True
    buy_threshold: float = 0.30
    sell_threshold: float = -0.30
    weights: Optional[Dict[str, float]] = None


@lru_cache(maxsize=1)
def _get_engine_state():
    cfg = load_config("config.yaml")
    equities, macro, wiki = load_all_data(cfg.data, force_refresh=False)
    scored = precompute_scored_universe(equities, macro, wiki, cfg)
    is_res = run_backtest(scored, cfg, cfg.data.start_date, cfg.data.in_sample_end, "In-Sample")
    oos_res = run_backtest(scored, cfg, cfg.data.out_of_sample_start, cfg.data.end_date, "Out-of-Sample")
    return cfg, equities, macro, wiki, scored, is_res, oos_res


def _resolve_ticker(raw: str) -> str:
    sym = raw.strip().upper()
    if "." not in sym:
        return f"{sym}.NS"
    return sym


def _market_status() -> Dict[str, str]:
    now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
    is_weekday = now_ist.weekday() < 5
    in_hours = dtime(9, 15) <= now_ist.time() <= dtime(15, 30)
    return {
        "status": "MARKET OPEN" if (is_weekday and in_hours) else "MARKET CLOSED",
        "ist_time": now_ist.strftime("%d %b %Y, %H:%M:%S IST"),
    }


@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "service": "QuantEdge FastAPI"}


@app.get("/api/market/overview")
def market_overview() -> Dict[str, object]:
    cfg, equities, macro, _, scored, is_res, oos_res = _get_engine_state()
    _, curves_df = compute_benchmarks(is_res, equities, macro, cfg, cfg.data.start_date, cfg.data.in_sample_end)

    signals = []
    for sym, df in scored.items():
        if not df.empty:
            signals.append({
                "ticker": sym.replace(".NS", ""),
                "yahoo_ticker": sym,
                "company": get_company_name(sym),
                "sector": get_sector(sym),
                "action": str(df["action"].iloc[-1]),
                "score": round(float(df["composite_score"].iloc[-1]), 3),
                "close": round(float(df["Close"].iloc[-1]), 2),
            })
    signals.sort(key=lambda x: x["score"], reverse=True)

    equity_series = []
    if not curves_df.empty:
        for idx, row in curves_df.iterrows():
            equity_series.append({
                "date": idx.strftime("%Y-%m-%d"),
                "strategy": round(float(row["5-Factor Strategy"]), 2),
                "nifty50": round(float(row["NIFTY 50 (Buy & Hold)"]), 2) if "NIFTY 50 (Buy & Hold)" in row else None,
            })

    return {
        "market_status": _market_status(),
        "universe_count": len(equities),
        "in_sample_metrics": is_res.metrics,
        "out_of_sample_metrics": oos_res.metrics,
        "out_of_sample_halts": oos_res.halt_count,
        "equity_curve": equity_series,
        "top_bullish": signals[:8],
        "top_bearish": list(reversed(signals[-8:])),
    }


@app.get("/api/market/live")
def live_market_table(category: str = "All", sector: str = "All", q: str = "") -> Dict[str, object]:
    _, equities, _, _, scored, _, _ = _get_engine_state()
    wl = set(store.get_watchlist())

    if category == "My Watchlist":
        target_syms = [t for t in wl if t in scored]
    elif category == "NIFTY 50":
        target_syms = [t for t in NIFTY_50 if t in scored]
    elif category == "Banking":
        target_syms = [t for t in BANK_TICKERS if t in scored]
    else:
        target_syms = list(scored.keys())

    q_low = q.strip().lower()
    rows = []
    for sym in target_syms:
        disp = sym.replace(".NS", "").replace(".BO", "")
        comp = get_company_name(sym)
        sec = get_sector(sym)
        if sector != "All" and sec != sector:
            continue
        if q_low and q_low not in disp.lower() and q_low not in comp.lower():
            continue
        df = scored[sym]
        if len(df) < 2:
            continue
        act = str(df["action"].iloc[-1])
        if category == "Strong Signals" and act == "STAY OUT":
            continue
        ltp = float(df["Close"].iloc[-1])
        prev = float(df["Close"].iloc[-2])
        chg_pct = ((ltp - prev) / prev * 100.0) if prev > 0 else 0.0
        rows.append({
            "ticker": disp,
            "yahoo_ticker": sym,
            "company": comp,
            "sector": sec,
            "last_price": round(ltp, 2),
            "change_pct": round(chg_pct, 2),
            "day_high": round(float(df["High"].iloc[-1]), 2),
            "day_low": round(float(df["Low"].iloc[-1]), 2),
            "volume": int(df["Volume"].iloc[-1]) if df["Volume"].iloc[-1] == df["Volume"].iloc[-1] else 0,
            "signal": act,
            "score": round(float(df["composite_score"].iloc[-1]), 3),
            "as_of": df.index[-1].strftime("%Y-%m-%d"),
            "in_watchlist": sym in wl,
        })
    rows.sort(key=lambda x: x["score"], reverse=True)
    sectors = sorted({get_sector(t) for t in equities.keys()})
    return {"rows": rows, "sectors": sectors, "watchlist": list(wl)}


@app.post("/api/watchlist/{ticker}")
def add_watchlist(ticker: str) -> Dict[str, object]:
    sym = _resolve_ticker(ticker)
    return {"watchlist": store.add_to_watchlist(sym)}


@app.delete("/api/watchlist/{ticker}")
def remove_watchlist(ticker: str) -> Dict[str, object]:
    sym = _resolve_ticker(ticker)
    return {"watchlist": store.remove_from_watchlist(sym)}


@app.get("/api/stocks/search")
def stock_search(q: str = Query(..., min_length=1)) -> List[Dict[str, str]]:
    _, equities, _, _, _, _, _ = _get_engine_state()
    q_low = q.strip().lower()
    local_matches = []
    for sym in sorted(equities.keys()):
        comp = get_company_name(sym)
        short = sym.replace(".NS", "").replace(".BO", "")
        if q_low in short.lower() or q_low in comp.lower():
            local_matches.append({
                "symbol": short,
                "yahoo_ticker": sym,
                "name": comp,
                "sector": get_sector(sym),
                "source": "universe",
            })
    if local_matches:
        return local_matches[:15]
    remote = search_market_tickers(q, max_results=10)
    return [
        {
            "symbol": r["symbol"].replace(".NS", "").replace(".BO", ""),
            "yahoo_ticker": r["symbol"],
            "name": r["name"],
            "sector": r.get("exchange", ""),
            "source": "market",
        }
        for r in remote
    ]


@app.post("/api/stocks/add")
def add_stock(ticker: str) -> Dict[str, object]:
    cfg, _, _, _, _, _, _ = _get_engine_state()
    sym = _resolve_ticker(ticker)
    ok, msg, _ = add_stock_to_universe(sym, cfg.data)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    _get_engine_state.cache_clear()
    return {"ok": True, "ticker": sym, "message": msg}


def _build_stock_analysis(ticker: str, timeframe: str = "1M") -> Dict[str, object]:
    cfg, _, macro, wiki, _, _, _ = _get_engine_state()
    sym = _resolve_ticker(ticker)
    df, quote = fetch_live_stock_snapshot(sym, start_date=cfg.data.start_date)
    if df.empty or len(df) < 60:
        raise HTTPException(status_code=404, detail=f"Insufficient market data for {ticker}")

    macro_s = compute_macro_series(macro, df.index)
    attn_s = compute_attention_series(wiki, df.index)
    fdf = compute_stock_factors(sym, df, macro, macro_s, attn_s)
    latest_row = fdf.iloc[-1]
    dec = evaluate_row(latest_row, cfg.factors, cfg.decision, allow_short=cfg.strategy.allow_short)

    _, stop_dist = calculate_position_size(
        equity=cfg.strategy.initial_capital,
        available_cash=cfg.strategy.initial_capital,
        entry_price=float(quote["ltp"]),
        atr_14=float(latest_row["atr_14"]),
        strategy_cfg=cfg.strategy,
    )
    stop_px = compute_stop_price(dec.action, float(quote["ltp"]), stop_dist) if dec.action in ("BUY", "SELL") else None
    target_px = (
        float(quote["ltp"]) + (2.0 * stop_dist if dec.action == "BUY" else -2.0 * stop_dist)
        if dec.action in ("BUY", "SELL")
        else None
    )

    cdf = fetch_chart_data(sym, timeframe, fdf)
    is_intraday = timeframe in ("1D", "5D")
    candles = []
    for idx, r in cdf.iterrows():
        ts = idx.strftime("%Y-%m-%d %H:%M") if is_intraday else idx.strftime("%Y-%m-%d")
        candles.append({
            "time": ts,
            "open": round(float(r["Open"]), 2),
            "high": round(float(r["High"]), 2),
            "low": round(float(r["Low"]), 2),
            "close": round(float(r["Close"]), 2),
            "volume": int(r["Volume"]) if r["Volume"] == r["Volume"] else 0,
            "ema12": round(float(r["ema_12"]), 2) if "ema_12" in r and r["ema_12"] == r["ema_12"] else None,
            "ema36": round(float(r["ema_36"]), 2) if "ema_36" in r and r["ema_36"] == r["ema_36"] else None,
            "rsi14": round(float(r["rsi_14"]), 2) if "rsi_14" in r and r["rsi_14"] == r["rsi_14"] else None,
        })

    return {
        "ticker": sym.replace(".NS", "").replace(".BO", ""),
        "yahoo_ticker": sym,
        "company": get_company_name(sym),
        "sector": get_sector(sym),
        "history_days": len(df),
        "synced_at": datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%H:%M:%S IST"),
        "quote": {
            **quote,
            "rsi_14": round(float(latest_row.get("rsi_14", 50.0)), 1),
            "atr_14": round(float(latest_row.get("atr_14", 0.0)), 2),
        },
        "decision": {
            "action": dec.action,
            "composite_score": round(dec.composite_score, 4),
            "signal_strength": dec.signal_strength,
            "bullish_count": dec.bullish_count,
            "bearish_count": dec.bearish_count,
            "factor_agreement": round(dec.factor_agreement * 100.0, 1),
            "bullish_factors": dec.bullish_reasons,
            "bearish_factors": dec.bearish_reasons,
            "reason": dec.reason,
            "stop_loss": round(stop_px, 2) if stop_px is not None else None,
            "target": round(target_px, 2) if target_px is not None else None,
            "factors": [
                {
                    "key": k,
                    "label": FACTOR_LABELS.get(k, k),
                    "raw_score": round(dec.factor_scores[k], 3),
                    "weighted_contribution": round(dec.weighted_contributions[k], 4),
                }
                for k in FACTOR_NAMES
            ],
        },
        "chart": {
            "timeframe": timeframe,
            "is_intraday": is_intraday,
            "candles": candles,
        },
    }


@app.get("/api/stocks/{ticker}/analysis")
def stock_analysis(ticker: str, timeframe: str = "1M") -> Dict[str, object]:
    return _build_stock_analysis(ticker, timeframe)


@app.websocket("/ws/stocks/{ticker}")
async def ws_stock_stream(websocket: WebSocket, ticker: str, timeframe: str = "1M"):
    await websocket.accept()
    try:
        while True:
            payload = _build_stock_analysis(ticker, timeframe)
            await websocket.send_json(payload)
            await asyncio.sleep(5)
    except WebSocketDisconnect:
        return
    except Exception:
        await websocket.close()


@app.get("/api/strategy/performance")
def strategy_performance(period: str = "in_sample") -> Dict[str, object]:
    cfg, equities, macro, _, scored, is_res, oos_res = _get_engine_state()
    res = is_res if period == "in_sample" else oos_res
    s_dt = cfg.data.start_date if period == "in_sample" else cfg.data.out_of_sample_start
    e_dt = cfg.data.in_sample_end if period == "in_sample" else cfg.data.end_date

    bench_df, curves_df = compute_benchmarks(res, equities, macro, cfg, s_dt, e_dt)
    reg_df = compute_regime_performance(res, macro)
    roll_df = run_rolling_yearly_backtests(scored, cfg)
    mc = run_monte_carlo_trades(res, cfg.strategy.initial_capital, n_sims=500)

    eq_points = []
    if not curves_df.empty:
        peak = 0.0
        for idx, r in curves_df.iterrows():
            val = float(r["5-Factor Strategy"])
            peak = max(peak, val)
            dd = -((peak - val) / peak * 100.0) if peak > 0 else 0.0
            eq_points.append({
                "date": idx.strftime("%Y-%m-%d"),
                "strategy": round(val, 2),
                "nifty50": round(float(r["NIFTY 50 (Buy & Hold)"]), 2) if "NIFTY 50 (Buy & Hold)" in r else None,
                "equal_weight": round(float(r["Equal-Weight Universe"]), 2) if "Equal-Weight Universe" in r else None,
                "drawdown_pct": round(dd, 2),
            })

    t_df = trades_to_dataframe(res)
    return {
        "period": period,
        "metrics": res.metrics,
        "equity_curve": eq_points,
        "monthly_returns": res.monthly_returns.to_dict(orient="records"),
        "benchmarks": bench_df.to_dict(orient="records"),
        "regimes": reg_df.to_dict(orient="records"),
        "rolling_windows": roll_df.to_dict(orient="records"),
        "monte_carlo": mc,
        "trades": t_df.to_dict(orient="records") if not t_df.empty else [],
    }


@app.get("/api/strategy/ablation")
def strategy_ablation() -> Dict[str, object]:
    cfg, equities, macro, wiki, scored, _, _ = _get_engine_state()
    abl_df = run_factor_ablation(equities, macro, wiki, cfg, cfg.data.start_date, cfg.data.in_sample_end)
    corr_df = compute_factor_correlation(scored, end_date=cfg.data.in_sample_end)
    weights = [
        {"key": k, "label": FACTOR_LABELS.get(k, k), "weight": cfg.factors.weights.get(k, 0.0)}
        for k in FACTOR_NAMES
    ]
    return {
        "weights": weights,
        "ablation": abl_df.to_dict(orient="records"),
        "correlation": {
            "labels": list(corr_df.columns),
            "matrix": corr_df.values.tolist(),
        },
    }


@app.get("/api/risk/overview")
def risk_overview() -> Dict[str, object]:
    cfg, _, _, _, scored, is_res, oos_res = _get_engine_state()
    cost_df = run_cost_sensitivity(scored, cfg, cfg.data.start_date, cfg.data.in_sample_end)
    dd_val = oos_res.metrics.get("max_drawdown_pct", 0.0)
    dd_limit = cfg.targets_and_limits.max_portfolio_drawdown_pct * 100.0
    status = "GREEN" if dd_val < dd_limit * 0.7 else ("YELLOW" if dd_val < dd_limit else "RED")
    return {
        "status": status,
        "limits": {
            "risk_per_trade_pct": cfg.strategy.risk_per_trade_pct * 100.0,
            "max_position_pct": cfg.strategy.max_position_pct * 100.0,
            "max_trade_loss_pct": cfg.strategy.max_trade_loss_pct * 100.0,
            "atr_stop_multiplier": cfg.strategy.atr_stop_multiplier,
            "max_portfolio_drawdown_pct": dd_limit,
            "max_sector_positions": cfg.targets_and_limits.max_sector_positions,
            "max_open_positions": cfg.strategy.max_open_positions,
            "max_daily_loss_pct": cfg.targets_and_limits.max_daily_loss_pct * 100.0,
            "max_consecutive_losses": cfg.targets_and_limits.max_consecutive_losses,
            "max_portfolio_leverage": cfg.strategy.max_portfolio_leverage,
        },
        "in_sample_halts": is_res.halt_count,
        "out_of_sample_halts": oos_res.halt_count,
        "out_of_sample_max_dd_pct": dd_val,
        "cost_sensitivity": cost_df.to_dict(orient="records"),
    }


@app.post("/api/backtest/run")
def run_custom_backtest(req: BacktestRequest) -> Dict[str, object]:
    base_cfg, equities, macro, wiki, _, _, _ = _get_engine_state()
    cfg = deepcopy(base_cfg)
    cfg.strategy.initial_capital = req.initial_capital
    cfg.costs.commission_pct = (req.per_side_bps / 2.0) / 10000.0
    cfg.costs.slippage_pct = (req.per_side_bps / 2.0) / 10000.0
    cfg.strategy.allow_short = req.allow_short
    cfg.decision.buy_threshold = req.buy_threshold
    cfg.decision.sell_threshold = req.sell_threshold
    if req.weights:
        cfg.factors.weights = req.weights

    scored = precompute_scored_universe(equities, macro, wiki, cfg)
    res = run_backtest(scored, cfg, start_date=req.start_date, end_date=req.end_date, period_name="Lab")
    store.log_backtest_run(req.model_dump(), res.metrics)
    t_df = trades_to_dataframe(res)
    return {
        "metrics": res.metrics,
        "trade_count": len(res.trades),
        "halt_count": res.halt_count,
        "trades": t_df.to_dict(orient="records") if not t_df.empty else [],
    }


# =====================================================================
# PART 7: ALERTS, AI RESEARCH ASSISTANT, PAPER TRADING & NEWS
# =====================================================================
class AssistantQuery(BaseModel):
    question: str
    ticker: str = "RELIANCE"


class PaperTradeOpenRequest(BaseModel):
    ticker: str
    side: str = "BUY"
    shares: int = 10


@app.get("/api/alerts")
def get_signal_alerts() -> Dict[str, object]:
    """Detect signal flips (STAY OUT -> BUY/SELL), stop-loss proximity, and risk breaches."""
    cfg, _, _, _, scored, _, oos_res = _get_engine_state()
    alerts: List[Dict[str, object]] = []

    # 1. Portfolio Drawdown Alert
    dd_val = oos_res.metrics.get("max_drawdown_pct", 0.0)
    dd_limit = cfg.targets_and_limits.max_portfolio_drawdown_pct * 100.0
    if dd_val >= dd_limit:
        alerts.append({
            "type": "RISK_BREACH",
            "severity": "HIGH",
            "ticker": "PORTFOLIO",
            "message": f"Out-of-Sample max drawdown ({dd_val:.2f}%) breached {dd_limit:.0f}% circuit breaker.",
        })

    # 2. Signal Flips on latest bar
    for sym, df in scored.items():
        if len(df) < 2:
            continue
        prev_act = str(df["action"].iloc[-2])
        curr_act = str(df["action"].iloc[-1])
        if prev_act != curr_act and curr_act in ("BUY", "SELL"):
            disp = sym.replace(".NS", "").replace(".BO", "")
            alerts.append({
                "type": "SIGNAL_FLIP",
                "severity": "MEDIUM",
                "ticker": disp,
                "message": f"{disp} flipped from {prev_act} to {curr_act} (Score {float(df['composite_score'].iloc[-1]):+.3f}).",
            })

    # 3. Stop-Loss Proximity on Open Paper Positions
    pstate = store.get_paper_state()
    for pos in pstate["positions"]:
        sym = _resolve_ticker(pos["ticker"])
        if sym in scored and not scored[sym].empty and pos.get("stop_loss"):
            ltp = float(scored[sym]["Close"].iloc[-1])
            stop = float(pos["stop_loss"])
            dist_pct = abs(ltp - stop) / ltp * 100.0 if ltp > 0 else 99.0
            if dist_pct <= 2.0:
                alerts.append({
                    "type": "STOP_PROXIMITY",
                    "severity": "HIGH",
                    "ticker": pos["ticker"],
                    "message": f"Paper {pos['side']} {pos['ticker']} is within {dist_pct:.2f}% of stop-loss ({stop:.2f}).",
                })

    return {"count": len(alerts), "alerts": alerts}


@app.post("/api/assistant/ask")
def ask_research_assistant(req: AssistantQuery) -> Dict[str, object]:
    """Answer user questions strictly using the 5-factor engine's live calculations."""
    _, equities, _, _, _, _, _ = _get_engine_state()
    q = req.question.strip()
    target = req.ticker.strip().upper()

    # Detect if user mentioned a stock ticker or company name in the question
    q_upper = q.upper()
    for sym in equities.keys():
        short = sym.replace(".NS", "").replace(".BO", "")
        if re.search(rf"\b{re.escape(short)}\b", q_upper):
            target = short
            break

    analysis = _build_stock_analysis(target, timeframe="1M")
    dec = analysis["decision"]
    quote = analysis["quote"]
    factors_txt = "; ".join(
        f"{f['label']}: {f['raw_score']:+.2f} (contrib {f['weighted_contribution']:+.3f})"
        for f in dec["factors"]
    )

    answer = (
        f"**{analysis['company']} ({analysis['ticker']})** is currently **{dec['action']}** "
        f"(Composite Score: `{dec['composite_score']:+.3f}`, Strength: `{dec['signal_strength']}`, "
        f"Factor Agreement: `{dec['factor_agreement']}%`).\n\n"
        f"- **Market Snapshot:** LTP `{quote['ltp']}` ({quote['change_pct']:+.2f}%), "
        f"RSI(14) `{quote['rsi_14']}`, ATR(14) `{quote['atr_14']}`.\n"
        f"- **5-Factor Breakdown:** {factors_txt}.\n"
        f"- **Bullish Drivers:** {', '.join(dec['bullish_factors']) if dec['bullish_factors'] else 'None'}.\n"
        f"- **Bearish Drivers:** {', '.join(dec['bearish_factors']) if dec['bearish_factors'] else 'None'}."
    )
    if dec.get("stop_loss"):
        answer += f"\n- **Risk Plan:** Stop-Loss `{dec['stop_loss']}` | Target `{dec['target']}`."

    return {"ticker": analysis["ticker"], "answer": answer, "analysis": analysis}


@app.get("/api/stocks/{ticker}/news")
def stock_news(ticker: str) -> Dict[str, object]:
    """Fetch recent market news & corporate headlines (kept separate from the 5-factor model)."""
    sym = _resolve_ticker(ticker)
    items = []
    try:
        raw_news = yf.Ticker(sym).news or []
        for n in raw_news[:8]:
            content = n.get("content", n)
            title = content.get("title") or n.get("title") or ""
            pub = (content.get("provider") or {}).get("displayName") or n.get("publisher") or "Market Wire"
            link = (content.get("canonicalUrl") or {}).get("url") or n.get("link") or ""
            pub_date = content.get("pubDate") or ""
            if title:
                items.append({"title": title, "publisher": pub, "link": link, "published": pub_date[:16].replace("T", " ")})
    except Exception as exc:
        logger.warning("News fetch failed for %s: %s", sym, exc)
    return {"ticker": sym, "note": "News is informational only and separate from the 5-factor model.", "items": items}


@app.get("/api/paper/state")
def get_paper_portfolio() -> Dict[str, object]:
    state = store.get_paper_state()
    _, _, _, _, scored, _, _ = _get_engine_state()
    unrealized_total = 0.0
    enriched_positions = []
    for pos in state["positions"]:
        sym = _resolve_ticker(pos["ticker"])
        ltp = float(scored[sym]["Close"].iloc[-1]) if (sym in scored and not scored[sym].empty) else pos["entry_price"]
        upnl = (
            (ltp - pos["entry_price"]) * pos["shares"]
            if pos["side"] == "BUY"
            else (pos["entry_price"] - ltp) * pos["shares"]
        )
        unrealized_total += upnl
        enriched_positions.append({**pos, "ltp": round(ltp, 2), "unrealized_pnl": round(upnl, 2)})

    return {
        "cash": round(state["cash"], 2),
        "unrealized_pnl": round(unrealized_total, 2),
        "total_equity": round(state["cash"] + unrealized_total, 2),
        "positions": enriched_positions,
        "journal": state["journal"],
    }


@app.post("/api/paper/open")
def open_paper_position(req: PaperTradeOpenRequest) -> Dict[str, object]:
    analysis = _build_stock_analysis(req.ticker, timeframe="1M")
    ltp = float(analysis["quote"]["ltp"])
    dec = analysis["decision"]
    scores = {f["key"]: f["raw_score"] for f in dec["factors"]}
    stop = dec.get("stop_loss") or round(ltp * (0.95 if req.side == "BUY" else 1.05), 2)
    store.open_paper_trade(
        ticker=analysis["ticker"],
        side=req.side,
        shares=req.shares,
        entry_price=ltp,
        stop_loss=stop,
        entry_reason=dec["reason"],
        factor_scores=scores,
    )
    return get_paper_portfolio()


@app.post("/api/paper/close/{position_id}")
def close_paper_position(position_id: int) -> Dict[str, object]:
    state = store.get_paper_state()
    pos = next((p for p in state["positions"] if p["id"] == position_id), None)
    if not pos:
        raise HTTPException(status_code=404, detail="Position not found")
    analysis = _build_stock_analysis(pos["ticker"], timeframe="1M")
    exit_px = float(analysis["quote"]["ltp"])
    store.close_paper_trade(position_id, exit_price=exit_px, exit_reason="MANUAL_EXIT")
    return get_paper_portfolio()
