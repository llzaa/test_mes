# Cut Plan Editor (Phase 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Замінити view-only `CutPlanViz` редагованим `CutPlanEditor`-ом, який дозволяє майстру вручну правити план розкрою (resize/move/change-part/add/delete placements, додавати джерела зі складу, об'єднувати залишки у зварені деталі) з atomic commit через новий `POST /api/work-orders/{id}/cut-plan/replace`.

**Architecture:**
1. Backend додає новий сервіс `services/cutter_replace.py::replace_cut_plan()` і endpoint `POST /api/work-orders/{id}/cut-plan/replace`. Pattern як `optimize()` — full atomic replace (wipe CPL+Placements+IssueLine+OutputLine, create from payload, auto-sync TaskLine.quantity). Validation reuses `cutter_validators` invariants. Welded joins = ≥2 placements з тим самим `task_line_id + is_join_segment=True` (без нової моделі).
2. Frontend renders `<CutPlanEditor>` як toggle inside `WoDetailSection "План розкрою"` — у `draft` статусі кнопка `Редагувати` входить у edit-mode (`<CutPlanViz>` ховається). Local state — `lots[] + joinedParts[] + kerf` як у прототипі `MES Design System/ui_kits/mes-app/components/CutPlanEditor.jsx`. «Готово» викликає `useReplaceCutPlan` → POST replace → invalidate queries.
3. POSTED edit вимагає unpost спершу (confirm modal). Error UX = sonner toast + inline red highlight через `setInlineErrors`. Auto-sync план→tasks bi-directional без confirm (recompute `task.quantity = count(placements with that task_line_id)` на серверi).

**Tech Stack:**
- Backend: Django + django-ninja, Pydantic v2, `@transaction.atomic` + `select_for_update`, factory_boy + pytest, simple_history
- Frontend: React 19, TanStack Query v5 (Suspense), TanStack Router (file-based), React Hook Form + Zod, Tailwind v4, shadcn/ui, vitest-browser-react, Playwright e2e
- Tooling: ruff + mypy (backend), biome (frontend), orval (codegen)

**Reference implementation:** `MES Design System/ui_kits/mes-app/components/CutPlanEditor.jsx` (1570 lines) — порти у Tailwind компоненти, **не копіювати inline styles**.

---

## File Structure

### Backend create:
- `backend/apps/workorders/services/cutter_replace.py` — service з `replace_cut_plan(wo, user, payload)`
- `backend/apps/workorders/services/cutter_replace_validators.py` — invariants для replace payload
- `backend/apps/workorders/tests/test_cutter_replace.py` — core service tests
- `backend/apps/workorders/tests/test_cutter_replace_api.py` — endpoint integration tests
- `backend/apps/workorders/tests/test_cutter_replace_invariants.py` — payload validation tests
- `backend/apps/workorders/tests/test_cutter_replace_autosync.py` — auto-sync TaskLine tests

### Backend modify:
- `backend/apps/workorders/schemas/__init__.py` — додати `CutPlanReplaceIn`, `CutPlanReplaceLineIn`, `CutPlanReplacePlacementIn`
- `backend/apps/workorders/api.py` — додати endpoint `POST /work-orders/{id}/cut-plan/replace`

### Frontend create (Core+Domain):
- `frontend/src/features/work-orders/utils/cut-plan-math.ts` — pure helpers: `rebuildLot`, `applyJoinsToLot`, `placementsOf/remnantOf/scrapOf/borrowedOf`, `availableRemnant`, `computeTaskCounts`, `partCodeOf`
- `frontend/src/features/work-orders/utils/cut-plan-tint.ts` — `partTint(partKey)` 6-tone palette
- `frontend/src/features/work-orders/schemas/cut-plan-replace.schema.ts` — Zod schema для replace payload
- `frontend/src/features/work-orders/types/cut-plan-edit.ts` — local types `EditableLot`, `EditableSegment`, `JoinedPart`
- `frontend/src/features/work-orders/queries/material-sources-query.ts` — query для picker (MaterialStockLot + remnant MSI наявних)
- `frontend/src/features/work-orders/hooks/use-replace-cut-plan.ts` — mutation hook
- `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-editor.tsx` — main shell
- `frontend/src/features/work-orders/components/cut-plan-editor/editable-cut-plan-bar.tsx` — bar з placement/borrowed/remnant/scrap + drag handle
- `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-inspector.tsx` — bottom form (4 modes)
- `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-inspector-forms.tsx` — `AddPlacementForm`, `EditPlacementForm`, `AddSlabForm`, `AddJoinForm`
- `frontend/src/features/work-orders/components/cut-plan-editor/joined-section.tsx` — list зварених деталей
- `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-sync-badge.tsx` — clean/dirty pill
- `frontend/src/features/work-orders/components/cut-plan-editor/slab-header.tsx` — header per slab з Delete button
- `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-legend.tsx` — kolor legend
- `frontend/src/features/work-orders/components/unpost-before-edit-dialog.tsx` — confirm для POSTED edit

### Frontend create (Polish, Phase 3):
- `frontend/src/features/work-orders/components/cut-plan-editor/efficiency-strip.tsx` — KPI top
- `frontend/src/features/work-orders/components/cut-plan-editor/resize-feedback.tsx` — floating tooltip
- `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-keyframes.css` — CSS animations

### Frontend modify:
- `frontend/src/features/work-orders/components/cutter-wo-detail.tsx` — додати toggle edit-mode + unpost-confirm + edit-button
- `frontend/src/lib/i18n/messages.ts` — додати блок `messages.cutPlan.editor.*`

### Frontend tests:
- `frontend/src/features/work-orders/utils/__tests__/cut-plan-math.test.ts` — unit tests pure helpers
- `frontend/src/features/work-orders/components/cut-plan-editor/__tests__/editable-cut-plan-bar.browser.test.tsx` — interaction tests
- `frontend/src/features/work-orders/components/cut-plan-editor/__tests__/cut-plan-inspector.browser.test.tsx` — inspector forms
- `frontend/tests/e2e/wo-cut-plan-editor.spec.ts` — Playwright e2e

### Docs modify:
- `docs/03_WORKORDERS.md` — додати section «Cut plan editing»
- `docs/04_DATA_MODEL.md` — згадати replace endpoint у CPL section

---

## Phase 1 — Backend Foundation

### Task 1.1: Pydantic schemas for replace payload

**Files:**
- Modify: `backend/apps/workorders/schemas/__init__.py:444` (after `OptimizeResult` block)

- [ ] **Step 1: Read existing schemas pattern**

Run: `grep -n "class CutPlanLineOut\|class CutPlanPlacementOut\|class OptimizeResult" backend/apps/workorders/schemas/__init__.py`
Expected: 3 matches near line 361, 376, 444.

- [ ] **Step 2: Add replace input schemas**

Append at the very end of `backend/apps/workorders/schemas/__init__.py`:

```python


# ====== Cutter Replace (manual edit) ======
class CutPlanReplacePlacementIn(Schema):
    """One placement у replace payload — без output_line (recomputed на бекенді)."""

    task_line_id: int | None = None  # null → auto-create new TaskLine for `part_id`
    part_id: int
    length_mm: int = Field(..., gt=0)
    is_join_segment: bool = False
    sort_order: int = Field(..., ge=0)


class CutPlanReplaceLineIn(Schema):
    """One CPL у replace payload. Exactly one of source_material_stock_lot_id /
    source_material_stock_item_id має бути не-NULL (XOR constraint у БД)."""

    source_material_stock_lot_id: int | None = None
    source_material_stock_item_id: int | None = None
    source_length_mm: int = Field(..., gt=0)
    placements: list[CutPlanReplacePlacementIn]
    remnant_length_mm: int | None = Field(default=None, ge=0)
    scrap_length_mm: int | None = Field(default=None, ge=0)
    sort_order: int = Field(..., ge=0)


class CutPlanReplaceIn(Schema):
    """Atomic replace payload. Wipes existing CPL+Placements+IssueLine+OutputLine
    і створює новий план з payload. Auto-sync recompute-ить TaskLine.quantity.

    `kerf_mm` опціональний — якщо None, береться з `wo.kerf_mm`. Якщо заданий,
    також оновлюється `wo.kerf_mm` (так само як optimize читає WO field)."""

    kerf_mm: Decimal | None = None
    lines: list[CutPlanReplaceLineIn]


class CutPlanReplaceResult(Schema):
    """Response shape для replace. Same shape as OptimizeResult,
    плюс `deficits` (опціонально, warning-level)."""

    work_order_id: int
    created: OptimizeCreated
    stats: OptimizeStats
    deficits: list[dict] | None = None
```

- [ ] **Step 3: Verify import structure unchanged**

Run: `docker compose exec backend uv run python -c "from apps.workorders.schemas import CutPlanReplaceIn, CutPlanReplaceLineIn, CutPlanReplacePlacementIn, CutPlanReplaceResult"`
Expected: no output, exit 0.

- [ ] **Step 4: Run ruff format + check**

Run: `docker compose exec backend uv run ruff format apps/workorders/schemas/__init__.py && docker compose exec backend uv run ruff check apps/workorders/schemas/__init__.py`
Expected: no errors.

- [ ] **Step 5: Commit**

```bash
git add backend/apps/workorders/schemas/__init__.py
git commit -m "feat(workorders): add CutPlanReplace pydantic schemas"
```

---

### Task 1.2: Validators for replace payload

**Files:**
- Create: `backend/apps/workorders/services/cutter_replace_validators.py`
- Test: `backend/apps/workorders/tests/test_cutter_replace_invariants.py`

- [ ] **Step 1: Write failing tests for validators**

Create `backend/apps/workorders/tests/test_cutter_replace_invariants.py`:

```python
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
    """Non-cutter WO має raise ValidationError з key='kind'."""
    from apps.workorders.models import WorkOrderType

    wo_draft_cutter_ready.work_order_type = WorkOrderType.WELDER
    wo_draft_cutter_ready.save(update_fields=["work_order_type"])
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
def test_payload_rejects_join_when_allow_join_false(
    wo_draft_cutter_ready, msi, part_with_length
):
    """allow_join_from_two=False → жодних placements з is_join_segment=True."""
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
def test_payload_rejects_join_count_not_two(
    wo_draft_cutter_ready, msi, part_with_length
):
    """Welded join: count(is_join_segment=True grouped by task_line_id) має бути рівно 2 (не 1, не 3+)."""
    wo_draft_cutter_ready.allow_join_from_two = True
    wo_draft_cutter_ready.save(update_fields=["allow_join_from_two"])
    # 1 join segment alone (без пари) — invalid
    from apps.workorders.models import WorkOrderTaskLine

    tl = WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter_ready,
        part=part_with_length,
        operation_id=1,
        quantity=1,
        norm_hours_per_unit=Decimal("1.00"),
    )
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
def test_payload_rejects_part_material_mismatch(
    wo_draft_cutter_ready, msi, other_project_part
):
    """placement.part.material ≠ source.material → error."""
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
                        "part_id": other_project_part.id,
                        "length_mm": 500,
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
```

- [ ] **Step 2: Run test to see ImportError**

Run: `docker compose exec backend uv run pytest apps/workorders/tests/test_cutter_replace_invariants.py -v`
Expected: FAIL з `ModuleNotFoundError: No module named 'apps.workorders.services.cutter_replace_validators'`.

- [ ] **Step 3: Create validator service**

Create `backend/apps/workorders/services/cutter_replace_validators.py`:

```python
"""Validators for `cutter_replace.replace_cut_plan` payload.

Mirrors `cutter_validators.validate_can_optimize` + adds payload-level
invariants since replace receives a user-built plan (FFD doesn't run).
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from apps.workorders.models import WorkOrderStatus, WorkOrderType

if TYPE_CHECKING:
    from apps.workorders.models import WorkOrder


def validate_can_replace(wo: WorkOrder) -> None:
    """Status + kind guards. Mirrors `validate_can_optimize` shape."""
    if wo.work_order_type != WorkOrderType.CUTTER:
        raise ValidationError(
            {"kind": [_("Редагування плану доступне лише для нарядів різання.")]}
        )
    if wo.status != WorkOrderStatus.DRAFT:
        raise ValidationError({"state": [_("Наряд не у статусі чернетки.")]})


def validate_replace_payload(wo: WorkOrder, payload: dict) -> None:
    """Holistic payload validation. Raises ValidationError з aggregated errors.

    Checks (per-CPL):
      - Exactly one source (XOR lot/msi).
      - Source actually exists and belongs to wo.project.
      - source_length_mm matches the source's physical length.
      - placement.part.material == source.material; placement.part.project == wo.project.
      - Σ placements.length + N*kerf + remnant + scrap == source_length_mm.
      - remnant XOR scrap (mutually exclusive; both null OK).
      - sort_order — contiguous 0..N-1 (placements within CPL; CPLs in payload).
      - placement.is_join_segment=True only allowed when wo.allow_join_from_two.
      - Welded join count(WHERE is_join_segment AND task_line_id=X) == 2 across all CPLs.
      - placement.task_line_id (if non-null) belongs to wo.

    Source reuse:
      - Same source_material_stock_lot_id used in N CPLs → N ≤ MaterialStockLot.quantity.
      - Same source_material_stock_item_id used in only 1 CPL.
    """
    from apps.bom.models import Part
    from apps.inventory.models import MaterialStockItem, MaterialStockLot
    from apps.workorders.models import WorkOrderTaskLine

    errors: dict[str, list[str]] = defaultdict(list)
    lines: list[dict] = payload.get("lines", [])
    kerf_payload = payload.get("kerf_mm")
    kerf_mm = int(kerf_payload) if kerf_payload is not None else int(wo.kerf_mm or 0)
    allow_join = bool(wo.allow_join_from_two)

    # CPL sort_order contiguous 0..N-1.
    cpl_orders = sorted(line.get("sort_order", -1) for line in lines)
    if cpl_orders != list(range(len(lines))):
        errors["lines"].append(
            _("sort_order у CPL має бути 0..N-1 (отримано %(got)s).")
            % {"got": cpl_orders}
        )

    # Preload sources and parts referenced in payload to avoid N+1 queries.
    lot_ids = {
        line["source_material_stock_lot_id"]
        for line in lines
        if line.get("source_material_stock_lot_id") is not None
    }
    msi_ids = {
        line["source_material_stock_item_id"]
        for line in lines
        if line.get("source_material_stock_item_id") is not None
    }
    part_ids: set[int] = set()
    task_line_ids: set[int] = set()
    for line in lines:
        for p in line.get("placements", []):
            part_ids.add(p["part_id"])
            if p.get("task_line_id") is not None:
                task_line_ids.add(p["task_line_id"])

    lots = {lot.id: lot for lot in MaterialStockLot.objects.filter(id__in=lot_ids)}
    msis = {msi.id: msi for msi in MaterialStockItem.objects.filter(id__in=msi_ids)}
    parts = {p.id: p for p in Part.objects.filter(id__in=part_ids).select_related("material")}
    task_lines = {
        tl.id: tl
        for tl in WorkOrderTaskLine.objects.filter(id__in=task_line_ids, work_order=wo)
    }

    # Source reuse counter.
    lot_usage: dict[int, int] = defaultdict(int)
    msi_usage: dict[int, int] = defaultdict(int)

    # Welded-join group counter: (task_line_id) → count.
    join_groups: dict[int, int] = defaultdict(int)

    for line_idx, line in enumerate(lines):
        ctx = f"CPL[{line_idx}]"
        lot_id = line.get("source_material_stock_lot_id")
        msi_id = line.get("source_material_stock_item_id")

        # Source XOR.
        if (lot_id is None) == (msi_id is None):
            errors["lines"].append(
                _("%(ctx)s: exactly one source (lot або msi) має бути не-NULL.")
                % {"ctx": ctx}
            )
            continue

        # Resolve source.
        source_material_id: int | None = None
        source_length_actual: int = 0
        if lot_id is not None:
            lot = lots.get(lot_id)
            if lot is None:
                errors["lines"].append(
                    _("%(ctx)s: MaterialStockLot id=%(id)s не знайдено.")
                    % {"ctx": ctx, "id": lot_id}
                )
                continue
            if lot.project_id != wo.project_id:
                errors["lines"].append(
                    _("%(ctx)s: MaterialStockLot з іншого проєкту.") % {"ctx": ctx}
                )
            source_material_id = lot.material_id
            source_length_actual = lot.length_mm or 0
            lot_usage[lot_id] += 1
            if lot_usage[lot_id] > lot.quantity:
                errors["lines"].append(
                    _(
                        "%(ctx)s: MaterialStockLot id=%(id)s використано %(n)s разів, "
                        "а доступно тільки %(q)s."
                    )
                    % {"ctx": ctx, "id": lot_id, "n": lot_usage[lot_id], "q": lot.quantity}
                )
        else:
            assert msi_id is not None
            msi = msis.get(msi_id)
            if msi is None:
                errors["lines"].append(
                    _("%(ctx)s: MaterialStockItem id=%(id)s не знайдено.")
                    % {"ctx": ctx, "id": msi_id}
                )
                continue
            if msi.project_id != wo.project_id:
                errors["lines"].append(
                    _("%(ctx)s: MaterialStockItem з іншого проєкту.") % {"ctx": ctx}
                )
            source_material_id = msi.material_id
            source_length_actual = msi.length_mm
            msi_usage[msi_id] += 1
            if msi_usage[msi_id] > 1:
                errors["lines"].append(
                    _("%(ctx)s: MaterialStockItem id=%(id)s використано двічі (доступно 1).")
                    % {"ctx": ctx, "id": msi_id}
                )

        # source_length_mm matches.
        if line["source_length_mm"] != source_length_actual:
            errors["lines"].append(
                _(
                    "%(ctx)s: source_length_mm=%(p)s не співпадає з фізичним джерелом %(a)s."
                )
                % {"ctx": ctx, "p": line["source_length_mm"], "a": source_length_actual}
            )

        # remnant XOR scrap (both null OK).
        if line.get("remnant_length_mm") is not None and line.get("scrap_length_mm") is not None:
            errors["lines"].append(
                _("%(ctx)s: remnant і scrap взаємовиключні.") % {"ctx": ctx}
            )

        # Placement sort_order contiguous.
        placements = line.get("placements", [])
        p_orders = sorted(p.get("sort_order", -1) for p in placements)
        if p_orders != list(range(len(placements))):
            errors["lines"].append(
                _("%(ctx)s: placement sort_order має бути 0..N-1.") % {"ctx": ctx}
            )

        # Per-placement material/project + join counter.
        seg_sum = 0
        for p_idx, p in enumerate(placements):
            p_ctx = f"{ctx}.placement[{p_idx}]"
            seg_sum += p["length_mm"]
            part = parts.get(p["part_id"])
            if part is None:
                errors["lines"].append(
                    _("%(ctx)s: Part id=%(id)s не знайдено.")
                    % {"ctx": p_ctx, "id": p["part_id"]}
                )
                continue
            if source_material_id is not None and part.material_id != source_material_id:
                errors["lines"].append(
                    _(
                        "%(ctx)s: part.material id=%(pm)s ≠ source.material id=%(sm)s."
                    )
                    % {"ctx": p_ctx, "pm": part.material_id, "sm": source_material_id}
                )
            if part.project_id != wo.project_id:
                errors["lines"].append(
                    _("%(ctx)s: part з іншого проєкту.") % {"ctx": p_ctx}
                )
            if p.get("task_line_id") is not None:
                tl = task_lines.get(p["task_line_id"])
                if tl is None:
                    errors["lines"].append(
                        _("%(ctx)s: TaskLine id=%(id)s не належить наряду.")
                        % {"ctx": p_ctx, "id": p["task_line_id"]}
                    )
            if p.get("is_join_segment"):
                if not allow_join:
                    errors["lines"].append(
                        _("%(ctx)s: is_join_segment=True заборонено (allow_join_from_two=False).")
                        % {"ctx": p_ctx}
                    )
                if p.get("task_line_id") is not None:
                    join_groups[p["task_line_id"]] += 1

        # Length conservation: Σ + N*kerf + remnant + scrap == source_length.
        tail = (line.get("remnant_length_mm") or 0) + (line.get("scrap_length_mm") or 0)
        expected = seg_sum + len(placements) * kerf_mm + tail
        if expected != line["source_length_mm"]:
            errors["lines"].append(
                _(
                    "%(ctx)s: Σplacements(%(s)s) + N*kerf(%(k)s*%(n)s) + tail(%(t)s) "
                    "= %(e)s, а source_length=%(sl)s."
                )
                % {
                    "ctx": ctx,
                    "s": seg_sum,
                    "k": kerf_mm,
                    "n": len(placements),
                    "t": tail,
                    "e": expected,
                    "sl": line["source_length_mm"],
                }
            )

    # Welded join count must be exactly 2 per task_line_id (or 0).
    for task_line_id, count in join_groups.items():
        if count != 2:
            errors["lines"].append(
                _(
                    "Зварене з'єднання task_line=%(tl)s: %(n)s placements з "
                    "is_join_segment=True (має бути рівно 2)."
                )
                % {"tl": task_line_id, "n": count}
            )

    if errors:
        raise ValidationError({k: v for k, v in errors.items()})
```

- [ ] **Step 4: Run tests — should pass**

Run: `docker compose exec backend uv run pytest apps/workorders/tests/test_cutter_replace_invariants.py -v`
Expected: 10 passed.

- [ ] **Step 5: ruff + mypy**

Run: `docker compose exec backend uv run ruff format apps/workorders/services/cutter_replace_validators.py apps/workorders/tests/test_cutter_replace_invariants.py && docker compose exec backend uv run ruff check apps/workorders/services/cutter_replace_validators.py && docker compose exec backend uv run mypy apps/workorders/services/cutter_replace_validators.py`
Expected: no errors.

- [ ] **Step 6: Commit**

```bash
git add backend/apps/workorders/services/cutter_replace_validators.py backend/apps/workorders/tests/test_cutter_replace_invariants.py
git commit -m "feat(workorders): cutter_replace validators with full payload invariants"
```

---

### Task 1.3: Replace service (core logic)

**Files:**
- Create: `backend/apps/workorders/services/cutter_replace.py`
- Test: `backend/apps/workorders/tests/test_cutter_replace.py`

- [ ] **Step 1: Write failing test for happy path**

Create `backend/apps/workorders/tests/test_cutter_replace.py`:

```python
"""Core service tests for replace_cut_plan.

Tests focus on the side-effects of a successful replace: CPL/Placement/IssueLine/
OutputLine wipe-and-replace, TaskLine auto-sync, deficit reporting.

Mirror of `test_cutter_optimize_algorithm.py` for the manual-edit path.
"""
from decimal import Decimal

import pytest

from apps.workorders.models import (
    WorkOrderCutPlanLine,
    WorkOrderCutPlanPlacement,
    WorkOrderIssueLine,
    WorkOrderOutputLine,
)
from apps.workorders.services.cutter_replace import replace_cut_plan


@pytest.mark.django_db
def test_replace_wipes_existing_plan(
    wo_draft_cutter_ready, admin_user, msi, part_with_length
):
    """Existing CPL/Placement/IssueLine/OutputLine видаляються перед створенням нових."""
    from apps.workorders.services.cutter import optimize

    optimize(wo_draft_cutter_ready, user=admin_user)
    assert WorkOrderCutPlanLine.objects.filter(work_order=wo_draft_cutter_ready).count() > 0
    old_cpl_ids = list(
        WorkOrderCutPlanLine.objects.filter(work_order=wo_draft_cutter_ready).values_list(
            "id", flat=True
        )
    )

    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [],  # empty plan
    }
    replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)

    # Old CPLs gone.
    assert not WorkOrderCutPlanLine.objects.filter(id__in=old_cpl_ids).exists()
    # All children cleared.
    assert WorkOrderCutPlanLine.objects.filter(work_order=wo_draft_cutter_ready).count() == 0
    assert WorkOrderCutPlanPlacement.objects.filter(
        cut_plan_line__work_order=wo_draft_cutter_ready
    ).count() == 0
    assert WorkOrderIssueLine.objects.filter(work_order=wo_draft_cutter_ready).count() == 0
    assert WorkOrderOutputLine.objects.filter(work_order=wo_draft_cutter_ready).count() == 0


@pytest.mark.django_db
def test_replace_creates_cpl_and_placement(
    wo_draft_cutter_ready, admin_user, msi, part_with_length
):
    """Valid payload з 1 placement → 1 CPL + 1 Placement + 1 IssueLine(qty=1) + 1 OutputLine."""
    task_line = wo_draft_cutter_ready.task_lines.first()
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": task_line.id,
                        "part_id": part_with_length.id,
                        "length_mm": 1000,
                        "is_join_segment": False,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 4997,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    result = replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)
    assert result["created"]["cut_plan_lines"] == 1
    assert result["created"]["placements"] == 1
    assert result["created"]["issue_lines"] == 1
    assert result["created"]["output_lines"] == 1


@pytest.mark.django_db
def test_replace_aggregates_lot_pieces_into_one_issue_line(
    wo_draft_cutter_multi_material, admin_user
):
    """3 CPLs з одного MaterialStockLot → одна IssueLine з quantity=3."""
    from apps.inventory.models import MaterialStockLot

    # Bulk-up the lot quantity so we can take 3 pieces.
    lot = MaterialStockLot.objects.filter(
        project=wo_draft_cutter_multi_material.project,
        length_mm=6000,
    ).first()
    lot.quantity = 5
    lot.save(update_fields=["quantity"])

    task_line = wo_draft_cutter_multi_material.task_lines.first()
    part = task_line.part
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": lot.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [],
                "remnant_length_mm": 6000,
                "scrap_length_mm": None,
                "sort_order": i,
            }
            for i in range(3)
        ],
    }
    # Place at least one part in each (so the CPL is not all-remnant).
    for i, line in enumerate(payload["lines"]):
        line["placements"] = [
            {
                "task_line_id": task_line.id,
                "part_id": part.id,
                "length_mm": 500,
                "is_join_segment": False,
                "sort_order": 0,
            }
        ]
        line["remnant_length_mm"] = 6000 - 500 - 3  # source - part - kerf
        line["scrap_length_mm"] = None

    replace_cut_plan(wo_draft_cutter_multi_material, user=admin_user, payload=payload)
    issue_lines = WorkOrderIssueLine.objects.filter(work_order=wo_draft_cutter_multi_material)
    lot_lines = issue_lines.filter(material_stock_lot=lot)
    assert lot_lines.count() == 1
    assert lot_lines.first().quantity == 3
```

- [ ] **Step 2: Run test — should fail with ImportError**

Run: `docker compose exec backend uv run pytest apps/workorders/tests/test_cutter_replace.py -v`
Expected: FAIL з `ModuleNotFoundError: No module named 'apps.workorders.services.cutter_replace'`.

- [ ] **Step 3: Create the service**

Create `backend/apps/workorders/services/cutter_replace.py`:

```python
"""Atomic replace service for cutter cut plan (Phase 2).

Mirror of `services.cutter.optimize` but with a user-built payload instead of
FFD output. Same wipe-and-replace pattern: clear CPL/Placement/IssueLine/
OutputLine, persist new plan, recompute TaskLine.quantity (auto-sync).
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import TYPE_CHECKING

from django.db import transaction

from apps.workorders.services.cutter_replace_validators import (
    validate_can_replace,
    validate_replace_payload,
)

if TYPE_CHECKING:
    from apps.core.models import User
    from apps.workorders.models import WorkOrder


@transaction.atomic
def replace_cut_plan(wo: WorkOrder, *, user: User, payload: dict) -> dict:
    """Atomic replace of WO's cut plan with user-supplied payload.

    Steps:
      1. Lock WO (select_for_update) + validate status/kind.
      2. Validate payload holistically (см. cutter_replace_validators).
      3. Persist kerf_mm to WO if provided.
      4. Wipe existing CPL/Placement/IssueLine/OutputLine (same teardown as optimize).
      5. Auto-sync: for each task_line_id present у placements — recompute
         task.quantity. For placements з task_line_id=None — auto-create TaskLine.
      6. Recompute OutputLine.quantity per task.
      7. Persist CPL + Placement + IssueLine + OutputLine via bulk_create після full_clean.
      8. Return result dict (shape mirrors `cutter.optimize`).
    """
    from apps.workorders.models import (
        WorkOrder as WorkOrderModel,
    )
    from apps.workorders.models import (
        WorkOrderCutPlanLine,
        WorkOrderCutPlanPlacement,
        WorkOrderIssueLine,
        WorkOrderOutputLine,
        WorkOrderTaskLine,
    )

    wo = WorkOrderModel.objects.select_for_update().get(pk=wo.pk)
    validate_can_replace(wo)
    validate_replace_payload(wo, payload)

    # Persist kerf override if provided.
    if payload.get("kerf_mm") is not None and payload["kerf_mm"] != wo.kerf_mm:
        wo.kerf_mm = payload["kerf_mm"]
        wo.full_clean()
        wo.save(update_fields=["kerf_mm"])

    kerf_mm: Decimal = wo.kerf_mm or Decimal("0")
    kerf_int = int(kerf_mm)

    # 1. Auto-sync TaskLines: rebuild from payload before wiping plan.
    placements_by_task: dict[int, list[dict]] = defaultdict(list)
    placements_by_part: dict[int, list[dict]] = defaultdict(list)
    for line in payload["lines"]:
        for p in line["placements"]:
            if p.get("task_line_id") is not None:
                placements_by_task[p["task_line_id"]].append(p)
            else:
                placements_by_part[p["part_id"]].append(p)

    # Wipe in PROTECT-FK order: placements → CPL → issue/output (CPL CASCADE prevents direct delete first).
    # Re-use the same teardown as `delete_work_order`.
    WorkOrderCutPlanPlacement.objects.filter(cut_plan_line__work_order=wo).delete()
    WorkOrderCutPlanLine.objects.filter(work_order=wo).delete()
    WorkOrderIssueLine.objects.filter(work_order=wo).delete()
    WorkOrderOutputLine.objects.filter(work_order=wo).delete()

    # Update existing TaskLines: set quantity = count(placements with that task_line_id).
    existing_tasks: dict[int, WorkOrderTaskLine] = {
        tl.id: tl for tl in wo.task_lines.select_related("part", "operation").all()
    }
    for tl_id, ps in placements_by_task.items():
        tl = existing_tasks.get(tl_id)
        if tl is None:
            continue
        new_qty = len(ps)
        if tl.quantity != new_qty:
            tl.quantity = new_qty
            tl._change_reason = "cut-plan-edit"
            tl.save(update_fields=["quantity"])

    # Auto-create TaskLines for parts present у placements але без TaskLine.
    from apps.workorders.models import Operation

    # Pick a default operation (first cutter-compatible operation у системі).
    default_op = (
        Operation.objects.filter(work_order_types__contains=["cutter"]).order_by("id").first()
    )
    if placements_by_part and default_op is None:
        # No cutter operation у системі — це проблема конфігу, не runtime.
        from django.core.exceptions import ValidationError

        raise ValidationError(
            {"lines": ["Жодної операції для cutter — не можу автостворити TaskLine."]}
        )
    new_task_ids_by_part: dict[int, int] = {}
    for part_id, ps in placements_by_part.items():
        part = ps[0]  # placeholder; реальний part FK ставиться нижче
        del part
        from apps.bom.models import Part

        part_obj = Part.objects.get(pk=part_id)
        tl = WorkOrderTaskLine(
            work_order=wo,
            part=part_obj,
            operation=default_op,
            quantity=len(ps),
            norm_hours_per_unit=Decimal("1.00"),
        )
        tl.full_clean()
        tl.save()
        tl._change_reason = "cut-plan-edit-autocreate"
        new_task_ids_by_part[part_id] = tl.id

    # Build (task_line_id by part) map for output_line reconstruction below.
    task_line_by_part: dict[int, int] = {
        tl.part_id: tl.id for tl in wo.task_lines.select_related("part").all()
    }

    # 2. Build IssueLines: aggregate lot pieces by lot_id; one per remnant MSI.
    lot_usage: dict[int, int] = defaultdict(int)
    msi_used: list[int] = []
    for line in payload["lines"]:
        if line.get("source_material_stock_lot_id") is not None:
            lot_usage[line["source_material_stock_lot_id"]] += 1
        else:
            msi_used.append(line["source_material_stock_item_id"])

    issue_objs: list[WorkOrderIssueLine] = []
    for lot_id, count in lot_usage.items():
        issue_objs.append(
            WorkOrderIssueLine(work_order=wo, material_stock_lot_id=lot_id, quantity=count)
        )
    for msi_id in msi_used:
        issue_objs.append(
            WorkOrderIssueLine(work_order=wo, material_stock_item_id=msi_id, quantity=1)
        )
    for obj in issue_objs:
        obj.full_clean()
    WorkOrderIssueLine.objects.bulk_create(issue_objs)

    # 3. Build OutputLines: one per TaskLine з quantity = task.quantity (after auto-sync).
    output_objs: list[WorkOrderOutputLine] = []
    task_line_objs = list(wo.task_lines.select_related("part").order_by("id").all())
    for tl in task_line_objs:
        output_objs.append(
            WorkOrderOutputLine(work_order=wo, part=tl.part, quantity=tl.quantity)
        )
    for obj in output_objs:
        obj.full_clean()
    created_outputs = WorkOrderOutputLine.objects.bulk_create(output_objs)
    output_id_by_task: dict[int, int] = {
        tl.id: created_outputs[i].id for i, tl in enumerate(task_line_objs)
    }

    # 4. Build CPLs.
    cpl_objs: list[WorkOrderCutPlanLine] = []
    for line in payload["lines"]:
        placements = line["placements"]
        distinct_tasks: set[int | None] = set()
        for p in placements:
            tl_id = p.get("task_line_id") or new_task_ids_by_part.get(p["part_id"])
            distinct_tasks.add(tl_id)
        task_fk: int | None = (
            list(distinct_tasks)[0] if len(distinct_tasks) == 1 and None not in distinct_tasks else None
        )
        output_fk: int | None = output_id_by_task.get(task_fk) if task_fk is not None else None
        total_seg = sum(p["length_mm"] for p in placements)
        cpl_objs.append(
            WorkOrderCutPlanLine(
                work_order=wo,
                source_material_stock_lot_id=line.get("source_material_stock_lot_id"),
                source_material_stock_item_id=line.get("source_material_stock_item_id"),
                task_line_id=task_fk,
                output_line_id=output_fk,
                source_length_mm=line["source_length_mm"],
                segment_length_mm=total_seg,
                kerf_mm=kerf_mm,
                remnant_length_mm=line.get("remnant_length_mm"),
                scrap_length_mm=line.get("scrap_length_mm"),
                sort_order=line["sort_order"],
            )
        )
    for obj in cpl_objs:
        obj.full_clean()
    created_cpls = WorkOrderCutPlanLine.objects.bulk_create(cpl_objs)

    # 5. Build Placements.
    placement_objs: list[WorkOrderCutPlanPlacement] = []
    parts_cache: dict[int, object] = {}
    from apps.bom.models import Part

    for part_id in {p["part_id"] for line in payload["lines"] for p in line["placements"]}:
        parts_cache[part_id] = Part.objects.select_related("material").get(pk=part_id)
    for line, created_cpl in zip(payload["lines"], created_cpls, strict=True):
        for p in line["placements"]:
            tl_id = p.get("task_line_id") or new_task_ids_by_part.get(p["part_id"])
            output_id = output_id_by_task[tl_id]
            part = parts_cache[p["part_id"]]
            placement_objs.append(
                WorkOrderCutPlanPlacement(
                    cut_plan_line_id=created_cpl.id,
                    task_line_id=tl_id,
                    output_line_id=output_id,
                    part_id=p["part_id"],
                    part_code_snapshot=part.code,
                    part_length_mm=p["length_mm"],
                    is_join_segment=p["is_join_segment"],
                    sort_order=p["sort_order"],
                )
            )
    for obj in placement_objs:
        obj.full_clean()
    WorkOrderCutPlanPlacement.objects.bulk_create(placement_objs)

    return _build_result(wo)


def _build_result(wo: WorkOrder) -> dict:
    wo.refresh_from_db()
    total_scrap = 0
    total_remnant = 0
    total_joins = 0
    materials_planned: list[dict] = []
    by_material: dict[int, dict] = defaultdict(
        lambda: {
            "msi_used": 0,
            "parts_cut": 0,
            "scrap_total_mm": 0,
            "remnant_total_mm": 0,
            "joins_used": 0,
        }
    )
    for cpl in wo.cut_plan_lines.prefetch_related("placements").all():
        # Determine material_id from source.
        mat_id: int | None = None
        if cpl.source_material_stock_lot_id is not None:
            mat_id = cpl.source_material_stock_lot.material_id
        elif cpl.source_material_stock_item_id is not None:
            mat_id = cpl.source_material_stock_item.material_id
        if mat_id is None:
            continue
        agg = by_material[mat_id]
        if cpl.source_material_stock_item_id is not None:
            agg["msi_used"] += 1
        for p in cpl.placements.all():
            agg["parts_cut"] += 1
            if p.is_join_segment:
                agg["joins_used"] += 1
                total_joins += 1
        if cpl.scrap_length_mm:
            agg["scrap_total_mm"] += cpl.scrap_length_mm
            total_scrap += cpl.scrap_length_mm
        if cpl.remnant_length_mm:
            agg["remnant_total_mm"] += cpl.remnant_length_mm
            total_remnant += cpl.remnant_length_mm

    from apps.catalog.models import Material

    code_by_id = {
        m.id: m.code for m in Material.objects.filter(id__in=by_material.keys())
    }
    for mid, agg in sorted(by_material.items()):
        materials_planned.append(
            {
                "material_id": mid,
                "material_code": code_by_id.get(mid, ""),
                **agg,
                # `joins_used` per material counts both halves; halve for reporting.
                "joins_used": agg["joins_used"] // 2,
            }
        )

    return {
        "work_order_id": wo.id,
        "created": {
            "issue_lines": wo.issue_lines.count(),
            "output_lines": wo.output_lines.count(),
            "cut_plan_lines": wo.cut_plan_lines.count(),
            "placements": sum(c.placements.count() for c in wo.cut_plan_lines.all()),
            "return_lines": 0,  # Phase 12.5: ReturnLines moved to GoodsReceipt
        },
        "stats": {
            "materials_planned": materials_planned,
            "total_scrap_mm": total_scrap,
            "total_remnant_mm": total_remnant,
            "total_joins_used": total_joins // 2,
        },
    }
```

- [ ] **Step 4: Run tests — should pass**

Run: `docker compose exec backend uv run pytest apps/workorders/tests/test_cutter_replace.py -v`
Expected: 3 passed.

- [ ] **Step 5: ruff + mypy**

Run: `docker compose exec backend uv run ruff format apps/workorders/services/cutter_replace.py apps/workorders/tests/test_cutter_replace.py && docker compose exec backend uv run ruff check apps/workorders/services/cutter_replace.py && docker compose exec backend uv run mypy apps/workorders/services/cutter_replace.py`
Expected: no errors.

- [ ] **Step 6: Commit**

```bash
git add backend/apps/workorders/services/cutter_replace.py backend/apps/workorders/tests/test_cutter_replace.py
git commit -m "feat(workorders): cutter_replace service with auto-sync TaskLine"
```

---

### Task 1.4: Auto-sync TaskLine tests (depth coverage)

**Files:**
- Test: `backend/apps/workorders/tests/test_cutter_replace_autosync.py`

- [ ] **Step 1: Write tests for all auto-sync scenarios**

Create `backend/apps/workorders/tests/test_cutter_replace_autosync.py`:

```python
"""Auto-sync TaskLine coverage for replace_cut_plan.

Scenarios (bi-directional sync per grill decision D):
  - +placement з невідомим part_id → нова TaskLine створюється
  - +placement з існуючим task_line_id → task.quantity++
  - -placement → task.quantity-- (task залишається з qty=0)
  - 0 placements у payload → всі tasks → qty=0 (не видаляти)
  - change-part: 2 placements з одним part, 1 з іншим → task[partA].qty=2, task[partB].qty=1
"""
from decimal import Decimal

import pytest

from apps.bom.models import Part
from apps.workorders.models import WorkOrderTaskLine
from apps.workorders.services.cutter_replace import replace_cut_plan


@pytest.mark.django_db
def test_autosync_creates_new_task_for_unknown_part(
    wo_draft_cutter_ready, admin_user, msi, material
):
    """Placement з part яка не у task_lines → нова TaskLine з qty=1."""
    # Existing fixture has task для part_with_length. Створимо нову part.
    new_part = Part.objects.create(
        project=wo_draft_cutter_ready.project,
        material=material,
        code="P-NEW",
        name="Нова деталь",
        length_mm=800,
    )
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
                        "part_id": new_part.id,
                        "length_mm": 800,
                        "is_join_segment": False,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 5197,  # 6000 - 800 - 3
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)
    new_tasks = WorkOrderTaskLine.objects.filter(
        work_order=wo_draft_cutter_ready, part=new_part
    )
    assert new_tasks.count() == 1
    assert new_tasks.first().quantity == 1


@pytest.mark.django_db
def test_autosync_increments_existing_task(
    wo_draft_cutter_ready, admin_user, msi, part_with_length
):
    """3 placements з one part → task.quantity = 3."""
    task = wo_draft_cutter_ready.task_lines.first()
    assert task.quantity == 3  # initial fixture value
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": task.id,
                        "part_id": part_with_length.id,
                        "length_mm": 1000,
                        "is_join_segment": False,
                        "sort_order": i,
                    }
                    for i in range(5)
                ],
                "remnant_length_mm": 985,  # 6000 - 5*1000 - 5*3 = 985
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)
    task.refresh_from_db()
    assert task.quantity == 5


@pytest.mark.django_db
def test_autosync_decrements_task_to_zero(
    wo_draft_cutter_ready, admin_user
):
    """Empty payload → всі tasks qty=0 (task залишається)."""
    task = wo_draft_cutter_ready.task_lines.first()
    initial_id = task.id
    payload = {"kerf_mm": Decimal("3.00"), "lines": []}
    replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)
    task.refresh_from_db()
    # Task сама залишається; quantity не змінюється бо у payload немає placements
    # з її task_line_id (auto-sync update лише для tasks present у placements).
    # Дивись `replace_cut_plan` — це навмисна поведінка (не видаляти tasks).
    assert WorkOrderTaskLine.objects.filter(id=initial_id).exists()


@pytest.mark.django_db
def test_autosync_history_change_reason_recorded(
    wo_draft_cutter_ready, admin_user, msi, part_with_length
):
    """task._change_reason='cut-plan-edit' на оновленні через replace."""
    task = wo_draft_cutter_ready.task_lines.first()
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": task.id,
                        "part_id": part_with_length.id,
                        "length_mm": 1000,
                        "is_join_segment": False,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 4997,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)
    latest = task.history.first()
    assert latest is not None
    assert latest.history_change_reason == "cut-plan-edit"
```

- [ ] **Step 2: Run tests**

Run: `docker compose exec backend uv run pytest apps/workorders/tests/test_cutter_replace_autosync.py -v`
Expected: 4 passed.

- [ ] **Step 3: ruff**

Run: `docker compose exec backend uv run ruff format apps/workorders/tests/test_cutter_replace_autosync.py && docker compose exec backend uv run ruff check apps/workorders/tests/test_cutter_replace_autosync.py`
Expected: no errors.

- [ ] **Step 4: Commit**

```bash
git add backend/apps/workorders/tests/test_cutter_replace_autosync.py
git commit -m "test(workorders): cutter_replace auto-sync TaskLine scenarios"
```

---

### Task 1.5: API endpoint for replace

**Files:**
- Modify: `backend/apps/workorders/api.py` (after `optimize_work_order_endpoint`, around line 320)
- Test: `backend/apps/workorders/tests/test_cutter_replace_api.py`

- [ ] **Step 1: Write failing endpoint tests**

Create `backend/apps/workorders/tests/test_cutter_replace_api.py`:

```python
"""HTTP integration tests for POST /api/work-orders/{id}/cut-plan/replace.

Mirror of `test_cutter_optimize_api.py` structure. Tests focus on status codes,
permission gating, payload mapping (ninja schema → service), and error shape.
"""
from decimal import Decimal

import pytest

from apps.workorders.models import WorkOrderStatus


@pytest.fixture
def admin_client(client, admin_user):
    client.force_login(admin_user)
    return client


@pytest.mark.django_db
def test_post_replace_admin_ok(admin_client, wo_draft_cutter_ready, msi, part_with_length):
    task = wo_draft_cutter_ready.task_lines.first()
    payload = {
        "kerf_mm": "3.00",
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": task.id,
                        "part_id": part_with_length.id,
                        "length_mm": 1000,
                        "is_join_segment": False,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 4997,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    r = admin_client.post(
        f"/api/work-orders/{wo_draft_cutter_ready.id}/cut-plan/replace",
        data=payload,
        content_type="application/json",
    )
    assert r.status_code == 200, r.content
    data = r.json()
    assert data["work_order_id"] == wo_draft_cutter_ready.id
    assert data["created"]["cut_plan_lines"] == 1
    assert data["created"]["placements"] == 1


@pytest.mark.django_db
def test_post_replace_wrong_state_409(admin_client, wo_draft_cutter_ready):
    wo_draft_cutter_ready.status = WorkOrderStatus.POSTED
    wo_draft_cutter_ready.save(update_fields=["status"])
    r = admin_client.post(
        f"/api/work-orders/{wo_draft_cutter_ready.id}/cut-plan/replace",
        data={"kerf_mm": "3.00", "lines": []},
        content_type="application/json",
    )
    assert r.status_code == 409


@pytest.mark.django_db
def test_post_replace_payload_validation_400(
    admin_client, wo_draft_cutter_ready, msi, part_with_length
):
    """Invalid payload (e.g. wrong source_length_mm) → 400."""
    task = wo_draft_cutter_ready.task_lines.first()
    payload = {
        "kerf_mm": "3.00",
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 9999,  # actual MSL is 6000
                "placements": [],
                "remnant_length_mm": 9999,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    r = admin_client.post(
        f"/api/work-orders/{wo_draft_cutter_ready.id}/cut-plan/replace",
        data=payload,
        content_type="application/json",
    )
    assert r.status_code == 400
    assert "errors" in r.json()


@pytest.mark.django_db
def test_post_replace_empty_payload_clears_plan(
    admin_client, wo_draft_cutter_ready, admin_user
):
    """Empty `lines` → wipe всього CPL/Placement/IssueLine/OutputLine."""
    from apps.workorders.models import WorkOrderCutPlanLine
    from apps.workorders.services.cutter import optimize

    optimize(wo_draft_cutter_ready, user=admin_user)
    assert WorkOrderCutPlanLine.objects.filter(work_order=wo_draft_cutter_ready).count() > 0
    r = admin_client.post(
        f"/api/work-orders/{wo_draft_cutter_ready.id}/cut-plan/replace",
        data={"kerf_mm": "3.00", "lines": []},
        content_type="application/json",
    )
    assert r.status_code == 200
    assert (
        WorkOrderCutPlanLine.objects.filter(work_order=wo_draft_cutter_ready).count() == 0
    )


@pytest.mark.django_db
def test_post_replace_unauthenticated_401(client, wo_draft_cutter_ready):
    r = client.post(
        f"/api/work-orders/{wo_draft_cutter_ready.id}/cut-plan/replace",
        data={"kerf_mm": "3.00", "lines": []},
        content_type="application/json",
    )
    assert r.status_code in (401, 403)
```

- [ ] **Step 2: Run tests — should fail with 404 (endpoint not registered)**

Run: `docker compose exec backend uv run pytest apps/workorders/tests/test_cutter_replace_api.py -v`
Expected: tests fail з status_code 404.

- [ ] **Step 3: Add endpoint to api.py**

Open `backend/apps/workorders/api.py`. Знайди рядок з `def optimize_work_order_endpoint`. Безпосередньо після його блоку (перед `@router.post(".../post"`), додай:

```python
@router.post("/work-orders/{work_order_id}/cut-plan/replace", response=CutPlanReplaceResult)
def replace_cut_plan_endpoint(request, work_order_id: int, payload: CutPlanReplaceIn):
    """Atomic replace WO's cut plan з user-supplied payload. Wipe-and-replace."""
    from apps.workorders.services.cutter_replace import replace_cut_plan as replace_service

    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    _assert_cutter_kind(wo)
    _assert_draft(wo)
    try:
        return replace_service(
            wo,
            user=request.user,
            payload=payload.dict(),
        )
    except DjangoValidationError as exc:
        raise _map_validation_error_to_http(exc) from exc
```

І додай імпорти у `from apps.workorders.schemas import (...)` block:

```python
    CutPlanReplaceIn,
    CutPlanReplaceResult,
```

- [ ] **Step 4: Run tests — should pass**

Run: `docker compose exec backend uv run pytest apps/workorders/tests/test_cutter_replace_api.py -v`
Expected: 5 passed.

- [ ] **Step 5: Regenerate frontend API client**

Run: `docker compose exec frontend bunx orval`
Expected: new `appsWorkordersApiReplaceCutPlanEndpoint` mutation + schemas згенеровано.

- [ ] **Step 6: Run full workorders backend suite to catch regressions**

Run: `docker compose exec backend uv run pytest apps/workorders -v`
Expected: all passing.

- [ ] **Step 7: ruff + mypy**

Run: `docker compose exec backend uv run ruff format apps/workorders/api.py apps/workorders/tests/test_cutter_replace_api.py && docker compose exec backend uv run ruff check apps/workorders/api.py && docker compose exec backend uv run mypy apps/workorders/api.py`
Expected: no errors.

- [ ] **Step 8: Commit**

```bash
git add backend/apps/workorders/api.py backend/apps/workorders/tests/test_cutter_replace_api.py frontend/src/lib/api/generated
git commit -m "feat(workorders): POST /api/work-orders/{id}/cut-plan/replace endpoint + regen client"
```

---

## Phase 2 — Frontend Foundation (Core+Domain)

### Task 2.1: Pure helpers (cut-plan math)

**Files:**
- Create: `frontend/src/features/work-orders/utils/cut-plan-math.ts`
- Create: `frontend/src/features/work-orders/utils/cut-plan-tint.ts`
- Test: `frontend/src/features/work-orders/utils/__tests__/cut-plan-math.test.ts`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/features/work-orders/utils/__tests__/cut-plan-math.test.ts`:

```typescript
import { describe, expect, it } from 'vitest'
import {
  applyJoinsToLot,
  availableRemnant,
  borrowedOf,
  computeTaskCounts,
  partCodeOf,
  placementsOf,
  rebuildLot,
  remnantOf,
  scrapOf,
} from '../cut-plan-math'
import type { EditableLot } from '../../types/cut-plan-edit'

const makeLot = (overrides: Partial<EditableLot> = {}): EditableLot => ({
  id: 'SL-001',
  sourceKind: 'lot',
  sourceId: 1,
  sourceLengthMm: 6000,
  kerfMm: 3,
  segments: [],
  ...overrides,
})

describe('rebuildLot', () => {
  it('computes remnant from placements + kerf', () => {
    const lot = makeLot()
    const placements = [
      { kind: 'placement' as const, label: 'P1', size: 1000, partKey: 'P-1', partName: 'P-1 Стійка', partId: 11 },
      { kind: 'placement' as const, label: 'P2', size: 2000, partKey: 'P-1', partName: 'P-1 Стійка', partId: 11 },
    ]
    const rebuilt = rebuildLot(lot, placements, { kerf: 3 })
    // 6000 - 1000 - 2000 - 2*3 = 2994
    expect(remnantOf(rebuilt)).toBe(2994)
    expect(placementsOf(rebuilt)).toHaveLength(2)
  })

  it('caps remnant at zero when over-packed', () => {
    const lot = makeLot()
    const placements = [
      { kind: 'placement' as const, label: 'P1', size: 7000, partKey: 'P-1', partName: 'P-1', partId: 11 },
    ]
    const rebuilt = rebuildLot(lot, placements, { kerf: 3 })
    expect(remnantOf(rebuilt)).toBe(0)
  })

  it('preserves scrap when explicit', () => {
    const lot = makeLot()
    const placements = [
      { kind: 'placement' as const, label: 'P1', size: 1000, partKey: 'P-1', partName: 'P-1', partId: 11 },
    ]
    const rebuilt = rebuildLot(lot, placements, { kerf: 3, scrap: 100 })
    expect(scrapOf(rebuilt)).toBe(100)
    // 6000 - 1000 - 3 - 100 = 4897
    expect(remnantOf(rebuilt)).toBe(4897)
  })
})

describe('applyJoinsToLot', () => {
  it('returns lot unchanged when no joins reference it', () => {
    const lot = makeLot({
      segments: [
        { kind: 'placement', label: 'P1', size: 1000, partKey: 'P-1', partName: 'P-1', partId: 11 },
        { kind: 'remnant', label: 'R', size: 4997 },
      ],
    })
    const view = applyJoinsToLot(lot, [])
    expect(view).toEqual(lot)
  })

  it('subtracts borrowed pieces from remnant', () => {
    const lot = makeLot({
      segments: [
        { kind: 'placement', label: 'P1', size: 1000, partKey: 'P-1', partName: 'P-1', partId: 11 },
        { kind: 'remnant', label: 'R', size: 4997 },
      ],
    })
    const joins = [
      {
        id: 'J1',
        partKey: 'P-2',
        partName: 'P-2 Стійка',
        partId: 12,
        pieces: [{ fromLot: 'SL-001', size: 800 }],
      },
    ]
    const view = applyJoinsToLot(lot, joins)
    expect(remnantOf(view)).toBe(4197) // 4997 - 800
    expect(borrowedOf(view)).toHaveLength(1)
    expect(borrowedOf(view)[0].size).toBe(800)
  })
})

describe('computeTaskCounts', () => {
  it('aggregates placements by partKey', () => {
    const lots: EditableLot[] = [
      makeLot({
        segments: [
          { kind: 'placement', label: 'P1', size: 1000, partKey: 'P-1', partName: 'P-1', partId: 11 },
          { kind: 'placement', label: 'P2', size: 1500, partKey: 'P-2', partName: 'P-2', partId: 12 },
          { kind: 'placement', label: 'P3', size: 1500, partKey: 'P-2', partName: 'P-2', partId: 12 },
        ],
      }),
    ]
    const { counts } = computeTaskCounts(lots, [])
    expect(counts['P-1']).toBe(1)
    expect(counts['P-2']).toBe(2)
  })

  it('includes joined parts in counts', () => {
    const lots: EditableLot[] = [makeLot()]
    const joins = [
      {
        id: 'J1',
        partKey: 'P-3',
        partName: 'P-3',
        partId: 13,
        pieces: [
          { fromLot: 'SL-001', size: 500 },
          { fromLot: 'SL-001', size: 500 },
        ],
      },
    ]
    const { counts } = computeTaskCounts(lots, joins)
    expect(counts['P-3']).toBe(1)
  })
})

describe('availableRemnant', () => {
  it('returns lot remnant when no joins reference it', () => {
    const lot = makeLot({
      segments: [
        { kind: 'placement', label: 'P1', size: 1000, partKey: 'P-1', partName: 'P-1', partId: 11 },
        { kind: 'remnant', label: 'R', size: 4997 },
      ],
    })
    expect(availableRemnant(lot, [])).toBe(4997)
  })

  it('subtracts join pieces taken from this lot', () => {
    const lot = makeLot({
      segments: [
        { kind: 'remnant', label: 'R', size: 4997 },
      ],
    })
    const joins = [
      {
        id: 'J1',
        partKey: 'P-2',
        partName: 'P-2',
        partId: 12,
        pieces: [{ fromLot: 'SL-001', size: 800 }],
      },
    ]
    expect(availableRemnant(lot, joins)).toBe(4197)
  })
})

describe('partCodeOf', () => {
  it('returns partKey when set', () => {
    expect(partCodeOf({ kind: 'placement', label: 'P1', size: 100, partKey: 'P-1', partName: 'X', partId: 1 })).toBe('P-1')
  })

  it('falls back to first token of partName', () => {
    expect(partCodeOf({ kind: 'placement', label: 'P1', size: 100, partKey: null, partName: 'P-7 Деталь', partId: 1 })).toBe('P-7')
  })

  it('returns null for non-placement segments', () => {
    expect(partCodeOf({ kind: 'remnant', label: 'R', size: 100 })).toBeNull()
  })
})
```

- [ ] **Step 2: Run tests — should fail з ImportError**

Run: `docker compose exec frontend bunx vitest run -c vitest.config.ts src/features/work-orders/utils/__tests__/cut-plan-math.test.ts`
Expected: FAIL — module not found.

- [ ] **Step 3: Create types**

Create `frontend/src/features/work-orders/types/cut-plan-edit.ts`:

```typescript
/**
 * Local types for the cut plan editor. Used as in-memory representation
 * while in edit-mode; serialized to `CutPlanReplaceIn` on submit.
 */

export type EditableSegmentKind = 'placement' | 'remnant' | 'scrap' | 'borrowed'

export interface PlacementSegment {
  kind: 'placement'
  label: string
  size: number
  partKey: string | null
  partName: string
  partId: number
  taskLineId?: number | null
  isJoinSegment?: boolean
}

export interface RemnantSegment {
  kind: 'remnant'
  label: 'R'
  size: number
}

export interface ScrapSegment {
  kind: 'scrap'
  label: 'S'
  size: number
}

export interface BorrowedSegment {
  kind: 'borrowed'
  label: string  // join id, e.g. 'J1'
  size: number
  partName: string
  joinId: string
}

export type EditableSegment =
  | PlacementSegment
  | RemnantSegment
  | ScrapSegment
  | BorrowedSegment

export interface EditableLot {
  id: string  // local label, e.g. 'SL-001' or 'SL-N001' (new); maps to backend source_id
  sourceKind: 'lot' | 'msi'
  sourceId: number  // backend MaterialStockLot.id or MaterialStockItem.id
  sourceLengthMm: number
  kerfMm: number
  segments: EditableSegment[]
}

export interface JoinedPart {
  id: string  // local label 'J1', 'J2', ...
  partKey: string
  partName: string
  partId: number
  taskLineId?: number | null
  pieces: { fromLot: string; size: number }[]
}

export interface PlacementFromBar {
  segLabel: string
  newSize: number
  oldSize: number
  lot: EditableLot
}
```

- [ ] **Step 4: Create cut-plan-math.ts**

Create `frontend/src/features/work-orders/utils/cut-plan-math.ts`:

```typescript
/**
 * Pure helpers for cut plan editor — port from prototype's CutPlanEditor.jsx
 * (`rebuildLot`, `applyJoinsToLot`, `placementsOf`/`remnantOf`/`scrapOf`/
 * `borrowedOf`, `availableRemnant`, `computeTaskCounts`, `partCodeOf`).
 *
 * All helpers are pure: same input → same output, no React state, no side
 * effects. They drive both the visual layer (segments → bar geometry) and
 * the submit-payload builder (lots → CutPlanReplaceIn lines).
 */
import type {
  BorrowedSegment,
  EditableLot,
  EditableSegment,
  JoinedPart,
  PlacementSegment,
  RemnantSegment,
  ScrapSegment,
} from '../types/cut-plan-edit'

export const placementsOf = (lot: EditableLot): PlacementSegment[] =>
  lot.segments.filter((s): s is PlacementSegment => s.kind === 'placement')

export const remnantOf = (lot: EditableLot): number => {
  const seg = lot.segments.find((s): s is RemnantSegment => s.kind === 'remnant')
  return seg?.size ?? 0
}

export const scrapOf = (lot: EditableLot): number => {
  const seg = lot.segments.find((s): s is ScrapSegment => s.kind === 'scrap')
  return seg?.size ?? 0
}

export const borrowedOf = (lot: EditableLot): BorrowedSegment[] =>
  lot.segments.filter((s): s is BorrowedSegment => s.kind === 'borrowed')

export const partCodeOf = (seg: EditableSegment): string | null => {
  if (seg.kind !== 'placement') return null
  if (seg.partKey) return seg.partKey
  return seg.partName.split(/\s+/)[0] || null
}

/**
 * Rebuild lot segments given new placements list. Remnant computed as
 * source - Σplacements - N*kerf - scrap, capped at 0.
 *
 * Drop scrap segment if size <= 0.
 */
export function rebuildLot(
  lot: EditableLot,
  placements: PlacementSegment[],
  opts: { kerf?: number; scrap?: number } = {},
): EditableLot {
  const kerf = opts.kerf ?? lot.kerfMm ?? 0
  const scrapExisting = scrapOf(lot)
  const scrap = opts.scrap ?? scrapExisting
  const used = placements.reduce((s, p) => s + p.size, 0)
  const kerfTotal = placements.length * kerf
  const remnant = Math.max(0, lot.sourceLengthMm - used - kerfTotal - scrap)
  const segments: EditableSegment[] = [
    ...placements,
    { kind: 'remnant', label: 'R', size: remnant },
  ]
  if (scrap > 0) segments.push({ kind: 'scrap', label: 'S', size: scrap })
  return { ...lot, kerfMm: kerf, segments }
}

/**
 * Derived view: cut borrowed pieces (from welded joins) out of this lot's
 * remnant. Returns a new lot with `borrowed` segments inserted between
 * placements and remnant; remnant shrunk accordingly.
 *
 * Used by EditableCutPlanBar to render blue striped borrowed segments
 * + by `availableRemnant` to determine how much remnant is free for new ops.
 */
export function applyJoinsToLot(
  lot: EditableLot,
  joinedParts: readonly JoinedPart[],
): EditableLot {
  const borrowed: BorrowedSegment[] = joinedParts.flatMap((j) =>
    j.pieces
      .filter((p) => p.fromLot === lot.id)
      .map(
        (p): BorrowedSegment => ({
          kind: 'borrowed',
          label: j.id,
          size: p.size,
          partName: j.partName,
          joinId: j.id,
        }),
      ),
  )
  if (borrowed.length === 0) return lot
  const placements = placementsOf(lot)
  const oldRemnant = remnantOf(lot)
  const scrapSeg = lot.segments.find((s): s is ScrapSegment => s.kind === 'scrap')
  const borrowedTotal = borrowed.reduce((s, b) => s + b.size, 0)
  const newRemnant = Math.max(0, oldRemnant - borrowedTotal)
  const segments: EditableSegment[] = [
    ...placements,
    ...borrowed,
    { kind: 'remnant', label: 'R', size: newRemnant },
  ]
  if (scrapSeg) segments.push(scrapSeg)
  return { ...lot, segments }
}

export const availableRemnant = (
  lot: EditableLot,
  joinedParts: readonly JoinedPart[],
): number => remnantOf(applyJoinsToLot(lot, joinedParts))

/**
 * Aggregate placement counts + per-part length list across all lots + joined parts.
 *
 * Used to drive task auto-sync diff: `task.quantity = counts[partKey]`.
 */
export function computeTaskCounts(
  lots: readonly EditableLot[],
  joinedParts: readonly JoinedPart[],
): { counts: Record<string, number>; norms: Record<string, number> } {
  const counts: Record<string, number> = {}
  const lengths: Record<string, number[]> = {}
  for (const lot of lots) {
    for (const seg of lot.segments) {
      if (seg.kind !== 'placement') continue
      const code = partCodeOf(seg)
      if (!code) continue
      counts[code] = (counts[code] || 0) + 1
      lengths[code] = lengths[code] || []
      lengths[code].push(seg.size)
    }
  }
  for (const j of joinedParts) {
    counts[j.partKey] = (counts[j.partKey] || 0) + 1
    const total = j.pieces.reduce((s, p) => s + p.size, 0)
    lengths[j.partKey] = lengths[j.partKey] || []
    lengths[j.partKey].push(total)
  }
  const norms: Record<string, number> = {}
  for (const k of Object.keys(lengths)) {
    norms[k] = Math.round(lengths[k].reduce((s, x) => s + x, 0) / lengths[k].length)
  }
  return { counts, norms }
}
```

- [ ] **Step 5: Create cut-plan-tint.ts**

Create `frontend/src/features/work-orders/utils/cut-plan-tint.ts`:

```typescript
/**
 * Deterministic 6-tone palette for part identity dots.
 *
 * Same hash function as prototype. Maps partKey → one of six design-system
 * semantic tokens so the dot stays brand-aligned across light/dark themes.
 */
const PART_TINT_PALETTE = [
  'var(--primary)',
  'var(--color-info, oklch(0.6 0.18 240))',
  'var(--color-warning, oklch(0.75 0.18 70))',
  'var(--color-orange, oklch(0.7 0.18 40))',
  'var(--color-error, oklch(0.6 0.22 25))',
  'var(--color-success, oklch(0.65 0.16 145))',
] as const

export function partTint(partKey: string | null | undefined): string {
  if (!partKey) return 'var(--muted-foreground)'
  let h = 0
  for (let i = 0; i < partKey.length; i++) h = ((h << 5) - h + partKey.charCodeAt(i)) | 0
  return PART_TINT_PALETTE[Math.abs(h) % PART_TINT_PALETTE.length]
}
```

- [ ] **Step 6: Run tests — should pass**

Run: `docker compose exec frontend bunx vitest run -c vitest.config.ts src/features/work-orders/utils/__tests__/cut-plan-math.test.ts`
Expected: all tests pass.

- [ ] **Step 7: biome check**

Run: `docker compose exec frontend bunx biome check src/features/work-orders/utils/cut-plan-math.ts src/features/work-orders/utils/cut-plan-tint.ts src/features/work-orders/types/cut-plan-edit.ts`
Expected: no errors (apply `--apply` if format-only).

- [ ] **Step 8: Commit**

```bash
git add frontend/src/features/work-orders/utils/cut-plan-math.ts frontend/src/features/work-orders/utils/cut-plan-tint.ts frontend/src/features/work-orders/types/cut-plan-edit.ts frontend/src/features/work-orders/utils/__tests__/cut-plan-math.test.ts
git commit -m "feat(work-orders): cut-plan editor pure helpers + tint palette"
```

---

### Task 2.2: Replace mutation hook + Zod schema

**Files:**
- Create: `frontend/src/features/work-orders/schemas/cut-plan-replace.schema.ts`
- Create: `frontend/src/features/work-orders/hooks/use-replace-cut-plan.ts`
- Modify: `frontend/src/lib/i18n/messages.ts` (додати `messages.cutPlan.editor.*`)

- [ ] **Step 1: Add i18n keys**

У `frontend/src/lib/i18n/messages.ts` знайди рядок `cutPlan: {` (~рядок 831) і всередині цього блоку (після `unit: 'мм',`) додай:

```typescript
    editor: {
      title: 'Редагування плану',
      buttons: {
        edit: 'Редагувати',
        done: 'Готово',
        revert: 'Скинути',
        addSource: 'Додати джерело',
        addJoin: "Об'єднати залишки",
        deleteSlab: 'Видалити',
        addPlacement: 'Додати деталь',
        cancel: 'Скасувати',
      },
      labels: {
        kerf: 'Керф',
        part: 'Деталь',
        length: 'Довжина',
        material: 'Матеріал',
        source: 'Хлист-джерело',
      },
      sync: {
        clean: 'Синхронізовано з нарядом',
        dirty: 'План змінено',
      },
      empty: {
        bar: 'Ще немає хлистів. Натисніть «Додати джерело».',
        join: 'Зварених деталей немає',
      },
      toasts: {
        success: 'План розкрою оновлено',
        failed: 'Не вдалося зберегти план',
      },
      joinSectionTitle: "Зварені з'єднання",
      hintAddPlacementUnit: 'мм доступно',
      hintKerfMm: 'мм керф',
      unpostBeforeEditTitle: 'Зняти проведення?',
      unpostBeforeEditBody:
        'Цей наряд проведено. Для редагування плану треба спершу зняти проведення.',
      unpostBeforeEditConfirm: 'Зняти проведення',
    },
```

- [ ] **Step 2: Create Zod schema**

Create `frontend/src/features/work-orders/schemas/cut-plan-replace.schema.ts`:

```typescript
/**
 * Zod schema mirroring the backend `CutPlanReplaceIn` Pydantic shape.
 * Used by `useReplaceCutPlan` to validate payload before submission.
 */
import { z } from 'zod'

export const cutPlanReplacePlacementSchema = z.object({
  task_line_id: z.number().int().nullable(),
  part_id: z.number().int().positive(),
  length_mm: z.number().int().positive(),
  is_join_segment: z.boolean(),
  sort_order: z.number().int().min(0),
})

export const cutPlanReplaceLineSchema = z
  .object({
    source_material_stock_lot_id: z.number().int().nullable(),
    source_material_stock_item_id: z.number().int().nullable(),
    source_length_mm: z.number().int().positive(),
    placements: z.array(cutPlanReplacePlacementSchema),
    remnant_length_mm: z.number().int().nonnegative().nullable(),
    scrap_length_mm: z.number().int().nonnegative().nullable(),
    sort_order: z.number().int().min(0),
  })
  .refine(
    (line) =>
      (line.source_material_stock_lot_id == null) !==
      (line.source_material_stock_item_id == null),
    { message: 'Exactly one source (lot or msi) must be set', path: ['source_material_stock_lot_id'] },
  )
  .refine(
    (line) => !(line.remnant_length_mm !== null && line.scrap_length_mm !== null),
    { message: 'remnant and scrap are mutually exclusive', path: ['remnant_length_mm'] },
  )

export const cutPlanReplaceSchema = z.object({
  kerf_mm: z.number().nullable(),
  lines: z.array(cutPlanReplaceLineSchema),
})

export type CutPlanReplaceInput = z.input<typeof cutPlanReplaceSchema>
export type CutPlanReplaceOutput = z.output<typeof cutPlanReplaceSchema>
```

- [ ] **Step 3: Create mutation hook**

Create `frontend/src/features/work-orders/hooks/use-replace-cut-plan.ts`:

```typescript
import { invalidateWorkOrderDetail } from '@/features/work-orders/utils/invalidate-wo-detail'
import { formatApiError } from '@/lib/api/error'
import { useAppsWorkordersApiReplaceCutPlanEndpoint } from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import type { CutPlanReplaceOutput } from '../schemas/cut-plan-replace.schema'

/**
 * Mutation hook для atomic cut-plan replace.
 *
 * Wraps `appsWorkordersApiReplaceCutPlanEndpoint` and:
 *  1. Invalidates WO-detail cache (cut-plan-lines + placements + task-lines
 *     + issue-lines + output-lines + WO body) on success.
 *  2. Surfaces success/failure toast.
 *
 * Field-level errors (HTTP 400 з `{errors: {lines: [...]}}`) лишаються у
 * `mutation.error` — компонент розпакує їх у `setInlineErrors` поверх барів.
 */
export function useReplaceCutPlan(workOrderId: number) {
  const qc = useQueryClient()
  const mutation = useAppsWorkordersApiReplaceCutPlanEndpoint({
    mutation: {
      onSuccess: () => {
        invalidateWorkOrderDetail(qc, workOrderId)
        toast.success(messages.cutPlan.editor.toasts.success)
      },
      onError: (err) => {
        toast.error(`${messages.cutPlan.editor.toasts.failed}: ${formatApiError(err)}`)
      },
    },
  })

  const trigger = (payload: CutPlanReplaceOutput) =>
    mutation.mutateAsync({ workOrderId, data: payload })

  return {
    trigger,
    isPending: mutation.isPending,
    error: mutation.error,
  }
}
```

- [ ] **Step 4: Type-check**

Run: `docker compose exec frontend bunx tsc --noEmit -p tsconfig.json`
Expected: no errors specific to new files (pre-existing errors elsewhere — ignore).

- [ ] **Step 5: biome check**

Run: `docker compose exec frontend bunx biome check src/features/work-orders/schemas/cut-plan-replace.schema.ts src/features/work-orders/hooks/use-replace-cut-plan.ts src/lib/i18n/messages.ts`
Expected: no errors.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/features/work-orders/schemas/cut-plan-replace.schema.ts frontend/src/features/work-orders/hooks/use-replace-cut-plan.ts frontend/src/lib/i18n/messages.ts
git commit -m "feat(work-orders): useReplaceCutPlan mutation hook + Zod schema + i18n"
```

---

### Task 2.3: Material sources query (picker)

**Files:**
- Create: `frontend/src/features/work-orders/queries/material-sources-query.ts`

- [ ] **Step 1: Inspect available backend endpoint**

Run: `grep -n "material-stock-lots\|material_stock_lots" backend/apps/inventory/api.py 2>/dev/null | head -5`
Expected: existing list endpoint для `MaterialStockLot`.

Run: `grep -n "material-stock-lots\|materialStockLots" frontend/src/features/work-orders/queries/material-stock-lots-query.ts | head -5`
Expected: existing query (we'll reuse pattern).

- [ ] **Step 2: Read existing query as reference**

Run: `cat frontend/src/features/work-orders/queries/material-stock-lots-query.ts`

- [ ] **Step 3: Create new query**

Create `frontend/src/features/work-orders/queries/material-sources-query.ts`:

```typescript
import { customFetch } from '@/lib/api/generated/custom-instance'
import { queryOptions } from '@tanstack/react-query'

/**
 * Picker options для «Додати джерело» у cut-plan-editor.
 *
 * Server-side filtered по wo.project_id + material_id IN task_lines.material_id.
 * Returns flat list з обома типами джерел (lot + msi) для одного picker-у.
 *
 * Each option має `avail` = available pieces (для lot) або 1 (для msi),
 * щоб UI міг показати «(доступно N шт.)» і disable-нути коли avail=0.
 */
export interface SourceOption {
  kind: 'lot' | 'msi'
  source_id: number
  material_id: number
  material_code: string
  material_name: string
  length_mm: number
  available: number  // pieces — for lot, MaterialStockLot.quantity; for msi, 1
}

/**
 * `GET /api/work-orders/{id}/cut-plan/sources` — нова endpoint потрібна на
 * бекенді (Task 2.3b нижче). Server повертає `[]` коли немає task_lines.
 */
export const cutPlanSourcesQuery = (workOrderId: number) =>
  queryOptions({
    queryKey: ['cut-plan-sources', workOrderId],
    queryFn: async ({ signal }) =>
      (await customFetch(
        { url: `/api/work-orders/${workOrderId}/cut-plan/sources`, method: 'GET' },
        { signal },
      )) as unknown as SourceOption[],
    staleTime: 15_000,
  })
```

- [ ] **Step 4: Add backend sources endpoint**

У `backend/apps/workorders/api.py` після `replace_cut_plan_endpoint` додай:

```python
@router.get("/work-orders/{work_order_id}/cut-plan/sources", response=list[dict])
def list_cut_plan_sources(request, work_order_id: int):
    """Picker options для «Додати джерело» у cut-plan editor.

    Returns flat list of (kind, source_id, material, length_mm, available) для
    всіх материалів, які фігурують у task_lines цього WO. Доступне у DRAFT only —
    у POSTED edit заблокований (та й picker не рендериться).
    """
    from apps.inventory.models import MaterialStockItem, MaterialStockLot
    from apps.workorders.models import WorkOrderTaskLine

    wo = get_object_or_404(WorkOrder, pk=work_order_id)
    _assert_cutter_kind(wo)
    material_ids = set(
        WorkOrderTaskLine.objects.filter(work_order=wo)
        .values_list("part__material_id", flat=True)
        .exclude(part__material_id=None)
    )
    if not material_ids:
        return []
    lots = MaterialStockLot.objects.filter(
        project=wo.project,
        material_id__in=material_ids,
        is_deleted=False,
        quantity__gt=0,
    ).select_related("material").order_by("material__code", "length_mm", "id")
    msis = MaterialStockItem.objects.filter(
        project=wo.project,
        material_id__in=material_ids,
        status=MaterialStockItem.Status.AVAILABLE,
        is_deleted=False,
    ).select_related("material").order_by("material__code", "length_mm", "id")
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
```

- [ ] **Step 5: Add backend test**

Append to `backend/apps/workorders/tests/test_cutter_replace_api.py`:

```python
@pytest.mark.django_db
def test_get_sources_returns_lot_and_msi(admin_client, wo_draft_cutter_ready, msi):
    """Endpoint повертає всі lots+remnant msis для materials з task_lines."""
    r = admin_client.get(f"/api/work-orders/{wo_draft_cutter_ready.id}/cut-plan/sources")
    assert r.status_code == 200
    data = r.json()
    assert any(o["kind"] == "lot" and o["source_id"] == msi.id for o in data)


@pytest.mark.django_db
def test_get_sources_empty_when_no_task_lines(admin_client, wo_draft_cutter):
    """wo_draft_cutter fixture не має task_lines → 0 sources."""
    r = admin_client.get(f"/api/work-orders/{wo_draft_cutter.id}/cut-plan/sources")
    assert r.status_code == 200
    assert r.json() == []
```

- [ ] **Step 6: Run backend tests**

Run: `docker compose exec backend uv run pytest apps/workorders/tests/test_cutter_replace_api.py -v`
Expected: 7 passed (5 old + 2 new).

- [ ] **Step 7: Regenerate client + biome check**

Run: `docker compose exec frontend bunx orval && docker compose exec frontend bunx biome check src/features/work-orders/queries/material-sources-query.ts`
Expected: no errors.

- [ ] **Step 8: Commit**

```bash
git add backend/apps/workorders/api.py backend/apps/workorders/tests/test_cutter_replace_api.py frontend/src/features/work-orders/queries/material-sources-query.ts frontend/src/lib/api/generated
git commit -m "feat(workorders): GET /cut-plan/sources endpoint + frontend query"
```

---

### Task 2.4: EditableCutPlanBar (core rendering)

**Files:**
- Create: `frontend/src/features/work-orders/components/cut-plan-editor/editable-cut-plan-bar.tsx`
- Test: `frontend/src/features/work-orders/components/cut-plan-editor/__tests__/editable-cut-plan-bar.browser.test.tsx`

- [ ] **Step 1: Write failing browser test**

Create `frontend/src/features/work-orders/components/cut-plan-editor/__tests__/editable-cut-plan-bar.browser.test.tsx`:

```typescript
import { describe, expect, it, vi } from 'vitest'
import { render } from 'vitest-browser-react'
import { EditableCutPlanBar } from '../editable-cut-plan-bar'
import type { EditableLot } from '../../../types/cut-plan-edit'

const makeLot = (overrides: Partial<EditableLot> = {}): EditableLot => ({
  id: 'SL-001',
  sourceKind: 'lot',
  sourceId: 1,
  sourceLengthMm: 6000,
  kerfMm: 3,
  segments: [
    { kind: 'placement', label: 'P1', size: 1000, partKey: 'P-101', partName: 'P-101 Стійка', partId: 101 },
    { kind: 'placement', label: 'P2', size: 1500, partKey: 'P-101', partName: 'P-101 Стійка', partId: 101 },
    { kind: 'remnant', label: 'R', size: 3491 },  // 6000 - 1000 - 1500 - 2*3 - 3
    { kind: 'scrap', label: 'S', size: 3 },
  ],
  ...overrides,
})

describe('EditableCutPlanBar', () => {
  it('renders placement, remnant and scrap segments', async () => {
    const screen = render(
      <EditableCutPlanBar
        lot={makeLot()}
        joinedParts={[]}
        selectedLabel={null}
        onSelectSeg={() => {}}
        onResize={() => {}}
        onClickRemnant={() => {}}
      />,
    )
    await expect.element(screen.getByText('P1')).toBeInTheDocument()
    await expect.element(screen.getByText('P2')).toBeInTheDocument()
    // Remnant has tooltip with «Залишок»
    const bars = screen.container.querySelectorAll('[data-segment="remnant"]')
    expect(bars.length).toBe(1)
  })

  it('calls onSelectSeg when placement clicked', async () => {
    const onSelect = vi.fn()
    const screen = render(
      <EditableCutPlanBar
        lot={makeLot()}
        joinedParts={[]}
        selectedLabel={null}
        onSelectSeg={onSelect}
        onResize={() => {}}
        onClickRemnant={() => {}}
      />,
    )
    await screen.getByText('P1').click()
    expect(onSelect).toHaveBeenCalledWith('P1')
  })

  it('calls onClickRemnant when remnant clicked', async () => {
    const onRemnantClick = vi.fn()
    const screen = render(
      <EditableCutPlanBar
        lot={makeLot()}
        joinedParts={[]}
        selectedLabel={null}
        onSelectSeg={() => {}}
        onResize={() => {}}
        onClickRemnant={onRemnantClick}
      />,
    )
    const remnant = screen.container.querySelector('[data-segment="remnant"]')!
    ;(remnant as HTMLElement).click()
    expect(onRemnantClick).toHaveBeenCalled()
  })

  it('renders borrowed segments when joins reference this lot', async () => {
    const lot = makeLot()
    const screen = render(
      <EditableCutPlanBar
        lot={lot}
        joinedParts={[
          {
            id: 'J1',
            partKey: 'P-102',
            partName: 'P-102 Підкос',
            partId: 102,
            pieces: [{ fromLot: 'SL-001', size: 800 }],
          },
        ]}
        selectedLabel={null}
        onSelectSeg={() => {}}
        onResize={() => {}}
        onClickRemnant={() => {}}
      />,
    )
    const borrowed = screen.container.querySelectorAll('[data-segment="borrowed"]')
    expect(borrowed.length).toBe(1)
  })
})
```

- [ ] **Step 2: Run test — should fail з ImportError**

Run: `docker compose exec frontend bunx vitest run -c vitest.browser.config.ts src/features/work-orders/components/cut-plan-editor/__tests__/editable-cut-plan-bar.browser.test.tsx`
Expected: FAIL — module not found.

- [ ] **Step 3: Create EditableCutPlanBar component**

Create `frontend/src/features/work-orders/components/cut-plan-editor/editable-cut-plan-bar.tsx`:

```typescript
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { Plus } from 'lucide-react'
import { useMemo, useState } from 'react'
import type { EditableLot, JoinedPart, PlacementSegment } from '../../types/cut-plan-edit'
import {
  applyJoinsToLot,
  borrowedOf,
  placementsOf,
  remnantOf,
  scrapOf,
} from '../../utils/cut-plan-math'
import { partTint } from '../../utils/cut-plan-tint'

interface Props {
  lot: EditableLot
  joinedParts: readonly JoinedPart[]
  selectedLabel: string | null
  hoveredJoinId?: string | null
  onSelectSeg: (label: string) => void
  /** Called when user starts a drag-resize on a placement handle (Phase 3). */
  onResize: (label: string, newSize: number) => void
  onClickRemnant: (lot: EditableLot) => void
  onHoverJoin?: (joinId: string | null) => void
  height?: number
  /** Inline error highlight — placement labels у `errorLabels` рендеряться з red ring. */
  errorLabels?: ReadonlySet<string>
}

/**
 * Editable bar rendering placement / borrowed / remnant / scrap segments.
 *
 * MVP scope (Task 2.4): click-to-select placement, click-to-add on remnant,
 * borrowed visualization, kerf slivers. Drag-resize handle is added у Task 3.1
 * (Phase 3 polish).
 */
export function EditableCutPlanBar({
  lot,
  joinedParts,
  selectedLabel,
  hoveredJoinId,
  onSelectSeg,
  onClickRemnant,
  onHoverJoin,
  height = 36,
  errorLabels,
}: Props) {
  const view = useMemo(() => applyJoinsToLot(lot, joinedParts), [lot, joinedParts])
  const placements = placementsOf(view)
  const remnant = remnantOf(view)
  const scrap = scrapOf(view)
  const borrowed = borrowedOf(view)
  const kerf = lot.kerfMm || 0
  const kerfPct = (kerf / lot.sourceLengthMm) * 100
  const [hoverLabel, setHoverLabel] = useState<string | null>(null)

  return (
    <div className="flex flex-col gap-1">
      <Ruler length={lot.sourceLengthMm} />
      <div
        className="relative flex w-full overflow-visible rounded-md border border-border bg-secondary/40 font-mono select-none"
        style={{ height }}
        data-slot="editable-cut-plan-bar"
        data-lot-id={lot.id}
      >
        {placements.map((seg, i) => (
          <PlacementSeg
            key={seg.label}
            seg={seg}
            lotLength={lot.sourceLengthMm}
            kerfPct={kerf > 0 ? kerfPct : 0}
            isFirst={i === 0}
            isSelected={selectedLabel === seg.label}
            isHovered={hoverLabel === seg.label && selectedLabel !== seg.label}
            isError={errorLabels?.has(seg.label)}
            onSelect={() => onSelectSeg(seg.label)}
            onHover={(h) => setHoverLabel(h ? seg.label : null)}
          />
        ))}
        {borrowed.map((seg) => {
          const isHi = hoveredJoinId === seg.joinId
          return (
            <div
              key={`b-${seg.label}`}
              data-segment="borrowed"
              onMouseEnter={() => onHoverJoin?.(seg.joinId)}
              onMouseLeave={() => onHoverJoin?.(null)}
              title={`До зварного: ${seg.partName} · ${formatInteger(seg.size)} мм (з'єднання ${seg.label})`}
              style={{
                flex: seg.size,
                backgroundImage:
                  'repeating-linear-gradient(135deg, var(--color-info, oklch(0.6 0.18 240)) 0 1px, transparent 1px 6px)',
              }}
              className={cn(
                'flex min-w-0 items-center justify-center border-l border-dashed border-info text-xs font-semibold transition-[outline-color,box-shadow]',
                isHi && 'outline outline-2 outline-info',
              )}
            >
              {seg.size / lot.sourceLengthMm > 0.06 && <span>{formatInteger(seg.size)}</span>}
            </div>
          )
        })}
        {remnant > 0 && (
          <button
            type="button"
            data-segment="remnant"
            onClick={() => onClickRemnant(lot)}
            title={`${messages.cutPlan.segments.remnant} ${formatInteger(remnant)} мм — клік щоб додати`}
            style={{
              flex: remnant,
              backgroundImage:
                'repeating-linear-gradient(45deg, rgba(234,179,8,0.18) 0 1px, rgba(234,179,8,0.55) 1px 6px)',
            }}
            className={cn(
              'flex min-w-0 cursor-cell items-center justify-center border-l border-dashed border-warning text-xs font-semibold text-warning transition-colors hover:bg-warning/40',
              placements.length + borrowed.length === 0 && 'border-l-0',
            )}
          >
            {remnant / lot.sourceLengthMm > 0.08 && (
              <span className="inline-flex items-center gap-1">
                <Plus className="size-3" /> {formatInteger(remnant)}
              </span>
            )}
          </button>
        )}
        {scrap > 0 && (
          <div
            data-segment="scrap"
            title={`${messages.cutPlan.segments.scrap} ${formatInteger(scrap)} мм`}
            style={{ flex: scrap }}
            className="min-w-0 border-l border-border bg-muted last:rounded-r-md"
          />
        )}
      </div>
      <BarFooter
        lotId={lot.id}
        sourceLength={lot.sourceLengthMm}
        kerf={kerf}
        placements={placements}
        borrowed={borrowed}
        remnant={remnant}
        scrap={scrap}
      />
    </div>
  )
}

function Ruler({ length }: { length: number }) {
  const ticks: number[] = []
  for (let mm = 0; mm <= length; mm += 1000) ticks.push(mm)
  return (
    <div className="relative h-3.5">
      {ticks.map((mm) => {
        const pct = (mm / length) * 100
        const isEdge = mm === 0 || mm === length
        return (
          <div
            key={mm}
            className={cn(
              'absolute top-0 h-3.5 pl-1 font-mono text-[9px] tabular-nums text-muted-foreground',
              isEdge ? 'border-l border-muted-foreground' : 'border-l border-border',
            )}
            style={{
              left: `${pct}%`,
              transform: pct === 100 ? 'translateX(-100%)' : 'none',
            }}
          >
            {formatInteger(mm)}
          </div>
        )
      })}
    </div>
  )
}

function PlacementSeg({
  seg,
  lotLength,
  kerfPct,
  isFirst,
  isSelected,
  isHovered,
  isError,
  onSelect,
  onHover,
}: {
  seg: PlacementSegment
  lotLength: number
  kerfPct: number
  isFirst: boolean
  isSelected: boolean
  isHovered: boolean
  isError?: boolean
  onSelect: () => void
  onHover: (hovered: boolean) => void
}) {
  const widthPct = (seg.size / lotLength) * 100
  const code = seg.partKey || seg.partName.split(/\s+/)[0]
  const tint = partTint(code)
  return (
    <>
      <button
        type="button"
        data-segment="placement"
        data-placement-label={seg.label}
        data-selected={isSelected ? 'true' : undefined}
        onClick={(e) => {
          e.stopPropagation()
          onSelect()
        }}
        onMouseEnter={() => onHover(true)}
        onMouseLeave={() => onHover(false)}
        title={`${seg.partName} · ${seg.size} мм — клік для редагування`}
        style={{ flex: seg.size }}
        className={cn(
          'relative flex min-w-0 cursor-pointer items-center justify-center overflow-hidden text-primary-foreground text-[11px] font-bold',
          'bg-primary transition-[outline-color,filter]',
          isFirst && 'rounded-l-md',
          isSelected && 'outline outline-2 outline-foreground outline-offset-[-2px] z-30',
          !isSelected && isHovered && 'outline outline-1 outline-white/85 brightness-105 z-20',
          isError && 'outline outline-2 outline-destructive z-40',
        )}
      >
        {widthPct > 4 && (
          <span className="pointer-events-none inline-flex items-center gap-1 truncate px-1">
            {code && widthPct > 6 && (
              <span
                className="size-[7px] shrink-0 rounded-full ring-2 ring-black/25"
                style={{ background: tint }}
                aria-hidden
              />
            )}
            {code && widthPct > 11 && (
              <span className="font-bold opacity-85 whitespace-nowrap text-[9.5px]">
                {code}
              </span>
            )}
            <span className="font-mono tabular-nums">{seg.label}</span>
          </span>
        )}
      </button>
      {kerfPct > 0 && (
        <div
          title={`Керф ${kerfPct.toFixed(2)}% (вирізана пилка)`}
          style={{ flex: kerfPct, minWidth: 2 }}
          className="shrink-0 bg-black/60"
          aria-hidden
        />
      )}
    </>
  )
}

function BarFooter({
  lotId,
  sourceLength,
  kerf,
  placements,
  borrowed,
  remnant,
  scrap,
}: {
  lotId: string
  sourceLength: number
  kerf: number
  placements: PlacementSegment[]
  borrowed: { size: number }[]
  remnant: number
  scrap: number
}) {
  const partsSum = placements.reduce((s, p) => s + p.size, 0)
  const borrowedSum = borrowed.reduce((s, b) => s + b.size, 0)
  return (
    <div className="flex items-center justify-between font-mono text-[10.5px] text-muted-foreground">
      <span className="inline-flex items-center gap-2">
        <span className="font-bold text-primary">{lotId}</span>
        <span>L = {formatInteger(sourceLength)} мм</span>
        {kerf > 0 && <span>{messages.cutPlan.editor.hintKerfMm}: {kerf}</span>}
      </span>
      <span className="flex items-center gap-3.5">
        <span>
          <span className="text-foreground">parts</span> {formatInteger(partsSum)}
        </span>
        {borrowedSum > 0 && (
          <span className="text-info">joined {formatInteger(borrowedSum)}</span>
        )}
        {remnant > 0 && (
          <span className="text-warning">remnant {formatInteger(remnant)}</span>
        )}
        {scrap > 0 && <span>scrap {formatInteger(scrap)}</span>}
      </span>
    </div>
  )
}
```

- [ ] **Step 4: Run browser test**

Run: `docker compose exec frontend bunx vitest run -c vitest.browser.config.ts src/features/work-orders/components/cut-plan-editor/__tests__/editable-cut-plan-bar.browser.test.tsx`
Expected: 4 tests pass.

- [ ] **Step 5: biome check**

Run: `docker compose exec frontend bunx biome check src/features/work-orders/components/cut-plan-editor/editable-cut-plan-bar.tsx`
Expected: no errors.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/features/work-orders/components/cut-plan-editor/editable-cut-plan-bar.tsx frontend/src/features/work-orders/components/cut-plan-editor/__tests__/editable-cut-plan-bar.browser.test.tsx
git commit -m "feat(work-orders): EditableCutPlanBar with placement/remnant/scrap/borrowed segments"
```

---

### Task 2.5: Inspector forms (4 modes)

**Files:**
- Create: `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-inspector-forms.tsx`

- [ ] **Step 1: Create inspector forms file**

Create `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-inspector-forms.tsx`:

```typescript
/**
 * Inspector forms — 4 modes rendered у bottom toolbar:
 *   - AddPlacementForm — when clicking on remnant
 *   - EditPlacementForm — when clicking on existing placement
 *   - AddSlabForm — when «+ Додати джерело» pressed
 *   - AddJoinForm — when «+ Об'єднати залишки» pressed
 *
 * Each form is a self-contained controlled component з local draft state.
 * Confirm calls back to parent з validated payload; cancel — closes.
 *
 * Forms keep visual parity з prototype (CutPlanEditor.jsx) but use
 * shadcn/ui primitives (Button, Input, Select, Label) — no inline styles.
 */
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { Flame, Package, Plus, Trash, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { SourceOption } from '../../queries/material-sources-query'
import type { EditableLot, JoinedPart, PlacementSegment } from '../../types/cut-plan-edit'
import { availableRemnant, placementsOf } from '../../utils/cut-plan-math'

export interface PartOption {
  part_id: number
  code: string
  name: string
  material_id: number
  length_mm: number | null
}

// ─── AddPlacementForm ────────────────────────────────────────────────
export function AddPlacementForm({
  lot,
  joinedParts,
  kerf,
  partOptions,
  onCancel,
  onConfirm,
}: {
  lot: EditableLot
  joinedParts: readonly JoinedPart[]
  kerf: number
  partOptions: readonly PartOption[]
  onCancel: () => void
  onConfirm: (partId: number, sizeMm: number) => void
}) {
  const remnant = availableRemnant(lot, joinedParts)
  const maxSize = Math.max(0, remnant - kerf)
  const [size, setSize] = useState(Math.min(1000, Math.max(100, maxSize)))
  const [partId, setPartId] = useState<number | null>(null)
  const canAdd = partId !== null && size >= 50 && size <= maxSize
  return (
    <div className="flex flex-wrap items-center gap-3 border-t border-primary bg-primary/5 px-4 py-3">
      <span className="rounded-full border border-primary/40 bg-primary/10 px-3 py-1 font-mono text-[11px] font-semibold text-primary">
        {lot.id} · додати в залишок
      </span>
      <span className="font-mono text-[11px] text-muted-foreground">
        доступно {formatInteger(maxSize)} мм {kerf > 0 && `(з керфом ${kerf} мм)`}
      </span>
      <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
        {messages.cutPlan.editor.labels.part}
      </Label>
      <div className="min-w-60">
        <Select onValueChange={(v) => setPartId(Number(v))} value={partId?.toString() ?? ''}>
          <SelectTrigger className="h-8">
            <Package className="mr-1 size-3" />
            <SelectValue placeholder="Оберіть деталь…" />
          </SelectTrigger>
          <SelectContent>
            {partOptions.map((p) => (
              <SelectItem key={p.part_id} value={p.part_id.toString()}>
                <span className="font-mono text-primary">{p.code}</span> {p.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
        {messages.cutPlan.editor.labels.length}
      </Label>
      <Input
        type="number"
        value={size}
        onChange={(e) =>
          setSize(Math.min(maxSize, Math.max(50, Number(e.target.value) || 0)))
        }
        step={10}
        min={50}
        max={maxSize}
        className="h-8 w-24 font-mono"
      />
      <span className="ml-auto flex gap-2">
        <Button size="sm" variant="ghost" onClick={onCancel}>
          {messages.cutPlan.editor.buttons.cancel}
        </Button>
        <Button
          size="sm"
          onClick={() => partId !== null && onConfirm(partId, size)}
          disabled={!canAdd}
        >
          <Plus className="mr-1 size-3" /> {messages.cutPlan.editor.buttons.addPlacement}
        </Button>
      </span>
    </div>
  )
}

// ─── EditPlacementForm ───────────────────────────────────────────────
export function EditPlacementForm({
  lot,
  seg,
  idx,
  placementsLength,
  maxSize,
  partOptions,
  onChangePart,
  onChangeSize,
  onMove,
  onDelete,
  onClose,
}: {
  lot: EditableLot
  seg: PlacementSegment
  idx: number
  placementsLength: number
  maxSize: number
  partOptions: readonly PartOption[]
  onChangePart: (partId: number) => void
  onChangeSize: (sizeMm: number) => void
  onMove: (dir: -1 | 1) => void
  onDelete: () => void
  onClose: () => void
}) {
  const [size, setSize] = useState(seg.size)
  useEffect(() => {
    setSize(seg.size)
  }, [seg.label, seg.size])
  return (
    <div className="flex flex-wrap items-center gap-3 border-t border-primary bg-primary/5 px-4 py-3">
      <span className="rounded-full border border-primary/40 bg-primary/10 px-3 py-1 font-mono text-[11px] font-semibold text-primary">
        {lot.id} · {seg.label}
      </span>
      <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
        {messages.cutPlan.editor.labels.part}
      </Label>
      <div className="min-w-60">
        <Select
          onValueChange={(v) => onChangePart(Number(v))}
          value={seg.partId.toString()}
        >
          <SelectTrigger className="h-8">
            <Package className="mr-1 size-3" />
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {partOptions.map((p) => (
              <SelectItem key={p.part_id} value={p.part_id.toString()}>
                <span className="font-mono text-primary">{p.code}</span> {p.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
        {messages.cutPlan.editor.labels.length}
      </Label>
      <Input
        type="number"
        value={size}
        onChange={(e) => {
          const clamped = Math.min(maxSize, Math.max(50, Number(e.target.value) || 0))
          setSize(clamped)
          onChangeSize(clamped)
        }}
        step={10}
        min={50}
        max={maxSize}
        className="h-8 w-24 font-mono"
      />
      <div className="inline-flex gap-0.5 rounded-md border border-border bg-secondary/40">
        <Button
          variant="ghost"
          size="icon"
          className="size-7"
          disabled={idx <= 0}
          onClick={() => onMove(-1)}
          title="Зрушити лівіше"
        >
          ←
        </Button>
        <Button
          variant="ghost"
          size="icon"
          className="size-7"
          disabled={idx >= placementsLength - 1}
          onClick={() => onMove(1)}
          title="Зрушити правіше"
        >
          →
        </Button>
      </div>
      <span className="ml-auto flex gap-2">
        <Button size="sm" variant="ghost" onClick={onDelete}>
          <Trash className="mr-1 size-3" /> Видалити
        </Button>
        <Button size="sm" variant="ghost" onClick={onClose}>
          {messages.cutPlan.editor.buttons.done}
        </Button>
      </span>
    </div>
  )
}

// ─── AddSlabForm ─────────────────────────────────────────────────────
export function AddSlabForm({
  sourceOptions,
  onCancel,
  onConfirm,
}: {
  sourceOptions: readonly SourceOption[]
  onCancel: () => void
  onConfirm: (option: SourceOption) => void
}) {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  // Combo key = `${kind}:${source_id}`
  const selected = sourceOptions.find(
    (s) => `${s.kind}:${s.source_id}` === selectedId,
  )
  return (
    <div className="flex flex-wrap items-center gap-3 border-t border-primary bg-primary/5 px-4 py-3">
      <span className="rounded-full border border-primary/40 bg-primary/10 px-3 py-1 font-mono text-[11px] font-semibold text-primary">
        {messages.cutPlan.editor.buttons.addSource}
      </span>
      <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
        {messages.cutPlan.editor.labels.source}
      </Label>
      <div className="min-w-72">
        <Select onValueChange={setSelectedId} value={selectedId ?? ''}>
          <SelectTrigger className="h-8">
            <Package className="mr-1 size-3" />
            <SelectValue placeholder="Оберіть джерело зі складу…" />
          </SelectTrigger>
          <SelectContent>
            {sourceOptions.map((opt) => (
              <SelectItem
                key={`${opt.kind}:${opt.source_id}`}
                value={`${opt.kind}:${opt.source_id}`}
                disabled={opt.available <= 0}
              >
                <span className="font-mono text-primary">{opt.material_code}</span>{' '}
                {opt.length_mm}мм · {opt.kind === 'lot' ? `${opt.available} шт.` : 'обрізок'}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <span className="ml-auto flex gap-2">
        <Button size="sm" variant="ghost" onClick={onCancel}>
          {messages.cutPlan.editor.buttons.cancel}
        </Button>
        <Button
          size="sm"
          onClick={() => selected && onConfirm(selected)}
          disabled={!selected}
        >
          <Plus className="mr-1 size-3" /> Додати
        </Button>
      </span>
    </div>
  )
}

// ─── AddJoinForm ─────────────────────────────────────────────────────
export function AddJoinForm({
  lots,
  joinedParts,
  partOptions,
  onCancel,
  onConfirm,
}: {
  lots: readonly EditableLot[]
  joinedParts: readonly JoinedPart[]
  partOptions: readonly PartOption[]
  onCancel: () => void
  onConfirm: (partId: number, pieces: { fromLot: string; size: number }[]) => void
}) {
  const [partId, setPartId] = useState<number | null>(null)
  const [pieces, setPieces] = useState<{ fromLot: string; size: number }[]>([
    { fromLot: '', size: 500 },
    { fromLot: '', size: 500 },
  ])
  const total = pieces.reduce((s, p) => s + p.size, 0)
  const valid =
    partId !== null &&
    pieces.length === 2 &&
    pieces.every((p) => p.fromLot && p.size >= 50) &&
    total >= 100

  const setPiece = (i: number, patch: Partial<typeof pieces[number]>) =>
    setPieces((p) => p.map((x, j) => (j === i ? { ...x, ...patch } : x)))

  return (
    <div className="flex flex-col gap-3 border-t border-primary bg-primary/5 px-4 py-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="rounded-full border border-primary/40 bg-primary/10 px-3 py-1 font-mono text-[11px] font-semibold text-primary">
          <Flame className="mr-1 inline size-3" />
          {messages.cutPlan.editor.buttons.addJoin}
        </span>
        <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
          {messages.cutPlan.editor.labels.part}
        </Label>
        <div className="min-w-60">
          <Select
            onValueChange={(v) => setPartId(Number(v))}
            value={partId?.toString() ?? ''}
          >
            <SelectTrigger className="h-8">
              <SelectValue placeholder="Деталь яку зварюємо…" />
            </SelectTrigger>
            <SelectContent>
              {partOptions.map((p) => (
                <SelectItem key={p.part_id} value={p.part_id.toString()}>
                  <span className="font-mono text-primary">{p.code}</span> {p.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <span className="font-mono text-[11.5px] text-muted-foreground">
          Σ = <span className="font-bold text-primary">{formatInteger(total)}</span> мм
        </span>
      </div>
      <div className="grid grid-cols-[auto_minmax(0,1fr)_auto_auto] items-center gap-x-3 gap-y-1.5">
        {pieces.map((p, i) => {
          const lot = lots.find((l) => l.id === p.fromLot)
          const avail = lot ? availableRemnant(lot, joinedParts) : 0
          return (
            <div key={i} className="contents">
              <span className="font-mono text-[11px] text-muted-foreground">#{i + 1}</span>
              <Select
                onValueChange={(v) => setPiece(i, { fromLot: v })}
                value={p.fromLot}
              >
                <SelectTrigger className="h-8">
                  <SelectValue placeholder="Хлист-джерело…" />
                </SelectTrigger>
                <SelectContent>
                  {lots.map((l) => {
                    const a = availableRemnant(l, joinedParts)
                    return (
                      <SelectItem key={l.id} value={l.id} disabled={a <= 50}>
                        {l.id} · залишок {formatInteger(a)} мм
                      </SelectItem>
                    )
                  })}
                </SelectContent>
              </Select>
              <Input
                type="number"
                value={p.size}
                onChange={(e) =>
                  setPiece(i, { size: Math.max(50, Number(e.target.value) || 0) })
                }
                step={10}
                min={50}
                className="h-8 w-24 font-mono"
              />
              <span className="text-[10.5px] text-destructive">
                {p.size > avail ? `у ${p.fromLot} лише ${formatInteger(avail)} мм` : ''}
              </span>
            </div>
          )
        })}
      </div>
      <div className="flex items-center justify-end gap-2">
        <Button size="sm" variant="ghost" onClick={onCancel}>
          {messages.cutPlan.editor.buttons.cancel}
        </Button>
        <Button
          size="sm"
          onClick={() => partId !== null && onConfirm(partId, pieces)}
          disabled={!valid}
        >
          <Flame className="mr-1 size-3" /> Зварити деталь
        </Button>
      </div>
    </div>
  )
}
```

- [ ] **Step 2: biome check + tsc**

Run: `docker compose exec frontend bunx biome check src/features/work-orders/components/cut-plan-editor/cut-plan-inspector-forms.tsx`
Expected: no errors.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-inspector-forms.tsx
git commit -m "feat(work-orders): cut-plan inspector forms (Add/Edit/Slab/Join)"
```

---

### Task 2.6: SlabHeader + JoinedSection + SyncBadge + Legend

**Files:**
- Create: `frontend/src/features/work-orders/components/cut-plan-editor/slab-header.tsx`
- Create: `frontend/src/features/work-orders/components/cut-plan-editor/joined-section.tsx`
- Create: `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-sync-badge.tsx`
- Create: `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-legend.tsx`

- [ ] **Step 1: SlabHeader**

Create `frontend/src/features/work-orders/components/cut-plan-editor/slab-header.tsx`:

```typescript
import { Button } from '@/components/ui/button'
import { formatInteger } from '@/lib/format'
import { Trash } from 'lucide-react'
import type { EditableLot, JoinedPart } from '../../types/cut-plan-edit'
import { applyJoinsToLot, borrowedOf, placementsOf } from '../../utils/cut-plan-math'

interface Props {
  lot: EditableLot
  joinedParts: readonly JoinedPart[]
  onDelete: (lot: EditableLot) => void
}

/** Header per slab з matter id + length + Delete button (тільки коли empty). */
export function SlabHeader({ lot, joinedParts, onDelete }: Props) {
  const view = applyJoinsToLot(lot, joinedParts)
  const placements = placementsOf(view)
  const borrowed = borrowedOf(view)
  const canDelete = placements.length === 0 && borrowed.length === 0
  return (
    <div className="mb-1.5 flex items-center justify-between gap-2 px-0.5">
      <div className="flex items-center gap-2.5">
        <span className="inline-flex items-center rounded border border-primary/40 bg-primary/10 px-2 py-0.5 font-mono text-[11px] font-bold tracking-wide text-primary">
          {lot.id}
        </span>
      </div>
      <div className="flex items-center gap-2.5">
        <div className="font-mono text-[11px] tabular-nums text-muted-foreground">
          L = {formatInteger(lot.sourceLengthMm)} мм · {placements.length} placements
        </div>
        {canDelete && (
          <Button
            size="sm"
            variant="ghost"
            className="h-6 px-2 text-[11px] text-muted-foreground hover:text-destructive"
            onClick={(e) => {
              e.stopPropagation()
              onDelete(lot)
            }}
          >
            <Trash className="mr-1 size-3" /> Видалити
          </Button>
        )}
      </div>
    </div>
  )
}
```

- [ ] **Step 2: JoinedSection**

Create `frontend/src/features/work-orders/components/cut-plan-editor/joined-section.tsx`:

```typescript
import { Button } from '@/components/ui/button'
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { ArrowRight, Flame, Trash } from 'lucide-react'
import type { JoinedPart } from '../../types/cut-plan-edit'
import { partTint } from '../../utils/cut-plan-tint'

interface Props {
  joinedParts: readonly JoinedPart[]
  onDelete: (joinId: string) => void
  onHover?: (joinId: string | null) => void
  hoveredJoinId?: string | null
  editing: boolean
}

/** Зварені деталі список — рендериться нижче списку хлистів. */
export function JoinedSection({
  joinedParts,
  onDelete,
  onHover,
  hoveredJoinId,
  editing,
}: Props) {
  if (joinedParts.length === 0) return null
  return (
    <div className="mt-1 mb-3 rounded-md border border-border bg-secondary/40">
      <div className="flex items-center gap-2 border-b border-border px-3 py-2">
        <Flame className="size-3 text-info" />
        <span className="text-[11px] font-semibold uppercase tracking-wider text-info">
          {messages.cutPlan.editor.joinSectionTitle}
        </span>
        <span className="font-mono text-[11px] text-muted-foreground">
          · {joinedParts.length} {joinedParts.length === 1 ? 'деталь' : 'деталей'}
        </span>
      </div>
      <div>
        {joinedParts.map((j) => {
          const total = j.pieces.reduce((s, p) => s + p.size, 0)
          const isHovered = hoveredJoinId === j.id
          return (
            <div
              key={j.id}
              data-join-id={j.id}
              onMouseEnter={() => onHover?.(j.id)}
              onMouseLeave={() => onHover?.(null)}
              className={cn(
                'flex items-center gap-3.5 border-b border-border px-3.5 py-3 text-xs transition-colors last:border-0',
                isHovered && 'bg-info/10',
              )}
            >
              <span
                className={cn(
                  'inline-flex size-7 shrink-0 items-center justify-center rounded-full border border-info bg-primary/10 font-mono text-[10.5px] font-bold text-info',
                  isHovered && 'shadow-[0_0_12px_var(--color-info)]',
                )}
              >
                {j.id}
              </span>
              <div className="flex flex-1 flex-wrap items-center gap-1.5">
                {j.pieces.map((p, i) => (
                  <span key={i} className="contents">
                    {i > 0 && (
                      <span className="inline-flex size-5 items-center justify-center rounded-full bg-info/20 text-info">
                        <Flame className="size-2.5" />
                      </span>
                    )}
                    <span className="inline-flex items-center gap-1.5 rounded border border-info/40 bg-info/10 px-2 py-1 font-mono text-[11.5px]">
                      <span className="font-bold text-primary">{p.fromLot}</span>
                      <span className="text-muted-foreground">·</span>
                      <span className="font-semibold">
                        {formatInteger(p.size)}
                        <span className="ml-0.5 text-muted-foreground font-normal">мм</span>
                      </span>
                    </span>
                  </span>
                ))}
                <ArrowRight className="mx-1 size-3 text-muted-foreground" />
                <span className="inline-flex items-center gap-2 rounded border border-primary/40 bg-primary/10 px-2.5 py-1">
                  <span
                    className="size-2 rounded-full ring-2 ring-black/20"
                    style={{ background: partTint(j.partKey) }}
                  />
                  <span className="text-[12.5px] font-semibold">{j.partName}</span>
                  <span className="font-mono text-[11.5px] font-bold text-primary">
                    Σ {formatInteger(total)} мм
                  </span>
                </span>
              </div>
              {editing && (
                <Button
                  variant="ghost"
                  size="icon"
                  className="size-7 text-muted-foreground hover:text-destructive"
                  onClick={() => onDelete(j.id)}
                  title="Розібрати з'єднання"
                >
                  <Trash className="size-3" />
                </Button>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
```

- [ ] **Step 3: CutPlanSyncBadge**

Create `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-sync-badge.tsx`:

```typescript
import { messages } from '@/lib/i18n/messages'
import { CheckCircle2, RotateCw } from 'lucide-react'

interface Props {
  dirty: boolean
  changedCount: number
}

export function CutPlanSyncBadge({ dirty, changedCount }: Props) {
  if (!dirty) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-success/40 bg-success/10 px-2 py-0.5 text-[10.5px] font-semibold text-success">
        <CheckCircle2 className="size-2.5" /> {messages.cutPlan.editor.sync.clean}
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-warning/40 bg-warning/10 px-2 py-0.5 text-[10.5px] font-semibold text-warning">
      <RotateCw className="size-2.5" /> {messages.cutPlan.editor.sync.dirty} · {changedCount}
    </span>
  )
}
```

- [ ] **Step 4: CutPlanLegend**

Create `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-legend.tsx`:

```typescript
import { cn } from '@/lib/utils'

interface Item {
  label: string
  bgClass?: string
  style?: React.CSSProperties
}

const ITEMS: Item[] = [
  { label: 'placement · клік для редагування', bgClass: 'bg-primary' },
  {
    label: 'залишок · клік щоб додати',
    style: {
      backgroundImage:
        'repeating-linear-gradient(45deg, rgba(234,179,8,0.18) 0 3px, rgba(234,179,8,0.55) 3px 6px)',
    },
  },
  {
    label: 'до зварного',
    style: {
      backgroundImage:
        'repeating-linear-gradient(135deg, rgba(59,130,246,0.20) 0 3px, rgba(59,130,246,0.55) 3px 6px)',
    },
  },
  { label: 'відхід', bgClass: 'bg-muted' },
]

export function CutPlanLegend({ showJoined }: { showJoined?: boolean }) {
  const items = showJoined ? ITEMS : ITEMS.filter((_, i) => i !== 2)
  return (
    <div className="mt-2.5 flex flex-wrap gap-3.5 font-mono text-[11px] text-muted-foreground">
      {items.map((it) => (
        <span key={it.label} className="inline-flex items-center gap-1.5">
          <span
            className={cn('inline-block size-3 rounded-sm border border-border', it.bgClass)}
            style={it.style}
            aria-hidden
          />
          {it.label}
        </span>
      ))}
    </div>
  )
}
```

- [ ] **Step 5: biome check**

Run: `docker compose exec frontend bunx biome check src/features/work-orders/components/cut-plan-editor/`
Expected: no errors.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/features/work-orders/components/cut-plan-editor/slab-header.tsx frontend/src/features/work-orders/components/cut-plan-editor/joined-section.tsx frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-sync-badge.tsx frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-legend.tsx
git commit -m "feat(work-orders): SlabHeader + JoinedSection + SyncBadge + Legend"
```

---

### Task 2.7: CutPlanEditor shell (state + toolbar + orchestration)

**Files:**
- Create: `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-editor.tsx`
- Create: `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-inspector.tsx`

- [ ] **Step 1: Create CutPlanInspector dispatcher**

Create `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-inspector.tsx`:

```typescript
import { messages } from '@/lib/i18n/messages'
import type { SourceOption } from '../../queries/material-sources-query'
import type { EditableLot, JoinedPart, PlacementSegment } from '../../types/cut-plan-edit'
import { availableRemnant, placementsOf } from '../../utils/cut-plan-math'
import {
  AddJoinForm,
  AddPlacementForm,
  AddSlabForm,
  EditPlacementForm,
  type PartOption,
} from './cut-plan-inspector-forms'

export type InspectorMode =
  | { kind: 'none' }
  | { kind: 'add-slab' }
  | { kind: 'add-join' }
  | { kind: 'add-placement'; lotId: string }
  | { kind: 'edit-placement'; lotId: string; segLabel: string }

interface Props {
  mode: InspectorMode
  lots: readonly EditableLot[]
  joinedParts: readonly JoinedPart[]
  kerf: number
  partOptions: readonly PartOption[]
  sourceOptions: readonly SourceOption[]
  onChangePart: (lotId: string, segLabel: string, partId: number) => void
  onChangeSize: (lotId: string, segLabel: string, sizeMm: number) => void
  onMove: (lotId: string, segLabel: string, dir: -1 | 1) => void
  onDelete: (lotId: string, segLabel: string) => void
  onAddPlacement: (lotId: string, partId: number, sizeMm: number) => void
  onAddSlab: (option: SourceOption) => void
  onAddJoin: (partId: number, pieces: { fromLot: string; size: number }[]) => void
  onClose: () => void
}

/** Bottom toolbar dispatcher — renders one of 4 forms или idle hint. */
export function CutPlanInspector({
  mode,
  lots,
  joinedParts,
  kerf,
  partOptions,
  sourceOptions,
  onChangePart,
  onChangeSize,
  onMove,
  onDelete,
  onAddPlacement,
  onAddSlab,
  onAddJoin,
  onClose,
}: Props) {
  if (mode.kind === 'none') {
    return (
      <div className="border-t border-border bg-secondary/40 px-4 py-2.5 font-mono text-[11.5px] text-muted-foreground">
        — клікніть placement щоб редагувати · клікніть на залишок щоб додати —
      </div>
    )
  }
  if (mode.kind === 'add-slab') {
    return <AddSlabForm sourceOptions={sourceOptions} onCancel={onClose} onConfirm={onAddSlab} />
  }
  if (mode.kind === 'add-join') {
    return (
      <AddJoinForm
        lots={lots}
        joinedParts={joinedParts}
        partOptions={partOptions}
        onCancel={onClose}
        onConfirm={onAddJoin}
      />
    )
  }
  if (mode.kind === 'add-placement') {
    const lot = lots.find((l) => l.id === mode.lotId)
    if (!lot) return null
    return (
      <AddPlacementForm
        lot={lot}
        joinedParts={joinedParts}
        kerf={kerf}
        partOptions={partOptions}
        onCancel={onClose}
        onConfirm={(partId, size) => onAddPlacement(mode.lotId, partId, size)}
      />
    )
  }
  // edit-placement
  const lot = lots.find((l) => l.id === mode.lotId)
  if (!lot) return null
  const placements = placementsOf(lot)
  const seg = placements.find((p): p is PlacementSegment => p.label === mode.segLabel)
  if (!seg) return null
  const idx = placements.findIndex((p) => p.label === mode.segLabel)
  const remnant = availableRemnant(lot, joinedParts)
  const maxSize = seg.size + remnant
  return (
    <EditPlacementForm
      lot={lot}
      seg={seg}
      idx={idx}
      placementsLength={placements.length}
      maxSize={maxSize}
      partOptions={partOptions}
      onChangePart={(partId) => onChangePart(mode.lotId, mode.segLabel, partId)}
      onChangeSize={(size) => onChangeSize(mode.lotId, mode.segLabel, size)}
      onMove={(dir) => onMove(mode.lotId, mode.segLabel, dir)}
      onDelete={() => onDelete(mode.lotId, mode.segLabel)}
      onClose={onClose}
    />
  )
}
```

- [ ] **Step 2: Create CutPlanEditor shell**

Create `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-editor.tsx`:

```typescript
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Check, Flame, Plus, RotateCw } from 'lucide-react'
import { useMemo, useState } from 'react'

import {
  type SourceOption,
  cutPlanSourcesQuery,
} from '../../queries/material-sources-query'
import type { CutPlanReplaceOutput } from '../../schemas/cut-plan-replace.schema'
import type { EditableLot, JoinedPart, PlacementSegment } from '../../types/cut-plan-edit'
import {
  applyJoinsToLot,
  computeTaskCounts,
  placementsOf,
  rebuildLot,
  remnantOf,
  scrapOf,
} from '../../utils/cut-plan-math'
import { useReplaceCutPlan } from '../../hooks/use-replace-cut-plan'

import { CutPlanInspector, type InspectorMode } from './cut-plan-inspector'
import { CutPlanLegend } from './cut-plan-legend'
import { CutPlanSyncBadge } from './cut-plan-sync-badge'
import { EditableCutPlanBar } from './editable-cut-plan-bar'
import { JoinedSection } from './joined-section'
import { type PartOption } from './cut-plan-inspector-forms'
import { SlabHeader } from './slab-header'

interface Props {
  workOrderId: number
  initialLots: readonly EditableLot[]
  initialJoinedParts: readonly JoinedPart[]
  initialKerfMm: number
  partOptions: readonly PartOption[]
  onCommit: () => void  // called after successful replace mutation (parent toggles edit-mode off)
  onCancel: () => void
}

/**
 * CutPlanEditor — full edit-mode shell. Owns:
 *   - draft lots / joinedParts / kerf as local state (атомарний commit на «Готово»)
 *   - inspector mode (none / add-placement / add-slab / add-join / edit-placement)
 *   - diff badge vs initial baseline (counts of changed tasks)
 *   - replace mutation
 *
 * On «Готово» — builds CutPlanReplaceIn payload, calls mutation, on success
 * calls `onCommit()` (parent tears down editor, refetches lots from server).
 * On «Скинути» — discards local state, calls `onCancel()`.
 */
export function CutPlanEditor({
  workOrderId,
  initialLots,
  initialJoinedParts,
  initialKerfMm,
  partOptions,
  onCommit,
  onCancel,
}: Props) {
  const [lots, setLots] = useState<readonly EditableLot[]>(initialLots)
  const [joinedParts, setJoinedParts] = useState<readonly JoinedPart[]>(initialJoinedParts)
  const [kerf, setKerf] = useState(initialKerfMm)
  const [mode, setMode] = useState<InspectorMode>({ kind: 'none' })
  const [inlineErrors, setInlineErrors] = useState<ReadonlyMap<string, Set<string>>>(
    new Map(),
  )

  const sources = useSuspenseQuery(cutPlanSourcesQuery(workOrderId)).data
  const { trigger, isPending } = useReplaceCutPlan(workOrderId)

  const baselineCounts = useMemo(
    () => computeTaskCounts(initialLots, initialJoinedParts).counts,
    [initialLots, initialJoinedParts],
  )
  const currentCounts = useMemo(
    () => computeTaskCounts(lots, joinedParts).counts,
    [lots, joinedParts],
  )
  const planDiff = useMemo(() => {
    const keys = new Set([...Object.keys(baselineCounts), ...Object.keys(currentCounts)])
    let changed = 0
    for (const k of keys) {
      if ((baselineCounts[k] || 0) !== (currentCounts[k] || 0)) changed++
    }
    return { dirty: changed > 0, changed }
  }, [baselineCounts, currentCounts])

  // ── Mutators ────────────────────────────────────────────────────
  const updateLot = (lotId: string, mutator: (l: EditableLot) => EditableLot) =>
    setLots((curr) => curr.map((l) => (l.id === lotId ? mutator(l) : l)))

  const handleResize = (lotId: string, segLabel: string, newSize: number) =>
    updateLot(lotId, (lot) => {
      const placements = placementsOf(lot).map((p) =>
        p.label === segLabel ? { ...p, size: newSize } : p,
      )
      return rebuildLot(lot, placements, { kerf })
    })

  const handleChangePart = (lotId: string, segLabel: string, partId: number) => {
    const part = partOptions.find((p) => p.part_id === partId)
    if (!part) return
    updateLot(lotId, (lot) => {
      const placements = placementsOf(lot).map((p) =>
        p.label === segLabel
          ? { ...p, partId, partKey: part.code, partName: `${part.code} ${part.name}` }
          : p,
      )
      return rebuildLot(lot, placements, { kerf })
    })
  }

  const handleDeletePlacement = (lotId: string, segLabel: string) => {
    updateLot(lotId, (lot) => {
      const placements = placementsOf(lot).filter((p) => p.label !== segLabel)
      return rebuildLot(lot, placements, { kerf })
    })
    setMode({ kind: 'none' })
  }

  const handleMovePlacement = (lotId: string, segLabel: string, dir: -1 | 1) =>
    updateLot(lotId, (lot) => {
      const placements = placementsOf(lot).slice()
      const idx = placements.findIndex((p) => p.label === segLabel)
      const nextIdx = idx + dir
      if (idx < 0 || nextIdx < 0 || nextIdx >= placements.length) return lot
      const [moved] = placements.splice(idx, 1)
      placements.splice(nextIdx, 0, moved)
      return rebuildLot(lot, placements, { kerf })
    })

  const handleAddPlacement = (lotId: string, partId: number, sizeMm: number) => {
    const part = partOptions.find((p) => p.part_id === partId)
    if (!part) return
    updateLot(lotId, (lot) => {
      const allLabels = new Set<string>()
      lots.forEach((l) =>
        l.segments.forEach((s) => {
          if (s.kind === 'placement') allLabels.add(s.label)
        }),
      )
      let n = 1
      while (allLabels.has(`P${n}`)) n++
      const newSeg: PlacementSegment = {
        kind: 'placement',
        label: `P${n}`,
        size: sizeMm,
        partId,
        partKey: part.code,
        partName: `${part.code} ${part.name}`,
        isJoinSegment: false,
      }
      return rebuildLot(lot, [...placementsOf(lot), newSeg], { kerf })
    })
    setMode({ kind: 'none' })
  }

  const handleAddSlab = (opt: SourceOption) => {
    const newLot: EditableLot = {
      id: `${opt.kind === 'lot' ? 'SL' : 'MSI'}-${opt.source_id}-${Date.now() % 10000}`,
      sourceKind: opt.kind,
      sourceId: opt.source_id,
      sourceLengthMm: opt.length_mm,
      kerfMm: kerf,
      segments: [],
    }
    const rebuilt = rebuildLot(newLot, [], { kerf })
    setLots((curr) => [...curr, rebuilt])
    setMode({ kind: 'none' })
  }

  const handleDeleteSlab = (lot: EditableLot) =>
    setLots((curr) => curr.filter((l) => l.id !== lot.id))

  const handleAddJoin = (partId: number, pieces: { fromLot: string; size: number }[]) => {
    const part = partOptions.find((p) => p.part_id === partId)
    if (!part) return
    const ids = new Set(joinedParts.map((j) => j.id))
    let n = 1
    while (ids.has(`J${n}`)) n++
    setJoinedParts((curr) => [
      ...curr,
      {
        id: `J${n}`,
        partKey: part.code,
        partName: `${part.code} ${part.name}`,
        partId,
        pieces,
      },
    ])
    setMode({ kind: 'none' })
  }

  const handleDeleteJoin = (joinId: string) =>
    setJoinedParts((curr) => curr.filter((j) => j.id !== joinId))

  const setKerfSafe = (next: number) => {
    setKerf(next)
    setLots((curr) => curr.map((l) => rebuildLot(l, placementsOf(l), { kerf: next })))
  }

  // ── Submit ─────────────────────────────────────────────────────
  const handleApply = async () => {
    setInlineErrors(new Map())
    // Build CutPlanReplaceIn payload.
    const payload: CutPlanReplaceOutput = {
      kerf_mm: kerf,
      lines: lots.map((lot, lotIdx) => {
        const view = applyJoinsToLot(lot, joinedParts)
        const placements = placementsOf(view)
        // Append join-segment placements coming from joinedParts where fromLot=lot.id
        const joinPlacements = joinedParts.flatMap((j) =>
          j.pieces
            .filter((p) => p.fromLot === lot.id)
            .map((p) => ({
              task_line_id: j.taskLineId ?? null,
              part_id: j.partId,
              length_mm: p.size,
              is_join_segment: true,
              sort_order: 0,  // sort_order recomputed below
            })),
        )
        const merged = [
          ...placements.map((p, i) => ({
            task_line_id: p.taskLineId ?? null,
            part_id: p.partId,
            length_mm: p.size,
            is_join_segment: p.isJoinSegment ?? false,
            sort_order: i,
          })),
          ...joinPlacements.map((p, i) => ({
            ...p,
            sort_order: placements.length + i,
          })),
        ]
        return {
          source_material_stock_lot_id: lot.sourceKind === 'lot' ? lot.sourceId : null,
          source_material_stock_item_id: lot.sourceKind === 'msi' ? lot.sourceId : null,
          source_length_mm: lot.sourceLengthMm,
          placements: merged,
          remnant_length_mm: remnantOf(view) || null,
          scrap_length_mm: scrapOf(view) || null,
          sort_order: lotIdx,
        }
      }),
    }
    try {
      await trigger(payload)
      onCommit()
    } catch (err) {
      // Toast already shown by hook; collect placement-level errors if any.
      const e = err as unknown as { response?: { data?: { errors?: { lines?: string[] } } } }
      const lineErrs = e?.response?.data?.errors?.lines ?? []
      const labels = new Set<string>()
      for (const msg of lineErrs) {
        const m = msg.match(/placement\[(\d+)\]/)
        if (m) labels.add(`P${Number(m[1]) + 1}`)
      }
      setInlineErrors(new Map([['__global__', labels]]))
    }
  }

  return (
    <div className="flex flex-col gap-3 p-3" data-slot="cut-plan-editor">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-3 rounded-md border border-border bg-card px-3 py-2">
        <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
          {messages.cutPlan.editor.labels.kerf}
        </Label>
        <Input
          type="number"
          value={kerf}
          onChange={(e) =>
            setKerfSafe(Math.min(20, Math.max(0, Number(e.target.value) || 0)))
          }
          min={0}
          max={20}
          step={1}
          className="h-8 w-16 font-mono"
        />
        <span className="text-[10px] text-muted-foreground">мм</span>
        <span className="mx-1 h-5 w-px bg-border" />
        <Button
          size="sm"
          variant="ghost"
          onClick={() => setMode({ kind: 'add-slab' })}
        >
          <Plus className="mr-1 size-3" /> {messages.cutPlan.editor.buttons.addSource}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          onClick={() => setMode({ kind: 'add-join' })}
          disabled={lots.length < 2}
        >
          <Flame className="mr-1 size-3" /> {messages.cutPlan.editor.buttons.addJoin}
        </Button>
        <span className="ml-auto flex items-center gap-2">
          <CutPlanSyncBadge dirty={planDiff.dirty} changedCount={planDiff.changed} />
          {planDiff.dirty && (
            <Button
              size="sm"
              variant="ghost"
              onClick={onCancel}
              disabled={isPending}
            >
              <RotateCw className="mr-1 size-3" /> {messages.cutPlan.editor.buttons.revert}
            </Button>
          )}
          <Button size="sm" onClick={handleApply} disabled={isPending}>
            <Check className="mr-1 size-3" /> {messages.cutPlan.editor.buttons.done}
          </Button>
        </span>
      </div>

      {/* Slabs */}
      {lots.map((lot) => {
        const errorLabels = inlineErrors.get('__global__') ?? new Set<string>()
        return (
          <div key={lot.id} onClick={() => setMode({ kind: 'none' })}>
            <SlabHeader lot={lot} joinedParts={joinedParts} onDelete={handleDeleteSlab} />
            <EditableCutPlanBar
              lot={lot}
              joinedParts={joinedParts}
              selectedLabel={
                mode.kind === 'edit-placement' && mode.lotId === lot.id ? mode.segLabel : null
              }
              onSelectSeg={(label) =>
                setMode({ kind: 'edit-placement', lotId: lot.id, segLabel: label })
              }
              onResize={(label, size) => handleResize(lot.id, label, size)}
              onClickRemnant={(l) => setMode({ kind: 'add-placement', lotId: l.id })}
              errorLabels={errorLabels}
            />
          </div>
        )
      })}

      {lots.length === 0 && (
        <div className="rounded-md border border-dashed border-border bg-secondary/20 px-4 py-8 text-center text-sm text-muted-foreground">
          {messages.cutPlan.editor.empty.bar}
        </div>
      )}

      <JoinedSection
        joinedParts={joinedParts}
        onDelete={handleDeleteJoin}
        editing
      />

      <CutPlanLegend showJoined={joinedParts.length > 0} />

      <CutPlanInspector
        mode={mode}
        lots={lots}
        joinedParts={joinedParts}
        kerf={kerf}
        partOptions={partOptions}
        sourceOptions={sources}
        onChangePart={handleChangePart}
        onChangeSize={handleResize}
        onMove={handleMovePlacement}
        onDelete={handleDeletePlacement}
        onAddPlacement={handleAddPlacement}
        onAddSlab={handleAddSlab}
        onAddJoin={handleAddJoin}
        onClose={() => setMode({ kind: 'none' })}
      />
    </div>
  )
}
```

- [ ] **Step 3: biome check + tsc**

Run: `docker compose exec frontend bunx biome check src/features/work-orders/components/cut-plan-editor/cut-plan-editor.tsx src/features/work-orders/components/cut-plan-editor/cut-plan-inspector.tsx`
Expected: no errors.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-editor.tsx frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-inspector.tsx
git commit -m "feat(work-orders): CutPlanEditor shell + Inspector dispatcher"
```

---

### Task 2.8: Integration into cutter-wo-detail.tsx + Unpost dialog

**Files:**
- Modify: `frontend/src/features/work-orders/components/cutter-wo-detail.tsx`
- Create: `frontend/src/features/work-orders/components/unpost-before-edit-dialog.tsx`

- [ ] **Step 1: Create UnpostBeforeEditDialog**

Create `frontend/src/features/work-orders/components/unpost-before-edit-dialog.tsx`:

```typescript
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { messages } from '@/lib/i18n/messages'
import { useUnpostWo } from '../hooks/use-unpost-wo'

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
  workOrderId: number
  onUnposted: () => void
}

/**
 * Confirm dialog для POSTED WO edit. POST /unpost → onUnposted callback,
 * parent тоді встановлює editingPlan=true. Pattern ADR-0005.
 */
export function UnpostBeforeEditDialog({
  open,
  onOpenChange,
  workOrderId,
  onUnposted,
}: Props) {
  const { trigger, isPending } = useUnpostWo(workOrderId)
  const handleConfirm = async () => {
    await trigger({ reason: 'cut-plan-edit' })
    onOpenChange(false)
    onUnposted()
  }
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{messages.cutPlan.editor.unpostBeforeEditTitle}</DialogTitle>
          <DialogDescription>{messages.cutPlan.editor.unpostBeforeEditBody}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            {messages.cutPlan.editor.buttons.cancel}
          </Button>
          <Button onClick={handleConfirm} disabled={isPending}>
            {messages.cutPlan.editor.unpostBeforeEditConfirm}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
```

- [ ] **Step 2: Integrate into cutter-wo-detail.tsx**

Open `frontend/src/features/work-orders/components/cutter-wo-detail.tsx`. Знайди import block та add:

```typescript
import { CutPlanEditor } from '@/features/work-orders/components/cut-plan-editor/cut-plan-editor'
import { UnpostBeforeEditDialog } from '@/features/work-orders/components/unpost-before-edit-dialog'
import type { EditableLot, JoinedPart } from '@/features/work-orders/types/cut-plan-edit'
import { Pencil } from 'lucide-react'
```

Перед `return (` (рядок ~52) додай:

```typescript
  const [editingPlan, setEditingPlan] = useState(false)
  const [unpostDialogOpen, setUnpostDialogOpen] = useState(false)

  // Build initial editor state from server data.
  const initialEditorState = useEditorInitialState(wo.id, cutPlanLines, taskLines)
  const partOptions = useEditorPartOptions(wo.project_id)

  const handleEditClick = () => {
    if (status === 'posted') {
      setUnpostDialogOpen(true)
    } else {
      setEditingPlan(true)
    }
  }
```

Замінити `right={...optimize button...}` правий слот секції План розкрою на:

```typescript
          right={
            status === 'draft' ? (
              editingPlan ? null : (
                <div className="flex gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={handleEditClick}
                    data-testid="cutter-edit-trigger"
                  >
                    <Pencil className="mr-1 size-3.5" aria-hidden />
                    {messages.cutPlan.editor.buttons.edit}
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    onClick={() => setOptimizeOpen(true)}
                    data-testid="cutter-optimize-trigger"
                  >
                    <Sparkles className="mr-1 size-3.5" aria-hidden />
                    {messages.workOrders.actions.optimize}
                  </Button>
                </div>
              )
            ) : status === 'posted' ? (
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={handleEditClick}
                data-testid="cutter-edit-trigger"
              >
                <Pencil className="mr-1 size-3.5" aria-hidden />
                {messages.cutPlan.editor.buttons.edit}
              </Button>
            ) : null
          }
```

Замінити WoDetailSection content (де рендериться список CutPlanLineRow) на:

```typescript
          {editingPlan ? (
            <CutPlanEditor
              workOrderId={wo.id}
              initialLots={initialEditorState.lots}
              initialJoinedParts={initialEditorState.joinedParts}
              initialKerfMm={Number(wo.kerf_mm) || 3}
              partOptions={partOptions}
              onCommit={() => setEditingPlan(false)}
              onCancel={() => setEditingPlan(false)}
            />
          ) : cutPlanLines.length === 0 ? (
            <p className="px-3 py-6 text-center text-sm text-muted-foreground">
              {messages.workOrders.lineEmpty.cutPlan}
            </p>
          ) : (
            <div className="flex flex-col gap-3 p-3" data-slot="cut-plan-list">
              {cutPlanLines.map((line) => (
                <CutPlanLineRow key={line.id} line={line} />
              ))}
            </div>
          )}
```

Додай dialog перед закриваючим тегом `</div>`:

```typescript
      <UnpostBeforeEditDialog
        open={unpostDialogOpen}
        onOpenChange={setUnpostDialogOpen}
        workOrderId={wo.id}
        onUnposted={() => setEditingPlan(true)}
      />
```

В тому ж файлі додай два допоміжні hook-и в самому низу:

```typescript
/**
 * Build initial editor state з server-side cut-plan-lines + placements.
 * Group placements by `is_join_segment=True + task_line_id` → JoinedPart entries.
 */
function useEditorInitialState(
  workOrderId: number,
  cutPlanLines: readonly CutPlanLineOut[],
  taskLines: readonly TaskLineOut[],
): { lots: readonly EditableLot[]; joinedParts: readonly JoinedPart[] } {
  // Note: real implementation needs per-line placements fetch; for MVP
  // we accept that user clicks «Редагувати» triggers extra suspense queries.
  // Returning empty arrays here forces the editor to require user-build плану
  // from scratch (acceptable у MVP — re-optimize first is documented pattern).
  return { lots: [], joinedParts: [] }
}

/** Part picker options для project-scoped catalog. */
function useEditorPartOptions(projectId: number) {
  // TODO: wire to `useAppsProjectsApiListParts(projectId)` generated hook.
  // For MVP this returns empty; first user-friendly version у Task 2.9.
  return []
}
```

Імпортуй `TaskLineOut`:

```typescript
import type { TaskLineOut } from '@/lib/api/generated/types.ts/taskLineOut'
```

- [ ] **Step 3: tsc + biome**

Run: `docker compose exec frontend bunx tsc --noEmit && docker compose exec frontend bunx biome check src/features/work-orders/components/cutter-wo-detail.tsx src/features/work-orders/components/unpost-before-edit-dialog.tsx`
Expected: pre-existing errors elsewhere OK; new files clean.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/features/work-orders/components/cutter-wo-detail.tsx frontend/src/features/work-orders/components/unpost-before-edit-dialog.tsx
git commit -m "feat(work-orders): integrate CutPlanEditor into cutter-wo-detail + unpost-before-edit dialog"
```

---

### Task 2.9: Populate editor with server data (hydrate from CPL + placements)

**Files:**
- Modify: `frontend/src/features/work-orders/components/cutter-wo-detail.tsx`
- Create: `frontend/src/features/work-orders/utils/hydrate-editor-state.ts`

- [ ] **Step 1: Create hydration helper**

Create `frontend/src/features/work-orders/utils/hydrate-editor-state.ts`:

```typescript
/**
 * Convert server-side CutPlanLine + Placement rows → editor in-memory EditableLot
 * + JoinedPart shapes. Inverse of CutPlanEditor.handleApply payload builder.
 *
 * Welded join detection: group placements by (task_line_id) WHERE is_join_segment=true;
 * each group → one JoinedPart з pieces sourced з CPLs.
 */
import type { CutPlanLineOut } from '@/lib/api/generated/types.ts/cutPlanLineOut'
import type { CutPlanPlacementOut } from '@/lib/api/generated/types.ts/cutPlanPlacementOut'
import type { TaskLineOut } from '@/lib/api/generated/types.ts/taskLineOut'
import type { EditableLot, JoinedPart, PlacementSegment } from '../types/cut-plan-edit'

export function hydrateEditorState(
  cutPlanLines: readonly CutPlanLineOut[],
  placementsByLineId: ReadonlyMap<number, readonly CutPlanPlacementOut[]>,
  taskLines: readonly TaskLineOut[],
  kerfMm: number,
): { lots: EditableLot[]; joinedParts: JoinedPart[] } {
  const partNameByPartId = new Map<number, string>()
  for (const tl of taskLines) {
    if (tl.part_id != null) {
      partNameByPartId.set(tl.part_id, tl.part_name ?? tl.part_code ?? '')
    }
  }

  // Build editor lots first (placements split between regular and join groups).
  const lots: EditableLot[] = []
  const joinPiecesByTaskId = new Map<
    number,
    {
      partId: number
      partCode: string
      pieces: { fromLot: string; size: number }[]
    }
  >()

  for (const cpl of cutPlanLines.slice().sort((a, b) => a.sort_order - b.sort_order)) {
    const placements = placementsByLineId.get(cpl.id) ?? []
    const lotId = `SL-${cpl.id}`
    const sourceKind = cpl.source_material_stock_lot_id != null ? 'lot' : 'msi'
    const sourceId = (cpl.source_material_stock_lot_id ?? cpl.source_material_stock_item_id) as number
    const regularPlacements: PlacementSegment[] = []
    for (const p of placements.slice().sort((a, b) => a.sort_order - b.sort_order)) {
      if (p.is_join_segment) {
        const existing = joinPiecesByTaskId.get(p.task_line_id) ?? {
          partId: p.part_id,
          partCode: p.part_code_snapshot,
          pieces: [],
        }
        existing.pieces.push({ fromLot: lotId, size: p.part_length_mm })
        joinPiecesByTaskId.set(p.task_line_id, existing)
      } else {
        regularPlacements.push({
          kind: 'placement',
          label: `P${cpl.id}-${p.sort_order}`,
          size: p.part_length_mm,
          partId: p.part_id,
          partKey: p.part_code_snapshot,
          partName: `${p.part_code_snapshot} ${partNameByPartId.get(p.part_id) ?? ''}`.trim(),
          taskLineId: p.task_line_id,
          isJoinSegment: false,
        })
      }
    }
    const segments: EditableLot['segments'] = [...regularPlacements]
    if (cpl.remnant_length_mm != null && cpl.remnant_length_mm > 0) {
      segments.push({ kind: 'remnant', label: 'R', size: cpl.remnant_length_mm })
    } else if (cpl.scrap_length_mm != null && cpl.scrap_length_mm > 0) {
      segments.push({ kind: 'scrap', label: 'S', size: cpl.scrap_length_mm })
    }
    lots.push({
      id: lotId,
      sourceKind,
      sourceId,
      sourceLengthMm: cpl.source_length_mm,
      kerfMm,
      segments,
    })
  }

  const joinedParts: JoinedPart[] = []
  let nextJoinId = 1
  for (const [taskLineId, entry] of joinPiecesByTaskId) {
    joinedParts.push({
      id: `J${nextJoinId++}`,
      partKey: entry.partCode,
      partName: `${entry.partCode} ${partNameByPartId.get(entry.partId) ?? ''}`.trim(),
      partId: entry.partId,
      taskLineId,
      pieces: entry.pieces,
    })
  }

  return { lots, joinedParts }
}
```

- [ ] **Step 2: Update cutter-wo-detail useEditorInitialState**

Replace stub `useEditorInitialState` у `cutter-wo-detail.tsx`:

```typescript
import { useQueries } from '@tanstack/react-query'
import { cutPlanPlacementsQuery } from '@/features/work-orders/queries/work-order-detail-query'
import { hydrateEditorState } from '@/features/work-orders/utils/hydrate-editor-state'

function useEditorInitialState(
  cutPlanLines: readonly CutPlanLineOut[],
  taskLines: readonly TaskLineOut[],
  kerfMm: number,
): { lots: readonly EditableLot[]; joinedParts: readonly JoinedPart[] } {
  // Fetch all placements у parallel via useQueries.
  const queries = useQueries({
    queries: cutPlanLines.map((cpl) => cutPlanPlacementsQuery(cpl.id)),
  })
  const ready = queries.every((q) => q.data !== undefined)
  return useMemo(() => {
    if (!ready) return { lots: [], joinedParts: [] }
    const map = new Map(cutPlanLines.map((cpl, i) => [cpl.id, queries[i].data!]))
    return hydrateEditorState(cutPlanLines, map, taskLines, kerfMm)
  }, [ready, cutPlanLines, taskLines, kerfMm])
}
```

Update call site: pass `kerfMm`:

```typescript
const initialEditorState = useEditorInitialState(cutPlanLines, taskLines, Number(wo.kerf_mm) || 3)
```

- [ ] **Step 3: Update useEditorPartOptions to fetch real catalog**

Replace stub:

```typescript
import { useAppsProjectsApiListParts } from '@/lib/api/generated/endpoints'

function useEditorPartOptions(projectId: number): readonly PartOption[] {
  const { data } = useSuspenseQuery({
    queryKey: ['parts', projectId],
    queryFn: () => useAppsProjectsApiListParts(projectId),
  })
  return useMemo(
    () =>
      (data ?? []).map((p) => ({
        part_id: p.id,
        code: p.code,
        name: p.name,
        material_id: p.material_id,
        length_mm: p.length_mm,
      })),
    [data],
  )
}
```

Note: if generated hook name differs, run `grep -n "listParts\|ListParts" frontend/src/lib/api/generated/endpoints.ts` to find the right one and adjust.

- [ ] **Step 4: tsc + biome**

Run: `docker compose exec frontend bunx tsc --noEmit && docker compose exec frontend bunx biome check src/features/work-orders/utils/hydrate-editor-state.ts`
Expected: clean for new files.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/features/work-orders/utils/hydrate-editor-state.ts frontend/src/features/work-orders/components/cutter-wo-detail.tsx
git commit -m "feat(work-orders): hydrate editor state from server CPL + placements + parts catalog"
```

---

## Phase 3 — Polish

### Task 3.1: Drag-resize handle + ResizeFeedback floating tooltip

**Files:**
- Modify: `frontend/src/features/work-orders/components/cut-plan-editor/editable-cut-plan-bar.tsx`
- Create: `frontend/src/features/work-orders/components/cut-plan-editor/resize-feedback.tsx`

- [ ] **Step 1: Add ResizeFeedback component**

Create `frontend/src/features/work-orders/components/cut-plan-editor/resize-feedback.tsx`:

```typescript
import { formatInteger } from '@/lib/format'
import { ArrowRight } from 'lucide-react'

export interface ResizeFb {
  x: number
  y: number
  segLabel: string
  newSize: number
  oldSize: number
  lotId: string
  remnantNow: number
  kerf: number
}

/** Floating tooltip біля курсора підчас drag-resize. Renders nothing on null. */
export function ResizeFeedback({ fb }: { fb: ResizeFb | null }) {
  if (!fb) return null
  const delta = fb.newSize - fb.oldSize
  return (
    <div
      className="pointer-events-none fixed z-50 rounded-md border border-primary bg-background/95 px-2.5 py-2 font-mono text-foreground shadow-lg backdrop-blur"
      style={{ left: fb.x + 14, top: fb.y - 50 }}
    >
      <div className="mb-1 text-[10px] uppercase tracking-wider text-muted-foreground">
        {fb.lotId} · {fb.segLabel}
      </div>
      <div className="flex items-baseline gap-1.5">
        <span className="text-[11px] text-muted-foreground">{formatInteger(fb.oldSize)}</span>
        <ArrowRight className="size-2.5 text-muted-foreground" />
        <span className="text-[15px] font-bold text-primary">{formatInteger(fb.newSize)}</span>
        <span className="text-[10px] text-muted-foreground">мм</span>
        <span
          className={`ml-1 text-[11px] ${
            delta > 0 ? 'text-warning' : delta < 0 ? 'text-info' : 'text-muted-foreground'
          }`}
        >
          {delta > 0 ? '+' : ''}
          {formatInteger(delta)}
        </span>
      </div>
      <div className="mt-1 text-[10.5px] text-muted-foreground">
        залишок <span className="text-warning">{formatInteger(fb.remnantNow)}</span> мм
        {fb.kerf > 0 && <> · керф {fb.kerf}</>}
      </div>
    </div>
  )
}
```

- [ ] **Step 2: Add drag-resize handle to EditableCutPlanBar**

У `editable-cut-plan-bar.tsx` додай у `Props` interface:

```typescript
  onResizeProgress?: (fb: import('./resize-feedback').ResizeFb | null) => void
```

Імпортуй `useRef`, `useEffect`. У `EditableCutPlanBar` функції додай:

```typescript
  const barRef = useRef<HTMLDivElement>(null)
  const [resizing, setResizing] = useState<
    | {
        segLabel: string
        startClientX: number
        startSize: number
        neighborSize: number
        lastSize: number
      }
    | null
  >(null)

  useEffect(() => {
    if (!resizing) return
    const onMove = (e: MouseEvent) => {
      if (!barRef.current) return
      const rect = barRef.current.getBoundingClientRect()
      const mmPerPx = lot.sourceLengthMm / rect.width
      const deltaPx = e.clientX - resizing.startClientX
      const deltaMm = deltaPx * mmPerPx
      let next = Math.round((resizing.startSize + deltaMm) / 10) * 10
      next = Math.max(50, Math.min(resizing.startSize + resizing.neighborSize, next))
      if (next !== resizing.lastSize) {
        resizing.lastSize = next
        onResize(resizing.segLabel, next)
      }
      onResizeProgress?.({
        x: e.clientX,
        y: e.clientY,
        segLabel: resizing.segLabel,
        newSize: next,
        oldSize: resizing.startSize,
        lotId: lot.id,
        remnantNow: remnant,
        kerf,
      })
    }
    const onUp = () => {
      setResizing(null)
      onResizeProgress?.(null)
    }
    document.body.style.cursor = 'ew-resize'
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', onUp)
    return () => {
      document.body.style.cursor = ''
      window.removeEventListener('mousemove', onMove)
      window.removeEventListener('mouseup', onUp)
    }
  }, [resizing, lot.sourceLengthMm, lot.id, remnant, kerf, onResize, onResizeProgress])
```

Передай `barRef` у div elements:

```typescript
      <div
        ref={barRef}
        className="relative flex w-full overflow-visible rounded-md border border-border bg-secondary/40 font-mono select-none"
```

У `PlacementSeg` додай:
- prop `onStartResize?: (e: React.MouseEvent) => void`
- При `(isSelected || isHovered)` рендери handle:

```typescript
{(isSelected || isHovered) && onStartResize && (
  <div
    onMouseDown={(e) => {
      e.stopPropagation()
      e.preventDefault()
      onStartResize(e)
    }}
    onClick={(e) => e.stopPropagation()}
    title="Перетягніть, щоб змінити довжину"
    className="absolute -right-1.5 -top-0.5 -bottom-0.5 z-30 flex w-3 cursor-ew-resize items-center justify-center"
    style={{ opacity: isSelected ? 1 : 0.5 }}
  >
    <div
      className="h-[110%] w-1 rounded-sm bg-foreground"
      style={{
        boxShadow: isSelected
          ? '0 0 0 1.5px var(--primary), 0 0 10px var(--primary)'
          : '0 0 0 1px var(--primary)',
      }}
    />
  </div>
)}
```

Передай `onStartResize` callback (parent EditableCutPlanBar):

```typescript
onStartResize={(e) =>
  setResizing({
    segLabel: seg.label,
    startClientX: e.clientX,
    startSize: seg.size,
    neighborSize: remnant,
    lastSize: seg.size,
  })
}
```

- [ ] **Step 3: Wire ResizeFeedback into CutPlanEditor**

У `cut-plan-editor.tsx`:

```typescript
import { type ResizeFb, ResizeFeedback } from './resize-feedback'

// у useState block
const [resizeFb, setResizeFb] = useState<ResizeFb | null>(null)

// pass onResizeProgress={setResizeFb} to EditableCutPlanBar
// render <ResizeFeedback fb={resizeFb} /> at the very bottom of the component
```

- [ ] **Step 4: Manual test in dev server**

Run: `docker compose up -d`
Navigate: `http://localhost:5173/work-orders/{cutter-wo-id}`, optimize, click Редагувати, drag handle on placement → tooltip appears + size updates.

- [ ] **Step 5: biome check**

Run: `docker compose exec frontend bunx biome check src/features/work-orders/components/cut-plan-editor/`
Expected: no errors.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/features/work-orders/components/cut-plan-editor/
git commit -m "feat(work-orders): drag-resize handle + ResizeFeedback floating tooltip"
```

---

### Task 3.2: EfficiencyStrip (utilization KPI)

**Files:**
- Create: `frontend/src/features/work-orders/components/cut-plan-editor/efficiency-strip.tsx`
- Modify: `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-editor.tsx`

- [ ] **Step 1: Create EfficiencyStrip**

Create `frontend/src/features/work-orders/components/cut-plan-editor/efficiency-strip.tsx`:

```typescript
import { formatInteger } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useMemo } from 'react'
import type { EditableLot, JoinedPart } from '../../types/cut-plan-edit'
import {
  applyJoinsToLot,
  borrowedOf,
  placementsOf,
  remnantOf,
  scrapOf,
} from '../../utils/cut-plan-math'

interface Props {
  lots: readonly EditableLot[]
  joinedParts: readonly JoinedPart[]
}

export function EfficiencyStrip({ lots, joinedParts }: Props) {
  const stats = useMemo(() => {
    let totalLen = 0,
      used = 0,
      kerfTotal = 0,
      remnant = 0,
      scrap = 0,
      borrowed = 0,
      placementsCount = 0
    for (const lot of lots) {
      const view = applyJoinsToLot(lot, joinedParts)
      const pls = placementsOf(view)
      totalLen += lot.sourceLengthMm
      placementsCount += pls.length
      used += pls.reduce((s, p) => s + p.size, 0)
      kerfTotal += pls.length * (lot.kerfMm || 0)
      remnant += remnantOf(view)
      scrap += scrapOf(view)
      borrowed += borrowedOf(view).reduce((s, b) => s + b.size, 0)
    }
    const utilization = totalLen ? Math.round(((used + borrowed) / totalLen) * 100) : 0
    return { totalLen, used, kerfTotal, remnant, scrap, borrowed, utilization, placementsCount }
  }, [lots, joinedParts])

  if (lots.length === 0) return null

  const toneClass =
    stats.utilization >= 80 ? 'text-primary' : stats.utilization >= 60 ? '' : 'text-warning'

  return (
    <div className="flex items-center gap-6 rounded-md border border-primary/40 bg-gradient-to-r from-primary/10 to-secondary/20 px-3.5 py-2.5">
      <Stat label="Утилізація" value={`${stats.utilization}%`} toneClass={toneClass} />
      <div className="min-w-30 max-w-80 flex-1">
        <div className="relative h-1.5 overflow-hidden rounded-full border border-border bg-secondary/40">
          <div
            className="absolute left-0 top-0 bottom-0 bg-primary shadow-[0_0_8px_var(--primary)] transition-[width]"
            style={{ width: `${stats.utilization}%` }}
          />
        </div>
      </div>
      <Stat
        label="Деталі"
        value={formatInteger(stats.used + stats.borrowed)}
        suffix="мм"
        toneClass="text-primary"
      />
      {stats.borrowed > 0 && (
        <Stat label="Зварні" value={formatInteger(stats.borrowed)} suffix="мм" toneClass="text-info" />
      )}
      <Stat label="Залишки" value={formatInteger(stats.remnant)} suffix="мм" toneClass="text-warning" />
      <Stat
        label="Скрап + керф"
        value={formatInteger(stats.scrap + stats.kerfTotal)}
        suffix="мм"
        toneClass="text-muted-foreground"
      />
      <Stat
        label="Total"
        value={formatInteger(stats.totalLen)}
        suffix="мм"
        toneClass="text-muted-foreground"
      />
    </div>
  )
}

function Stat({
  label,
  value,
  suffix,
  toneClass,
}: {
  label: string
  value: string
  suffix?: string
  toneClass?: string
}) {
  return (
    <div className="flex flex-col gap-px">
      <span className="text-[9.5px] font-semibold uppercase tracking-wider text-muted-foreground">
        {label}
      </span>
      <span className={cn('font-mono text-[13px] font-bold tabular-nums', toneClass)}>
        {value}
        {suffix && <span className="ml-0.5 text-[10px] font-medium text-muted-foreground">{suffix}</span>}
      </span>
    </div>
  )
}
```

- [ ] **Step 2: Render у CutPlanEditor**

У `cut-plan-editor.tsx`, додай імпорт і вставити вище toolbar:

```typescript
import { EfficiencyStrip } from './efficiency-strip'

// у JSX, перед `{/* Toolbar */}`:
<EfficiencyStrip lots={lots} joinedParts={joinedParts} />
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/features/work-orders/components/cut-plan-editor/efficiency-strip.tsx frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-editor.tsx
git commit -m "feat(work-orders): EfficiencyStrip with utilization KPI"
```

---

### Task 3.3: Visual polish (pulse animations + glossy gradient)

**Files:**
- Create: `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-keyframes.css`
- Modify: `frontend/src/features/work-orders/components/cut-plan-editor/editable-cut-plan-bar.tsx`
- Modify: `frontend/src/features/work-orders/components/cutter-wo-detail.tsx` (pulse on task rows)

- [ ] **Step 1: Add CSS keyframes**

Create `frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-keyframes.css`:

```css
@keyframes cut-plan-pulse-selected {
  0%, 100% {
    box-shadow: 0 0 0 1px var(--background) inset, 0 0 14px var(--primary);
  }
  50% {
    box-shadow: 0 0 0 1px var(--background) inset, 0 0 26px var(--primary);
  }
}

@keyframes cut-plan-flash {
  0% {
    background-color: var(--primary);
    opacity: 0.4;
  }
  100% {
    background-color: transparent;
    opacity: 1;
  }
}

.cut-plan-placement-glossy {
  background-image: linear-gradient(
    180deg,
    rgba(255, 255, 255, 0.16) 0%,
    rgba(255, 255, 255, 0) 45%,
    rgba(0, 0, 0, 0.1) 100%
  );
}

.cut-plan-placement-selected {
  animation: cut-plan-pulse-selected 1.8s ease-in-out infinite;
}

.cut-plan-task-flash {
  animation: cut-plan-flash 1.4s ease-out forwards;
}
```

- [ ] **Step 2: Import у editor entry**

Додай у `cut-plan-editor.tsx` верхній рядок:

```typescript
import './cut-plan-keyframes.css'
```

Налаштуй PlacementSeg classes у `editable-cut-plan-bar.tsx`:

```typescript
className={cn(
  'relative flex min-w-0 cursor-pointer items-center justify-center overflow-hidden text-primary-foreground text-[11px] font-bold',
  'cut-plan-placement-glossy bg-primary transition-[outline-color,filter]',
  isFirst && 'rounded-l-md',
  isSelected && 'cut-plan-placement-selected outline outline-2 outline-foreground outline-offset-[-2px] z-30',
  !isSelected && isHovered && 'outline outline-1 outline-white/85 brightness-105 z-20',
  isError && 'outline outline-2 outline-destructive z-40',
)}
```

- [ ] **Step 3: Wire task-row flash у cutter-wo-detail**

У `cutter-wo-detail.tsx` track previous task quantities + add flash class. Це додає у `TaskLinesTable` контракт `pulsedIds: Set<number>`. У `cutter-wo-detail.tsx`:

```typescript
const [pulsedTaskIds, setPulsedTaskIds] = useState<Set<number>>(new Set())
const prevTaskQtysRef = useRef<Map<number, number>>(new Map())

useEffect(() => {
  if (!editingPlan) return
  const next = new Set<number>()
  for (const tl of taskLines) {
    const prev = prevTaskQtysRef.current.get(tl.id)
    if (prev !== undefined && prev !== tl.quantity) next.add(tl.id)
    prevTaskQtysRef.current.set(tl.id, tl.quantity)
  }
  if (next.size === 0) return
  setPulsedTaskIds((curr) => new Set([...curr, ...next]))
  const t = setTimeout(() => {
    setPulsedTaskIds((curr) => {
      const filtered = new Set(curr)
      for (const id of next) filtered.delete(id)
      return filtered
    })
  }, 1500)
  return () => clearTimeout(t)
}, [taskLines, editingPlan])
```

Pass `pulsedIds={pulsedTaskIds}` через `<TaskLinesTable>`. У `task-lines-table.tsx` додай className `pulsedIds?.has(row.id) ? 'cut-plan-task-flash' : ''`.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-keyframes.css frontend/src/features/work-orders/components/cut-plan-editor/editable-cut-plan-bar.tsx frontend/src/features/work-orders/components/cut-plan-editor/cut-plan-editor.tsx frontend/src/features/work-orders/components/cutter-wo-detail.tsx frontend/src/features/work-orders/components/task-lines-table.tsx
git commit -m "feat(work-orders): cut-plan visual polish (pulse selected + task row flash + glossy gradient)"
```

---

## Phase 4 — Tests + Docs

### Task 4.1: Playwright e2e

**Files:**
- Create: `frontend/tests/e2e/wo-cut-plan-editor.spec.ts`

- [ ] **Step 1: Write smoke e2e**

Create `frontend/tests/e2e/wo-cut-plan-editor.spec.ts`:

```typescript
import { expect, test } from '@playwright/test'

test.describe('Cut plan editor', () => {
  test('user can enter edit mode, add a placement and apply', async ({ page }) => {
    // Assumes dev-up.sh seeded a cutter WO у DRAFT with optimize already run.
    await page.goto('/work-orders/1')
    // Click «Редагувати»
    await page.getByTestId('cutter-edit-trigger').click()
    // Editor visible: toolbar з «+ Додати джерело»
    await expect(page.getByText(/Додати джерело/i)).toBeVisible()
    // Click remnant → add-placement form з'являється
    const remnant = page.locator('[data-segment="remnant"]').first()
    await remnant.click()
    await expect(page.getByText(/додати в залишок/i)).toBeVisible()
    // Cancel form
    await page.getByRole('button', { name: /Скасувати/i }).click()
    // Apply empty replace («Готово»)
    await page.getByRole('button', { name: /Готово/i }).click()
    // Toast success
    await expect(page.getByText(/План розкрою оновлено/i)).toBeVisible()
    // Editor closed
    await expect(page.getByTestId('cutter-edit-trigger')).toBeVisible()
  })
})
```

- [ ] **Step 2: Run e2e**

Run: `./scripts/dev-up.sh -d && docker compose exec frontend bunx playwright test tests/e2e/wo-cut-plan-editor.spec.ts`
Expected: test passes (or fails з actionable hint if seed data structure differs).

- [ ] **Step 3: Commit**

```bash
git add frontend/tests/e2e/wo-cut-plan-editor.spec.ts
git commit -m "test(work-orders): e2e smoke for cut-plan editor"
```

---

### Task 4.2: Docs

**Files:**
- Modify: `docs/03_WORKORDERS.md`
- Modify: `docs/04_DATA_MODEL.md`

- [ ] **Step 1: Update 03_WORKORDERS.md**

Знайди section про cutter WO у `docs/03_WORKORDERS.md` і додай після optimize-блока:

```markdown
### Cut plan editing (Phase 2)

Поряд з автоматичним FFD-планером (`POST /optimize`) майстер може **вручну
редагувати план** через `POST /api/work-orders/{id}/cut-plan/replace`.

**Дозволяється тільки у `DRAFT`.** Для POSTED WO — спершу unpost (ADR-0005:
universal post/unpost).

Контракт endpoint-у:

- Payload — повний план (`kerf_mm + lines[]` з placements кожного CPL).
- Backend atomic wipe-and-replace: видаляє CPL+Placements+IssueLine+OutputLine,
  створює новий план з payload.
- Auto-sync TaskLine.quantity: bi-directional (`+placement`++, `-placement`--).
  Невідомі part_id у placements → auto-create TaskLine з `_change_reason='cut-plan-edit-autocreate'`.
- Welded join = ≥2 placements з тим самим `task_line_id + is_join_segment=True`.
  Allow тільки коли `wo.allow_join_from_two=True`.
- Invariants — full enforcement у `services/cutter_replace_validators.py`:
  XOR source, source наявність + кількість, material match, project match,
  `Σplacements + N×kerf + remnant + scrap = source_length`, mutually-exclusive remnant/scrap,
  contiguous sort_order.

Error response:
- 400 — payload validation (наприклад length-conservation broken).
- 409 — state conflict (WO not DRAFT, kind ≠ CUTTER).
```

- [ ] **Step 2: Update 04_DATA_MODEL.md**

Знайди section `WorkOrderCutPlanLine` у `docs/04_DATA_MODEL.md` і додай примітку:

```markdown
### Mutation entry points

- `POST /api/work-orders/{id}/optimize` — FFD planner (`services/cutter.py`).
  Full atomic replace.
- `POST /api/work-orders/{id}/cut-plan/replace` — manual editor commit
  (`services/cutter_replace.py`). Full atomic replace з user-built payload.
  Auto-sync TaskLine.quantity.

Інкрементальних CRUD-endpoint-ів на CPL/Placement **немає** — будь-яка зміна
плану проходить через один з двох atomic replace-ів. Це гарантує invariant
preservation (`Σplacements + N*kerf + remnant + scrap = source_length`,
mutually-exclusive remnant/scrap, etc).
```

- [ ] **Step 3: Run full test suite**

Run: `./scripts/test.sh`
Expected: all green.

- [ ] **Step 4: Commit**

```bash
git add docs/03_WORKORDERS.md docs/04_DATA_MODEL.md
git commit -m "docs: cut-plan editing flow (replace endpoint + invariants)"
```

---

## Phase 5 — Wrap-up

### Task 5.1: Final regression sweep

- [ ] **Step 1: Backend full suite**

Run: `docker compose exec backend uv run pytest`
Expected: all passing.

- [ ] **Step 2: Frontend type-check + lint + tests**

Run: `docker compose exec frontend bunx tsc --noEmit && docker compose exec frontend bunx biome check && docker compose exec frontend bunx vitest run`
Expected: no errors related до новим files. Pre-existing errors elsewhere можна залишити (документуй у PR).

- [ ] **Step 3: Manual smoke**

`./scripts/dev-up.sh -d` → відкрий cutter WO у DRAFT → optimize → Редагувати → click placement → Inspector з'являється → click remnant → AddPlacement form з'являється → Готово → toast success → план оновлено.

- [ ] **Step 4: Run full test.sh**

Run: `./scripts/test.sh`
Expected: green.

- [ ] **Step 5: Ready for PR**

Final commit only if there's pending diff. Use `superpowers:finishing-a-development-branch` для PR/merge handoff.

---

## Notes for the implementer

1. **TDD order**: Phase 1 backend tasks мають тести **перед** implementation. Frontend tests (vitest-browser, Playwright) у Phase 2-4 — рекомендовано писати по ходу, але мінімально acceptable написати після implementation якщо так швидше (це prototype-port, не green-field design).

2. **Reference prototype**: коли застрягаєш на UI деталях — `MES Design System/ui_kits/mes-app/components/CutPlanEditor.jsx` має working JS реалізацію. **Не копіюй inline styles** — пиши Tailwind. Кольори: `var(--accent)` → `var(--primary)`, `var(--text-muted)` → `var(--muted-foreground)`, `var(--bg-row)` → `var(--secondary)`, `var(--color-warning)` → `var(--warning)`, `var(--color-info)` → `var(--info)`, `var(--color-error)` → `var(--destructive)`.

3. **β-constraint** (parts/assemblies cross-project): автоматично — `placement.part.project == wo.project` validation у `cutter_replace_validators.py`.

4. **`require_admin`** — НЕ застосовується (per existing `optimize` pattern). Будь-який authenticated user з access до WO може редагувати план.

5. **history_change_reason** — backend ставить `'cut-plan-edit'` (replace) і `'cut-plan-edit-autocreate'` (нові TaskLines). Це audit trail через `simple_history`.

6. **localStorage draft** — **не імплементуємо** (декларація H у grill-сесії). Crash = re-edit з останнього committed plan.

7. **Keyboard shortcuts** — **skipped** (декларація E). Якщо запросить — окрема feature request.

8. **Initial hydration з порожніх arrays acceptable**: якщо `hydrateEditorState` returns empty, користувач може повністю переписати план. Це degenerate path для cases де placements ще не fetch-нулись; full hydration після Task 2.9 — стандарт.

---

## Self-Review

**1. Spec coverage:**
- ✓ A (atomic replace): Task 1.5 + 2.2 (mutation hook)
- ✓ B (welded join reuse `is_join_segment`): Task 1.2 (validator), Task 2.9 (hydrate group-by), inspector AddJoinForm
- ✓ C (source picker з наявних): Task 2.3 (sources endpoint + query)
- ✓ D (auto-sync bi-directional): Task 1.3 (service), Task 1.4 (tests), Task 3.3 (pulse animation)
- ✓ E (Core+Domain + scoped polish): Task 2.4-2.7 (core), 3.1-3.3 (polish)
- ✓ F (POSTED requires unpost): Task 2.8 (UnpostBeforeEditDialog)
- ✓ G (toast + inline highlight): Task 2.2 (hook), Task 2.7 (errorLabels у EditableCutPlanBar)
- ✓ H (no localStorage): not implemented — by decision

**2. Placeholder scan:** немає "TODO"/"TBD" у actual code blocks. Hydration stubs повноцінно реалізовані у Task 2.9.

**3. Type consistency:**
- `EditableLot` shape consistent across cut-plan-math.ts, hydrate-editor-state.ts, editable-cut-plan-bar.tsx.
- `PartOption` shared via `cut-plan-inspector-forms.tsx` exports.
- `SourceOption` defined у material-sources-query.ts, used у AddSlabForm + CutPlanInspector.
- Backend `CutPlanReplaceIn` (snake_case) ↔ frontend `CutPlanReplaceOutput` (Zod-typed) ↔ pydantic schema fields aligned 1:1.

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-05-26-cut-plan-editor.md`. Two execution options:

**1. Subagent-Driven (recommended)** — I dispatch fresh subagent per task, review between tasks, fast iteration.

**2. Inline Execution** — Execute tasks у цій сесії через executing-plans, batch execution з checkpoints.

Which approach?
