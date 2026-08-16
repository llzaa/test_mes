from django.contrib.auth import authenticate, login, logout
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.utils import IntegrityError
from django.http import HttpRequest
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django_ratelimit.decorators import ratelimit
from ninja import Router, Schema

from apps.core.models import Position, User
from apps.core.permissions import require_admin
from apps.core.schemas import (
    PositionCreate,
    PositionOut,
    PositionUpdate,
    UserCreate,
    UserOut,
    UserUpdate,
)
from apps.core.services.positions import (
    create_position,
    delete_position,
    update_position,
)
from apps.core.services.users import (
    create_worker_user,
    list_users,
    update_user,
)

router = Router(tags=["система"])


@router.get("/health", auth=None)
def health(request) -> dict[str, str]:
    return {"status": "ok"}


class LoginPayload(Schema):
    email: str
    password: str


class UserResponse(Schema):
    id: int
    tab_no: str
    email: str | None
    full_name: str
    first_name: str
    last_name: str
    is_staff: bool


class AuthStatusResponse(Schema):
    authenticated: bool
    user: UserResponse | None = None


@router.post("/auth/login", auth=None)
@ratelimit(key="ip", rate="5/5m", method="POST", block=True)
def auth_login(request: HttpRequest, payload: LoginPayload) -> dict:
    user = authenticate(request, username=payload.email, password=payload.password)
    if user is None:
        return {"success": False, "error": "Невірний email або пароль"}
    login(request, user)
    return {
        "success": True,
        "user": {
            "id": user.id,
            "tab_no": user.tab_no,
            "email": user.email,
            "full_name": user.full_name,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "is_staff": user.is_staff,
        },
    }


@router.post("/auth/logout", auth=None)
def auth_logout(request) -> dict:
    logout(request)
    return {"success": True}


@router.get("/auth/me", auth=None)
def auth_me(request) -> AuthStatusResponse:
    if request.user.is_authenticated:
        return AuthStatusResponse(
            authenticated=True,
            user=UserResponse(
                id=request.user.id,
                tab_no=request.user.tab_no,
                email=request.user.email,
                full_name=request.user.full_name,
                first_name=request.user.first_name,
                last_name=request.user.last_name,
                is_staff=request.user.is_staff,
            ),
        )
    return AuthStatusResponse(authenticated=False)


@router.get("/auth/csrf", auth=None)
def auth_csrf(request) -> dict:
    return {"csrfToken": get_token(request)}


# ============ Users ============


def _user_to_out(u: User) -> dict:
    position = u.position if u.position_id else None
    position_code = position.code if position is not None else None
    position_name = position.name if position is not None else None
    return {
        "id": u.id,
        "tab_no": u.tab_no,
        "full_name": u.full_name,
        "first_name": u.first_name,
        "last_name": u.last_name,
        "patronymic": u.patronymic,
        "email": u.email,
        "is_active": u.is_active,
        "is_staff": u.is_staff,
        "position_id": u.position_id,
        "position_code": position_code,
        "position_name": position_name,
    }


@router.get("/users/", response=list[UserOut])
def list_users_endpoint(request, include_archived: bool = False):
    return [_user_to_out(u) for u in list_users(include_archived=include_archived)]


@router.post("/users/", response={200: UserOut, 400: dict, 409: dict})
def create_user_endpoint(request, payload: UserCreate):
    require_admin(request.user)
    try:
        user = create_worker_user(
            tab_no=payload.tab_no,
            first_name=payload.first_name,
            last_name=payload.last_name,
            patronymic=payload.patronymic,
            position_id=payload.position_id,
        )
    except DjangoValidationError as exc:
        return 400, {
            "errors": getattr(exc, "message_dict", {"non_field_errors": list(exc.messages)})
        }
    except IntegrityError:
        return 409, {"errors": {"tab_no": ["Користувач з таким табельним вже існує"]}}
    return 200, _user_to_out(user)


@router.patch("/users/{user_id}", response={200: UserOut, 400: dict, 409: dict})
def update_user_endpoint(request, user_id: int, payload: UserUpdate):
    require_admin(request.user)
    user = get_object_or_404(User, pk=user_id)
    fields = payload.dict(exclude_unset=True)
    try:
        update_user(user, fields=fields)
    except DjangoValidationError as exc:
        return 400, {
            "errors": getattr(exc, "message_dict", {"non_field_errors": list(exc.messages)})
        }
    except IntegrityError:
        return 409, {"errors": {"tab_no": ["Користувач з таким табельним вже існує"]}}
    return 200, _user_to_out(user)


# ============ Positions ============


def _position_to_out(p: Position) -> dict:
    return {
        "id": p.id,
        "code": p.code,
        "name": p.name,
        "is_active": p.is_active,
    }


@router.get("/positions", response=list[PositionOut])
def list_positions_endpoint(request, include_inactive: bool = False):
    qs = Position.objects.all() if include_inactive else Position.objects.filter(is_active=True)
    return [_position_to_out(p) for p in qs.order_by("code")]


def _position_validation_envelope(exc: DjangoValidationError) -> tuple[int, dict]:
    md = getattr(exc, "message_dict", None) or {
        "non_field_errors": list(getattr(exc, "messages", [str(exc)]))
    }
    flat = " ".join(str(v) for vals in md.values() for v in vals).lower()
    status = 409 if "вже існує" in flat or "already exists" in flat else 400
    return status, {"errors": md}


@router.post("/positions", response={200: PositionOut, 400: dict, 409: dict})
def create_position_endpoint(request, payload: PositionCreate):
    require_admin(request.user)
    try:
        pos = create_position(code=payload.code, name=payload.name)
    except DjangoValidationError as exc:
        return _position_validation_envelope(exc)
    except IntegrityError:
        return 409, {"errors": {"code": ["Посада з таким кодом вже існує"]}}
    return 200, _position_to_out(pos)


@router.patch("/positions/{position_id}", response={200: PositionOut, 400: dict, 409: dict})
def update_position_endpoint(request, position_id: int, payload: PositionUpdate):
    require_admin(request.user)
    pos = get_object_or_404(Position, pk=position_id)
    fields = payload.dict(exclude_unset=True)
    try:
        update_position(pos, fields=fields)
    except DjangoValidationError as exc:
        return _position_validation_envelope(exc)
    except IntegrityError:
        return 409, {"errors": {"code": ["Посада з таким кодом вже існує"]}}
    return 200, _position_to_out(pos)


@router.delete("/positions/{position_id}", response={204: None, 409: dict})
def delete_position_endpoint(request, position_id: int):
    require_admin(request.user)
    pos = get_object_or_404(Position, pk=position_id)
    try:
        delete_position(pos)
    except DjangoValidationError as exc:
        return 409, {
            "errors": getattr(exc, "message_dict", {"non_field_errors": list(exc.messages)})
        }
    return 204, None
