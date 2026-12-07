"""One password policy, shared by the server, both clients and the seed data.

Django's validators cover length, common passwords, all-numeric passwords and
similarity to the account. This module adds the character-class rule that a
school account policy usually states explicitly, publishes the whole policy so
the web and mobile forms can show the same checklist, and stamps the version on
the account so a stricter policy can ask for a one-time password change without
touching a stored hash.
"""

from django.conf import settings
from django.core.exceptions import ValidationError

# Bumped whenever the rules change. Accounts stamped with an older version are
# asked to set a new password at their next sign-in; their hash is never read,
# rewritten or reset by the upgrade.
POLICY_VERSION = 2

MIN_LENGTH = 12

RULES = (
    {
        "id": "length",
        "label": f"At least {MIN_LENGTH} characters",
        "detail": "Longer is better — a short phrase beats a single word.",
    },
    {
        "id": "upper",
        "label": "One uppercase letter",
        "detail": "A to Z.",
    },
    {
        "id": "lower",
        "label": "One lowercase letter",
        "detail": "a to z.",
    },
    {
        "id": "digit",
        "label": "One number",
        "detail": "0 to 9.",
    },
    {
        "id": "symbol",
        "label": "One symbol",
        "detail": "For example ! # $ % & * ?",
    },
)

# Anything outside letters and digits counts as a symbol.
SYMBOLS = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~ ")


def failures(password):
    """The rule ids a password does not satisfy, in display order."""
    value = password or ""
    missing = []
    if len(value) < MIN_LENGTH:
        missing.append("length")
    if not any(char.isupper() for char in value):
        missing.append("upper")
    if not any(char.islower() for char in value):
        missing.append("lower")
    if not any(char.isdigit() for char in value):
        missing.append("digit")
    if not any(char in SYMBOLS for char in value):
        missing.append("symbol")
    return missing


class ComplexityValidator:
    """Django validator: the password must use every character class."""

    def __init__(self, min_length=None):
        self.min_length = min_length

    def validate(self, password, user=None):
        missing = failures(password)
        if self.min_length and "length" in missing:
            message = (
                f"Use at least {self.min_length} characters. "
                "Mix uppercase and lowercase letters, a number and a symbol."
            )
        elif missing:
            labels = {rule["id"]: rule["label"].lower() for rule in RULES}
            message = "Add " + ", ".join(labels[item] for item in missing) + "."
        else:
            return
        raise ValidationError(message, code="password_too_weak")

    def get_help_text(self):
        return (
            f"At least {self.min_length or MIN_LENGTH} characters, with an uppercase "
            "letter, a lowercase letter, a number and a symbol."
        )


def policy_payload():
    """What both frontends render above a password field."""
    return {
        "version": POLICY_VERSION,
        "min_length": MIN_LENGTH,
        "rules": [dict(rule) for rule in RULES],
        "summary": (
            f"Use at least {MIN_LENGTH} characters with an uppercase letter, a "
            "lowercase letter, a number and a symbol."
        ),
        "validators": [item.get("NAME", "").rsplit(".", 1)[-1] for item in settings.AUTH_PASSWORD_VALIDATORS],
    }


def stamp(user):
    """Mark the account's current password as satisfying this policy version."""
    user.password_policy_version = POLICY_VERSION
    return user
