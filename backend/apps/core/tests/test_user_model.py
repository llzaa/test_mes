import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError


@pytest.mark.django_db
def test_user_username_field_is_email():
    """Auth identifier is email (admin login + Django auth use it).

    ``tab_no`` stays as the primary *business* identifier (always required,
    unique) but is no longer the auth-username field — workers without
    system access keep a NULL email and simply cannot authenticate.
    """
    user_model = get_user_model()
    assert user_model.USERNAME_FIELD == "email"
    assert "tab_no" in user_model.REQUIRED_FIELDS


@pytest.mark.django_db
def test_create_worker_without_email_succeeds():
    user_model = get_user_model()
    u = user_model.objects.create_user(
        tab_no="099",
        last_name="Сидоренко",
        first_name="Микола",
    )
    assert u.tab_no == "099"
    assert u.email is None
    assert u.has_usable_password() is False
    assert u.is_active is True


@pytest.mark.django_db
def test_create_user_with_email_and_password():
    user_model = get_user_model()
    u = user_model.objects.create_user(
        tab_no="042",
        email="alice@example.com",
        password="secret123",
        last_name="Іваненко",
        first_name="Петро",
    )
    assert u.email == "alice@example.com"
    assert u.check_password("secret123")


@pytest.mark.django_db
def test_tab_no_is_unique():
    user_model = get_user_model()
    user_model.objects.create_user(tab_no="042")
    with pytest.raises(IntegrityError):
        user_model.objects.create_user(tab_no="042")


@pytest.mark.django_db
def test_email_unique_when_set():
    user_model = get_user_model()
    user_model.objects.create_user(tab_no="A", email="alice@example.com", password="pw")
    with pytest.raises(IntegrityError):
        user_model.objects.create_user(tab_no="B", email="alice@example.com", password="pw2")


@pytest.mark.django_db
def test_multiple_users_can_have_null_email():
    user_model = get_user_model()
    user_model.objects.create_user(tab_no="A")
    # Second user without email — should not collide.
    user_model.objects.create_user(tab_no="B")


@pytest.mark.django_db
def test_full_name_denormalized_from_parts():
    user_model = get_user_model()
    u = user_model.objects.create_user(
        tab_no="042",
        last_name="Іваненко",
        first_name="Петро",
        patronymic="Олександрович",
    )
    assert u.full_name == "Іваненко Петро Олександрович"


@pytest.mark.django_db
def test_create_superuser_requires_email_and_password():
    user_model = get_user_model()
    with pytest.raises(ValueError):
        user_model.objects.create_superuser(tab_no="A001")
    with pytest.raises(ValueError):
        user_model.objects.create_superuser(tab_no="A001", email="admin@x.com")


@pytest.mark.django_db
def test_clean_requires_email_for_superuser():
    user_model = get_user_model()
    u = user_model(
        tab_no="A001",
        is_superuser=True,
        is_staff=True,
        last_name="Адмін",
    )
    with pytest.raises(ValidationError):
        u.full_clean()
