import time

from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Payment
from tests.utils import make_product, new_user, place_order


def payments_count(order_id):
    with SessionLocal() as db:
        return db.scalar(select(func.count(Payment.id)).where(Payment.order_id == order_id))


def test_successful_payment_updates_order_and_creates_delivery(client):
    h = new_user(client)
    order = place_order(client, h, make_product(qty=3)).json()
    r = client.post("/payments", json={"order_id": order["id"], "payment_method": "card"}, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "succeeded"
    assert client.get(f"/payments/{r.json()['id']}", headers=h).json()["status"] == "succeeded"
    assert client.get(f"/orders/{order['id']}", headers=h).json()["status"] == "paid"
    d = client.get(f"/orders/{order['id']}/delivery", headers=h)
    assert d.status_code == 200 and d.json()["tracking_number"].startswith("GA")


def test_payment_idempotency_no_double_charge(client):
    h = new_user(client)
    order = place_order(client, h, make_product(qty=3)).json()
    body = {"order_id": order["id"], "payment_method": "card"}
    r1 = client.post("/payments", json=body, headers={**h, "Idempotency-Key": "pay-1"})
    r2 = client.post("/payments", json=body, headers={**h, "Idempotency-Key": "pay-1"})
    assert r1.status_code == 201 and r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]
    assert payments_count(order["id"]) == 1


def test_paid_order_cannot_be_paid_again(client):
    h = new_user(client)
    order = place_order(client, h, make_product(qty=3)).json()
    body = {"order_id": order["id"], "payment_method": "card"}
    assert client.post("/payments", json=body, headers=h).status_code == 201
    assert client.post("/payments", json=body, headers=h).status_code == 409


def test_declined_payment_keeps_order_unpaid(client):
    h = new_user(client)
    order = place_order(client, h, make_product(qty=3)).json()
    r = client.post("/payments", json={"order_id": order["id"], "payment_method": "card_declined"}, headers=h)
    assert r.status_code == 201 and r.json()["status"] == "failed"
    assert client.get(f"/orders/{order['id']}", headers=h).json()["status"] == "created"
    assert client.get(f"/orders/{order['id']}/delivery", headers=h).status_code == 404


def test_cannot_pay_foreign_order(client):
    a, b = new_user(client), new_user(client)
    order = place_order(client, a, make_product(qty=2)).json()
    r = client.post("/payments", json={"order_id": order["id"], "payment_method": "card"}, headers=b)
    assert r.status_code == 404


def test_provider_timeout_then_status_check(client):
    """Провайдер завис: получаем 503, позже статус уточняется у провайдера (этап 7 части 1)."""
    h = new_user(client)
    order = place_order(client, h, make_product(qty=2)).json()
    r = client.post("/payments", json={"order_id": order["id"], "payment_method": "card_timeout"}, headers=h)
    assert r.status_code == 503
    payment_id = r.json()["detail"]["payment_id"]
    time.sleep(16)  # провайдер завершает операцию через 15 секунд
    r = client.get(f"/payments/{payment_id}", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "succeeded"
    assert client.get(f"/orders/{order['id']}", headers=h).json()["status"] == "paid"
