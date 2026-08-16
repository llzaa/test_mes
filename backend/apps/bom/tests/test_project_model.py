import pytest
from django.db import IntegrityError

from apps.bom.models import Project


@pytest.mark.django_db
def test_project_code_is_unique():
    Project.objects.create(code="PRJ-001", name="A")
    with pytest.raises(IntegrityError):
        Project.objects.create(code="PRJ-001", name="B")
