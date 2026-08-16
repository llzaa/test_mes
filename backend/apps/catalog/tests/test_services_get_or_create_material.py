from __future__ import annotations

import pytest

from apps.catalog.models import Material
from apps.catalog.services.materials import get_or_create_material


@pytest.mark.django_db
def test_creates_when_absent():
    material, created = get_or_create_material(
        code="MAT-001",
        name="Профіль 100x60x3",
    )
    assert created is True
    assert material.code == "MAT-001"
    assert material.name == "Профіль 100x60x3"


@pytest.mark.django_db
def test_finds_existing_by_code():
    Material.objects.create(code="MAT-001", name="Existing")
    material, created = get_or_create_material(
        code="MAT-001",
        name="Should be ignored",
    )
    assert created is False
    assert material.name == "Existing"


@pytest.mark.django_db
def test_distinct_codes_create_distinct_materials():
    a, _ = get_or_create_material(code="MAT-A", name="Профіль 100x60x3")
    b, _ = get_or_create_material(code="MAT-B", name="Профіль 100x60x3")
    assert a.id != b.id
    # same human-readable name on two different codes is allowed
    assert a.name == b.name == "Профіль 100x60x3"


@pytest.mark.django_db
def test_does_not_overwrite_existing_defaults():
    existing = Material.objects.create(
        code="MAT-001",
        name="Original",
        notes="original notes",
    )
    material, created = get_or_create_material(
        code="MAT-001",
        name="Override",
        defaults={"notes": "override notes"},
    )
    assert created is False
    assert material.id == existing.id
    assert material.name == "Original"
    assert material.notes == "original notes"


@pytest.mark.django_db
def test_passes_defaults_through_on_create():
    material, created = get_or_create_material(
        code="MAT-NEW",
        name="Лист 6x75",
        defaults={"notes": "seeded"},
    )
    assert created is True
    assert material.notes == "seeded"
