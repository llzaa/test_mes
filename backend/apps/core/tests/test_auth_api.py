import pytest
from django.contrib.auth import get_user_model
from django.test import Client

User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(tab_no="alice", email="alice@mes.local", password="secret123")


@pytest.mark.django_db
def test_login_with_valid_credentials_returns_user(user):
    client = Client()
    resp = client.post(
        "/api/auth/login",
        {"email": user.email, "password": "secret123"},
        content_type="application/json",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["user"]["email"] == user.email


@pytest.mark.django_db
def test_login_with_invalid_credentials_returns_error(user):
    client = Client()
    resp = client.post(
        "/api/auth/login",
        {"email": user.email, "password": "wrong"},
        content_type="application/json",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False


@pytest.mark.django_db
def test_logout_clears_session(user):
    client = Client()
    client.post(
        "/api/auth/login",
        {"email": user.email, "password": "secret123"},
        content_type="application/json",
    )
    resp = client.post("/api/auth/logout")
    assert resp.status_code == 200
    me = client.get("/api/auth/me")
    assert me.json()["authenticated"] is False


@pytest.mark.django_db
def test_me_returns_authenticated_false_for_anonymous():
    client = Client()
    resp = client.get("/api/auth/me")
    assert resp.status_code == 200
    assert resp.json()["authenticated"] is False


@pytest.mark.django_db
def test_me_returns_user_after_login(user):
    client = Client()
    client.post(
        "/api/auth/login",
        {"email": user.email, "password": "secret123"},
        content_type="application/json",
    )
    resp = client.get("/api/auth/me")
    body = resp.json()
    assert body["authenticated"] is True
    assert body["user"]["email"] == user.email


@pytest.mark.django_db
def test_csrf_endpoint_returns_token():
    client = Client()
    resp = client.get("/api/auth/csrf")
    assert resp.status_code == 200
    body = resp.json()
    assert "csrfToken" in body
    assert body["csrfToken"]


@pytest.mark.django_db
def test_health_endpoint_returns_ok():
    client = Client()
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
