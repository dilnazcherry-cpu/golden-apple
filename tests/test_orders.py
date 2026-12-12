from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import update

from app.db import SessionLocal
from app.models import Reservation
from app.services.inventory import release_expired
from tests.utils import BASE, add_to_cart, make_product, new_user, place_order, stock


def test_create_order_reserves_stock(client):
    h = new_user(client)
    pid = make_product(qty=5, price=2000)
    r = place_order(client, h, pid, qty=2)
    assert r.status_code == 201, r.text
    order = r.json()
    assert order["status"] == "created" and order["total_amount"] == 4000
    assert stock(pid) == 3
    assert client.get("/cart", headers=h).json()["items"] == []  # корзина очищена
    assert client.get(f"/orders/{order['id']}", headers=h).status_code == 200
    assert client.get("/orders", headers=h).json()["total"] == 1


def test_empty_cart_returns_400(client):
    h = new_user(client)
    r = client.post("/orders", json={"delivery_address": "x", "payment_method": "card"}, headers=h)
    assert r.status_code == 400


def test_order_idempotency_no_duplicates(client):
    h = new_user(client)
    pid = make_product(qty=5)
    r1 = place_order(client, h, pid, qty=1, key="same-key-1")
    r2 = client.post("/orders", json={"delivery_address": "x", "payment_method": "card"},
                     headers={**h, "Idempotency-Key": "same-key-1"})
    assert r1.status_code == 201
    assert r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]
    assert stock(pid) == 4  # остаток списан только один раз
    assert client.get("/orders", headers=h).json()["total"] == 1


def test_out_of_stock_at_order_time_returns_409(client):
    pid = make_product(qty=1)
    a, b = new_user(client), new_user(client)
    add_to_cart(client, a, pid)
    add_to_cart(client, b, pid)
    body = {"delivery_address": "x", "payment_method": "card"}
    assert client.post("/orders", json=body, headers=a).status_code == 201
    assert client.post("/orders", json=body, headers=b).status_code == 409
    assert stock(pid) == 0


def test_cannot_read_foreign_order(client):
    a, b = new_user(client), new_user(client)
    order = place_order(client, a, make_product(qty=2)).json()
    assert client.get(f"/orders/{order['id']}", headers=b).status_code == 404
    assert client.get(f"/orders/{order['id']}/delivery", headers=b).status_code == 404


def test_concurrent_purchase_of_last_item_no_overselling(client):
    """Главный сценарий части 1 (этап 5): 5 покупателей одновременно берут последнюю единицу."""
    pid = make_product(qty=1)
    users = []
    for _ in range(5):
        h = new_user(client)
        add_to_cart(client, h, pid)
        users.append(h)

    def attempt(h):
        return httpx.post(f"{BASE}/orders", json={"delivery_address": "x", "payment_method": "card"},
                          headers=h, timeout=30).status_code

    with ThreadPoolExecutor(max_workers=5) as ex:
        codes = list(ex.map(attempt, users))
    assert codes.count(201) == 1, codes
    assert codes.count(409) == 4, codes
    assert stock(pid) == 0  # отрицательных остатков нет


def test_expired_reservation_is_released(client):
    h = new_user(client)
    pid = make_product(qty=2)
    order = place_order(client, h, pid, qty=2).json()
    assert stock(pid) == 0
    with SessionLocal() as db:
        db.execute(update(Reservation).where(Reservation.order_id == order["id"])
                   .values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
        db.commit()
        release_expired(db)
    assert stock(pid) == 2
    assert client.get(f"/orders/{order['id']}", headers=h).json()["status"] == "cancelled"
