from drf_spectacular.utils import extend_schema
"""Notification centre views."""
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import serializers as drf_serializers
from .models import Notification


class NotificationSerializer(drf_serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'type', 'title', 'body', 'is_read', 'deep_link', 'image_url', 'metadata', 'created_at']


@extend_schema(request=None, responses={200: NotificationSerializer})
class NotificationListView(APIView):
    """GET /api/v1/notifications/?unread=true"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Notification.objects.filter(user=request.user)
        if request.query_params.get('unread', '').lower() == 'true':
            qs = qs.filter(is_read=False)
        qs = qs[:50]
        unread_count = Notification.objects.filter(user=request.user, is_read=False).count()
        return Response({
            'success': True,
            'data': {
                'items': NotificationSerializer(qs, many=True).data,
                'unread_count': unread_count,
            },
            'error': None,
            'pagination': None,
        })


@extend_schema(request=None, responses={200: None})
class MarkReadView(APIView):
    """PATCH /api/v1/notifications/<id>/read/"""
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        try:
            n = Notification.objects.get(id=pk, user=request.user)
            n.is_read = True
            n.save(update_fields=['is_read'])
            return Response({'success': True, 'data': None, 'error': None, 'pagination': None})
        except Notification.DoesNotExist:
            return Response({'success': False, 'data': None, 'error': 'Not found.', 'pagination': None}, status=404)


@extend_schema(request=None, responses={200: None})
class MarkAllReadView(APIView):
    """POST /api/v1/notifications/read-all/"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        count = Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return Response({'success': True, 'data': {'marked_read': count}, 'error': None, 'pagination': None})
