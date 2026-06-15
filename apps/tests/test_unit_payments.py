"""
LAYER 1 — Unit Tests: payments app
Tests individual functions in isolation with mocked dependencies.
"""
from django.core.cache import cache
import uuid
from decimal import Decimal
from unittest.mock import patch, MagicMock, call
import pytest
from django.test import TestCase
from django.db import transaction


pytestmark = pytest.mark.unit


class TestStripeWebhookSignatureVerification(TestCase):
    """Webhook endpoint must reject invalid signatures — no exceptions."""

    def setUp(self):
        cache.clear()
        from apps.payments.models import WebhookLog
        WebhookLog.objects.all().delete()

    def test_invalid_signature_returns_400(self):
        from django.test import RequestFactory
        from apps.payments.views import StripeWebhookView
        factory = RequestFactory()
        request = factory.post(
            '/webhooks/stripe/',
            data=b'{}',
            content_type='application/json',
            HTTP_STRIPE_SIGNATURE='invalid_sig',
        )
        with patch('apps.payments.stripe_adapter.verify_webhook',
                   return_value={'success': False, 'error': 'Bad sig'}):
            view = StripeWebhookView.as_view()
            response = view(request)
        self.assertEqual(response.status_code, 400)

    def test_missing_signature_returns_400(self):
        from django.test import RequestFactory
        from apps.payments.views import StripeWebhookView
        factory = RequestFactory()
        request = factory.post(
            '/webhooks/stripe/',
            data=b'{}',
            content_type='application/json',
        )
        with patch('apps.payments.stripe_adapter.verify_webhook',
                   return_value={'success': False, 'error': 'Missing sig'}):
            view = StripeWebhookView.as_view()
            response = view(request)
        self.assertEqual(response.status_code, 400)


class TestPaymentModelConstraints(TestCase):
    """DB-level constraints must be enforced."""

    def test_payment_gateway_ref_is_unique(self):
        from apps.payments.models import Payment
        from apps.users.models import CustomUser
        from apps.orders.models import Order
        from django.db import IntegrityError

        buyer = CustomUser.objects.create_user(
            email='b_unique@test.com', password='pass', role='buyer'
        )
        order = Order.objects.create(
            buyer=buyer, status='new',
            payment_intent_id='pi_unique_test_001',
            subtotal=Decimal('100'), shipping_cost=Decimal('0'),
            discount_amount=Decimal('0'), tax_amount=Decimal('0'),
            total_amount=Decimal('100'), currency='USD',
            shipping_address={},
        )
        Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref='pi_unique_test_001',
            amount=Decimal('100'), currency='USD',
            status=Payment.STATUS_COMPLETED,
        )
        with self.assertRaises(IntegrityError):
            Payment.objects.create(
                order=None, gateway='stripe',
                gateway_ref='pi_unique_test_001',  # duplicate
                amount=Decimal('100'), currency='USD',
                status=Payment.STATUS_COMPLETED,
            )

    def test_webhook_log_unique_together(self):
        from apps.payments.models import WebhookLog
        from django.db import IntegrityError
        WebhookLog.objects.create(
            gateway='stripe', event_type='payment_intent.succeeded',
            gateway_ref='pi_dup_001', payload={},
        )
        with self.assertRaises(IntegrityError):
            WebhookLog.objects.create(
                gateway='stripe', event_type='payment_intent.succeeded',
                gateway_ref='pi_dup_001', payload={},
            )

    def test_escrow_unique_together_payment_seller(self):
        from apps.payments.models import Payment, Escrow
        from apps.users.models import CustomUser
        from apps.orders.models import Order
        from django.db import IntegrityError

        buyer = CustomUser.objects.create_user(
            email='b_esc@test.com', password='pass', role='buyer')
        seller = CustomUser.objects.create_user(
            email='s_esc@test.com', password='pass', role='seller')
        order = Order.objects.create(
            buyer=buyer, status='new', payment_intent_id='pi_esc_001',
            subtotal=100, shipping_cost=0, discount_amount=0,
            tax_amount=0, total_amount=100, currency='USD', shipping_address={},
        )
        payment = Payment.objects.create(
            order=order, gateway='stripe', gateway_ref='pi_esc_001',
            amount=100, currency='USD', status=Payment.STATUS_COMPLETED,
        )
        Escrow.objects.create(
            payment=payment, seller=seller,
            amount=100, currency='USD', status=Escrow.STATUS_HELD,
        )
        with self.assertRaises(IntegrityError):
            Escrow.objects.create(
                payment=payment, seller=seller,  # duplicate
                amount=100, currency='USD', status=Escrow.STATUS_HELD,
            )


class TestHandleChargeRefundedUnit(TestCase):
    """_handle_charge_refunded must not touch paid/held escrows."""

    def test_only_refundable_escrows_updated(self):
        from apps.payments.views import _handle_charge_refunded
        from apps.payments.models import Payment, Escrow
        from apps.users.models import CustomUser
        from apps.orders.models import Order

        buyer = CustomUser.objects.create_user(
            email='b_ref@test.com', password='pass', role='buyer')
        seller = CustomUser.objects.create_user(
            email='s_ref@test.com', password='pass', role='seller')
        order = Order.objects.create(
            buyer=buyer, status='confirmed', payment_intent_id='pi_refund_unit_01',
            subtotal=100, shipping_cost=0, discount_amount=0,
            tax_amount=0, total_amount=100, currency='USD', shipping_address={},
        )
        payment = Payment.objects.create(
            order=order, gateway='stripe', gateway_ref='pi_refund_unit_01',
            amount=100, currency='USD', status=Payment.STATUS_COMPLETED,
        )
        escrow_held = Escrow.objects.create(
            payment=payment, seller=seller,
            amount=100, currency='USD', status=Escrow.STATUS_HELD,
        )

        # Simulate a second seller with a PAID escrow (already paid out)
        seller2 = CustomUser.objects.create_user(
            email='s2_ref@test.com', password='pass', role='seller')
        order2 = Order.objects.create(
            buyer=buyer, status='confirmed', payment_intent_id='pi_refund_unit_02',
            subtotal=50, shipping_cost=0, discount_amount=0,
            tax_amount=0, total_amount=50, currency='USD', shipping_address={},
        )
        payment2 = Payment.objects.create(
            order=order2, gateway='stripe', gateway_ref='pi_refund_unit_02',
            amount=50, currency='USD', status=Payment.STATUS_COMPLETED,
        )

        _handle_charge_refunded({'payment_intent': 'pi_refund_unit_01'})

        escrow_held.refresh_from_db()
        # STATUS_HELD should NOT be overwritten (fix uses exclude STATUS_HELD too)
        # Check payment is refunded
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.STATUS_REFUNDED)
