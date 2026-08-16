"""Smoke-тести моделей ``GoodsReceipt`` + ``GoodsReceiptLine`` (PR1, ADR-0003)."""

from __future__ import annotations

from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.bom.models import Assembly, Part, Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.warehouse.models import GoodsReceipt, GoodsReceiptLine

pytestmark = pytest.mark.django_db


@pytest.fixture
def project():
    return Project.objects.create(code="WH", name="Warehouse-smoke")


@pytest.fixture
def admin_user():
    return User.objects.create_superuser(
        tab_no="WH-A1",
        email="wh-admin@mail.com",
        password="pw",
        last_name="Комірник",
    )


@pytest.fixture
def material(project):
    return Material.objects.create(code="ST-WH", name="Сталь WH")


@pytest.fixture
def part(project, material):
    return Part.objects.create(project=project, material=material, code="P-WH-1", name="Деталь WH")


@pytest.fixture
def assembly(project):
    return Assembly.objects.create(project=project, code="A-WH-1", name="Вузол WH")


@pytest.fixture
def receipt(project, admin_user):
    return GoodsReceipt.objects.create(
        number="GR-2026-000001",
        receipt_date=date(2026, 5, 17),
        project=project,
        storekeeper=admin_user,
        created_by=admin_user,
    )


def test_create_minimal_draft(receipt):
    assert receipt.pk is not None
    assert receipt.status == GoodsReceipt.Status.DRAFT
    assert receipt.work_order is None  # standalone in PR1
    assert receipt.posted_at is None


def test_line_material_only(receipt, material):
    ln = GoodsReceiptLine.objects.create(
        receipt=receipt,
        material=material,
        qty=2,
        length_mm=6000,
    )
    assert ln.pk is not None
    assert ln.is_remnant is False


def test_line_part_only(receipt, part):
    ln = GoodsReceiptLine.objects.create(
        receipt=receipt,
        part=part,
        qty=5,
    )
    assert ln.pk is not None
    assert ln.material_id is None


def test_line_assembly_only(receipt, assembly):
    ln = GoodsReceiptLine.objects.create(
        receipt=receipt,
        assembly=assembly,
        qty=1,
    )
    assert ln.pk is not None


def test_line_rejects_two_targets(receipt, material, part):
    with pytest.raises(ValidationError):
        GoodsReceiptLine(receipt=receipt, material=material, part=part, qty=1).full_clean()


def test_line_rejects_no_target(receipt):
    with pytest.raises(ValidationError):
        GoodsReceiptLine(receipt=receipt, qty=1).full_clean()


def test_line_remnant_requires_material(receipt, part):
    with pytest.raises(ValidationError):
        GoodsReceiptLine(receipt=receipt, part=part, qty=1, is_remnant=True).full_clean()


def test_line_material_requires_length(receipt, material):
    with pytest.raises(ValidationError):
        GoodsReceiptLine(receipt=receipt, material=material, qty=1).full_clean()


def test_line_qty_must_be_positive(receipt, material):
    with transaction.atomic(), pytest.raises((ValidationError, IntegrityError)):
        GoodsReceiptLine(receipt=receipt, material=material, qty=0, length_mm=1000).full_clean()


def test_number_unique(project, admin_user):
    GoodsReceipt.objects.create(
        number="GR-DUP",
        receipt_date=date(2026, 5, 17),
        project=project,
        storekeeper=admin_user,
        created_by=admin_user,
    )
    with pytest.raises(IntegrityError):
        GoodsReceipt.objects.create(
            number="GR-DUP",
            receipt_date=date(2026, 5, 17),
            project=project,
            storekeeper=admin_user,
            created_by=admin_user,
        )
