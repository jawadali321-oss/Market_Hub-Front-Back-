"""
LAYER 3 — Failure Simulation Tests
Intentionally breaks the system at critical points.
Verifies system remains consistent after failures.
"""
import uuid
import json
from decimal import Decimal
from unittest.mock import patch, MagicMock

import pytest
from django.test import TestCase, RequestFactory, TransactionTestCase
from django.db import transaction
from django.utils import timezone


pytestmark = pytest.mark.integration


class TestDBRollbackAfterWebhook(TransactionTestCase):
    """
    Simulate DB failure mid-webhook.
    BUG-1: .delay() must NOT have fired if transaction rolled back.
    """

    def _make_order(self):
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem

        uid = uuid.uuid4().hex[:8]
        buyer = CustomUser.objects.create_user(
            email=f'b_rb_{uid}@test.com', password='pass', role='buyer', is_active=True)
        seller = CustomUser.objects.create_user(
            email=f's_rb_{uid}@test.com', password='pass', role='seller')
        # Category auto-generates slug — do not pass slug=
        cat = Category.objects.create(name=f'RBCat{uid}')
        # Product has NO slug, NO sku fields
        p = Product.objects.create(
            seller=seller, category=cat, title='RBProd',
            description='', price=100, stock=10)
        pi_id = f'pi_rb_{uid}'
        o = Order.objects.create(
            buyer=buyer, status='new', payment_intent_id=pi_id,
            subtotal=100, shipping_cost=0, discount_amount=0,
            tax_amount=0, total_amount=100, currency='USD', shipping_address={},
        )
        # OrderItem uses seller_id (raw UUIDField), NOT seller (FK)
        OrderItem.objects.create(
            order=o, product=p, seller_id=seller.id,
            quantity=1, unit_price=100,
            product_snapshot={'title': 'RBProd'},
        )
        return o, pi_id

    def test_delay_not_fired_when_transaction_rolls_back(self):
        """
        Simulate DB error after payment processing but before commit.
        generate_and_email_invoice.delay() must NOT fire.
        """
        from apps.payments.views import _handle_payment_success
        from apps.payments.models import Payment

        order, pi_id = self._make_order()
        fired = []

        original_delay = None

        with patch('apps.payments.tasks.generate_and_email_invoice') as mock_task:
            mock_task.delay = lambda *a, **kw: fired.append(a)

            try:
                with transaction.atomic():
                    _handle_payment_success({
                        'id': pi_id, 'amount': 10000, 'currency': 'usd'
                    })
                    # Force rollback AFTER on_commit callbacks are registered
                    # but BEFORE commit
                    raise Exception('Simulated DB failure mid-transaction')
            except Exception:
                pass

        # on_commit callbacks must NOT fire on rollback
        self.assertEqual(fired, [],
                         'generate_and_email_invoice.delay() fired despite transaction rollback — BUG-1 regression')

        # Payment must NOT exist
        self.assertFalse(Payment.objects.filter(gateway_ref=pi_id).exists(),
                         'Payment must not persist after DB rollback')


class TestStripeTimeoutDuringPayout(TestCase):
    """
    Stripe times out during payout.
    Escrows must return to STATUS_RELEASED.
    Payout must be STATUS_FAILED.
    System must be retryable next week.
    """

    def _setup_released_escrow(self):
        from apps.users.models import CustomUser
        from apps.orders.models import Order
        from apps.payments.models import Payment, Escrow

        uid = uuid.uuid4().hex[:8]
        buyer = CustomUser.objects.create_user(
            email=f'b_sto_{uid}@test.com', password='pass', role='buyer')
        seller = CustomUser.objects.create_user(
            email=f's_sto_{uid}@test.com', password='pass', role='seller')
        seller.stripe_account_id = f'acct_{uid}'
        seller.save(update_fields=['stripe_account_id'])

        order = Order.objects.create(
            buyer=buyer, status='delivered',
            payment_intent_id=f'pi_sto_{uid}',
            subtotal=500, shipping_cost=0, discount_amount=0,
            tax_amount=0, total_amount=500, currency='USD', shipping_address={},
        )
        payment = Payment.objects.create(
            order=order, gateway='stripe', gateway_ref=f'pi_sto_{uid}',
            amount=500, currency='USD', status=Payment.STATUS_COMPLETED,
        )
        escrow = Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('500'), currency='USD',
            status=Escrow.STATUS_RELEASED,
            release_scheduled_at=timezone.now(),
            released_at=timezone.now(),
        )
        return seller, escrow

    def test_stripe_timeout_escrow_back_to_released(self):
        from apps.payments.tasks import process_weekly_payouts
        from apps.payments.models import Escrow, Payout
        import requests

        seller, escrow = self._setup_released_escrow()

        with patch('apps.payments.stripe_adapter.create_payout',
                   side_effect=Exception('Connection timeout after 30s')):
            process_weekly_payouts()

        escrow.refresh_from_db()
        self.assertEqual(escrow.status, Escrow.STATUS_RELEASED,
                         'Escrow must be STATUS_RELEASED after Stripe timeout — retryable next run')

        payout = Payout.objects.get(seller=seller)
        self.assertEqual(payout.status, Payout.STATUS_FAILED)

    def test_stripe_timeout_then_retry_succeeds(self):
        """First run times out, second run (next week) must succeed."""
        from apps.payments.tasks import process_weekly_payouts
        from apps.payments.models import Escrow, Payout

        seller, escrow = self._setup_released_escrow()
        transfer_id = f'tr_retry_{uuid.uuid4().hex[:8]}'
        call_count = {'n': 0}

        def _payout_side_effect(*args, **kwargs):
            call_count['n'] += 1
            if call_count['n'] == 1:
                raise Exception('Timeout on first attempt')
            return {'success': True, 'transfer': {'id': transfer_id}}

        with patch('apps.payments.stripe_adapter.create_payout',
                   side_effect=_payout_side_effect):
            process_weekly_payouts()  # fails, escrow → RELEASED
            # Manually reset to simulate next week's run re-reading RELEASED escrows
            escrow.refresh_from_db()
            self.assertEqual(escrow.status, Escrow.STATUS_RELEASED)
            process_weekly_payouts()  # succeeds

        escrow.refresh_from_db()
        self.assertEqual(escrow.status, Escrow.STATUS_PAID,
                         'Escrow must be STATUS_PAID after successful retry')

        # Must have 2 Payout records: one FAILED, one COMPLETED
        payouts = Payout.objects.filter(seller=seller).order_by('created_at')
        self.assertEqual(payouts.count(), 2)
        self.assertEqual(payouts[0].status, Payout.STATUS_FAILED)
        self.assertEqual(payouts[1].status, Payout.STATUS_COMPLETED)


class TestCeleryTaskFailureAndRetry(TestCase):
    """
    generate_and_email_invoice task fails.
    Must retry. Invoice must not be duplicated on retry.
    """

    def _make_order(self):
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem
        from apps.payments.models import Payment

        uid = uuid.uuid4().hex[:8]
        buyer = CustomUser.objects.create_user(
            email=f'b_ctf_{uid}@test.com', password='pass',
            role='buyer', is_active=True,
            display_name='Test Buyer',
        )
        buyer.email = f'b_ctf_{uid}@test.com'
        buyer.save()

        seller = CustomUser.objects.create_user(
            email=f's_ctf_{uid}@test.com', password='pass', role='seller')
        # Category auto-generates slug — do not pass slug=
        cat = Category.objects.create(name=f'CTFCat{uid}')
        # Product has NO slug, NO sku fields
        p = Product.objects.create(
            seller=seller, category=cat, title='CTFProd',
            description='', price=100, stock=10)
        order = Order.objects.create(
            buyer=buyer, status='confirmed',
            payment_intent_id=f'pi_ctf_{uid}',
            subtotal=100, shipping_cost=0, discount_amount=0,
            tax_amount=0, total_amount=100, currency='USD',
            shipping_address={
                'street': '1 Test St', 'city': 'TC',
                'country': 'US', 'postal_code': '0'
            },
        )
        # OrderItem uses seller_id (raw UUIDField), NOT seller (FK)
        OrderItem.objects.create(
            order=order, product=p, seller_id=seller.id,
            quantity=1, unit_price=100,
            product_snapshot={'title': 'CTFProd'},
        )
        payment = Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref=f'pi_ctf_{uid}',
            amount=100, currency='USD',
            status=Payment.STATUS_COMPLETED,
        )
        return order

    def test_invoice_not_duplicated_on_task_retry(self):
        """create_invoice checks for existing invoice — must return existing, not duplicate."""
        from apps.payments.tasks import generate_and_email_invoice
        from apps.payments.models import Invoice

        order = self._make_order()

        with patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF'):
            with patch('apps.payments.invoice_generator.upload_invoice_to_s3',
                       return_value='https://s3.fake/inv.pdf'):
                with patch('apps.notifications.email_service.send_invoice_email',
                           return_value=True):
                    # First call — creates invoice
                    generate_and_email_invoice(str(order.id))
                    # Second call — simulates Celery retry
                    generate_and_email_invoice(str(order.id))

        invoice_count = Invoice.objects.filter(order=order).count()
        self.assertEqual(invoice_count, 1,
                         'Invoice must not be duplicated on task retry')

    def test_invoice_generation_s3_failure_does_not_create_partial_record(self):
        """S3 upload fails — Invoice record must not be created in DB."""
        from apps.payments.tasks import generate_and_email_invoice
        from apps.payments.models import Invoice

        order = self._make_order()

        with patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF'):
            with patch('apps.payments.invoice_generator.upload_invoice_to_s3',
                       side_effect=Exception('S3 connection refused')):
                with self.assertRaises(Exception):
                    generate_and_email_invoice(str(order.id))

        self.assertFalse(Invoice.objects.filter(order=order).exists(),
                         'No Invoice must be created if S3 upload fails')


class TestPayPalWebhookInvalidJSON(TestCase):
    """PayPal webhook with malformed JSON must return 400, not 500."""

    def test_invalid_json_returns_400(self):
        from apps.payments.views import PayPalWebhookView
        factory = RequestFactory()

        with patch('apps.payments.paypal_adapter.verify_webhook',
                   return_value={'success': True}):
            request = factory.post(
                '/webhooks/paypal/',
                data=b'not valid json {{{{',
                content_type='application/json',
            )
            response = PayPalWebhookView.as_view()(request)

        self.assertEqual(response.status_code, 400)
