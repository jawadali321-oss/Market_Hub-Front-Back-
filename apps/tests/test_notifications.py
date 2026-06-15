"""
Production-grade Unit Tests — notifications app
Model: Notification
Covers: fields, defaults, all 13 event types, constraints,
        cascades, ordering, str, metadata JSON, mark-read flow
"""
import uuid
from django.test import TestCase
from django.utils import timezone


# ─────────────────────────── Helpers ───────────────────────────

def make_user(role='buyer'):
    from apps.users.models import CustomUser
    uid = uuid.uuid4().hex[:8]
    return CustomUser.objects.create_user(
        email=f'{role}_{uid}@test.com',
        password='StrongPass123!',
        role=role,
        is_active=True,
    )


def make_notification(user=None, event_type=None, title='Test', body='Body', **kwargs):
    from apps.notifications.models import Notification
    if user is None:
        user = make_user()
    if event_type is None:
        event_type = Notification.EVENT_ORDER_PLACED
    return Notification.objects.create(
        user=user,
        type=event_type,
        title=title,
        body=body,
        **kwargs,
    )


# ═══════════════════════════ Notification Fields ═══════════════════════════

class TestNotificationFields(TestCase):

    def setUp(self):
        self.user = make_user()

    def test_is_read_default_false(self):
        n = make_notification(user=self.user)
        self.assertFalse(n.is_read)

    def test_deep_link_blank_default(self):
        n = make_notification(user=self.user)
        self.assertEqual(n.deep_link, '')

    def test_metadata_default_empty_dict(self):
        n = make_notification(user=self.user)
        self.assertEqual(n.metadata, {})

    def test_created_at_set_on_create(self):
        before = timezone.now()
        n = make_notification(user=self.user)
        self.assertGreaterEqual(n.created_at, before)

    def test_metadata_stores_data(self):
        meta = {'order_id': 'abc-123', 'amount': '500.00'}
        n = make_notification(user=self.user, metadata=meta)
        n.refresh_from_db()
        self.assertEqual(n.metadata['order_id'], 'abc-123')

    def test_deep_link_stored(self):
        n = make_notification(user=self.user, deep_link='/orders/123')
        n.refresh_from_db()
        self.assertEqual(n.deep_link, '/orders/123')

    def test_mark_as_read(self):
        n = make_notification(user=self.user)
        n.is_read = True
        n.save()
        n.refresh_from_db()
        self.assertTrue(n.is_read)

    def test_body_stored(self):
        n = make_notification(user=self.user, body='Your order has been placed.')
        n.refresh_from_db()
        self.assertEqual(n.body, 'Your order has been placed.')

    def test_title_stored(self):
        n = make_notification(user=self.user, title='Order Confirmed')
        n.refresh_from_db()
        self.assertEqual(n.title, 'Order Confirmed')


# ═══════════════════════════ All 13 Event Types ═══════════════════════════

class TestNotificationEventTypes(TestCase):
    """Every event type constant must create successfully and store correctly."""

    def setUp(self):
        self.user = make_user()

    def _test_event(self, event_type):
        from apps.notifications.models import Notification
        n = Notification.objects.create(
            user=self.user, type=event_type,
            title=f'Title {event_type}', body='Body',
        )
        n.refresh_from_db()
        self.assertEqual(n.type, event_type)

    def test_event_order_placed(self):
        from apps.notifications.models import Notification
        self._test_event(Notification.EVENT_ORDER_PLACED)

    def test_event_order_confirmed(self):
        from apps.notifications.models import Notification
        self._test_event(Notification.EVENT_ORDER_CONFIRMED)

    def test_event_order_shipped(self):
        from apps.notifications.models import Notification
        self._test_event(Notification.EVENT_ORDER_SHIPPED)

    def test_event_order_delivered(self):
        from apps.notifications.models import Notification
        self._test_event(Notification.EVENT_ORDER_DELIVERED)

    def test_event_order_cancelled(self):
        from apps.notifications.models import Notification
        self._test_event(Notification.EVENT_ORDER_CANCELLED)

    def test_event_return_requested(self):
        from apps.notifications.models import Notification
        self._test_event(Notification.EVENT_RETURN_REQUESTED)

    def test_event_refund_processed(self):
        from apps.notifications.models import Notification
        self._test_event(Notification.EVENT_REFUND_PROCESSED)

    def test_event_low_stock_alert(self):
        from apps.notifications.models import Notification
        self._test_event(Notification.EVENT_LOW_STOCK_ALERT)

    def test_event_payout_processed(self):
        from apps.notifications.models import Notification
        self._test_event(Notification.EVENT_PAYOUT_PROCESSED)

    def test_event_kyc_approved(self):
        from apps.notifications.models import Notification
        self._test_event(Notification.EVENT_KYC_APPROVED)

    def test_event_kyc_rejected(self):
        from apps.notifications.models import Notification
        self._test_event(Notification.EVENT_KYC_REJECTED)

    def test_event_review_reply(self):
        from apps.notifications.models import Notification
        self._test_event(Notification.EVENT_REVIEW_REPLY)

    def test_event_promo_announcement(self):
        from apps.notifications.models import Notification
        self._test_event(Notification.EVENT_PROMO_ANNOUNCEMENT)

    def test_event_constants_total_count(self):
        """Exactly 13 event types defined."""
        from apps.notifications.models import Notification
        self.assertEqual(len(Notification.EVENT_CHOICES), 13)

    def test_all_event_choice_values_unique(self):
        from apps.notifications.models import Notification
        values = [v for v, _ in Notification.EVENT_CHOICES]
        self.assertEqual(len(values), len(set(values)))


# ═══════════════════════════ Notification Ordering ═══════════════════════════

class TestNotificationOrdering(TestCase):

    def test_ordering_newest_first(self):
        import time
        from apps.notifications.models import Notification
        user = make_user()
        n1 = make_notification(user=user, title='First')
        time.sleep(0.05)
        n2 = make_notification(user=user, title='Second')
        results = list(Notification.objects.filter(user=user))
        self.assertEqual(results[0].id, n2.id)
        self.assertEqual(results[1].id, n1.id)

    def test_unread_filter(self):
        user = make_user()
        make_notification(user=user, title='Read one', is_read=True)
        make_notification(user=user, title='Unread one', is_read=False)
        from apps.notifications.models import Notification
        unread = Notification.objects.filter(user=user, is_read=False)
        self.assertEqual(unread.count(), 1)

    def test_mark_all_read(self):
        from apps.notifications.models import Notification
        user = make_user()
        for i in range(3):
            make_notification(user=user, title=f'Notif {i}')
        Notification.objects.filter(user=user).update(is_read=True)
        unread = Notification.objects.filter(user=user, is_read=False).count()
        self.assertEqual(unread, 0)


# ═══════════════════════════ Notification Str ═══════════════════════════

class TestNotificationStr(TestCase):

    def test_str_contains_type_title_email(self):
        from apps.notifications.models import Notification
        user = make_user()
        n = Notification.objects.create(
            user=user,
            type=Notification.EVENT_ORDER_PLACED,
            title='Your order is placed',
            body='Details here',
        )
        s = str(n)
        self.assertIn(Notification.EVENT_ORDER_PLACED, s)
        self.assertIn('Your order is placed', s)
        self.assertIn(user.email, s)


# ═══════════════════════════ Notification Cascades ═══════════════════════════

class TestNotificationCascades(TestCase):

    def test_deleting_user_deletes_notifications(self):
        from apps.notifications.models import Notification
        user = make_user()
        make_notification(user=user)
        make_notification(user=user)
        user_id = user.id
        user.delete()
        self.assertEqual(Notification.objects.filter(user_id=user_id).count(), 0)

    def test_multiple_notifications_deleted_with_user(self):
        from apps.notifications.models import Notification
        user = make_user()
        for i in range(5):
            make_notification(user=user, title=f'Notif {i}')
        user_id = user.id
        user.delete()
        self.assertEqual(Notification.objects.filter(user_id=user_id).count(), 0)


# ═══════════════════════════ Notification Business Logic ═══════════════════════════

class TestNotificationBusinessLogic(TestCase):

    def test_each_user_sees_only_own_notifications(self):
        from apps.notifications.models import Notification
        u1 = make_user()
        u2 = make_user()
        make_notification(user=u1, title='For u1')
        make_notification(user=u2, title='For u2')
        u1_notifs = Notification.objects.filter(user=u1)
        self.assertEqual(u1_notifs.count(), 1)
        self.assertEqual(u1_notifs.first().title, 'For u1')

    def test_metadata_complex_nested_json(self):
        from apps.notifications.models import Notification
        user = make_user()
        meta = {
            'order': {'id': 'uuid-123', 'items': [{'sku': 'A1', 'qty': 2}]},
            'amount': 500,
        }
        n = Notification.objects.create(
            user=user, type=Notification.EVENT_ORDER_PLACED,
            title='Order', body='Body', metadata=meta,
        )
        n.refresh_from_db()
        self.assertEqual(n.metadata['order']['id'], 'uuid-123')
        self.assertEqual(n.metadata['order']['items'][0]['qty'], 2)

