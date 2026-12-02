from django.contrib import admin

from audit.models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Read-only: audit entries are append-only by design."""

    list_display = ("created_at", "action", "actor_name", "category", "target_type", "target_id")
    list_filter = ("category", "action", "target_type", "created_at")
    search_fields = ("action", "actor_name", "target_id", "actor__username")
    readonly_fields = (
        "actor", "actor_name", "category", "action", "target_type", "target_id",
        "metadata", "ip_address", "user_agent", "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
