"""Admin forms for the User model.

`UserAdminAddForm` — створення User з опційним email/паролем (worker без логіну).
`UserAdminChangeForm` — редагування з можливістю поміняти пароль на тій же
сторінці (поля порожні → пароль не міняється).

Safety: superuser мусить мати пароль — обидві форми блокують збереження інакше.
"""

from __future__ import annotations

from django import forms
from django.contrib.auth.forms import UserChangeForm, UsernameField
from django.contrib.auth.password_validation import validate_password
from django.utils.translation import gettext_lazy as _
from unfold.widgets import UnfoldAdminPasswordWidget

from apps.core.models import User


class UserAdminAddForm(forms.ModelForm):
    password1 = forms.CharField(
        label=_("Пароль"),
        required=False,
        strip=False,
        widget=UnfoldAdminPasswordWidget(attrs={"autocomplete": "new-password"}),
        help_text=_(
            "Залиште порожнім для працівника без доступу до системи. "
            "Email і пароль можна додати пізніше через редагування."
        ),
    )
    password2 = forms.CharField(
        label=_("Підтвердження пароля"),
        required=False,
        strip=False,
        widget=UnfoldAdminPasswordWidget(attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = User
        fields = (
            "tab_no",
            "email",
            "last_name",
            "first_name",
            "patronymic",
            "position",
            "notes",
            "is_active",
            "is_staff",
            "is_superuser",
        )
        field_classes = {"tab_no": UsernameField}

    def clean(self):
        cleaned = super().clean() or {}
        p1 = cleaned.get("password1") or ""
        p2 = cleaned.get("password2") or ""

        if (p1 or p2) and p1 != p2:
            self.add_error("password2", _("Паролі не співпадають."))

        if cleaned.get("is_superuser") and not p1:
            self.add_error("password1", _("Суперкористувач повинен мати пароль."))

        if p1:
            try:
                validate_password(p1, self.instance)
            except forms.ValidationError as error:
                self.add_error("password1", error)

        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get("password1")
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        if commit:
            user.save()
            self.save_m2m()
        return user


class UserAdminChangeForm(UserChangeForm):
    """Редагування User з опційною зміною пароля прямо на формі.

    `new_password1`/`new_password2` порожні → пароль не змінюється.
    Заповнені → `set_password()` + та сама валідація що в add form.
    """

    new_password1 = forms.CharField(
        label=_("Новий пароль"),
        required=False,
        strip=False,
        widget=UnfoldAdminPasswordWidget(attrs={"autocomplete": "new-password"}),
        help_text=_(
            "Залиште порожнім, щоб не змінювати поточний пароль. "
            "Заповніть для встановлення/скидання пароля."
        ),
    )
    new_password2 = forms.CharField(
        label=_("Підтвердження нового пароля"),
        required=False,
        strip=False,
        widget=UnfoldAdminPasswordWidget(attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = User
        fields = "__all__"
        field_classes = {"username": UsernameField}

    def clean(self):
        cleaned = super().clean() or {}
        p1 = cleaned.get("new_password1") or ""
        p2 = cleaned.get("new_password2") or ""

        if (p1 or p2) and p1 != p2:
            self.add_error("new_password2", _("Паролі не співпадають."))

        if p1:
            try:
                validate_password(p1, self.instance)
            except forms.ValidationError as error:
                self.add_error("new_password1", error)

        will_have_password = bool(p1) or self.instance.has_usable_password()

        if cleaned.get("is_superuser") and not will_have_password:
            self.add_error(
                "new_password1",
                _("Суперкористувач повинен мати пароль."),
            )

        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get("new_password1")
        if password:
            user.set_password(password)
        if commit:
            user.save()
            self.save_m2m()
        return user
