"""Invariant tests for cutter_replace_validators.

Mirrors `test_cutter_optimize_invariants.py` structure. Each test exercises
one specific invariant and asserts the appropriate ValidationError key.
"""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.workorders.services.cutter_replace_validators import (
    validate_can_replace,
    validate_replace_payload,
)


@pytest.mark.django_db
def test_can_replace_requires_draft(wo_draft_cutter_ready):
    """Posted WO має raise ValidationError з key='state'."""
    from apps.workorders.models import WorkOrderStatus

    wo_draft_cutter_ready.status = WorkOrderStatus.POSTED
    wo_draft_cutter_ready.save(update_fields=["status"])
    with pytest.raises(ValidationError) as exc:
        validate_can_replace(wo_draft_cutter_ready)
    assert "state" in exc.value.message_dict


@pytest.mark.django_db
def test_can_replace_requires_cutter_kind(wo_draft_cutter_ready):
    """Non-cutter WO має raise ValidationError з key='kind'.

    WorkOrderType enum currently has only CUTTER — we bypass by setting raw value
    (forward-compat placeholder since other types may exist later).
    """
    wo_draft_cutter_ready.work_order_type = "welder"  # not saved; just exercises the guard
    with pytest.raises(ValidationError) as exc:
        validate_can_replace(wo_draft_cutter_ready)
    assert "kind" in exc.value.message_dict


@pytest.mark.django_db
def test_payload_rejects_both_sources(wo_draft_cutter_ready, msi, remnant_msi):
    """CPL з обома source_material_stock_lot_id і source_material_stock_item_id → error."""
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": remnant_msi.id,
                "source_length_mm": 6000,
                "placements": [],
                "remnant_length_mm": 6000,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    with pytest.raises(ValidationError) as exc:
        validate_replace_payload(wo_draft_cutter_ready, payload)
    assert "lines" in exc.value.message_dict


@pytest.mark.django_db
def test_payload_rejects_no_source(wo_draft_cutter_ready):
    """CPL без жодного source → error."""
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": None,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [],
                "remnant_length_mm": 6000,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    with pytest.raises(ValidationError) as exc:
        validate_replace_payload(wo_draft_cutter_ready, payload)
    assert "lines" in exc.value.message_dict


@pytest.mark.django_db
def test_payload_rejects_remnant_and_scrap_both_set(wo_draft_cutter_ready, msi):
    """remnant_length_mm XOR scrap_length_mm (один або жоден)."""
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [],
                "remnant_length_mm": 500,
                "scrap_length_mm": 500,
                "sort_order": 0,
            }
        ],
    }
    with pytest.raises(ValidationError) as exc:
        validate_replace_payload(wo_draft_cutter_ready, payload)
    assert "lines" in exc.value.message_dict


@pytest.mark.django_db
def test_payload_rejects_length_overrun(wo_draft_cutter_ready, msi, part_with_length):
    """Σ placements + N*kerf + remnant + scrap > source_length_mm → error."""
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": None,
                        "part_id": part_with_length.id,
                        "length_mm": 7000,  # >6000
                        "is_join_segment": False,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": None,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    with pytest.raises(ValidationError) as exc:
        validate_replace_payload(wo_draft_cutter_ready, payload)
    assert "lines" in exc.value.message_dict


@pytest.mark.django_db
def test_payload_rejects_join_when_allow_join_false(wo_draft_cutter_ready, msi, part_with_length):
    """allow_join_from_two=False → жодних placements з is_join_segment=True."""
    # Length-balanced: 500 + 3 (kerf) + 5497 (remnant) = 6000
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": None,
                        "part_id": part_with_length.id,
                        "length_mm": 500,
                        "is_join_segment": True,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 5497,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    with pytest.raises(ValidationError) as exc:
        validate_replace_payload(wo_draft_cutter_ready, payload)
    assert any("is_join_segment" in m for m in exc.value.message_dict["lines"])


@pytest.mark.django_db
def test_payload_rejects_join_count_not_two(
    wo_draft_cutter_ready, msi, part_with_length, operation_cut
):
    """Welded join: count(is_join_segment=True grouped by task_line_id) має бути рівно 2 (не 1, не 3+)."""
    wo_draft_cutter_ready.allow_join_from_two = True
    wo_draft_cutter_ready.save(update_fields=["allow_join_from_two"])
    from apps.workorders.models import WorkOrderTaskLine

    tl = WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter_ready,
        part=part_with_length,
        operation=operation_cut,
        quantity=1,
        norm_hours_per_unit=Decimal("1.00"),
    )
    # 1 join segment alone (без пари) — invalid
    # Length-balanced: 500 + 3 (kerf) + 5497 (remnant) = 6000
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": tl.id,
                        "part_id": part_with_length.id,
                        "length_mm": 500,
                        "is_join_segment": True,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 5497,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    with pytest.raises(ValidationError) as exc:
        validate_replace_payload(wo_draft_cutter_ready, payload)
    assert any("Зварене з'єднання" in m for m in exc.value.message_dict["lines"])


@pytest.mark.django_db
def test_payload_rejects_new_join_count_not_two(wo_draft_cutter_ready, msi, part_with_length):
    """Welded join з task_line_id=None — лише 1 segment → error.

    New-join branch (auto-create) must also enforce the «exactly 2 segments» rule —
    grouped by part_id since task_line_id is unavailable yet.
    """
    wo_draft_cutter_ready.allow_join_from_two = True
    wo_draft_cutter_ready.save(update_fields=["allow_join_from_two"])
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": None,
                        "part_id": part_with_length.id,
                        "length_mm": 500,
                        "is_join_segment": True,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 5497,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    with pytest.raises(ValidationError) as exc:
        validate_replace_payload(wo_draft_cutter_ready, payload)
    assert any("нова деталь" in m for m in exc.value.message_dict["lines"])


@pytest.mark.django_db
def test_payload_rejects_part_material_mismatch(wo_draft_cutter_ready, msi):
    """placement.part.material ≠ source.material → error.

    Uses an inline same-project part with a DIFFERENT material so the project guard
    does NOT fire — isolating the material-mismatch guard.
    """
    from apps.bom.models import Part
    from apps.catalog.models import Material

    other_material = Material.objects.create(code="M-OTHER-2", name="M-OTHER-2")
    same_project_other_material_part = Part.objects.create(
        project=wo_draft_cutter_ready.project,
        material=other_material,
        code="P-OM-1",
        name="Same project, other material",
    )
    # Length-balanced: 500 + 3 (kerf) + 5497 (remnant) = 6000
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": None,
                        "part_id": same_project_other_material_part.id,
                        "length_mm": 500,
                        "is_join_segment": False,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 5497,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    with pytest.raises(ValidationError) as exc:
        validate_replace_payload(wo_draft_cutter_ready, payload)
    assert any("part.material" in m for m in exc.value.message_dict["lines"])


@pytest.mark.django_db
def test_payload_accepts_valid(wo_draft_cutter_ready, msi, part_with_length):
    """Sanity: повністю валідний payload не raise."""
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": None,
                        "part_id": part_with_length.id,
                        "length_mm": 1000,
                        "is_join_segment": False,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 4997,  # 6000 - 1000 - 3 (kerf)
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    # No exception
    validate_replace_payload(wo_draft_cutter_ready, payload)


@pytest.mark.django_db
def test_payload_rejects_soft_deleted_lot(wo_draft_cutter_ready, msi, part_with_length):
    """Soft-deleted lot не повинен бути валідним джерелом — навіть якщо id існує."""
    msi.is_deleted = True
    msi.save(update_fields=["is_deleted"])
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [],
                "remnant_length_mm": 6000,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    with pytest.raises(ValidationError) as exc:
        validate_replace_payload(wo_draft_cutter_ready, payload)
    assert any("не знайдено" in m for m in exc.value.message_dict["lines"])
