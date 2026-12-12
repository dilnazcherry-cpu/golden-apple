def test_list_products_has_pagination_fields(client):
    r = client.get("/products", params={"page": 1, "limit": 5})
    assert r.status_code == 200
    data = r.json()
    assert {"items", "page", "limit", "total"} <= set(data)
    assert 0 < len(data["items"]) <= 5
    assert {"id", "name", "price", "currency", "available"} <= set(data["items"][0])


def test_search_by_name(client):
    r = client.get("/products", params={"search": "крем"})
    assert r.status_code == 200
    assert r.json()["total"] >= 1
    assert all("крем" in i["name"].lower() for i in r.json()["items"])


def test_filter_by_category(client):
    first = client.get("/products", params={"limit": 1}).json()["items"][0]
    r = client.get("/products", params={"category": first["category_id"], "limit": 100})
    assert r.status_code == 200
    assert all(i["category_id"] == first["category_id"] for i in r.json()["items"])


def test_get_product_and_404(client):
    first = client.get("/products", params={"limit": 1}).json()["items"][0]
    r = client.get(f"/products/{first['id']}")
    assert r.status_code == 200
    assert r.json()["id"] == first["id"]
    assert client.get("/products/99999999").status_code == 404


def test_invalid_pagination_returns_400(client):
    assert client.get("/products", params={"page": 0}).status_code == 400
