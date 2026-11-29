"""
Pluggable SIS authentication.

The rest of the backend only ever talks to this interface:

    provider.authenticate(student_id, password) -> StudentRecord
    provider.get_enrollment(student_id)         -> StudentRecord

To move from the dummy records to the school's real SIS, write a class with the
same two methods, point SIS_PROVIDER at it in settings, and nothing else in
iCare has to change.
"""

from django.conf import settings
from django.utils.module_loading import import_string

from sis.models import EnrollmentStatus, StudentRecord


class SISError(Exception):
    """Base class for SIS failures, so views can map them to HTTP responses."""


class InvalidSISCredentials(SISError):
    pass


class DuplicateRegistration(SISError):
    pass


class SimulatedSISProvider:
    """Authenticates against the dummy StudentRecord table."""

    def authenticate(self, student_id, password):
        if not student_id or not password:
            raise InvalidSISCredentials("Student ID and password are required.")

        record = (
            StudentRecord.objects.select_related("icare_account")
            .filter(student_id__iexact=student_id.strip())
            .first()
        )
        # Same error for "unknown student" and "wrong password" so the endpoint
        # cannot be used to discover which student IDs exist.
        if record is None or not record.check_sis_password(password):
            raise InvalidSISCredentials(
                "That Student ID and school password do not match our records."
            )
        return record

    def get_enrollment(self, student_id):
        return StudentRecord.objects.filter(student_id__iexact=student_id).first()

    @staticmethod
    def enrollment_allows_registration(record):
        """Only currently enrolled students may create an iCare account."""
        return record.enrollment_status == EnrollmentStatus.ACTIVE


def get_sis_provider():
    return import_string(settings.SIS_PROVIDER)()
