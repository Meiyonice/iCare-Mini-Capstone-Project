from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication

# The only endpoints a temporary-password session may call. Everything else is
# refused until the password is changed, so "must change password" is a server
# rule rather than a banner the client could ignore.
PASSWORD_CHANGE_ALLOWED_PATHS = {
    "/api/auth/me/",
    "/api/auth/change-password/",
    "/api/auth/logout/",
    "/api/auth/refresh/",
}


class AccessAwareJWTAuthentication(JWTAuthentication):
    """
    Rejects tokens belonging to accounts whose access has ended, and blocks
    temporary-password sessions from using the rest of the API.

    Login already refuses expired students, but a token issued shortly before
    the grace period ended would otherwise keep working for its full lifetime.
    Checking on every request closes that window.
    """

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if not user.has_active_access():
            raise AuthenticationFailed(
                "Your iCare access has ended. Your account and report history are "
                "kept. Contact the Guidance Office if you believe this is a mistake.",
                code="access_expired",
            )
        return user

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, token = result

        if token.get("must_change_password") and not user.is_superuser:
            if request.path not in PASSWORD_CHANGE_ALLOWED_PATHS:
                raise AuthenticationFailed(
                    "Your password was reset by an administrator. Change it before "
                    "continuing.",
                    code="password_change_required",
                )
        return result
