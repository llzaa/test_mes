from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model

from apps.bom.services.components import create_component
from apps.bom.tests.factories import AssemblyFactory, PartFactory, ProjectFactory
from apps.catalog.tests.factories import MaterialFactory

User = get_user_model()


@pytest.fixture
def non_admin_user(db, django_user_model):
    user = django_user_model.objects.create_user(tab_no="u", email="u@mail.com", password="x")
    return user


@pytest.fixture
def non_admin_client(client, non_admin_user):
    client.force_login(non_admin_user)
    return client


@pytest.mark.django_db
def test_structure_tree_response_shape(non_admin_client, non_admin_user):
    """Regression baseline: normalized response includes
    project_id, top_level_assembly_ids, orphan_part_ids, and the three
    flat catalogs (assemblies, parts, materials) with id-reference
    components — no embedded recursive child objects.

    Asserts the exact shape ``StructureTreeOut`` must serialize so that
    orval-generated TS types stay round-trip stable.
    """
    project = ProjectFactory()
    mat = MaterialFactory()
    asm = AssemblyFactory(project=project, code="ASM-A")
    part = PartFactory(project=project, code="PRT-1", material=mat)
    create_component(
        parent_assembly=asm,
        component_kind="DET",
        component_id=part.pk,
        quantity=2,
        user=non_admin_user,
    )
    PartFactory(project=project, code="PRT-ORPH", material=mat)

    r = non_admin_client.get(f"/api/projects/{project.pk}/structure-tree/")
    assert r.status_code == 200, r.content
    body = r.json()

    assert body["project_id"] == project.pk
    assert body["top_level_assembly_ids"] == [asm.pk]

    assemblies_by_id = {a["id"]: a for a in body["assemblies"]}
    assembly_node = assemblies_by_id[asm.pk]
    assert assembly_node["code"] == "ASM-A"
    assert len(assembly_node["components"]) == 1
    cmp = assembly_node["components"][0]
    assert cmp["quantity"] == 2
    assert cmp["component_kind"] == "DET"
    assert cmp["component_id"] == part.pk

    parts_by_id = {p["id"]: p for p in body["parts"]}
    assert cmp["component_id"] in parts_by_id
    assert parts_by_id[part.pk]["code"] == "PRT-1"
    assert parts_by_id[part.pk]["material_id"] == mat.pk

    materials_by_id = {m["id"]: m for m in body["materials"]}
    assert parts_by_id[part.pk]["material_id"] in materials_by_id
    assert materials_by_id[mat.pk]["code"] == mat.code

    # Orphan part is in orphan_part_ids and parts[]
    orph_codes = {parts_by_id[i]["code"] for i in body["orphan_part_ids"] if i in parts_by_id}
    assert "PRT-ORPH" in orph_codes


@pytest.mark.django_db
def test_structure_tree_excludes_inactive_by_default(non_admin_client):
    project = ProjectFactory()
    mat = MaterialFactory()
    PartFactory(project=project, code="ACTIVE", material=mat, is_active=True)
    PartFactory(project=project, code="INACTIVE", material=mat, is_active=False)

    r = non_admin_client.get(f"/api/projects/{project.pk}/structure-tree/")
    assert r.status_code == 200
    body = r.json()
    codes = {p["code"] for p in body["parts"]}
    assert "ACTIVE" in codes
    assert "INACTIVE" not in codes


@pytest.mark.django_db
def test_structure_tree_include_inactive_returns_all(non_admin_client):
    project = ProjectFactory()
    mat = MaterialFactory()
    PartFactory(project=project, code="ACTIVE", material=mat, is_active=True)
    PartFactory(project=project, code="INACTIVE", material=mat, is_active=False)

    r = non_admin_client.get(f"/api/projects/{project.pk}/structure-tree/?include_inactive=true")
    assert r.status_code == 200
    body = r.json()
    codes = {p["code"] for p in body["parts"]}
    assert "ACTIVE" in codes
    assert "INACTIVE" in codes
