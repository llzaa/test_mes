from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from django.test import RequestFactory
from ninja.errors import HttpError

from apps.common.exception_handlers import (
    handle_django_validation_error,
    map_validation_error_to_http,
)


def test_dict_form_returns_errors_envelope():
    """ValidationError({'field': ['msg']}) → {'errors': {'field': ['msg']}} (no Python-repr leak)."""
    request = RequestFactory().post("/api/x")
    api = type(
        "StubApi",
        (),
        {"create_response": staticmethod(lambda req, payload, status: (status, payload))},
    )()
    exc = DjangoValidationError(
        {"kerf_mm": ["Має бути додатнім"], "remnant_threshold_mm": ["Замале"]}
    )

    status, body = handle_django_validation_error(api, request, exc)

    assert status == 400
    assert body == {
        "errors": {"kerf_mm": ["Має бути додатнім"], "remnant_threshold_mm": ["Замале"]}
    }


def test_string_form_returns_non_field_errors():
    """ValidationError('msg') → {'errors': {'non_field_errors': ['msg']}}."""
    request = RequestFactory().post("/api/x")
    api = type(
        "StubApi",
        (),
        {"create_response": staticmethod(lambda req, payload, status: (status, payload))},
    )()
    exc = DjangoValidationError("Усе погано")

    status, body = handle_django_validation_error(api, request, exc)

    assert status == 400
    assert body == {"errors": {"non_field_errors": ["Усе погано"]}}


# --- Tests for the shared map_validation_error_to_http helper ---


def test_returns_400_when_no_conflict_keys():
    exc = DjangoValidationError({"name": ["обовʼязкове"]})
    http = map_validation_error_to_http(exc, conflict_keys={"status"})
    assert isinstance(http, HttpError)
    assert http.status_code == 400


def test_returns_409_when_conflict_key_present():
    exc = DjangoValidationError({"status": ["draft expected"]})
    http = map_validation_error_to_http(exc, conflict_keys={"status"})
    assert http.status_code == 409


def test_returns_409_for_string_form_when_marker_in_message():
    exc = DjangoValidationError("Створює цикл: A → B → A")
    http = map_validation_error_to_http(
        exc,
        conflict_keys=set(),
        message_markers={"цикл"},
    )
    assert http.status_code == 409


def test_returns_400_string_form_no_marker():
    exc = DjangoValidationError("Просто помилка валідації")
    http = map_validation_error_to_http(
        exc,
        conflict_keys=set(),
        message_markers={"цикл"},
    )
    assert http.status_code == 400


def test_returns_409_for_dict_form_when_marker_in_field_value():
    """Marker matches in a field's value text, not the field name."""
    exc = DjangoValidationError(
        {
            "non_field_errors": ["Створює цикл: ASM-A → ASM-B → ASM-A"],
        }
    )
    http = map_validation_error_to_http(
        exc,
        conflict_keys=set(),
        message_markers={"цикл"},
    )
    assert http.status_code == 409
