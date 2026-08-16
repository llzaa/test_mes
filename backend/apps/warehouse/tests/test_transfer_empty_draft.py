"""Transfer empty-draft flow (одноекранне створення, як MIN/GR).

Клік «створити» → одразу детальний редактор. Для цього:
- `source_warehouse` / `destination_warehouse` стають nullable у draft;
- `create_empty_draft` робить draft з temp-номером `T-NEW-...`;
- реальний `T-{code}-{year}-{NNNN}` алокується коли source встановлено;
- `post` вимагає обидва склади.
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.test import Client

from apps.core.models import User
from apps.core.tests.factories import UserFactory
from apps.warehouse.factories import WarehouseFactory
from apps.warehouse.models import Transfer
from apps.warehouse.services import transfer as svc

pytestmark = pytest.mark.django_db


def test_source_dest_warehouse_nullable():
    assert Transfer._meta.get_field("source_warehouse").null is True
    assert Transfer._meta.get_field("destination_warehouse").null is True


def test_create_empty_draft_has_temp_number_and_no_warehouses():
    admin = UserFactory()
    t = svc.create_empty_draft(created_by=admin)
    assert t.pk is not None
    assert t.status == Transfer.Status.DRAFT
    assert t.source_warehouse_id is None
    assert t.destination_warehouse_id is None
    assert t.number.startswith("T-NEW-")


def test_update_draft_allocates_real_number_when_source_set():
    admin = UserFactory()
    t = svc.create_empty_draft(created_by=admin)
    w_src = WarehouseFactory(code="W-SRC-X")
    w_dst = WarehouseFactory(code="W-DST-X")
    t = svc.update_draft(
        transfer=t, source_warehouse=w_src, destination_warehouse=w_dst
    )
    assert not t.number.startswith("T-NEW-")
    assert t.number.startswith("T-W-SRC-X-")


def test_post_requires_both_warehouses():
    admin = UserFactory()
    t = svc.create_empty_draft(created_by=admin)
    with pytest.raises(ValidationError):
        svc.post_transfer(t.id, admin.id)


def test_endpoint_creates_empty_draft_201():
    admin = User.objects.create_superuser(
        tab_no="TE-ADM", email="te-adm@mail.com", password="pw", last_name="A"
    )
    c = Client()
    c.force_login(admin)
    r = c.post("/api/transfers/drafts/")
    assert r.status_code == 201, r.content
    body = r.json()
    assert body["source_warehouse_id"] is None
    assert body["destination_warehouse_id"] is None
    assert Transfer.objects.filter(id=body["id"], status="draft").exists()


def test_endpoint_drafts_403_for_non_admin():
    user = User.objects.create_user(tab_no="TE-USR", email="te-usr@mail.com", password="pw")
    c = Client()
    c.force_login(user)
    r = c.post("/api/transfers/drafts/")
    assert r.status_code == 403, r.content
