"""Мінімальний demo-набір даних для тестування сторінки Звіти.

Що створює:
  - 1 користувач (admin / admin)
  - 1 склад WH-1
  - 2 матеріали (профіль, лист)
  - 1 проєкт TEST з 2 вузлами і 3 деталями (BOM)
  - 2 прибуткові накладні (одна до поточного місяця, одна в поточному місяці)
  - 1 накладна на видачу (в поточному місяці)
  - StockItem-и деталей і вузла для сторінки Дефіцити (частково зроблено)

Звіт ОСВ матиме:
  - відкритий залишок (з попереднього місяця)
  - приходи у поточному місяці
  - витрати у поточному місяці
  - ненульовий закриваючий залишок

Дефіцити (TEST):
  Вузол Р1 × 3:  Стояк  (req=12, made=4, deficit=8)
                  Перемичка (req=6, made=3, deficit=3)
  Вузол К1 × 5:  Полиця (req=10, made=2, deficit=8)
                  Стояк (req=5, той самий пул → made=4, deficit=1)
  Стояк загалом: req=17, made=4, deficit=13

Run:
    docker compose exec backend uv run python manage.py seed_reports_demo [--wipe]
"""

from __future__ import annotations

import datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

User = get_user_model()


class Command(BaseCommand):
    help = "Seed minimal demo data for Reports testing"

    def add_arguments(self, parser):
        parser.add_argument(
            "--wipe",
            action="store_true",
            help="Delete existing TEST project and all its stock before re-seeding",
        )

    def handle(self, *args, **options):
        from django.conf import settings
        from django.core.management.base import CommandError

        if not settings.DEBUG:
            raise CommandError(
                "seed_reports_demo відмовляє поза DEBUG-режимом. "
                "Встановіть DEBUG=True або запустіть на dev-середовищі."
            )
        with transaction.atomic():
            self._run(**options)

    def _run(self, *, wipe: bool, **_kwargs):
        from apps.bom.models import (
            Assembly,
            AssemblyComponent,
            NomenclatureGroup,
            Part,
            Project,
            UnitOfMeasure,
        )
        from apps.catalog.models import Material
        from apps.inventory.models import (
            MaterialStockLot,
            StockItem,
            StockReceipt,
            StockReceiptLine,
        )
        from apps.inventory.services import post_receipt
        from apps.warehouse.models import Warehouse
        from apps.workorders.services import material_issue as mi_service
        from apps.workorders.services.material_issue import MaterialIssueLineInput

        today = datetime.date.today()
        first_of_month = today.replace(day=1)
        two_months_ago = (first_of_month - datetime.timedelta(days=1)).replace(day=1)
        two_weeks_ago = today - datetime.timedelta(days=14)
        one_week_ago = today - datetime.timedelta(days=7)

        # ── 1. Admin user ────────────────────────────────────────────────────
        admin, created = User.objects.get_or_create(
            tab_no="0001",
            defaults={
                "first_name": "Адмін",
                "last_name": "Системний",
                "email": "admin@example.com",
                "is_superuser": True,
                "is_staff": True,
                "is_active": True,
            },
        )
        if created:
            admin.set_password("admin")
            admin.save(update_fields=["password"])
            self.stdout.write(
                self.style.SUCCESS(
                    "  Created admin user (tab_no=0001, email=admin@example.com, pw=admin)"
                )
            )
        else:
            self.stdout.write("  Admin user already exists")

        # ── 2. Warehouse ─────────────────────────────────────────────────────
        wh, _ = Warehouse.objects.get_or_create(
            code="WH-1",
            defaults={"name": "Матеріальний склад", "responsible": admin},
        )
        self.stdout.write(f"  Warehouse: {wh}")

        # ── 3. UoM ───────────────────────────────────────────────────────────
        uom_mp, _ = UnitOfMeasure.objects.get_or_create(
            short_name="м.п.",
            defaults={"name": "метр погонний"},
        )
        uom_m2, _ = UnitOfMeasure.objects.get_or_create(
            short_name="м²",
            defaults={"name": "квадратний метр"},
        )

        # ── 4. Global nomenclature groups ────────────────────────────────────
        grp_prof, _ = NomenclatureGroup.objects.get_or_create(
            project_id=None,
            parent=None,
            code="ПРОФІЛЬ",
            defaults={"name": "Профільний прокат"},
        )
        grp_sheet, _ = NomenclatureGroup.objects.get_or_create(
            project_id=None,
            parent=None,
            code="ЛИСТ",
            defaults={"name": "Листовий прокат"},
        )

        # ── 5. Materials ──────────────────────────────────────────────────────
        mat_prof, _ = Material.objects.get_or_create(
            code="PROF-60x60x4-C235",
            defaults={
                "name": "Профіль 60×60×4 C235",
                "profile": "60x60x4",
                "steel_grade": "C235",
                "default_unit": uom_mp,
                "group": grp_prof,
            },
        )
        mat_sheet, _ = Material.objects.get_or_create(
            code="SHEET-t6-C235",
            defaults={
                "name": "Лист t6 C235",
                "profile": "t6",
                "steel_grade": "C235",
                "default_unit": uom_m2,
                "group": grp_sheet,
            },
        )
        self.stdout.write(f"  Materials: {mat_prof.code}, {mat_sheet.code}")

        # ── 6. Wipe TEST project if requested ────────────────────────────────
        if wipe:
            Project.objects.filter(code="TEST").delete()
            self.stdout.write(self.style.WARNING("  Wiped TEST project"))

        # ── 7. Project ────────────────────────────────────────────────────────
        project, created = Project.objects.get_or_create(
            code="TEST",
            defaults={"name": "Тестова конструкція", "customer_name": "Тест"},
        )
        if not created and not wipe:
            self.stdout.write(
                self.style.WARNING(
                    "  Project TEST already exists — BOM + stock skipped. Use --wipe to reset."
                )
            )
            return
        self.stdout.write(f"  Project: {project}")

        # ── 8. Parts ──────────────────────────────────────────────────────────
        p1 = Part.objects.create(
            project=project,
            material=mat_prof,
            name="Стояк",
            length_mm=600,
            unit_weight_kg=Decimal("1.413"),
        )
        p2 = Part.objects.create(
            project=project,
            material=mat_prof,
            name="Перемичка",
            length_mm=400,
            unit_weight_kg=Decimal("0.942"),
        )
        p3 = Part.objects.create(
            project=project,
            material=mat_sheet,
            name="Полиця",
            unit_weight_kg=Decimal("0.600"),
        )
        self.stdout.write(f"  Parts: {p1.code}, {p2.code}, {p3.code}")

        # ── 9. Assemblies + BOM ───────────────────────────────────────────────
        # Рама Р1 × 3: Стояк ×4, Перемичка ×2  → Стояк req=12, Перемичка req=6
        a1 = Assembly.objects.create(
            project=project,
            code="Р1",
            name="Рама Р1",
            quantity_planned=3,
            unit_weight_kg=Decimal("12.000"),
        )
        AssemblyComponent.objects.create(
            project=project, parent_assembly=a1, component_part=p1, quantity=4
        )
        AssemblyComponent.objects.create(
            project=project, parent_assembly=a1, component_part=p2, quantity=2
        )

        # Кронштейн К1 × 5: Полиця ×2, Стояк ×1 → Полиця req=10, Стояк req=5 (same p1!)
        a2 = Assembly.objects.create(
            project=project,
            code="К1",
            name="Кронштейн К1",
            quantity_planned=5,
            unit_weight_kg=Decimal("4.500"),
        )
        AssemblyComponent.objects.create(
            project=project, parent_assembly=a2, component_part=p3, quantity=2
        )
        AssemblyComponent.objects.create(
            project=project, parent_assembly=a2, component_part=p1, quantity=1
        )

        self.stdout.write(
            f"  Assemblies: {a1.code}×{a1.quantity_planned}, {a2.code}×{a2.quantity_planned}"
        )

        # ── 10. Stock Receipt #1 — two months ago (pre-period opening balance) ──
        sr1 = StockReceipt.objects.create(
            project=project,
            destination_warehouse=wh,
            title="Прихід профілю (до поточного місяця)",
            document_date=two_months_ago,
            status=StockReceipt.Status.DRAFT,
            created_by=admin,
        )
        StockReceiptLine.objects.create(
            receipt=sr1,
            material=mat_prof,
            quantity=50,
            length_mm=6000,
            weight_kg=Decimal("28.260"),
        )
        post_receipt(sr1, admin)
        self.stdout.write(
            f"  SR-1 posted: Профіль ×50 шт, project=TEST (до місяця), {two_months_ago}"
        )

        # ── 11. Stock Receipt #2 — current month, project=TEST (профіль) ─────
        sr2 = StockReceipt.objects.create(
            project=project,
            destination_warehouse=wh,
            title="Прихід профілю TEST",
            document_date=two_weeks_ago,
            status=StockReceipt.Status.DRAFT,
            created_by=admin,
        )
        StockReceiptLine.objects.create(
            receipt=sr2,
            material=mat_prof,
            quantity=30,
            length_mm=6000,
            weight_kg=Decimal("28.260"),
        )
        post_receipt(sr2, admin)
        self.stdout.write(f"  SR-2 posted: Профіль ×30 шт, project=TEST, {two_weeks_ago}")

        # ── 12. Stock Receipt #3 — current month, project=TEST (лист) ────────
        sr3 = StockReceipt.objects.create(
            project=project,
            destination_warehouse=wh,
            title="Прихід листа TEST",
            document_date=two_weeks_ago,
            status=StockReceipt.Status.DRAFT,
            created_by=admin,
        )
        StockReceiptLine.objects.create(
            receipt=sr3,
            material=mat_sheet,
            quantity=15,
            weight_kg=Decimal("14.100"),
        )
        post_receipt(sr3, admin)
        self.stdout.write(f"  SR-3 posted: Лист ×15 шт, project=TEST, {two_weeks_ago}")

        # ── 13. Material Issue Note — issue 8 pcs from SR-2 lot ──────────────
        sr2_lot = MaterialStockLot.objects.filter(
            receipt_line__receipt=sr2,
            material=mat_prof,
        ).first()
        if sr2_lot:
            # create_and_post doesn't accept `project`; use create_draft + post
            min_draft = mi_service.create_draft(
                wo=None,
                project=project,
                issue_date=one_week_ago,
                recipient=admin,
                storekeeper=admin,
                source_warehouse=wh,
                lines=[
                    MaterialIssueLineInput(
                        material_stock_lot_id=sr2_lot.pk,
                        qty_issued=8,
                    )
                ],
                notes="Пробне зварювання",
            )
            mi_service.post(note=min_draft, user=admin)
            self.stdout.write(f"  MIN posted: Профіль ×8 шт видано, {one_week_ago}")
        else:
            self.stdout.write(self.style.ERROR("  SR-2 lot not found — MIN skipped"))

        # ── 14. StockItems for Deficits page ──────────────────────────────────
        # Стояк: req=17 (12+5), made=4 AVAILABLE → deficit=13
        for _ in range(4):
            StockItem.objects.create(
                project=project,
                item_kind=StockItem.ItemKind.PART,
                part=p1,
                warehouse=wh,
                status=StockItem.Status.AVAILABLE,
                origin=StockItem.Origin.ADJUSTMENT,
            )
        # Перемичка: req=6, made=3 CONSUMED → deficit=3
        for _ in range(3):
            StockItem.objects.create(
                project=project,
                item_kind=StockItem.ItemKind.PART,
                part=p2,
                warehouse=wh,
                status=StockItem.Status.CONSUMED,
                origin=StockItem.Origin.ADJUSTMENT,
            )
        # Полиця: req=10, made=2 AVAILABLE → deficit=8
        for _ in range(2):
            StockItem.objects.create(
                project=project,
                item_kind=StockItem.ItemKind.PART,
                part=p3,
                warehouse=wh,
                status=StockItem.Status.AVAILABLE,
                origin=StockItem.Origin.ADJUSTMENT,
            )
        # Рама Р1: req=3, made=1 AVAILABLE → deficit=2
        StockItem.objects.create(
            project=project,
            item_kind=StockItem.ItemKind.ASSEMBLY,
            assembly=a1,
            warehouse=wh,
            status=StockItem.Status.AVAILABLE,
            origin=StockItem.Origin.ADJUSTMENT,
        )
        self.stdout.write(
            "  StockItems: Стояк×4 AVAIL, Перемичка×3 CONSUMED, Полиця×2 AVAIL, Рама×1 AVAIL"
        )

        # ── Done ──────────────────────────────────────────────────────────────
        self.stdout.write(self.style.SUCCESS("\n✓ Demo data ready. Очікувані результати:"))
        self.stdout.write("")
        self.stdout.write("  ОСВ (поточний місяць, склад WH-1):")
        self.stdout.write("    Профіль 60×60×4 C235  прихід=30, витрата=8, залишок=72 шт")
        self.stdout.write("    Лист t6 C235          прихід=15, витрата=0, залишок=15 шт")
        self.stdout.write(
            "    (Профіль ×50 — прийшов 2 місяці тому; відображається як відкритий залишок)"
        )
        self.stdout.write("")
        self.stdout.write("  Дефіцити (проєкт TEST):")
        self.stdout.write("    Рама Р1:      req=3, made=1, deficit=2")
        self.stdout.write("    Кронштейн К1: req=5, made=0, deficit=5")
        self.stdout.write("    Стояк:        req=17, made=4, deficit=13")
        self.stdout.write("    Перемичка:    req=6,  made=3, deficit=3")
        self.stdout.write("    Полиця:       req=10, made=2, deficit=8")
