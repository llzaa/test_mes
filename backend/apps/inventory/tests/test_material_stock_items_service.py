import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import MaterialStockItem
from apps.inventory.services.material_stock_items import (
    soft_delete_material_stock_item,
)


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
def msi(project, material, default_warehouse):
    return MaterialStockItem.objects.create(
        project=project,
        material=material,
        warehouse=default_warehouse,
        origin="adjustment",
        length_mm=1500,
        notes="seed remnant",
    )


@pytest.mark.django_db
def test_soft_delete_sets_flags(msi, user):
    soft_delete_material_stock_item(msi, user, reason="damaged")
    msi.refresh_from_db()
    assert msi.is_deleted is True
    assert msi.deleted_at is not None


@pytest.mark.django_db
def test_soft_delete_rejects_already_deleted(msi, user):
    msi.is_deleted = True
    msi.save(update_fields=["is_deleted"])
    with pytest.raises(ValidationError):
        soft_delete_material_stock_item(msi, user, reason="x")


@pytest.mark.django_db
def test_soft_delete_rejects_consumed(msi, user):
    msi.status = MaterialStockItem.Status.CONSUMED
    msi.save(update_fields=["status"])
    with pytest.raises(ValidationError):
        soft_delete_material_stock_item(msi, user, reason="x")
