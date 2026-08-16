from __future__ import annotations

import threading

import pytest
from django.db import connection

from apps.bom.models import Part
from apps.bom.services.codegen import generate_code
from apps.bom.tests.factories import ProjectFactory
from apps.catalog.models import Material


@pytest.mark.django_db
class TestCodegen:
    def test_generate_code_format(self):
        proj = ProjectFactory(code="PRJA")
        c = generate_code(proj, Part)
        assert c == "PRJA-DET-001"

    def test_rename_does_not_block_next_autogen(self):
        # After a manual rename within the prefix family, the counter must
        # advance to MAX(suffix) + 1, not naively count() + 1 (which would
        # collide with an existing higher-numbered code).
        proj = ProjectFactory(code="KOZI")
        material = Material.objects.create(code="GMAT-KOZI-001", name="M")
        p1 = Part(project=proj, material=material, name="One")
        p1.save()
        p2 = Part(project=proj, material=material, name="Two")
        p2.save()
        assert p1.code == "KOZI-DET-001"
        assert p2.code == "KOZI-DET-002"

        # Manual rename of -001 → free up the slot in the count() sense.
        p1.code = "RAMA-15"
        p1.save()

        # Next auto-gen must skip to -003 (MAX 2 + 1), not return -002 (would
        # collide with p2 on the unique constraint).
        p3 = Part(project=proj, material=material, name="Three")
        p3.save()
        assert p3.code == "KOZI-DET-003"


@pytest.mark.django_db(transaction=True)
def test_concurrent_generation_no_collisions():
    """Concurrent Part.save() calls must not produce duplicate codes.

    Each thread runs the full save() pipeline (atomic + select_for_update lock
    + generate_code + INSERT). The lock on the Project row serializes the
    callers so each one sees the prior INSERTs when computing count().

    Bypassing save() and calling generate_code() in isolation would not test
    anything meaningful — generate_code() is read-only, so concurrent callers
    would all return the same value with or without the lock. The lock is
    load-bearing only when wrapped around an INSERT-on-commit flow.
    """
    proj = ProjectFactory(code="CONC")
    material = Material.objects.create(code="GMAT-CONC-001", name="Concurrent")

    results: list[str] = []
    errors: list[BaseException] = []

    def worker():
        try:
            connection.close()
            p = Part(project=proj, material=material, name="Concurrent")
            p.save()
            results.append(p.code)
        except BaseException as exc:
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"unexpected worker errors: {errors}"
    assert len(results) == 5, f"all 5 workers must succeed, got {results}"
    assert len(set(results)) == 5, f"codes must be unique, got {results}"
