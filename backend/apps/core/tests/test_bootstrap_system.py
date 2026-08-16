"""Smoke tests for the bootstrap_system management command — the
idempotent system-catalog bootstrap intended for production use after a
fresh migrate.
"""

from __future__ import annotations

import pytest
from django.core.management import call_command

from apps.workorders.models import Operation


@pytest.fixture
def run_bootstrap(db):
    call_command("bootstrap_system")


@pytest.mark.django_db
def test_creates_operations(run_bootstrap):
    codes = {op.code for op in Operation.objects.all()}
    assert {"CUT"}.issubset(codes)


@pytest.mark.django_db
def test_idempotent_on_repeated_runs(db):
    """Re-running on a populated DB must not raise or duplicate."""
    call_command("bootstrap_system")
    expected_ops = Operation.objects.count()

    call_command("bootstrap_system")
    assert Operation.objects.count() == expected_ops


@pytest.mark.django_db
def test_bootstrap_system_does_not_seed_global_groups():
    """No wrapper NomenclatureGroup is created — global catalog is flat."""
    from apps.bom.models import NomenclatureGroup

    call_command("bootstrap_system")
    assert NomenclatureGroup.objects.filter(project__isnull=True).count() == 0


@pytest.mark.django_db
def test_bootstrap_seeds_units_of_measure():
    """5 baseline UoMs needed before Material.default_unit / Part.default_unit can be set."""
    from apps.bom.models import UnitOfMeasure

    call_command("bootstrap_system")
    short_names = set(UnitOfMeasure.objects.values_list("short_name", flat=True))
    assert {"шт", "м", "кг", "м²", "т"} <= short_names


@pytest.mark.django_db
def test_bootstrap_seeds_positions():
    """8 organisational roles — operator can assign User.position out of the box."""
    from apps.core.models import Position

    call_command("bootstrap_system")
    codes = set(Position.objects.values_list("code", flat=True))
    assert {"ADM", "ENG", "FOR", "OPR", "CUT", "STK"} <= codes


@pytest.mark.django_db
def test_bootstrap_units_and_positions_idempotent():
    from apps.bom.models import UnitOfMeasure
    from apps.core.models import Position

    call_command("bootstrap_system")
    call_command("bootstrap_system")
    assert UnitOfMeasure.objects.filter(short_name="м").count() == 1
    assert Position.objects.filter(code="ADM").count() == 1
