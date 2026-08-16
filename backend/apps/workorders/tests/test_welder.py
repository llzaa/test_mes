"""Наряд зварювальника (ADR-0007): fill-from-assemblies, видача-деталі, MIN-autofill."""

from __future__ import annotations

from datetime import date

import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Assembly, AssemblyComponent, Part
from apps.inventory.models import StockItem
from apps.workorders.models import (
    Operation,
    WorkOrder,
    WorkOrderIssueLine,
    WorkOrderStatus,
    WorkOrderTaskLine,
    WorkOrderType,
)
from apps.workorders.services.material_issue import create_quick_draft_from_wo
from apps.workorders.services.state import post_work_order
from apps.workorders.services.validators import compute_issue_snapshot
from apps.workorders.services.welder import fill_from_assemblies

pytestmark = pytest.mark.django_db


@pytest.fixture
def operation_weld(db):
    op, _ = Operation.objects.get_or_create(
        code="WELD_STEEL",
        defaults={"name": "Зварювання", "work_order_types": [WorkOrderType.WELDER.value]},
    )
    return op


@pytest.fixture
def welder_wo(project, admin_user):
    return WorkOrder.objects.create(
        project=project,
        number="ОР-W-001",
        work_order_type=WorkOrderType.WELDER,
        status=WorkOrderStatus.DRAFT,
        work_date=date(2026, 5, 1),
        created_by=admin_user,
    )


def _part(project, material, code):
    return Part.objects.create(project=project, material=material, code=code, name=code)


def _avail_piece(project, part, warehouse):
    return StockItem.objects.create(
        project=project,
        item_kind=StockItem.ItemKind.PART,
        part=part,
        warehouse=warehouse,
        origin=StockItem.Origin.ADJUSTMENT,
        status=StockItem.Status.AVAILABLE,
        notes="seed",
    )


def test_welder_wo_lines_clean(welder_wo, assembly, part, operation_weld):
    """Welder: task line = assembly (part заборонена); issue line = part."""
    tl = WorkOrderTaskLine(
        work_order=welder_wo, assembly=assembly, quantity=2, operation=operation_weld
    )
    tl.full_clean()  # не кидає
    bad = WorkOrderTaskLine(work_order=welder_wo, part=part, quantity=1, operation=operation_weld)
    with pytest.raises(ValidationError):
        bad.full_clean()

    il = WorkOrderIssueLine(work_order=welder_wo, part=part, quantity=5)
    il.full_clean()  # не кидає


def test_fill_from_assemblies_creates_task_and_issue(
    welder_wo, project, material, assembly, operation_weld
):
    """Вибір вузла → рядок-завдання (вузол×N) + рядки видачі (деталі×N)."""
    p1 = _part(project, material, "P-A")
    p2 = _part(project, material, "P-B")
    AssemblyComponent.objects.create(
        project=project, parent_assembly=assembly, component_part=p1, quantity=4
    )
    AssemblyComponent.objects.create(
        project=project, parent_assembly=assembly, component_part=p2, quantity=2
    )

    tasks, issues = fill_from_assemblies(wo=welder_wo, assemblies=[(assembly.id, 3)])

    assert len(tasks) == 1
    assert tasks[0].assembly_id == assembly.id
    assert tasks[0].quantity == 3
    issue_by_part = {il.part_id: il.quantity for il in issues}
    assert issue_by_part == {p1.id: 12, p2.id: 6}  # 4×3, 2×3


def test_fill_from_assemblies_groups_shared_parts(welder_wo, project, material, operation_weld):
    """Спільні деталі кількох вузлів — згруповані в одну позицію видачі."""
    a1 = Assembly.objects.create(project=project, code="A-1", name="A1")
    a2 = Assembly.objects.create(project=project, code="A-2", name="A2")
    shared = _part(project, material, "P-SHARED")
    only2 = _part(project, material, "P-ONLY2")
    AssemblyComponent.objects.create(
        project=project, parent_assembly=a1, component_part=shared, quantity=2
    )
    AssemblyComponent.objects.create(
        project=project, parent_assembly=a2, component_part=shared, quantity=3
    )
    AssemblyComponent.objects.create(
        project=project, parent_assembly=a2, component_part=only2, quantity=1
    )

    _tasks, issues = fill_from_assemblies(wo=welder_wo, assemblies=[(a1.id, 2), (a2.id, 1)])

    issue_by_part = {il.part_id: il.quantity for il in issues}
    # shared = 2×2 (a1) + 3×1 (a2) = 7; only2 = 1×1 = 1
    assert issue_by_part == {shared.id: 7, only2.id: 1}


def test_fill_from_assemblies_full_replace(welder_wo, project, material, assembly, operation_weld):
    """Повторний виклик — повна заміна, не дозапис."""
    p1 = _part(project, material, "P-A")
    AssemblyComponent.objects.create(
        project=project, parent_assembly=assembly, component_part=p1, quantity=1
    )

    fill_from_assemblies(wo=welder_wo, assemblies=[(assembly.id, 5)])
    fill_from_assemblies(wo=welder_wo, assemblies=[(assembly.id, 2)])

    assert welder_wo.task_lines.count() == 1
    assert welder_wo.task_lines.get().quantity == 2
    assert welder_wo.issue_lines.count() == 1
    assert welder_wo.issue_lines.get().quantity == 2


def test_fill_from_assemblies_rejects_subassembly_component(
    welder_wo, project, assembly, operation_weld
):
    """Вузол із під-вузлом у складі — 400 (наряд складає лише з деталей)."""
    sub = Assembly.objects.create(project=project, code="A-SUB", name="Sub")
    AssemblyComponent.objects.create(
        project=project, parent_assembly=assembly, component_assembly=sub, quantity=1
    )
    with pytest.raises(ValidationError):
        fill_from_assemblies(wo=welder_wo, assemblies=[(assembly.id, 1)])


def test_welder_issue_deficit_snapshot(welder_wo, project, part, default_warehouse):
    """Видача-деталь: available = к-сть AVAILABLE StockItem(part)."""
    il = WorkOrderIssueLine.objects.create(work_order=welder_wo, part=part, quantity=3)
    snap0 = compute_issue_snapshot(il)
    assert snap0 == {"required": 3, "available": 0, "deficit": 3}

    _avail_piece(project, part, default_warehouse)
    _avail_piece(project, part, default_warehouse)
    snap1 = compute_issue_snapshot(il)
    assert snap1 == {"required": 3, "available": 2, "deficit": 1}


def test_welder_min_autofill_resolves_fifo_pieces(
    welder_wo, project, material, assembly, operation_weld, admin_user, default_warehouse
):
    """MIN-autofill: видача-деталь (part+qty) → FIFO per-piece StockItem (qty=1/рядок)."""
    p1 = _part(project, material, "P-A")
    AssemblyComponent.objects.create(
        project=project, parent_assembly=assembly, component_part=p1, quantity=1
    )
    fill_from_assemblies(wo=welder_wo, assemblies=[(assembly.id, 2)])  # потрібно 2 шт p1

    # 3 наявні штуки (FIFO має взяти 2 найстаріші).
    pieces = [_avail_piece(project, p1, default_warehouse) for _ in range(3)]

    post_work_order(welder_wo, admin_user)
    welder_wo.refresh_from_db()
    assert welder_wo.status == WorkOrderStatus.POSTED

    note = create_quick_draft_from_wo(wo=welder_wo, storekeeper=admin_user)
    lines = list(note.lines.all())
    assert len(lines) == 2
    assert all(ln.qty_issued == 1 and ln.stock_item_id is not None for ln in lines)
    picked = {ln.stock_item_id for ln in lines}
    assert picked == {pieces[0].id, pieces[1].id}  # FIFO: дві найстаріші


def test_welder_min_lines_expose_source_warehouse(
    welder_wo, project, material, assembly, operation_weld, admin_user, default_warehouse
):
    """MIN-рядки welder віддають фактичний склад виданих штук (warehouse_code)."""
    from apps.workorders.api import _serialize_min

    p1 = _part(project, material, "P-A")
    AssemblyComponent.objects.create(
        project=project, parent_assembly=assembly, component_part=p1, quantity=1
    )
    fill_from_assemblies(wo=welder_wo, assemblies=[(assembly.id, 1)])
    _avail_piece(project, p1, default_warehouse)

    post_work_order(welder_wo, admin_user)
    welder_wo.refresh_from_db()
    note = create_quick_draft_from_wo(wo=welder_wo, storekeeper=admin_user)

    data = _serialize_min(note)
    assert data["lines"]
    assert all(ln["warehouse_code"] == default_warehouse.code for ln in data["lines"])
    assert all(ln["warehouse_name"] == default_warehouse.name for ln in data["lines"])
