from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import CartItem, Delivery, Order, OrderItem, Product, User
from app.routers.cart import get_cart
from app.schemas import OrderIn
from app.security import current_user
from app.services.orders import OutOfStock, place_order

router = APIRouter(prefix="/orders", tags=["orders"])


def order_summary(o: Order):
    return {"id": o.id, "status": o.status, "total_amount": o.total_amount, "currency": "KZT",
            "delivery_address": o.delivery_address, "payment_method": o.payment_method,
            "created_at": o.created_at.isoformat() if o.created_at else None}


def order_view(db: Session, o: Order):
    data = order_summary(o)
    rows = db.execute(select(OrderItem, Product.name).join(Product, Product.id == OrderItem.product_id)
                      .where(OrderItem.order_id == o.id).order_by(OrderItem.id)).all()
    data["items"] = [{"product_id": i.product_id, "name": n, "quantity": i.quantity,
                      "unit_price": i.unit_price} for i, n in rows]
    return data


def own_order(db: Session, user: User, order_id: int) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id, Order.user_id == user.id))
    if order is None:
        raise HTTPException(404, "Order not found")
    return order


@router.post("", status_code=201)
def create_order(body: OrderIn, response: Response,
                 idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key", max_length=100),
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    def existing():
        if not idempotency_key:
            return None
        return db.scalar(select(Order).where(Order.user_id == user.id, Order.idempotency_key == idempotency_key))

    found = existing()
    if found:  # повторная отправка того же запроса - возвращаем уже созданный заказ
        response.status_code = 200
        return order_view(db, found)

    cart = get_cart(db, user)
    items = []
    if cart:
        items = db.execute(select(CartItem, Product).join(Product, Product.id == CartItem.product_id)
                           .where(CartItem.cart_id == cart.id)).all()
    if not items:
        raise HTTPException(400, "Cart is empty")
    try:
        order = place_order(db, user, cart, items, body.delivery_address, body.payment_method, idempotency_key)
    except OutOfStock as e:
        db.rollback()
        raise HTTPException(409, f"Not enough items in stock (product {e.product_id})")
    except IntegrityError:
        db.rollback()
        found = existing()
        if found:
            response.status_code = 200
            return order_view(db, found)
        raise
    return order_view(db, order)


@router.get("")
def list_orders(page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100),
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    total = db.scalar(select(func.count(Order.id)).where(Order.user_id == user.id))
    rows = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc())
                      .offset((page - 1) * limit).limit(limit)).all()
    return {"items": [order_summary(o) for o in rows], "page": page, "limit": limit, "total": total}


@router.get("/{order_id}")
def get_order(order_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return order_view(db, own_order(db, user, order_id))


@router.get("/{order_id}/delivery")
def get_delivery(order_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    order = own_order(db, user, order_id)
    delivery = db.scalar(select(Delivery).where(Delivery.order_id == order.id).order_by(Delivery.id))
    if delivery is None:
        raise HTTPException(404, "Delivery has not been created yet")
    return {"id": delivery.id, "order_id": order.id, "tracking_number": delivery.tracking_number,
            "status": delivery.status, "order_status": order.status}
