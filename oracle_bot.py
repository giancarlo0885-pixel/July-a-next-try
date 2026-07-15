from __future__ import annotations

from datetime import datetime, timedelta, timezone

from config import *
from database import connect, row, rows, utc_now
from risk_manager import position_size


def portfolio_equity(market):
    p = row(
        "SELECT * FROM portfolios WHERE market=%s",
        (market,),
    )

    pos = rows(
        "SELECT * FROM positions WHERE market=%s",
        (market,),
    )

    if not p:
        return {
            "cash": 0.0,
            "positions_value": 0.0,
            "equity": 0.0,
            "starting_balance": float(STARTING_BALANCE),
        }

    positions_value = sum(
        float(position["quantity"]) * float(position["current_price"])
        for position in pos
    )

    cash = float(p["cash"])
    equity = cash + positions_value

    return {
        "cash": cash,
        "positions_value": positions_value,
        "equity": equity,
        "starting_balance": float(p["starting_balance"]),
    }


def recent_trade(market, symbol):
    cutoff = (
        datetime.now(timezone.utc)
        - timedelta(minutes=TRADE_COOLDOWN_MINUTES)
    ).isoformat()

    trade = row(
        """
        SELECT id
        FROM trades
        WHERE market=%s
          AND symbol=%s
          AND created_at>=%s
        LIMIT 1
        """,
        (market, symbol, cutoff),
    )

    return trade is not None


def update_prices(market, prices):
    with connect() as conn:
        for symbol, price in prices.items():
            conn.execute(
                """
                UPDATE positions
                SET current_price=%s,
                    highest_price=GREATEST(highest_price, %s),
                    updated_at=%s
                WHERE market=%s
                  AND symbol=%s
                """,
                (
                    price,
                    price,
                    utc_now(),
                    market,
                    symbol,
                ),
            )


def buy(market, signal):
    if recent_trade(market, signal.symbol):
        return False

    portfolio = row(
        "SELECT * FROM portfolios WHERE market=%s",
        (market,),
    )

    if not portfolio:
        return False

    held = rows(
        "SELECT * FROM positions WHERE market=%s",
        (market,),
    )

    if len(held) >= MAX_OPEN_POSITIONS:
        return False

    if any(position["symbol"] == signal.symbol for position in held):
        return False

    metrics = portfolio_equity(market)

    allocation = position_size(
        metrics["equity"],
        float(portfolio["cash"]),
        signal.confidence,
        signal.volatility_20d,
    )

    if allocation <= 0:
        return False

    quantity = allocation / signal.price
    now = utc_now()

    with connect() as conn:
        conn.execute(
            """
            INSERT INTO positions (
                market,
                symbol,
                quantity,
                entry_price,
                current_price,
                highest_price,
                opened_at,
                updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                market,
                signal.symbol,
                quantity,
                signal.price,
                signal.price,
                signal.price,
                now,
                now,
            ),
        )

        conn.execute(
            """
            UPDATE portfolios
            SET cash=cash-%s,
                updated_at=%s
            WHERE market=%s
            """,
            (
                allocation,
                now,
                market,
            ),
        )

        conn.execute(
            """
            INSERT INTO trades (
                market,
                symbol,
                side,
                quantity,
                price,
                value,
                realized_pnl,
                score,
                reason,
                created_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, 0, %s, %s, %s)
            """,
            (
                market,
                signal.symbol,
                "BUY",
                quantity,
                signal.price,
                allocation,
                signal.score,
                signal.reason,
                now,
            ),
        )

    return True


def sell(market, symbol, price, score, reason):
    if recent_trade(market, symbol):
        return False

    position = row(
        """
        SELECT *
        FROM positions
        WHERE market=%s
          AND symbol=%s
        """,
        (market, symbol),
    )

    if not position:
        return False

    quantity = float(position["quantity"])
    value = quantity * price
    realized_pnl = quantity * (
        price - float(position["entry_price"])
    )
    now = utc_now()

    with connect() as conn:
        conn.execute(
            """
            UPDATE portfolios
            SET cash=cash+%s,
                updated_at=%s
            WHERE market=%s
            """,
            (
                value,
                now,
                market,
            ),
        )

        conn.execute(
            """
            DELETE FROM positions
            WHERE market=%s
              AND symbol=%s
            """,
            (
                market,
                symbol,
            ),
        )

        conn.execute(
            """
            INSERT INTO trades (
                market,
                symbol,
                side,
                quantity,
                price,
                value,
                realized_pnl,
                score,
                reason,
                created_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                market,
                symbol,
                "SELL",
                quantity,
                price,
                value,
                realized_pnl,
                score,
                reason,
                now,
            ),
        )

    return True


def risk_exits(market, prices):
    actions = []

    positions = rows(
        "SELECT * FROM positions WHERE market=%s",
        (market,),
    )

    for position in positions:
        symbol = position["symbol"]
        price = prices.get(symbol)

        if price is None:
            continue

        price = float(price)
        entry_price = float(position["entry_price"])
        highest_price = float(position["highest_price"])

        if entry_price <= 0 or highest_price <= 0:
            continue

        pnl = price / entry_price - 1
        trailing_change = price / highest_price - 1

        reason = None

        if pnl <= -STOP_LOSS_PCT:
            reason = f"Stop-loss {pnl:.1%}"

        elif pnl >= TAKE_PROFIT_PCT:
            reason = f"Take-profit {pnl:.1%}"

        elif trailing_change <= -TRAILING_STOP_PCT:
            reason = f"Trailing stop {trailing_change:.1%}"

        if reason and sell(
            market,
            symbol,
            price,
            0.0,
            reason,
        ):
            actions.append(f"SELL {symbol}: {reason}")

    return actions


def process_signals(market, signals):
    actions = []

    held = {
        position["symbol"]
        for position in rows(
            "SELECT symbol FROM positions WHERE market=%s",
            (market,),
        )
    }

    for signal in sorted(
        signals,
        key=lambda item: item.score,
    ):
        if (
            signal.action == "SELL"
            and signal.symbol in held
            and sell(
                market,
                signal.symbol,
                signal.price,
                signal.score,
                signal.reason,
            )
        ):
            actions.append(f"SELL {signal.symbol}")
            held.remove(signal.symbol)

    if ENABLE_AUTOTRADE:
        for signal in sorted(
            signals,
            key=lambda item: item.score,
            reverse=True,
        ):
            if (
                signal.action == "BUY"
                and signal.symbol not in held
                and buy(market, signal)
            ):
                actions.append(f"BUY {signal.symbol}")
                held.add(signal.symbol)

    return actions


def snapshot(market):
    metrics = portfolio_equity(market)

    peak = row(
        """
        SELECT MAX(equity) AS peak
        FROM equity_snapshots
        WHERE market=%s
        """,
        (market,),
    )

    stored_peak = None

    if peak and peak["peak"] is not None:
        stored_peak = float(peak["peak"])

    peak_value = max(
        metrics["equity"],
        stored_peak or metrics["equity"],
    )

    drawdown = (
        metrics["equity"] / peak_value - 1
        if peak_value
        else 0
    )

    with connect() as conn:
        conn.execute(
            """
            INSERT INTO equity_snapshots (
                market,
                equity,
                cash,
                positions_value,
                drawdown,
                created_at
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                market,
                metrics["equity"],
                metrics["cash"],
                metrics["positions_value"],
                drawdown,
                utc_now(),
            ),
        )