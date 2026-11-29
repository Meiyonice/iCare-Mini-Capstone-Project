from django.contrib import admin, messages
from django import forms
from django.utils import timezone

from sis.models import EnrollmentStatus, StudentRecord


class StudentRecordAdminForm(forms.ModelForm):
    """Adds a write-only SIS password field that is hashed on save."""

    sis_password = forms.CharField(
        required=False,
        strip=False,
        widget=forms.PasswordInput(render_value=False),
        help_text="Set or change the student's SIS password. Stored hashed.",
    )

    class Meta:
        model = StudentRecord
        fields = [
            "student_id",
            "full_name",
            "program",
            "year_level",
            "section",
            "school_email",
            "enrollment_status",
            "status_effective_date",
        ]

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get("enrollment_status")
        effective = cleaned.get("status_effective_date")
        if status and status != EnrollmentStatus.ACTIVE and not effective:
            raise forms.ValidationError(
                {
                    "status_effective_date": (
                        "Required when the status is not Active: the grace period "
                        "starts from this date."
                    )
                }
            )
        if self.instance.pk is None and not cleaned.get("sis_password"):
            raise forms.ValidationError(
                {"sis_password": "Required for a new student record."}
            )
        return cleaned

    def save(self, commit=True):
        record = super().save(commit=False)
        raw = self.cleaned_data.get("sis_password")
        if raw:
            record.set_sis_password(raw)
        if commit:
            record.save()
        return record


@admin.register(StudentRecord)
class StudentRecordAdmin(admin.ModelAdmin):
    form = StudentRecordAdminForm
    list_display = (
        "student_id",
        "full_name",
        "enrollment_status",
        "status_effective_date",
        "linked_account_display",
        "access_expires_display",
    )
    list_filter = ("enrollment_status", "program", "year_level")
    search_fields = ("student_id", "full_name", "school_email")
    readonly_fields = ("created_at", "updated_at", "linked_account_display", "access_expires_display")
    actions = ("recompute_access",)

    @admin.display(description="iCare account")
    def linked_account_display(self, obj):
        account = obj.linked_account
        return account.get_username() if account else "—"

    @admin.display(description="Access expires")
    def access_expires_display(self, obj):
        account = obj.linked_account
        if account is None:
            return "—"
        return account.access_expires_at or "No expiry (active)"

    @admin.action(description="Recompute iCare access for selected records")
    def recompute_access(self, request, queryset):
        from accounts.services import sync_student_access

        updated = 0
        for record in queryset:
            if record.linked_account:
                sync_student_access(record.linked_account)
                updated += 1
        self.message_user(
            request,
            f"Recomputed access for {updated} linked account(s) as of "
            f"{timezone.localtime():%Y-%m-%d %H:%M}.",
            messages.SUCCESS,
        )
