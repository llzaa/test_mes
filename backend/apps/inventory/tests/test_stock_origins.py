from __future__ import annotations

import pytest

from apps.inventory.services.stock_origins import origins_for_key
from apps.inventory.tests.factories import StockItemFactory


@pytest.mark.django_db
def test_origins_for_part_groups_by_source_work_order(default_warehouse):
    from apps.bom.tests.factories import ProjectFactory
    from apps.core.models import User
    from apps.workorders.tests.factories import WorkOrderFactory

    project = ProjectFactory()
    user = User.objects.create_user(tab_no="WO-USER-1", last_name="Тест")
    wo1 = WorkOrderFactory(project=project, created_by=user)
    wo2 = WorkOrderFactory(project=project, created_by=user)

    si1 = StockItemFactory(
        item_kind="part",
        origin="work_order",
        project=project,
        source_work_order=wo1,
        status="available",
    )
    StockItemFactory(
        item_kind="part",
        part=si1.part,
        warehouse=si1.warehouse,
        project=project,
        origin="work_order",
        source_work_order=wo1,
        status="available",
    )
    StockItemFactory(
        item_kind="part",
        part=si1.part,
        warehouse=si1.warehouse,
        project=project,
        origin="work_order",
        source_work_order=wo2,
        status="available",
    )

    key = f"part:{si1.part.code}:{si1.warehouse_id}:0"
    result = origins_for_key(key)

    assert len(result["origins"]) == 2
    qty_per_wo = {o["ref_id"]: o["quantity"] for o in result["origins"]}
    assert qty_per_wo == {wo1.id: 2, wo2.id: 1}
