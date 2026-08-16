import pytest
from django.db import IntegrityError
from django.db.models.deletion import ProtectedError

from apps.core.models import Position
from apps.core.tests.factories import PositionFactory, UserFactory


@pytest.mark.django_db
def test_position_code_is_unique():
    Position.objects.create(code="ENG", name="Інженер")
    with pytest.raises(IntegrityError):
        Position.objects.create(code="ENG", name="Інший")


@pytest.mark.django_db
def test_position_protect_when_user_assigned():
    pos = PositionFactory()
    UserFactory(position=pos)
    with pytest.raises(ProtectedError):
        pos.delete()
