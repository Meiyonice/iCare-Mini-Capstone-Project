from rest_framework import serializers

from audit.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = (
            "id", "actor", "actor_name", "action", "target_type", "target_id",
            "metadata", "ip_address", "user_agent", "created_at",
        )

    def get_actor_name(self, obj):
        return obj.actor.display_name if obj.actor else "anonymous"
