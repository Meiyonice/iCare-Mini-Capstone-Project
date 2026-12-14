import hmac

from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication

from accounts.services import session_fingerprint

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
                "kept. Contact an iCare administrator if you believe this is a mistake.",
                code="access_expired",
            )
        return user

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, token = result

        # Tokens carry a fingerprint of the password they were issued under.
        # A password reset or change therefore ends access immediately instead
        # of leaving a stolen access token valid for its full 30-minute life.
        recorded = token.get("pwd")
        if recorded and not hmac.compare_digest(recorded, session_fingerprint(user)):
            raise AuthenticationFailed(
                "Your password changed, so this session has ended. Sign in again.",
                code="session_revoked",
            )

        # Applies to every role, including a superuser: the rule is about the
        # password on this account, not about who may enter Django Admin. Django
        # Admin keeps its own session and is deliberately untouched.
        if token.get("must_change_password"):
            if request.path not in PASSWORD_CHANGE_ALLOWED_PATHS:
                raise AuthenticationFailed(
                    "Your password must be changed before continuing.",
                    code="password_change_required",
                )
        return result


def user_from_access_token(raw_token):
    """Resolve an access token for a WebSocket connection, or return None.

    DRF's authentication class only runs on HTTP requests, so the consumer
    applies the same rules here: the token must be valid, belong to a live
    account, still carry the current password fingerprint, and not be a
    temporary-password session. Any failure closes the socket rather than
    raising, because there is no HTTP response to attach a 401 to.
    """
    from rest_framework_simplejwt.exceptions import TokenError
    from rest_framework_simplejwt.settings import api_settings
    from rest_framework_simplejwt.tokens import AccessToken

    from accounts.models import User

    if not raw_token:
        return None
    try:
        token = AccessToken(raw_token)
    except (TokenError, TypeError):
        return None

    user_id = token.get(api_settings.USER_ID_CLAIM)
    if user_id is None:
        return None
    try:
        user = User.objects.get(**{api_settings.USER_ID_FIELD: user_id})
    except (User.DoesNotExist, TypeError, ValueError):
        return None

    if not user.is_active or not user.has_active_access():
        return None

    recorded = token.get("pwd")
    if recorded and not hmac.compare_digest(recorded, session_fingerprint(user)):
        return None
    if token.get("must_change_password"):
        return None
    return user
