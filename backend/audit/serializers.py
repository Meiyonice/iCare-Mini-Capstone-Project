from rest_framework import serializers

from audit.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()
    actor_username = serializers.SerializerMethodField()
    ip_address = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = (
            "id", "actor", "actor_name", "actor_username", "category", "action",
            "target_type", "target_id", "metadata", "ip_address", "user_agent",
            "created_at",
        )

    def _viewer_is_coordinator(self):
        viewer = self.context.get("viewer")
        return getattr(viewer, "role", "") == "coordinator"

    def _actor_is_student(self, obj):
        return getattr(getattr(obj, "actor", None), "role", "") == "student"

    def get_actor_name(self, obj):
        # Oversight access never turns the trail into an identity lookup: a
        # coordinator sees that a student acted, not which student.
        if self._viewer_is_coordinator() and self._actor_is_student(obj):
            return "Student"
        # Prefer the snapshot so a deleted account keeps its name, and so an
        # anonymous report's trail stays anonymous.
        return obj.actor_name or (obj.actor.display_name if obj.actor else "anonymous")

    def get_actor_username(self, obj):
        if self._viewer_is_coordinator() and self._actor_is_student(obj):
            return None
        return obj.actor.username if obj.actor else None

    def get_ip_address(self, obj):
        # Network addresses stay with administrators; coordinators get the
        # operational story (who did what, to which case, when).
        if self._viewer_is_coordinator():
            return None
        return obj.ip_address
