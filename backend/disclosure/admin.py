from django.contrib import admin

from disclosure.models import DisclosureAccessLog, DisclosureRequest


@admin.register(DisclosureRequest)
class DisclosureRequestAdmin(admin.ModelAdmin):
    list_display = (
        "id", "report", "requested_by_name", "status", "decided_by_name",
        "access_expires_at", "created_at",
    )
    list_filter = ("status",)
    search_fields = ("report__report_number", "requested_by_name", "decided_by_name")


@admin.register(DisclosureAccessLog)
class DisclosureAccessLogAdmin(admin.ModelAdmin):
    list_display = ("id", "disclosure", "user_name", "user_account", "created_at")
    search_fields = ("user_name", "user_account")
