"""Tests for the global nomenclature aggregator.

The aggregator combines per-project ``build_structure_tree`` with the global
materials catalog. Tests cover the algorithmic invariants the frontend relies
on:

  - response shape (projects + global_materials sections),
  - scope filtering (global Materials NEVER appear under a project section,
    project Parts/Assemblies NEVER appear in the global section),
  - ``include_inactive`` filter behaviour for groups, materials, and projects,
  - structure_tree presence + correctness per project,
  - parent_id pointers on group nodes (for frontend tree assembly).
"""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model

from apps.bom.models import NomenclatureGroup
from apps.bom.services.components import create_component
from apps.bom.services.global_overview import build_global_overview
from apps.bom.tests.factories import (
    AssemblyFactory,
    NomenclatureGroupFactory,
    PartFactory,
    ProjectFactory,
)
from apps.catalog.tests.factories import MaterialFactory

User = get_user_model()


@pytest.fixture
def admin_user(db, django_user_model):
    return django_user_model.objects.create_user(
        tab_no="adm", email="adm@mes.local", password="x", is_staff=True
    )


@pytest.fixture
def admin_client(client, admin_user):
    client.force_login(admin_user)
    return client


@pytest.mark.django_db
def test_returns_project_sections_and_global_materials(admin_user):
    """Two projects + global materials all surface in the right sections."""
    p_a = ProjectFactory(code="AAA")
    p_b = ProjectFactory(code="BBB")
    mat = MaterialFactory(code="MAT-1")  # global, no group
    asm_a = AssemblyFactory(project=p_a, code="A-A1")
    PartFactory(project=p_b, code="B-P1", material=mat)

    payload = build_global_overview()

    assert {p["code"] for p in payload["projects"]} == {"AAA", "BBB"}
    # Code-sorted
    assert [p["code"] for p in payload["projects"]] == ["AAA", "BBB"]
    section_a = payload["projects"][0]
    assert section_a["id"] == p_a.id
    assert section_a["name"] == p_a.name
    # structure_tree present per project
    assert "structure_tree" in section_a
    assert section_a["structure_tree"]["project_id"] == p_a.id
    assert asm_a.id in section_a["structure_tree"]["top_level_assembly_ids"]

    gm = payload["global_materials"]
    assert mat.id in {m["id"] for m in gm["materials"]}


@pytest.mark.django_db
def test_includes_components_in_structure_tree():
    """BOM composition reaches the global payload via structure_tree."""
    project = ProjectFactory()
    mat = MaterialFactory()
    asm = AssemblyFactory(project=project)
    part = PartFactory(project=project, material=mat)
    user = User.objects.create_user(tab_no="u", email="u@mes.local", password="x")
    create_component(
        parent_assembly=asm,
        component_kind="DET",
        component_id=part.pk,
        quantity=3,
        user=user,
    )

    payload = build_global_overview()

    section = next(p for p in payload["projects"] if p["id"] == project.id)
    assemblies_by_id = {a["id"]: a for a in section["structure_tree"]["assemblies"]}
    components = assemblies_by_id[asm.id]["components"]
    assert len(components) == 1
    assert components[0]["component_kind"] == "DET"
    assert components[0]["component_id"] == part.id
    assert components[0]["quantity"] == 3


@pytest.mark.django_db
def test_global_materials_section_grouped_correctly():
    """Materials under a global folder appear with that folder's id; project
    folders are NOT mixed into global_materials.groups.
    """
    proj = ProjectFactory()
    global_grp = NomenclatureGroupFactory(project=None, code="GMAT-LIST")
    proj_grp = NomenclatureGroupFactory(project=proj, code="PROJ-FOLDER")
    in_folder = MaterialFactory(code="M-IN", group=global_grp)
    ungrouped = MaterialFactory(code="M-OUT", group=None)

    payload = build_global_overview()
    gm = payload["global_materials"]

    group_ids = {g["id"] for g in gm["groups"]}
    assert global_grp.id in group_ids
    assert proj_grp.id not in group_ids  # scope guarantee

    materials_by_id = {m["id"]: m for m in gm["materials"]}
    assert materials_by_id[in_folder.id]["group_id"] == global_grp.id
    assert materials_by_id[ungrouped.id]["group_id"] is None


@pytest.mark.django_db
def test_project_groups_scoped_to_their_project():
    """A project section's `groups` only includes that project's folders —
    no cross-project bleed and no global folders.
    """
    p_a = ProjectFactory(code="AAA")
    p_b = ProjectFactory(code="BBB")
    grp_a = NomenclatureGroupFactory(project=p_a)
    grp_b = NomenclatureGroupFactory(project=p_b)
    NomenclatureGroupFactory(project=None)  # global folder

    payload = build_global_overview()

    section_a = next(p for p in payload["projects"] if p["id"] == p_a.id)
    section_b = next(p for p in payload["projects"] if p["id"] == p_b.id)

    assert {g["id"] for g in section_a["groups"]} == {grp_a.id}
    assert {g["id"] for g in section_b["groups"]} == {grp_b.id}


@pytest.mark.django_db
def test_group_parent_id_preserved_for_tree_assembly():
    """Frontend builds the folder tree from parent_id pointers — verify the
    pointer round-trips correctly (including a NULL root).
    """
    project = ProjectFactory()
    root = NomenclatureGroupFactory(project=project, code="ROOT")
    child = NomenclatureGroupFactory(project=project, parent=root, code="CHILD")

    payload = build_global_overview()
    section = next(p for p in payload["projects"] if p["id"] == project.id)
    by_id = {g["id"]: g for g in section["groups"]}

    assert by_id[root.id]["parent_id"] is None
    assert by_id[child.id]["parent_id"] == root.id


@pytest.mark.django_db
def test_excludes_inactive_by_default():
    """is_active=False groups, materials, and projects hide by default."""
    active_proj = ProjectFactory(code="LIVE")
    ProjectFactory(code="DEAD", is_active=False)
    NomenclatureGroupFactory(project=active_proj, code="LIVE-GRP")
    inactive_grp = NomenclatureGroupFactory(project=active_proj, code="DEAD-GRP", is_active=False)
    inactive_mat = MaterialFactory(code="DEAD-MAT", is_active=False)

    payload = build_global_overview()

    project_codes = {p["code"] for p in payload["projects"]}
    assert "LIVE" in project_codes
    assert "DEAD" not in project_codes
    section = next(p for p in payload["projects"] if p["code"] == "LIVE")
    group_codes = {g["code"] for g in section["groups"]}
    assert "LIVE-GRP" in group_codes
    assert "DEAD-GRP" not in group_codes
    assert inactive_grp.id not in {g["id"] for g in section["groups"]}
    assert inactive_mat.id not in {m["id"] for m in payload["global_materials"]["materials"]}


@pytest.mark.django_db
def test_include_inactive_returns_archived_rows():
    inactive_proj = ProjectFactory(code="DEAD", is_active=False)
    inactive_grp = NomenclatureGroupFactory(project=inactive_proj, is_active=False)
    inactive_mat = MaterialFactory(is_active=False)

    payload = build_global_overview(include_inactive=True)

    assert inactive_proj.id in {p["id"] for p in payload["projects"]}
    section = next(p for p in payload["projects"] if p["id"] == inactive_proj.id)
    # Project + group must carry `is_active` so the frontend can fade them.
    assert section["is_active"] is False
    grp_entry = next(g for g in section["groups"] if g["id"] == inactive_grp.id)
    assert grp_entry["is_active"] is False
    assert inactive_mat.id in {m["id"] for m in payload["global_materials"]["materials"]}


@pytest.mark.django_db
def test_endpoint_responds_with_canonical_shape(admin_client):
    """Smoke for the GET /api/global-nomenclature-tree/ endpoint — response
    matches the schema fields the frontend reads.
    """
    project = ProjectFactory(code="EP")
    mat = MaterialFactory()
    AssemblyFactory(project=project)
    PartFactory(project=project, material=mat)
    NomenclatureGroup.objects.create(project=None, code="GLB", name="Глобальна")

    r = admin_client.get("/api/global-nomenclature-tree/")
    assert r.status_code == 200, r.content
    body = r.json()
    assert "projects" in body
    assert "global_materials" in body
    assert isinstance(body["projects"], list)
    assert {"id", "code", "name", "groups", "structure_tree"} <= set(body["projects"][0].keys())
    assert {"groups", "materials"} <= set(body["global_materials"].keys())


@pytest.mark.django_db
def test_empty_database_returns_empty_sections():
    """No projects + no materials → still a well-formed payload."""
    payload = build_global_overview()
    assert payload["projects"] == []
    assert payload["global_materials"]["groups"] == []
    assert payload["global_materials"]["materials"] == []
