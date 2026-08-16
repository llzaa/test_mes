from ninja.errors import HttpError

from apps.core.models import User


def require_admin(user: User) -> None:
    """Permit only is_staff users (superusers automatically have is_staff=True)."""
    if not user.is_staff:
        raise HttpError(403, "Forbidden")
