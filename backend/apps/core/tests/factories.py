from __future__ import annotations

import factory
from factory.django import DjangoModelFactory

from apps.core.models import Position, User


class PositionFactory(DjangoModelFactory):
    class Meta:
        model = Position

    code = factory.Sequence(lambda n: f"POS-{n:03d}")
    name = factory.LazyAttribute(lambda obj: f"Посада {obj.code}")


class UserFactory(DjangoModelFactory):
    """Default factory creates a user without email/password (cannot log in).

    Pass `email=...` to create a user with credentials. Set
    ``is_staff=True`` for admins (catalog/BOM/inventory write access).
    """

    class Meta:
        model = User
        skip_postgeneration_save = True

    tab_no = factory.Sequence(lambda n: f"{n:04d}")
    last_name = factory.LazyAttribute(lambda obj: f"Прізвище{obj.tab_no}")
    first_name = factory.LazyAttribute(lambda obj: f"Ім'я{obj.tab_no}")
    is_active = True

    @factory.post_generation
    def password(self, create, extracted, **kwargs):
        if not create:
            return
        if extracted:
            self.set_password(extracted)
        else:
            self.set_unusable_password()
        self.save()
