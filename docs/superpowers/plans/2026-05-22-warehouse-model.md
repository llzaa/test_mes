# Warehouse Model Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Додати модель `Warehouse` і документ `Transfer` у MES. Фізичний stock (`MaterialStockLot`, `MaterialStockItem`, `StockItem`) переходить з project-scoped на warehouse-scoped; каталог BOM (`Part.project`, `Assembly.project`) залишається project-scoped (Variant A).

**Architecture:** Нова модель `Warehouse` у `apps.warehouse` — довідник, `project` nullable. Усі MSL/MSI/StockItem отримують **NOT NULL** `warehouse` FK; project виводиться через `warehouse.project`. Cross-project storage матеріалу/обрізка дозволено, deталі/вузла — заборонено (constraint `warehouse.project ∈ {catalog.project, NULL}`). Новий `Transfer` документ переміщує тільки матеріал/обрізок між warehouse-ами (universal post/unpost). Існуючі `StockReceipt`/`MaterialIssueNote`/`GoodsReceipt` отримують header-level warehouse FK. Cutter auto-fill optimization шукає матеріал по всіх warehouse-ах, флагуючи cross-project з міткою «потрібен Transfer».

**Tech Stack:** Django + Django Ninja + Pydantic + pytest + factory_boy (backend); React + TanStack Router/Query + Tailwind v4 + shadcn/ui + Vitest browser-mode (frontend).

**Canonical reference:** `CONTEXT.md` (доменна мова — Склад, Глобальний/Проектний склад, Інваріант розташування, Переміщення, Видалення, Використання чужого матеріалу).

---

## Migration Strategy

Single-dev project у режимі **wipe-and-reseed** (commit `c16e3a1` — reset migrations to 0001_initial). Кожна задача додає **нову schema-only міграцію**. Дані populate через `seed_kozivka` після `./scripts/dev-reset.sh`. Жодних `RunPython`.

Warehouse FK на stock-моделях додаються одразу як **NOT NULL** — `dev-reset.sh` перед застосуванням забезпечує порожню таблицю, тому міграція пройде без backfill.

---

## Phase 1: Warehouse model + catalog

### Task 1: `Warehouse` model + admin + `simple_history`

**Files:**
- Modify: `backend/apps/warehouse/models.py`
- Create: `backend/apps/warehouse/migrations/0002_warehouse.py` (auto-generated)
- Modify: `backend/apps/warehouse/admin.py`
- Create: `backend/apps/warehouse/tests/test_warehouse_model.py`
- Create: `backend/apps/warehouse/factories.py` (factory_boy)
- Modify: `docs/04_DATA_MODEL.md` (додати секцію Warehouse у §5)

- [ ] **Step 1: Write the failing model test**

```python
# backend/apps/warehouse/tests/test_warehouse_model.py
import pytest
from django.core.exceptions import ValidationError
from apps.warehouse.models import Warehouse
from apps.bom.tests.factories import ProjectFactory
from apps.core.tests.factories import UserFactory


@pytest.mark.django_db
def test_warehouse_create_minimal():
    user = UserFactory()
    w = Warehouse.objects.create(code="W-MAIN", name="Основний склад", responsible=user)
    assert w.project_id is None
    assert w.is_active is True
    assert w.notes == ""


@pytest.mark.django_db
def test_warehouse_create_with_project():
    user = UserFactory()
    project = ProjectFactory()
    w = Warehouse.objects.create(
        code="W-KOZV", name="Склад KOZV", project=project, responsible=user,
    )
    assert w.project_id == project.id


@pytest.mark.django_db
def test_warehouse_code_unique():
    user = UserFactory()
    Warehouse.objects.create(code="W-1", name="A", responsible=user)
    with pytest.raises(Exception):  # IntegrityError or ValidationError
        Warehouse.objects.create(code="W-1", name="B", responsible=user)


@pytest.mark.django_db
def test_warehouse_history_tracked():
    user = UserFactory()
    w = Warehouse.objects.create(code="W-1", name="A", responsible=user)
    w.name = "B"
    w.save()
    assert w.history.count() == 2  # create + update
```

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose exec backend uv run pytest apps/warehouse/tests/test_warehouse_model.py -v`
Expected: FAIL — `ImportError: cannot import name 'Warehouse'`.

- [ ] **Step 3: Add Warehouse model**

```python
# backend/apps/warehouse/models.py — add at top of file after existing imports
class Warehouse(models.Model):
    code = models.CharField(_("Код"), max_length=32, unique=True)
    name = models.CharField(_("Назва"), max_length=255)
    project = models.ForeignKey(
        "bom.Project",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="warehouses",
        verbose_name=_("Проєкт"),
    )
    responsible = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="responsible_warehouses",
        verbose_name=_("Відповідальний"),
    )
    notes = models.TextField(_("Примітка"), blank=True, default="")
    is_active = models.BooleanField(_("Активний"), default=True)
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["code"]
        verbose_name = _("Склад")
        verbose_name_plural = _("Склади")

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"
```

- [ ] **Step 4: Create factory**

```python
# backend/apps/warehouse/factories.py
import factory
from apps.warehouse.models import Warehouse
from apps.core.tests.factories import UserFactory


class WarehouseFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Warehouse

    code = factory.Sequence(lambda n: f"W-{n:03d}")
    name = factory.Sequence(lambda n: f"Склад {n}")
    responsible = factory.SubFactory(UserFactory)
    is_active = True
```

- [ ] **Step 5: Register in admin**

```python
# backend/apps/warehouse/admin.py — add
from apps.warehouse.models import Warehouse

@admin.register(Warehouse)
class WarehouseAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "project", "responsible", "is_active")
    list_filter = ("is_active", "project")
    search_fields = ("code", "name")
```

- [ ] **Step 6: Generate migration**

Run: `docker compose exec backend uv run python manage.py makemigrations warehouse`
Expected: created `0002_warehouse.py`.

- [ ] **Step 7: Apply migration**

Run: `docker compose exec backend uv run python manage.py migrate warehouse`
Expected: OK.

- [ ] **Step 8: Run tests pass**

Run: `docker compose exec backend uv run pytest apps/warehouse/tests/test_warehouse_model.py -v`
Expected: 4 passed.

- [ ] **Step 9: Update docs**

Update `docs/04_DATA_MODEL.md` §5 — додати таблицю `Warehouse` з усіма полями, описом ролі.

- [ ] **Step 10: Commit**

```bash
git add backend/apps/warehouse/ docs/04_DATA_MODEL.md
git commit -m "feat(warehouse): add Warehouse catalog model"
```

---

### Task 2: Warehouse catalog API + delete-protection service

**Files:**
- Create: `backend/apps/warehouse/services/warehouse_service.py`
- Create: `backend/apps/warehouse/tests/test_warehouse_service.py`
- Modify: `backend/apps/warehouse/api.py` (додати endpoints)
- Modify: `backend/apps/warehouse/schemas.py` (додати Pydantic in/out)
- Create: `backend/apps/warehouse/tests/test_warehouse_api.py`

- [ ] **Step 1: Write failing service tests**

```python
# backend/apps/warehouse/tests/test_warehouse_service.py
import pytest
from django.core.exceptions import ValidationError
from apps.warehouse.services.warehouse_service import (
    create_warehouse, update_warehouse, delete_warehouse, _assert_empty,
)
from apps.warehouse.factories import WarehouseFactory
from apps.bom.tests.factories import ProjectFactory
from apps.core.tests.factories import UserFactory


@pytest.mark.django_db
def test_create_warehouse_minimal():
    user = UserFactory()
    w = create_warehouse(code="W-1", name="Test", responsible_id=user.id)
    assert w.id is not None


@pytest.mark.django_db
def test_delete_warehouse_when_empty_succeeds():
    w = WarehouseFactory()
    delete_warehouse(w.id)
    from apps.warehouse.models import Warehouse
    assert not Warehouse.objects.filter(id=w.id).exists()


@pytest.mark.django_db
def test_delete_warehouse_blocked_by_available_lot():
    # Setup: MSL with quantity > 0 in this warehouse
    # Will need factory updates after Task 3; for now skip
    pytest.skip("requires MSL.warehouse FK from Task 3")
```

- [ ] **Step 2: Implement service**

```python
# backend/apps/warehouse/services/warehouse_service.py
from __future__ import annotations
from django.core.exceptions import ValidationError
from django.db import transaction
from apps.warehouse.models import Warehouse


@transaction.atomic
def create_warehouse(*, code: str, name: str, responsible_id: int,
                     project_id: int | None = None, notes: str = "",
                     is_active: bool = True) -> Warehouse:
    w = Warehouse(code=code, name=name, responsible_id=responsible_id,
                  project_id=project_id, notes=notes, is_active=is_active)
    w.full_clean()
    w.save()
    return w


@transaction.atomic
def update_warehouse(warehouse_id: int, **fields) -> Warehouse:
    w = Warehouse.objects.select_for_update().get(id=warehouse_id)
    allowed = {"code", "name", "project_id", "responsible_id", "notes", "is_active"}
    for k, v in fields.items():
        if k in allowed:
            setattr(w, k, v)
    w.full_clean()
    w.save()
    return w


def _assert_empty(warehouse_id: int) -> None:
    """Check warehouse has no AVAILABLE stock. Stub — повне правило у Task 3+."""
    # буде розширено після додавання FK на MSL/MSI/StockItem
    pass


@transaction.atomic
def delete_warehouse(warehouse_id: int) -> None:
    w = Warehouse.objects.select_for_update().get(id=warehouse_id)
    _assert_empty(warehouse_id)
    w.delete()
```

- [ ] **Step 3: Pydantic schemas**

```python
# backend/apps/warehouse/schemas.py — add
class WarehouseIn(Schema):
    code: str
    name: str
    project_id: int | None = None
    responsible_id: int
    notes: str = ""
    is_active: bool = True


class WarehouseOut(Schema):
    id: int
    code: str
    name: str
    project_id: int | None
    responsible_id: int
    notes: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class WarehousePatch(Schema):
    code: str | None = None
    name: str | None = None
    project_id: int | None = None
    responsible_id: int | None = None
    notes: str | None = None
    is_active: bool | None = None
```

- [ ] **Step 4: API endpoints**

```python
# backend/apps/warehouse/api.py — add router endpoints
@router.get("/catalog/warehouses", response=list[WarehouseOut])
def list_warehouses(request, is_active: bool | None = None,
                    project_id: int | None = None):
    qs = Warehouse.objects.all()
    if is_active is not None:
        qs = qs.filter(is_active=is_active)
    if project_id is not None:
        qs = qs.filter(project_id=project_id)
    return list(qs)


@router.post("/catalog/warehouses", response={201: WarehouseOut})
@require_admin
def create_warehouse_endpoint(request, payload: WarehouseIn):
    w = create_warehouse(**payload.dict())
    return 201, w


@router.get("/catalog/warehouses/{warehouse_id}", response=WarehouseOut)
def get_warehouse(request, warehouse_id: int):
    return get_object_or_404(Warehouse, id=warehouse_id)


@router.patch("/catalog/warehouses/{warehouse_id}", response=WarehouseOut)
@require_admin
def patch_warehouse(request, warehouse_id: int, payload: WarehousePatch):
    fields = {k: v for k, v in payload.dict().items() if v is not None}
    return update_warehouse(warehouse_id, **fields)


@router.delete("/catalog/warehouses/{warehouse_id}", response={204: None})
@require_admin
def delete_warehouse_endpoint(request, warehouse_id: int):
    delete_warehouse(warehouse_id)
    return 204, None
```

- [ ] **Step 5: API tests**

```python
# backend/apps/warehouse/tests/test_warehouse_api.py
import pytest
from rest_framework.test import APIClient
from apps.core.tests.factories import UserFactory
from apps.warehouse.factories import WarehouseFactory


@pytest.mark.django_db
def test_list_warehouses(admin_client):
    WarehouseFactory.create_batch(3)
    r = admin_client.get("/api/catalog/warehouses")
    assert r.status_code == 200
    assert len(r.json()) == 3


@pytest.mark.django_db
def test_create_warehouse(admin_client):
    user = UserFactory()
    r = admin_client.post("/api/catalog/warehouses", {
        "code": "W-NEW", "name": "Новий", "responsible_id": user.id,
    }, content_type="application/json")
    assert r.status_code == 201
    assert r.json()["code"] == "W-NEW"


@pytest.mark.django_db
def test_delete_empty_warehouse(admin_client):
    w = WarehouseFactory()
    r = admin_client.delete(f"/api/catalog/warehouses/{w.id}")
    assert r.status_code == 204
```

- [ ] **Step 6: Run all tests**

Run: `docker compose exec backend uv run pytest apps/warehouse/tests/ -v`
Expected: all pass.

- [ ] **Step 7: Commit**

```bash
git add backend/apps/warehouse/
git commit -m "feat(warehouse): catalog API and CRUD service"
```

---

### Task 3: Frontend Warehouse catalog page

**Files:**
- Run: `cd frontend && bun run generate-api` (regen orval types)
- Create: `frontend/src/features/warehouses/queries/warehouse-query.ts`
- Create: `frontend/src/features/warehouses/components/warehouse-list.tsx`
- Create: `frontend/src/features/warehouses/components/warehouse-form.tsx`
- Create: `frontend/src/features/warehouses/components/warehouse-delete-dialog.tsx`
- Create: `frontend/src/features/warehouses/pages/warehouses-page.tsx`
- Create: `frontend/src/features/warehouses/pages/warehouse-edit-page.tsx`
- Create: `frontend/src/routes/catalog/_layout/warehouses.index.tsx`
- Create: `frontend/src/routes/catalog/_layout/warehouses.new.tsx`
- Create: `frontend/src/routes/catalog/_layout/warehouses.$warehouseId.edit.tsx`
- Modify: `frontend/src/lib/i18n/messages.ts` (додати `warehouses.*` ключі)
- Modify: `frontend/src/components/nav/...` (додати посилання `Склади` у sidebar)
- Create: `frontend/src/features/warehouses/components/__tests__/warehouse-form.browser.test.tsx`

- [ ] **Step 1: Regen API types**

Run: `cd frontend && bun run generate-api`
Expected: `frontend/src/lib/api/generated/types.ts/warehouseOut.ts` created.

- [ ] **Step 2: Add i18n keys**

```typescript
// frontend/src/lib/i18n/messages.ts — add to messages
warehouses: {
  title: 'Склади',
  empty: 'Складів ще немає',
  new: 'Новий склад',
  edit: 'Редагувати склад',
  delete: 'Видалити склад',
  deleteConfirm: 'Видалити склад {{name}}? Цю дію не можна відмінити.',
  deleteBlocked: 'Не можна видалити: у складі ще є запаси (AVAILABLE).',
  fields: {
    code: 'Код',
    name: 'Назва',
    project: 'Проєкт',
    projectGlobal: 'Глобальний (без проєкту)',
    responsible: 'Відповідальний',
    notes: 'Примітка',
    isActive: 'Активний',
  },
},
```

- [ ] **Step 3: Query helper**

```typescript
// frontend/src/features/warehouses/queries/warehouse-query.ts
import { queryOptions } from '@tanstack/react-query'
import { appsWarehouseApiListWarehouses } from '@/lib/api/generated/endpoints'

export const warehousesListQuery = () =>
  queryOptions({
    queryKey: ['warehouses'],
    queryFn: () => appsWarehouseApiListWarehouses(),
  })
```

- [ ] **Step 4: List component**

```tsx
// frontend/src/features/warehouses/components/warehouse-list.tsx
import { useSuspenseQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { messages } from '@/lib/i18n/messages'
import { warehousesListQuery } from '../queries/warehouse-query'

export function WarehouseList() {
  const { data } = useSuspenseQuery(warehousesListQuery())
  if (data.length === 0) return <p>{messages.warehouses.empty}</p>
  return (
    <table className="w-full">
      <thead>
        <tr>
          <th>{messages.warehouses.fields.code}</th>
          <th>{messages.warehouses.fields.name}</th>
          <th>{messages.warehouses.fields.project}</th>
          <th>{messages.warehouses.fields.responsible}</th>
        </tr>
      </thead>
      <tbody>
        {data.map((w) => (
          <tr key={w.id}>
            <td><Link to={`/catalog/warehouses/${w.id}/edit`}>{w.code}</Link></td>
            <td>{w.name}</td>
            <td>{w.project_id ? `#${w.project_id}` : messages.warehouses.fields.projectGlobal}</td>
            <td>#{w.responsible_id}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
```

- [ ] **Step 5: Form component** (RHF + Zod, як у решті каталогу)

```tsx
// frontend/src/features/warehouses/components/warehouse-form.tsx
// — full form з полями code/name/project_id/responsible_id/notes/is_active
// — onSubmit викликає mutation appsWarehouseApiCreate або appsWarehouseApiPatch
// — структура копіюється з materials-form.tsx (свій сусідній референс)
```

- [ ] **Step 6: Routes**

```tsx
// frontend/src/routes/catalog/_layout/warehouses.index.tsx
import { createFileRoute } from '@tanstack/react-router'
import { WarehousesPage } from '@/features/warehouses/pages/warehouses-page'
import { warehousesListQuery } from '@/features/warehouses/queries/warehouse-query'

export const Route = createFileRoute('/catalog/_layout/warehouses/')({
  loader: ({ context }) => context.queryClient.ensureQueryData(warehousesListQuery()),
  component: WarehousesPage,
})
```

(`warehouses.new.tsx` і `warehouses.$warehouseId.edit.tsx` — аналогічно.)

- [ ] **Step 7: Vitest browser test**

```tsx
// __tests__/warehouse-form.browser.test.tsx
test('submits a new warehouse', async () => {
  const fetchSpy = vi.spyOn(window, 'fetch').mockResolvedValueOnce(
    new Response(JSON.stringify({ id: 1, code: 'W-1', name: 'A' }),
      { status: 201, headers: { 'Content-Type': 'application/json' } }),
  )
  const screen = render(<WarehouseForm />, { wrapper: withQc(makeQc()) })
  await screen.getByLabelText(/код/i).fill('W-1')
  await screen.getByLabelText(/назва/i).fill('A')
  await screen.getByRole('button', { name: /зберегти/i }).click()
  await vi.waitFor(() => expect(fetchSpy).toHaveBeenCalled())
})
```

- [ ] **Step 8: Run tests**

Run: `cd frontend && bun run test:browser warehouses && bun run check`
Expected: all pass.

- [ ] **Step 9: Visual smoke**

`./scripts/dev-up.sh -d`, відкрити `http://localhost:5173/catalog/warehouses/`, переконатись що сторінка рендериться.

- [ ] **Step 10: Commit**

```bash
git add frontend/src/features/warehouses/ frontend/src/routes/catalog/ \
  frontend/src/lib/i18n/messages.ts frontend/src/lib/api/generated/
git commit -m "feat(fe): warehouse catalog page"
```

---

## Phase 2: Stock FK integration

### Task 4: `warehouse` FK on `MaterialStockLot` + `MaterialStockItem`

**Files:**
- Modify: `backend/apps/inventory/models.py`
- Create: `backend/apps/inventory/migrations/000X_msl_msi_warehouse_fk.py` (auto)
- Modify: `backend/apps/inventory/services/*.py` (де створюються MSL/MSI — додати `warehouse` param)
- Modify: `backend/apps/bom/management/commands/seed_kozivka.py` (створює test warehouse)
- Modify: `backend/apps/inventory/tests/...` (всі тести які створюють MSL/MSI — додати `warehouse=`)
- Modify: `backend/apps/inventory/factories.py`

- [ ] **Step 1: Write failing test**

```python
# backend/apps/inventory/tests/test_material_stock_lot_warehouse.py
import pytest
from apps.inventory.models import MaterialStockLot
from apps.warehouse.factories import WarehouseFactory
from apps.catalog.tests.factories import MaterialFactory
from apps.bom.tests.factories import ProjectFactory


@pytest.mark.django_db
def test_msl_requires_warehouse():
    p = ProjectFactory()
    m = MaterialFactory()
    with pytest.raises(Exception):  # IntegrityError (warehouse=NOT NULL)
        MaterialStockLot.objects.create(
            project=p, material=m, quantity=10, origin="adjustment",
            notes="test",
        )


@pytest.mark.django_db
def test_msl_with_warehouse_ok():
    p = ProjectFactory()
    m = MaterialFactory()
    w = WarehouseFactory(project=p)
    lot = MaterialStockLot.objects.create(
        project=p, material=m, quantity=10, origin="adjustment",
        warehouse=w, notes="test",
    )
    assert lot.warehouse_id == w.id


@pytest.mark.django_db
def test_msl_warehouse_can_be_cross_project():
    """Material lots can live in warehouses of any project (or global)."""
    p1 = ProjectFactory()
    p2 = ProjectFactory()
    w_other = WarehouseFactory(project=p2)
    m = MaterialFactory()
    lot = MaterialStockLot.objects.create(
        project=p1, material=m, quantity=10, origin="adjustment",
        warehouse=w_other, notes="test",
    )
    assert lot.warehouse_id == w_other.id  # cross-project allowed
```

- [ ] **Step 2: Run — fails**

Run: `docker compose exec backend uv run pytest apps/inventory/tests/test_material_stock_lot_warehouse.py -v`
Expected: FAIL — no `warehouse` field on MSL.

- [ ] **Step 3: Add FK to model**

```python
# backend/apps/inventory/models.py — у MaterialStockLot:
warehouse = models.ForeignKey(
    "warehouse.Warehouse",
    on_delete=models.PROTECT,
    related_name="material_stock_lots",
    verbose_name=_("Склад"),
)

# у MaterialStockItem:
warehouse = models.ForeignKey(
    "warehouse.Warehouse",
    on_delete=models.PROTECT,
    related_name="material_stock_items",
    verbose_name=_("Склад"),
)
```

Додати у `MaterialStockLot.Meta.indexes`: `Index(fields=["warehouse", "material", "is_deleted"], name="msl_wh_mat_del_idx")`.

- [ ] **Step 4: Update factories**

```python
# backend/apps/inventory/factories.py
class MaterialStockLotFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MaterialStockLot
    project = factory.SubFactory("apps.bom.tests.factories.ProjectFactory")
    material = factory.SubFactory("apps.catalog.tests.factories.MaterialFactory")
    warehouse = factory.SubFactory("apps.warehouse.factories.WarehouseFactory")
    quantity = 10
    origin = "adjustment"
    notes = "factory"
```

- [ ] **Step 5: Update seed_kozivka**

```python
# backend/apps/bom/management/commands/seed_kozivka.py — додати на початку
from apps.warehouse.models import Warehouse

def _ensure_test_warehouse(responsible_user):
    w, _ = Warehouse.objects.get_or_create(
        code="W-TEST",
        defaults={"name": "Тестовий склад", "responsible": responsible_user},
    )
    return w

# Далі — усі MaterialStockLot.objects.create(...) поповнити параметром warehouse=w
```

- [ ] **Step 6: Wipe and reseed**

Run: `./scripts/dev-reset.sh`
Expected: успішно (db empty при міграції, seed populate з warehouse).

- [ ] **Step 7: Run all inventory tests**

Run: `docker compose exec backend uv run pytest apps/inventory/ -v`
Expected: усі тести passing (старі — після оновлення на warehouse).

- [ ] **Step 8: Commit**

```bash
git add backend/apps/inventory/ backend/apps/bom/management/
git commit -m "feat(inventory): add warehouse FK to MaterialStockLot/Item"
```

---

### Task 5: `warehouse` FK on `StockItem` + β-constraint

**Files:**
- Modify: `backend/apps/inventory/models.py` (StockItem)
- Create: `backend/apps/inventory/migrations/000X_stockitem_warehouse_fk.py`
- Modify: `backend/apps/inventory/factories.py`
- Modify: tests, services where StockItem created

- [ ] **Step 1: Write failing constraint test**

```python
# backend/apps/inventory/tests/test_stock_item_warehouse.py
import pytest
from django.core.exceptions import ValidationError
from apps.inventory.models import StockItem
from apps.warehouse.factories import WarehouseFactory
from apps.bom.tests.factories import ProjectFactory, PartFactory


@pytest.mark.django_db
def test_stock_item_part_requires_matching_warehouse_project():
    p1 = ProjectFactory()
    p2 = ProjectFactory()
    part = PartFactory(project=p1)
    w_other = WarehouseFactory(project=p2)
    with pytest.raises(ValidationError) as exc:
        StockItem.objects.create(
            project=p1, item_kind="part", part=part,
            warehouse=w_other, origin="adjustment",
        )
    assert "warehouse" in str(exc.value).lower()


@pytest.mark.django_db
def test_stock_item_part_allows_own_project():
    p = ProjectFactory()
    part = PartFactory(project=p)
    w = WarehouseFactory(project=p)
    si = StockItem.objects.create(
        project=p, item_kind="part", part=part,
        warehouse=w, origin="adjustment",
    )
    assert si.warehouse_id == w.id


@pytest.mark.django_db
def test_stock_item_part_allows_global_warehouse():
    p = ProjectFactory()
    part = PartFactory(project=p)
    w = WarehouseFactory(project=None)  # global
    si = StockItem.objects.create(
        project=p, item_kind="part", part=part,
        warehouse=w, origin="adjustment",
    )
    assert si.warehouse_id == w.id
```

- [ ] **Step 2: Run — fails**

Run: `docker compose exec backend uv run pytest apps/inventory/tests/test_stock_item_warehouse.py -v`
Expected: FAIL.

- [ ] **Step 3: Add FK + validation**

```python
# StockItem model:
warehouse = models.ForeignKey(
    "warehouse.Warehouse",
    on_delete=models.PROTECT,
    related_name="stock_items",
    verbose_name=_("Склад"),
)

# у clean():
if self.warehouse_id and self.part_id and self.part is not None:
    if self.warehouse.project_id not in (None, self.part.project_id):
        errors.setdefault("warehouse", []).append(
            _("Деталь може лежати у warehouse цього ж проекту або глобальному."),
        )
if self.warehouse_id and self.assembly_id and self.assembly is not None:
    if self.warehouse.project_id not in (None, self.assembly.project_id):
        errors.setdefault("warehouse", []).append(
            _("Вузол може лежати у warehouse цього ж проекту або глобальному."),
        )
```

- [ ] **Step 4: Generate migration, reset, run tests**

```bash
docker compose exec backend uv run python manage.py makemigrations inventory
./scripts/dev-reset.sh
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_item_warehouse.py -v
```

Expected: pass.

- [ ] **Step 5: Refine `_assert_empty` у warehouse service**

```python
# backend/apps/warehouse/services/warehouse_service.py
from apps.inventory.models import MaterialStockLot, MaterialStockItem, StockItem


def _assert_empty(warehouse_id: int) -> None:
    if MaterialStockLot.objects.filter(
        warehouse_id=warehouse_id, quantity__gt=0, is_deleted=False,
    ).exists():
        raise ValidationError({"warehouse": ["У складі є MaterialStockLot з quantity>0."]})
    if MaterialStockItem.objects.filter(
        warehouse_id=warehouse_id, status=MaterialStockItem.Status.AVAILABLE,
        is_deleted=False,
    ).exists():
        raise ValidationError({"warehouse": ["У складі є AVAILABLE обрізки."]})
    if StockItem.objects.filter(
        warehouse_id=warehouse_id, status=StockItem.Status.AVAILABLE,
        is_deleted=False,
    ).exists():
        raise ValidationError({"warehouse": ["У складі є AVAILABLE деталі/вузли."]})
```

- [ ] **Step 6: Add SET_NULL on historical records via `_meta` migration**

```python
# Окрема міграція: змінює on_delete=PROTECT → SET_NULL для warehouse FK
# на MSL/MSI/StockItem, тільки в напрямку Warehouse.on_delete.
# Прим: PROTECT блокує видалення warehouse з історичними записами;
# SET_NULL дозволяє видалити, переписавши warehouse_id=NULL для consumed.
# Це викликає ВЕЛИКЕ питання: ми хочемо blanket SET_NULL?
# Замість того — service-level pattern: переписати warehouse_id=NULL для
# CONSUMED/quantity=0 рядків, потім delete warehouse.
```

**Альтернативно:** залишити `on_delete=PROTECT` і у `delete_warehouse` service спочатку `UPDATE warehouse_id=NULL WHERE status=CONSUMED OR quantity=0`, потім `DELETE warehouse`. Це чесніше — фізично описує операцію.

```python
@transaction.atomic
def delete_warehouse(warehouse_id: int) -> None:
    w = Warehouse.objects.select_for_update().get(id=warehouse_id)
    _assert_empty(warehouse_id)
    # переписати warehouse FK історичних рядків у NULL
    MaterialStockLot.objects.filter(warehouse_id=warehouse_id).update(warehouse_id=None)
    MaterialStockItem.objects.filter(warehouse_id=warehouse_id).update(warehouse_id=None)
    StockItem.objects.filter(warehouse_id=warehouse_id).update(warehouse_id=None)
    w.delete()
```

Це вимагає `null=True` на warehouse FK. Реально треба:
- `warehouse = FK(..., null=False)` на створення (саме модель caller-у задає warehouse)
- Але в БД nullable, щоб дозволити historical-set-null

Тобто:

```python
warehouse = models.ForeignKey(
    "warehouse.Warehouse",
    on_delete=models.PROTECT,
    null=True,  # ← дозволяє NULL після видалення warehouse-а
    blank=False,
    related_name="stock_items",
)

# у clean():
if self.warehouse_id is None:
    # Allow NULL тільки для CONSUMED або quantity=0 (historical)
    if self.status != self.Status.CONSUMED:
        errors.setdefault("warehouse", []).append(_("Обов'язково для AVAILABLE."))
```

Логіка консистентна: warehouse обов'язково для live stock, nullable для historical.

- [ ] **Step 7: Tests for delete protection**

```python
@pytest.mark.django_db
def test_delete_warehouse_blocked_by_available_lot():
    w = WarehouseFactory()
    MaterialStockLotFactory(warehouse=w, quantity=5)
    with pytest.raises(ValidationError):
        delete_warehouse(w.id)


@pytest.mark.django_db
def test_delete_warehouse_succeeds_with_only_consumed():
    w = WarehouseFactory()
    lot = MaterialStockLotFactory(warehouse=w, quantity=0)  # consumed
    delete_warehouse(w.id)
    lot.refresh_from_db()
    assert lot.warehouse_id is None
```

- [ ] **Step 8: Commit**

```bash
git add backend/apps/inventory/ backend/apps/warehouse/
git commit -m "feat(inventory): warehouse FK on StockItem with β-constraint + delete protection"
```

---

## Phase 3: Existing documents — header warehouse FK

### Task 6: `StockReceipt.destination_warehouse`

**Files:**
- Modify: `backend/apps/inventory/models.py` (`StockReceipt`)
- Modify: `backend/apps/inventory/services/...` (SR.post — створення MSL/StockItem з warehouse)
- Modify: `backend/apps/inventory/api.py`, `schemas.py`
- Modify: `backend/apps/inventory/tests/...`
- Modify: `frontend/src/features/stock-receipts/...` (форма + dropdown warehouse)

- [ ] **Step 1: Failing test**

```python
@pytest.mark.django_db
def test_stock_receipt_requires_destination_warehouse():
    p = ProjectFactory()
    u = UserFactory()
    with pytest.raises(Exception):  # NOT NULL
        StockReceipt.objects.create(project=p, created_by=u, title="X")


@pytest.mark.django_db
def test_stock_receipt_post_creates_msl_in_destination():
    p = ProjectFactory()
    u = UserFactory()
    w = WarehouseFactory(project=p)
    m = MaterialFactory()
    sr = StockReceipt.objects.create(project=p, created_by=u, destination_warehouse=w)
    StockReceiptLine.objects.create(receipt=sr, material=m, quantity=5, length_mm=6000)
    post_stock_receipt(sr.id, posted_by_id=u.id)
    msl = MaterialStockLot.objects.get(receipt_line__receipt=sr)
    assert msl.warehouse_id == w.id
```

- [ ] **Step 2: Add field + migration + run dev-reset + tests**

```python
# StockReceipt model:
destination_warehouse = models.ForeignKey(
    "warehouse.Warehouse",
    on_delete=models.PROTECT,
    null=True,  # nullable для draft; required на post (валідація у service)
    related_name="incoming_stock_receipts",
    verbose_name=_("Склад призначення"),
)
```

У `post_stock_receipt` service: assert `destination_warehouse` is not None; всі створювані MSL/StockItem отримують `warehouse=sr.destination_warehouse`.

- [ ] **Step 3: Schema + API updates** — додати `destination_warehouse_id` у `StockReceiptIn`, `StockReceiptOut`.

- [ ] **Step 4: Frontend form — warehouse picker (фільтр `project=sr.project_id OR null`)**

```tsx
// frontend/src/features/stock-receipts/components/stock-receipt-form.tsx
// — додати <WarehousePicker projectId={form.watch('project_id')} required />
```

- [ ] **Step 5: Frontend tests** — update existing tests з warehouse в payload.

- [ ] **Step 6: Commit**

```bash
git add backend/apps/inventory/ frontend/src/features/stock-receipts/
git commit -m "feat(stock-receipt): destination_warehouse on header"
```

---

### Task 7: `MaterialIssueNote.source_warehouse` + cross-project barrier

**Files:**
- Modify: `backend/apps/workorders/models.py` (`MaterialIssueNote`, `MaterialIssueNoteLine.clean`)
- Modify: `backend/apps/workorders/services/material_issue.py` (валідація source_warehouse.project)
- Modify: `backend/apps/workorders/api.py`, `schemas.py`
- Modify: `backend/apps/workorders/tests/...`
- Modify: `frontend/src/features/work-orders/...` (MIN form: warehouse picker, фільтри)

- [ ] **Step 1: Failing test — cross-project barrier**

```python
@pytest.mark.django_db
def test_min_source_warehouse_must_match_wo_project_or_be_global():
    p1 = ProjectFactory()
    p2 = ProjectFactory()
    wo = WorkOrderFactory(project=p1, work_order_type="cutter")
    w_p2 = WarehouseFactory(project=p2)  # warehouse іншого проекту
    u = UserFactory()
    min_doc = MaterialIssueNote(
        number="MIN-1", work_order=wo, project=p1,
        issue_date="2026-05-22", storekeeper=u, recipient=u, created_by=u,
        source_warehouse=w_p2,
    )
    with pytest.raises(ValidationError) as exc:
        min_doc.full_clean()
    assert "source_warehouse" in str(exc.value).lower()


@pytest.mark.django_db
def test_min_source_warehouse_global_ok():
    p1 = ProjectFactory()
    wo = WorkOrderFactory(project=p1, work_order_type="cutter")
    w_global = WarehouseFactory(project=None)
    u = UserFactory()
    min_doc = MaterialIssueNote(
        number="MIN-1", work_order=wo, project=p1,
        issue_date="2026-05-22", storekeeper=u, recipient=u, created_by=u,
        source_warehouse=w_global,
    )
    min_doc.full_clean()  # has не raises
```

- [ ] **Step 2: Add field + validation**

```python
# MaterialIssueNote:
source_warehouse = models.ForeignKey(
    "warehouse.Warehouse",
    on_delete=models.PROTECT,
    null=True,  # nullable для legacy draft; required для post
    related_name="outgoing_issues",
    verbose_name=_("Склад джерело"),
)

def clean(self):
    super().clean()
    errors = {}
    if self.source_warehouse_id and (self.work_order_id or self.project_id):
        wo_project = self.work_order.project_id if self.work_order_id else self.project_id
        if self.source_warehouse.project_id not in (None, wo_project):
            errors.setdefault("source_warehouse", []).append(
                _("Джерело має бути warehouse цього проекту або глобальний.")
            )
    if errors:
        raise ValidationError(errors)
```

- [ ] **Step 3: MIN.line clean** — line.lot.warehouse == note.source_warehouse:

```python
# MaterialIssueNoteLine.clean():
if self.material_stock_lot_id and self.note_id:
    if self.material_stock_lot.warehouse_id != self.note.source_warehouse_id:
        errors.setdefault("material_stock_lot", []).append(
            _("Лот має лежати у source_warehouse документа.")
        )
# те саме для material_stock_item, stock_item
```

- [ ] **Step 4: Frontend MIN form — warehouse picker з фільтром**

```tsx
// MIN form: <WarehousePicker projectIds={[wo.project_id, null]} required />
// Items dropdown зачинаючи з вибору warehouse — фільтрує MSL/MSI/StockItem за warehouse=source
```

- [ ] **Step 5: Run all MIN tests, commit**

```bash
docker compose exec backend uv run pytest apps/workorders/tests/ -k material_issue
git commit -m "feat(min): source_warehouse with cross-project barrier"
```

---

### Task 8: `GoodsReceipt.destination_warehouse` + cascade Variant C

**Files:**
- Modify: `backend/apps/warehouse/models.py` (`GoodsReceipt`)
- Modify: `backend/apps/warehouse/services/goods_receipt.py` (cascade service — пошук parts у проектних warehouse-ах + global)
- Modify: `backend/apps/warehouse/tests/...`
- Modify: `frontend/src/features/work-orders/...` GR forms

- [ ] **Step 1: Failing cascade test**

```python
@pytest.mark.django_db
def test_gr_assembly_cascade_consumes_from_project_and_global_warehouses():
    """Assembly build cascade-consumes parts AVAILABLE у будь-якому warehouse цього проекту + global, FIFO."""
    p = ProjectFactory()
    asm = AssemblyFactory(project=p)
    part_x = PartFactory(project=p)
    BOMItemFactory(parent_assembly=asm, child_part=part_x, quantity=2)

    w_proj = WarehouseFactory(project=p)
    w_global = WarehouseFactory(project=None)

    # 1 part у проектному, 2 у глобальному — потрібно 2 для 1 assembly
    StockItemFactory(part=part_x, project=p, warehouse=w_proj,
                     status=StockItem.Status.AVAILABLE,
                     created_at=timezone.make_aware(datetime(2026, 5, 1)))
    StockItemFactory(part=part_x, project=p, warehouse=w_global,
                     status=StockItem.Status.AVAILABLE,
                     created_at=timezone.make_aware(datetime(2026, 5, 2)))
    StockItemFactory(part=part_x, project=p, warehouse=w_global,
                     status=StockItem.Status.AVAILABLE,
                     created_at=timezone.make_aware(datetime(2026, 5, 3)))

    u = UserFactory()
    w_dest = WarehouseFactory(project=p)
    gr = GoodsReceipt.objects.create(
        number="GR-1", project=p, receipt_date="2026-05-22",
        storekeeper=u, created_by=u, destination_warehouse=w_dest,
    )
    GoodsReceiptLine.objects.create(receipt=gr, assembly=asm, qty=1)
    post_goods_receipt(gr.id, posted_by_id=u.id)

    # 2 деталі spent — FIFO: spent w_proj (2026-05-01) + w_global (2026-05-02)
    consumed_qs = StockItem.objects.filter(part=part_x, status=StockItem.Status.CONSUMED)
    assert consumed_qs.count() == 2
    consumed_warehouses = {si.warehouse_id for si in consumed_qs}
    assert w_proj.id in consumed_warehouses
    # third part (newest) lишається AVAILABLE
    assert StockItem.objects.filter(
        part=part_x, status=StockItem.Status.AVAILABLE
    ).count() == 1
```

- [ ] **Step 2: Update model + cascade service**

```python
# GoodsReceipt:
destination_warehouse = models.ForeignKey(
    "warehouse.Warehouse",
    on_delete=models.PROTECT,
    null=True,
    related_name="incoming_goods_receipts",
    verbose_name=_("Склад призначення"),
)


# у post_goods_receipt service:
def _consume_constituents(part_id, qty_needed, project_id):
    """Variant C: FIFO across project + global warehouses."""
    candidates = StockItem.objects.select_for_update().filter(
        part_id=part_id,
        status=StockItem.Status.AVAILABLE,
        warehouse__project_id__in=[project_id, None],
        is_deleted=False,
    ).order_by("created_at", "id")[:qty_needed]
    found = list(candidates)
    if len(found) < qty_needed:
        raise ValidationError({
            "lines": [f"Недостатньо деталей part_id={part_id}: треба {qty_needed}, є {len(found)}."]
        })
    for si in found:
        si.status = StockItem.Status.CONSUMED
        si.save(update_fields=["status", "updated_at"])
```

- [ ] **Step 3: Frontend GR form — destination warehouse picker**

- [ ] **Step 4: Run tests + commit**

```bash
git commit -m "feat(gr): destination_warehouse + cascade consume from project+global warehouses"
```

---

## Phase 4: Transfer document

### Task 9: `Transfer` + `TransferLine` + numbering + post/unpost

**Files:**
- Modify: `backend/apps/warehouse/models.py` (додати `Transfer`, `TransferLine`, `TransferNumberSequence`)
- Modify: `backend/apps/warehouse/services/numbering.py` (`allocate_transfer_number`)
- Create: `backend/apps/warehouse/services/transfer.py` (`post_transfer`, `unpost_transfer`)
- Create: `backend/apps/warehouse/tests/test_transfer_model.py`
- Create: `backend/apps/warehouse/tests/test_transfer_service.py`

- [ ] **Step 1: Failing model tests**

```python
# test_transfer_model.py
@pytest.mark.django_db
def test_transfer_create_minimal():
    p = ProjectFactory()
    u = UserFactory()
    w1 = WarehouseFactory(project=p)
    w2 = WarehouseFactory(project=p)
    t = Transfer.objects.create(
        number="T-W-001", source_warehouse=w1, destination_warehouse=w2,
        transfer_date="2026-05-22", responsible=u, created_by=u,
    )
    assert t.status == Transfer.Status.DRAFT


@pytest.mark.django_db
def test_transfer_source_destination_must_differ():
    u = UserFactory()
    w = WarehouseFactory()
    with pytest.raises(ValidationError):
        Transfer(
            number="T-1", source_warehouse=w, destination_warehouse=w,
            transfer_date="2026-05-22", responsible=u, created_by=u,
        ).full_clean()


@pytest.mark.django_db
def test_transfer_line_exactly_one_target():
    u = UserFactory(); w1 = WarehouseFactory(); w2 = WarehouseFactory()
    t = TransferFactory(source_warehouse=w1, destination_warehouse=w2)
    msl = MaterialStockLotFactory(warehouse=w1)
    msi = MaterialStockItemFactory(warehouse=w1)
    with pytest.raises(ValidationError):
        TransferLine(transfer=t, material_stock_lot=msl, material_stock_item=msi,
                     quantity=1).full_clean()
```

- [ ] **Step 2: Add models**

```python
# backend/apps/warehouse/models.py
class TransferNumberSequence(models.Model):
    warehouse = models.ForeignKey(
        "Warehouse", on_delete=models.CASCADE, related_name="transfer_seqs",
    )
    year = models.PositiveSmallIntegerField()
    next_number = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["warehouse", "year"], name="uniq_transfer_seq_warehouse_year",
        )]


class Transfer(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Чернетка")
        POSTED = "posted", _("Проведено")

    number = models.CharField(_("Номер"), max_length=32, unique=True)
    source_warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, related_name="outgoing_transfers",
    )
    destination_warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, related_name="incoming_transfers",
    )
    transfer_date = models.DateField(_("Дата переміщення"))
    responsible = models.ForeignKey(
        "core.User", on_delete=models.PROTECT, related_name="responsible_transfers",
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    posted_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        "core.User", on_delete=models.PROTECT, related_name="created_transfers",
    )

    history = HistoricalRecords()

    class Meta:
        ordering = ["-transfer_date", "-id"]

    def clean(self):
        super().clean()
        if self.source_warehouse_id and self.source_warehouse_id == self.destination_warehouse_id:
            raise ValidationError({"destination_warehouse": [_("Source = destination — заборонено.")]})


class TransferLine(models.Model):
    transfer = models.ForeignKey(Transfer, on_delete=models.CASCADE, related_name="lines")
    material_stock_lot = models.ForeignKey(
        MaterialStockLot, on_delete=models.PROTECT, null=True, blank=True,
        related_name="transfer_lines",
    )
    material_stock_item = models.ForeignKey(
        MaterialStockItem, on_delete=models.PROTECT, null=True, blank=True,
        related_name="transfer_lines",
    )
    quantity = models.PositiveIntegerField()
    notes = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(material_stock_lot__isnull=False, material_stock_item__isnull=True) |
                    Q(material_stock_lot__isnull=True, material_stock_item__isnull=False)
                ),
                name="transferline_exactly_one_target",
            ),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="transferline_qty_positive"),
        ]
```

- [ ] **Step 3: Numbering service**

```python
@transaction.atomic
def allocate_transfer_number(warehouse_code: str, warehouse_id: int, year: int | None = None) -> str:
    year = year or date.today().year
    seq, _ = TransferNumberSequence.objects.select_for_update().get_or_create(
        warehouse_id=warehouse_id, year=year, defaults={"next_number": 1},
    )
    number = f"T-{warehouse_code}-{year}-{seq.next_number:04d}"
    seq.next_number += 1
    seq.save(update_fields=["next_number", "updated_at"])
    return number
```

- [ ] **Step 4: post_transfer service**

```python
# backend/apps/warehouse/services/transfer.py
@transaction.atomic
def post_transfer(transfer_id: int, posted_by_id: int) -> Transfer:
    t = Transfer.objects.select_for_update().get(id=transfer_id)
    if t.status != Transfer.Status.DRAFT:
        raise ValidationError({"status": [_("Тільки DRAFT.")]})
    lines = list(t.lines.select_for_update().select_related(
        "material_stock_lot", "material_stock_item",
    ))
    if not lines:
        raise ValidationError({"lines": [_("Документ порожній.")]})

    for line in lines:
        if line.material_stock_lot_id:
            _transfer_msl(line, t.destination_warehouse)
        elif line.material_stock_item_id:
            _transfer_msi(line, t.destination_warehouse)

    t.status = Transfer.Status.POSTED
    t.posted_at = timezone.now()
    t.save(update_fields=["status", "posted_at"])
    return t


def _transfer_msl(line: TransferLine, dest: Warehouse) -> None:
    src = MaterialStockLot.objects.select_for_update().get(id=line.material_stock_lot_id)
    if src.quantity < line.quantity:
        raise ValidationError({"quantity": [
            _(f"Недостатньо MSL #{src.id}: треба {line.quantity}, є {src.quantity}.")
        ]})
    src.quantity -= line.quantity
    src.save(update_fields=["quantity", "updated_at"])
    # find-or-merge у destination
    target = MaterialStockLot.objects.filter(
        warehouse=dest, material=src.material, length_mm=src.length_mm,
        is_deleted=False, origin=src.origin,
    ).first()
    if target:
        target.quantity += line.quantity
        target.save(update_fields=["quantity", "updated_at"])
    else:
        MaterialStockLot.objects.create(
            warehouse=dest, project_id=src.project_id, material=src.material,
            quantity=line.quantity, length_mm=src.length_mm,
            origin=src.origin, receipt_line=src.receipt_line,
            purchase_price=src.purchase_price,
            notes=f"Transfer from MSL#{src.id}",
        )


def _transfer_msi(line: TransferLine, dest: Warehouse) -> None:
    msi = MaterialStockItem.objects.select_for_update().get(id=line.material_stock_item_id)
    if msi.status != MaterialStockItem.Status.AVAILABLE:
        raise ValidationError({"material_stock_item": [_("Не AVAILABLE.")]})
    msi.warehouse = dest
    msi.save(update_fields=["warehouse", "updated_at"])
```

- [ ] **Step 5: unpost_transfer service** (зворотні дії: MSL splitting reverse — складніше; для MVP можна заборонити unpost якщо target MSL уже спожитий частково, або просто decrement target і increment source)

- [ ] **Step 6: Tests, run, commit**

```bash
docker compose exec backend uv run pytest apps/warehouse/tests/test_transfer_service.py -v
git commit -m "feat(transfer): model, numbering, post/unpost service"
```

---

### Task 10: Transfer API + frontend pages

**Files:**
- Modify: `backend/apps/warehouse/api.py` (Transfer CRUD + post/unpost)
- Modify: `backend/apps/warehouse/schemas.py`
- Create: `frontend/src/features/transfers/...` (queries, components, pages)
- Create: routes `frontend/src/routes/_layout/transfers.*`

- [ ] **Step 1: API endpoints**

```python
@router.get("/transfers", response=list[TransferOut])
def list_transfers(request, source_warehouse_id: int | None = None,
                   destination_warehouse_id: int | None = None,
                   status: str | None = None):
    qs = Transfer.objects.all()
    # ... filters
    return list(qs)

@router.post("/transfers", response={201: TransferOut})
def create_transfer(request, payload: TransferIn): ...

@router.post("/transfers/{transfer_id}/post", response=TransferOut)
def post_transfer_endpoint(request, transfer_id: int):
    return post_transfer(transfer_id, posted_by_id=request.user.id)

@router.post("/transfers/{transfer_id}/unpost", response=TransferOut)
def unpost_transfer_endpoint(request, transfer_id: int):
    return unpost_transfer(transfer_id)
```

- [ ] **Step 2: Frontend list, detail, create form**

```
frontend/src/features/transfers/
├── components/
│   ├── transfer-list.tsx
│   ├── transfer-form.tsx
│   ├── transfer-line-editor.tsx (item picker — MSL or MSI from source warehouse)
│   └── transfer-detail.tsx (з кнопками Post/Unpost)
├── pages/
│   ├── transfers-page.tsx
│   ├── transfer-create-page.tsx
│   └── transfer-detail-page.tsx
└── queries/transfer-query.ts
```

- [ ] **Step 3: i18n keys** — `transfers.*`.

- [ ] **Step 4: Tests + commit**

```bash
git commit -m "feat(transfer): API + frontend pages"
```

---

## Phase 5: Cutter optimization visibility

### Task 11: Cross-project material visibility у cutter auto-fill

**Files:**
- Modify: `backend/apps/workorders/services/material_auto_fill.py` (або equiv)
- Modify: `backend/apps/workorders/schemas.py` (додати `requires_transfer: bool`, `warehouse_project_id: int | None` у відповідь)
- Modify: `frontend/src/features/work-orders/components/material-auto-fill-dialog.tsx`

- [ ] **Step 1: Failing backend test**

```python
@pytest.mark.django_db
def test_material_auto_fill_includes_cross_project_with_flag():
    p1 = ProjectFactory(); p2 = ProjectFactory()
    wo = WorkOrderFactory(project=p1, work_order_type="cutter")
    m = MaterialFactory()
    w_p1 = WarehouseFactory(project=p1)
    w_p2 = WarehouseFactory(project=p2)
    MaterialStockLotFactory(warehouse=w_p1, material=m, quantity=10)
    MaterialStockLotFactory(warehouse=w_p2, material=m, quantity=20)

    result = find_materials_for_wo(wo.id, material_id=m.id)
    # both warehouses returned, p2 marked as requires_transfer
    p1_entry = next(r for r in result if r["warehouse_id"] == w_p1.id)
    p2_entry = next(r for r in result if r["warehouse_id"] == w_p2.id)
    assert p1_entry["requires_transfer"] is False
    assert p2_entry["requires_transfer"] is True
```

- [ ] **Step 2: Update service**

```python
def find_materials_for_wo(wo_id: int, material_id: int) -> list[dict]:
    wo = WorkOrder.objects.get(id=wo_id)
    lots = MaterialStockLot.objects.filter(
        material_id=material_id, quantity__gt=0, is_deleted=False,
    ).select_related("warehouse")
    result = []
    for lot in lots:
        wh_proj = lot.warehouse.project_id
        requires_transfer = (
            wh_proj is not None and wh_proj != wo.project_id
        )
        result.append({
            "lot_id": lot.id,
            "warehouse_id": lot.warehouse_id,
            "warehouse_project_id": wh_proj,
            "quantity": lot.quantity,
            "length_mm": lot.length_mm,
            "requires_transfer": requires_transfer,
        })
    return result
```

- [ ] **Step 3: Frontend — badge у dialog**

```tsx
// material-auto-fill-dialog.tsx
{material.requires_transfer && (
  <Badge variant="warning">
    {messages.workOrders.autoFill.requiresTransfer}
  </Badge>
)}
// Кнопка "Вибрати" disabled для requires_transfer=true
// Текст hint: «Створи Transfer з W_other у свій склад, потім повертайся»
```

- [ ] **Step 4: i18n + tests + commit**

```bash
git commit -m "feat(cutter): show cross-project materials with transfer flag"
```

---

## Phase 6: Documentation

### Task 12: Update canonical docs

**Files:**
- Modify: `docs/04_DATA_MODEL.md` — додати секцію `Warehouse`, `Transfer`, `TransferLine`; оновити стовпці на `MaterialStockLot`/`MaterialStockItem`/`StockItem` (warehouse FK); update `MaterialIssueNote`/`GoodsReceipt`/`StockReceipt` (warehouse FK на header).
- Modify: `docs/01_DOMAIN.md` — додати «Склад», «Глобальний/Проектний склад», «Переміщення», «Видалення складу» у словник.
- Modify: `docs/03_WORKORDERS.md` — оновити MIN-flow з source_warehouse, GR-flow з destination_warehouse + cascade Variant C.
- Modify: `docs/02_ARCHITECTURE.md` (якщо warehouse — окремий app з власним domain — додати у layering).

- [ ] **Step 1: Cross-reference з `CONTEXT.md`**

Узгодити термінологію — `CONTEXT.md` уже містить визначення; `01_DOMAIN.md` має бути consistent.

- [ ] **Step 2: Update data-model**

Додати таблиці для `Warehouse`, `Transfer`, `TransferLine`, `TransferNumberSequence`.

- [ ] **Step 3: Update workorders doc**

Описати оновлений MIN-flow:
1. Operator вибирає WO → видно проект → доступні warehouse-и фільтруються `project ∈ {wo.project, NULL}`.
2. У UI — список MSL/MSI/StockItem відфільтрований по `warehouse=source_warehouse`.
3. Post — мутує stock з обраного warehouse.

GR-flow:
1. Operator вибирає WO + destination_warehouse.
2. Lines: parts/assemblies catalog-level.
3. Post: створює StockItem у destination_warehouse; при assembly cascade — споживає parts з усіх warehouse цього проекту + global, FIFO.

- [ ] **Step 4: Commit**

```bash
git add docs/
git commit -m "docs: warehouse model and Transfer flow"
```

---

## Wrap-up Checklist

- [ ] `./scripts/test.sh` — все зелене (backend + frontend).
- [ ] `docker compose exec backend uv run ruff check` — clean.
- [ ] `docker compose exec backend uv run mypy apps` — clean.
- [ ] `cd frontend && bunx tsc --noEmit && bun run check` — clean.
- [ ] `./scripts/dev-reset.sh` — re-seed працює, dev UI рендериться нормально.
- [ ] Smoke: створити warehouse → SR → MIN → GR → Transfer — все працює end-to-end у dev UI.

## Risks / Open Items

1. **Unpost для Transfer-у з MSL split — складна логіка** (target MSL уже міг бути частково спожитий). MVP: дозволити unpost тільки якщо target MSL з cумарною quantity ≥ transferred amount; інакше — explicit error.
2. **Existing tests які mokають Summary/інші схеми** з project-scoped FK — потрібно ретельно пройти і оновити (Task 4-5).
3. **Cutter cascade при production** — `CutPlanLine.source_material_stock_lot` уже посилається на MSL, який тепер має warehouse. Constraint: source MSL.warehouse.project ∈ {WO.project, NULL} — додати у `post_work_order_cutter` service.
