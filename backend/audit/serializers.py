from rest_framework import serializers

from audit.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()
    actor_username = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = (
            "id", "actor", "actor_name", "actor_username", "category", "action",
            "target_type", "target_id", "metadata", "ip_address", "user_agent",
            "created_at",
        )

    def get_actor_name(self, obj):
        # Prefer the snapshot so a deleted account keeps its name, and so an
        # anonymous report's trail stays anonymous (audit.services writes
        # "Anonymous student" and no actor link for those entries).
        return obj.actor_name or (obj.actor.display_name if obj.actor else "anonymous")

    def get_actor_username(self, obj):
        return obj.actor.username if obj.actor else None
