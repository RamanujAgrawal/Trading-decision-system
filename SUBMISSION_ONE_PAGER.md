# QuantEdge — 5-Factor Trading Decision System (Design, Limits & AI Log)

## 1. System Design & Evidence-Based 5-Factor Selection
- **Product & Market:** Indian Equities (**62 liquid NSE stocks** across NIFTY 50, NIFTY Bank, and top large caps), trading **both Long (`BUY`) and Short (`SELL`)** with `STAY OUT` under factor conflict, abnormal volatility, or poor data quality.
- **Data & Bias-Free Split:** Daily OHLCV (`2022-01-01` to `2026-12-20`), strictly split into **In-Sample** (`2022–2025`, `988` sessions for design/ablation) and **Unseen Out-of-Sample** (`2026`, `238` sessions locked until final evaluation). Signals at day `t-1` Close execute at day `t` Open (verified by bit-for-bit no-lookahead unit tests).
- **The 5 Selected Factors (Evaluated from 7 Candidates via Leave-One-Out Ablation & Correlation Audit):**
  1. **Trend Momentum (`0.25`):** 12/36 EMA spread + 20-day momentum.
  2. **Mean Reversion (`0.15`):** RSI-14 + 20-day rolling Z-score (avoids chasing overextended moves).
  3. **Volatility Regime (`0.20`):** Trend-aligned 14-day ATR% calmness vs. 60-day baseline.
  4. **Volume Confirmation (`0.15`):** Relative volume vs. 20-day SMA + 10-day OBV trend.
  5. **Relative Flow *(Custom Bonus)* (`0.25`):** Stock 10-day excess return vs. `^NSEI` / `^NSEBANK` weighted by volume surge.
- **Decision Engine & Risk Management:** Signal strength (`Weak` to `Very Strong`), factor agreement, and no-trade filters. ATR-based sizing (`Capital × 1% / (Entry - Stop)`) with `2.5× ATR` / `5%` max loss per trade, `12%` max stock notional, `1.0×` max leverage, `3`-stock sector cap, `INR 5 Cr` liquidity filter, `3%` daily loss pause, size halving after `4` losses, `+2.5%` monthly target, and `12%` drawdown circuit breaker (`10`-day cooldown). Costs: `0.05%` commission + `0.05%` slippage/side + `2%` annual short borrow.
- **Architecture:** **React + TypeScript + Vite + Tailwind CSS + TradingView Lightweight Charts + TanStack Query** frontend; **FastAPI (REST + WebSocket)** + **Pandas/NumPy** backend; **Parquet + SQLite (PostgreSQL-ready)** storage; **13 Pytest + 2 Vitest** tests; plus **Paper Trading, Trade Journal, AI Research Assistant, Signal Alerts, and Market News**.

## 2. Limits & What We Left Out (and Why)
- **Excluded Factors (`Cross-Asset Macro` & `Wikipedia Attention/Fear`):** Tested in our 7-factor ablation (`-15.29%` and `-4.42%` return impact) and intentionally left out because slow market-wide overlays suppressed valid stock-level signals.
- **Black-Box ML / Intraday Tick Backtesting:** Left out to preserve per-trade explainability, avoid overfitting, and keep multi-stock daily backtests fast and reproducible.
- **Real-World Constraints:** Overnight cash-equity shorts are modeled with `2%` borrow cost (actual NSE cash shorts are intraday-only without F&O); universe uses current constituents (survivorship bias acknowledged); Yahoo Finance quotes are near-real-time rather than exchange-direct feeds.

## 3. AI Log (What AI Was Used For, Errors Found, and Changes Made)
- **Used AI For:** Modular Python engine scaffolding, 7-factor correlation/ablation scripts, FastAPI REST + WebSocket API, React + Lightweight Charts terminal, and `pytest`/`vitest` suites.
- **What AI Got Wrong & What We Rejected/Changed:**
  - *Unsigned Volatility Factor:* Initial `volatility_regime` was direction-agnostic and hurt In-Sample return by `-35.58%`; refactored to trend-aligned calmness (`+41.24%` contribution).
  - *Factor Bloat:* AI initially kept all 7 factors together; we audited with Leave-One-Out ablation and pruned to the best 5.
  - *Short Accounting & Polling:* Fixed initial cash-subtraction bug on short opens to symmetric PnL-based equity accounting, and replaced 1-second yfinance polling with FastAPI WebSockets + daily-cached history.
  - *Toolchain Compatibility:* `create-vite@latest` and `vite@8` failed on Node `v20.10.0`; pinned `vite@5.4` + `vitest@2.1` and fixed a Python import syntax typo in `api.py` caught by `pytest`.
