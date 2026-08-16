import pytest

from apps.bom.models import Part, Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import StockItem
from apps.inventory.services.stock_items import soft_delete_stock_item


@pytest.fixture
def user(db):
    return User.objects.create_user(tab_no="a", email="a@mes.local", password="pw")


@pytest.fixture
def project(db):
    return Project.objects.create(code="P", name="T")


@pytest.fixture
def material(project):
    return Material.objects.create(code="M", name="M")


@pytest.fixture
def part(project, material):
    return Part.objects.create(project=project, material=material, code="P1", name="X")


@pytest.fixture
def lot(project, part, default_warehouse):
    return StockItem.objects.create(
        project=project,
        item_kind="part",
        part=part,
        warehouse=default_warehouse,
        origin="adjustment",
    )


@pytest.mark.django_db
def test_soft_delete_sets_deleted_flags(lot, user):
    soft_delete_stock_item(lot, user, reason="scrapped")
    lot.refresh_from_db()
    assert lot.is_deleted is True
    assert lot.deleted_at is not None


@pytest.mark.django_db
def test_soft_delete_with_zero_qty(project, part, user, default_warehouse):
    lot = StockItem.objects.create(
        project=project,
        item_kind="part",
        part=part,
        warehouse=default_warehouse,
        origin="adjustment",
    )
    soft_delete_stock_item(lot, user, reason="empty scrap")
    lot.refresh_from_db()
    assert lot.is_deleted is True
