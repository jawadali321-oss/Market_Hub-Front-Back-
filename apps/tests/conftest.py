"""
Shared pytest fixtures for all test layers.
"""
import json
import uuid
import hashlib
import hmac
import time
from decimal import Decimal
from unittest.mock import patch, MagicMock

import pytest
from django.test import TestCase, override_settings
from django.utils import timezone


# ── User fixtures ─────────────────────────────────────────────────────────────

@pytest.fixture
def buyer(db):
    from apps.users.models import CustomUser
    uid = uuid.uuid4().hex[:8]
    return CustomUser.objects.create_user(
        email=f'buyer_{uid}@test.com',
        password='StrongPass123!',
        role='buyer',
        is_active=True,
        is_verified=True,
        display_name=f'Test Buyer {uid}',
    )


@pytest.fixture
def seller(db):
    from apps.users.models import CustomUser
    uid = uuid.uuid4().hex[:8]
    user = CustomUser.objects.create_user(
        email=f'seller_{uid}@test.com',
        password='StrongPass123!',
        role='seller',
        is_active=True,
        is_verified=True,
        kyc_status='approved',
        display_name=f'Test Seller {uid}',
    )
    user.stripe_account_id = f'acct_test_{uid}'
    user.save(update_fields=['stripe_account_id'])
    return user


@pytest.fixture
def admin_user(db):
    from apps.users.models import CustomUser
    return CustomUser.objects.create_superuser(
        email='admin@test.com',
        password='StrongPass123!',
        role='admin',
    )


# ── Product fixtures ──────────────────────────────────────────────────────────

@pytest.fixture
def category(db):
    from apps.products.models import Category
    uid = uuid.uuid4().hex[:6]
    # Category auto-generates its own slug — never pass slug= to Category.objects.create()
    return Category.objects.create(
        name=f'Test Category {uid}',
    )


@pytest.fixture
def product(db, seller, category):
    from apps.products.models import Product
    uid = uuid.uuid4().hex[:6]
    # Product has NO slug, NO sku fields
    return Product.objects.create(
        seller=seller,
        category=category,
        title=f'Test Product {uid}',
        description='Production-sim test product',
        price=Decimal('150.00'),
        stock=50,
        is_active=True,
    )


# ── Order fixtures ────────────────────────────────────────────────────────────

@pytest.fixture
def order(db, buyer, seller, product):
    from apps.orders.models import Order, OrderItem
    pi_id = f'pi_test_{uuid.uuid4().hex[:16]}'
    o = Order.objects.create(
        buyer=buyer,
        status='new',
        payment_intent_id=pi_id,
        subtotal=Decimal('150.00'),
        shipping_cost=Decimal('10.00'),
        discount_amount=Decimal('0.00'),
        tax_amount=Decimal('0.00'),
        total_amount=Decimal('160.00'),
        currency='USD',
        shipping_address={
            'street': '123 Test St', 'city': 'Testville',
            'country': 'US', 'postal_code': '12345',
        },
    )
    # OrderItem uses seller_id (raw UUIDField), NOT seller (FK)
    OrderItem.objects.create(
        order=o,
        product=product,
        seller_id=seller.id,
        quantity=1,
        unit_price=Decimal('150.00'),
        product_snapshot={'title': product.title},
    )
    return o


@pytest.fixture
def coupon(db):
    from apps.orders.models import Coupon
    uid = uuid.uuid4().hex[:6]
    # Coupon uses discount_type='percent' (not 'percentage'), and expiry_date (not valid_from/valid_until)
    return Coupon.objects.create(
        code=f'TEST{uid}'.upper(),
        discount_type='percent',
        discount_value=Decimal('10.00'),
        max_uses=100,
        used_count=0,
        is_active=True,
        expiry_date=timezone.now() + timezone.timedelta(days=30),
    )


# ── Payment fixtures ──────────────────────────────────────────────────────────

@pytest.fixture
def payment(db, order, seller):
    from apps.payments.models import Payment
    return Payment.objects.create(
        order=order,
        gateway='stripe',
        gateway_ref=order.payment_intent_id,
        amount=order.total_amount,
        currency=order.currency,
        status=Payment.STATUS_COMPLETED,
    )


@pytest.fixture
def escrow(db, payment, seller):
    from apps.payments.models import Escrow
    return Escrow.objects.create(
        payment=payment,
        seller=seller,
        amount=payment.amount,
        currency=payment.currency,
        status=Escrow.STATUS_HELD,
        release_scheduled_at=timezone.now(),
    )


@pytest.fixture
def released_escrow(db, payment, seller):
    from apps.payments.models import Escrow
    return Escrow.objects.create(
        payment=payment,
        seller=seller,
        amount=payment.amount,
        currency=payment.currency,
        status=Escrow.STATUS_RELEASED,
        release_scheduled_at=timezone.now() - timezone.timedelta(days=4),
        released_at=timezone.now() - timezone.timedelta(days=1),
    )


# ── Stripe payload fixtures ───────────────────────────────────────────────────

@pytest.fixture
def stripe_pi_succeeded_payload(order):
    """Real Stripe payment_intent.succeeded event structure."""
    return {
        'id': f'evt_{uuid.uuid4().hex}',
        'type': 'payment_intent.succeeded',
        'data': {
            'object': {
                'id': order.payment_intent_id,
                'object': 'payment_intent',
                'amount': 16000,  # $160.00 in cents
                'currency': 'usd',
                'status': 'succeeded',
                'customer': f'cus_test_{uuid.uuid4().hex[:8]}',
                'payment_method': f'pm_test_{uuid.uuid4().hex[:8]}',
                'metadata': {'order_id': str(order.id)},
            }
        },
        'created': int(time.time()),
        'livemode': False,
    }


@pytest.fixture
def stripe_charge_refunded_payload(order):
    """Real Stripe charge.refunded event structure."""
    return {
        'id': f'evt_{uuid.uuid4().hex}',
        'type': 'charge.refunded',
        'data': {
            'object': {
                'id': f'ch_test_{uuid.uuid4().hex[:8]}',
                'object': 'charge',
                'amount': 16000,
                'amount_refunded': 16000,
                'currency': 'usd',
                'payment_intent': order.payment_intent_id,
                'refunded': True,
                'refunds': {
                    'data': [{
                        'id': f're_test_{uuid.uuid4().hex[:8]}',
                        'amount': 16000,
                        'status': 'succeeded',
                    }]
                },
            }
        },
        'created': int(time.time()),
        'livemode': False,
    }


@pytest.fixture
def paypal_capture_payload(order):
    """Real PayPal PAYMENT.CAPTURE.COMPLETED event structure."""
    capture_id = f'CAP_{uuid.uuid4().hex[:16].upper()}'
    return {
        'id': f'WH-{uuid.uuid4().hex[:20].upper()}',
        'event_type': 'PAYMENT.CAPTURE.COMPLETED',
        'resource_type': 'capture',
        'resource': {
            'id': capture_id,
            'status': 'COMPLETED',
            'custom_id': str(order.id),
            'amount': {
                'value': '160.00',
                'currency_code': 'USD',
            },
            'seller_receivable_breakdown': {
                'gross_amount': {'value': '160.00', 'currency_code': 'USD'},
                'paypal_fee': {'value': '4.94', 'currency_code': 'USD'},
                'net_amount': {'value': '155.06', 'currency_code': 'USD'},
            },
            'create_time': timezone.now().isoformat(),
            'update_time': timezone.now().isoformat(),
        },
        'create_time': timezone.now().isoformat(),
    }


# ── External service mocks ────────────────────────────────────────────────────

@pytest.fixture
def mock_stripe_verify_ok(stripe_pi_succeeded_payload):
    """Mock Stripe webhook verification — always succeeds."""
    def _verify(body, sig):
        return {'success': True, 'event': stripe_pi_succeeded_payload}
    with patch('apps.payments.stripe_adapter.verify_webhook', side_effect=_verify):
        yield


@pytest.fixture
def mock_stripe_verify_fail():
    with patch('apps.payments.stripe_adapter.verify_webhook',
               return_value={'success': False, 'error': 'Invalid signature'}):
        yield


@pytest.fixture
def mock_stripe_payout_success():
    with patch('apps.payments.stripe_adapter.create_payout',
               return_value={'success': True, 'transfer': {'id': f'tr_test_{uuid.uuid4().hex[:8]}'}}):
        yield


@pytest.fixture
def mock_stripe_payout_fail():
    with patch('apps.payments.stripe_adapter.create_payout',
               side_effect=Exception('Stripe network timeout')):
        yield


@pytest.fixture
def mock_stripe_payout_network_then_success():
    """Simulates Stripe failing once then succeeding — for retry tests."""
    call_count = {'n': 0}
    def _payout(*args, **kwargs):
        call_count['n'] += 1
        if call_count['n'] == 1:
            raise Exception('Stripe timeout')
        return {'success': True, 'transfer': {'id': f'tr_retry_{uuid.uuid4().hex[:8]}'}}
    with patch('apps.payments.stripe_adapter.create_payout', side_effect=_payout):
        yield call_count


@pytest.fixture
def mock_paypal_verify_ok():
    with patch('apps.payments.paypal_adapter.verify_webhook',
               return_value={'success': True}):
        yield


@pytest.fixture
def mock_invoice():
    """Mock S3 upload and PDF generation — we test logic not PDF rendering."""
    mock_inv = MagicMock()
    mock_inv.invoice_number = f'INV-{timezone.now().year}-00001'
    mock_inv.pdf_url = 'https://s3.fake/invoices/INV-2026-00001.pdf'
    with patch('apps.payments.invoice_generator.build_invoice_pdf', return_value=b'%PDF-fake'):
        with patch('apps.payments.invoice_generator.upload_invoice_to_s3',
                   return_value=mock_inv.pdf_url):
            with patch('apps.notifications.email_service.send_invoice_email', return_value=True):
                yield mock_inv


@pytest.fixture
def mock_send_notification():
    with patch('apps.notifications.services.send_notification') as m:
        yield m
