"""GoodsReceipt post/unpost синхронізує `WorkOrderOutputLine.actual_quantity`.

Це reflects реальний випуск у "Здано" колонці на сторінці WO незалежно від
ручного редагування. Покриває обидва шляхи прив'язки GR↔WO:
- прямий `GoodsReceipt.work_order`
- через `GoodsReceipt.production_report` → `ProductionReport.work_order`
"""

from __future__ import annotations

from datetime import date

import pytest

from apps.bom.models import Assembly, Part, Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.warehouse.services.goods_receipt import (
    GoodsReceiptLineInput,
    create_draft,
    post,
    unpost,
)
from apps.workorders.models import (
    Operation,
    ProductionReport,
    WorkOrder,
    WorkOrderOutputLine,
    WorkOrderStatus,
    WorkOrderType,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def project():
    return Project.objects.create(code="SYNC", name="Sync project")


@pytest.fixture
def admin_user():
    return User.objects.create_superuser(
        tab_no="SYNC-A",
        email="sync@mes.local",
        password="pw",
        last_name="Sync",
    )


@pytest.fixture
def material():
    return Material.objects.create(code="M-SYNC", name="M-SYNC")


@pytest.fixture
def part_a(project, material):
    return Part.objects.create(
        project=project,
        material=material,
        code="P-A",
        name="Part A",
        length_mm=1000,
    )


@pytest.fixture
def part_b(project, material):
    return Part.objects.create(
        project=project,
        material=material,
        code="P-B",
        name="Part B",
        length_mm=2000,
    )


@pytest.fixture
def assembly_a(project):
    return Assembly.objects.create(project=project, code="A-A", name="Asm A")


@pytest.fixture
def cutter_op():
    op, _ = Operation.objects.get_or_create(
        code="SYNC-CUT",
        defaults={"name": "Різання", "work_order_types": ["cutter"]},
    )
    return op


@pytest.fixture
def wo_with_outputs(project, admin_user, part_a, part_b, assembly_a):
    """Posted WO with 3 output lines: part_a×5, part_b×3, assembly_a×2."""
    wo = WorkOrder.objects.create(
        project=project,
        number="SYNC-C-001",
        work_order_type=WorkOrderType.CUTTER,
        status=WorkOrderStatus.POSTED,
        work_date=date(2026, 5, 1),
        created_by=admin_user,
    )
    WorkOrderOutputLine.objects.create(work_order=wo, part=part_a, quantity=5)
    WorkOrderOutputLine.objects.create(work_order=wo, part=part_b, quantity=3)
    WorkOrderOutputLine.objects.create(work_order=wo, assembly=assembly_a, quantity=2)
    return wo


def _make_gr_direct_wo(project, admin_user, wo, lines, destination_warehouse=None):
    return create_draft(
        project=project,
        receipt_date=date(2026, 5, 17),
        storekeeper=admin_user,
        created_by=admin_user,
        lines=lines,
        work_order=wo,
        destination_warehouse=destination_warehouse,
    )


class TestSyncOutputActualOnPost:
    def test_part_receipt_updates_matching_output(
        self, project, admin_user, wo_with_outputs, part_a, default_warehouse
    ):
        gr = _make_gr_direct_wo(
            project,
            admin_user,
            wo_with_outputs,
            [GoodsReceiptLineInput(qty=2, part_id=part_a.id)],
            destination_warehouse=default_warehouse,
        )
        post(receipt=gr, user=admin_user)

        ol = WorkOrderOutputLine.objects.get(work_order=wo_with_outputs, part=part_a)
        assert ol.actual_quantity == 2
        # other outputs untouched
        other = WorkOrderOutputLine.objects.filter(work_order=wo_with_outputs).exclude(part=part_a)
        for o in other:
            assert o.actual_quantity is None

    def test_multiple_lines_each_part_sync_independently(
        self, project, admin_user, wo_with_outputs, part_a, part_b, default_warehouse
    ):
        gr = _make_gr_direct_wo(
            project,
            admin_user,
            wo_with_outputs,
            [
                GoodsReceiptLineInput(qty=3, part_id=part_a.id),
                GoodsReceiptLineInput(qty=2, part_id=part_b.id),
            ],
            destination_warehouse=default_warehouse,
        )
        post(receipt=gr, user=admin_user)

        a = WorkOrderOutputLine.objects.get(work_order=wo_with_outputs, part=part_a)
        b = WorkOrderOutputLine.objects.get(work_order=wo_with_outputs, part=part_b)
        assert a.actual_quantity == 3
        assert b.actual_quantity == 2

    def test_assembly_receipt_updates_assembly_output(
        self, project, admin_user, wo_with_outputs, assembly_a, default_warehouse
    ):
        gr = _make_gr_direct_wo(
            project,
            admin_user,
            wo_with_outputs,
            [GoodsReceiptLineInput(qty=1, assembly_id=assembly_a.id)],
            destination_warehouse=default_warehouse,
        )
        post(receipt=gr, user=admin_user)

        ol = WorkOrderOutputLine.objects.get(work_order=wo_with_outputs, assembly=assembly_a)
        assert ol.actual_quantity == 1

    def test_two_posts_accumulate_actual(
        self, project, admin_user, wo_with_outputs, part_a, default_warehouse
    ):
        gr1 = _make_gr_direct_wo(
            project,
            admin_user,
            wo_with_outputs,
            [GoodsReceiptLineInput(qty=2, part_id=part_a.id)],
            destination_warehouse=default_warehouse,
        )
        post(receipt=gr1, user=admin_user)
        gr2 = _make_gr_direct_wo(
            project,
            admin_user,
            wo_with_outputs,
            [GoodsReceiptLineInput(qty=3, part_id=part_a.id)],
            destination_warehouse=default_warehouse,
        )
        post(receipt=gr2, user=admin_user)

        ol = WorkOrderOutputLine.objects.get(work_order=wo_with_outputs, part=part_a)
        assert ol.actual_quantity == 5  # 2 + 3

    def test_part_without_matching_output_silently_skipped(
        self, project, admin_user, wo_with_outputs, material, default_warehouse
    ):
        # Part of same project but not in WO output_lines
        orphan = Part.objects.create(
            project=project, material=material, code="P-ORPH", name="orphan"
        )
        gr = _make_gr_direct_wo(
            project,
            admin_user,
            wo_with_outputs,
            [GoodsReceiptLineInput(qty=1, part_id=orphan.id)],
            destination_warehouse=default_warehouse,
        )
        # Should not raise
        post(receipt=gr, user=admin_user)

    def test_standalone_gr_no_wo_is_noop(self, project, admin_user, material, default_warehouse):
        # GR без WO та без PR
        gr = create_draft(
            project=project,
            receipt_date=date(2026, 5, 17),
            storekeeper=admin_user,
            created_by=admin_user,
            lines=[GoodsReceiptLineInput(qty=1, material_id=material.id, length_mm=6000)],
            destination_warehouse=default_warehouse,
        )
        # Should not raise
        post(receipt=gr, user=admin_user)


class TestSyncOutputActualOnUnpost:
    def test_unpost_reverses_actual_back_to_none(
        self, project, admin_user, wo_with_outputs, part_a, default_warehouse
    ):
        gr = _make_gr_direct_wo(
            project,
            admin_user,
            wo_with_outputs,
            [GoodsReceiptLineInput(qty=2, part_id=part_a.id)],
            destination_warehouse=default_warehouse,
        )
        gr = post(receipt=gr, user=admin_user)
        unpost(receipt=gr, user=admin_user)

        ol = WorkOrderOutputLine.objects.get(work_order=wo_with_outputs, part=part_a)
        assert ol.actual_quantity is None  # 0 normalized to None

    def test_unpost_assembly_reverses_actual(
        self, project, admin_user, wo_with_outputs, assembly_a, default_warehouse
    ):
        """Регресія: assembly-рядок раніше блокувався на unpost, тож -1 шлях
        output-sync для вузла ніколи не виконувався. Тепер +1/-1 симетричні.
        (assembly_a без BOM-складових → cascade порожній, ізолює output-sync.)"""
        gr = _make_gr_direct_wo(
            project,
            admin_user,
            wo_with_outputs,
            [GoodsReceiptLineInput(qty=1, assembly_id=assembly_a.id)],
            destination_warehouse=default_warehouse,
        )
        gr = post(receipt=gr, user=admin_user)
        ol = WorkOrderOutputLine.objects.get(work_order=wo_with_outputs, assembly=assembly_a)
        assert ol.actual_quantity == 1

        unpost(receipt=gr, user=admin_user)
        ol.refresh_from_db()
        assert ol.actual_quantity is None

    def test_unpost_with_two_grs_leaves_remaining(
        self, project, admin_user, wo_with_outputs, part_a, default_warehouse
    ):
        gr1 = _make_gr_direct_wo(
            project,
            admin_user,
            wo_with_outputs,
            [GoodsReceiptLineInput(qty=2, part_id=part_a.id)],
            destination_warehouse=default_warehouse,
        )
        gr1 = post(receipt=gr1, user=admin_user)
        gr2 = _make_gr_direct_wo(
            project,
            admin_user,
            wo_with_outputs,
            [GoodsReceiptLineInput(qty=3, part_id=part_a.id)],
            destination_warehouse=default_warehouse,
        )
        post(receipt=gr2, user=admin_user)
        # Unpost first GR
        unpost(receipt=gr1, user=admin_user)

        ol = WorkOrderOutputLine.objects.get(work_order=wo_with_outputs, part=part_a)
        assert ol.actual_quantity == 3  # 5 - 2


class TestSyncViaProductionReport:
    def test_gr_linked_via_production_report_syncs_pr_wo(
        self, project, admin_user, wo_with_outputs, part_a, cutter_op, default_warehouse
    ):
        from apps.workorders.models import WorkOrderTaskLine

        # Add a task line so PR can reference task_line_id (PR lines are
        # task-line-keyed in this codebase; output-sync is part-keyed and
        # works without PR lines too).
        task_line = WorkOrderTaskLine.objects.create(
            work_order=wo_with_outputs,
            part=part_a,
            operation=cutter_op,
            quantity=5,
        )

        pr = ProductionReport.objects.create(
            number="ЗВ-SYNC-001",
            project=wo_with_outputs.project,
            work_order=wo_with_outputs,
            shift_date=date(2026, 5, 17),
            created_by=admin_user,
            status="draft",
        )
        # Note: PR-driven sync uses GR.production_report FK; the GR's own
        # work_order need not be set.
        gr = create_draft(
            project=project,
            receipt_date=date(2026, 5, 17),
            storekeeper=admin_user,
            created_by=admin_user,
            lines=[GoodsReceiptLineInput(qty=4, part_id=part_a.id)],
            destination_warehouse=default_warehouse,
        )
        gr.production_report = pr
        gr.save(update_fields=["production_report"])

        post(receipt=gr, user=admin_user)
        ol = WorkOrderOutputLine.objects.get(work_order=wo_with_outputs, part=part_a)
        assert ol.actual_quantity == 4

        # Anchor the unused task_line for the linter.
        assert task_line.pk is not None
