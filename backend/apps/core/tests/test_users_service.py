import pytest

from apps.core.models import User
from apps.core.services.users import list_users


@pytest.mark.django_db
class TestListUsers:
    def test_returns_only_active(self):
        User.objects.create_user(tab_no="A1", last_name="A", is_active=True)
        User.objects.create_user(tab_no="B2", last_name="B", is_active=True)
        User.objects.create_user(tab_no="C3", last_name="C", is_active=False)
        result = list(list_users())
        assert len(result) == 2
        assert {u.tab_no for u in result} == {"A1", "B2"}

    def test_orders_by_full_name(self):
        c = User.objects.create_user(tab_no="C1", last_name="Коваленко")
        b = User.objects.create_user(tab_no="B2", last_name="Бондаренко")
        a = User.objects.create_user(tab_no="A3", last_name="Андрієнко")
        result = list(list_users())
        result_ids = [u.id for u in result]
        assert result_ids == [a.id, b.id, c.id]
