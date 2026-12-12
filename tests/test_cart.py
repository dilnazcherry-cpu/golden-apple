from tests.utils import make_product, new_user


def test_cart_add_change_remove(client):
    h = new_user(client)
    pid = make_product(qty=10, price=1500)
    r = client.post("/cart/items", json={"product_id": pid, "quantity": 2}, headers=h)
    assert r.status_code == 201
    assert r.json()["total"] == 3000  # стоимость корзины пересчитывается сервером
    r = client.patch(f"/cart/items/{pid}", json={"quantity": 4}, headers=h)
    assert r.status_code == 200 and r.json()["total"] == 6000
    assert client.get("/cart", headers=h).json()["items"][0]["quantity"] == 4
    assert client.delete(f"/cart/items/{pid}", headers=h).status_code == 204
    assert client.get("/cart", headers=h).json()["items"] == []


def test_add_more_than_stock_returns_409(client):
    h = new_user(client)
    pid = make_product(qty=1)
    r = client.post("/cart/items", json={"product_id": pid, "quantity": 2}, headers=h)
    assert r.status_code == 409


def test_add_unknown_product_returns_404(client):
    h = new_user(client)
    assert client.post("/cart/items", json={"product_id": 99999999, "quantity": 1}, headers=h).status_code == 404
