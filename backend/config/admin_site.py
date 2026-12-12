"""
The built-in Django administration site, restricted to Django superusers.

iCare already has its own administrator dashboard (the React app) with the
school's business rules. Django's admin is the low-level back office used to
inspect or repair raw records, so it must never be a second way in for ordinary
staff, department personnel, or students.

Django's default ``AdminSite.has_permission`` accepts any active ``is_staff``
account. This subclass raises the bar to ``is_superuser`` and applies the same
rule to the login form, so a non-superuser sees a normal "invalid login" error
instead of a half-working site.
"""

from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.exceptions import ValidationError


class SuperuserAdminAuthenticationForm(AdminAuthenticationForm):
    """Reject valid credentials that do not belong to a Django superuser."""

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise ValidationError(
                self.error_messages["invalid_login"],
                code="invalid_login",
                params={"username": self.username_field.verbose_name},
            )


class SuperuserAdminSite(AdminSite):
    login_form = SuperuserAdminAuthenticationForm

    def has_permission(self, request):
        return bool(request.user.is_active and request.user.is_superuser)
