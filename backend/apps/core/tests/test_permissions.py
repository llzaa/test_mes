import pytest
from django.contrib.auth import get_user_model
from ninja.errors import HttpError

from apps.core.permissions import require_admin

User = get_user_model()


@pytest.fixture
def plain_user(db):
    return User.objects.create_user(tab_no="plain", email="plain@mes.local", password="pw")


@pytest.fixture
def staff_user(db):
    u = User.objects.create_user(tab_no="staff", email="staff@mes.local", password="pw")
    u.is_staff = True
    u.save(update_fields=["is_staff"])
    return u


@pytest.fixture
def superuser(db):
    return User.objects.create_superuser(tab_no="root", email="root@mes.local", password="pw")


@pytest.mark.django_db
def test_require_admin_denies_plain_user(plain_user):
    with pytest.raises(HttpError) as exc:
        require_admin(plain_user)
    assert exc.value.status_code == 403


@pytest.mark.django_db
def test_require_admin_allows_staff_user(staff_user):
    require_admin(staff_user)


@pytest.mark.django_db
def test_require_admin_allows_superuser(superuser):
    require_admin(superuser)
