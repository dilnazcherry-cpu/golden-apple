import logging
import uuid
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Delivery, Order, Payment, Reservation, User
from app.schemas import PaymentIn
from app.security import current_user

router = APIRouter(prefix="/payments", tags=["payments"])
log = logging.getLogger("golden.payments")


def payment_view(p: Payment):
    return {"id": p.id, "order_id": p.order_id, "amount": p.amount, "currency": "KZT", "status": p.status,
            "method": p.method, "provider_payment_id": p.provider_payment_id,
            "created_at": p.created_at.isoformat() if p.created_at else None}


def apply_result(db: Session, payment: Payment, status: str, provider_id: Optional[str]):
    """Согласованно обновляем платёж, заказ, резервы и доставку в одной транзакции."""
    if payment.status != "pending":
        return
    payment.provider_payment_id = provider_id
    if status == "succeeded":
        order = db.scalar(select(Order).where(Order.id == payment.order_id).with_for_update())
        if order.status == "created":
            payment.status = "succeeded"
            order.status = "paid"
            db.execute(update(Reservation).where(Reservation.order_id == order.id, Reservation.status == "ACTIVE")
                       .values(status="CONFIRMED"))
            if db.scalar(select(Delivery.id).where(Delivery.order_id == order.id)) is None:
                db.add(Delivery(order_id=order.id, tracking_number="GA" + uuid.uuid4().hex[:10].upper(),
                                status="processing"))
        else:  # заказ уже отменён (резерв истёк), а деньги списаны - нужен возврат
            payment.status = "refund_required"
    else:
        payment.status = "failed"
    db.commit()


@router.post("", status_code=201)
def create_payment(body: PaymentIn, response: Response,
                   idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key", max_length=100),
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    # блокируем заказ, чтобы два параллельных запроса не создали два платежа
    order = db.scalar(select(Order).where(Order.id == body.order_id, Order.user_id == user.id).with_for_update())
    if order is None:
        raise HTTPException(404, "Order not found")
    if idempotency_key:
        prev = db.scalar(select(Payment).where(Payment.order_id == order.id,
                                               Payment.idempotency_key == idempotency_key))
        if prev:  # повтор запроса: возвращаем прежний результат, второго списания нет
            response.status_code = 200
            return payment_view(prev)
    if order.status != "created":
        raise HTTPException(409, f"Order cannot be paid in status '{order.status}'")
    if db.scalar(select(Payment.id).where(Payment.order_id == order.id, Payment.status == "pending")):
        raise HTTPException(409, "Payment for this order is already in progress")
    payment = Payment(order_id=order.id, amount=order.total_amount, status="pending",
                      method=body.payment_method, idempotency_key=idempotency_key)
    db.add(payment)
    db.commit()
    db.refresh(payment)

    try:  # вызов внешнего провайдера - вне транзакции БД
        r = httpx.post(f"{settings.PAYMENT_URL}/charge", timeout=settings.PAYMENT_TIMEOUT, json={
            "payment_id": payment.id, "amount": payment.amount, "method": body.payment_method,
            "idempotency_key": idempotency_key})
        r.raise_for_status()
        data = r.json()
    except httpx.HTTPError as e:
        log.warning("payment provider error for payment %s: %s", payment.id, e)
        raise HTTPException(503, {"message": "Payment provider is not responding. "
                                             "Check the payment status later.", "payment_id": payment.id})
    apply_result(db, payment, data.get("status"), data.get("provider_payment_id"))
    db.refresh(payment)
    return payment_view(payment)


@router.get("/{payment_id}")
def get_payment(payment_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    payment = db.scalar(select(Payment).join(Order, Order.id == Payment.order_id)
                        .where(Payment.id == payment_id, Order.user_id == user.id))
    if payment is None:
        raise HTTPException(404, "Payment not found")
    if payment.status == "pending":  # неопределённый результат - уточняем у провайдера
        try:
            r = httpx.get(f"{settings.PAYMENT_URL}/charge/{payment.id}", timeout=settings.PAYMENT_TIMEOUT)
            if r.status_code == 200:
                data = r.json()
                apply_result(db, payment, data.get("status"), data.get("provider_payment_id"))
                db.refresh(payment)
        except httpx.HTTPError:
            pass
    return payment_view(payment)
