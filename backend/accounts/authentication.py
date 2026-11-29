from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication


class AccessAwareJWTAuthentication(JWTAuthentication):
    """
    Rejects tokens belonging to accounts whose access has ended.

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
