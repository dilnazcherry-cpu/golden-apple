"""Создание заказа: атомарное резервирование остатков (этап 5 части 1)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.config import settings
from app.models import CartItem, Inventory, Order, OrderItem, Reservation


class OutOfStock(Exception):
    def __init__(self, product_id: int):
        self.product_id = product_id


def place_order(db: Session, user, cart, cart_items, delivery_address, payment_method, key):
    """cart_items - список (CartItem, Product). Всё выполняется в одной транзакции."""
    now = datetime.now(timezone.utc)
    order = Order(user_id=user.id, total_amount=0, status="created", delivery_address=delivery_address,
                  payment_method=payment_method, idempotency_key=key)
    db.add(order)
    db.flush()  # при повторе Idempotency-Key здесь сработает UNIQUE -> IntegrityError
    total = 0
    # сортировка по id товара исключает взаимные блокировки при параллельных заказах
    for ci, product in sorted(cart_items, key=lambda x: x[1].id):
        # проверка остатка и списание - ОДНА атомарная операция в БД
        res = db.execute(
            update(Inventory)
            .where(Inventory.product_id == product.id, Inventory.quantity_available >= ci.quantity)
            .values(quantity_available=Inventory.quantity_available - ci.quantity, updated_at=now)
        )
        if res.rowcount != 1:
            raise OutOfStock(product.id)
        db.add(OrderItem(order_id=order.id, product_id=product.id, quantity=ci.quantity,
                         unit_price=product.price))  # цену берём из БД, а не от клиента
        db.add(Reservation(product_id=product.id, order_id=order.id, quantity=ci.quantity, status="ACTIVE",
                           expires_at=now + timedelta(minutes=settings.RESERVATION_MINUTES)))
        total += product.price * ci.quantity
    order.total_amount = total
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    db.commit()
    return order
