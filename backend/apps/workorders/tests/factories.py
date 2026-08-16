from decimal import Decimal

import factory
from django.utils import timezone
from factory.django import DjangoModelFactory

from apps.workorders.models import (
    MaterialIssueNote,
    MaterialIssueNoteLine,
    Operation,
    ProductionReport,
    ProductionReportLine,
    WorkOrder,
    WorkOrderCutPlanLine,
    WorkOrderCutPlanPlacement,
    WorkOrderIssueLine,
    WorkOrderOutputLine,
    WorkOrderStatus,
    WorkOrderTaskLine,
    WorkOrderType,
)
from apps.workorders.services.numbering import allocate_work_order_number


class OperationFactory(DjangoModelFactory):
    class Meta:
        model = Operation

    code = factory.Sequence(lambda n: f"OP-{n:04d}")
    name = factory.LazyAttribute(lambda obj: f"Операція {obj.code}")
    work_order_types = [WorkOrderType.CUTTER.value]


class WorkOrderFactory(DjangoModelFactory):
    class Meta:
        model = WorkOrder
        skip_postgeneration_save = True

    # project, recipient, created_by must be passed in by tests (no SubFactory across apps)
    work_order_type = WorkOrderType.CUTTER
    status = WorkOrderStatus.DRAFT
    work_date = factory.LazyFunction(lambda: timezone.now().date())

    @factory.post_generation
    def allocate_number(obj, create, extracted, **kwargs):  # noqa: N805 — factory_boy post_generation convention uses `obj`, not `self`
        if not create:
            return
        if not obj.number:
            obj.number = allocate_work_order_number(obj.project, obj.work_order_type)
            obj.save(update_fields=["number"])


class WorkOrderTaskLineFactory(DjangoModelFactory):
    class Meta:
        model = WorkOrderTaskLine

    work_order = factory.SubFactory(WorkOrderFactory)
    quantity = 3
    norm_hours_per_unit = factory.Faker("pydecimal", left_digits=2, right_digits=2, positive=True)
    # part, operation — passed in by tests


class WorkOrderIssueLineFactory(DjangoModelFactory):
    class Meta:
        model = WorkOrderIssueLine

    work_order = factory.SubFactory(WorkOrderFactory)
    quantity = 1
    # material_stock_item OR stock_item — passed in by tests


class WorkOrderOutputLineFactory(DjangoModelFactory):
    class Meta:
        model = WorkOrderOutputLine

    work_order = factory.SubFactory(WorkOrderFactory)
    quantity = 3
    # part OR assembly — passed in by tests


class WorkOrderCutPlanLineFactory(DjangoModelFactory):
    class Meta:
        model = WorkOrderCutPlanLine

    work_order = factory.SubFactory(WorkOrderFactory)
    source_length_mm = 6000
    segment_length_mm = 1000
    kerf_mm = Decimal("3.00")
    sort_order = factory.Sequence(lambda n: n)
    # source_material_stock_item, task_line, output_line — passed in by tests


class WorkOrderCutPlanPlacementFactory(DjangoModelFactory):
    class Meta:
        model = WorkOrderCutPlanPlacement

    part_code_snapshot = "P-001"
    part_length_mm = 1000
    is_join_segment = False
    sort_order = factory.Sequence(lambda n: n)
    # cut_plan_line, task_line, output_line, part — passed in by tests


# === Phase 12 factories ===


class MaterialIssueNoteFactory(DjangoModelFactory):
    class Meta:
        model = MaterialIssueNote
        skip_postgeneration_save = True

    # work_order, storekeeper, recipient, created_by — pass-in from tests
    number = factory.Sequence(lambda n: f"НВ-{n:04d}")
    issue_date = factory.LazyFunction(lambda: timezone.now().date())
    status = MaterialIssueNote.Status.DRAFT


class MaterialIssueNoteLineFactory(DjangoModelFactory):
    class Meta:
        model = MaterialIssueNoteLine

    # note, material_stock_item pass-in
    qty_issued = 10
    lot_substituted = False
    substitution_reason = ""


class ProductionReportFactory(DjangoModelFactory):
    class Meta:
        model = ProductionReport
        skip_postgeneration_save = True

    # work_order, created_by — pass-in from tests
    number = factory.Sequence(lambda n: f"ЗВ-{n:04d}")
    shift_date = factory.LazyFunction(lambda: timezone.now().date())
    status = ProductionReport.Status.DRAFT


class ProductionReportLineFactory(DjangoModelFactory):
    class Meta:
        model = ProductionReportLine

    # report, task_line — pass-in
    produced_qty = 5
    hours_spent = Decimal("4.00")
    material_consumed_qty = 10
