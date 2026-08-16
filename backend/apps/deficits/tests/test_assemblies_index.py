"""Tests for the flat `assemblies_index` and one-level buildability.

«Можна зібрати» (buildable) is computed ONE BOM level — from an assembly's
direct components on stock (parts OR ready sub-assemblies) — matching the real
GoodsReceipt cascade, not a full explosion to leaf parts.
"""

import pytest

from apps.deficits.services.calculate import calculate_deficit


def _by_code(rows: list[dict]) -> dict[str, dict]:
    return {r["code"]: r for r in rows}


def _component(row: dict, code: str) -> dict | None:
    return next((c for c in row["components"] if c["code"] == code), None)


@pytest.mark.django_db
def test_assemblies_index_present_and_shaped(basic_project):
    """assemblies_index mirrors parts_index: one row per assembly with the fields."""
    result = calculate_deficit(basic_project)
    idx = result["assemblies_index"]
    assert len(idx) == 1
    a = idx[0]
    assert a["code"] == "A-1"
    assert a["child_count"] == 1  # one direct component (P-1 ×3)
    assert a["required"] == 1
    assert a["on_stock"] == 0
    assert a["made"] == 0
    assert a["still_needed"] == 1
    assert a["buildable"] == 0  # no parts on stock
    # Components carry each direct child's on-stock standing; the part is short.
    assert len(a["components"]) == 1
    c = a["components"][0]
    assert c["kind"] == "part"
    assert c["code"] == "P-1"
    assert c["needed_per_unit"] == 3
    assert c["available"] == 0  # short: available < needed_per_unit


@pytest.mark.django_db
def test_buildable_from_parts_on_stock(basic_project, admin_user, stock_part):
    """A-1 needs 3×P-1; 7 parts on stock → buildable = floor(7/3) = 2."""
    p = basic_project.parts.get(code="P-1")
    stock_part(basic_project, p, 7, admin_user)
    a = _by_code(calculate_deficit(basic_project)["assemblies_index"])["A-1"]
    assert a["buildable"] == 2
    assert a["on_stock"] == 0
    assert _component(a, "P-1")["available"] == 7


@pytest.mark.django_db
def test_on_stock_and_still_needed(basic_project, admin_user, stock_assembly):
    """1 × A-1 on stock, demand 1 → on_stock=1, still_needed=0."""
    a_model = basic_project.assemblies.get(code="A-1")
    stock_assembly(basic_project, a_model, 1, admin_user)
    a = _by_code(calculate_deficit(basic_project)["assemblies_index"])["A-1"]
    assert a["on_stock"] == 1
    assert a["required"] == 1
    assert a["still_needed"] == 0


@pytest.mark.django_db
def test_buildable_uses_sub_assembly_stock_one_level(deep_project, admin_user, stock_assembly):
    """ONE-LEVEL buildability: A-TOP's direct child is B-MID (×2).

    With 4 × B-MID on stock and ZERO leaf parts, A-TOP must be buildable = 2
    (floor(4/2)) — the old full-explosion-to-parts logic would have returned 0
    (it required leaf parts and ignored sub-assembly stock). This is the fix.
    """
    b_mid = deep_project.assemblies.get(code="B-MID")
    stock_assembly(deep_project, b_mid, 4, admin_user)

    idx = _by_code(calculate_deficit(deep_project)["assemblies_index"])
    a_top = idx["A-TOP"]
    assert a_top["buildable"] == 2
    # The direct component is the sub-assembly, not a leaf part.
    sub = _component(a_top, "B-MID")
    assert sub is not None
    assert sub["kind"] == "assembly"
    assert sub["needed_per_unit"] == 2
    assert sub["available"] == 4

    # B-MID itself can't be built (no C-INNER on stock) → buildable 0, C-INNER short.
    assert idx["B-MID"]["buildable"] == 0
    assert _component(idx["B-MID"], "C-INNER")["available"] == 0


@pytest.mark.django_db
def test_summary_buildable_one_level_uses_sub_assembly(deep_project, admin_user, stock_assembly):
    """Project-wide buildable (top-level only) reflects one-level sub-assembly stock."""
    b_mid = deep_project.assemblies.get(code="B-MID")
    stock_assembly(deep_project, b_mid, 4, admin_user)
    summary = calculate_deficit(deep_project)["summary"]
    # Only A-TOP is top-level; floor(4/2) = 2.
    assert summary["total_assemblies_buildable_units"] == 2
