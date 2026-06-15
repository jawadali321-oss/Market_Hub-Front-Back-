"""
Part 2 Coverage Tests:
- apps/notifications/services.py
- apps/notifications/tasks.py
- apps/notifications/fcm_service.py
- apps/notifications/email_service.py
"""
import uuid
from unittest.mock import patch, MagicMock

from django.test import TestCase


def make_user(role='buyer', is_verified=True, is_active=True, **kwargs):
    from apps.users.models import CustomUser
    email = kwargs.pop('email', f'{role}_{uuid.uuid4().hex[:8]}@test.com')
    user = CustomUser.objects.create_user(
        email=email, password='StrongPass123!', role=role, **kwargs,
    )
    user.is_verified = is_verified
    user.is_active = is_active
    user.save(update_fields=['is_verified', 'is_active'])
    return user


def make_notification(user, event_type='ORDER_PLACED', **kwargs):
    from apps.notifications.models import Notification
    return Notification.objects.create(
        user=user,
        type=event_type,
        title=kwargs.get('title', 'Test Title'),
        body=kwargs.get('body', 'Test body'),
        deep_link=kwargs.get('deep_link', ''),
        metadata=kwargs.get('metadata', {}),
    )


# ──────────────────────────────────────────────
# apps/notifications/services.py
# ──────────────────────────────────────────────

class TestSendNotificationService(TestCase):

    def test_known_event_creates_notification(self):
        from apps.notifications.services import send_notification
        user = make_user()
        from apps.notifications.models import Notification
        with patch('apps.notifications.tasks.deliver_notification.delay'):
            send_notification(str(user.id), 'ORDER_PLACED', {'order_id': '42'})
        notif = Notification.objects.filter(user=user, type='ORDER_PLACED').first()
        self.assertIsNotNone(notif)
        self.assertIn('42', notif.body)
        self.assertEqual(notif.title, 'Order Placed')

    def test_known_event_dispatches_celery_task(self):
        from apps.notifications.services import send_notification
        user = make_user()
        with patch('apps.notifications.tasks.deliver_notification.delay') as mock_delay:
            send_notification(str(user.id), 'ORDER_PLACED', {'order_id': '99'})
            mock_delay.assert_called_once()

    def test_unknown_event_creates_notification(self):
        from apps.notifications.services import send_notification
        from apps.notifications.models import Notification
        user = make_user()
        with patch('apps.notifications.tasks.deliver_notification.delay'):
            send_notification(str(user.id), 'CUSTOM_EVENT', {'key': 'val'})
        notif = Notification.objects.filter(user=user, type='CUSTOM_EVENT').first()
        self.assertIsNotNone(notif)

    def test_missing_context_key_still_creates_notification(self):
        from apps.notifications.services import send_notification
        from apps.notifications.models import Notification
        user = make_user()
        # ORDER_SHIPPED needs tracking_number which is missing
        with patch('apps.notifications.tasks.deliver_notification.delay'):
            send_notification(str(user.id), 'ORDER_SHIPPED', {'order_id': '10'})
        notif = Notification.objects.filter(user=user, type='ORDER_SHIPPED').first()
        self.assertIsNotNone(notif)

    def test_order_confirmed_no_email_template(self):
        from apps.notifications.services import send_notification, EVENT_CONFIG
        self.assertIsNone(EVENT_CONFIG['ORDER_CONFIRMED']['email_tpl'])

    def test_kyc_approved_event(self):
        from apps.notifications.services import send_notification
        from apps.notifications.models import Notification
        user = make_user(role='seller')
        with patch('apps.notifications.tasks.deliver_notification.delay'):
            send_notification(str(user.id), 'KYC_APPROVED', {})
        notif = Notification.objects.filter(user=user, type='KYC_APPROVED').first()
        self.assertIsNotNone(notif)
        self.assertEqual(notif.title, 'KYC Approved')

    def test_kyc_rejected_event_with_reason(self):
        from apps.notifications.services import send_notification
        from apps.notifications.models import Notification
        user = make_user(role='seller')
        with patch('apps.notifications.tasks.deliver_notification.delay'):
            send_notification(str(user.id), 'KYC_REJECTED', {'reason': 'Bad doc'})
        notif = Notification.objects.filter(user=user, type='KYC_REJECTED').first()
        self.assertIn('Bad doc', notif.body)

    def test_low_stock_alert_event(self):
        from apps.notifications.services import send_notification
        from apps.notifications.models import Notification
        user = make_user(role='seller')
        with patch('apps.notifications.tasks.deliver_notification.delay'):
            send_notification(str(user.id), 'LOW_STOCK_ALERT', {
                'product_title': 'Widget', 'stock': 2
            })
        notif = Notification.objects.filter(user=user, type='LOW_STOCK_ALERT').first()
        self.assertIn('Widget', notif.body)

    def test_payout_processed_event(self):
        from apps.notifications.services import send_notification
        from apps.notifications.models import Notification
        user = make_user(role='seller')
        with patch('apps.notifications.tasks.deliver_notification.delay'):
            send_notification(str(user.id), 'PAYOUT_PROCESSED', {
                'amount': '500', 'currency': 'USD'
            })
        notif = Notification.objects.filter(user=user, type='PAYOUT_PROCESSED').first()
        self.assertIn('500', notif.body)

    def test_promo_announcement_event(self):
        from apps.notifications.services import send_notification
        from apps.notifications.models import Notification
        user = make_user()
        with patch('apps.notifications.tasks.deliver_notification.delay'):
            send_notification(str(user.id), 'PROMO_ANNOUNCEMENT', {
                'promo_message': '50% off today!'
            })
        notif = Notification.objects.filter(user=user, type='PROMO_ANNOUNCEMENT').first()
        self.assertIn('50% off', notif.body)

    def test_exception_during_create_is_swallowed(self):
        from apps.notifications.services import send_notification
        user = make_user()
        with patch('apps.notifications.services.Notification.objects.create',
                   side_effect=Exception('DB error')):
            # should not raise
            send_notification(str(user.id), 'ORDER_PLACED', {'order_id': '1'})

    def test_deep_link_formatted_correctly(self):
        from apps.notifications.services import send_notification
        from apps.notifications.models import Notification
        user = make_user()
        with patch('apps.notifications.tasks.deliver_notification.delay'):
            send_notification(str(user.id), 'ORDER_PLACED', {'order_id': '77'})
        notif = Notification.objects.filter(user=user, type='ORDER_PLACED').first()
        self.assertIn('77', notif.deep_link)

    def test_review_reply_event(self):
        from apps.notifications.services import send_notification
        from apps.notifications.models import Notification
        user = make_user()
        with patch('apps.notifications.tasks.deliver_notification.delay'):
            send_notification(str(user.id), 'REVIEW_REPLY', {
                'product_title': 'Laptop', 'product_id': '5'
            })
        notif = Notification.objects.filter(user=user, type='REVIEW_REPLY').first()
        self.assertIn('Laptop', notif.body)


# ──────────────────────────────────────────────
# apps/notifications/tasks.py
# ──────────────────────────────────────────────

class TestDeliverNotificationTask(TestCase):

    def test_deliver_with_push_and_email(self):
        from apps.notifications.tasks import deliver_notification
        user = make_user()
        notif = make_notification(user, 'ORDER_PLACED', metadata={'order_id': '1'})
        from apps.users.models import UserDevice
        UserDevice.objects.create(
            user=user, fcm_token='test-token-abc', is_active=True
        )
        with patch('apps.notifications.fcm_service.send_push') as mock_push, \
             patch('apps.notifications.email_service.send_email') as mock_email:
            deliver_notification.run(str(notif.id), 'order_placed')
            mock_push.assert_called_once()
            call_kwargs = mock_push.call_args[1]
            self.assertIn('test-token-abc', call_kwargs['tokens'])
            mock_email.assert_called_once()

    def test_deliver_no_tokens_skips_push(self):
        from apps.notifications.tasks import deliver_notification
        user = make_user()
        notif = make_notification(user, 'ORDER_PLACED')
        with patch('apps.notifications.fcm_service.send_push') as mock_push, \
             patch('apps.notifications.email_service.send_email'):
            deliver_notification.run(str(notif.id), None)
            mock_push.assert_not_called()

    def test_deliver_no_email_template_skips_email(self):
        from apps.notifications.tasks import deliver_notification
        user = make_user()
        notif = make_notification(user, 'ORDER_CONFIRMED')
        with patch('apps.notifications.fcm_service.send_push'), \
             patch('apps.notifications.email_service.send_email') as mock_email:
            deliver_notification.run(str(notif.id), None)
            mock_email.assert_not_called()

    def test_deliver_notification_not_found_retries(self):
        from apps.notifications.tasks import deliver_notification
        from celery.exceptions import Retry
        fake_id = str(uuid.uuid4())
        with self.assertRaises(Exception):
            deliver_notification.run(fake_id, None)

    def test_deliver_push_called_with_correct_args(self):
        from apps.notifications.tasks import deliver_notification
        user = make_user()
        notif = make_notification(user, 'ORDER_SHIPPED',
                                  title='Shipped!', body='Your order shipped',
                                  deep_link='markethub://orders/1/track')
        from apps.users.models import UserDevice
        UserDevice.objects.create(user=user, fcm_token='token-xyz', is_active=True)
        with patch('apps.notifications.fcm_service.send_push') as mock_push, \
             patch('apps.notifications.email_service.send_email'):
            deliver_notification.run(str(notif.id), None)
            args = mock_push.call_args[1]
            self.assertEqual(args['title'], 'Shipped!')
            self.assertEqual(args['body'], 'Your order shipped')
            self.assertIn('deep_link', args['data'])

    def test_deliver_inactive_devices_excluded(self):
        from apps.notifications.tasks import deliver_notification
        user = make_user()
        notif = make_notification(user, 'ORDER_PLACED')
        from apps.users.models import UserDevice
        UserDevice.objects.create(user=user, fcm_token='inactive-token', is_active=False)
        with patch('apps.notifications.fcm_service.send_push') as mock_push, \
             patch('apps.notifications.email_service.send_email'):
            deliver_notification.run(str(notif.id), None)
            mock_push.assert_not_called()


# ──────────────────────────────────────────────
# apps/notifications/fcm_service.py
# ──────────────────────────────────────────────

class TestFCMService(TestCase):

    def setUp(self):
        import apps.notifications.fcm_service as fcm_module
        fcm_module._app_initialized = False

    def test_send_push_empty_tokens_returns_true(self):
        from apps.notifications.fcm_service import send_push
        result = send_push(tokens=[], title='Test', body='Body')
        self.assertTrue(result)

    def test_send_push_firebase_not_initialized_returns_false(self):
        from apps.notifications.fcm_service import send_push
        import apps.notifications.fcm_service as fcm_module
        fcm_module._app_initialized = False
        with patch('apps.notifications.fcm_service.settings') as ms:
            ms.FIREBASE_SERVICE_ACCOUNT_JSON = ''
            result = send_push(tokens=['token1'], title='Hi', body='Body')
        self.assertFalse(result)

    def test_send_push_firebase_initialized_sends_multicast(self):
        from apps.notifications.fcm_service import send_push
        import apps.notifications.fcm_service as fcm_module
        fcm_module._app_initialized = True
        mock_response = MagicMock()
        mock_response.success_count = 1
        mock_response.failure_count = 0
        with patch.dict('sys.modules', {
            'firebase_admin': MagicMock(),
            'firebase_admin.messaging': MagicMock(),
        }):
            import firebase_admin.messaging as fake_msg
            fake_msg.send_multicast = MagicMock(return_value=mock_response)
            fake_msg.MulticastMessage = MagicMock()
            fake_msg.Notification = MagicMock()
            result = send_push(
                tokens=['token1', 'token2'],
                title='Alert',
                body='Hello',
                data={'deep_link': 'markethub://home'}
            )
        self.assertTrue(result)

    def test_send_push_exception_returns_false(self):
        from apps.notifications.fcm_service import send_push
        import apps.notifications.fcm_service as fcm_module
        fcm_module._app_initialized = True
        with patch.dict('sys.modules', {
            'firebase_admin': MagicMock(),
            'firebase_admin.messaging': MagicMock(),
        }):
            import firebase_admin.messaging as fake_msg
            fake_msg.send_multicast = MagicMock(side_effect=Exception('FCM error'))
            fake_msg.MulticastMessage = MagicMock()
            fake_msg.Notification = MagicMock()
            result = send_push(tokens=['token1'], title='Test', body='Body')
        self.assertFalse(result)

    def test_get_app_skips_if_already_initialized(self):
        import apps.notifications.fcm_service as fcm_module
        fcm_module._app_initialized = True
        # Should return immediately without doing anything
        fcm_module._get_app()
        self.assertTrue(fcm_module._app_initialized)

    def test_get_app_handles_bad_json(self):
        import apps.notifications.fcm_service as fcm_module
        fcm_module._app_initialized = False
        with patch('apps.notifications.fcm_service.settings') as ms:
            ms.FIREBASE_SERVICE_ACCOUNT_JSON = 'not-valid-json'
            fcm_module._get_app()
        self.assertFalse(fcm_module._app_initialized)


# ──────────────────────────────────────────────
# apps/notifications/email_service.py
# ──────────────────────────────────────────────

class TestEmailService(TestCase):

    def test_send_email_with_template(self):
        from apps.notifications.email_service import send_email
        mock_sg = MagicMock()
        mock_sg.send.return_value = MagicMock(status_code=202)
        with patch('apps.notifications.email_service.settings') as ms, \
             patch('sendgrid.SendGridAPIClient', return_value=mock_sg) as mock_client:
            ms.SENDGRID_API_KEY = 'test-key'
            ms.SENDGRID_FROM_EMAIL = 'no-reply@markethub.com'
            result = send_email(
                to_email='buyer@test.com',
                subject='Order Placed',
                body='Your order is placed',
                template_key='order_placed',
                template_data={'order_id': '123'}
            )
        self.assertTrue(result)

    def test_send_email_without_template(self):
        from apps.notifications.email_service import send_email
        mock_sg = MagicMock()
        mock_sg.send.return_value = MagicMock(status_code=200)
        with patch('apps.notifications.email_service.settings') as ms, \
             patch('sendgrid.SendGridAPIClient', return_value=mock_sg):
            ms.SENDGRID_API_KEY = 'test-key'
            ms.SENDGRID_FROM_EMAIL = 'no-reply@markethub.com'
            result = send_email(
                to_email='buyer@test.com',
                subject='Hello',
                body='Plain text body',
            )
        self.assertTrue(result)

    def test_send_email_unknown_template_falls_back_to_plain(self):
        from apps.notifications.email_service import send_email
        mock_sg = MagicMock()
        mock_sg.send.return_value = MagicMock(status_code=202)
        with patch('apps.notifications.email_service.settings') as ms, \
             patch('sendgrid.SendGridAPIClient', return_value=mock_sg):
            ms.SENDGRID_API_KEY = 'test-key'
            ms.SENDGRID_FROM_EMAIL = 'no-reply@markethub.com'
            result = send_email(
                to_email='buyer@test.com',
                subject='Custom',
                body='Body text',
                template_key='nonexistent_template',
            )
        self.assertTrue(result)

    def test_send_email_sendgrid_exception_returns_false(self):
        from apps.notifications.email_service import send_email
        with patch('apps.notifications.email_service.settings') as ms, \
             patch('sendgrid.SendGridAPIClient', side_effect=Exception('SendGrid down')):
            ms.SENDGRID_API_KEY = 'test-key'
            ms.SENDGRID_FROM_EMAIL = 'no-reply@markethub.com'
            result = send_email(
                to_email='buyer@test.com',
                subject='Test',
                body='Body',
            )
        self.assertFalse(result)

    def test_send_email_template_with_no_data(self):
        from apps.notifications.email_service import send_email
        mock_sg = MagicMock()
        mock_sg.send.return_value = MagicMock(status_code=202)
        with patch('apps.notifications.email_service.settings') as ms, \
             patch('sendgrid.SendGridAPIClient', return_value=mock_sg):
            ms.SENDGRID_API_KEY = 'test-key'
            ms.SENDGRID_FROM_EMAIL = 'no-reply@markethub.com'
            result = send_email(
                to_email='buyer@test.com',
                subject='KYC',
                body='Approved',
                template_key='kyc_approved',
                template_data=None,
            )
        self.assertTrue(result)

    def test_send_invoice_email(self):
        from apps.notifications.email_service import send_invoice_email
        mock_order = MagicMock()
        mock_order.buyer.email = 'buyer@test.com'
        mock_order.id = uuid.uuid4()
        mock_order.total_amount = '250.00'
        mock_order.currency = 'USD'
        mock_invoice = MagicMock()
        mock_invoice.invoice_number = 'INV-001'
        mock_invoice.pdf_url = 'https://s3.example.com/inv.pdf'
        mock_sg = MagicMock()
        mock_sg.send.return_value = MagicMock(status_code=202)
        with patch('apps.notifications.email_service.settings') as ms, \
             patch('sendgrid.SendGridAPIClient', return_value=mock_sg):
            ms.SENDGRID_API_KEY = 'test-key'
            ms.SENDGRID_FROM_EMAIL = 'no-reply@markethub.com'
            result = send_invoice_email(mock_order, mock_invoice)
        self.assertTrue(result)

    def test_all_templates_defined(self):
        from apps.notifications.email_service import TEMPLATES
        expected = [
            'order_placed', 'order_shipped', 'order_delivered',
            'order_cancelled', 'refund_processed', 'kyc_approved',
            'kyc_rejected', 'payout_processed', 'invoice'
        ]
        for key in expected:
            self.assertIn(key, TEMPLATES)
