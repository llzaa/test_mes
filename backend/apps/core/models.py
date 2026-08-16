from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords


class Position(models.Model):
    code = models.CharField(_("Код"), max_length=32, unique=True)
    name = models.CharField(_("Найменування"), max_length=128)
    is_active = models.BooleanField(_("Активна"), default=True)
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["code"]
        verbose_name = _("Посада")
        verbose_name_plural = _("Посади")

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(
        self,
        tab_no: str,
        email: str | None = None,
        password: str | None = None,
        **extra_fields,
    ):
        if not tab_no:
            raise ValueError(_("Табельний номер обовʼязковий."))
        email = self.normalize_email(email) if email else None
        user = self.model(tab_no=tab_no, email=email, **extra_fields)
        if password:
            user.set_password(password)  # type: ignore[attr-defined]
        else:
            user.set_unusable_password()  # type: ignore[attr-defined]
        user.save(using=self._db)
        return user

    def create_user(
        self,
        tab_no: str,
        email: str | None = None,
        password: str | None = None,
        **extra_fields,
    ):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(tab_no, email, password, **extra_fields)

    def create_superuser(
        self,
        tab_no: str,
        email: str | None = None,
        password: str | None = None,
        **extra_fields,
    ):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError(_("Суперкористувач повинен мати is_staff=True."))
        if extra_fields.get("is_superuser") is not True:
            raise ValueError(_("Суперкористувач повинен мати is_superuser=True."))
        if not email:
            raise ValueError(_("Email обовʼязковий для суперкористувача."))
        if not password:
            raise ValueError(_("Пароль обовʼязковий для суперкористувача."))
        return self._create_user(tab_no, email, password, **extra_fields)


class User(AbstractUser):
    # AbstractUser stubs declare these as str / class vars; we override per
    # MES design (tab_no is the identifier; email + username optional). The
    # ignore comments below are django-stubs limitations, not real bugs.
    username = None  # type: ignore[assignment]

    tab_no = models.CharField(_("Табельний №"), max_length=64, unique=True)
    email = models.EmailField(_("Email"), unique=True, null=True, blank=True)  # type: ignore[assignment]

    last_name = models.CharField(_("Прізвище"), max_length=100, blank=True, default="")
    first_name = models.CharField(_("Імʼя"), max_length=100, blank=True, default="")
    patronymic = models.CharField(_("По батькові"), max_length=100, blank=True, default="")
    full_name = models.CharField(_("ПІБ"), max_length=255, blank=True, default="")

    position = models.ForeignKey(
        Position,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="users",
        verbose_name=_("Посада"),
    )
    notes = models.TextField(_("Коментар"), blank=True, default="")

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = ["tab_no"]  # type: ignore[misc]  # override AbstractUser class var

    objects = UserManager()  # type: ignore[misc,assignment]  # custom UserManager subclass
    history = HistoricalRecords(
        excluded_fields=["password", "last_login"],
    )

    class Meta:
        ordering = ["tab_no"]
        verbose_name = _("Користувач")
        verbose_name_plural = _("Користувачі")

    def __str__(self) -> str:
        return f"{self.tab_no} — {self.full_name or self.email or ''}".rstrip(" —")

    def clean(self) -> None:
        # Coerce empty-string email to NULL so the partial-unique semantics work.
        if self.email == "":
            self.email = None
        super().clean()
        if self.is_superuser and not self.email:
            raise ValidationError({"email": _("Суперкористувач повинен мати email.")})

    def save(self, *args, **kwargs):
        # Denormalize full_name from name parts when at least one is set.
        # Code that writes full_name directly without filling parts works too.
        parts = [
            (self.last_name or "").strip(),
            (self.first_name or "").strip(),
            (self.patronymic or "").strip(),
        ]
        if any(parts):
            self.full_name = " ".join(p for p in parts if p)
        if self.email == "":
            self.email = None
        super().save(*args, **kwargs)
