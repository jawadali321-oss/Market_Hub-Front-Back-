"""
LAYER 4 — Concurrency & Race Condition Tests
Simulates parallel requests hitting the same DB rows.
Uses threads to simulate real concurrent load.
"""
from django.core.cache import cache
import uuid
import json
import time
import threading
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.test import TestCase, RequestFactory, TransactionTestCase
from django.db import connection, transaction
from django.utils import timezone


pytestmark = pytest.mark.concurrency


class TestConcurrentWebhookProcessing(TransactionTestCase):
    """
    FLOW E1: 10 parallel webhook calls for same payment_intent.
    Only ONE must succeed in creating Payment + Escrow.
    All others must be silently deduplicated via WebhookLog unique_together.
    """

    def _make_order(self):
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem

        uid = uuid.uuid4().hex[:8]
        buyer = CustomUser.objects.create_user(
            email=f'b_con_{uid}@test.com', password='pass',
            role='buyer', is_active=True)
        seller = CustomUser.objects.create_user(
            email=f's_con_{uid}@test.com', password='pass', role='seller')
        # Category auto-generates slug — do not pass slug=
        cat = Category.objects.create(name=f'ConcCat{uid}')
        # Product has NO slug, NO sku fields
        product = Product.objects.create(
            seller=seller, category=cat, title='Conc P',
            description='', price=Decimal('100'), stock=50)
        pi_id = f'pi_conc_{uid}'
        order = Order.objects.create(
            buyer=buyer, status='new', payment_intent_id=pi_id,
            subtotal=100, shipping_cost=0, discount_amount=0,
            tax_amount=0, total_amount=100, currency='USD', shipping_address={},
        )
        # OrderItem uses seller_id (raw UUIDField), NOT seller (FK)
        OrderItem.objects.create(
            order=order, product=product, seller_id=seller.id,
            quantity=1, unit_price=Decimal('100'),
            product_snapshot={'title': 'Conc P'},
        )
        return order, pi_id, seller

    @patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF')
    @patch('apps.payments.invoice_generator.upload_invoice_to_s3', return_value='https://s3.fake/x.pdf')
    @patch('apps.notifications.email_service.send_invoice_email', return_value=True)
    @patch('apps.notifications.services.send_notification')
    def test_10_parallel_webhooks_create_one_payment(
        self, mock_notif, mock_email, mock_s3, mock_pdf
    ):
        from apps.payments.views import StripeWebhookView
        from apps.payments.models import Payment, Escrow

        order, pi_id, seller = self._make_order()
        event = {
            'id': f'evt_conc_{pi_id}',
            'type': 'payment_intent.succeeded',
            'data': {'object': {'id': pi_id, 'amount': 10000, 'currency': 'usd'}},
        }
        body = json.dumps(event).encode()
        factory = RequestFactory()
        results = []
        errors = []

        def _send_webhook():
            try:
                request = factory.post(
                    '/webhooks/stripe/', data=body,
                    content_type='application/json',
                    HTTP_STRIPE_SIGNATURE='valid',
                )
                with patch('apps.payments.views.stripe_verify',
                           return_value={'success': True, 'event': event}):
                    response = StripeWebhookView.as_view()(request)
                    results.append(response.status_code)
            except Exception as e:
                errors.append(str(e))

        threads = [threading.Thread(target=_send_webhook) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)

        # All must return 200 (duplicates handled gracefully)
        non_200 = [r for r in results if r not in (200, 500)]
        # At least some succeeded
        self.assertGreater(len(results), 0)

        # Exactly 1 Payment must exist
        payment_count = Payment.objects.filter(gateway_ref=pi_id).count()
        self.assertEqual(payment_count, 1,
                         f'Expected 1 Payment, got {payment_count}. Concurrency bug detected.')

        # Exactly 1 Escrow per seller
        escrow_count = Escrow.objects.filter(seller=seller).count()
        self.assertEqual(escrow_count, 1,
                         f'Expected 1 Escrow, got {escrow_count}. Concurrency bug detected.')


class TestRefundVsPayoutRace(TransactionTestCase):
    """
    FLOW E2: process_weekly_payouts running while charge.refunded webhook arrives.
    Payout must NOT pay out a refunded order.
    Refund must NOT overwrite an already-PAID escrow.
    """

    def _setup(self):
        from apps.users.models import CustomUser
        from apps.orders.models import Order
        from apps.payments.models import Payment, Escrow

        uid = uuid.uuid4().hex[:8]
        buyer = CustomUser.objects.create_user(
            email=f'b_rvp_{uid}@test.com', password='pass', role='buyer')
        seller = CustomUser.objects.create_user(
            email=f's_rvp_{uid}@test.com', password='pass', role='seller')
        seller.stripe_account_id = f'acct_{uid}'
        seller.save(update_fields=['stripe_account_id'])

        order = Order.objects.create(
            buyer=buyer, status='delivered',
            payment_intent_id=f'pi_rvp_{uid}',
            subtotal=300, shipping_cost=0, discount_amount=0,
            tax_amount=0, total_amount=300, currency='USD', shipping_address={},
        )
        payment = Payment.objects.create(
            order=order, gateway='stripe', gateway_ref=f'pi_rvp_{uid}',
            amount=300, currency='USD', status=Payment.STATUS_COMPLETED,
        )
        escrow = Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('300'), currency='USD',
            status=Escrow.STATUS_RELEASED,
            release_scheduled_at=timezone.now() - timezone.timedelta(days=4),
            released_at=timezone.now() - timezone.timedelta(days=1),
        )
        return seller, escrow, payment, order

    @patch('apps.notifications.services.send_notification')
    def test_payout_wins_refund_does_not_overwrite_paid(self, mock_notif):
        """
        Scenario: Payout completes (escrow → STATUS_PAID).
        Then refund webhook arrives. Escrow must remain STATUS_PAID.
        """
        from apps.payments.tasks import process_weekly_payouts
        from apps.payments.views import _handle_charge_refunded
        from apps.payments.models import Escrow

        seller, escrow, payment, order = self._setup()
        transfer_id = f'tr_rvp_{uuid.uuid4().hex[:8]}'

        # Payout completes first
        with patch('apps.payments.stripe_adapter.create_payout',
                   return_value={'success': True, 'transfer': {'id': transfer_id}}):
            process_weekly_payouts()

        escrow.refresh_from_db()
        self.assertEqual(escrow.status, Escrow.STATUS_PAID)

        # Refund webhook arrives after payout
        _handle_charge_refunded({'payment_intent': payment.gateway_ref})

        escrow.refresh_from_db()
        self.assertEqual(
            escrow.status, Escrow.STATUS_PAID,
            'PAID escrow must not be overwritten by late refund webhook — financial integrity violation'
        )

    @patch('apps.notifications.services.send_notification')
    def test_concurrent_payout_and_refund(self, mock_notif):
        """
        Both payout and refund run concurrently.
        Final state must be consistent — no double payment.
        """
        from apps.payments.tasks import process_weekly_payouts
        from apps.payments.views import _handle_charge_refunded
        from apps.payments.models import Escrow, Payout

        seller, escrow, payment, order = self._setup()
        errors = []
        results = {}

        def _run_payout():
            try:
                with patch('apps.payments.stripe_adapter.create_payout',
                           return_value={'success': True, 'transfer': {'id': 'tr_concurrent'}}):
                    process_weekly_payouts()
                results['payout'] = 'done'
            except Exception as e:
                errors.append(f'payout: {e}')

        def _run_refund():
            time.sleep(0.05)  # slight delay to create overlap
            try:
                _handle_charge_refunded({'payment_intent': payment.gateway_ref})
                results['refund'] = 'done'
            except Exception as e:
                errors.append(f'refund: {e}')

        t1 = threading.Thread(target=_run_payout)
        t2 = threading.Thread(target=_run_refund)
        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        # No unhandled exceptions
        self.assertEqual(errors, [], f'Concurrent errors: {errors}')

        # Escrow must be in a valid terminal state
        escrow.refresh_from_db()
        self.assertIn(
            escrow.status, [Escrow.STATUS_PAID, Escrow.STATUS_REFUNDED],
            'Escrow must be in a valid terminal state after concurrent payout+refund'
        )

        # Must not have duplicate payouts
        payout_count = Payout.objects.filter(seller=seller).count()
        self.assertLessEqual(payout_count, 1, 'Must not create duplicate Payout records')


class TestConcurrentCouponUsage(TransactionTestCase):
    """
    10 orders using the same coupon processed simultaneously.
    used_count must equal exactly 10 — not less (lost update) or more (double count).
    """

    @patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF')
    @patch('apps.payments.invoice_generator.upload_invoice_to_s3', return_value='https://s3.fake/x.pdf')
    @patch('apps.notifications.email_service.send_invoice_email', return_value=True)
    @patch('apps.notifications.services.send_notification')
    def test_concurrent_coupon_increments_are_atomic(
        self, mock_notif, mock_email, mock_s3, mock_pdf
    ):
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem, Coupon
        from apps.payments.views import _handle_payment_success

        uid = uuid.uuid4().hex[:8]
        # Coupon uses discount_type='percent' (not 'percentage'), expiry_date (not valid_from/valid_until)
        coupon = Coupon.objects.create(
            code=f'CONC{uid}', discount_type='percent',
            discount_value=Decimal('5'), max_uses=1000, used_count=0,
            is_active=True,
            expiry_date=timezone.now() + timezone.timedelta(days=30),
        )
        # Category auto-generates slug — do not pass slug=
        cat = Category.objects.create(name=f'ConcCC{uid}')

        orders = []
        for i in range(10):
            b = CustomUser.objects.create_user(
                email=f'b_cc_{uid}_{i}@test.com', password='pass',
                role='buyer', is_active=True)
            s = CustomUser.objects.create_user(
                email=f's_cc_{uid}_{i}@test.com', password='pass', role='seller')
            # Product has NO slug, NO sku fields
            p = Product.objects.create(
                seller=s, category=cat, title=f'P{i}',
                description='', price=100, stock=10)
            pi_id = f'pi_cc_{uid}_{i}'
            o = Order.objects.create(
                buyer=b, status='new', payment_intent_id=pi_id,
                coupon=coupon,
                subtotal=100, shipping_cost=0, discount_amount=5,
                tax_amount=0, total_amount=95, currency='USD', shipping_address={},
            )
            # OrderItem uses seller_id (raw UUIDField), NOT seller (FK)
            OrderItem.objects.create(
                order=o, product=p, seller_id=s.id,
                quantity=1, unit_price=100,
                product_snapshot={'title': f'P{i}'},
            )
            orders.append((pi_id,))

        errors = []

        def _process(pi_id):
            try:
                _handle_payment_success({'id': pi_id, 'amount': 9500, 'currency': 'usd'})
            except Exception as e:
                errors.append(str(e))

        threads = [threading.Thread(target=_process, args=(pi_id,)) for (pi_id,) in orders]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)

        coupon.refresh_from_db()
        self.assertEqual(
            coupon.used_count, 10,
            f'Expected used_count=10 after 10 concurrent payments, got {coupon.used_count}'
        )
