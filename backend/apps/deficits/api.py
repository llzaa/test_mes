from django.shortcuts import get_object_or_404
from ninja import Router

from apps.bom.models import Project
from apps.deficits.schemas import DeficitsResponse
from apps.deficits.services.calculate import calculate_deficit

router = Router(tags=["deficits"])


@router.get("/projects/{project_id}/deficits", response=DeficitsResponse)
def get_project_deficits(request, project_id: int):
    project = get_object_or_404(Project, pk=project_id)
    return calculate_deficit(project)
