import pytest
from django.contrib.auth import get_user_model

from apps.core.utils import user_display_name

User = get_user_model()


@pytest.mark.django_db
def test_display_none_returns_system():
    assert user_display_name(None) == "Система"


@pytest.mark.django_db
def test_display_user_without_full_name_returns_tab_no():
    user = User.objects.create_user(tab_no="A001")
    assert user_display_name(user) == "таб. A001"


@pytest.mark.django_db
def test_display_user_with_full_name():
    user = User.objects.create_user(
        tab_no="042",
        last_name="Іваненко",
        first_name="Петро",
    )
    assert user_display_name(user) == "Іваненко Петро (таб. 042)"
