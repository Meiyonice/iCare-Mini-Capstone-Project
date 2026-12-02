from rest_framework import serializers

from accounts.models import Role
from announcements.models import (
    Announcement,
    Audience,
    Kind,
    parse_audiences,
    serialize_audiences,
)


class AudiencesField(serializers.ListField):
    """A list of audience keys that is stored as one comma-separated string."""

    child = serializers.ChoiceField(choices=Audience.choices)

    def __init__(self, **kwargs):
        kwargs.setdefault("allow_empty", False)
        super().__init__(**kwargs)

    def to_representation(self, value):
        return parse_audiences(value)

    def to_internal_value(self, data):
        values = super().to_internal_value(data)
        return serialize_audiences(values)


class AnnouncementSerializer(serializers.ModelSerializer):
    audiences = AudiencesField()
    audience_label = serializers.CharField(read_only=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    created_by_name = serializers.SerializerMethodField()
    is_published = serializers.BooleanField(read_only=True)
    is_archived = serializers.BooleanField(read_only=True)
    is_revoked = serializers.BooleanField(read_only=True)
    updated_after_publish = serializers.BooleanField(read_only=True)
    revoked_by_name = serializers.SerializerMethodField()
    can_revoke = serializers.SerializerMethodField()
    recipient_count = serializers.SerializerMethodField()

    class Meta:
        model = Announcement
        fields = (
            "id", "title", "body", "audiences", "audience_label", "kind",
            "kind_label", "maintenance_start", "maintenance_expected_end",
            "affected_services", "created_by_name", "created_at", "updated_at",
            "published_at", "archived_at", "revoked_at", "revoked_by_name",
            "is_published", "is_archived", "is_revoked", "updated_after_publish",
            "can_revoke", "recipient_count",
        )

    def get_created_by_name(self, obj):
        return obj.created_by.display_name if obj.created_by else None

    def get_revoked_by_name(self, obj):
        return obj.revoked_by.display_name if obj.revoked_by else None

    def get_can_revoke(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        is_admin = bool(
            user and getattr(user, "is_authenticated", False) and user.role == Role.ADMIN
        )
        return bool(
            is_admin and obj.is_published and not obj.is_revoked and not obj.is_archived
        )

    def get_recipient_count(self, obj):
        # Only administrators get delivery counts; recipients only see content.
        if not self.context.get("include_counts"):
            return None
        cache = self.context.setdefault("_recipient_counts", {})
        if obj.pk not in cache:
            cache[obj.pk] = obj.recipients().count()
        return cache[obj.pk]


class AnnouncementWriteSerializer(serializers.ModelSerializer):
    audiences = AudiencesField()

    class Meta:
        model = Announcement
        fields = (
            "title", "body", "audiences", "kind", "maintenance_start",
            "maintenance_expected_end", "affected_services",
        )

    def validate_title(self, value):
        value = value.strip()
        if len(value) < 3:
            raise serializers.ValidationError("Give the announcement a title.")
        return value

    def validate_body(self, value):
        value = value.strip()
        if len(value) < 3:
            raise serializers.ValidationError("Write the message recipients will read.")
        return value

    def validate(self, attrs):
        kind = attrs.get("kind", getattr(self.instance, "kind", Kind.NOTICE))
        start = attrs.get(
            "maintenance_start", getattr(self.instance, "maintenance_start", None)
        )
        expected_end = attrs.get(
            "maintenance_expected_end",
            getattr(self.instance, "maintenance_expected_end", None),
        )
        if expected_end and not start:
            raise serializers.ValidationError(
                {"maintenance_start": "Give the maintenance window a start time."}
            )
        if start and expected_end and expected_end <= start:
            raise serializers.ValidationError(
                {
                    "maintenance_expected_end": (
                        "The expected completion time must be after the start time."
                    )
                }
            )
        if kind == Kind.MAINTENANCE and start and expected_end is None:
            # Not an error: an unknown finish time is honest. The interface
            # labels it "estimate not provided".
            pass
        return attrs
