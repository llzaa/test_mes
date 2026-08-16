from apps.core.models import User


def user_display_name(user: User | None) -> str:
    if user is None:
        return "Система"
    if user.full_name:
        return f"{user.full_name} (таб. {user.tab_no})"
    return f"таб. {user.tab_no}"
