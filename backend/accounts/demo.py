"""The demo accounts, in one place.

The seed command creates them, the web and mobile sign-in screens list them, and
the README documents them. Keeping the list here means a renamed office or a
stronger demo password cannot drift between those three places.

These are demonstration credentials only. ``settings.DEMO_ACCOUNTS`` is off
whenever the backend runs with ``DEBUG=False`` (unless deliberately turned on),
so the endpoint that serves this list never answers on a real deployment.
"""

from accounts.departments import label as department_label

DEMO_ADMIN = {
    "username": "ADM-2026-001",
    "password": "iCare-Admin#2026",
    "full_name": "iCare Administrator",
    "position": "School Administrator",
    "department": "DEANS",
}

DEMO_STAFF_PASSWORD = "iCare-Staff#2026"
DEMO_STUDENT_PASSWORD = "iCare-Student#2026"

# One account per office, so every routing path can be demonstrated without
# creating accounts by hand. (username, department, full name, position)
DEMO_PERSONNEL = (
    ("STF-2026-0001", "GUIDANCE", "Guidance Staff", "Guidance Counselor"),
    ("STF-2026-0002", "GAD", "GAD Officer", "Gender and Development Officer"),
    ("STF-2026-0003", "REGISTRAR", "Registrar Staff", "Registrar Staff"),
    ("STF-2026-0004", "OSAS", "OSAS Staff", "Student Affairs Officer"),
    ("STF-2026-0005", "DEANS", "Dean's Office Staff", "College Secretary"),
)

DEMO_STUDENT_ID = "2023-00101"
DEMO_STUDENT_NAME = "Ana Reyes"

DEMO_NOTICE = (
    "Temporary demonstration accounts. They exist for presenting iCare and are "
    "not real school accounts — never use them in production."
)


def _personnel_rows():
    return [
        {
            "username": username,
            "password": DEMO_STAFF_PASSWORD,
            "role": "personnel",
            "role_label": "Department personnel",
            "full_name": full_name,
            "position": position,
            "department": office,
            "department_name": department_label(office),
        }
        for username, office, full_name, position in DEMO_PERSONNEL
    ]


def payload():
    """The sign-in screen's demo block, grouped the way the offices are."""
    rows = _personnel_rows()
    departments = []
    for office in dict.fromkeys(row["department"] for row in rows):
        departments.append(
            {
                "code": office,
                "label": department_label(office),
                "accounts": [row for row in rows if row["department"] == office],
            }
        )

    return {
        "notice": DEMO_NOTICE,
        "admin": {
            "username": DEMO_ADMIN["username"],
            "password": DEMO_ADMIN["password"],
            "role": "admin",
            "role_label": "Administrator",
            "full_name": DEMO_ADMIN["full_name"],
            "position": DEMO_ADMIN["position"],
            "department": DEMO_ADMIN["department"],
            "department_name": department_label(DEMO_ADMIN["department"]),
        },
        "departments": departments,
        "student": {
            "username": DEMO_STUDENT_ID,
            "password": DEMO_STUDENT_PASSWORD,
            "role": "student",
            "role_label": "Student (mobile app)",
            "full_name": DEMO_STUDENT_NAME,
            "department_name": "",
        },
        # The simulated SIS password a student uses once, to verify a Student ID
        # before creating an iCare account.
        "sis_password": "Sis@2026",
    }
