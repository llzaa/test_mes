from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.db.utils import IntegrityError
from django.shortcuts import get_object_or_404
from ninja import Router
from ninja.errors import HttpError

from apps.catalog.models import Material
from apps.catalog.schemas import (
    MaterialCreate,
    MaterialOut,
    MaterialUpdate,
)
from apps.catalog.services.materials import delete_material as delete_material_service
from apps.common.exception_handlers import map_validation_error_to_http
from apps.core.permissions import require_admin

router = Router(tags=["catalog"])

_CONFLICT_MARKERS = {"вже існує", "використовується"}


def _group_path(group_id: int | None) -> list[str]:
    """Walk a NomenclatureGroup chain up to the root. Lazy-imports
    apps.bom.models to avoid a top-level cross-app import that re-ordered
    pydantic forward-ref resolution and broke `/api/openapi.json`."""
    if group_id is None:
        return []
    from apps.bom.models import NomenclatureGroup  # local: see docstring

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


def _to_schema(m: Material) -> dict:
    return {
        "id": m.id,
        "code": m.code,
        "name": m.name,
        "default_unit_id": m.default_unit_id,
        "group_id": m.group_id,
        "group_path": _group_path(m.group_id),
        "notes": m.notes,
        "is_active": m.is_active,
        "created_at": m.created_at,
        "updated_at": m.updated_at,
    }


@router.get("/materials", response=list[MaterialOut])
def list_materials(
    request,
    group_id: int | None = None,
    q: str | None = None,
    include_inactive: bool = False,
    limit: int = 200,
):
    qs = Material.objects.all()
    if not include_inactive:
        qs = qs.filter(is_active=True)
    if group_id is not None:
        qs = qs.filter(group_id=group_id)
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(code__icontains=q))
    return [_to_schema(m) for m in qs.order_by("code")[: max(1, min(limit, 500))]]


@router.get("/materials/{material_id}", response=MaterialOut)
def get_material(request, material_id: int):
    return _to_schema(get_object_or_404(Material, pk=material_id))


@router.post("/materials", response=MaterialOut)
def create_material(request, payload: MaterialCreate):
    require_admin(request.user)
    try:
        m = Material(**payload.dict())
        m.save()
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(exc, message_markers=_CONFLICT_MARKERS) from exc
    except IntegrityError as exc:
        raise HttpError(409, "Запис з таким кодом вже існує") from exc
    return _to_schema(m)


@router.patch("/materials/{material_id}", response=MaterialOut)
def update_material(request, material_id: int, payload: MaterialUpdate):
    require_admin(request.user)
    m = get_object_or_404(Material, pk=material_id)
    data = payload.dict(exclude_unset=True)
    for key, value in data.items():
        setattr(m, key, value)
    try:
        m.save()
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(exc, message_markers=_CONFLICT_MARKERS) from exc
    except IntegrityError as exc:
        raise HttpError(409, "Запис з таким кодом вже існує") from exc
    return _to_schema(m)


@router.delete("/materials/{material_id}", response={204: None, 409: dict})
def delete_material(request, material_id: int):
    require_admin(request.user)
    m = get_object_or_404(Material, pk=material_id)
    try:
        delete_material_service(m, user=request.user)
    except DjangoValidationError as exc:
        errors = (
            exc.message_dict
            if hasattr(exc, "message_dict")
            else {"non_field_errors": list(exc.messages)}
        )
        return 409, {"errors": errors}
    return 204, None
