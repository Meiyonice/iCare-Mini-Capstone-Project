"""The offices a report can be routed to.

Departments are part of the school's structure, not data an administrator
invents, so they are defined here in code. A new office is added once, in this
file, and every screen, filter and access check follows.

The stored value is the short code (``GUIDANCE``), so a display-name change
never rewrites reports, accounts or audit entries.
"""

from django.db import models


class Department(models.TextChoices):
    GAD = "GAD", "Gender and Development (GAD) Office"
    GUIDANCE = "GUIDANCE", "Guidance Office"
    REGISTRAR = "REGISTRAR", "Registrar's Office"
    OSAS = "OSAS", "Office of Student Affairs and Services (OSAS)"
    DEANS = "DEANS", "Dean's Office"


DEPARTMENT_CODES = tuple(Department.values)
DEPARTMENT_LABELS = {code: label for code, label in Department.choices}
DEPARTMENT_CHOICES = Department.choices

# The office that receives anything the routing rules cannot place. OSAS holds
# student concerns, so it is the safe default rather than a report going nowhere.
DEFAULT_DEPARTMENT = Department.OSAS

DESCRIPTIONS = {
    Department.GAD: (
        "Gender-based harassment, discrimination and gender and development concerns."
    ),
    Department.GUIDANCE: (
        "Student welfare, counselling, bullying and wellbeing concerns."
    ),
    Department.REGISTRAR: "Academic records, enrolment, grades and academic concerns.",
    Department.OSAS: "Student affairs, discipline, activities and campus services.",
    Department.DEANS: (
        "Concerns involving school personnel and faculty, and academic escalation."
    ),
}


def label(code):
    """Human-readable office name for a stored code."""
    return DEPARTMENT_LABELS.get(code, code or "")


def payload():
    """Departments as the two frontends expect them."""
    return [
        {
            "code": code,
            "name": label(code),
            "description": DESCRIPTIONS.get(code, ""),
        }
        for code in DEPARTMENT_CODES
    ]
