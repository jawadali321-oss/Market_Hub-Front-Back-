"""MarketHub Notifications Tests."""
import pytest

@pytest.mark.django_db
class TestNotifications:
    def test_list_notifications_empty(self, buyer_client):
        r = buyer_client.get('/api/v1/notifications/')
        assert r.status_code == 200

    def test_unread_filter(self, buyer_client, user_buyer):
        from apps.notifications.models import Notification
        Notification.objects.create(user=user_buyer, type='ORDER_PLACED',
            title='Order', body='Your order placed', is_read=False)
        r = buyer_client.get('/api/v1/notifications/?unread=true')
        assert r.status_code == 200

    def test_mark_all_read(self, buyer_client, user_buyer):
        from apps.notifications.models import Notification
        Notification.objects.create(user=user_buyer, type='ORDER_PLACED',
            title='Test', body='Test notification')
        r = buyer_client.post('/api/v1/notifications/read-all/')
        assert r.status_code == 200

    def test_unauthenticated_cannot_list(self, api_client):
        assert api_client.get('/api/v1/notifications/').status_code == 401
