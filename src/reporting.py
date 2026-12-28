"""Generate Markdown backtest report and CSV trade logs."""

from __future__ import annotations

from pathlib import Path
import pandas as pd

from src.backtester import BacktestResult


def trades_to_dataframe(result: BacktestResult) -> pd.DataFrame:
    """Convert ClosedTrade list to a clean DataFrame."""
    if not result.trades:
        return pd.DataFrame()
    return pd.DataFrame([
        {
            "Ticker": t.ticker,
            "Side": t.side,
            "Shares": t.shares,
            "Entry_Date": t.entry_date.strftime("%Y-%m-%d"),
            "Exit_Date": t.exit_date.strftime("%Y-%m-%d"),
            "Entry_Price": round(t.entry_price, 2),
            "Exit_Price": round(t.exit_price, 2),
            "Gross_PnL": round(t.gross_pnl, 2),
            "Costs": round(t.costs, 2),
            "Net_PnL": round(t.net_pnl, 2),
            "Return_Pct": round(t.return_pct, 2),
            "Exit_Reason": t.exit_reason,
            "Score": round(t.composite_score, 3),
            "Entry_Reason": t.entry_reason,
        }
        for t in result.trades
    ])


def generate_markdown_report(
    in_sample: BacktestResult,
    out_of_sample: BacktestResult,
    ablation_df: pd.DataFrame,
    universe_count: int,
    benchmark_df: pd.DataFrame | None = None,
    regime_df: pd.DataFrame | None = None,
    output_dir: str | Path = "reports",
) -> Path:
    """Write backtest_report.md and CSV artifacts to reports/."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    trades_to_dataframe(in_sample).to_csv(out_path / "trades_in_sample.csv", index=False)
    trades_to_dataframe(out_of_sample).to_csv(out_path / "trades_out_of_sample.csv", index=False)
    ablation_df.to_csv(out_path / "ablation_results.csv", index=False)

    def _fmt_metrics(res: BacktestResult) -> str:
        m = res.metrics
        if not m:
            return "_No data_"
        return (
            f"| Metric | Value |\n| :--- | :--- |\n"
            f"| Initial Capital | INR {m['initial_capital']:,.0f} |\n"
            f"| Final Equity | INR {m['final_equity']:,.0f} |\n"
            f"| Total Return | {m['total_return_pct']:+.2f}% |\n"
            f"| CAGR | {m['cagr_pct']:+.2f}% |\n"
            f"| Annual Volatility | {m.get('annual_volatility_pct', 0):.2f}% |\n"
            f"| Sharpe Ratio | {m['sharpe_ratio']:.2f} |\n"
            f"| Sortino Ratio | {m.get('sortino_ratio', 0):.2f} |\n"
            f"| Calmar Ratio | {m.get('calmar_ratio', 0):.2f} |\n"
            f"| Largest Drawdown | {m['max_drawdown_pct']:.2f}% |\n"
            f"| Total Trades | {int(m['total_trades'])} (Long: {int(m.get('long_trades', 0))}, Short: {int(m.get('short_trades', 0))}) |\n"
            f"| Win Rate | {m['win_rate_pct']:.2f}% (Long: {m.get('long_win_rate_pct', 0):.1f}%, Short: {m.get('short_win_rate_pct', 0):.1f}%) |\n"
            f"| Profit Factor | {m['profit_factor']:.2f} |\n"
            f"| Expectancy / Trade | INR {m.get('expectancy_per_trade', 0):,.2f} |\n"
            f"| Avg Holding Days | {m.get('avg_holding_days', 0):.1f} |\n"
            f"| Max Consecutive Losses | {int(m.get('max_consecutive_losses', 0))} |\n"
            f"| Market Exposure | {m.get('exposure_pct', 0):.1f}% |\n"
            f"| Portfolio Turnover | {m.get('turnover_pct', 0):.1f}% |\n"
            f"| Trading Sessions | {int(m.get('trading_sessions', 0))} |\n"
            f"| Total Trading Costs | INR {m['total_costs']:,.2f} |\n"
            f"| Months Hit Target | {int(m['months_hit_target'])} / {int(m['total_months'])} |\n"
            f"| Drawdown Halts Triggered | {res.halt_count} |\n"
        )

    lines = [
        "# 5-Factor Trading Decision System — Backtest Report",
        "",
        f"**Universe:** {universe_count} Indian NSE Equities (NIFTY 50 + NIFTY Bank + Liquid Large Caps) — Long & Short",
        "",
        "## 1. In-Sample Performance",
        _fmt_metrics(in_sample),
        "",
        "## 2. Unseen Out-of-Sample Performance",
        _fmt_metrics(out_of_sample),
        "",
        "## 3. Monthly Returns vs. Target (Out-of-Sample)",
        out_of_sample.monthly_returns.to_markdown(index=False) if not out_of_sample.monthly_returns.empty else "_No monthly data_",
        "",
        "## 4. Factor Ablation Study (In-Sample Leave-One-Out)",
        ablation_df.to_markdown(index=False) if not ablation_df.empty else "_No ablation data_",
        "",
        "## 5. Benchmark Comparison (In-Sample)",
        benchmark_df.to_markdown(index=False) if benchmark_df is not None and not benchmark_df.empty else "_No benchmark data_",
        "",
        "## 6. Market-Regime Performance (In-Sample)",
        regime_df.to_markdown(index=False) if regime_df is not None and not regime_df.empty else "_No regime data_",
        "",
        "## 7. Sample Trade Reasons (Last 10 Out-of-Sample Trades)",
    ]
    oos_df = trades_to_dataframe(out_of_sample)
    if not oos_df.empty:
        sample = oos_df.tail(10)[["Ticker", "Side", "Entry_Date", "Exit_Date", "Net_PnL", "Exit_Reason", "Entry_Reason"]]
        lines.append(sample.to_markdown(index=False))

    report_file = out_path / "backtest_report.md"
    md_text = "\n".join(lines)
    report_file.write_text(md_text, encoding="utf-8")

    # Also generate standalone HTML report
    html_file = out_path / "backtest_report.html"
    html_body = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>QuantEdge Backtest Report</title>"
        "<style>body{font-family:Inter,system-ui,sans-serif;background:#0f172a;color:#e2e8f0;max-width:960px;margin:2rem auto;padding:0 1rem;}"
        "pre{white-space:pre-wrap;background:#1e293b;padding:1.25rem;border-radius:8px;border:1px solid #334155;}</style>"
        f"</head><body><h1>QuantEdge 5-Factor Backtest Report</h1><pre>{md_text}</pre></body></html>"
    )
    html_file.write_text(html_body, encoding="utf-8")
    return report_file
