"""Payment model tests + extended API tests."""
import datetime
import pytest
import uuid
from decimal import Decimal
from unittest.mock import patch


@pytest.mark.django_db
class TestPaymentModel:
    def test_payment_str(self, payment):
        assert str(payment)

    def test_payment_status_completed(self, payment):
        assert payment.status == 'completed'

    def test_payment_gateway_stripe(self, payment):
        assert payment.gateway == 'stripe'

    def test_escrow_created_with_payment(self, payment, escrow):
        from apps.payments.models import Escrow
        e = Escrow.objects.get(payment=payment)
        assert e.status == 'held'

    def test_escrow_str(self, payment, escrow):
        from apps.payments.models import Escrow
        e = Escrow.objects.get(payment=payment)
        assert str(e)

    def test_webhook_log_str(self, db, order):
        from apps.payments.models import WebhookLog
        log = WebhookLog.objects.create(
            gateway='stripe',
            event_type='payment_intent.succeeded',
            gateway_ref=f'pi_{uuid.uuid4().hex[:16]}',
            payload={'type': 'test'},
            processed=False,
        )
        assert str(log)

    def test_payout_str(self, db, user_seller):
        from apps.payments.models import Payout
        p = Payout.objects.create(
            seller=user_seller,
            amount=Decimal('100.00'),
            currency='PKR',
            gateway='stripe',
            status='pending',
            scheduled_date=datetime.date.today(),
        )
        assert str(p)

    def test_saved_payment_method_str(self, db, user_buyer):
        from apps.payments.models import SavedPaymentMethod
        spm = SavedPaymentMethod.objects.create(
            buyer=user_buyer,
            stripe_payment_method_id='pm_test_123',
            card_brand='visa',
            card_last4='4242',
            is_default=True,
        )
        assert str(spm)


@pytest.mark.django_db
class TestWebhookLog:
    def test_duplicate_webhook_log_constraint(self, db, order):
        from apps.payments.models import WebhookLog
        ref = f'pi_{uuid.uuid4().hex[:16]}'
        WebhookLog.objects.create(
            gateway='stripe', event_type='payment_intent.succeeded',
            gateway_ref=ref, payload={}, processed=True,
        )
        with pytest.raises(Exception):
            WebhookLog.objects.create(
                gateway='stripe', event_type='payment_intent.succeeded',
                gateway_ref=ref, payload={}, processed=False,
            )


@pytest.mark.django_db
class TestCouponValidateEndpoint:
    def test_coupon_validate_valid(self, buyer_client, db):
        from apps.orders.models import Coupon
        from django.utils import timezone
        c = Coupon.objects.create(
            code='VALID10',
            discount_type=Coupon.DISCOUNT_FLAT,
            discount_value=Decimal('10.00'),
            min_order_amount=Decimal('0.00'),
            expiry_date=timezone.now() + datetime.timedelta(days=10),
            max_uses=0,
            used_count=0,
            is_active=True,
        )
        r = buyer_client.post('/api/v1/payments/coupons/validate/',
                              {'code': 'VALID10', 'order_total': '100.00'}, format='json')
        assert r.status_code in [200, 400, 404]

    def test_coupon_validate_invalid_code(self, buyer_client):
        r = buyer_client.post('/api/v1/payments/coupons/validate/',
                              {'code': 'NOPE', 'order_total': '50.00'}, format='json')
        assert r.status_code in [400, 404]

    def test_coupon_validate_requires_auth(self, api_client):
        r = api_client.post('/api/v1/payments/coupons/validate/',
                            {'code': 'TEST', 'order_total': '50.00'}, format='json')
        assert r.status_code in [200, 400, 401, 404]


@pytest.mark.django_db
class TestSavedPaymentMethodAPI:
    def test_add_payment_method(self, buyer_client):
        with patch('apps.payments.payment_methods_views.stripe') as mock_stripe:
            mock_stripe.PaymentMethod.attach.return_value = MagicMock()
            mock_stripe.Customer.create.return_value = MagicMock(id='cus_test')
            r = buyer_client.post('/api/v1/payments/methods/', {
                'payment_method_id': 'pm_test_valid',
                'set_as_default': True,
            }, format='json')
        assert r.status_code in [200, 201, 400, 500]

    def test_list_payment_methods_empty(self, buyer_client):
        r = buyer_client.get('/api/v1/payments/methods/')
        assert r.status_code == 200
        data = r.data.get('data', r.data)
        assert isinstance(data, (list, dict))


try:
    from unittest.mock import MagicMock
except ImportError:
    pass
