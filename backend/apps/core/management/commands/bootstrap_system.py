"""Idempotent system bootstrap — safe to run on any environment (dev / prod).

Creates the catalogs the application requires to function at all, but NO
business data (no Project, User, WorkOrder, Material, etc.). Re-running on a
populated DB is safe — every operation uses ``get_or_create`` /
``update_or_create``.

Production runbook (after a fresh DB or a major rebuild):

    python manage.py migrate
    python manage.py bootstrap_system
    python manage.py createsuperuser
    # operator opens /admin/ and populates real Users, Projects,
    # Materials, etc.

Dev runbook is unchanged — ``seed_kozivka`` already calls this command
as part of its setup, so it's mostly useful for prod / staging where
project-specific seed data is undesirable.

Admin gating: API write endpoints check ``request.user.is_staff`` (see
``apps.core.permissions.require_admin``). A regular logged-in user is an
operator (can run work orders + basic inventory ops) by default.
"""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.workorders.models import Operation, WorkOrderType


class Command(BaseCommand):
    help = (
        "Idempotently bootstrap system catalogs (units, nomenclature kinds, "
        "operations). No business data created."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        self._log("— operations —")
        for code, name, types in [
            ("CUT", "Різання", [WorkOrderType.CUTTER.value]),
            ("WELD", "Зварювання", [WorkOrderType.WELDER.value]),
        ]:
            Operation.objects.get_or_create(
                code=code,
                defaults={"name": name, "work_order_types": types},
            )

        from apps.bom.models import UnitOfMeasure

        self._log("— units of measure —")
        for short, name in [
            ("шт", "Штука"),
            ("м", "Метр"),
            ("кг", "Кілограм"),
            ("м²", "Квадратний метр"),
            ("т", "Тонна"),
        ]:
            UnitOfMeasure.objects.get_or_create(
                short_name=short,
                defaults={"name": name},
            )

        self._log("— positions —")
        from apps.core.models import Position

        for code, name in [
            ("ADM", "Адміністратор системи"),
            ("ENG", "Інженер-конструктор"),
            ("FOR", "Майстер (Бригадир)"),
            ("OPR", "Оператор"),
            ("CUT", "Різальник"),
            ("WLD", "Зварювальник"),
            ("STK", "Кладовщик"),
        ]:
            Position.objects.get_or_create(
                code=code,
                defaults={"name": name},
            )

        self._log("\n✓ System bootstrap complete.")
        self._log(
            f"  Operations: {Operation.objects.count()}\n"
            f"  Units of measure: {UnitOfMeasure.objects.count()}\n"
            f"  Positions: {Position.objects.count()}"
        )

    def _log(self, msg: str) -> None:
        self.stdout.write(msg)
