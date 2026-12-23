"""SQLite persistence and pandas analytics for AI evaluation runs."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Dict, List

import pandas as pd


class EvalDatabase:
    """Stores evaluation runs and per-case comparison diffs in SQLite."""

    def __init__(self, db_path: str | Path = "eval_history.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS eval_runs (
                    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    version TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    total_cases INTEGER NOT NULL,
                    passed_cases INTEGER NOT NULL,
                    pass_rate REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS eval_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id INTEGER NOT NULL,
                    case_id TEXT NOT NULL,
                    passed INTEGER NOT NULL,
                    primary_cause TEXT NOT NULL,
                    mismatch_count INTEGER NOT NULL,
                    mismatches_json TEXT NOT NULL,
                    FOREIGN KEY (run_id) REFERENCES eval_runs(run_id) ON DELETE CASCADE
                );
                """
            )

    def record_run(self, version: str, case_results: List[Dict[str, Any]]) -> int:
        total = len(case_results)
        passed = sum(1 for r in case_results if r["passed"])
        pass_rate = round((passed / total) * 100.0, 2) if total else 0.0
        created_at = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO eval_runs (version, created_at, total_cases, passed_cases, pass_rate)
                VALUES (?, ?, ?, ?, ?)
                """,
                (version, created_at, total, passed, pass_rate),
            )
            run_id = int(cursor.lastrowid)

            conn.executemany(
                """
                INSERT INTO eval_results
                    (run_id, case_id, passed, primary_cause, mismatch_count, mismatches_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        run_id,
                        item["case_id"],
                        1 if item["passed"] else 0,
                        item["primary_cause"],
                        item["mismatch_count"],
                        json.dumps(item["mismatches"]),
                    )
                    for item in case_results
                ],
            )
        return run_id

    def get_run_summary_df(self) -> pd.DataFrame:
        with self._connect() as conn:
            return pd.read_sql_query(
                """
                SELECT run_id, version, total_cases, passed_cases, pass_rate, created_at
                FROM eval_runs
                ORDER BY run_id ASC
                """,
                conn,
            )

    def get_error_breakdown_df(self, run_id: int | None = None) -> pd.DataFrame:
        query = """
            SELECT r.version, res.primary_cause, COUNT(*) AS case_count
            FROM eval_results res
            JOIN eval_runs r ON r.run_id = res.run_id
        """
        params: tuple[Any, ...] = ()
        if run_id is not None:
            query += " WHERE res.run_id = ?"
            params = (run_id,)
        query += " GROUP BY r.version, res.primary_cause ORDER BY r.version, case_count DESC"

        with self._connect() as conn:
            return pd.read_sql_query(query, conn, params=params)
