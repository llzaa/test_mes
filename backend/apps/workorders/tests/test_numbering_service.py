import threading

import pytest
from django.core.exceptions import ValidationError
from django.db import connection, transaction

from apps.bom.models import Project
from apps.workorders.models import DocumentNumberSequence, WorkOrderNumberSequence
from apps.workorders.services.numbering import (
    allocate_simple_project_number,
    allocate_temp_doc_number,
    allocate_work_order_number,
)


@pytest.mark.django_db(transaction=True)
def test_allocate_first_number(project):
    n = allocate_work_order_number(project, "cutter")
    assert n == "ОР-C-001"
    seq = WorkOrderNumberSequence.objects.get(
        project=project,
        work_order_type="cutter",
    )
    assert seq.next_number == 2


@pytest.mark.django_db(transaction=True)
def test_allocate_increments(project):
    a = allocate_work_order_number(project, "cutter")
    b = allocate_work_order_number(project, "cutter")
    c = allocate_work_order_number(project, "cutter")
    assert (a, b, c) == ("ОР-C-001", "ОР-C-002", "ОР-C-003")


@pytest.mark.django_db(transaction=True)
def test_allocate_separate_per_project(db):
    p1 = Project.objects.create(code="ОР", name="A")
    p2 = Project.objects.create(code="IV", name="B")
    assert allocate_work_order_number(p1, "cutter") == "ОР-C-001"
    assert allocate_work_order_number(p2, "cutter") == "IV-C-001"


@pytest.mark.django_db(transaction=True)
def test_allocate_unknown_type(project):
    with pytest.raises(ValidationError):
        allocate_work_order_number(project, "paint")


@pytest.mark.django_db(transaction=True)
def test_allocate_concurrent_no_collision(project):
    """Two threads allocating concurrently -> unique numbers."""
    connection.close()
    results = []
    errors = []
    barrier = threading.Barrier(2)

    def worker():
        try:
            barrier.wait(timeout=5)
            with transaction.atomic():
                results.append(allocate_work_order_number(project, "cutter"))
        except Exception as e:
            errors.append(e)
        finally:
            connection.close()

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert not errors, errors
    assert len(results) == 2
    assert len(set(results)) == 2  # unique
    assert set(results) == {"ОР-C-001", "ОР-C-002"}


# ── allocate_simple_project_number (MIN/PR, #4 redesign) ──────────────────────


@pytest.mark.django_db(transaction=True)
def test_simple_project_number_first_and_increment(project):
    a = allocate_simple_project_number(project.pk, "НВ")
    b = allocate_simple_project_number(project.pk, "НВ")
    assert (a, b) == ("НВ-ОР-0001", "НВ-ОР-0002")
    seq = DocumentNumberSequence.objects.get(project=project, prefix="НВ")
    assert seq.next_number == 3


@pytest.mark.django_db(transaction=True)
def test_simple_project_number_separate_per_project_and_prefix(db):
    p1 = Project.objects.create(code="ОР", name="A")
    p2 = Project.objects.create(code="IV", name="B")
    assert allocate_simple_project_number(p1.pk, "НВ") == "НВ-ОР-0001"
    assert allocate_simple_project_number(p2.pk, "НВ") == "НВ-IV-0001"
    # different prefix → independent counter within same project
    assert allocate_simple_project_number(p1.pk, "ЗВ") == "ЗВ-ОР-0001"
    assert allocate_simple_project_number(p1.pk, "НВ") == "НВ-ОР-0002"


def test_temp_doc_number_shape():
    n = allocate_temp_doc_number("НВ")
    assert n.startswith("НВ-NEW-")


@pytest.mark.django_db(transaction=True)
def test_simple_project_number_concurrent_no_collision(project):
    """Дві паралельні алокації per-project → унікальні номери (без 500)."""
    connection.close()
    results: list[str] = []
    errors: list[Exception] = []
    barrier = threading.Barrier(2)

    def worker():
        try:
            barrier.wait(timeout=5)
            with transaction.atomic():
                results.append(allocate_simple_project_number(project.pk, "НВ"))
        except Exception as e:
            errors.append(e)
        finally:
            connection.close()

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert not errors, errors
    assert set(results) == {"НВ-ОР-0001", "НВ-ОР-0002"}
