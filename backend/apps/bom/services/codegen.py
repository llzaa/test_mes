from __future__ import annotations

from typing import Final

from django.db import transaction

from apps.bom.models import Assembly, Part, Project

_CatalogModel = type[Part] | type[Assembly]

# Hardcoded prefix per catalog model.
_PREFIX_BY_MODEL: Final[dict[_CatalogModel, str]] = {
    Part: "DET",
    Assembly: "ASM",
}


@transaction.atomic
def generate_code(project: Project, model_cls: _CatalogModel) -> str:
    """Generate next code: ``{PROJ4}-{KIND_PREFIX}-{counter:03d}``.

    ``PROJ4`` is the project code truncated/padded to 4 ASCII-uppercase
    characters (padding with ``X``). The counter is ``MAX(numeric suffix) + 1``
    over codes already matching the prefix — robust against manual renames
    that remove or shift entries within the prefix family (a ``count()``-based
    counter could otherwise hand back an existing suffix and collide with the
    unique constraint).

    Concurrency: the ``Project`` row is locked via ``select_for_update()`` —
    concurrent calls for the same project queue up at this lock. The per-model
    aggregate is computed only after the lock is acquired, so a second caller
    waiting on the lock observes the first caller's INSERT once its outer
    transaction commits. The ``.first()`` call is load-bearing even though its
    return value is unused.

    Note: this function does not persist anything itself. It is a pure helper
    for ``Part/Assembly.save()`` overrides which call it inside the same
    atomic block and immediately INSERT the new row, releasing the lock on
    commit. Calling ``generate_code`` outside such a flow will not advance
    the counter.
    """
    Project.objects.select_for_update().filter(pk=project.pk).first()

    proj_part = project.code[:4].upper().ljust(4, "X")
    kind_prefix = _PREFIX_BY_MODEL[model_cls]
    prefix = f"{proj_part}-{kind_prefix}-"

    existing_codes = model_cls.objects.filter(project=project, code__startswith=prefix).values_list(
        "code", flat=True
    )

    max_n = 0
    prefix_len = len(prefix)
    for code in existing_codes:
        tail = code[prefix_len:]
        try:
            n = int(tail)
        except ValueError:
            # User-renamed code with non-numeric tail under the same prefix —
            # skip it; only auto-gen-shaped codes participate in the counter.
            continue
        if n > max_n:
            max_n = n

    counter = max_n + 1
    return f"{prefix}{counter:03d}"
