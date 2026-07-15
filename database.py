from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

import psycopg
from psycopg import Connection
from psycopg.rows import dict_row

from config import STARTING_BALANCE


DATABASE_URL = os.getenv("DATABASE_URL", "").strip()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _database_url() -> str:
    if not DATABASE_URL:
        raise RuntimeError(
            "DATABASE_URL is missing. Link the Railway PostgreSQL "
            "DATABASE_URL variable to both the web and worker services."
        )

    return DATABASE_URL


@contextmanager
def connect() -> Iterator[Connection]:
    conn = psycopg.connect(
        _database_url(),
        row_factory=dict_row,
        connect_timeout=15,
    )

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize_database() -> None:
    statements = [
        """
        CREATE TABLE IF NOT EXISTS portfolios (
            market TEXT PRIMARY KEY,
            cash DOUBLE PRECISION NOT NULL,
            starting_balance DOUBLE PRECISION NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS positions (
            id BIGSERIAL PRIMARY KEY,
            market TEXT NOT NULL,
            symbol TEXT NOT NULL,
            quantity DOUBLE PRECISION NOT NULL,
            entry_price DOUBLE PRECISION NOT NULL,
            current_price DOUBLE PRECISION NOT NULL,
            highest_price DOUBLE PRECISION NOT NULL,
            opened_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(market, symbol)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS trades (
            id BIGSERIAL PRIMARY KEY,
            market TEXT NOT NULL,
            symbol TEXT NOT NULL,
            side TEXT NOT NULL,
            quantity DOUBLE PRECISION NOT NULL,
            price DOUBLE PRECISION NOT NULL,
            value DOUBLE PRECISION NOT NULL,
            realized_pnl DOUBLE PRECISION NOT NULL DEFAULT 0,
            score DOUBLE PRECISION,
            reason TEXT,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS signals (
            id BIGSERIAL PRIMARY KEY,
            market TEXT NOT NULL,
            symbol TEXT NOT NULL,
            price DOUBLE PRECISION NOT NULL,
            score DOUBLE PRECISION NOT NULL,
            action TEXT NOT NULL,
            confidence DOUBLE PRECISION NOT NULL,
            details TEXT,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS forecasts (
            id BIGSERIAL PRIMARY KEY,
            market TEXT NOT NULL,
            symbol TEXT NOT NULL,
            horizon_days INTEGER NOT NULL,
            target_price DOUBLE PRECISION NOT NULL,
            low_price DOUBLE PRECISION NOT NULL,
            high_price DOUBLE PRECISION NOT NULL,
            probability_up DOUBLE PRECISION NOT NULL,
            model TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS equity_snapshots (
            id BIGSERIAL PRIMARY KEY,
            market TEXT NOT NULL,
            equity DOUBLE PRECISION NOT NULL,
            cash DOUBLE PRECISION NOT NULL,
            positions_value DOUBLE PRECISION NOT NULL,
            drawdown DOUBLE PRECISION NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS alerts (
            id BIGSERIAL PRIMARY KEY,
            category TEXT NOT NULL,
            severity TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            symbol TEXT,
            source TEXT,
            created_at TEXT NOT NULL,
            acknowledged INTEGER NOT NULL DEFAULT 0
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS intelligence_events (
            id BIGSERIAL PRIMARY KEY,
            category TEXT NOT NULL,
            provider TEXT NOT NULL,
            symbol TEXT,
            title TEXT NOT NULL,
            details TEXT,
            event_time TEXT,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS worker_status (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            status TEXT NOT NULL,
            message TEXT,
            last_run TEXT,
            heartbeat TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS market_worker_status (
            market TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            message TEXT,
            last_run TEXT,
            heartbeat TEXT
        )
        """,
    ]

    with connect() as conn:
        with conn.cursor() as cursor:
            for statement in statements:
                cursor.execute(statement)

            for market in ("cash", "crypto"):
                cursor.execute(
                    """
                    INSERT INTO portfolios (
                        market,
                        cash,
                        starting_balance,
                        updated_at
                    )
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (market) DO NOTHING
                    """,
                    (
                        market,
                        STARTING_BALANCE,
                        STARTING_BALANCE,
                        utc_now(),
                    ),
                )

            cursor.execute(
                """
                INSERT INTO worker_status (
                    id,
                    status,
                    message,
                    last_run,
                    heartbeat
                )
                VALUES (
                    1,
                    'waiting',
                    'Worker has not completed a scan yet.',
                    NULL,
                    %s
                )
                ON CONFLICT (id) DO NOTHING
                """,
                (utc_now(),),
            )


def rows(
    query: str,
    params: tuple[Any, ...] = (),
) -> list[dict[str, Any]]:
    with connect() as conn:
        with conn.cursor() as cursor:
            cursor.execute(query, params)
            return list(cursor.fetchall())


def row(
    query: str,
    params: tuple[Any, ...] = (),
) -> dict[str, Any] | None:
    result = rows(query, params)
    return result[0] if result else None


def execute(
    query: str,
    params: tuple[Any, ...] = (),
) -> None:
    with connect() as conn:
        with conn.cursor() as cursor:
            cursor.execute(query, params)


def set_worker_status(
    status: str,
    message: str,
    completed: bool = False,
) -> None:
    now = utc_now()

    with connect() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                UPDATE worker_status
                SET
                    status = %s,
                    message = %s,
                    heartbeat = %s,
                    last_run = CASE
                        WHEN %s THEN %s
                        ELSE last_run
                    END
                WHERE id = 1
                """,
                (
                    status,
                    message,
                    now,
                    completed,
                    now,
                ),
            )


def save_json_signal(
    market: str,
    symbol: str,
    price: float,
    score: float,
    action: str,
    confidence: float,
    details: Any,
) -> None:
    with connect() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO signals (
                    market,
                    symbol,
                    price,
                    score,
                    action,
                    confidence,
                    details,
                    created_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    market,
                    symbol,
                    price,
                    score,
                    action,
                    confidence,
                    json.dumps(details, default=str),
                    utc_now(),
                ),
            )


def save_forecast(
    market: str,
    symbol: str,
    forecast: Any,
) -> None:
    with connect() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO forecasts (
                    market,
                    symbol,
                    horizon_days,
                    target_price,
                    low_price,
                    high_price,
                    probability_up,
                    model,
                    created_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    market,
                    symbol,
                    forecast.horizon_days,
                    forecast.target_price,
                    forecast.low_price,
                    forecast.high_price,
                    forecast.probability_up,
                    forecast.model,
                    utc_now(),
                ),
            )


def add_alert(
    category: str,
    severity: str,
    title: str,
    message: str,
    symbol: str | None = None,
    source: str | None = None,
) -> None:
    with connect() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO alerts (
                    category,
                    severity,
                    title,
                    message,
                    symbol,
                    source,
                    created_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    category,
                    severity,
                    title,
                    message,
                    symbol,
                    source,
                    utc_now(),
                ),
            )


def save_intelligence_event(
    category: str,
    provider: str,
    title: str,
    details: Any,
    symbol: str | None = None,
    event_time: str | None = None,
) -> None:
    with connect() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO intelligence_events (
                    category,
                    provider,
                    symbol,
                    title,
                    details,
                    event_time,
                    created_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    category,
                    provider,
                    symbol,
                    title,
                    json.dumps(details, default=str),
                    event_time,
                    utc_now(),
                ),
            )


def trim_old_records() -> None:
    limits = [
        ("signals", 6000),
        ("forecasts", 3000),
        ("equity_snapshots", 15000),
        ("alerts", 3000),
        ("intelligence_events", 5000),
    ]

    allowed_tables = {
        "signals",
        "forecasts",
        "equity_snapshots",
        "alerts",
        "intelligence_events",
    }

    with connect() as conn:
        with conn.cursor() as cursor:
            for table, limit in limits:
                if table not in allowed_tables:
                    raise ValueError(f"Invalid table name: {table}")

                cursor.execute(
                    f"""
                    DELETE FROM {table}
                    WHERE id NOT IN (
                        SELECT id
                        FROM {table}
                        ORDER BY id DESC
                        LIMIT %s
                    )
                    """,
                    (limit,),
                )