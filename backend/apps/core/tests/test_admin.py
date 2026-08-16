import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

User = get_user_model()


@pytest.fixture
def superuser(db):
    return User.objects.create_superuser(
        tab_no="A001",
        email="root@mes.local",
        password="pw",
        last_name="Адмін",
    )


@pytest.mark.django_db
def test_admin_add_view_creates_worker_without_email_and_password(superuser):
    """Worker without login: tab_no + ПІБ + role=worker, no email/password.
    Form must accept this and call set_unusable_password()."""
    client = Client()
    client.force_login(superuser)
    resp = client.post(
        reverse("admin:core_user_add"),
        data={
            "tab_no": "W-200",
            "last_name": "Сидоренко",
            "first_name": "Микола",
            "patronymic": "",
            "notes": "",
            "email": "",
            "password1": "",
            "password2": "",
            "is_active": "on",
            "is_staff": "",
            "is_superuser": "",
        },
    )
    assert resp.status_code in (302, 200), resp.content[:500]
    u = User.objects.get(tab_no="W-200")
    assert u.email is None
    assert u.has_usable_password() is False
    assert u.full_name == "Сидоренко Микола"


@pytest.mark.django_db
def test_admin_add_view_creates_user_with_login(superuser):
    """Foreman with login: tab_no + ПІБ + email + password."""
    client = Client()
    client.force_login(superuser)
    resp = client.post(
        reverse("admin:core_user_add"),
        data={
            "tab_no": "F-200",
            "last_name": "Петренко",
            "first_name": "Іван",
            "patronymic": "",
            "notes": "",
            "email": "ivan@mes.local",
            "password1": "Sup3rSecret!",
            "password2": "Sup3rSecret!",
            "is_active": "on",
            "is_staff": "",
            "is_superuser": "",
        },
    )
    assert resp.status_code in (302, 200), resp.content[:500]
    u = User.objects.get(tab_no="F-200")
    assert u.email == "ivan@mes.local"
    assert u.check_password("Sup3rSecret!")


@pytest.mark.django_db
def test_admin_add_view_blocks_superuser_without_password(superuser):
    """Safety: superuser must have password — form blocks otherwise."""
    client = Client()
    client.force_login(superuser)
    resp = client.post(
        reverse("admin:core_user_add"),
        data={
            "tab_no": "S-200",
            "last_name": "Bad",
            "first_name": "Admin",
            "email": "bad@mes.local",
            "password1": "",
            "password2": "",
            "is_active": "on",
            "is_staff": "on",
            "is_superuser": "on",
        },
    )
    # Form errors render with status 200 (no redirect)
    assert resp.status_code == 200
    assert not User.objects.filter(tab_no="S-200").exists()


def _change_form_data(worker, **overrides):
    """Build a baseline POST payload for `admin:core_user_change`."""
    data = {
        "tab_no": worker.tab_no,
        "last_name": worker.last_name,
        "first_name": worker.first_name or "",
        "patronymic": worker.patronymic or "",
        "notes": worker.notes or "",
        "email": worker.email or "",
        "is_active": "on" if worker.is_active else "",
        "is_staff": "on" if worker.is_staff else "",
        "is_superuser": "on" if worker.is_superuser else "",
        "date_joined_0": "2026-01-01",
        "date_joined_1": "00:00:00",
        "last_login_0": "",
        "last_login_1": "",
        "new_password1": "",
        "new_password2": "",
    }
    data.update(overrides)
    return data


@pytest.mark.django_db
def test_admin_change_form_promotes_worker_with_email_and_password_in_one_save(superuser):
    """Single-form promotion: email + new_password set together in one POST."""
    worker = User.objects.create_user(
        tab_no="W-300",
        last_name="Промоція",
    )
    assert worker.email is None
    assert worker.has_usable_password() is False

    client = Client()
    client.force_login(superuser)
    resp = client.post(
        reverse("admin:core_user_change", args=[worker.pk]),
        data=_change_form_data(
            worker,
            email="promo@mes.local",
            new_password1="NewPwd!23",
            new_password2="NewPwd!23",
        ),
    )
    assert resp.status_code in (302, 200), resp.content[:500]
    worker.refresh_from_db()
    assert worker.email == "promo@mes.local"
    assert worker.check_password("NewPwd!23")


@pytest.mark.django_db
def test_admin_change_form_keeps_password_when_password_fields_empty(superuser):
    """Editing other fields without password → password unchanged."""
    user = User.objects.create_user(
        tab_no="U-300",
        email="user-300@mail.com",
        password="OriginalPwd!23",
        last_name="Майстренко",
    )

    client = Client()
    client.force_login(superuser)
    resp = client.post(
        reverse("admin:core_user_change", args=[user.pk]),
        data=_change_form_data(user, notes="Updated note"),
    )
    assert resp.status_code in (302, 200), resp.content[:500]
    user.refresh_from_db()
    assert user.notes == "Updated note"
    assert user.check_password("OriginalPwd!23")


@pytest.mark.django_db
def test_admin_change_form_blocks_superuser_without_password(superuser):
    """Granting is_superuser to passwordless user → blocked."""
    worker = User.objects.create_user(
        tab_no="W-500",
        last_name="Без_Пароля",
    )

    client = Client()
    client.force_login(superuser)
    resp = client.post(
        reverse("admin:core_user_change", args=[worker.pk]),
        data=_change_form_data(worker, is_staff="on", is_superuser="on"),
    )
    assert resp.status_code == 200
    worker.refresh_from_db()
    assert worker.is_superuser is False


@pytest.mark.django_db
def test_admin_change_form_validates_password_match(superuser):
    """Mismatched new_password1/2 → validation error, no save."""
    worker = User.objects.create_user(
        tab_no="W-700",
        last_name="Misenter",
    )

    client = Client()
    client.force_login(superuser)
    resp = client.post(
        reverse("admin:core_user_change", args=[worker.pk]),
        data=_change_form_data(
            worker,
            email="x@mes.local",
            new_password1="StrongPwd!23",
            new_password2="DifferentPwd!23",
        ),
    )
    assert resp.status_code == 200
    worker.refresh_from_db()
    assert worker.email is None
    assert worker.has_usable_password() is False
