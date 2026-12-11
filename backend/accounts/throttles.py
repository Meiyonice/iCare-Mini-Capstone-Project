from rest_framework.throttling import SimpleRateThrottle


class AuthRateThrottle(SimpleRateThrottle):
    """
    Limits unauthenticated auth attempts (verify / register / login / password
    reset) by IP. They share one budget on purpose: the reset endpoint checks a
    school password, so it must be no easier to brute force than sign-in.

    Rate comes from DEFAULT_THROTTLE_RATES["auth"] in settings.
    """

    scope = "auth"

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class RecoveryAccountThrottle(SimpleRateThrottle):
    """
    Limits recovery requests for one Account ID.

    Keyed by the submitted identifier rather than the caller's IP, so guessing
    account IDs is slow even from many addresses. The window is time-based and
    never locks the account.
    """

    scope = "recovery_account"

    def get_cache_key(self, request, view):
        account_id = (request.data.get("account_id") or "").strip().lower()
        if not account_id:
            return None
        return self.cache_format % {"scope": self.scope, "ident": account_id}


class RecoveryIpThrottle(SimpleRateThrottle):
    """Limits recovery requests from one address, whatever Account ID it names."""

    scope = "recovery_ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class RecoveryConfirmThrottle(SimpleRateThrottle):
    """Limits guesses at reset links from one address."""

    scope = "recovery_confirm"

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class RecoveryCheckThrottle(SimpleRateThrottle):
    """Limits link checks from one address.

    The reset page asks whether its link is still usable every time it opens, so
    this has its own, looser budget: a reader reloading the page must not spend
    the budget for the reset itself.
    """

    scope = "recovery_check"

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class InvitationCheckThrottle(SimpleRateThrottle):
    """Limits link checks from one address.

The activation page asks whether its link is still usable every time it
    opens, so this has its own, looser budget than redeeming the link.
    """

    scope = "invitation_check"

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class InvitationAcceptThrottle(SimpleRateThrottle):
    """Limits password submissions on invitation links from one address."""

    scope = "invitation_accept"

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class EmailVerificationThrottle(SimpleRateThrottle):
    """Limits verification messages per signed-in account (IP when anonymous)."""

    scope = "email_verify"

    def get_cache_key(self, request, view):
        user = getattr(request, "user", None)
        ident = user.pk if user is not None and user.is_authenticated else self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
