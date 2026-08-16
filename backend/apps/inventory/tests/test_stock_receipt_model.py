import pytest

from apps.bom.models import Project
from apps.inventory.models import StockReceipt


@pytest.fixture
def project(db):
    return Project.objects.create(code="PRJ-001", name="Test")


@pytest.mark.django_db
def test_receipt_required_fields(project):
    r = StockReceipt.objects.create(project=project, title="Від Металобази")
    assert r.project == project
    assert r.title == "Від Металобази"
    assert r.document_number == ""
    assert r.notes == ""
    assert r.status == StockReceipt.Status.DRAFT
    assert r.posted_at is None


@pytest.mark.django_db
def test_receipt_status_choices_are_two():
    assert set(StockReceipt.Status.values) == {"draft", "posted"}


@pytest.mark.django_db
def test_receipt_default_status_is_draft(project):
    r = StockReceipt.objects.create(project=project, title="A")
    assert r.status == "draft"


@pytest.mark.django_db
def test_receipt_document_number_not_unique(project):
    StockReceipt.objects.create(project=project, title="A", document_number="DN-001")
    # Should not raise:
    StockReceipt.objects.create(project=project, title="B", document_number="DN-001")


@pytest.mark.django_db
def test_save_with_update_fields_does_not_advance_sequence(project):
    """
    Regression: `StockReceipt.save(update_fields=[...])` must NOT advance the
    number sequence when ``update_fields`` does not include ``"number"``, even
    if the row's current ``number`` happens to be empty.

    Bug: previously ``save()`` always tried to allocate when ``number`` was
    empty, ignoring ``update_fields``. Because Django's UPDATE was restricted
    to the requested columns, the allocated number was discarded silently
    while the sequence still advanced — observed during a legacy bulk
    re-anchoring path that consumed multiple sequence values per receipt.
    """
    from apps.inventory.models import StockReceiptNumberSequence

    # 1. Create one receipt normally — allocates number, advances seq from 1 -> 2.
    sr = StockReceipt.objects.create(project=project, title="Legacy")
    assert sr.number  # allocated

    # 2. Simulate a legacy / migrated row by clearing `number` directly via
    #    QuerySet.update(), bypassing model save() so no allocation happens.
    StockReceipt.objects.filter(pk=sr.pk).update(number="")
    sr.refresh_from_db()
    assert sr.number == ""

    seq_before = StockReceiptNumberSequence.objects.get(project=project).next_number

    # 3. Save with update_fields not including "number" — must NOT allocate.
    from datetime import date

    sr.document_date = date(2026, 1, 15)
    sr.save(update_fields=["document_date"])

    seq_after = StockReceiptNumberSequence.objects.get(project=project).next_number
    assert seq_after == seq_before, (
        f"Sequence advanced from {seq_before} to {seq_after} despite "
        f"update_fields=['document_date']"
    )

    sr.refresh_from_db()
    assert sr.number == ""  # still empty — no silent allocation lost to UPDATE

    # 4. Full save() (update_fields=None) — must allocate and persist.
    sr.save()
    sr.refresh_from_db()
    assert sr.number  # allocated
    seq_final = StockReceiptNumberSequence.objects.get(project=project).next_number
    assert seq_final == seq_before + 1, (
        f"Full save() should advance sequence by exactly 1; got {seq_final} from {seq_before}"
    )
