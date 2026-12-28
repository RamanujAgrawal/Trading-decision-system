"""CLI entrypoint to run the 5-Factor Trading Decision System backtest & ablation."""

from __future__ import annotations

import argparse
import logging

from src.ablation import run_factor_ablation
from src.analytics import compute_benchmarks, compute_regime_performance
from src.backtester import precompute_scored_universe, run_backtest
from src.config import load_config
from src.data_loader import load_all_data
from src.reporting import generate_markdown_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 5-Factor Indian Equities Backtest")
    parser.add_argument("--config", default="config.yaml", help="Path to YAML config")
    parser.add_argument("--refresh", action="store_true", help="Force re-download of market data")
    args = parser.parse_args()

    logger = logging.getLogger("quantedge.backtest")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    cfg = load_config(args.config)

    logger.info("Strategy v%s | Loading universe, macro & Wikipedia data...", cfg.strategy_version)
    equities, macro, wiki = load_all_data(cfg.data, force_refresh=args.refresh)
    logger.info("Loaded %d stocks with >= %d trading days.", len(equities), cfg.data.min_history_days)

    scored = precompute_scored_universe(equities, macro, wiki, cfg)

    logger.info("Running In-Sample Backtest (%s -> %s)...", cfg.data.start_date, cfg.data.in_sample_end)
    is_res = run_backtest(
        scored,
        cfg,
        start_date=cfg.data.start_date,
        end_date=cfg.data.in_sample_end,
        period_name="In-Sample",
    )

    logger.info("Running Unseen Out-of-Sample Backtest (%s -> %s)...", cfg.data.out_of_sample_start, cfg.data.end_date)
    oos_res = run_backtest(
        scored,
        cfg,
        start_date=cfg.data.out_of_sample_start,
        end_date=cfg.data.end_date,
        period_name="Out-of-Sample",
    )

    logger.info("Running Leave-One-Out Factor Ablation Study (In-Sample)...")
    ablation_df = run_factor_ablation(
        equities,
        macro,
        wiki,
        cfg,
        start_date=cfg.data.start_date,
        end_date=cfg.data.in_sample_end,
    )

    logger.info("Running Benchmark & Market-Regime Analytics (In-Sample)...")
    bench_df, _ = compute_benchmarks(
        is_res, equities, macro, cfg, cfg.data.start_date, cfg.data.in_sample_end
    )
    regime_df = compute_regime_performance(is_res, macro)

    report_path = generate_markdown_report(
        is_res, oos_res, ablation_df, len(equities), benchmark_df=bench_df, regime_df=regime_df
    )

    logger.info("IN-SAMPLE SUMMARY: Return=%.2f%%, Sharpe=%.2f, MaxDD=%.2f%%",
                is_res.metrics.get("total_return_pct", 0), is_res.metrics.get("sharpe_ratio", 0), is_res.metrics.get("max_drawdown_pct", 0))
    logger.info("UNSEEN OUT-OF-SAMPLE SUMMARY: Return=%.2f%%, Sharpe=%.2f, MaxDD=%.2f%%",
                oos_res.metrics.get("total_return_pct", 0), oos_res.metrics.get("sharpe_ratio", 0), oos_res.metrics.get("max_drawdown_pct", 0))
    logger.info("Report & HTML saved to: %s", report_path)


if __name__ == "__main__":
    main()
