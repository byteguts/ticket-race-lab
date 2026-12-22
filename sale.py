"""Sale strategies for separate processes sharing a single database."""

import threading

# The lab exposes one seat per event.
lock = threading.Lock()


def local(db, event, seat, buyer):
    with lock, db.transaction():
        sold = db.execute(
            "SELECT 1 FROM tickets WHERE event = %s AND seat = %s", (event, seat)
        ).fetchone()
        if sold:
            return None
        return db.execute(
            "INSERT INTO tickets (event, seat, buyer) VALUES (%s, %s, %s) RETURNING id",
            (event, seat, buyer),
        ).fetchone()


def unique(db, event, seat, buyer):
    with db.transaction():
        return db.execute(
            """
            INSERT INTO tickets (event, seat, buyer)
            VALUES (%s, %s, %s)
            ON CONFLICT (event, seat) DO NOTHING
            RETURNING id
        """,
            (event, seat, buyer),
        ).fetchone()


def replay(db, event, seat, buyer, operation):
    """Replay a successful purchase. Buyer names are unauthenticated in the demo."""
    with db.transaction():
        new = db.execute(
            """
            INSERT INTO tickets (event, seat, buyer, operation)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT DO NOTHING
            RETURNING id
        """,
            (event, seat, buyer, operation),
        ).fetchone()
        if new:
            return new, 201
        # New statement after conflict resolution at READ COMMITTED.
        old = db.execute(
            """
            SELECT id FROM tickets
            WHERE buyer = %s AND operation = %s
              AND event = %s AND seat = %s
        """,
            (buyer, operation, event, seat),
        ).fetchone()
        return (old, 200) if old else (None, 409)
