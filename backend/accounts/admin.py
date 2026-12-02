from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.utils import timezone

from accounts.models import Notification, SystemSettings, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ("username", "full_name", "role", "is_active", "access_state_display")
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("username", "full_name", "student_record__student_id")

    # Built from scratch instead of extending DjangoUserAdmin.fieldsets because
    # that default includes the email field, which iCare does not have.
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "full_name")}),
        (
            "iCare",
            {
                "fields": (
                    "role",
                    "student_record",
                    "department",
                    "position",
                    "access_expires_at",
                    "access_disabled_at",
                    "must_change_password",
                    "avatar",
                    "deleted_at",
                    "deleted_by",
                    "deletion_reason",
                )
            },
        ),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("username", "password1", "password2"),
            },
        ),
        ("iCare", {"fields": ("role", "full_name", "student_record", "department", "position")}),
    )
    readonly_fields = ("access_expires_at", "access_disabled_at")

    @admin.display(description="Access")
    def access_state_display(self, obj):
        state = obj.access_state
        if obj.access_expires_at:
            return f"{state} (until {timezone.localtime(obj.access_expires_at):%Y-%m-%d})"
        return state


@admin.register(SystemSettings)
class SystemSettingsAdmin(admin.ModelAdmin):
    fieldsets = (
        (
            "Grace periods (days after the enrollment status takes effect)",
            {
                "fields": (
                    "grace_days_graduated",
                    "grace_days_dropped",
                    "grace_days_expelled",
                    "grace_days_other_termination",
                )
            },
        ),
        (
            "Notifications",
            {
                "fields": ("notify_days_before",),
                "description": (
                    "Days before expiry at which students are reminded, e.g. "
                    "[30, 7]. Students on a 7-day grace period receive only the "
                    "7-day reminder and the expiration notice."
                ),
            },
        ),
    )

    def has_add_permission(self, request):
        # Singleton: there is only ever one settings row.
        return not SystemSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "kind", "title", "created_at", "read_at")
    list_filter = ("kind", "created_at")
    search_fields = ("user__username", "user__full_name", "title")
    readonly_fields = ("dedupe_key",)
