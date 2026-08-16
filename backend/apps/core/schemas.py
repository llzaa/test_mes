from __future__ import annotations

from ninja import Schema

# ============ Position ============


class PositionOut(Schema):
    id: int
    code: str
    name: str
    is_active: bool


class PositionCreate(Schema):
    code: str
    name: str


class PositionUpdate(Schema):
    code: str | None = None
    name: str | None = None
    is_active: bool | None = None


# ============ User ============


class UserOut(Schema):
    id: int
    tab_no: str
    full_name: str
    first_name: str
    last_name: str
    patronymic: str
    email: str | None
    is_active: bool
    is_staff: bool
    position_id: int | None
    position_code: str | None
    position_name: str | None


class UserCreate(Schema):
    """Worker-style create (no email, no password). Use Django admin for
    operator/admin accounts that need login credentials."""

    tab_no: str
    first_name: str = ""
    last_name: str = ""
    patronymic: str = ""
    position_id: int | None = None


class UserUpdate(Schema):
    tab_no: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    patronymic: str | None = None
    position_id: int | None = None
    is_active: bool | None = None
