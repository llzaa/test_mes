from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction as db_transaction
from django.db.utils import IntegrityError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Query, Router, Schema
from ninja.errors import HttpError

from apps.bom.models import Project
from apps.common.exception_handlers import map_validation_error_to_http
from apps.core.models import User
from apps.core.permissions import require_admin
from apps.workorders.models import (
    MaterialIssueNote,
    MaterialIssueNoteLine,
    Operation,
    ProductionReport,
    WorkOrder,
    WorkOrderCutPlanLine,
    WorkOrderCutPlanPlacement,
    WorkOrderIssueLine,
    WorkOrderOutputLine,
    WorkOrderStatus,
    WorkOrderTaskLine,
)
from apps.workorders.schemas import (
    CutPlanLineOut,
    CutPlanPlacementOut,
    CutPlanReplaceIn,
    CutPlanReplaceResult,
    DeleteBlocker,
    DeletePreflightOut,
    FillFromAssembliesIn,
    FillFromAssembliesOut,
    IssueLineOut,
    IssueLineUpdate,
    OperationCreate,
    OperationOut,
    OperationUpdate,
    OutputLineCreate,
    OutputLineOut,
    OutputLineUpdate,
    PaginatedWorkOrders,
    PostIn,
    TaskLineBulkFromMaterialIn,
    TaskLineBulkFromMaterialOut,
    TaskLineCreate,
    TaskLineOut,
    TaskLineUpdate,
    UnpostIn,
    WorkOrderCreate,
    WorkOrderOut,
    WorkOrderUpdate,
)
from apps.workorders.schemas.material_issue import (
    MaterialIssueOut,
    MaterialIssueUpdateIn,
)
from apps.workorders.schemas.production_report import (
    ProductionReportOut,
    ProductionReportUpdateIn,
)
from apps.workorders.schemas.storekeeping import PendingWOOut
from apps.workorders.services.material_issue import MaterialIssueLineInput
from apps.workorders.services.material_issue import (
    create_empty_draft as min_create_empty_draft,
)
from apps.workorders.services.material_issue import (
    create_quick_draft_from_wo as min_create_quick_from_wo,
)
from apps.workorders.services.material_issue import (
    delete_draft as min_delete_draft,
)
from apps.workorders.services.material_issue import (
    post as min_post,
)
from apps.workorders.services.material_issue import (
    unpost as min_unpost,
)
from apps.workorders.services.material_issue import (
    update_draft as min_update_draft,
)
from apps.workorders.services.numbering import allocate_work_order_number
from apps.workorders.services.operations import (
    create_operation,
    delete_operation,
    update_operation,
)
from apps.workorders.services.production_report import (
    ProductionReportLineInput,
)
from apps.workorders.services.production_report import (
    create_empty_draft as report_create_empty_draft,
)
from apps.workorders.services.production_report import (
    create_quick_draft_from_wo as report_create_quick_from_wo,
)
from apps.workorders.services.production_report import (
    delete_draft as report_delete_draft,
)
from apps.workorders.services.production_report import (
    post as report_post,
)
from apps.workorders.services.production_report import (
    unpost as report_unpost,
)
from apps.workorders.services.production_report import (
    update_draft as report_update_draft,
)
from apps.workorders.services.state import (
    find_delete_blockers,
)
from apps.workorders.services.state import (
    post_work_order as post_work_order_service,
)
from apps.workorders.services.state import (
    unpost_work_order as unpost_work_order_service,
)

router = Router(tags=["workorders"])


def _assert_draft(wo: WorkOrder) -> None:
    if wo.status != WorkOrderStatus.DRAFT:
        raise HttpError(
            409,
            f"Неможливо редагувати наряд на роботу порізки довгомірів у стані '{wo.get_status_display()}'.",
        )


def _assert_cutter_kind(wo: WorkOrder) -> None:
    from apps.workorders.models import WorkOrderType

    if wo.work_order_type != WorkOrderType.CUTTER:
        raise HttpError(409, "Оптимізація доступна лише для нарядів на роботу порізки довгомірів.")


def _assert_welder_kind(wo: WorkOrder) -> None:
    from apps.workorders.models import WorkOrderType

    if wo.work_order_type != WorkOrderType.WELDER:
        raise HttpError(409, "Заповнення з вузлів доступне лише для нарядів зварювальника.")


# `work_order_id` — крос-проєктний FK-конфлікт (AGENTS.md: cross-project FK → 409).
_WO_STATE_CONFLICT_KEYS = {
    "status",
    "deficits",
    "conflicts",
    "blockers",
    "insufficient_lots",
    "work_order_id",
}


def _commit_actual_in_posted(line, data: dict) -> None:
    """Apply actual_quantity + audit-reason on a POSTED-state line.

    Reason → django-simple-history `_change_reason` (varchar(100)).
    Notes стають user-only (audit живе у history табл.).
    """
    if "actual_quantity" not in data:
        raise DjangoValidationError(
            {"actual_quantity": ["Обов'язкове поле при редагуванні у POSTED."]}
        )
    reason = (data.get("reason") or "").strip()
    if not reason:
        raise DjangoValidationError(
            {"reason": ["Обов'язкове поле при редагуванні фактичної кількості."]}
        )
    line.actual_quantity = data["actual_quantity"]
    line._change_reason = reason[:100]
    line.save(update_fields=["actual_quantity"])


def _reject_plan_edit_in_posted(data: dict, plan_keys: set[str]) -> None:
    plan_in_payload = set(data) & plan_keys
    if plan_in_payload:
        raise DjangoValidationError(
            {
                "status": [
                    f"Поля {sorted(plan_in_payload)} заблоковані: наряд на роботу порізки довгомірів у POSTED."
                ]
            }
        )


def _reject_actual_edit_in_draft(data: dict) -> None:
    if "actual_quantity" in data or "reason" in data:
        raise DjangoValidationError(
            {
                "status": [
                    "actual_quantity/reason редагуються лише у POSTED наряді на роботу порізки довгомірів."
                ]
            }
        )


def _map_validation_error_to_http(exc: DjangoValidationError) -> HttpError:
    """Map ValidationError.message_dict to correct HTTP code based on keys.

    Thin wrapper that calls the shared helper with workorders' conflict keys.
    """
    return map_validation_error_to_http(exc, conflict_keys=_WO_STATE_CONFLICT_KEYS)


# ============ WorkOrder CRUD ============


@router.post("/work-orders", response=WorkOrderOut)
def create_work_order(request, payload: WorkOrderCreate):
    with db_transaction.atomic():
        project = get_object_or_404(Project, pk=payload.project_id)
        number = allocate_work_order_number(project, payload.work_order_type)
        wo = WorkOrder(
            project=project,
            number=number,
            work_order_type=payload.work_order_type,
            status=WorkOrderStatus.DRAFT,
            work_date=payload.work_date,
            kerf_mm=payload.kerf_mm,
            remnant_threshold_mm=payload.remnant_threshold_mm,
            allow_join_from_two=payload.allow_join_from_two,
            notes=payload.notes,
            created_by=request.user,
        )
        wo.full_clean()
        wo.save()
    return wo


@router.get("/work-orders", response=PaginatedWorkOrders)
def list_work_orders(
    request,
    project_id: int | None = None,
    work_order_type: str | None = None,
    status: str | None = None,
    limit: int = Query(50, le=500),
    offset: int = 0,
):
    qs = WorkOrder.objects.select_related("project", "created_by")
    if project_id is not None:
        qs = qs.filter(project_id=project_id)
    if work_order_type is not None:
        qs = qs.filter(work_order_type=work_order_type)
    if status is not None:
        qs = qs.filter(status=status)
    total = qs.count()
    items = list(qs[offset : offset + limit])
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/work-orders/{work_order_id}", response=WorkOrderOut)
def get_work_order(request, work_order_id: int):
    return get_object_or_404(WorkOrder, pk=work_order_id)


@router.put("/work-orders/{work_order_id}", response=WorkOrderOut)
def update_work_order(request, work_order_id: int, payload: WorkOrderUpdate):
    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    _assert_draft(wo)
    data = payload.dict(exclude_unset=True)
    for field, value in data.items():
        setattr(wo, field, value)
    wo.full_clean()
    wo.save()
    return wo


@router.delete("/work-orders/{work_order_id}", response={204: None, 409: dict})
def delete_work_order(request, work_order_id: int):
    """Видалити DRAFT WO разом з task_lines / issue_lines / output_lines / cut plan.

    Блокують лише субординатні документи (MIN / PR / GR) — це окремі business
    documents. Внутрішня структура WO (завдання, план розкрою, placements)
    видаляється атомарно: спочатку placements (через PROTECT-FK на task_line),
    потім CASCADE прибирає решту через ``WorkOrder.delete()``.
    """
    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    _assert_draft(wo)
    with db_transaction.atomic():
        wo = WorkOrder.objects.select_for_update().get(pk=wo.pk)
        _assert_draft(wo)  # re-assert under lock
        blockers = find_delete_blockers(wo)
        if blockers:
            return 409, {
                "errors": {
                    "non_field_errors": [
                        "Не можна видалити наряд на роботу порізки довгомірів: є дочірні документи."
                    ]
                },
                "blockers": blockers,
            }
        # Manual teardown order — PROTECT FKs у внутрішньому графі (placement
        # → task_line / cut_plan_line; cut_plan_line → task_line) ламають
        # одноразовий wo.delete() CASCADE. Видаляємо bottom-up.
        WorkOrderCutPlanPlacement.objects.filter(cut_plan_line__work_order=wo).delete()
        WorkOrderCutPlanLine.objects.filter(work_order=wo).delete()
        WorkOrderTaskLine.objects.filter(work_order=wo).delete()
        wo.delete()  # CASCADE прибирає issue_lines, output_lines
    return 204, None


@router.get("/work-orders/{work_order_id}/delete-preflight/", response=DeletePreflightOut)
def delete_preflight(request, work_order_id: int) -> DeletePreflightOut:
    """Read-only pre-flight check: returns whether a DRAFT WO can be deleted and what blocks it."""
    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    if wo.status != WorkOrderStatus.DRAFT:
        return DeletePreflightOut(
            can_delete=False,
            blockers=[
                DeleteBlocker(
                    type="status",
                    label=f"Статус: {wo.get_status_display()}",
                    count=1,
                )
            ],
        )
    blockers_raw = find_delete_blockers(wo)
    blockers = [DeleteBlocker(**b) for b in blockers_raw]
    return DeletePreflightOut(can_delete=len(blockers) == 0, blockers=blockers)


# ============ State transitions ============


@router.post("/work-orders/{work_order_id}/optimize")
def optimize_work_order_endpoint(request, work_order_id: int):
    from apps.workorders.services.cutter import optimize as optimize_service

    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    _assert_cutter_kind(wo)
    _assert_draft(wo)
    try:
        return optimize_service(wo, user=request.user)
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc


@router.post("/work-orders/{work_order_id}/cut-plan/replace", response=CutPlanReplaceResult)
def replace_cut_plan_endpoint(request, work_order_id: int, payload: CutPlanReplaceIn):
    """Atomic replace WO's cut plan з user-supplied payload. Wipe-and-replace.

    State/kind guards return 409 via `_assert_*` helpers. Payload-level
    `ValidationError` raised inside the service falls through to the global
    `handle_django_validation_error` handler → 400 з `{"errors": {...}}`.
    """
    from apps.workorders.services.cutter_replace import replace_cut_plan as replace_service

    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    _assert_cutter_kind(wo)
    _assert_draft(wo)
    return replace_service(
        wo,
        user=request.user,
        payload=payload.dict(),
    )


@router.get("/work-orders/{work_order_id}/cut-plan/sources", response=list[dict])
def list_cut_plan_sources(request, work_order_id: int):
    """Picker options для «Додати джерело» у cut-plan editor.

    Returns flat list of (kind, source_id, material, length_mm, available) для
    всіх материалів, які фігурують у task_lines цього WO. Доступне у DRAFT only —
    у POSTED edit заблокований (та й picker не рендериться).
    """
    from apps.inventory.models import MaterialStockItem, MaterialStockLot

    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    _assert_cutter_kind(wo)
    material_ids = set(
        WorkOrderTaskLine.objects.filter(work_order=wo)
        .values_list("part__material_id", flat=True)
        .exclude(part__material_id__isnull=True)
    )
    if not material_ids:
        return []
    lots = (
        MaterialStockLot.objects.filter(
            project=wo.project,
            material_id__in=material_ids,
            is_deleted=False,
            quantity__gt=0,
        )
        .select_related("material")
        .order_by("material__code", "length_mm", "id")
    )
    msis = (
        MaterialStockItem.objects.filter(
            project=wo.project,
            material_id__in=material_ids,
            status=MaterialStockItem.Status.AVAILABLE,
            is_deleted=False,
        )
        .select_related("material")
        .order_by("material__code", "length_mm", "id")
    )
    out: list[dict] = []
    for lot in lots:
        if lot.length_mm is None:
            continue
        out.append(
            {
                "kind": "lot",
                "source_id": lot.id,
                "material_id": lot.material_id,
                "material_code": lot.material.code,
                "material_name": lot.material.name,
                "length_mm": lot.length_mm,
                "available": lot.quantity,
            }
        )
    for msi in msis:
        out.append(
            {
                "kind": "msi",
                "source_id": msi.id,
                "material_id": msi.material_id,
                "material_code": msi.material.code,
                "material_name": msi.material.name,
                "length_mm": msi.length_mm,
                "available": 1,
            }
        )
    return out


@router.post("/work-orders/{work_order_id}/post", response=WorkOrderOut)
def post_work_order_endpoint(request, work_order_id: int, payload: PostIn | None = None):
    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    allow_deviation = payload.allow_deviation if payload else False
    deviation_reason = payload.deviation_reason if payload else ""
    try:
        wo = post_work_order_service(
            wo,
            user=request.user,
            allow_deviation=allow_deviation,
            deviation_reason=deviation_reason,
        )
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return wo


@router.post("/work-orders/{work_order_id}/unpost", response=WorkOrderOut)
def unpost_work_order_endpoint(request, work_order_id: int, payload: UnpostIn):
    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    try:
        wo = unpost_work_order_service(wo, user=request.user, reason=payload.reason)
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return wo


# ============ Catalogs (read-only) ============


def _operation_to_out(op: Operation) -> dict:
    return {
        "id": op.id,
        "code": op.code,
        "name": op.name,
        "work_order_types": list(op.work_order_types or []),
        "is_active": op.is_active,
    }


@router.get("/operations", response=list[OperationOut])
def list_operations(request, include_inactive: bool = False):
    qs = Operation.objects.all() if include_inactive else Operation.objects.filter(is_active=True)
    return [_operation_to_out(op) for op in qs.order_by("code")]


@router.post("/operations", response={200: OperationOut, 400: dict, 409: dict})
def create_operation_endpoint(request, payload: OperationCreate):
    require_admin(request.user)
    try:
        op = create_operation(
            code=payload.code,
            name=payload.name,
            work_order_types=payload.work_order_types,
        )
    except DjangoValidationError as exc:
        return 400, {
            "errors": getattr(exc, "message_dict", {"non_field_errors": list(exc.messages)})
        }
    except IntegrityError:
        return 409, {"errors": {"code": ["Операція з таким кодом вже існує"]}}
    return 200, _operation_to_out(op)


@router.patch("/operations/{operation_id}", response={200: OperationOut, 400: dict, 409: dict})
def update_operation_endpoint(request, operation_id: int, payload: OperationUpdate):
    require_admin(request.user)
    op = get_object_or_404(Operation, pk=operation_id)
    fields = payload.dict(exclude_unset=True)
    try:
        update_operation(op, fields=fields)
    except DjangoValidationError as exc:
        return 400, {
            "errors": getattr(exc, "message_dict", {"non_field_errors": list(exc.messages)})
        }
    except IntegrityError:
        return 409, {"errors": {"code": ["Операція з таким кодом вже існує"]}}
    return 200, _operation_to_out(op)


@router.delete("/operations/{operation_id}", response={204: None, 409: dict})
def delete_operation_endpoint(request, operation_id: int):
    require_admin(request.user)
    op = get_object_or_404(Operation, pk=operation_id)
    try:
        delete_operation(op)
    except DjangoValidationError as exc:
        return 409, {
            "errors": getattr(exc, "message_dict", {"non_field_errors": list(exc.messages)})
        }
    return 204, None


# ============ TaskLine ============


@router.get("/work-orders/{work_order_id}/task-lines", response=list[TaskLineOut])
def list_task_lines(request, work_order_id: int):
    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    return list(
        wo.task_lines.select_related(
            "operation",
            "part__drawing_sheet__file",
            "assembly",
        ).all()
    )


@router.post("/work-orders/{work_order_id}/task-lines", response=TaskLineOut)
def create_task_line(request, work_order_id: int, payload: TaskLineCreate):
    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    _assert_draft(wo)
    try:
        line = WorkOrderTaskLine(
            work_order=wo,
            part_id=payload.part_id,
            assembly_id=payload.assembly_id,
            quantity=payload.quantity,
            operation=get_object_or_404(Operation, pk=payload.operation_id),
            norm_hours_per_unit=payload.norm_hours_per_unit,
            store_transfer_quantity=payload.store_transfer_quantity,
            notes=payload.notes,
        )
        line.full_clean()
        line.save()
    except DjangoValidationError as exc:
        # 400: full_clean() errors default to value-level business validation.
        # Reserve 409 for explicit state guards (see _assert_draft) and unique-constraint paths.
        raise HttpError(
            400,
            str(exc.message_dict) if hasattr(exc, "message_dict") else str(exc),
        ) from exc
    return WorkOrderTaskLine.objects.select_related("part").get(pk=line.pk)


@router.post(
    "/work-orders/{work_order_id}/task-lines/bulk-from-material",
    response=TaskLineBulkFromMaterialOut,
)
def bulk_create_task_lines_from_material(
    request, work_order_id: int, payload: TaskLineBulkFromMaterialIn
):
    """Заповнити task lines усіма деталями з обраного матеріалу.

    Frontend = source-of-truth для preview (deficit-driven qty); endpoint валідує
    Part/material приналежність і пропускає Parts, які вже у task_lines цього WO.
    Все в одній транзакції (`db_transaction.atomic`); часткові коміти неможливі.
    """
    from apps.bom.models import Part

    with db_transaction.atomic():
        wo = get_object_or_404(WorkOrder.objects.select_for_update(), pk=work_order_id)
        _assert_draft(wo)

        op = (
            Operation.objects.filter(
                is_active=True,
                work_order_types__contains=[wo.work_order_type],
            )
            .order_by("id")
            .first()
        )
        if op is None:
            raise HttpError(400, "Нема активної операції для цього типу наряду.")

        requested_ids = [pq.part_id for pq in payload.part_quantities]
        valid_parts = {
            p.id: p
            for p in Part.objects.filter(
                id__in=requested_ids,
                project_id=wo.project_id,
                material_id=payload.material_id,
            )
        }
        invalid = [pid for pid in requested_ids if pid not in valid_parts]
        if invalid:
            raise HttpError(
                400,
                f"Деталі {invalid} не належать проекту або не відповідають вибраному матеріалу.",
            )

        existing_part_ids = set(
            wo.task_lines.filter(part_id__in=requested_ids).values_list("part_id", flat=True)
        )

        created_ids: list[int] = []
        skipped: list[int] = []
        for pq in payload.part_quantities:
            if pq.part_id in existing_part_ids:
                skipped.append(pq.part_id)
                continue
            line = WorkOrderTaskLine(
                work_order=wo,
                part_id=pq.part_id,
                assembly_id=None,
                quantity=pq.quantity,
                operation=op,
                norm_hours_per_unit=None,
                store_transfer_quantity=None,
                notes="",
            )
            try:
                line.full_clean()
            except DjangoValidationError as exc:
                raise HttpError(
                    400,
                    str(exc.message_dict) if hasattr(exc, "message_dict") else str(exc),
                ) from exc
            line.save()
            created_ids.append(line.pk)

    created_lines = list(
        WorkOrderTaskLine.objects.select_related(
            "part__drawing_sheet__file",
            "assembly",
        )
        .filter(pk__in=created_ids)
        .order_by("id")
    )
    return {"created": created_lines, "skipped_part_ids": skipped}


@router.post(
    "/work-orders/{work_order_id}/fill-from-assemblies",
    response=FillFromAssembliesOut,
)
def fill_from_assemblies_endpoint(request, work_order_id: int, payload: FillFromAssembliesIn):
    """«Заповнити з вузлів» для наряду зварювальника (full-replace).

    Перебудовує завдання (по 1 рядку на вузол) + видачу (деталі з BOM,
    згруповані по спільних деталях). State/kind guards → 409; payload-проблеми
    (вузол не з проєкту, під-вузол у складі, нема операції) → 400.
    """
    from apps.workorders.services.welder import fill_from_assemblies

    require_admin(request.user)
    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    _assert_welder_kind(wo)
    _assert_draft(wo)
    try:
        task_lines, issue_lines = fill_from_assemblies(
            wo=wo,
            assemblies=[(a.assembly_id, a.quantity) for a in payload.assemblies],
        )
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc

    task_lines = list(
        WorkOrderTaskLine.objects.select_related("assembly", "part")
        .filter(pk__in=[tl.pk for tl in task_lines])
        .order_by("id")
    )
    issue_lines = list(
        WorkOrderIssueLine.objects.select_related("part")
        .filter(pk__in=[il.pk for il in issue_lines])
        .order_by("id")
    )
    return {"task_lines": task_lines, "issue_lines": issue_lines}


@router.patch("/task-lines/{line_id}", response=TaskLineOut)
def update_task_line(request, line_id: int, payload: TaskLineUpdate):
    line = get_object_or_404(WorkOrderTaskLine, pk=line_id)
    _assert_draft(line.work_order)
    try:
        data = payload.dict(exclude_unset=True)
        if "part_id" in data:
            line.part_id = data["part_id"]
        if "assembly_id" in data:
            line.assembly_id = data["assembly_id"]
        if "operation_id" in data and data["operation_id"] is not None:
            line.operation = get_object_or_404(Operation, pk=data["operation_id"])
        for f in ("quantity", "norm_hours_per_unit", "store_transfer_quantity", "notes"):
            if f in data and data[f] is not None:
                setattr(line, f, data[f])
        line.full_clean()
        line.save()
    except DjangoValidationError as exc:
        # 400: full_clean() errors default to value-level business validation.
        # Reserve 409 for explicit state guards (see _assert_draft) and unique-constraint paths.
        raise HttpError(
            400,
            str(exc.message_dict) if hasattr(exc, "message_dict") else str(exc),
        ) from exc
    return WorkOrderTaskLine.objects.select_related("part").get(pk=line.pk)


@router.delete("/task-lines/{line_id}", response={204: None})
def delete_task_line(request, line_id: int):
    """Видалити task line з DRAFT WO разом з cut-plan rows які на неї посилаються.

    Cut plan — це поточна optimizer-proposal у DRAFT-стані; видалення task line
    логічно мусить очистити пов'язані cut_plan_lines + placements (інакше
    PROTECT FK блокує). Re-optimize створить новий план з решти tasks.
    """
    with db_transaction.atomic():
        line = get_object_or_404(WorkOrderTaskLine, pk=line_id)
        _assert_draft(line.work_order)
        # 1. Placements з прямим FK на task_line (можуть лежати у інших
        #    cut_plan_lines через join-from-two scenario).
        WorkOrderCutPlanPlacement.objects.filter(task_line=line).delete()
        # 2. Cut plan lines з task_line=line — CASCADE прибирає решту їх placements.
        WorkOrderCutPlanLine.objects.filter(task_line=line).delete()
        # 3. Тепер task_line безпечно видалити.
        line.delete()
    return 204, None


# ============ IssueLine ============


@router.get("/work-orders/{work_order_id}/issue-lines", response=list[IssueLineOut])
def list_issue_lines(request, work_order_id: int):
    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    return list(
        wo.issue_lines.select_related(
            "material_stock_lot__material__default_unit",
            "material_stock_item__material__default_unit",
            "stock_item__part",
            "stock_item__assembly",
            "part",
        ).all()
    )


_ISSUE_LINE_PLAN_FIELDS = {"quantity", "notes"}


@router.patch("/issue-lines/{line_id}", response=IssueLineOut)
def update_issue_line(request, line_id: int, payload: IssueLineUpdate):
    """State-aware PATCH:

    - DRAFT WO: edit `quantity`, `notes`.
    - POSTED WO: edit `actual_quantity` (+ required `reason` → audit history).
    """
    line = get_object_or_404(WorkOrderIssueLine, pk=line_id)
    data = payload.dict(exclude_unset=True)

    try:
        if line.work_order.status == WorkOrderStatus.POSTED:
            _reject_plan_edit_in_posted(data, _ISSUE_LINE_PLAN_FIELDS)
            _commit_actual_in_posted(line, data)
        else:
            _reject_actual_edit_in_draft(data)
            for f in _ISSUE_LINE_PLAN_FIELDS:
                if f in data and data[f] is not None:
                    setattr(line, f, data[f])
            line.full_clean()
            line.save()
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return WorkOrderIssueLine.objects.select_related(
        "material_stock_lot__material__default_unit",
        "material_stock_item__material__default_unit",
        "stock_item",
    ).get(pk=line.pk)


# ============ OutputLine ============


@router.get("/work-orders/{work_order_id}/output-lines", response=list[OutputLineOut])
def list_output_lines(request, work_order_id: int):
    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    return list(
        wo.output_lines.select_related(
            "part__drawing_sheet__file",
            "assembly",
            "storekeeper",
        ).all()
    )


@router.post("/work-orders/{work_order_id}/output-lines", response=OutputLineOut)
def create_output_line(request, work_order_id: int, payload: OutputLineCreate):
    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    _assert_draft(wo)
    try:
        storekeeper = (
            get_object_or_404(User, pk=payload.storekeeper_id) if payload.storekeeper_id else None
        )
        line = WorkOrderOutputLine(
            work_order=wo,
            part_id=payload.part_id,
            assembly_id=payload.assembly_id,
            quantity=payload.quantity,
            storekeeper=storekeeper,
            notes=payload.notes,
        )
        line.full_clean()
        line.save()
    except DjangoValidationError as exc:
        # 400: full_clean() errors default to value-level business validation.
        # Reserve 409 for explicit state guards (see _assert_draft) and unique-constraint paths.
        raise HttpError(
            400,
            str(exc.message_dict) if hasattr(exc, "message_dict") else str(exc),
        ) from exc
    return WorkOrderOutputLine.objects.select_related(
        "part__drawing_sheet__file", "assembly", "storekeeper"
    ).get(pk=line.pk)


_OUTPUT_LINE_PLAN_FIELDS = {"part_id", "assembly_id", "storekeeper_id", "quantity", "notes"}


@router.patch("/output-lines/{line_id}", response=OutputLineOut)
def update_output_line(request, line_id: int, payload: OutputLineUpdate):
    """State-aware PATCH:

    - DRAFT WO: edit plan fields (part_id/assembly_id/storekeeper_id/quantity/notes).
    - POSTED WO: edit `actual_quantity` (+ required `reason` → audit history).
    """
    line = get_object_or_404(WorkOrderOutputLine, pk=line_id)
    data = payload.dict(exclude_unset=True)

    try:
        if line.work_order.status == WorkOrderStatus.POSTED:
            _reject_plan_edit_in_posted(data, _OUTPUT_LINE_PLAN_FIELDS)
            _commit_actual_in_posted(line, data)
        else:
            _reject_actual_edit_in_draft(data)
            # FK clears explicit (None is meaningful) — обробляються окремо від
            # plain scalars де None означає "не передано".
            if "part_id" in data:
                line.part_id = data["part_id"]
            if "assembly_id" in data:
                line.assembly_id = data["assembly_id"]
            if "storekeeper_id" in data:
                line.storekeeper_id = data["storekeeper_id"]
            for f in ("quantity", "notes"):
                if f in data and data[f] is not None:
                    setattr(line, f, data[f])
            line.full_clean()
            line.save()
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return WorkOrderOutputLine.objects.select_related(
        "part__drawing_sheet__file", "assembly", "storekeeper"
    ).get(pk=line.pk)


# ============ Cut plan (read-only) ============


@router.get("/work-orders/{work_order_id}/cut-plan-lines", response=list[CutPlanLineOut])
def list_cut_plan_lines(request, work_order_id: int):
    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    return list(
        wo.cut_plan_lines.select_related(
            "source_material_stock_item", "task_line", "output_line"
        ).all()
    )


@router.get("/cut-plan-lines/{cut_plan_line_id}/placements", response=list[CutPlanPlacementOut])
def list_cut_plan_placements(request, cut_plan_line_id: int):
    cpl = get_object_or_404(WorkOrderCutPlanLine, pk=cut_plan_line_id)
    return list(cpl.placements.all())


# ============ Document Flow: MaterialIssueNote / ProductionReport / WIP / Storekeeping ============


def _resolve_min_line_warehouses(lines: list) -> dict[int, tuple[str | None, str | None]]:
    """line_id → (warehouse_code, warehouse_name) з прив'язаної штуки/лоту/залишку.

    Bulk-резолв (3 запити на весь документ) щоб уникнути N+1 на рядках MIN.
    `warehouse` на StockItem/MaterialStockLot/MaterialStockItem — NOT NULL.
    """
    from apps.inventory.models import MaterialStockItem, MaterialStockLot, StockItem

    si_ids = [ln.stock_item_id for ln in lines if ln.stock_item_id]
    lot_ids = [ln.material_stock_lot_id for ln in lines if ln.material_stock_lot_id]
    msi_ids = [ln.material_stock_item_id for ln in lines if ln.material_stock_item_id]
    si_wh = {
        o.id: o.warehouse
        for o in StockItem.objects.filter(id__in=si_ids).select_related("warehouse")
    }
    lot_wh = {
        o.id: o.warehouse
        for o in MaterialStockLot.objects.filter(id__in=lot_ids).select_related("warehouse")
    }
    msi_wh = {
        o.id: o.warehouse
        for o in MaterialStockItem.objects.filter(id__in=msi_ids).select_related("warehouse")
    }
    out: dict[int, tuple[str | None, str | None]] = {}
    for ln in lines:
        wh = None
        if ln.stock_item_id:
            wh = si_wh.get(ln.stock_item_id)
        elif ln.material_stock_lot_id:
            wh = lot_wh.get(ln.material_stock_lot_id)
        elif ln.material_stock_item_id:
            wh = msi_wh.get(ln.material_stock_item_id)
        out[ln.id] = (wh.code, wh.name) if wh else (None, None)
    return out


def _serialize_min(note: MaterialIssueNote) -> dict:
    lines = list(note.lines.all())
    wh_by_line = _resolve_min_line_warehouses(lines)
    return {
        "id": note.id,
        "number": note.number,
        "project_id": note.project_id,
        "work_order_id": note.work_order_id,
        "source_warehouse_id": note.source_warehouse_id,
        "issue_date": note.issue_date,
        "storekeeper_id": note.storekeeper_id,
        "recipient_id": note.recipient_id,
        "status": note.status,
        "posted_at": note.posted_at,
        "notes": note.notes,
        "created_at": note.created_at,
        "created_by_id": note.created_by_id,
        "lines": [
            {
                "id": ln.id,
                "material_stock_lot_id": ln.material_stock_lot_id,
                "material_stock_item_id": ln.material_stock_item_id,
                "stock_item_id": ln.stock_item_id,
                "qty_issued": ln.qty_issued,
                "lot_substituted": ln.lot_substituted,
                "substitution_reason": ln.substitution_reason,
                "notes": ln.notes,
                "warehouse_code": wh_by_line.get(ln.id, (None, None))[0],
                "warehouse_name": wh_by_line.get(ln.id, (None, None))[1],
            }
            for ln in lines
        ],
    }


def _serialize_report(report: ProductionReport) -> dict:
    # `goods_receipt` reverse-FK (1-to-1) — None якщо ще не створено.
    gr_id: int | None = None
    if hasattr(report, "goods_receipt") and report.goods_receipt is not None:
        gr_id = report.goods_receipt.id
    return {
        "id": report.id,
        "number": report.number,
        "project_id": report.project_id,
        "work_order_id": report.work_order_id,
        "shift_date": report.shift_date,
        "created_by_id": report.created_by_id,
        "status": report.status,
        "posted_at": report.posted_at,
        "reversal_of_id": report.reversal_of_id,
        "notes": report.notes,
        "created_at": report.created_at,
        "goods_receipt_id": gr_id,
        "lines": [
            {
                "id": ln.id,
                "task_line_id": ln.task_line_id,
                "produced_qty": ln.produced_qty,
                "hours_spent": ln.hours_spent,
                "material_consumed_qty": ln.material_consumed_qty,
                "consumed_from_lot_id": ln.consumed_from_lot_id,
                "notes": ln.notes,
            }
            for ln in report.lines.all()
        ],
    }


# ---------- Material Issues ----------


@router.get(
    "/material-issues",
    response=list[MaterialIssueOut],
)
def list_material_issues_global(
    request,
    project_id: int | None = None,
    work_order_id: int | None = None,
    status: str | None = None,
    storekeeper_id: int | None = None,
):
    """Cross-WO MaterialIssueNote list for the global «Видачі в цех» entry (ADR-0005).

    `project_id` фільтр використовує прямий FK документа — у вибірку
    потрапляють MIN зі standalone-flow (без `work_order`, але з `project`).
    """
    qs = MaterialIssueNote.objects.prefetch_related("lines").select_related("work_order", "project")
    if project_id is not None:
        qs = qs.filter(project_id=project_id)
    if work_order_id is not None:
        qs = qs.filter(work_order_id=work_order_id)
    if status is not None:
        qs = qs.filter(status=status)
    if storekeeper_id is not None:
        qs = qs.filter(storekeeper_id=storekeeper_id)
    return [_serialize_min(n) for n in qs.order_by("-issue_date", "-id")]


# ===== Global MIN routes (drafts + post/unpost MUST come BEFORE the {material_issue_id} parametric routes,
# otherwise Django-Ninja matches `drafts` as a `material_issue_id` value and dispatches the wrong handler.)


class MaterialIssueDraftCreateIn(Schema):
    """Optional body for `POST /material-issues/drafts/`.

    Two modes:
    - Empty (no body / no `work_order_id`): legacy behaviour — створює
      порожній draft.
    - WO-autofill: `work_order_id` + `autofill_from_wo=True` → backend
      обчислює lines з `WO.issue_lines` мінус `Σ posted MIN.lines.qty_issued`
      per same stock-key (lot/msi/si). Meta-поля autofill з WO.
    """

    work_order_id: int | None = None
    autofill_from_wo: bool = False


@router.post(
    "/material-issues/drafts/",
    response={201: MaterialIssueOut},
)
def create_material_issue_empty_draft(request, payload: MaterialIssueDraftCreateIn | None = None):
    """Створює MIN draft. Без body — пустий draft (legacy). З `work_order_id`
    + `autofill_from_wo=True` — лінії автозаповнюються з WO.issue_lines мінус
    вже видане.
    """
    require_admin(request.user)
    try:
        if payload and payload.autofill_from_wo and payload.work_order_id is not None:
            wo = get_object_or_404(WorkOrder, pk=payload.work_order_id)
            note = min_create_quick_from_wo(wo=wo, storekeeper=request.user)
        else:
            note = min_create_empty_draft(storekeeper=request.user)
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return 201, _serialize_min(note)


@router.patch(
    "/material-issues/{material_issue_id}/",
    response=MaterialIssueOut,
)
def update_material_issue_global(request, material_issue_id: int, payload: MaterialIssueUpdateIn):
    """Cross-WO PATCH — приймає project_id / work_order_id / recipient_id /
    storekeeper_id / issue_date / notes / lines patches. Sentinel-семантика:
    ключ не у payload (`__fields_set__`) → не чіпати; явний `null` → очистити FK.
    """
    require_admin(request.user)
    note = get_object_or_404(MaterialIssueNote, pk=material_issue_id)
    fields_set = payload.__fields_set__

    kwargs: dict = {"note": note, "user": request.user}
    if "issue_date" in fields_set:
        kwargs["issue_date"] = payload.issue_date
    if "notes" in fields_set:
        kwargs["notes"] = payload.notes
    if "recipient_id" in fields_set and payload.recipient_id is not None:
        kwargs["recipient"] = get_object_or_404(User, pk=payload.recipient_id)
    if "storekeeper_id" in fields_set and payload.storekeeper_id is not None:
        kwargs["storekeeper"] = get_object_or_404(User, pk=payload.storekeeper_id)
    if "project_id" in fields_set:
        kwargs["project"] = (
            get_object_or_404(Project, pk=payload.project_id)
            if payload.project_id is not None
            else None
        )
    if "work_order_id" in fields_set:
        kwargs["work_order"] = (
            get_object_or_404(WorkOrder, pk=payload.work_order_id)
            if payload.work_order_id is not None
            else None
        )
    if "source_warehouse_id" in fields_set:
        from apps.warehouse.models import Warehouse

        kwargs["source_warehouse"] = (
            get_object_or_404(Warehouse, pk=payload.source_warehouse_id)
            if payload.source_warehouse_id is not None
            else None
        )
    if "lines" in fields_set and payload.lines is not None:
        kwargs["lines"] = [
            MaterialIssueLineInput(
                qty_issued=ln.qty_issued,
                material_stock_lot_id=ln.material_stock_lot_id,
                material_stock_item_id=ln.material_stock_item_id,
                stock_item_id=ln.stock_item_id,
                lot_substituted=ln.lot_substituted,
                substitution_reason=ln.substitution_reason,
                notes=ln.notes,
            )
            for ln in payload.lines
        ]

    try:
        note = min_update_draft(**kwargs)
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return _serialize_min(note)


@router.post(
    "/material-issues/{material_issue_id}/post/",
    response=MaterialIssueOut,
)
def post_material_issue_global(request, material_issue_id: int):
    require_admin(request.user)
    note = get_object_or_404(MaterialIssueNote, pk=material_issue_id)
    try:
        note = min_post(note=note, user=request.user)
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return _serialize_min(note)


@router.post(
    "/material-issues/{material_issue_id}/unpost/",
    response=MaterialIssueOut,
)
def unpost_material_issue_global(request, material_issue_id: int):
    require_admin(request.user)
    note = get_object_or_404(MaterialIssueNote, pk=material_issue_id)
    try:
        note = min_unpost(note=note, user=request.user)
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return _serialize_min(note)


@router.delete(
    "/material-issues/{material_issue_id}/",
    response={204: None},
)
def delete_material_issue_global(request, material_issue_id: int):
    require_admin(request.user)
    note = get_object_or_404(MaterialIssueNote, pk=material_issue_id)
    try:
        min_delete_draft(note=note, user=request.user)
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return 204, None


@router.get(
    "/material-issues/{material_issue_id}/",
    response=MaterialIssueOut,
)
def get_material_issue_global(request, material_issue_id: int):
    """Cross-WO MaterialIssueNote getter — powers the standalone
    `/material-issues/{id}` editor (Phase 13 / ADR-0003 Iter 2 frontend).

    Must be registered AFTER the static drafts/post/unpost/ paths so
    Django-Ninja URL resolution matches them correctly.
    """
    if not request.user.is_authenticated:
        raise HttpError(403, "Forbidden")
    note = get_object_or_404(
        MaterialIssueNote.objects.prefetch_related("lines").select_related("work_order"),
        pk=material_issue_id,
    )
    return _serialize_min(note)


# ---------- Production Reports ----------


def _assert_report_author_or_admin(request, report: ProductionReport) -> None:
    if report.created_by_id != request.user.id and not request.user.is_staff:
        raise HttpError(403, "Тільки автор або адмін.")


# ADR-0003 Ітер 1: `report_reverse` endpoint видалено. Reverse-звіти у Ітер 1
# не підтримуються — використовуйте `unpost` для повернення в DRAFT.


@router.get(
    "/production-reports",
    response=list[ProductionReportOut],
)
def list_production_reports_global(
    request,
    project_id: int | None = None,
    work_order_id: int | None = None,
    status: str | None = None,
    created_by_id: int | None = None,
):
    """Cross-WO ProductionReport list for the global «Звіти працівників» entry (ADR-0005).

    `project_id` фільтр — прямий FK документа: PRs без WO але з project_id
    потрапляють у вибірку.
    """
    if not request.user.is_authenticated:
        raise HttpError(403, "Forbidden")
    qs = ProductionReport.objects.prefetch_related("lines").select_related("work_order", "project")
    if project_id is not None:
        qs = qs.filter(project_id=project_id)
    if work_order_id is not None:
        qs = qs.filter(work_order_id=work_order_id)
    if status is not None:
        qs = qs.filter(status=status)
    if created_by_id is not None:
        qs = qs.filter(created_by_id=created_by_id)
    return [_serialize_report(r) for r in qs.order_by("-shift_date", "-id")]


# ===== Global PR routes (drafts + post/unpost MUST come BEFORE the {production_report_id} parametric routes) =====


class ProductionReportDraftCreateIn(Schema):
    """Optional body for `POST /production-reports/drafts/`.

    `work_order_id` + `autofill_from_wo=True` → backend створює рядки
    per `wo.task_lines`, всі qty=0; meta-поля autofill з WO.
    """

    work_order_id: int | None = None
    autofill_from_wo: bool = False


@router.post(
    "/production-reports/drafts/",
    response={201: ProductionReportOut},
)
def create_production_report_empty_draft(
    request, payload: ProductionReportDraftCreateIn | None = None
):
    """Створює PR draft. Без body — пустий (legacy). З `work_order_id` +
    `autofill_from_wo=True` — рядки автозаповнюються per task_line, qty=0.
    """
    if not request.user.is_authenticated:
        raise HttpError(403, "Forbidden")
    try:
        if payload and payload.autofill_from_wo and payload.work_order_id is not None:
            wo = get_object_or_404(WorkOrder, pk=payload.work_order_id)
            report = report_create_quick_from_wo(wo=wo, created_by=request.user)
        else:
            report = report_create_empty_draft(created_by=request.user)
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return 201, _serialize_report(report)


@router.patch(
    "/production-reports/{production_report_id}/",
    response=ProductionReportOut,
)
def update_production_report_global(
    request, production_report_id: int, payload: ProductionReportUpdateIn
):
    if not request.user.is_authenticated:
        raise HttpError(403, "Forbidden")
    report = get_object_or_404(ProductionReport, pk=production_report_id)
    if report.created_by_id != request.user.id and not request.user.is_staff:
        raise HttpError(403, "Тільки автор або адмін може редагувати звіт.")
    fields_set = payload.__fields_set__

    kwargs: dict = {"report": report}
    if "shift_date" in fields_set:
        kwargs["shift_date"] = payload.shift_date
    if "notes" in fields_set:
        kwargs["notes"] = payload.notes
    if "project_id" in fields_set:
        kwargs["project"] = (
            get_object_or_404(Project, pk=payload.project_id)
            if payload.project_id is not None
            else None
        )
    if "work_order_id" in fields_set:
        kwargs["work_order"] = (
            get_object_or_404(WorkOrder, pk=payload.work_order_id)
            if payload.work_order_id is not None
            else None
        )
    if "lines" in fields_set and payload.lines is not None:
        kwargs["lines"] = [
            ProductionReportLineInput(
                task_line_id=ln.task_line_id,
                produced_qty=ln.produced_qty,
                hours_spent=ln.hours_spent,
                material_consumed_qty=ln.material_consumed_qty,
                consumed_from_lot_id=ln.consumed_from_lot_id,
                notes=ln.notes,
            )
            for ln in payload.lines
        ]

    try:
        report = report_update_draft(**kwargs)
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return _serialize_report(report)


@router.post(
    "/production-reports/{production_report_id}/post/",
    response=ProductionReportOut,
)
def post_production_report_global(request, production_report_id: int):
    if not request.user.is_authenticated:
        raise HttpError(403, "Forbidden")
    report = get_object_or_404(ProductionReport, pk=production_report_id)
    try:
        report = report_post(report=report, user=request.user)
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return _serialize_report(report)


@router.post(
    "/production-reports/{production_report_id}/unpost/",
    response=ProductionReportOut,
)
def unpost_production_report_global(request, production_report_id: int):
    require_admin(request.user)
    report = get_object_or_404(ProductionReport, pk=production_report_id)
    try:
        report = report_unpost(report=report, user=request.user)
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return _serialize_report(report)


@router.delete(
    "/production-reports/{production_report_id}/",
    response={204: None},
)
def delete_production_report_global(request, production_report_id: int):
    if not request.user.is_authenticated:
        raise HttpError(403, "Forbidden")
    report = get_object_or_404(ProductionReport, pk=production_report_id)
    if report.created_by_id != request.user.id and not request.user.is_staff:
        raise HttpError(403, "Тільки автор або адмін може видалити звіт.")
    try:
        report_delete_draft(report=report, user=request.user)
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
    return 204, None


@router.get(
    "/production-reports/{production_report_id}/",
    response=ProductionReportOut,
)
def get_production_report_global(request, production_report_id: int):
    """Cross-WO ProductionReport getter — must come after static drafts/
    so Ninja URL-matching dispatches correctly.
    """
    if not request.user.is_authenticated:
        raise HttpError(403, "Forbidden")
    report = get_object_or_404(
        ProductionReport.objects.prefetch_related("lines").select_related("work_order"),
        pk=production_report_id,
    )
    return _serialize_report(report)


# ---------- Storekeeping (admin only, global) ----------


@router.get("/storekeeping/pending/", response=list[PendingWOOut])
def storekeeping_pending(request):
    """Список WO у issued з невидаченим плановим залишком.

    Pending qty = sum(planned WorkOrderIssueLine.quantity) − sum(posted MIN
    line.qty_issued) для того WO. Якщо > 0 — WO в черзі видачі.
    """
    require_admin(request.user)
    from django.db.models import Sum

    qs = (
        WorkOrder.objects.filter(status=WorkOrderStatus.POSTED)
        .select_related("project")
        .prefetch_related("issue_lines", "material_issues__lines")
    )
    result: list[dict] = []
    for wo in qs:
        planned = wo.issue_lines.aggregate(s=Sum("quantity"))["s"] or 0
        issued = (
            MaterialIssueNoteLine.objects.filter(
                note__work_order=wo,
                note__status=MaterialIssueNote.Status.POSTED,
            ).aggregate(s=Sum("qty_issued"))["s"]
            or 0
        )
        remaining = planned - issued
        if remaining > 0:
            result.append(
                {
                    "work_order_id": wo.id,
                    "work_order_number": wo.number,
                    "project_id": wo.project_id,
                    "project_name": wo.project.name,
                    "work_date": wo.work_date,
                    "lines_count": wo.issue_lines.count(),
                    "remaining_qty": remaining,
                }
            )
    return result


@router.get("/storekeeping/today/", response=list[MaterialIssueOut])
def storekeeping_today(request):
    require_admin(request.user)
    today = timezone.now().date()
    notes = (
        MaterialIssueNote.objects.filter(
            status=MaterialIssueNote.Status.POSTED,
            posted_at__date=today,
        )
        .select_related("work_order", "storekeeper", "recipient")
        .prefetch_related("lines")
        .order_by("-posted_at", "-id")
    )
    return [_serialize_min(n) for n in notes]
