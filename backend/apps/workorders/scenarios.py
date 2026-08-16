"""Scenario builders + actions for the MES Flow Visualizer skill.

Cutter-only post-ADR-0004 (2-state WO lifecycle). Each scenario step is
a tiny composition of real services (cutter.optimize, state.post/unpost,
material_issue, production_report, warehouse.goods_receipt). The
walkthrough generator captures SQL + before/after row snapshots per step
inside a transaction savepoint, then rolls back — host DB stays untouched.

Public surface:
- `build_env()` — fresh `ScenarioEnv` (project + admin + raw MSL + cutter
  operation + Part with `length_mm`).
- `resolve_setup(name)` / `resolve_action(name)` — registry lookup.

Builders cascade — each higher state calls the lower one inside the same
savepoint context the generator already provides:

    build_draft → build_optimized → build_posted_no_pr
                                   ↘ build_min_posted → build_pr_posted
                                                          ↘ build_gr_posted

NB: ``build_posted_no_pr`` / ``act_issue`` посилаються на ``post_work_order``
з ``allow_deviation=True`` (на момент виклику ще немає POSTED PR — недосдача
дозволена), бо subordinate-документи (MIN, PR) вимагають ``wo.status==POSTED``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

from django.core.exceptions import ValidationError

from apps.bom.models import Part, Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import (
    MaterialStockLot,
    StockReceipt,
    StockReceiptLine,
)
from apps.warehouse.models import GoodsReceiptNumberSequence
from apps.warehouse.services import goods_receipt as gr_svc
from apps.workorders.models import (
    MaterialIssueNote,
    Operation,
    ProductionReport,
    WorkOrder,
    WorkOrderStatus,
    WorkOrderTaskLine,
    WorkOrderType,
)
from apps.workorders.services import material_issue as mi_svc
from apps.workorders.services import production_report as pr_svc
from apps.workorders.services import state as state_svc
from apps.workorders.services.cutter import optimize as cutter_optimize
from apps.workorders.services.numbering import allocate_work_order_number

# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------

WORK_DATE = date(2026, 5, 18)
PART_LENGTH_MM = 1000
RAW_LENGTH_MM = 6000
RAW_QUANTITY = 5
PART_QTY_PER_WO = 3


@dataclass
class ScenarioEnv:
    project: Project
    admin_user: User
    material: Material
    part: Part
    operation_cut: Operation
    raw_lot: MaterialStockLot


def build_env() -> ScenarioEnv:
    """Single-call factory: project + admin + cutter Operation + raw MSL.

    Идемпотентный over the test DB (called from a savepoint that will be
    rolled back). Uses `get_or_create` so re-runs within the same outer
    transaction reuse the same env.
    """
    project, _ = Project.objects.get_or_create(
        code="WALK",
        defaults={"name": "Walkthrough demo"},
    )
    admin, _ = User.objects.get_or_create(
        tab_no="W001",
        defaults={
            "email": "walkthrough@mes.local",
            "first_name": "Адмін",
            "last_name": "Уокер",
            "is_staff": True,
            "is_superuser": True,
        },
    )
    material, _ = Material.objects.get_or_create(
        code="WALK-M-01",
        defaults={"name": "Walkthrough Steel"},
    )
    part, _ = Part.objects.get_or_create(
        project=project,
        code="WALK-P-01",
        defaults={
            "material": material,
            "name": "Walkthrough Part",
            "length_mm": PART_LENGTH_MM,
        },
    )
    operation_cut, _ = Operation.objects.get_or_create(
        code="WALK_CUT",
        defaults={
            "name": "Різання",
            "work_order_types": [WorkOrderType.CUTTER.value],
        },
    )
    receipt, _ = StockReceipt.objects.get_or_create(
        project=project,
        title="Walkthrough seed receipt",
        defaults={"status": StockReceipt.Status.POSTED, "created_by": admin},
    )
    receipt_line, _ = StockReceiptLine.objects.get_or_create(
        receipt=receipt,
        material=material,
        defaults={"quantity": RAW_QUANTITY},
    )
    raw_lot, _ = MaterialStockLot.objects.get_or_create(
        project=project,
        material=material,
        length_mm=RAW_LENGTH_MM,
        defaults={
            "quantity": RAW_QUANTITY,
            "origin": MaterialStockLot.Origin.RECEIPT,
            "receipt_line": receipt_line,
        },
    )
    # GR `number` is globally unique (`GR-{YEAR}-{NNNNNN}`) but the sequence
    # is per-(project, year). Other projects (e.g. seed_kozivka) already hold
    # GR-2026-000001 so a fresh sequence here would collide. Pre-bump to a
    # high offset that won't realistically conflict with seed data.
    GoodsReceiptNumberSequence.objects.update_or_create(
        project=project,
        year=WORK_DATE.year,
        defaults={"next_number": 900000},
    )
    return ScenarioEnv(
        project=project,
        admin_user=admin,
        material=material,
        part=part,
        operation_cut=operation_cut,
        raw_lot=raw_lot,
    )


# ---------------------------------------------------------------------------
# Builders — cascade DRAFT → OPTIMIZED → ISSUED → MIN posted → PR posted → GR posted
# ---------------------------------------------------------------------------


def build_draft_cutter(env: ScenarioEnv) -> WorkOrder:
    """Draft cutter WO with one TaskLine (part × PART_QTY_PER_WO)."""
    number = allocate_work_order_number(env.project, WorkOrderType.CUTTER.value)
    wo = WorkOrder.objects.create(
        project=env.project,
        number=number,
        work_order_type=WorkOrderType.CUTTER.value,
        status=WorkOrderStatus.DRAFT,
        work_date=WORK_DATE,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=500,
        allow_join_from_two=False,
        created_by=env.admin_user,
        notes="Walkthrough — happy cutter flow.",
    )
    WorkOrderTaskLine.objects.create(
        work_order=wo,
        part=env.part,
        operation=env.operation_cut,
        quantity=PART_QTY_PER_WO,
        norm_hours_per_unit=Decimal("0.50"),
    )
    return wo


def build_optimized_cutter(env: ScenarioEnv) -> WorkOrder:
    wo = build_draft_cutter(env)
    cutter_optimize(wo, env.admin_user)
    return WorkOrder.objects.get(pk=wo.pk)


def build_issued_cutter(env: ScenarioEnv) -> WorkOrder:
    """ADR-0004: «ISSUED» не існує — мапимо на POSTED з allow_deviation.

    Назву залишено заради зворотньої сумісності з ``scenarios.yaml`` (видалити
    одразу з регенерацією walkthrough даних).
    """
    wo = build_optimized_cutter(env)
    return state_svc.post_work_order(
        wo,
        user=env.admin_user,
        allow_deviation=True,
        deviation_reason="walkthrough: POSTED перед MIN/PR — фіктивна недосдача",
    )


def _min_post_impl(env: ScenarioEnv, wo: WorkOrder) -> MaterialIssueNote:
    """Reuse: створює MIN, постить його на матеріал з raw_lot."""
    issue_line = (
        wo.issue_lines.select_related("material_stock_lot")
        .filter(material_stock_lot__isnull=False)
        .first()
    )
    if issue_line is None or issue_line.material_stock_lot is None:
        raise ValidationError("MIN setup: cutter optimize не створив raw-lot issue line.")
    lot = issue_line.material_stock_lot
    qty = min(int(issue_line.quantity), int(lot.quantity))
    # T7: source_warehouse беремо зі складу, де лежить лот (саме звідти видаємо).
    return mi_svc.create_and_post(
        wo=wo,
        issue_date=WORK_DATE,
        recipient=env.admin_user,
        storekeeper=env.admin_user,
        lines=[
            mi_svc.MaterialIssueLineInput(
                qty_issued=qty,
                material_stock_lot_id=lot.id,
            )
        ],
        notes="Walkthrough — видача raw материалу.",
        source_warehouse=lot.warehouse,
    )


def build_min_posted_cutter(env: ScenarioEnv) -> WorkOrder:
    wo = build_issued_cutter(env)
    _min_post_impl(env, wo)
    return WorkOrder.objects.get(pk=wo.pk)


def _pr_post_impl(env: ScenarioEnv, wo: WorkOrder) -> ProductionReport:
    """Reuse: створює PR на повну планову кількість + постить."""
    task = wo.task_lines.first()
    if task is None:
        raise ValidationError("PR setup: WO без TaskLine.")
    report = pr_svc.create_draft(
        wo=wo,
        shift_date=WORK_DATE,
        created_by=env.admin_user,
        lines=[
            pr_svc.ProductionReportLineInput(
                task_line_id=task.id,
                produced_qty=int(task.quantity),
                hours_spent=Decimal("2.00"),
            )
        ],
        notes="Walkthrough — звіт працівника.",
    )
    return pr_svc.post(report=report, user=env.admin_user)


def build_pr_posted_cutter(env: ScenarioEnv) -> WorkOrder:
    wo = build_min_posted_cutter(env)
    _pr_post_impl(env, wo)
    return WorkOrder.objects.get(pk=wo.pk)


def _gr_post_impl(env: ScenarioEnv, wo: WorkOrder):
    """Reuse: створює GR на повну кількість виходу + постить."""
    gr_lines = []
    for tl in wo.task_lines.all():
        if tl.part_id is not None:
            gr_lines.append(gr_svc.GoodsReceiptLineInput(qty=int(tl.quantity), part_id=tl.part_id))
    if not gr_lines:
        raise ValidationError("GR setup: WO без part-татаsk-lines.")
    receipt = gr_svc.create_draft(
        project=env.project,
        receipt_date=WORK_DATE,
        storekeeper=env.admin_user,
        created_by=env.admin_user,
        work_order=wo,
        lines=gr_lines,
        notes="Walkthrough — прийом готових з цеху.",
    )
    return gr_svc.post(receipt=receipt, user=env.admin_user)


def build_gr_posted_cutter(env: ScenarioEnv) -> WorkOrder:
    wo = build_pr_posted_cutter(env)
    _gr_post_impl(env, wo)
    return WorkOrder.objects.get(pk=wo.pk)


# ---------------------------------------------------------------------------
# Actions — operate on prev result from setup
# ---------------------------------------------------------------------------


def act_env_only(env: ScenarioEnv) -> ScenarioEnv:
    return env


def act_optimize(env: ScenarioEnv, wo: WorkOrder) -> WorkOrder:
    cutter_optimize(wo, env.admin_user)
    return WorkOrder.objects.get(pk=wo.pk)


def act_issue(env: ScenarioEnv, wo: WorkOrder) -> WorkOrder:
    """ADR-0004: legacy alias. Виконує `post_work_order(allow_deviation=True)`."""
    return state_svc.post_work_order(
        wo,
        user=env.admin_user,
        allow_deviation=True,
        deviation_reason="walkthrough: legacy issue → POSTED",
    )


def act_min_post(env: ScenarioEnv, wo: WorkOrder) -> MaterialIssueNote:
    return _min_post_impl(env, wo)


def act_pr_post(env: ScenarioEnv, wo: WorkOrder) -> ProductionReport:
    return _pr_post_impl(env, wo)


def act_gr_post(env: ScenarioEnv, wo: WorkOrder):
    return _gr_post_impl(env, wo)


def act_wo_post(env: ScenarioEnv, wo: WorkOrder) -> WorkOrder:
    """ADR-0004: WO вже POSTED після `act_issue`. Залишено як no-op alias."""
    if wo.status == WorkOrderStatus.POSTED:
        return wo
    return state_svc.post_work_order(
        wo,
        user=env.admin_user,
        allow_deviation=True,
        deviation_reason="walkthrough: wo_post fallback",
    )


def act_unpost(env: ScenarioEnv, wo: WorkOrder) -> WorkOrder:
    """ADR-0004: `unpost_work_order` (POSTED → DRAFT) — заміна для `act_recall`."""
    return state_svc.unpost_work_order(wo, user=env.admin_user, reason="Walkthrough unpost.")


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_SETUPS: dict[str, Callable[[ScenarioEnv], Any]] = {
    "env_only": lambda env: None,
    "build_draft_cutter": build_draft_cutter,
    "build_optimized_cutter": build_optimized_cutter,
    "build_issued_cutter": build_issued_cutter,
    "build_min_posted_cutter": build_min_posted_cutter,
    "build_pr_posted_cutter": build_pr_posted_cutter,
    "build_gr_posted_cutter": build_gr_posted_cutter,
}

_ACTIONS: dict[str, Callable[..., Any]] = {
    "env_only": act_env_only,
    "act_optimize": act_optimize,
    "act_issue": act_issue,
    "act_min_post": act_min_post,
    "act_pr_post": act_pr_post,
    "act_gr_post": act_gr_post,
    "act_wo_post": act_wo_post,
    "act_unpost": act_unpost,
}


def resolve_setup(name: str) -> Callable[[ScenarioEnv], Any]:
    if name not in _SETUPS:
        raise KeyError(f"Unknown setup: {name!r}. Known: {sorted(_SETUPS)}")
    return _SETUPS[name]


def resolve_action(name: str) -> Callable[..., Any]:
    if name not in _ACTIONS:
        raise KeyError(f"Unknown action: {name!r}. Known: {sorted(_ACTIONS)}")
    return _ACTIONS[name]
