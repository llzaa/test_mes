import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Assembly, AssemblyComponent, Part, Project
from apps.catalog.models import Material


@pytest.fixture
def project(db):
    return Project.objects.create(code="PRJ-001", name="T")


@pytest.fixture
def material(project):
    return Material.objects.create(code="M1", name="M1")


@pytest.fixture
def part(project, material):
    return Part.objects.create(project=project, material=material, code="P1", name="Деталь")


@pytest.fixture
def parent(project):
    return Assembly.objects.create(project=project, code="A-parent", name="Батьківський")


@pytest.fixture
def child(project):
    return Assembly.objects.create(project=project, code="A-child", name="Дочірній")


@pytest.mark.django_db
def test_component_with_part(project, parent, part):
    c = AssemblyComponent.objects.create(
        project=project,
        parent_assembly=parent,
        component_part=part,
        quantity=2,
    )
    assert c.component_part == part
    assert c.component_assembly is None
    assert c.quantity == 2


@pytest.mark.django_db
def test_component_with_assembly(project, parent, child):
    c = AssemblyComponent.objects.create(
        project=project,
        parent_assembly=parent,
        component_assembly=child,
        quantity=3,
    )
    assert c.component_assembly == child
    assert c.component_part is None


@pytest.mark.django_db
def test_component_exactly_one_target_neither(project, parent):
    c = AssemblyComponent(project=project, parent_assembly=parent, quantity=1)
    with pytest.raises(ValidationError):
        c.full_clean()


@pytest.mark.django_db
def test_component_exactly_one_target_both(project, parent, part, child):
    c = AssemblyComponent(
        project=project,
        parent_assembly=parent,
        component_part=part,
        component_assembly=child,
        quantity=1,
    )
    with pytest.raises(ValidationError):
        c.full_clean()


@pytest.mark.django_db
def test_component_parent_project_must_match(project, parent, part):
    other = Project.objects.create(code="PRJ-002", name="X")
    c = AssemblyComponent(project=other, parent_assembly=parent, component_part=part, quantity=1)
    with pytest.raises(ValidationError) as exc:
        c.full_clean()
    assert "project" in exc.value.message_dict


@pytest.mark.django_db
def test_component_part_project_must_match(project, parent):
    other = Project.objects.create(code="PRJ-002", name="X")
    other_mat = Material.objects.create(code="M", name="M")
    foreign_part = Part.objects.create(project=other, material=other_mat, code="P", name="Чужа")
    c = AssemblyComponent(
        project=project,
        parent_assembly=parent,
        component_part=foreign_part,
        quantity=1,
    )
    with pytest.raises(ValidationError):
        c.full_clean()


@pytest.mark.django_db
def test_component_self_reference_rejected(project, parent):
    c = AssemblyComponent(
        project=project,
        parent_assembly=parent,
        component_assembly=parent,
        quantity=1,
    )
    with pytest.raises(ValidationError):
        c.full_clean()


@pytest.mark.django_db
def test_component_cycle_rejected(project, parent, child):
    # parent → child valid
    AssemblyComponent.objects.create(
        project=project,
        parent_assembly=parent,
        component_assembly=child,
        quantity=1,
    )
    # child → parent creates cycle
    c = AssemblyComponent(
        project=project,
        parent_assembly=child,
        component_assembly=parent,
        quantity=1,
    )
    with pytest.raises(ValidationError) as exc:
        c.full_clean()
    assert "component_assembly" in exc.value.message_dict


@pytest.mark.django_db
def test_component_deep_cycle_rejected(project):
    a = Assembly.objects.create(project=project, code="A", name="A")
    b = Assembly.objects.create(project=project, code="B", name="B")
    c = Assembly.objects.create(project=project, code="C", name="C")
    # A → B → C valid
    AssemblyComponent.objects.create(
        project=project, parent_assembly=a, component_assembly=b, quantity=1
    )
    AssemblyComponent.objects.create(
        project=project, parent_assembly=b, component_assembly=c, quantity=1
    )
    # C → A creates 3-level cycle
    bad = AssemblyComponent(project=project, parent_assembly=c, component_assembly=a, quantity=1)
    with pytest.raises(ValidationError):
        bad.full_clean()


@pytest.mark.django_db
def test_component_part_protected_from_delete(project, parent, part):
    AssemblyComponent.objects.create(
        project=project, parent_assembly=parent, component_part=part, quantity=1
    )
    from django.db.models import ProtectedError

    with pytest.raises(ProtectedError):
        part.delete()
