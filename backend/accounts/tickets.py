"""
Registration tickets.

Verifying with the SIS does not create a session and does not hand out a token:
it returns a short-lived signed ticket that can be redeemed exactly once to
create an iCare account. That keeps the two stages separate — a student cannot
skip straight from "SIS password correct" to "logged in".

The ticket is signed with SECRET_KEY (so it cannot be forged) and carries a
random nonce that is also stored on the SIS record. Redeeming clears the nonce,
which is what makes it single-use even if the ticket is replayed within its
15-minute lifetime.
"""

import secrets

from django.core import signing

from sis.models import StudentRecord

TICKET_SALT = "icare.sis.registration"
TICKET_MAX_AGE_SECONDS = 15 * 60

# Password recovery re-verifies the same school identity. A separate salt keeps
# a registration ticket from being redeemed as a reset ticket (or the reverse).
RESET_SALT = "icare.password.reset"


class TicketError(Exception):
    """Raised when a ticket is expired, forged, replayed or otherwise unusable."""


def issue_registration_ticket(record):
    """Return (ticket, nonce, expires_in). The caller stores the nonce."""
    nonce = secrets.token_urlsafe(16)
    ticket = signing.dumps(
        {"record": record.pk, "nonce": nonce}, salt=TICKET_SALT
    )
    return ticket, nonce, TICKET_MAX_AGE_SECONDS


def read_registration_ticket(ticket):
    """Validate a ticket and return the SIS record it points at."""
    try:
        payload = signing.loads(ticket, salt=TICKET_SALT, max_age=TICKET_MAX_AGE_SECONDS)
    except signing.SignatureExpired as exc:
        raise TicketError(
            "This registration window has expired. Please verify your Student ID again."
        ) from exc
    except signing.BadSignature as exc:
        raise TicketError("Invalid registration ticket.") from exc

    record = StudentRecord.objects.filter(pk=payload.get("record")).first()
    stored_nonce = record.registration_nonce if record else ""
    supplied_nonce = payload.get("nonce", "")

    if not record or not stored_nonce or not secrets.compare_digest(
        stored_nonce, supplied_nonce
    ):
        raise TicketError(
            "This registration ticket has already been used. Please verify your "
            "Student ID again."
        )
    return record


def issue_password_reset_ticket(record):
    """Return (ticket, nonce, expires_in) for a verified password reset."""
    nonce = secrets.token_urlsafe(16)
    ticket = signing.dumps({"record": record.pk, "nonce": nonce}, salt=RESET_SALT)
    return ticket, nonce, TICKET_MAX_AGE_SECONDS


def read_password_reset_ticket(ticket):
    """Validate a reset ticket and return the SIS record it points at."""
    try:
        payload = signing.loads(ticket, salt=RESET_SALT, max_age=TICKET_MAX_AGE_SECONDS)
    except signing.SignatureExpired as exc:
        raise TicketError(
            "This reset window has expired. Verify your Student ID again."
        ) from exc
    except signing.BadSignature as exc:
        raise TicketError("Invalid password reset ticket.") from exc

    record = StudentRecord.objects.filter(pk=payload.get("record")).first()
    stored_nonce = record.recovery_nonce if record else ""
    supplied_nonce = payload.get("nonce", "")

    if not record or not stored_nonce or not secrets.compare_digest(
        stored_nonce, supplied_nonce
    ):
        raise TicketError(
            "This reset ticket has already been used. Verify your Student ID again."
        )
    return record
