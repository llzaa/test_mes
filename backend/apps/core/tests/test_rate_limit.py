import pytest
from django.contrib.auth import get_user_model
from django.test import Client, override_settings

User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(tab_no="alice", email="alice@mes.local", password="secret123")


@pytest.mark.django_db
@override_settings(RATELIMIT_ENABLE=True)
def test_login_rate_limit_blocks_after_5_attempts(user):
    client = Client()
    url = "/api/auth/login"
    bad_payload = {"email": user.email, "password": "wrong"}
    for i in range(5):
        resp = client.post(url, bad_payload, content_type="application/json")
        assert resp.status_code in (200, 401, 400), f"attempt {i} got {resp.status_code}"
    resp = client.post(url, bad_payload, content_type="application/json")
    assert resp.status_code == 429


@pytest.mark.django_db
def test_login_without_rate_limit_does_not_block(user):
    client = Client()
    url = "/api/auth/login"
    bad_payload = {"email": user.email, "password": "wrong"}
    for _ in range(10):
        resp = client.post(url, bad_payload, content_type="application/json")
        assert resp.status_code != 429
