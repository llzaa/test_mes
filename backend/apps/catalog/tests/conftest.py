"""Shared fixtures for apps/catalog tests."""

import pytest

from apps.bom.tests.factories import ProjectFactory
from apps.catalog.tests.factories import MaterialFactory
from apps.core.models import User


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="admin",
        email="admin@mail.com",
        password="pw",
    )


@pytest.fixture
def non_admin_user(db):
    return User.objects.create_user(tab_no="user01", email="user01@mail.com", password="pw")


@pytest.fixture
def project(db):
    return ProjectFactory(code="KOZ-2026", name="Козівка")


@pytest.fixture
def material(db):
    return MaterialFactory(code="MAT-001", name="Профіль 100x60x3")


@pytest.fixture
def global_material(db):
    return MaterialFactory(code="GMAT-100x60x3-C245", name="Профіль 100x60x3 C245")
