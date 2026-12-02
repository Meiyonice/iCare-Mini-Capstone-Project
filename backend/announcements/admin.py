from django.contrib import admin

from announcements.models import Announcement


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "audience_label", "kind", "published_at", "archived_at", "revoked_at")
    list_filter = ("kind", "archived_at", "revoked_at")
    search_fields = ("title", "body")
    readonly_fields = ("created_at", "updated_at", "published_at", "revoked_at")

    @admin.display(description="Audience")
    def audience_label(self, obj):
        return obj.audience_label
