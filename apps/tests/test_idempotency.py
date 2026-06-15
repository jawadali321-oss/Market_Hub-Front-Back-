"""
LAYER 2 — Idempotency Tests
Same webhook processed twice → no duplicate DB records.
Real production protection against Stripe/PayPal retries.
"""
import uuid
import json
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.test import TestCase, RequestFactory
from django.utils import timezone


pytestmark = pytest.mark.integration


class TestWebhookIdempotency(TestCase):

    def _make_order(self):
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem

        uid = uuid.uuid4().hex[:8]
        buyer = CustomUser.objects.create_user(
            email=f'b_idem_{uid}@test.com', password='pass',
            role='buyer', is_active=True)
        seller = CustomUser.objects.create_user(
            email=f's_idem_{uid}@test.com', password='pass', role='seller')
        # Category auto-generates slug; Product has no slug/sku
        cat = Category.objects.create(name=f'CI{uid}')
        product = Product.objects.create(
            seller=seller, category=cat, title='Idem P',
            description='', price=Decimal('100'), stock=10)
        pi_id = f'pi_idem_{uid}'
        order = Order.objects.create(
            buyer=buyer, status='new', payment_intent_id=pi_id,
            subtotal=100, shipping_cost=0, discount_amount=0,
            tax_amount=0, total_amount=100, currency='USD', shipping_address={},
        )
        # OrderItem: seller_id= (UUID field) not seller= (FK)
        OrderItem.objects.create(
            order=order, product=product, seller_id=seller.id,
            quantity=1, unit_price=Decimal('100'),
            product_snapshot={'title': 'Idem P'},
        )
        return order, pi_id, seller

    def _build_event(self, pi_id):
        return {
            'id': f'evt_idem_{pi_id}',
            'type': 'payment_intent.succeeded',
            'data': {'object': {'id': pi_id, 'amount': 10000, 'currency': 'usd'}},
        }

    @patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF')
    @patch('apps.payments.invoice_generator.upload_invoice_to_s3', return_value='https://s3.fake/x.pdf')
    @patch('apps.notifications.email_service.send_invoice_email', return_value=True)
    @patch('apps.notifications.services.send_notification')
    def test_duplicate_stripe_webhook_creates_one_payment(
        self, mock_notif, mock_email, mock_s3, mock_pdf
    ):
        from apps.payments.views import StripeWebhookView
        from apps.payments.models import Payment, WebhookLog

        order, pi_id, seller = self._make_order()
        event = self._build_event(pi_id)
        body = json.dumps(event).encode()

        factory = RequestFactory()

        def _process_webhook():
            request = factory.post(
                '/webhooks/stripe/', data=body,
                content_type='application/json',
                HTTP_STRIPE_SIGNATURE='valid_sig',
            )
            with patch('apps.payments.views.stripe_verify',
                       return_value={'success': True, 'event': event}):
                view = StripeWebhookView.as_view()
                return view(request)

        r1 = _process_webhook()
        r2 = _process_webhook()  # duplicate

        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)

        # Exactly 1 Payment must exist
        payment_count = Payment.objects.filter(gateway_ref=pi_id).count()
        self.assertEqual(payment_count, 1, 'Duplicate webhook must not create duplicate Payment')

        # WebhookLog must be processed=True
        log = WebhookLog.objects.get(
            gateway='stripe', event_type='payment_intent.succeeded', gateway_ref=pi_id
        )
        self.assertTrue(log.processed)

    @patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF')
    @patch('apps.payments.invoice_generator.upload_invoice_to_s3', return_value='https://s3.fake/x.pdf')
    @patch('apps.notifications.email_service.send_invoice_email', return_value=True)
    @patch('apps.notifications.services.send_notification')
    def test_duplicate_stripe_webhook_creates_one_escrow(
        self, mock_notif, mock_email, mock_s3, mock_pdf
    ):
        from apps.payments.views import StripeWebhookView
        from apps.payments.models import Escrow

        order, pi_id, seller = self._make_order()
        event = self._build_event(pi_id)
        body = json.dumps(event).encode()
        factory = RequestFactory()

        def _process():
            request = factory.post(
                '/webhooks/stripe/', data=body,
                content_type='application/json',
                HTTP_STRIPE_SIGNATURE='valid_sig',
            )
            with patch('apps.payments.views.stripe_verify',
                       return_value={'success': True, 'event': event}):
                return StripeWebhookView.as_view()(request)

        _process()
        _process()

        escrow_count = Escrow.objects.filter(seller=seller).count()
        self.assertEqual(escrow_count, 1, 'Duplicate webhook must not create duplicate Escrow')

    @patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF')
    @patch('apps.payments.invoice_generator.upload_invoice_to_s3', return_value='https://s3.fake/x.pdf')
    @patch('apps.notifications.email_service.send_invoice_email', return_value=True)
    @patch('apps.notifications.services.send_notification')
    def test_duplicate_stripe_webhook_increments_coupon_once(
        self, mock_notif, mock_email, mock_s3, mock_pdf
    ):
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem, Coupon
        from apps.payments.views import StripeWebhookView

        uid = uuid.uuid4().hex[:8]
        # Coupon: discount_type='percent' (not 'percentage'), expiry_date (not valid_until)
        coupon = Coupon.objects.create(
            code=f'IDEM{uid}', discount_type='percent',
            discount_value=Decimal('10'), max_uses=100, used_count=0,
            is_active=True,
            expiry_date=timezone.now() + timezone.timedelta(days=30),
        )
        buyer = CustomUser.objects.create_user(
            email=f'b_ci_{uid}@test.com', password='pass', role='buyer', is_active=True)
        seller = CustomUser.objects.create_user(
            email=f's_ci_{uid}@test.com', password='pass', role='seller')
        # Category auto-generates slug; Product has no slug/sku
        cat = Category.objects.create(name=f'CC{uid}')
        product = Product.objects.create(
            seller=seller, category=cat, title='CP',
            description='', price=100, stock=10)
        pi_id = f'pi_ci_{uid}'
        order = Order.objects.create(
            buyer=buyer, status='new', payment_intent_id=pi_id,
            coupon=coupon,
            subtotal=100, shipping_cost=0, discount_amount=10,
            tax_amount=0, total_amount=90, currency='USD', shipping_address={},
        )
        # OrderItem: seller_id= not seller=
        OrderItem.objects.create(
            order=order, product=product, seller_id=seller.id,
            quantity=1, unit_price=100,
            product_snapshot={'title': 'CP'},
        )

        event = self._build_event(pi_id)
        body = json.dumps(event).encode()
        factory = RequestFactory()

        def _process():
            request = factory.post(
                '/webhooks/stripe/', data=body,
                content_type='application/json',
                HTTP_STRIPE_SIGNATURE='ok',
            )
            with patch('apps.payments.views.stripe_verify',
                       return_value={'success': True, 'event': event}):
                return StripeWebhookView.as_view()(request)

        _process()
        _process()

        coupon.refresh_from_db()
        self.assertEqual(coupon.used_count, 1,
                         'Coupon must only be incremented once despite duplicate webhook')
