"""Centralized permission matrix for Phase 5b endpoints.

For each state-transition + actual-editing endpoint, verify:
- admin + non-admin authenticated user → NOT 403 (they may get 409
  for wrong state, etc., but pass the auth gate)
- unauthenticated → 401 or 403
"""

import pytest
from django.test import Client


@pytest.fixture
def api_client_admin(admin_user):
    client = Client()
    client.force_login(admin_user)
    return client


@pytest.fixture
def api_client_non_admin(non_admin_user):
    client = Client()
    client.force_login(non_admin_user)
    return client


@pytest.fixture
def api_client_unauthenticated(db):
    return Client()


# List of (method, url_template, body) for each Phase 5b endpoint.
# url_template uses {work_order_id} and {line_id}.
# Note: all actual-editing endpoints use fake line_id=1 since we test auth only.
PHASE5B_ENDPOINTS = [
    # State transitions (2 endpoints — ADR-0004: DRAFT↔POSTED only)
    ("post", "/api/work-orders/{work_order_id}/post", {}),
    ("post", "/api/work-orders/{work_order_id}/unpost", {}),
    # Actual-editing у POSTED тепер живе під звичайним PATCH /<resource>-lines/{id}.
    (
        "patch",
        "/api/issue-lines/{line_id}",
        {"actual_quantity": 1, "reason": "x"},
    ),
    (
        "patch",
        "/api/output-lines/{line_id}",
        {"actual_quantity": 1, "reason": "x"},
    ),
]


@pytest.mark.django_db
@pytest.mark.parametrize("method,url_template,body", PHASE5B_ENDPOINTS)
def test_phase5b_endpoint_admin_passes_auth_gate(
    api_client_admin,
    wo_draft_cutter,
    method,
    url_template,
    body,
):
    """Admin should NOT get 403. May get 400/404/409 for other reasons but not auth."""
    url = url_template.format(work_order_id=wo_draft_cutter.id, line_id=1)
    resp = getattr(api_client_admin, method)(
        url,
        data=body,
        content_type="application/json",
    )
    assert resp.status_code != 403, (
        f"{method.upper()} {url} with admin role returned 403 (auth failure)"
    )


@pytest.mark.django_db
@pytest.mark.parametrize("method,url_template,body", PHASE5B_ENDPOINTS)
def test_phase5b_endpoint_non_admin_passes_auth_gate(
    api_client_non_admin,
    wo_draft_cutter,
    method,
    url_template,
    body,
):
    """Non-admin user should NOT get 403."""
    url = url_template.format(work_order_id=wo_draft_cutter.id, line_id=1)
    resp = getattr(api_client_non_admin, method)(
        url,
        data=body,
        content_type="application/json",
    )
    assert resp.status_code != 403, (
        f"{method.upper()} {url} with non-admin user returned 403 (auth failure)"
    )


@pytest.mark.django_db
@pytest.mark.parametrize("method,url_template,body", PHASE5B_ENDPOINTS)
def test_phase5b_endpoint_denies_unauthenticated(
    api_client_unauthenticated,
    wo_draft_cutter,
    method,
    url_template,
    body,
):
    """Anonymous requests should get 401 or 403 (not 200 or 4xx business)."""
    url = url_template.format(work_order_id=wo_draft_cutter.id, line_id=1)
    resp = getattr(api_client_unauthenticated, method)(
        url,
        data=body,
        content_type="application/json",
    )
    assert resp.status_code in (401, 403), (
        f"{method.upper()} {url} anonymous returned {resp.status_code} (expected 401/403)"
    )
