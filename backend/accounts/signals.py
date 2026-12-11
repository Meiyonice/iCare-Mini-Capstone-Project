"""One place where a new in-app notification also reaches the phone.

Every alert iCare creates is a Notification row, so a single post_save hook
covers reports, messages, announcements, coordination and access notices alike.
The hook runs after the transaction commits: a push must never fire for a
notification that was rolled back.
"""

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from accounts import push
from accounts.models import Notification


@receiver(post_save, sender=Notification, dispatch_uid="icare.notification.push")
def push_new_notification(sender, instance, created, **kwargs):
    if not created:
        return
    user_id = instance.user_id
    transaction.on_commit(lambda: push.notify_devices_id(user_id))
