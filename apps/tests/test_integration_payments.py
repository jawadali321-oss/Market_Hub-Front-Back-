"""
LAYER 2 - Integration Tests: payments
"""
import uuid
from decimal import Decimal
from unittest.mock import patch
import pytest
from django.test import TestCase
from django.db import transaction
from django.utils import timezone

pytestmark = pytest.mark.integration


class TestStripePaymentSuccessFlow(TestCase):

    def _make_base_data(self):
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem
        uid = uuid.uuid4().hex[:8]
        buyer = CustomUser.objects.create_user(
            email=f'buyer_{uid}@test.com', password='pass',
            role='buyer', is_active=True, is_verified=True,
        )
        seller = CustomUser.objects.create_user(
            email=f'seller_{uid}@test.com', password='pass',
            role='seller', is_active=True, kyc_status='approved',
        )
        cat = Category.objects.create(name=f'CatC{uid}')
        product = Product.objects.create(
            seller=seller, category=cat, title='Test Product',
            price=Decimal('100.00'), stock=10,
        )
        pi_id = f'pi_test_{uid}'
        order = Order.objects.create(
            buyer=buyer, status='new', payment_intent_id=pi_id,
            subtotal=Decimal('100.00'), shipping_cost=Decimal('10.00'),
            discount_amount=Decimal('0'), tax_amount=Decimal('0'),
            total_amount=Decimal('110.00'), currency='USD',
            shipping_address={'street': '1 Test St', 'city': 'TC', 'country': 'US', 'postal_code': '0'},
        )
        OrderItem.objects.create(
            order=order, product=product, seller_id=seller.id,
            quantity=1, unit_price=Decimal('100.00'),
            product_snapshot={'title': product.title},
        )
        return buyer, seller, product, order, pi_id

    @patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF-fake')
    @patch('apps.payments.invoice_generator.upload_invoice_to_s3', return_value='https://s3.fake/inv.pdf')
    @patch('apps.notifications.email_service.send_invoice_email', return_value=True)
    @patch('apps.notifications.services.send_notification')
    def test_payment_success_creates_payment_and_escrow(self, mock_notif, mock_email, mock_s3, mock_pdf):
        from apps.payments.views import _handle_payment_success
        from apps.payments.models import Payment, Escrow
        buyer, seller, product, order, pi_id = self._make_base_data()
        with transaction.atomic():
            _handle_payment_success({'id': pi_id, 'amount': 11000, 'currency': 'usd'})
        payment = Payment.objects.get(gateway_ref=pi_id)
        self.assertEqual(payment.status, Payment.STATUS_COMPLETED)
        self.assertEqual(payment.gateway, 'stripe')
        self.assertEqual(payment.order, order)
        escrow = Escrow.objects.get(payment=payment, seller=seller)
        self.assertEqual(escrow.status, Escrow.STATUS_HELD)
        self.assertGreater(escrow.amount, 0)
        order.refresh_from_db()
        self.assertEqual(order.status, 'confirmed')

    @patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF-fake')
    @patch('apps.payments.invoice_generator.upload_invoice_to_s3', return_value='https://s3.fake/inv.pdf')
    @patch('apps.notifications.email_service.send_invoice_email', return_value=True)
    @patch('apps.notifications.services.send_notification')
    def test_multi_seller_order_creates_escrow_per_seller(self, mock_notif, mock_email, mock_s3, mock_pdf):
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem
        from apps.payments.views import _handle_payment_success
        from apps.payments.models import Payment, Escrow
        uid = uuid.uuid4().hex[:8]
        buyer = CustomUser.objects.create_user(email=f'buyer_ms_{uid}@test.com', password='pass', role='buyer', is_active=True)
        seller1 = CustomUser.objects.create_user(email=f's1_ms_{uid}@test.com', password='pass', role='seller')
        seller2 = CustomUser.objects.create_user(email=f's2_ms_{uid}@test.com', password='pass', role='seller')
        cat = Category.objects.create(name=f'CatMS{uid}')
        p1 = Product.objects.create(seller=seller1, category=cat, title='Product 1', price=Decimal('60.00'), stock=10)
        p2 = Product.objects.create(seller=seller2, category=cat, title='Product 2', price=Decimal('40.00'), stock=10)
        pi_id = f'pi_ms_{uid}'
        order = Order.objects.create(
            buyer=buyer, status='new', payment_intent_id=pi_id,
            subtotal=Decimal('100'), shipping_cost=Decimal('0'),
            discount_amount=Decimal('0'), tax_amount=Decimal('0'),
            total_amount=Decimal('100'), currency='USD', shipping_address={},
        )
        OrderItem.objects.create(order=order, product=p1, seller_id=seller1.id, quantity=1, unit_price=Decimal('60'), product_snapshot={'title': 'P1'})
        OrderItem.objects.create(order=order, product=p2, seller_id=seller2.id, quantity=1, unit_price=Decimal('40'), product_snapshot={'title': 'P2'})
        _handle_payment_success({'id': pi_id, 'amount': 10000, 'currency': 'usd'})
        payment = Payment.objects.get(gateway_ref=pi_id)
        escrows = Escrow.objects.filter(payment=payment)
        self.assertEqual(escrows.count(), 2)
        seller_ids = set(escrows.values_list('seller_id', flat=True))
        self.assertIn(seller1.id, seller_ids)
        self.assertIn(seller2.id, seller_ids)
        self.assertEqual(escrows.get(seller=seller1).amount, Decimal('60'))
        self.assertEqual(escrows.get(seller=seller2).amount, Decimal('40'))

    @patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF-fake')
    @patch('apps.payments.invoice_generator.upload_invoice_to_s3', return_value='https://s3.fake/inv.pdf')
    @patch('apps.notifications.email_service.send_invoice_email', return_value=True)
    @patch('apps.notifications.services.send_notification')
    def test_coupon_used_count_incremented_exactly_once(self, mock_notif, mock_email, mock_s3, mock_pdf):
        from apps.payments.views import _handle_payment_success
        from apps.orders.models import Coupon, Order, OrderItem
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        uid = uuid.uuid4().hex[:8]
        coupon = Coupon.objects.create(
            code=f'CPN{uid}', discount_type='percent',
            discount_value=Decimal('10'), max_uses=100, used_count=0,
            is_active=True, expiry_date=timezone.now() + timezone.timedelta(days=30),
        )
        buyer = CustomUser.objects.create_user(email=f'buyer_cpn_{uid}@test.com', password='pass', role='buyer', is_active=True)
        seller = CustomUser.objects.create_user(email=f'seller_cpn_{uid}@test.com', password='pass', role='seller')
        cat = Category.objects.create(name=f'CatCPN{uid}')
        product = Product.objects.create(seller=seller, category=cat, title='Coupon Product', price=Decimal('100.00'), stock=10)
        pi_id = f'pi_cpn_{uid}'
        order = Order.objects.create(
            buyer=buyer, status='new', payment_intent_id=pi_id, coupon=coupon,
            subtotal=Decimal('100'), shipping_cost=Decimal('0'),
            discount_amount=Decimal('10'), tax_amount=Decimal('0'),
            total_amount=Decimal('90'), currency='USD', shipping_address={},
        )
        OrderItem.objects.create(order=order, product=product, seller_id=seller.id, quantity=1, unit_price=Decimal('100'), product_snapshot={'title': 'Coupon Product'})
        _handle_payment_success({'id': pi_id, 'amount': 9000, 'currency': 'usd'})
        coupon.refresh_from_db()
        self.assertEqual(coupon.used_count, 1, 'Coupon used_count must be exactly 1')


class TestRefundFlow(TestCase):

    def _setup(self):
        from apps.users.models import CustomUser
        from apps.orders.models import Order
        from apps.payments.models import Payment
        uid = uuid.uuid4().hex[:8]
        buyer = CustomUser.objects.create_user(email=f'b_rfl_{uid}@test.com', password='pass', role='buyer')
        seller = CustomUser.objects.create_user(email=f's_rfl_{uid}@test.com', password='pass', role='seller')
        order = Order.objects.create(
            buyer=buyer, status='confirmed', payment_intent_id=f'pi_rfl_{uid}',
            subtotal=100, shipping_cost=0, discount_amount=0,
            tax_amount=0, total_amount=100, currency='USD', shipping_address={},
        )
        payment = Payment.objects.create(
            order=order, gateway='stripe', gateway_ref=f'pi_rfl_{uid}',
            amount=100, currency='USD', status=Payment.STATUS_COMPLETED,
        )
        return buyer, seller, order, payment, uid

    def test_refund_sets_payment_refunded(self):
        from apps.payments.views import _handle_charge_refunded
        from apps.payments.models import Payment
        buyer, seller, order, payment, uid = self._setup()
        _handle_charge_refunded({'payment_intent': f'pi_rfl_{uid}'})
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.STATUS_REFUNDED)

    def test_refund_does_not_overwrite_paid_escrow(self):
        from apps.payments.views import _handle_charge_refunded
        from apps.payments.models import Escrow
        buyer, seller, order, payment, uid = self._setup()
        paid_escrow = Escrow.objects.create(
            payment=payment, seller=seller,
            amount=100, currency='USD', status=Escrow.STATUS_PAID,
        )
        _handle_charge_refunded({'payment_intent': f'pi_rfl_{uid}'})
        paid_escrow.refresh_from_db()
        self.assertEqual(paid_escrow.status, Escrow.STATUS_PAID, 'PAID escrow must NOT be overwritten')

    def test_refund_updates_held_escrow_to_refunded(self):
        from apps.payments.views import _handle_charge_refunded
        from apps.payments.models import Escrow
        buyer, seller, order, payment, uid = self._setup()
        held_escrow = Escrow.objects.create(
            payment=payment, seller=seller,
            amount=100, currency='USD', status=Escrow.STATUS_HELD,
        )
        _handle_charge_refunded({'payment_intent': f'pi_rfl_{uid}'})
        held_escrow.refresh_from_db()
        self.assertEqual(held_escrow.status, Escrow.STATUS_REFUNDED)

    def test_refund_missing_payment_intent_is_noop(self):
        from apps.payments.views import _handle_charge_refunded
        from apps.payments.models import Payment
        buyer, seller, order, payment, uid = self._setup()
        _handle_charge_refunded({})
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.STATUS_COMPLETED)


class TestPayPalCaptureFlow(TestCase):

    @patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF-fake')
    @patch('apps.payments.invoice_generator.upload_invoice_to_s3', return_value='https://s3.fake/inv.pdf')
    @patch('apps.notifications.email_service.send_invoice_email', return_value=True)
    @patch('apps.notifications.services.send_notification')
    def test_paypal_capture_creates_payment_without_integrity_error(self, mock_notif, mock_email, mock_s3, mock_pdf):
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem
        from apps.payments.views import _handle_paypal_capture
        from apps.payments.models import Payment
        uid = uuid.uuid4().hex[:8]
        buyer = CustomUser.objects.create_user(email=f'b_pp_{uid}@test.com', password='pass', role='buyer')
        seller = CustomUser.objects.create_user(email=f's_pp_{uid}@test.com', password='pass', role='seller')
        cat = Category.objects.create(name=f'CatPP{uid}')
        product = Product.objects.create(seller=seller, category=cat, title='PayPal Product', price=Decimal('100.00'), stock=10)
        pi_id = f'pi_pp_{uid}'
        order = Order.objects.create(
            buyer=buyer, status='new', payment_intent_id=pi_id,
            subtotal=Decimal('100.00'), shipping_cost=Decimal('0'),
            discount_amount=Decimal('0'), tax_amount=Decimal('0'),
            total_amount=Decimal('100.00'), currency='USD', shipping_address={},
        )
        OrderItem.objects.create(
            order=order, product=product, seller_id=seller.id,
            quantity=1, unit_price=Decimal('100.00'),
            product_snapshot={'title': product.title},
        )
        capture_resource = {
            'id': f'cap_{uid}',
            'custom_id': str(order.id),
            'amount': {'value': '100.00', 'currency_code': 'USD'},
        }
        _handle_paypal_capture(capture_resource)
        payment = Payment.objects.get(order=order)
        self.assertEqual(payment.gateway, 'paypal')
        self.assertEqual(payment.status, Payment.STATUS_COMPLETED)
