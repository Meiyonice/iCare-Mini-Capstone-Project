from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = 'accounts'
    verbose_name = 'iCare accounts'

    def ready(self):
        # Registers the hook that turns a new in-app notification into a push
        # alert on the phone (accounts/signals.py).
        from accounts import signals  # noqa: F401
