"""Shared fixtures for reports tests."""

from datetime import date

import pytest

from apps.bom.models import Project, UnitOfMeasure
from apps.catalog.models import Material
from apps.core.models import User
from apps.warehouse.models import Warehouse


@pytest.fixture
def admin_user(db):
    user = User(
        tab_no="ADMIN-001",
        email="admin@test.local",
        first_name="Admin",
        last_name="User",
        is_staff=True,
    )
    user.set_password("test")
    user.save()
    return user


@pytest.fixture
def uom_sqm(db):
    return UnitOfMeasure.objects.create(name="Квадратний метр", short_name="м²")


@pytest.fixture
def uom_t(db):
    return UnitOfMeasure.objects.create(name="Тонна", short_name="т")


@pytest.fixture
def project_a(db):
    return Project.objects.create(code="KOZA", name="Козівка А")


@pytest.fixture
def project_b(db):
    return Project.objects.create(code="KOZB", name="Козівка Б")


@pytest.fixture
def material_sheet(db, uom_sqm):
    return Material.objects.create(
        code="MAT-001",
        name="Лист г/к 10мм 1,5x6м",
        default_unit=uom_sqm,
    )


@pytest.fixture
def material_rebar(db, uom_t):
    return Material.objects.create(
        code="MAT-002",
        name="Арматура 12мм A500C",
        default_unit=uom_t,
    )


@pytest.fixture
def warehouse_main(db, admin_user):
    # ADR-0006: склад — чиста локація без project.
    return Warehouse.objects.create(
        code="WH-MAIN",
        name="Козівка ангар",
        responsible=admin_user,
    )


@pytest.fixture
def warehouse_global(db, admin_user):
    # ADR-0006: «глобальний» більше не концепт; лишаємо як другу локацію.
    return Warehouse.objects.create(
        code="WH-GLOBAL",
        name="Друга локація",
        responsible=admin_user,
    )


@pytest.fixture
def period_year_2026():
    return (date(2026, 1, 1), date(2026, 12, 31))
