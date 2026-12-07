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
