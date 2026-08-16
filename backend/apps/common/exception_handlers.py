from typing import Any

from django.core.exceptions import ValidationError
from django.http import HttpRequest, HttpResponseBase
from ninja import NinjaAPI
from ninja.errors import HttpError


def handle_django_validation_error(
    api: NinjaAPI,
    request: HttpRequest,
    exc: ValidationError,
) -> HttpResponseBase:
    """Map Django ValidationError into canonical {"errors": {field: [msg]}} 400 envelope.

    SCOPE: This is the *default* (400-only) handler. State-transition endpoints
    that need to distinguish 400 (business validation) from 409 (state conflict)
    must continue to wrap their service calls in try/except and use a local
    helper like the shared `apps.common.exception_handlers.map_validation_error_to_http` —
    DjangoValidationError caught locally takes precedence over this global
    handler.

    Per AGENTS.md "Error Response Codes":
      - 400: business validation (e.g. invalid quantity, missing required field)
      - 409: state conflict (wrong status for action, cancel-posted with deps,
             cross-project FK)

    This handler returns 400 unconditionally. It MUST NOT be relied on for
    409-routing behavior.

    Handles both Django ValidationError forms:
      - dict form: ValidationError({"field": ["msg1", "msg2"]})  → {"errors": {"field": [...]}}
      - string form: ValidationError("msg")  → {"errors": {"non_field_errors": ["msg"]}}
    """
    if hasattr(exc, "message_dict"):
        errors = exc.message_dict
    elif hasattr(exc, "messages"):
        errors = {"non_field_errors": list(exc.messages)}
    else:
        errors = {"non_field_errors": [str(exc)]}
    return api.create_response(request, {"errors": errors}, status=400)


def _flat_message(exc: ValidationError) -> str:
    """Human-readable одна-фраза замість Django dict repr `{'field': ['msg']}`.

    Першочергово — concatenate всі messages з `exc.message_dict.values()`. Якщо
    message_dict нема — fallback до `exc.messages`, потім до `str(exc)`.
    """
    md = getattr(exc, "message_dict", None) or {}
    msgs = [str(m) for vals in md.values() for m in vals]
    if not msgs and hasattr(exc, "messages"):
        msgs = [str(m) for m in exc.messages]
    if not msgs:
        return str(exc)
    return " · ".join(msgs)


def map_validation_error_to_http(
    exc: ValidationError,
    *,
    conflict_keys: set[str] | None = None,
    message_markers: set[str] | None = None,
) -> HttpError:
    """Map a DjangoValidationError to HttpError(400) or HttpError(409).

    Endpoints that distinguish business validation (400) from state conflict
    (409) call this helper inside try/except to choose the right code.

    Args:
        exc: The caught DjangoValidationError.
        conflict_keys: Field names whose presence in ``exc.message_dict`` marks
            the error as a state conflict (409). Example: {"status",
            "deficits"} for work-order transitions.
        message_markers: Substrings to scan for in the flat message text when
            no message_dict / when conflict_keys don't match. Example:
            {"цикл", "вже використовується"} for nomenclature.

    Returns:
        HttpError(409, msg) if a conflict marker matches, else
        HttpError(400, msg). `msg` — flat human-readable, без Python dict repr.
    """
    conflict_keys = conflict_keys or set()
    message_markers = message_markers or set()

    md = getattr(exc, "message_dict", None) or {}
    flat = _flat_message(exc)
    if conflict_keys and (set(md.keys()) & conflict_keys):
        return HttpError(409, flat)

    if message_markers:
        scan = " ".join(str(v) for vals in md.values() for v in vals) if md else ""
        if not scan and hasattr(exc, "messages"):
            scan = " ".join(str(m) for m in exc.messages)
        if not scan:
            scan = flat
        scan_lower = scan.lower()
        if any(marker.lower() in scan_lower for marker in message_markers):
            return HttpError(409, flat)

    return HttpError(400, flat)


def extract_cycle_response(
    exc: ValidationError,
    *,
    message_markers: set[str] | None = None,
) -> tuple[int, dict[str, Any]]:
    """Return (status, body) tuple for cycle/state-conflict errors.

    For BOM cycle detection: service raises ValidationError with ``_cycle_path``
    embedded in message_dict. Strip it from errors and attach at body top-level.

    Returns:
        (409, {"errors": ..., "cycle_path": [...]}) when cycle detected.
        (409, {"errors": ...}) when message contains a conflict marker.
        (400, {"errors": ...}) otherwise.
    """
    if hasattr(exc, "message_dict"):
        errors = dict(exc.message_dict)
    elif hasattr(exc, "messages"):
        errors = {"non_field_errors": list(exc.messages)}
    else:
        errors = {"non_field_errors": [str(exc)]}

    cycle_path = errors.pop("_cycle_path", None)

    flat = " ".join(str(v) for vals in errors.values() for v in vals).lower()
    is_conflict = bool(message_markers and any(m.lower() in flat for m in message_markers))
    status = 409 if (is_conflict or cycle_path) else 400

    body: dict[str, Any] = {"errors": errors}
    if cycle_path:
        body["cycle_path"] = list(cycle_path)
    return status, body
