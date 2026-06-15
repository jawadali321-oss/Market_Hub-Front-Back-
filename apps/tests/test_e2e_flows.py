"""
LAYER 3 — End-to-End Flow Tests
Complete user journeys across all apps.
User registration → product listing → order → payment → payout → notification.
"""
import uuid
import json
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.test import TestCase
from django.utils import timezone


pytestmark = pytest.mark.e2e


class TestCompleteOrderLifecycle(TestCase):
    """
    Full flow: Buyer registers → Seller lists product → Buyer orders →
    Stripe confirms → Escrow created → Escrow released → Payout processed →
    Seller gets paid → Buyer gets notification
    """

    @patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF')
    @patch('apps.payments.invoice_generator.upload_invoice_to_s3', return_value='https://s3.fake/inv.pdf')
    @patch('apps.notifications.email_service.send_invoice_email', return_value=True)
    @patch('apps.notifications.services.send_notification')
    @patch('apps.notifications.email_service.send_email', return_value=True)
    @patch('apps.payments.tasks.generate_and_email_invoice.delay')
    def test_full_stripe_order_to_payout(
        self, mock_task, mock_email2, mock_notif, mock_email, mock_s3, mock_pdf
    ):
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem
        from apps.payments.models import Payment, Escrow, Payout, Invoice
        from apps.payments.views import _handle_payment_success
        from apps.payments.tasks import release_escrow, process_weekly_payouts

        uid = uuid.uuid4().hex[:8]

        # 1. Users exist
        buyer = CustomUser.objects.create_user(
            email=f'buyer_e2e_{uid}@test.com', password='StrongPass123!',
            role='buyer', is_active=True, is_verified=True,
            display_name='E2E Buyer',
        )
        seller = CustomUser.objects.create_user(
            email=f'seller_e2e_{uid}@test.com', password='StrongPass123!',
            role='seller', is_active=True, is_verified=True,
            kyc_status='approved',
        )
        seller.stripe_account_id = f'acct_e2e_{uid}'
        seller.save(update_fields=['stripe_account_id'])

        # 2. Seller lists product
        # Category auto-generates slug — do not pass slug=
        cat = Category.objects.create(name=f'E2ECat{uid}')
        # Product has NO slug, NO sku fields
        product = Product.objects.create(
            seller=seller, category=cat,
            title='Premium Wireless Headphones',
            description='Top quality audio',
            price=Decimal('299.99'),
            stock=25, is_active=True,
        )

        # 3. Buyer places order
        pi_id = f'pi_e2e_{uid}'
        order = Order.objects.create(
            buyer=buyer, status='new', payment_intent_id=pi_id,
            subtotal=Decimal('299.99'),
            shipping_cost=Decimal('9.99'),
            discount_amount=Decimal('0'),
            tax_amount=Decimal('0'),
            total_amount=Decimal('309.98'),
            currency='USD',
            shipping_address={
                'street': '42 Production Lane',
                'city': 'San Francisco',
                'country': 'US',
                'postal_code': '94102',
            },
        )
        # OrderItem uses seller_id (raw UUIDField), NOT seller (FK)
        OrderItem.objects.create(
            order=order, product=product, seller_id=seller.id,
            quantity=1, unit_price=Decimal('299.99'),
            product_snapshot={
                'title': product.title,
                'price': '299.99',
            },
        )

        # 4. Stripe confirms payment
        _handle_payment_success({
            'id': pi_id,
            'amount': 30998,  # $309.98 in cents
            'currency': 'usd',
        })

        # Celery task doesn't run in tests — call invoice creation directly
        from apps.payments.invoice_generator import create_invoice
        order.refresh_from_db()
        create_invoice(order)

        # Verify: Payment created
        payment = Payment.objects.get(gateway_ref=pi_id)
        self.assertEqual(payment.status, Payment.STATUS_COMPLETED)

        # Verify: Escrow created and held
        escrow = Escrow.objects.get(payment=payment, seller=seller)
        self.assertEqual(escrow.status, Escrow.STATUS_HELD)

        # Verify: Order confirmed
        order.refresh_from_db()
        self.assertEqual(order.status, 'confirmed')

        # Verify: Invoice created
        invoice = Invoice.objects.get(order=order)
        self.assertIsNotNone(invoice.invoice_number)
        self.assertTrue(invoice.invoice_number.startswith('INV-'))

        # 5. 3-day protection window expires — release escrow
        release_escrow(str(escrow.id))

        escrow.refresh_from_db()
        self.assertEqual(escrow.status, Escrow.STATUS_RELEASED)

        # 6. Weekly payout runs
        transfer_id = f'tr_e2e_{uid}'
        with patch('apps.payments.stripe_adapter.create_payout',
                   return_value={'success': True, 'transfer': {'id': transfer_id}}):
            process_weekly_payouts()

        # Verify: Escrow paid
        escrow.refresh_from_db()
        self.assertEqual(escrow.status, Escrow.STATUS_PAID)

        # Verify: Payout completed
        payout = Payout.objects.get(seller=seller)
        self.assertEqual(payout.status, Payout.STATUS_COMPLETED)
        self.assertEqual(payout.gateway_ref, transfer_id)
        self.assertGreater(payout.amount, 0)

        # Verify: Notification sent for payout
        payout_notif_calls = [
            c for c in mock_notif.call_args_list
            if 'PAYOUT_PROCESSED' in str(c)
        ]
        self.assertGreater(len(payout_notif_calls), 0,
                           'PAYOUT_PROCESSED notification must be sent to seller')


class TestCompleteRefundLifecycle(TestCase):
    """
    Full flow: Order paid → Stripe refund issued → Escrow reverted.
    Ensures financial consistency across all models.
    """

    @patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF')
    @patch('apps.payments.invoice_generator.upload_invoice_to_s3', return_value='https://s3.fake/inv.pdf')
    @patch('apps.notifications.email_service.send_invoice_email', return_value=True)
    @patch('apps.notifications.services.send_notification')
    def test_full_refund_flow(self, mock_notif, mock_email, mock_s3, mock_pdf):
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem
        from apps.payments.models import Payment, Escrow
        from apps.payments.views import _handle_payment_success, _handle_charge_refunded

        uid = uuid.uuid4().hex[:8]
        buyer = CustomUser.objects.create_user(
            email=f'b_rfl2_{uid}@test.com', password='pass',
            role='buyer', is_active=True)
        seller = CustomUser.objects.create_user(
            email=f's_rfl2_{uid}@test.com', password='pass', role='seller')
        # Category auto-generates slug — do not pass slug=
        cat = Category.objects.create(name=f'RFLCat{uid}')
        # Product has NO slug, NO sku fields
        product = Product.objects.create(
            seller=seller, category=cat, title='Refundable Item',
            description='', price=200, stock=10)
        pi_id = f'pi_rfl2_{uid}'
        order = Order.objects.create(
            buyer=buyer, status='new', payment_intent_id=pi_id,
            subtotal=200, shipping_cost=0, discount_amount=0,
            tax_amount=0, total_amount=200, currency='USD',
            shipping_address={'street': '1 St', 'city': 'C', 'country': 'US', 'postal_code': '0'},
        )
        # OrderItem uses seller_id (raw UUIDField), NOT seller (FK)
        OrderItem.objects.create(
            order=order, product=product, seller_id=seller.id,
            quantity=1, unit_price=200,
            product_snapshot={'title': 'Refundable Item'},
        )

        # Payment confirmed
        _handle_payment_success({'id': pi_id, 'amount': 20000, 'currency': 'usd'})

        payment = Payment.objects.get(gateway_ref=pi_id)
        escrow = Escrow.objects.get(payment=payment, seller=seller)
        self.assertEqual(escrow.status, Escrow.STATUS_HELD)

        # Refund issued
        _handle_charge_refunded({'payment_intent': pi_id})

        payment.refresh_from_db()
        escrow.refresh_from_db()

        self.assertEqual(payment.status, Payment.STATUS_REFUNDED)
        self.assertEqual(escrow.status, Escrow.STATUS_REFUNDED)
