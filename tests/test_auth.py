import uuid

from tests.utils import new_user


def test_register_and_login(client):
    headers = new_user(client)
    assert "Bearer" in headers["Authorization"]


def test_duplicate_email_returns_409(client):
    email = f"dup{uuid.uuid4().hex[:8]}@test.kz"
    body = {"name": "A", "email": email, "password": "Password123"}
    assert client.post("/auth/register", json=body).status_code == 201
    assert client.post("/auth/register", json=body).status_code == 409


def test_wrong_password_returns_401(client):
    email = f"w{uuid.uuid4().hex[:8]}@test.kz"
    client.post("/auth/register", json={"name": "A", "email": email, "password": "Password123"})
    r = client.post("/auth/login", json={"email": email, "password": "wrong-password"})
    assert r.status_code == 401


def test_protected_endpoint_without_token_returns_401(client):
    assert client.get("/cart").status_code == 401
    assert client.get("/orders").status_code == 401


def test_invalid_body_returns_400(client):
    r = client.post("/auth/register", json={"name": "A", "email": "not-an-email", "password": "short"})
    assert r.status_code == 400
