"""Notification serializers."""
from rest_framework import serializers
from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'type', 'title', 'body', 'is_read',
                  'deep_link', 'metadata', 'created_at']
        read_only_fields = ['id', 'type', 'created_at']
