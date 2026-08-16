from datetime import datetime
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.db.utils import IntegrityError
from django.shortcuts import get_object_or_404
from ninja import Router, Schema

from apps.bom.models import (
    Assembly,
    AssemblyComponent,
    DrawingSheet,
    NomenclatureGroup,
    Part,
    Project,
    ProjectDrawingFile,
    UnitOfMeasure,
)
from apps.bom.schemas import (
    AssemblyComponentCreate,
    AssemblyComponentOut,
    AssemblyComponentUpdate,
    AssemblyCreate,
    AssemblyOut,
    AssemblyUpdate,
    DrawingFileOut,
    DrawingSheetOut,
    GlobalNomenclatureTreeOut,
    NomenclatureGroupCreate,
    NomenclatureGroupOut,
    NomenclatureGroupUpdate,
    PartCreate,
    PartOut,
    PartUpdate,
    StructureTreeOut,
    UnitOfMeasureCreate,
    UnitOfMeasureOut,
    UnitOfMeasureUpdate,
    UsedInAssemblyOut,
    UsedInPartOut,
)
from apps.bom.services.assemblies import (
    create_assembly,
    delete_assembly,
    update_assembly,
)
from apps.bom.services.availability import (
    assemblies_availability,
    parts_availability,
    parts_stock_by_warehouse,
)
from apps.bom.services.components import (
    create_component,
    delete_component,
    update_component,
)
from apps.bom.services.drawings import sheet_to_out_dict
from apps.bom.services.global_overview import build_global_overview
from apps.bom.services.nomenclature import (
    create_group,
    delete_group_with_orphan_up,
    move_group,
    rename_group,
)
from apps.bom.services.parts import (
    create_part,
    delete_part,
    update_part,
)
from apps.bom.services.projects import (
    create_project,
    delete_project,
    update_project,
)
from apps.bom.services.structure_tree import build_structure_tree
from apps.bom.services.units import (
    create_unit,
    delete_unit,
    update_unit,
)
from apps.catalog.models import Material
from apps.common.exception_handlers import extract_cycle_response
from apps.core.permissions import require_admin

router = Router(tags=["bom"])

# ---------------------------------------------------------------------------
# Part helpers
# ---------------------------------------------------------------------------

_PART_CONFLICT_MARKERS = {"вже існує", "використовується", "цикл"}


def _group_path(group_id: int | None) -> list[str]:
    """Walk a NomenclatureGroup up to the root and return ``[parent.name, …,
    self.name]``. Empty list when ``group_id`` is None or the chain is broken.

    Keeps SELECT count bounded: the chain depth in production data is small
    (≤ 4 levels by convention). Cycle-safe via a `seen` set defence in depth
    even though the model's `clean()` already rejects cycles."""
    if group_id is None:
        return []
    out: list[str] = []
    seen: set[int] = set()
    cursor_id: int | None = group_id
    while cursor_id is not None and cursor_id not in seen:
        seen.add(cursor_id)
        try:
            g = NomenclatureGroup.objects.only("id", "name", "parent_id").get(pk=cursor_id)
        except NomenclatureGroup.DoesNotExist:
            break
        out.append(g.name)
        cursor_id = g.parent_id
    out.reverse()
    return out


def _part_to_schema_full(p: Part) -> dict:
    return {
        "id": p.id,
        "project_id": p.project_id,
        "code": p.code,
        "name": p.name,
        "material_id": p.material_id,
        "length_mm": p.length_mm,
        "unit_weight_kg": p.unit_weight_kg,
        "drawing_sheet_id": p.drawing_sheet_id,
        "default_unit_id": p.default_unit_id,
        "group_id": p.group_id,
        "group_path": _group_path(p.group_id),
        "notes": p.notes,
        "is_active": p.is_active,
        "created_at": p.created_at,
        "updated_at": p.updated_at,
    }


def _validation_error_envelope(
    exc: DjangoValidationError, default_status: int = 400
) -> tuple[int, dict]:
    """Return (status, {"errors": ...}) tuple from a DjangoValidationError.

    Detects conflict markers to promote status to 409.
    """
    if hasattr(exc, "message_dict"):
        errors = dict(exc.message_dict)
    elif hasattr(exc, "messages"):
        errors = {"non_field_errors": list(exc.messages)}
    else:
        errors = {"non_field_errors": [str(exc)]}
    flat = " ".join(str(v) for vals in errors.values() for v in vals).lower()
    is_conflict = any(m.lower() in flat for m in _PART_CONFLICT_MARKERS)
    status = 409 if is_conflict else default_status
    return status, {"errors": errors}


class ProjectSchema(Schema):
    id: int
    code: str
    name: str
    customer_name: str
    notes: str
    is_active: bool
    created_at: datetime


class PartSchema(Schema):
    id: int
    code: str
    name: str
    material_id: int
    length_mm: int | None
    unit_weight_kg: Decimal | None
    drawing_sheet_id: int | None


class AssemblySchema(Schema):
    id: int
    code: str
    name: str
    quantity_planned: int
    drawing_sheet_id: int | None


def _project_to_schema(p: Project) -> dict:
    return {
        "id": p.id,
        "code": p.code,
        "name": p.name,
        "customer_name": p.customer_name,
        "notes": p.notes,
        "is_active": p.is_active,
        "created_at": p.created_at,
    }


class ProjectCreate(Schema):
    code: str
    name: str
    customer_name: str = ""
    notes: str = ""
    is_active: bool = True


class ProjectUpdate(Schema):
    code: str | None = None
    name: str | None = None
    customer_name: str | None = None
    notes: str | None = None
    is_active: bool | None = None


@router.get("/projects", response=list[ProjectSchema])
def list_projects(request):
    return [_project_to_schema(p) for p in Project.objects.all()]


@router.get("/projects/{project_id}", response=ProjectSchema)
def get_project(request, project_id: int):
    return _project_to_schema(get_object_or_404(Project, pk=project_id))


@router.post("/projects", response={201: ProjectSchema, 400: dict, 409: dict})
def create_project_endpoint(request, payload: ProjectCreate):
    require_admin(request.user)
    try:
        proj = create_project(**payload.dict(), user=request.user)
    except DjangoValidationError as exc:
        return _validation_error_envelope(exc)
    except IntegrityError:
        return 409, {"errors": {"code": ["Проєкт із таким кодом уже існує"]}}
    return 201, _project_to_schema(proj)


@router.patch(
    "/projects/{project_id}",
    response={200: ProjectSchema, 400: dict, 404: dict, 409: dict},
)
def update_project_endpoint(request, project_id: int, payload: ProjectUpdate):
    require_admin(request.user)
    proj = get_object_or_404(Project, pk=project_id)
    try:
        updated = update_project(proj, **payload.dict(exclude_unset=True), user=request.user)
    except DjangoValidationError as exc:
        return _validation_error_envelope(exc)
    except IntegrityError:
        return 409, {"errors": {"code": ["Проєкт із таким кодом уже існує"]}}
    return _project_to_schema(updated)


@router.delete(
    "/projects/{project_id}",
    response={204: None, 404: dict, 409: dict},
)
def delete_project_endpoint(request, project_id: int):
    require_admin(request.user)
    proj = get_object_or_404(Project, pk=project_id)
    try:
        delete_project(proj, user=request.user)
    except DjangoValidationError as exc:
        return _validation_error_envelope(exc)
    return 204, None


@router.get("/projects/{project_id}/parts", response=list[PartSchema])
def list_parts(request, project_id: int):
    get_object_or_404(Project, pk=project_id)
    return [
        {
            "id": p.id,
            "code": p.code,
            "name": p.name,
            "material_id": p.material_id,
            "length_mm": p.length_mm,
            "unit_weight_kg": p.unit_weight_kg,
            "drawing_sheet_id": p.drawing_sheet_id,
        }
        for p in Part.objects.filter(project_id=project_id).select_related("material")
    ]


@router.get("/projects/{project_id}/assemblies", response=list[AssemblySchema])
def list_assemblies(request, project_id: int):
    get_object_or_404(Project, pk=project_id)
    return [
        {
            "id": a.id,
            "code": a.code,
            "name": a.name,
            "quantity_planned": a.quantity_planned,
            "drawing_sheet_id": a.drawing_sheet_id,
        }
        for a in Assembly.objects.filter(project_id=project_id)
    ]


class PartAvailability(Schema):
    part_id: int
    available_material_mm: int


class AssemblyAvailability(Schema):
    assembly_id: int
    max_buildable: int | None


class PartWarehouseStock(Schema):
    warehouse_id: int
    warehouse_code: str
    warehouse_name: str
    qty: int


class PartStockByWarehouse(Schema):
    part_id: int
    warehouses: list[PartWarehouseStock]


@router.get(
    "/projects/{project_id}/parts-availability",
    response=list[PartAvailability],
)
def list_parts_availability(request, project_id: int, exclude_wo_id: int | None = None):
    get_object_or_404(Project, pk=project_id)
    return parts_availability(project_id, exclude_wo_id=exclude_wo_id)


@router.get(
    "/projects/{project_id}/assemblies-availability",
    response=list[AssemblyAvailability],
)
def list_assemblies_availability(request, project_id: int, exclude_wo_id: int | None = None):
    get_object_or_404(Project, pk=project_id)
    return assemblies_availability(project_id, exclude_wo_id=exclude_wo_id)


@router.get(
    "/projects/{project_id}/parts-availability-by-warehouse",
    response=list[PartStockByWarehouse],
)
def list_parts_availability_by_warehouse(request, project_id: int):
    """Наявні штуки деталей, згруповані по складах — колонка «Склад» у плані
    видачі наряду зварювальника."""
    get_object_or_404(Project, pk=project_id)
    return parts_stock_by_warehouse(project_id)


class AttachMaterialIn(Schema):
    material_id: int


def _part_to_schema(p: Part) -> dict:
    return {
        "id": p.id,
        "code": p.code,
        "name": p.name,
        "material_id": p.material_id,
        "length_mm": p.length_mm,
        "unit_weight_kg": p.unit_weight_kg,
        "drawing_sheet_id": p.drawing_sheet_id,
    }


@router.get("/projects/{project_id}/structure-tree/", response=StructureTreeOut)
def get_structure_tree(request, project_id: int, include_inactive: bool = False):
    get_object_or_404(Project, pk=project_id)
    return build_structure_tree(project_id, include_inactive=include_inactive)


@router.get(
    "/global-nomenclature-tree/",
    response=GlobalNomenclatureTreeOut,
)
def get_global_nomenclature_tree(request, include_inactive: bool = False):
    """Aggregate all projects' nomenclature + the global Material catalog.

    Powers the cross-project Nomenclature page (1C-style folders + recursive
    BOM expansion). Mutations stay on the per-project endpoints.
    """
    return build_global_overview(include_inactive=include_inactive)


# ---------------------------------------------------------------------------
# Part CRUD (trailing-slash, richer schema, filtering)
# ---------------------------------------------------------------------------


@router.get(
    "/projects/{project_id}/parts/{part_id}/",
    response=PartOut,
)
def get_part(request, project_id: int, part_id: int):
    part = get_object_or_404(Part, pk=part_id, project_id=project_id)
    return _part_to_schema_full(part)


@router.post(
    "/projects/{project_id}/parts/",
    response={201: PartOut, 400: dict, 409: dict},
)
def create_part_endpoint(request, project_id: int, payload: PartCreate):
    require_admin(request.user)
    project = get_object_or_404(Project, pk=project_id)
    try:
        material = Material.objects.get(pk=payload.material_id)
    except Material.DoesNotExist:
        return 400, {"errors": {"material_id": ["Матеріал не знайдено"]}}
    parent_asm: Assembly | None = None
    if payload.parent_assembly_id is not None:
        parent_asm = get_object_or_404(
            Assembly,
            pk=payload.parent_assembly_id,
            project=project,
        )
    try:
        part = create_part(
            project=project,
            material=material,
            name=payload.name,
            code=payload.code,
            length_mm=payload.length_mm,
            unit_weight_kg=payload.unit_weight_kg,
            drawing_sheet_id=payload.drawing_sheet_id,
            default_unit_id=payload.default_unit_id,
            group_id=payload.group_id,
            notes=payload.notes,
            parent_assembly=parent_asm,
            user=request.user,
        )
    except DjangoValidationError as exc:
        return _validation_error_envelope(exc)
    except IntegrityError:
        return 409, {"errors": {"non_field_errors": ["Запис з таким кодом вже існує"]}}
    return 201, _part_to_schema_full(part)


@router.patch(
    "/projects/{project_id}/parts/{part_id}/",
    response={200: PartOut, 400: dict, 409: dict},
)
def update_part_endpoint(request, project_id: int, part_id: int, payload: PartUpdate):
    require_admin(request.user)
    part = get_object_or_404(Part, pk=part_id, project_id=project_id)
    fields = payload.dict(exclude_unset=True)
    try:
        update_part(part, fields=fields, user=request.user)
    except DjangoValidationError as exc:
        return _validation_error_envelope(exc)
    except IntegrityError:
        return 409, {"errors": {"code": ["Запис з таким кодом вже існує"]}}
    return 200, _part_to_schema_full(part)


@router.delete(
    "/projects/{project_id}/parts/{part_id}/",
    response={204: None, 409: dict},
)
def delete_part_endpoint(request, project_id: int, part_id: int):
    require_admin(request.user)
    part = get_object_or_404(Part, pk=part_id, project_id=project_id)
    try:
        delete_part(part, user=request.user)
    except DjangoValidationError as exc:
        return _validation_error_envelope(exc)
    except IntegrityError:
        return 409, {"errors": {"non_field_errors": ["Не можна видалити: запис використовується"]}}
    return 204, None


# ---------------------------------------------------------------------------
# Assembly CRUD (trailing-slash, richer schema, filtering)
# ---------------------------------------------------------------------------

_ASSEMBLY_CONFLICT_MARKERS = {"вже існує", "використовується", "цикл"}


def _assembly_to_schema_full(a: Assembly) -> dict:
    return {
        "id": a.id,
        "project_id": a.project_id,
        "code": a.code,
        "name": a.name,
        "quantity_planned": a.quantity_planned,
        "unit_weight_kg": a.unit_weight_kg,
        "drawing_sheet_id": a.drawing_sheet_id,
        "default_unit_id": a.default_unit_id,
        "group_id": a.group_id,
        "group_path": _group_path(a.group_id),
        "notes": a.notes,
        "is_active": a.is_active,
        "created_at": a.created_at,
        "updated_at": a.updated_at,
    }


def _assembly_validation_envelope(
    exc: DjangoValidationError, default_status: int = 400
) -> tuple[int, dict]:
    """Like _validation_error_envelope but uses Assembly conflict markers."""
    if hasattr(exc, "message_dict"):
        errors = dict(exc.message_dict)
    elif hasattr(exc, "messages"):
        errors = {"non_field_errors": list(exc.messages)}
    else:
        errors = {"non_field_errors": [str(exc)]}
    flat = " ".join(str(v) for vals in errors.values() for v in vals).lower()
    is_conflict = any(m.lower() in flat for m in _ASSEMBLY_CONFLICT_MARKERS)
    status = 409 if is_conflict else default_status
    return status, {"errors": errors}


@router.get(
    "/projects/{project_id}/assemblies/{assembly_id}/",
    response=AssemblyOut,
)
def get_assembly(request, project_id: int, assembly_id: int):
    asm = get_object_or_404(Assembly, pk=assembly_id, project_id=project_id)
    return _assembly_to_schema_full(asm)


@router.post(
    "/projects/{project_id}/assemblies/",
    response={201: AssemblyOut, 400: dict, 409: dict},
)
def create_assembly_endpoint(request, project_id: int, payload: AssemblyCreate):
    require_admin(request.user)
    project = get_object_or_404(Project, pk=project_id)
    parent_asm: Assembly | None = None
    if payload.parent_assembly_id is not None:
        parent_asm = get_object_or_404(
            Assembly,
            pk=payload.parent_assembly_id,
            project=project,
        )
    try:
        asm = create_assembly(
            project=project,
            name=payload.name,
            code=payload.code,
            quantity_planned=payload.quantity_planned,
            unit_weight_kg=payload.unit_weight_kg,
            drawing_sheet_id=payload.drawing_sheet_id,
            default_unit_id=payload.default_unit_id,
            group_id=payload.group_id,
            notes=payload.notes,
            parent_assembly=parent_asm,
            user=request.user,
        )
    except DjangoValidationError as exc:
        return _assembly_validation_envelope(exc)
    except IntegrityError:
        return 409, {"errors": {"non_field_errors": ["Запис з таким кодом вже існує"]}}
    return 201, _assembly_to_schema_full(asm)


@router.patch(
    "/projects/{project_id}/assemblies/{assembly_id}/",
    response={200: AssemblyOut, 400: dict, 409: dict},
)
def update_assembly_endpoint(request, project_id: int, assembly_id: int, payload: AssemblyUpdate):
    require_admin(request.user)
    asm = get_object_or_404(Assembly, pk=assembly_id, project_id=project_id)
    fields = payload.dict(exclude_unset=True)
    try:
        update_assembly(asm, fields=fields, user=request.user)
    except DjangoValidationError as exc:
        return _assembly_validation_envelope(exc)
    except IntegrityError:
        return 409, {"errors": {"code": ["Запис з таким кодом вже існує"]}}
    return 200, _assembly_to_schema_full(asm)


@router.delete(
    "/projects/{project_id}/assemblies/{assembly_id}/",
    response={204: None, 409: dict},
)
def delete_assembly_endpoint(request, project_id: int, assembly_id: int):
    require_admin(request.user)
    asm = get_object_or_404(Assembly, pk=assembly_id, project_id=project_id)
    try:
        delete_assembly(asm, user=request.user)
    except DjangoValidationError as exc:
        return _assembly_validation_envelope(exc)
    except IntegrityError:
        return 409, {"errors": {"non_field_errors": ["Не можна видалити: запис використовується"]}}
    return 204, None


# ---------------------------------------------------------------------------
# "Used in" relations (read-only, project-scoped)
# ---------------------------------------------------------------------------


@router.get(
    "/projects/{project_id}/parts/{part_id}/used-in/",
    response=list[UsedInAssemblyOut],
)
def list_assemblies_using_part(request, project_id: int, part_id: int):
    """Parent assemblies that include this Part as a component, with the
    per-parent quantity. Used by the inspector «Використовується у» section."""
    get_object_or_404(Part, pk=part_id, project_id=project_id)
    qs = (
        AssemblyComponent.objects.filter(
            project_id=project_id,
            component_part_id=part_id,
        )
        .select_related("parent_assembly")
        .order_by("parent_assembly__code")
    )
    return [
        {
            "assembly_id": c.parent_assembly_id,
            "code": c.parent_assembly.code,
            "name": c.parent_assembly.name,
            "quantity": c.quantity,
        }
        for c in qs
    ]


@router.get(
    "/projects/{project_id}/assemblies/{assembly_id}/used-in/",
    response=list[UsedInAssemblyOut],
)
def list_assemblies_using_assembly(request, project_id: int, assembly_id: int):
    """Parent assemblies that include this Assembly as a sub-component."""
    get_object_or_404(Assembly, pk=assembly_id, project_id=project_id)
    qs = (
        AssemblyComponent.objects.filter(
            project_id=project_id,
            component_assembly_id=assembly_id,
        )
        .select_related("parent_assembly")
        .order_by("parent_assembly__code")
    )
    return [
        {
            "assembly_id": c.parent_assembly_id,
            "code": c.parent_assembly.code,
            "name": c.parent_assembly.name,
            "quantity": c.quantity,
        }
        for c in qs
    ]


@router.get(
    "/projects/{project_id}/materials/{material_id}/used-in/",
    response=list[UsedInPartOut],
)
def list_parts_using_material(request, project_id: int, material_id: int):
    """Parts in this project that have `material_id` as their material."""
    get_object_or_404(Project, pk=project_id)
    qs = (
        Part.objects.filter(project_id=project_id, material_id=material_id)
        .only("id", "code", "name")
        .order_by("code")
    )
    return [{"part_id": p.id, "code": p.code, "name": p.name} for p in qs]


# ---------------------------------------------------------------------------
# AssemblyComponent CRUD
# ---------------------------------------------------------------------------

_COMPONENT_CONFLICT_MARKERS = {"цикл", "вже існує"}


def _component_to_schema(c: AssemblyComponent) -> dict:
    cid: int
    if c.component_part_id:
        assert c.component_part is not None  # FK implies row exists
        kind = "DET"
        cid = c.component_part_id
        ccode = c.component_part.code
        cname = c.component_part.name
    else:
        assert c.component_assembly_id is not None  # constraint: exactly one of part/assembly
        assert c.component_assembly is not None  # FK implies row exists
        kind = "ASM"
        cid = c.component_assembly_id
        ccode = c.component_assembly.code
        cname = c.component_assembly.name
    return {
        "id": c.id,
        "project_id": c.project_id,
        "parent_assembly_id": c.parent_assembly_id,
        "component_kind": kind,
        "component_id": cid,
        "component_code": ccode,
        "component_name": cname,
        "quantity": c.quantity,
        "created_at": c.created_at,
        "updated_at": c.updated_at,
    }


@router.post(
    "/projects/{project_id}/assemblies/{assembly_id}/components/",
    response={201: AssemblyComponentOut, 400: dict, 409: dict},
)
def create_component_endpoint(
    request,
    project_id: int,
    assembly_id: int,
    payload: AssemblyComponentCreate,
):
    require_admin(request.user)
    parent = get_object_or_404(Assembly, pk=assembly_id, project_id=project_id)
    try:
        c = create_component(
            parent_assembly=parent,
            component_kind=payload.component_kind,
            component_id=payload.component_id,
            quantity=payload.quantity,
            user=request.user,
        )
    except DjangoValidationError as exc:
        return extract_cycle_response(exc, message_markers=_COMPONENT_CONFLICT_MARKERS)
    return 201, _component_to_schema(c)


@router.patch(
    "/projects/{project_id}/assembly-components/{component_id}/",
    response={200: AssemblyComponentOut, 400: dict, 409: dict},
)
def update_component_endpoint(
    request,
    project_id: int,
    component_id: int,
    payload: AssemblyComponentUpdate,
):
    require_admin(request.user)
    c = get_object_or_404(AssemblyComponent, pk=component_id, project_id=project_id)
    fields = payload.dict(exclude_unset=True)
    try:
        update_component(c, fields=fields, user=request.user)
    except DjangoValidationError as exc:
        return extract_cycle_response(exc, message_markers=_COMPONENT_CONFLICT_MARKERS)
    return 200, _component_to_schema(c)


@router.delete(
    "/projects/{project_id}/assembly-components/{component_id}/",
    response={204: None},
)
def delete_component_endpoint(request, project_id: int, component_id: int):
    require_admin(request.user)
    c = get_object_or_404(AssemblyComponent, pk=component_id, project_id=project_id)
    delete_component(c, user=request.user)
    return 204, None


# ---------------------------------------------------------------------------
# NomenclatureGroup CRUD
# ---------------------------------------------------------------------------

_GROUP_CONFLICT_MARKERS = {"вже існує", "цикл", "нащадок"}


def _group_to_schema(g: NomenclatureGroup) -> dict:
    return {
        "id": g.id,
        "project_id": g.project_id,
        "parent_id": g.parent_id,
        "code": g.code,
        "name": g.name,
        "is_active": g.is_active,
    }


def _group_validation_envelope(
    exc: DjangoValidationError, default_status: int = 400
) -> tuple[int, dict]:
    if hasattr(exc, "message_dict"):
        errors = dict(exc.message_dict)
    elif hasattr(exc, "messages"):
        errors = {"non_field_errors": list(exc.messages)}
    else:
        errors = {"non_field_errors": [str(exc)]}
    flat = " ".join(str(v) for vals in errors.values() for v in vals).lower()
    is_conflict = any(m.lower() in flat for m in _GROUP_CONFLICT_MARKERS)
    status = 409 if is_conflict else default_status
    return status, {"errors": errors}


@router.get("/nomenclature-groups/", response=list[NomenclatureGroupOut])
def list_groups(
    request,
    project_id: int | None = None,
    parent_id: int | None = None,
    q: str | None = None,
    is_active: bool = True,
    limit: int = 500,
):
    qs = NomenclatureGroup.objects.all()
    if is_active:
        qs = qs.filter(is_active=True)
    if project_id is not None:
        qs = qs.filter(project_id=project_id)
    if parent_id is not None:
        qs = qs.filter(parent_id=parent_id)
    if q:
        qs = qs.filter(Q(code__icontains=q) | Q(name__icontains=q))
    return [
        _group_to_schema(g) for g in qs.order_by("project_id", "code")[: max(1, min(limit, 1000))]
    ]


@router.get("/nomenclature-groups/{group_id}/", response=NomenclatureGroupOut)
def get_group(request, group_id: int):
    g = get_object_or_404(NomenclatureGroup, pk=group_id)
    return _group_to_schema(g)


@router.post(
    "/nomenclature-groups/",
    response={201: NomenclatureGroupOut, 400: dict, 409: dict},
)
def create_group_endpoint(request, payload: NomenclatureGroupCreate):
    require_admin(request.user)
    project = None
    if payload.project_id is not None:
        project = get_object_or_404(Project, pk=payload.project_id)
    parent = None
    if payload.parent_id is not None:
        parent = get_object_or_404(NomenclatureGroup, pk=payload.parent_id, is_active=True)
    try:
        g = create_group(
            project,
            parent=parent,
            code=payload.code,
            name=payload.name,
            user=request.user,
        )
    except DjangoValidationError as exc:
        return _group_validation_envelope(exc)
    return 201, _group_to_schema(g)


@router.patch(
    "/nomenclature-groups/{group_id}/",
    response={200: NomenclatureGroupOut, 400: dict, 409: dict},
)
def update_group_endpoint(request, group_id: int, payload: NomenclatureGroupUpdate):
    require_admin(request.user)
    g = get_object_or_404(NomenclatureGroup, pk=group_id)
    fields = payload.dict(exclude_unset=True)

    move_keys = {"parent_id", "project_id"}
    rename_keys = {"code", "name"}
    other_keys = set(fields.keys()) - move_keys - rename_keys

    try:
        # Apply move first if requested
        if move_keys & set(fields.keys()):
            move_group(
                g,
                target_parent_id=fields.get("parent_id", g.parent_id),
                target_project_id=fields.get("project_id", g.project_id),
                user=request.user,
            )
        # Then rename if requested
        if rename_keys & set(fields.keys()):
            rename_group(
                g,
                code=fields.get("code", g.code),
                name=fields.get("name", g.name),
                user=request.user,
            )
        # Other fields (e.g. is_active toggle)
        if other_keys:
            for k in other_keys:
                setattr(g, k, fields[k])
            g.full_clean()
            g.save()
    except DjangoValidationError as exc:
        return _group_validation_envelope(exc)
    g.refresh_from_db()
    return 200, _group_to_schema(g)


@router.delete(
    "/nomenclature-groups/{group_id}/",
    response={204: None, 409: dict},
)
def delete_group_endpoint(request, group_id: int):
    require_admin(request.user)
    g = get_object_or_404(NomenclatureGroup, pk=group_id, is_active=True)
    try:
        delete_group_with_orphan_up(g, user=request.user)
    except DjangoValidationError as exc:
        return _group_validation_envelope(exc)
    return 204, None


# ---------------------------------------------------------------------------
# Auxiliary read-only endpoints (FK pickers)
# ---------------------------------------------------------------------------


def _unit_to_out(u: UnitOfMeasure) -> dict:
    return {
        "id": u.id,
        "code": u.code,
        "name": u.name,
        "short_name": u.short_name,
        "is_active": u.is_active,
    }


@router.get("/units-of-measure/", response=list[UnitOfMeasureOut])
def list_units(request, q: str | None = None, is_active: bool = True):
    qs = UnitOfMeasure.objects.all()
    if is_active:
        qs = qs.filter(is_active=True)
    if q:
        qs = qs.filter(Q(code__icontains=q) | Q(name__icontains=q) | Q(short_name__icontains=q))
    return [_unit_to_out(u) for u in qs.order_by("code")]


@router.post("/units-of-measure/", response={200: UnitOfMeasureOut, 400: dict, 409: dict})
def create_unit_endpoint(request, payload: UnitOfMeasureCreate):
    require_admin(request.user)
    try:
        unit = create_unit(name=payload.name, short_name=payload.short_name)
    except DjangoValidationError as exc:
        return 400, {
            "errors": getattr(exc, "message_dict", {"non_field_errors": list(exc.messages)})
        }
    except IntegrityError:
        return 409, {"errors": {"non_field_errors": ["Запис вже існує"]}}
    return 200, _unit_to_out(unit)


@router.patch("/units-of-measure/{unit_id}", response={200: UnitOfMeasureOut, 400: dict, 409: dict})
def update_unit_endpoint(request, unit_id: int, payload: UnitOfMeasureUpdate):
    require_admin(request.user)
    unit = get_object_or_404(UnitOfMeasure, pk=unit_id)
    fields = payload.dict(exclude_unset=True)
    try:
        update_unit(unit, fields=fields)
    except DjangoValidationError as exc:
        return 400, {
            "errors": getattr(exc, "message_dict", {"non_field_errors": list(exc.messages)})
        }
    except IntegrityError:
        return 409, {"errors": {"non_field_errors": ["Запис вже існує"]}}
    return 200, _unit_to_out(unit)


@router.delete("/units-of-measure/{unit_id}", response={204: None, 409: dict})
def delete_unit_endpoint(request, unit_id: int):
    require_admin(request.user)
    unit = get_object_or_404(UnitOfMeasure, pk=unit_id)
    try:
        delete_unit(unit)
    except DjangoValidationError as exc:
        return 409, {
            "errors": getattr(exc, "message_dict", {"non_field_errors": list(exc.messages)})
        }
    return 204, None


@router.get(
    "/projects/{project_id}/drawing-files/",
    response=list[DrawingFileOut],
)
def list_drawing_files(request, project_id: int, q: str | None = None, limit: int = 100):
    get_object_or_404(Project, pk=project_id)
    qs = ProjectDrawingFile.objects.filter(project_id=project_id)
    if q:
        qs = qs.filter(name__icontains=q)
    return [
        {
            "id": f.id,
            "project_id": f.project_id,
            "name": f.name,
            "sheet_count": f.sheets.count(),
        }
        for f in qs.order_by("name")[: max(1, min(limit, 500))]
    ]


@router.get(
    "/drawing-files/{file_id}/sheets/",
    response=list[DrawingSheetOut],
)
def list_drawing_sheets(request, file_id: int, q: str | None = None, limit: int = 200):
    get_object_or_404(ProjectDrawingFile, pk=file_id)
    qs = DrawingSheet.objects.filter(file_id=file_id).select_related("file")
    if q:
        qs = qs.filter(sheet_no__icontains=q)
    return [sheet_to_out_dict(s) for s in qs.order_by("sheet_no")[: max(1, min(limit, 500))]]


@router.get(
    "/drawing-sheets/{sheet_id}/",
    response=DrawingSheetOut,
)
def get_drawing_sheet(request, sheet_id: int):
    sheet = get_object_or_404(DrawingSheet.objects.select_related("file"), pk=sheet_id)
    return sheet_to_out_dict(sheet)
