"""A container restart must never cost the project its data.

The production entrypoint runs the seeder on every boot when auto-seeding is
enabled. It used to pass --wipe, so each restart deleted the project — parts,
marks, BOM, documents, stock — and rebuilt it from the demo file. These tests
pin the behaviour that replaced it.
"""

from __future__ import annotations

import pytest
from django.core.management import CommandError, call_command

from apps.bom.models import Assembly, Part, Project
from apps.catalog.models import Material


@pytest.fixture
def kozv_with_work(db):
    """A KOZV project as it would look after real use, not after a seed."""
    project = Project.objects.create(code="KOZV", name="Козівка")
    material = Material.objects.create(code="M-BOOT", name="Material")
    Part.objects.create(project=project, material=material, name="Ручна деталь", no=999)
    Assembly.objects.create(project=project, code="РУЧНА-1", name="Ручна марка")
    return project


@pytest.mark.django_db
def test_skip_if_exists_leaves_the_project_alone(kozv_with_work):
    call_command("seed_kozivka", "--skip-if-exists", verbosity=0)

    assert Project.objects.filter(code="KOZV").exists()
    assert Part.objects.filter(project=kozv_with_work, no=999).exists()
    assert Assembly.objects.filter(project=kozv_with_work, code="РУЧНА-1").exists()


@pytest.mark.django_db
def test_the_two_flags_cannot_be_combined(kozv_with_work):
    """One preserves and one destroys; silently picking either would be worse."""
    with pytest.raises(CommandError, match="contradict"):
        call_command("seed_kozivka", "--skip-if-exists", "--wipe", verbosity=0)

    assert Part.objects.filter(project=kozv_with_work, no=999).exists()


@pytest.mark.django_db
def test_without_a_flag_an_existing_project_still_refuses(kozv_with_work):
    with pytest.raises(CommandError, match="already exists"):
        call_command("seed_kozivka", verbosity=0)

    assert Part.objects.filter(project=kozv_with_work, no=999).exists()


def test_production_entrypoint_never_passes_wipe():
    """The boot script is the one caller that runs unattended."""
    from pathlib import Path

    script = Path(__file__).resolve().parents[4] / "scripts" / "backend-prod.sh"
    body = script.read_text(encoding="utf-8")
    seed_block = body[body.index("DJANGO_AUTO_SEED_KOZIVKA") :]

    assert "--skip-if-exists" in seed_block
    assert "--wipe" not in seed_block
