import pytest


@pytest.fixture
def admin_client(client, admin_user):
    client.force_login(admin_user)
    return client


@pytest.fixture
def non_admin_client(client, non_admin_user):
    client.force_login(non_admin_user)
    return client


@pytest.mark.django_db
def test_get_deficits_admin_ok(admin_client, basic_project):
    r = admin_client.get(f"/api/projects/{basic_project.id}/deficits")
    assert r.status_code == 200
    data = r.json()
    assert data["project"]["id"] == basic_project.id
    assert "summary" in data
    assert "tree" in data
    assert "parts_index" in data


@pytest.mark.django_db
def test_get_deficits_non_admin_ok(non_admin_client, basic_project):
    r = non_admin_client.get(f"/api/projects/{basic_project.id}/deficits")
    assert r.status_code == 200


@pytest.mark.django_db
def test_get_deficits_unauthenticated_401(client, basic_project):
    r = client.get(f"/api/projects/{basic_project.id}/deficits")
    assert r.status_code in (401, 403)


@pytest.mark.django_db
def test_get_deficits_nonexistent_project_404(admin_client):
    r = admin_client.get("/api/projects/999999/deficits")
    assert r.status_code == 404


@pytest.mark.django_db
def test_get_deficits_invariants_d1_d3_d10(admin_client, shared_part_project):
    """Spec invariants — summary consistency + parts_index matches tree leaves."""
    r = admin_client.get(f"/api/projects/{shared_part_project.id}/deficits")
    data = r.json()
    # D1: summary total_part_deficit_units == sum(row.deficit)
    assert data["summary"]["total_part_deficit_units"] == sum(
        row["deficit"] for row in data["parts_index"]
    )
    # D2: distinct_parts_required == len(parts_index)
    assert data["summary"]["distinct_parts_required"] == len(data["parts_index"])
    # D3: parts_with_deficit == sum(1 for row if deficit > 0)
    assert data["summary"]["parts_with_deficit"] == sum(
        1 for row in data["parts_index"] if row["deficit"] > 0
    )
    # D7: total_assemblies_required_units >= assemblies_with_deficit
    # (загальна потреба в одиницях >= кількість типів вузлів з дефіцитом)
    assert (
        data["summary"]["total_assemblies_required_units"]
        >= data["summary"]["assemblies_with_deficit"]
    )
    # D5: total_part_required_units == sum(row.required)
    assert data["summary"]["total_part_required_units"] == sum(
        row["required"] for row in data["parts_index"]
    )
    # D6: top_level_assemblies_deficit <= total_assemblies_required_units
    assert (
        data["summary"]["top_level_assemblies_deficit"]
        <= data["summary"]["total_assemblies_required_units"]
    )
    # D10: each parts_index row's required matches any tree leaf's project_total_required
    for row in data["parts_index"]:
        for top in data["tree"]:
            for leaf in top["children"]:
                if leaf.get("kind") == "part" and leaf["id"] == row["id"]:
                    assert leaf["project_total_required"] == row["required"]
