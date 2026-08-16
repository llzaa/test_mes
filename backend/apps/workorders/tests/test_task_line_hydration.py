import pytest

from apps.bom.models import Part
from apps.catalog.models import Material
from apps.workorders.models import WorkOrderTaskLine
from apps.workorders.schemas import TaskLineOut


@pytest.mark.django_db
class TestTaskLineHydration:
    def test_part_name_and_code_in_response(self, wo_draft_cutter, operation_cut):
        """TaskLineOut.part_name and part_code are populated from part.name / part.code."""
        material = Material.objects.create(code="M-HYD", name="M-HYD")
        part = Part.objects.create(
            project=wo_draft_cutter.project,
            material=material,
            name="Балка 200×100",
            code="P-HYD-001",
        )
        WorkOrderTaskLine.objects.create(
            work_order=wo_draft_cutter,
            part=part,
            operation=operation_cut,
            quantity=5,
        )

        # Ninja resolves from ORM object — select_related to avoid N+1
        line = WorkOrderTaskLine.objects.select_related("part").get(
            work_order=wo_draft_cutter, part=part
        )
        out = TaskLineOut.from_orm(line)
        assert out.part_name == "Балка 200×100"
        assert out.part_code == "P-HYD-001"
