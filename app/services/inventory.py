"""Освобождение просроченных резервов (этап 5 части 1)."""
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Inventory, Order, Reservation


def release_expired(db: Session, now=None) -> int:
    now = now or datetime.now(timezone.utc)
    rows = db.scalars(
        select(Reservation)
        .where(Reservation.status == "ACTIVE", Reservation.expires_at < now)
        .with_for_update(skip_locked=True)
    ).all()
    order_ids = set()
    for r in rows:
        db.execute(
            update(Inventory)
            .where(Inventory.product_id == r.product_id)
            .values(quantity_available=Inventory.quantity_available + r.quantity, updated_at=now)
        )
        r.status = "EXPIRED"
        order_ids.add(r.order_id)
    for oid in order_ids:
        order = db.get(Order, oid)
        if order is not None and order.status == "created":
            order.status = "cancelled"
    db.commit()
    return len(rows)
