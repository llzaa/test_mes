"""Tests for the ``Warehouse`` catalog model (Task 1 — warehouse-model plan)."""

from __future__ import annotations

import pytest
from django.db import IntegrityError

from apps.core.tests.factories import UserFactory
from apps.warehouse.models import Warehouse


@pytest.mark.django_db
def test_warehouse_create_minimal() -> None:
    user = UserFactory()
    w = Warehouse.objects.create(code="W-MAIN", name="Основний склад", responsible=user)
    assert w.is_active is True
    assert w.notes == ""


@pytest.mark.django_db
def test_warehouse_has_no_project() -> None:
    """ADR-0006: Warehouse — чиста локація, без поля project."""
    user = UserFactory()
    w = Warehouse.objects.create(code="W-KOZV", name="Склад KOZV", responsible=user)
    assert not hasattr(w, "project_id")


@pytest.mark.django_db
def test_warehouse_code_unique() -> None:
    user = UserFactory()
    Warehouse.objects.create(code="W-1", name="A", responsible=user)
    with pytest.raises(IntegrityError):
        Warehouse.objects.create(code="W-1", name="B", responsible=user)


@pytest.mark.django_db
def test_warehouse_history_tracked() -> None:
    user = UserFactory()
    w = Warehouse.objects.create(code="W-1", name="A", responsible=user)
    w.name = "B"
    w.save()
    assert w.history.count() == 2  # create + update
