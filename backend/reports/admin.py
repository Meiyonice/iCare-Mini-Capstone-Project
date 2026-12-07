from django.contrib import admin

from reports.models import (
    Category,
    Report,
    ReportAttachment,
    ReportDepartment,
    ReportMessage,
    ReportPriorityChange,
    ReportStatusHistory,
)


class ReportDepartmentInline(admin.TabularInline):
    model = ReportDepartment
    extra = 0
    readonly_fields = ("created_at", "decided_at")


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("report_number", "title", "owning_department", "status", "priority", "created_at")
    list_filter = ("owning_department", "status", "priority", "report_type", "staff_involved")
    search_fields = ("title", "description", "tracking_code")
    readonly_fields = ("report_number", "tracking_code", "created_at", "updated_at")
    inlines = [ReportDepartmentInline]
    # The anonymous reporter is never listed or searchable from here.
    exclude = ("submitted_by",)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "order", "is_active")
    list_filter = ("is_active",)
    readonly_fields = ("slug",)


admin.site.register(ReportAttachment)
admin.site.register(ReportMessage)
admin.site.register(ReportStatusHistory)
admin.site.register(ReportPriorityChange)
admin.site.register(ReportDepartment)
