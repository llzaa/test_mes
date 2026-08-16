"""Service layer for nomenclature tree mutations.

All mutations are atomic, lock target rows via select_for_update where
state matters, validate same-project + cycle-free invariants, and rely
on simple_history's HistoricalRecords for audit (records on every save).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from apps.bom.models import (
    Assembly,
    NomenclatureGroup,
    Part,
    Project,
)

if TYPE_CHECKING:
    from apps.core.models import User

logger = logging.getLogger(__name__)


@transaction.atomic
def create_group(
    project: Project | None,
    parent: NomenclatureGroup | None,
    code: str,
    name: str,
    *,
    user: User,
) -> NomenclatureGroup:
    """Create a new NomenclatureGroup.

    project=None means global (not project-scoped) group.
    """
    project_pk = project.pk if project is not None else None
    if parent is not None and parent.project_id != project_pk:
        raise ValidationError({"parent": [_("Батьківська група належить іншому проєкту.")]})
    group = NomenclatureGroup(
        project=project,
        parent=parent,
        code=code,
        name=name,
        is_active=True,
    )
    group.full_clean()
    group.save()
    logger.info(
        "create_group user=%s project=%s parent=%s code=%s id=%s",
        user.pk,
        project_pk,
        parent.pk if parent else None,
        code,
        group.pk,
    )
    return group


@transaction.atomic
def rename_group(
    group: NomenclatureGroup, *, code: str, name: str, user: User
) -> NomenclatureGroup:
    """Update code/name on existing group. simple_history records change."""
    group.code = code
    group.name = name
    group.full_clean()
    group.save()
    logger.info(
        "rename_group user=%s id=%s code=%s name=%s",
        user.pk,
        group.pk,
        code,
        name,
    )
    return group


@transaction.atomic
def delete_group_with_orphan_up(group: NomenclatureGroup, *, user: User) -> dict:
    """Hard-delete group; reparent items + child groups to group.parent first.

    Reparenting empties FK references onto this group, so the final
    ``.delete()`` succeeds without ProtectedError. simple_history records a
    deletion entry (``history_type='-'``) for audit.
    """
    locked = NomenclatureGroup.objects.select_for_update(of=("self",)).get(pk=group.pk)
    new_parent_id = locked.parent_id  # None for root
    moved_items = 0
    for model_cls in (Part, Assembly):
        items = list(model_cls.objects.select_for_update(of=("self",)).filter(group_id=locked.pk))
        for it in items:
            it.group_id = new_parent_id  # type: ignore[attr-defined]  # Part and Assembly both have group_id
            it.save()
        moved_items += len(items)
    child_groups = list(
        NomenclatureGroup.objects.select_for_update(of=("self",)).filter(parent_id=locked.pk)
    )
    for cg in child_groups:
        cg.parent_id = new_parent_id
        cg.save()
    moved_groups = len(child_groups)
    deleted_id = locked.pk
    locked.delete()
    logger.info(
        "delete_group_with_orphan_up user=%s id=%s items=%s groups=%s new_parent=%s",
        user.pk,
        deleted_id,
        moved_items,
        moved_groups,
        new_parent_id,
    )
    return {
        "moved_items": moved_items,
        "moved_groups": moved_groups,
        "new_parent_id": new_parent_id,
    }


@transaction.atomic
def move_group(
    group: NomenclatureGroup,
    *,
    target_parent_id: int | None,
    target_project_id: int | None,
    user: User,
) -> NomenclatureGroup:
    """Reparent or reproject a group with full 4-case parent-project validation.

    Reuses NomenclatureGroup.clean() invariants. Cycle (group becoming its
    own ancestor) is rejected with ValidationError.
    """
    if target_parent_id == group.pk:
        raise ValidationError({"parent_id": ["Не може бути сам собі батьком"]})

    # If parent specified, verify cycle-free path
    if target_parent_id is not None:
        current_pid: int | None = target_parent_id
        depth = 0
        while current_pid is not None and depth < 100:
            if current_pid == group.pk:
                raise ValidationError(
                    {
                        "parent_id": [
                            "Не можна перенести: цільова батьківська група — нащадок поточної"
                        ]
                    }
                )
            try:
                cur = NomenclatureGroup.objects.get(pk=current_pid)
            except NomenclatureGroup.DoesNotExist:
                break
            current_pid = cur.parent_id
            depth += 1

    group.parent_id = target_parent_id
    group.project_id = target_project_id
    group.full_clean()
    group.save()
    return group
