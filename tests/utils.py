import os
import uuid

import httpx
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Category, Inventory, Product

BASE = os.getenv("BASE_URL", "http://localhost:8000") + "/api/v1"


def new_user(client):
    """Регистрирует нового пользователя и возвращает заголовок Authorization."""
    email = f"t{uuid.uuid4().hex[:12]}@test.kz"
    r = client.post("/auth/register", json={"name": "Test", "email": email, "password": "Password123"})
    assert r.status_code == 201, r.text
    r = client.post("/auth/login", json={"email": email, "password": "Password123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def make_product(qty, price=1000):
    """Создаёт тестовый товар с заданным остатком напрямую в БД."""
    with SessionLocal() as db:
        cat = db.scalars(select(Category).order_by(Category.id)).first()
        p = Product(name=f"Test product {uuid.uuid4().hex[:6]}", price=price, category_id=cat.id)
        db.add(p)
        db.flush()
        db.add(Inventory(product_id=p.id, quantity_available=qty))
        db.commit()
        return p.id


def stock(product_id):
    with SessionLocal() as db:
        return db.scalar(select(Inventory.quantity_available).where(Inventory.product_id == product_id))


def add_to_cart(client, headers, product_id, qty=1):
    r = client.post("/cart/items", json={"product_id": product_id, "quantity": qty}, headers=headers)
    assert r.status_code == 201, r.text


def place_order(client, headers, product_id, qty=1, key=None, method="card"):
    """Кладёт товар в корзину и оформляет заказ. Возвращает response."""
    add_to_cart(client, headers, product_id, qty)
    h = dict(headers)
    if key:
        h["Idempotency-Key"] = key
    return client.post("/orders", json={"delivery_address": "Алматы, пр. Абая 1", "payment_method": method},
                       headers=h)
