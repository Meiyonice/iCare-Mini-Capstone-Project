from django.contrib import admin

from reports.models import (
    Category,
    Report,
    ReportAttachment,
    ReportMessage,
    ReportStatusHistory,
)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "icon", "order", "is_active")
    list_editable = ("order", "is_active")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


class ReportAttachmentInline(admin.TabularInline):
    model = ReportAttachment
    extra = 0
    readonly_fields = ("original_name", "mime_type", "size_bytes", "created_at")


class ReportMessageInline(admin.TabularInline):
    model = ReportMessage
    extra = 0
    fields = ("sender", "sender_role", "body", "is_internal", "created_at")
    readonly_fields = ("created_at",)


class ReportStatusHistoryInline(admin.TabularInline):
    model = ReportStatusHistory
    extra = 0
    readonly_fields = ("from_status", "to_status", "changed_by", "note", "created_at")
    can_delete = False


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = (
        "report_number", "title", "report_type", "category",
        "status", "assigned_to", "created_at",
    )
    list_filter = ("report_type", "status", "category", "created_at")
    search_fields = ("title", "description", "tracking_code", "report_number")
    readonly_fields = ("report_number", "tracking_code", "created_at", "updated_at",
                       "last_activity_at")
    autocomplete_fields = ("assigned_to",)
    inlines = (ReportAttachmentInline, ReportMessageInline, ReportStatusHistoryInline)
    date_hierarchy = "created_at"
