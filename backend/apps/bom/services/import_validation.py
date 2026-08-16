"""Arithmetic cross-checks over a parsed project-import payload.

A KMD package states the same fact twice. The detail sheet prints how many
pieces of a position the whole project needs; every assembly spec prints how
many go into one instance of that mark, and the shipping list prints how many
instances are built. Multiply the second pair and you must land on the first.
The same holds for mass: the components of a mark must add up to the mark's
declared weight, give or take the weld allowance.

Whatever produced the payload — a template parser, a language model, or a
draughtsman typing by hand — a misread number breaks those identities. That is
what makes the checks worth running: they are independent of the extractor, so
they catch its mistakes as readily as the drawing's own.

Pure functions over the validated Pydantic payload; no database access.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from apps.bom.import_schema import ProjectImportSchema
    from apps.bom.models import Project

# Weld metal is added to a mark's declared mass but never appears as a component
# ("Вага зварних швів 1%" / "Наплавленний метал 1%"). Two percent covers that
# allowance plus the rounding the templates apply to per-piece weights.
WEIGHT_TOLERANCE = Decimal("0.02")

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"


@dataclass(frozen=True)
class _Component:
    part_no: int | None
    assembly_code: str | None
    qty: int


@dataclass(frozen=True)
class _PartView:
    no: int
    qty_total: int
    unit_weight_kg: Decimal | None


@dataclass(frozen=True)
class _AssemblyView:
    code: str
    quantity_planned: int
    unit_weight_kg: Decimal | None
    components: list[_Component]


@dataclass(frozen=True)
class CheckIssue:
    """One reconciliation failure, addressed to the operator reviewing an import."""

    kind: str
    severity: str
    ref: str
    message: str
    expected: str | None = None
    actual: str | None = None
    # How the computed side was arrived at, line by line. A bare "6 vs 24"
    # tells the operator there is a problem; this tells them where to look.
    details: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CrossCheckReport:
    issues: list[CheckIssue] = field(default_factory=list)
    parts_checked: int = 0
    assemblies_checked: int = 0
    total_pieces: int = 0
    total_weight_kg: Decimal = Decimal("0")

    @property
    def has_errors(self) -> bool:
        return any(i.severity == SEVERITY_ERROR for i in self.issues)

    @property
    def errors(self) -> list[CheckIssue]:
        return [i for i in self.issues if i.severity == SEVERITY_ERROR]

    @property
    def warnings(self) -> list[CheckIssue]:
        return [i for i in self.issues if i.severity == SEVERITY_WARNING]


def _assembly_occurrences(
    assemblies: list[_AssemblyView],
) -> tuple[dict[str, int], list[CheckIssue]]:
    """How many instances of each mark the project builds, in total.

    A mark used inside another mark derives its count from the parents; its own
    ``quantity_planned`` describes a standalone shipment and is ignored there.
    Real KMD packages are flat, so this normally collapses to the tirage, but
    the import schema permits nesting and the multiplier has to survive it.
    """
    by_code = {a.code: a for a in assemblies}
    parents: dict[str, list[tuple[str, int]]] = {a.code: [] for a in assemblies}
    for asm in assemblies:
        for comp in asm.components:
            if comp.assembly_code is not None and comp.assembly_code in parents:
                parents[comp.assembly_code].append((asm.code, comp.qty))

    totals: dict[str, int] = {}
    issues: list[CheckIssue] = []
    # Colour marking: absent = unvisited, False = on the current path, True = done.
    state: dict[str, bool] = {}

    def resolve(code: str) -> int:
        if code in totals:
            return totals[code]
        if state.get(code) is False:
            raise _CycleError(code)
        state[code] = False
        incoming = parents.get(code, [])
        if not incoming:
            value = by_code[code].quantity_planned
        else:
            value = sum(qty * resolve(parent) for parent, qty in incoming)
        state[code] = True
        totals[code] = value
        return value

    for asm in assemblies:
        if asm.code in totals:
            continue
        try:
            resolve(asm.code)
        except _CycleError as exc:
            issues.append(
                CheckIssue(
                    kind="assembly_cycle",
                    severity=SEVERITY_ERROR,
                    ref=f"Марка {exc.code}",
                    message=(
                        "Марка входить сама в себе через ланцюг вкладень — "
                        "кількості порахувати неможливо"
                    ),
                )
            )
            # Leave every unresolved mark at zero; downstream checks skip them.
            for a in assemblies:
                totals.setdefault(a.code, 0)
            break

    return totals, issues


class _CycleError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _check_quantities(
    parts: list[_PartView],
    assemblies: list[_AssemblyView],
    occurrences: dict[str, int],
) -> tuple[list[CheckIssue], dict[int, int]]:
    """Reconcile each detail sheet's project-wide count against the assembly specs."""
    computed: dict[int, int] = {p.no: 0 for p in parts}
    breakdown: dict[int, list[str]] = {p.no: [] for p in parts}
    for asm in assemblies:
        multiplier = occurrences.get(asm.code, 0)
        for comp in asm.components:
            if comp.part_no is not None and comp.part_no in computed:
                subtotal = comp.qty * multiplier
                computed[comp.part_no] += subtotal
                breakdown[comp.part_no].append(
                    f"{asm.code}: {comp.qty} шт на екземпляр × {multiplier} шт марки = {subtotal}"
                )

    issues: list[CheckIssue] = []
    for part in parts:
        derived = computed[part.no]
        if derived == 0:
            issues.append(
                CheckIssue(
                    kind="part_unused",
                    severity=SEVERITY_WARNING,
                    ref=f"Деталь {part.no}",
                    message="Деталь не входить у жодну марку",
                )
            )
            continue
        if part.qty_total == 0:
            issues.append(
                CheckIssue(
                    kind="qty_total_missing",
                    severity=SEVERITY_WARNING,
                    ref=f"Деталь {part.no}",
                    message=("На аркуші деталі немає загальної кількості — звірити нема з чим"),
                    actual=str(derived),
                    details=breakdown[part.no],
                )
            )
            continue
        if derived != part.qty_total:
            issues.append(
                CheckIssue(
                    kind="qty_mismatch",
                    severity=SEVERITY_ERROR,
                    ref=f"Деталь {part.no}",
                    message=("Кількість на аркуші деталі не сходиться зі складом марок"),
                    expected=str(part.qty_total),
                    actual=str(derived),
                    details=breakdown[part.no],
                )
            )
    return issues, computed


def _check_weights(
    parts: list[_PartView],
    assemblies: list[_AssemblyView],
) -> list[CheckIssue]:
    """Reconcile each mark's declared mass against the sum of its components."""
    weights = {p.no: p.unit_weight_kg for p in parts}
    issues: list[CheckIssue] = []

    for asm in assemblies:
        if asm.unit_weight_kg is None:
            issues.append(
                CheckIssue(
                    kind="weight_undeclared",
                    severity=SEVERITY_WARNING,
                    ref=f"Марка {asm.code}",
                    message="Маса марки не вказана — звірити нема з чим",
                )
            )
            continue

        part_components = [c for c in asm.components if c.part_no is not None]
        if not part_components:
            continue

        total = Decimal("0")
        indeterminate = False
        lines: list[str] = []
        for comp in part_components:
            weight = weights.get(comp.part_no) if comp.part_no is not None else None
            if weight is None or weight == 0:
                indeterminate = True
                break
            total += weight * comp.qty
            lines.append(
                f"Деталь {comp.part_no}: {comp.qty} × {weight} кг = {weight * comp.qty} кг"
            )

        if indeterminate:
            issues.append(
                CheckIssue(
                    kind="weight_indeterminate",
                    severity=SEVERITY_WARNING,
                    ref=f"Марка {asm.code}",
                    message=(
                        "Маса щонайменше однієї деталі невідома або нульова — "
                        "суму порахувати неможливо"
                    ),
                )
            )
            continue

        declared = asm.unit_weight_kg
        if declared == 0:
            issues.append(
                CheckIssue(
                    kind="weight_undeclared",
                    severity=SEVERITY_WARNING,
                    ref=f"Марка {asm.code}",
                    message="Маса марки вказана як нуль — звірити нема з чим",
                )
            )
            continue

        deviation = abs(declared - total) / declared
        if deviation > WEIGHT_TOLERANCE:
            issues.append(
                CheckIssue(
                    kind="weight_mismatch",
                    severity=SEVERITY_ERROR,
                    ref=f"Марка {asm.code}",
                    message=(
                        f"Заявлена маса марки розходиться із сумою деталей на "
                        f"{deviation * 100:.1f}%"
                    ),
                    expected=f"{declared}",
                    actual=f"{total}",
                    details=[*lines, f"Разом за складом: {total} кг"],
                )
            )
    return issues


def _run_checks(parts: list[_PartView], assemblies: list[_AssemblyView]) -> CrossCheckReport:
    occurrences, cycle_issues = _assembly_occurrences(assemblies)
    qty_issues, computed = _check_quantities(parts, assemblies, occurrences)
    weight_issues = _check_weights(parts, assemblies)

    total_pieces = sum(
        part.qty_total if part.qty_total > 0 else computed.get(part.no, 0) for part in parts
    )
    total_weight = sum(
        (
            asm.unit_weight_kg * occurrences.get(asm.code, 0)
            for asm in assemblies
            if asm.unit_weight_kg is not None
        ),
        Decimal("0"),
    )

    return CrossCheckReport(
        issues=[*cycle_issues, *qty_issues, *weight_issues],
        parts_checked=len(parts),
        assemblies_checked=len(assemblies),
        total_pieces=total_pieces,
        total_weight_kg=total_weight,
    )


def cross_check(schema: ProjectImportSchema) -> CrossCheckReport:
    """Reconcile a payload against itself, before anything is written.

    Errors mean the payload contradicts itself and must not reach the database.
    Warnings mean a check could not run — the data may still be fine, but
    nothing vouches for it.

    A package uploaded in chunks will report mismatches here simply because the
    rest of it has not arrived yet; ``cross_check_project`` is the verdict that
    counts once every chunk is in.
    """
    parts = [
        _PartView(no=p.no, qty_total=p.qty_total, unit_weight_kg=p.unit_weight_kg)
        for p in schema.parts
    ]
    assemblies = [
        _AssemblyView(
            code=a.code,
            quantity_planned=a.quantity_planned,
            unit_weight_kg=a.unit_weight_kg,
            components=[
                _Component(part_no=c.part_no, assembly_code=c.assembly_code, qty=c.qty)
                for c in a.components
            ],
        )
        for a in schema.assemblies
    ]
    return _run_checks(parts, assemblies)


def cross_check_project(project: Project) -> CrossCheckReport:
    """Reconcile everything the project holds, whatever order it arrived in.

    This is the check that matters for a package too large to upload at once:
    each chunk is incomplete on its own, and only the assembled project can be
    held to the drawing's own arithmetic.
    """
    from apps.bom.models import AssemblyComponent

    parts = [
        _PartView(no=p.no, qty_total=p.qty_total, unit_weight_kg=p.unit_weight_kg)
        for p in project.parts.filter(no__isnull=False)
        if p.no is not None
    ]

    components: dict[int, list[_Component]] = {}
    for edge in AssemblyComponent.objects.filter(parent_assembly__project=project).select_related(
        "component_part", "component_assembly"
    ):
        part = edge.component_part
        sub_assembly = edge.component_assembly
        components.setdefault(edge.parent_assembly_id, []).append(
            _Component(
                part_no=part.no if part is not None else None,
                assembly_code=sub_assembly.code if sub_assembly is not None else None,
                qty=edge.quantity,
            )
        )

    assemblies = [
        _AssemblyView(
            code=a.code,
            quantity_planned=a.quantity_planned,
            unit_weight_kg=a.unit_weight_kg,
            components=components.get(a.pk, []),
        )
        for a in project.assemblies.all()
    ]
    return _run_checks(parts, assemblies)
