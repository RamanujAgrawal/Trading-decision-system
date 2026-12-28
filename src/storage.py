"""Storage layer: Parquet market cache + SQLite/PostgreSQL metadata, watchlists, paper trading & journal."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, List


class QuantEdgeStore:
    """Persists watchlists, backtest logs, paper positions, and trade journal."""

    def __init__(self, db_path: str | Path = "data/quantedge.db") -> None:
        self.database_url = os.getenv("DATABASE_URL", "")
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_sqlite()

    def _init_sqlite(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS watchlist (ticker TEXT PRIMARY KEY, added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS backtest_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, params_json TEXT, metrics_json TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS paper_account (id INTEGER PRIMARY KEY CHECK (id = 1), cash REAL NOT NULL)"
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS paper_positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT NOT NULL,
                    side TEXT NOT NULL,
                    shares INTEGER NOT NULL,
                    entry_price REAL NOT NULL,
                    stop_loss REAL,
                    entry_date TEXT NOT NULL,
                    entry_reason TEXT,
                    factor_scores_json TEXT
                )"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS trade_journal (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT NOT NULL,
                    side TEXT NOT NULL,
                    shares INTEGER NOT NULL,
                    entry_price REAL NOT NULL,
                    exit_price REAL NOT NULL,
                    entry_date TEXT NOT NULL,
                    exit_date TEXT NOT NULL,
                    holding_days INTEGER NOT NULL,
                    net_pnl REAL NOT NULL,
                    entry_reason TEXT,
                    exit_reason TEXT,
                    factor_scores_json TEXT
                )"""
            )
            cur = conn.execute("SELECT COUNT(*) FROM watchlist")
            if cur.fetchone()[0] == 0:
                defaults = ["RELIANCE.NS", "HDFCBANK.NS", "TCS.NS", "INFY.NS", "HDFCLIFE.NS"]
                conn.executemany("INSERT OR IGNORE INTO watchlist (ticker) VALUES (?)", [(t,) for t in defaults])
            conn.execute("INSERT OR IGNORE INTO paper_account (id, cash) VALUES (1, 1000000.0)")
            conn.commit()

    def get_watchlist(self) -> List[str]:
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute("SELECT ticker FROM watchlist ORDER BY added_at ASC").fetchall()
            return [r[0] for r in rows]

    def add_to_watchlist(self, ticker: str) -> List[str]:
        sym = ticker.strip().upper()
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("INSERT OR IGNORE INTO watchlist (ticker) VALUES (?)", (sym,))
            conn.commit()
        return self.get_watchlist()

    def remove_from_watchlist(self, ticker: str) -> List[str]:
        sym = ticker.strip().upper()
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM watchlist WHERE ticker = ?", (sym,))
            conn.commit()
        return self.get_watchlist()

    def log_backtest_run(self, params: Dict[str, object], metrics: Dict[str, object]) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO backtest_runs (params_json, metrics_json) VALUES (?, ?)",
                (json.dumps(params), json.dumps(metrics)),
            )
            conn.commit()

    def get_paper_state(self) -> Dict[str, object]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cash = float(conn.execute("SELECT cash FROM paper_account WHERE id = 1").fetchone()["cash"])
            positions = [dict(r) for r in conn.execute("SELECT * FROM paper_positions ORDER BY id DESC").fetchall()]
            journal = [dict(r) for r in conn.execute("SELECT * FROM trade_journal ORDER BY id DESC").fetchall()]
            return {"cash": cash, "positions": positions, "journal": journal}

    def open_paper_trade(
        self,
        ticker: str,
        side: str,
        shares: int,
        entry_price: float,
        stop_loss: float | None,
        entry_reason: str,
        factor_scores: Dict[str, float],
    ) -> Dict[str, object]:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """INSERT INTO paper_positions
                   (ticker, side, shares, entry_price, stop_loss, entry_date, entry_reason, factor_scores_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (ticker, side, shares, entry_price, stop_loss, now_str, entry_reason, json.dumps(factor_scores)),
            )
            conn.commit()
        return self.get_paper_state()

    def close_paper_trade(self, position_id: int, exit_price: float, exit_reason: str = "MANUAL_EXIT") -> Dict[str, object]:
        now_dt = datetime.now()
        now_str = now_dt.strftime("%Y-%m-%d %H:%M")
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM paper_positions WHERE id = ?", (position_id,)).fetchone()
            if not row:
                return self.get_paper_state()
            pos = dict(row)
            pnl = (
                (exit_price - pos["entry_price"]) * pos["shares"]
                if pos["side"] == "BUY"
                else (pos["entry_price"] - exit_price) * pos["shares"]
            )
            try:
                ed = datetime.strptime(pos["entry_date"][:10], "%Y-%m-%d")
                hold_days = max(0, (now_dt - ed).days)
            except Exception:
                hold_days = 0

            conn.execute("UPDATE paper_account SET cash = cash + ? WHERE id = 1", (pnl,))
            conn.execute(
                """INSERT INTO trade_journal
                   (ticker, side, shares, entry_price, exit_price, entry_date, exit_date, holding_days, net_pnl, entry_reason, exit_reason, factor_scores_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    pos["ticker"], pos["side"], pos["shares"], pos["entry_price"], exit_price,
                    pos["entry_date"], now_str, hold_days, round(pnl, 2),
                    pos["entry_reason"], exit_reason, pos["factor_scores_json"],
                ),
            )
            conn.execute("DELETE FROM paper_positions WHERE id = ?", (position_id,))
            conn.commit()
        return self.get_paper_state()
