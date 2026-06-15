"""
Production-grade API Tests — notifications app
Covers: NotificationListView, MarkReadView, MarkAllReadView
"""
import uuid
from django.test import TestCase
from rest_framework.test import APIClient


def make_user():
    from apps.users.models import CustomUser
    uid = uuid.uuid4().hex[:8]
    return CustomUser.objects.create_user(
        email=f'user_{uid}@test.com',
        password='StrongPass123!',
        role='buyer', is_active=True,
    )


def auth_client(user):
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    refresh = RefreshToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(refresh.access_token)}')
    return client


def make_notification(user, is_read=False, title='Test'):
    from apps.notifications.models import Notification
    return Notification.objects.create(
        user=user,
        type=Notification.EVENT_ORDER_PLACED,
        title=title,
        body='Test body',
        is_read=is_read,
    )


# ═══════════════════════════ List Notifications ═══════════════════════════

class TestNotificationList(TestCase):

    def test_authenticated_user_can_list_notifications(self):
        user = make_user()
        make_notification(user)
        client = auth_client(user)
        res = client.get('/api/v1/notifications/')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['success'])
        self.assertIn('unread_count', res.data)

    def test_unauthenticated_cannot_list_notifications(self):
        client = APIClient()
        res = client.get('/api/v1/notifications/')
        self.assertEqual(res.status_code, 401)

    def test_unread_filter_returns_only_unread(self):
        user = make_user()
        make_notification(user, is_read=False, title='Unread')
        make_notification(user, is_read=True, title='Read')
        client = auth_client(user)
        res = client.get('/api/v1/notifications/?unread=true')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data['data']), 1)

    def test_unread_count_is_correct(self):
        user = make_user()
        make_notification(user, is_read=False)
        make_notification(user, is_read=False)
        make_notification(user, is_read=True)
        client = auth_client(user)
        res = client.get('/api/v1/notifications/')
        self.assertEqual(res.data['unread_count'], 2)

    def test_user_only_sees_own_notifications(self):
        user1 = make_user()
        user2 = make_user()
        make_notification(user1)
        make_notification(user2)
        client = auth_client(user1)
        res = client.get('/api/v1/notifications/')
        self.assertEqual(len(res.data['data']), 1)


# ═══════════════════════════ Mark Read ═══════════════════════════

class TestMarkRead(TestCase):

    def test_mark_notification_as_read(self):
        user = make_user()
        notif = make_notification(user, is_read=False)
        client = auth_client(user)
        res = client.patch(f'/api/v1/notifications/{notif.id}/read/')
        self.assertEqual(res.status_code, 200)
        notif.refresh_from_db()
        self.assertTrue(notif.is_read)

    def test_cannot_mark_other_users_notification(self):
        user1 = make_user()
        user2 = make_user()
        notif = make_notification(user1)
        client = auth_client(user2)
        res = client.patch(f'/api/v1/notifications/{notif.id}/read/')
        self.assertEqual(res.status_code, 404)

    def test_mark_nonexistent_notification_returns_404(self):
        user = make_user()
        client = auth_client(user)
        res = client.patch('/api/v1/notifications/99999/read/')
        self.assertEqual(res.status_code, 404)


# ═══════════════════════════ Mark All Read ═══════════════════════════

class TestMarkAllRead(TestCase):

    def test_mark_all_read(self):
        from apps.notifications.models import Notification
        user = make_user()
        make_notification(user, is_read=False)
        make_notification(user, is_read=False)
        client = auth_client(user)
        res = client.post('/api/v1/notifications/read-all/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['data']['marked_read'], 2)
        self.assertEqual(
            Notification.objects.filter(user=user, is_read=False).count(), 0
        )

    def test_mark_all_read_unauthenticated_fails(self):
        client = APIClient()
        res = client.post('/api/v1/notifications/read-all/')
        self.assertEqual(res.status_code, 401)

    def test_mark_all_read_only_affects_own_notifications(self):
        from apps.notifications.models import Notification
        user1 = make_user()
        user2 = make_user()
        make_notification(user1, is_read=False)
        make_notification(user2, is_read=False)
        client = auth_client(user1)
        client.post('/api/v1/notifications/read-all/')
        self.assertEqual(
            Notification.objects.filter(user=user2, is_read=False).count(), 1
        )

