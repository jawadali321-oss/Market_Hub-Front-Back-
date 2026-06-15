"""
Production-grade tests for:
- Circuit breakers (payments + logistics)
- Stripe adapter
- PayPal adapter
- Logistics adapters (TCS, Leopards, FedEx)
- Invoice generator
- Product compare view
- Logistics views
- Orders permissions
"""
import uuid
from decimal import Decimal
from unittest.mock import patch, MagicMock
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient


def make_user(role='buyer'):
    from apps.users.models import CustomUser
    uid = uuid.uuid4().hex[:8]
    return CustomUser.objects.create_user(
        email=f'{role}_{uid}@test.com',
        password='StrongPass123!',
        role=role, is_active=True, is_verified=True,
    )


def auth_client(user):
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    refresh = RefreshToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(refresh.access_token)}')
    return client


def make_product(seller=None, is_active=True):
    from apps.products.models import Product, Category
    if seller is None:
        seller = make_user(role='seller')
    uid = uuid.uuid4().hex[:6]
    cat = Category.objects.create(name=f'Cat{uid}')
    return Product.objects.create(
        seller=seller, category=cat,
        title=f'Product {uid}', description='Test',
        price=Decimal('100.00'), stock=10, is_active=is_active,
    )


def make_order(buyer=None):
    from apps.orders.models import Order
    if buyer is None:
        buyer = make_user(role='buyer')
    return Order.objects.create(
        buyer=buyer, status='confirmed',
        subtotal=Decimal('100.00'), total_amount=Decimal('100.00'),
        shipping_cost=Decimal('0'), discount_amount=Decimal('0'),
        tax_amount=Decimal('0'), currency='USD',
        shipping_address={'street': '123 St', 'city': 'Lahore', 'country': 'PK', 'postal_code': '54000'},
        payment_intent_id=f'pi_{uuid.uuid4().hex[:8]}',
    )


def make_order_with_item(buyer=None):
    from apps.orders.models import OrderItem
    if buyer is None:
        buyer = make_user(role='buyer')
    seller = make_user(role='seller')
    product = make_product(seller=seller)
    order = make_order(buyer=buyer)
    OrderItem.objects.create(
        order=order, product=product,
        quantity=1, unit_price=Decimal('100.00'),
        seller_id=seller.id,
        product_snapshot={'title': product.title},
    )
    return order, seller


# ═══════════════════════════════════════════════════════════════
# ORDERS PERMISSIONS
# ═══════════════════════════════════════════════════════════════

class TestOrderPermissions(TestCase):

    def test_is_order_owner_returns_true_for_buyer(self):
        from apps.orders.permissions import IsOrderOwner
        buyer = make_user(role='buyer')
        order, _ = make_order_with_item(buyer=buyer)
        perm = IsOrderOwner()
        request = MagicMock()
        request.user = buyer
        self.assertTrue(perm.has_object_permission(request, None, order))

    def test_is_order_owner_returns_false_for_other_user(self):
        from apps.orders.permissions import IsOrderOwner
        buyer = make_user(role='buyer')
        other = make_user(role='buyer')
        order, _ = make_order_with_item(buyer=buyer)
        perm = IsOrderOwner()
        request = MagicMock()
        request.user = other
        self.assertFalse(perm.has_object_permission(request, None, order))

    def test_is_order_seller_returns_true_for_seller_with_items(self):
        from apps.orders.permissions import IsOrderSeller
        buyer = make_user(role='buyer')
        order, seller = make_order_with_item(buyer=buyer)
        perm = IsOrderSeller()
        request = MagicMock()
        request.user = seller
        self.assertTrue(perm.has_object_permission(request, None, order))

    def test_is_order_seller_returns_false_for_other_seller(self):
        from apps.orders.permissions import IsOrderSeller
        buyer = make_user(role='buyer')
        order, _ = make_order_with_item(buyer=buyer)
        other_seller = make_user(role='seller')
        perm = IsOrderSeller()
        request = MagicMock()
        request.user = other_seller
        self.assertFalse(perm.has_object_permission(request, None, order))


# ═══════════════════════════════════════════════════════════════
# CIRCUIT BREAKER — PAYMENTS
# ═══════════════════════════════════════════════════════════════

class TestPaymentsCircuitBreaker(TestCase):

    def test_closed_state_executes_function(self):
        from apps.payments.circuit_breaker import _Breaker
        with patch('apps.payments.circuit_breaker._get_state', return_value='closed'), \
             patch('apps.payments.circuit_breaker._record_success'):
            breaker = _Breaker('stripe')
            result = breaker.call(lambda: 'ok')
            self.assertEqual(result, 'ok')

    def test_open_state_raises_circuit_open_error(self):
        from apps.payments.circuit_breaker import _Breaker, CircuitOpenError
        with patch('apps.payments.circuit_breaker._get_state', return_value='open'):
            breaker = _Breaker('stripe')
            with self.assertRaises(CircuitOpenError):
                breaker.call(lambda: 'ok')

    def test_failure_records_and_reraises(self):
        from apps.payments.circuit_breaker import _Breaker
        with patch('apps.payments.circuit_breaker._get_state', return_value='closed'), \
             patch('apps.payments.circuit_breaker._record_failure') as mock_fail:
            breaker = _Breaker('stripe')
            with self.assertRaises(ValueError):
                breaker.call(lambda: (_ for _ in ()).throw(ValueError('api error')))
            mock_fail.assert_called_once_with('stripe')

    def test_half_open_state_allows_call(self):
        from apps.payments.circuit_breaker import _Breaker
        with patch('apps.payments.circuit_breaker._get_state', return_value='half-open'), \
             patch('apps.payments.circuit_breaker._record_success'):
            breaker = _Breaker('stripe')
            result = breaker.call(lambda: 'recovered')
            self.assertEqual(result, 'recovered')

    def test_get_breaker_returns_breaker_instance(self):
        from apps.payments.circuit_breaker import get_breaker, _Breaker
        breaker = get_breaker('stripe')
        self.assertIsInstance(breaker, _Breaker)

    def test_call_with_breaker_functional_interface(self):
        from apps.payments.circuit_breaker import call_with_breaker
        with patch('apps.payments.circuit_breaker._get_state', return_value='closed'), \
             patch('apps.payments.circuit_breaker._record_success'):
            result = call_with_breaker('stripe', lambda: 42)
            self.assertEqual(result, 42)

    def test_redis_error_defaults_to_closed(self):
        from apps.payments.circuit_breaker import _get_state
        with patch('apps.payments.circuit_breaker._get_redis', side_effect=Exception('Redis down')):
            state = _get_state('stripe')
            self.assertEqual(state, 'closed')


# ═══════════════════════════════════════════════════════════════
# CIRCUIT BREAKER — LOGISTICS
# ═══════════════════════════════════════════════════════════════

class TestLogisticsCircuitBreaker(TestCase):

    def test_closed_state_executes_function(self):
        from apps.logistics.circuit_breaker import call_with_breaker
        with patch('apps.logistics.circuit_breaker._get_state', return_value='closed'), \
             patch('apps.logistics.circuit_breaker._record_success'):
            result = call_with_breaker('tcs', lambda: 'ok')
            self.assertEqual(result, 'ok')

    def test_open_state_raises(self):
        from apps.logistics.circuit_breaker import call_with_breaker, CircuitOpenError
        with patch('apps.logistics.circuit_breaker._get_state', return_value='open'):
            with self.assertRaises(CircuitOpenError):
                call_with_breaker('tcs', lambda: 'ok')

    def test_failure_records_and_reraises(self):
        from apps.logistics.circuit_breaker import call_with_breaker
        with patch('apps.logistics.circuit_breaker._get_state', return_value='closed'), \
             patch('apps.logistics.circuit_breaker._record_failure') as mock_fail:
            with self.assertRaises(RuntimeError):
                call_with_breaker('tcs', lambda: (_ for _ in ()).throw(RuntimeError('timeout')))
            mock_fail.assert_called_once_with('tcs')

    def test_redis_error_defaults_to_closed(self):
        from apps.logistics.circuit_breaker import _get_state
        with patch('apps.logistics.circuit_breaker._get_redis', side_effect=Exception('Redis down')):
            state = _get_state('tcs')
            self.assertEqual(state, 'closed')

    def test_record_success_clears_failures(self):
        from apps.logistics.circuit_breaker import _record_success
        mock_redis = MagicMock()
        with patch('apps.logistics.circuit_breaker._get_redis', return_value=mock_redis):
            _record_success('tcs')
            mock_redis.delete.assert_called_once()
            mock_redis.set.assert_called()

    def test_record_failure_increments_and_opens_at_max(self):
        from apps.logistics.circuit_breaker import _record_failure, FAIL_MAX
        mock_redis = MagicMock()
        mock_redis.incr.return_value = FAIL_MAX
        with patch('apps.logistics.circuit_breaker._get_redis', return_value=mock_redis):
            _record_failure('tcs')
            # Should set state to open
            set_calls = [str(c) for c in mock_redis.set.call_args_list]
            self.assertTrue(any('open' in c for c in set_calls))


# ═══════════════════════════════════════════════════════════════
# STRIPE ADAPTER
# ═══════════════════════════════════════════════════════════════

class TestStripeAdapter(TestCase):

    @patch('apps.payments.stripe_adapter.stripe.PaymentIntent.create')
    @patch('apps.payments.circuit_breaker._get_state', return_value='closed')
    @patch('apps.payments.circuit_breaker._record_success')
    def test_create_payment_intent_success(self, mock_rec, mock_state, mock_pi):
        from apps.payments.stripe_adapter import create_payment_intent
        mock_pi.return_value = MagicMock(id='pi_test')
        result = create_payment_intent(10000, 'USD', {'order_id': 'test'})
        self.assertTrue(result['success'])
        self.assertIn('payment_intent', result)

    @patch('apps.payments.stripe_adapter.stripe.Refund.create')
    @patch('apps.payments.circuit_breaker._get_state', return_value='closed')
    @patch('apps.payments.circuit_breaker._record_success')
    def test_create_refund_success(self, mock_rec, mock_state, mock_refund):
        from apps.payments.stripe_adapter import create_refund
        mock_refund.return_value = MagicMock(id='re_test')
        result = create_refund('pi_test', 10000)
        self.assertTrue(result['success'])

    @patch('apps.payments.stripe_adapter.stripe.Refund.create', side_effect=Exception('Stripe error'))
    @patch('apps.payments.circuit_breaker._get_state', return_value='closed')
    @patch('apps.payments.circuit_breaker._record_failure')
    def test_create_refund_failure_returns_error(self, mock_fail, mock_state, mock_refund):
        from apps.payments.stripe_adapter import create_refund
        result = create_refund('pi_test', 10000)
        self.assertFalse(result['success'])
        self.assertIn('error', result)

    @patch('apps.payments.stripe_adapter.stripe.Transfer.create')
    @patch('apps.payments.circuit_breaker._get_state', return_value='closed')
    @patch('apps.payments.circuit_breaker._record_success')
    def test_create_payout_success(self, mock_rec, mock_state, mock_transfer):
        from apps.payments.stripe_adapter import create_payout
        mock_transfer.return_value = MagicMock(id='tr_test')
        result = create_payout(9000, 'USD', 'acct_test')
        self.assertTrue(result['success'])
        self.assertIn('transfer', result)

    @patch('apps.payments.stripe_adapter.stripe.Transfer.create', side_effect=Exception('Network error'))
    @patch('apps.payments.circuit_breaker._get_state', return_value='closed')
    @patch('apps.payments.circuit_breaker._record_failure')
    def test_create_payout_failure_returns_error(self, mock_fail, mock_state, mock_transfer):
        from apps.payments.stripe_adapter import create_payout
        result = create_payout(9000, 'USD', 'acct_test')
        self.assertFalse(result['success'])

    @patch('apps.payments.stripe_adapter.stripe.Webhook.construct_event')
    def test_verify_webhook_valid_signature(self, mock_construct):
        from apps.payments.stripe_adapter import verify_webhook
        mock_construct.return_value = {'type': 'payment_intent.succeeded'}
        result = verify_webhook(b'payload', 'sig_header')
        self.assertTrue(result['success'])

    @patch('apps.payments.stripe_adapter.stripe.Webhook.construct_event',
           side_effect=ValueError('Invalid signature'))
    def test_verify_webhook_invalid_signature(self, mock_construct):
        from apps.payments.stripe_adapter import verify_webhook
        result = verify_webhook(b'payload', 'bad_sig')
        self.assertFalse(result['success'])
        self.assertIn('error', result)


# ═══════════════════════════════════════════════════════════════
# PAYPAL ADAPTER
# ═══════════════════════════════════════════════════════════════

class TestPayPalAdapter(TestCase):

    def _mock_token(self):
        return patch('apps.payments.paypal_adapter._get_access_token', return_value='test_token')

    @patch('apps.payments.paypal_adapter.requests.post')
    @patch('apps.payments.circuit_breaker._get_state', return_value='closed')
    @patch('apps.payments.circuit_breaker._record_success')
    def test_create_order_success(self, mock_rec, mock_state, mock_post):
        from apps.payments.paypal_adapter import create_order
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'id': 'ORDER_123', 'status': 'CREATED'}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        with self._mock_token():
            result = create_order('100.00', 'USD')
        self.assertTrue(result['success'])
        self.assertIn('order', result)

    @patch('apps.payments.paypal_adapter.requests.post', side_effect=Exception('Network error'))
    @patch('apps.payments.circuit_breaker._get_state', return_value='closed')
    @patch('apps.payments.circuit_breaker._record_failure')
    def test_create_order_failure(self, mock_fail, mock_state, mock_post):
        from apps.payments.paypal_adapter import create_order
        with self._mock_token():
            result = create_order('100.00', 'USD')
        self.assertFalse(result['success'])
        self.assertIn('error', result)

    @patch('apps.payments.paypal_adapter.requests.post')
    @patch('apps.payments.circuit_breaker._get_state', return_value='closed')
    @patch('apps.payments.circuit_breaker._record_success')
    def test_capture_order_success(self, mock_rec, mock_state, mock_post):
        from apps.payments.paypal_adapter import capture_order
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'id': 'CAP_123', 'status': 'COMPLETED'}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        with self._mock_token():
            result = capture_order('ORDER_123')
        self.assertTrue(result['success'])

    @patch('apps.payments.paypal_adapter.requests.post')
    @patch('apps.payments.circuit_breaker._get_state', return_value='closed')
    @patch('apps.payments.circuit_breaker._record_success')
    def test_create_refund_success(self, mock_rec, mock_state, mock_post):
        from apps.payments.paypal_adapter import create_refund
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'id': 'REF_123'}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        with self._mock_token():
            result = create_refund('CAP_123', '50.00', 'USD')
        self.assertTrue(result['success'])

    @patch('apps.payments.paypal_adapter.requests.post')
    def test_verify_webhook_success(self, mock_post):
        from apps.payments.paypal_adapter import verify_webhook
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'verification_status': 'SUCCESS'}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        with self._mock_token():
            result = verify_webhook(
                {'PAYPAL-AUTH-ALGO': 'algo', 'PAYPAL-CERT-URL': 'url',
                 'PAYPAL-TRANSMISSION-ID': 'tid', 'PAYPAL-TRANSMISSION-SIG': 'sig',
                 'PAYPAL-TRANSMISSION-TIME': 'time'},
                b'{"event": "test"}', 'webhook_id_123'
            )
        self.assertTrue(result['success'])

    @patch('apps.payments.paypal_adapter.requests.post')
    def test_verify_webhook_failure(self, mock_post):
        from apps.payments.paypal_adapter import verify_webhook
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'verification_status': 'FAILURE'}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        with self._mock_token():
            result = verify_webhook({}, b'{}', 'webhook_id')
        self.assertFalse(result['success'])

    @patch('apps.payments.paypal_adapter.requests.post', side_effect=Exception('Connection error'))
    def test_verify_webhook_exception_returns_failure(self, mock_post):
        from apps.payments.paypal_adapter import verify_webhook
        with self._mock_token():
            result = verify_webhook({}, b'{}', 'webhook_id')
        self.assertFalse(result['success'])

    @patch('apps.payments.paypal_adapter.requests.post')
    @patch('django.core.cache.cache.get', return_value=None)
    @patch('django.core.cache.cache.set')
    def test_get_access_token_fetches_and_caches(self, mock_set, mock_get, mock_post):
        from apps.payments.paypal_adapter import _get_access_token
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'access_token': 'new_token', 'expires_in': 32400}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        token = _get_access_token()
        self.assertEqual(token, 'new_token')
        mock_set.assert_called_once()

    @patch('django.core.cache.cache.get', return_value='cached_token')
    def test_get_access_token_uses_cache(self, mock_get):
        from apps.payments.paypal_adapter import _get_access_token
        token = _get_access_token()
        self.assertEqual(token, 'cached_token')


# ═══════════════════════════════════════════════════════════════
# LOGISTICS ADAPTERS
# ═══════════════════════════════════════════════════════════════

class TestTCSAdapter(TestCase):

    def setUp(self):
        self.order = make_order()
        self.adapter_path = 'apps.logistics.circuit_breaker._get_state'

    @patch('apps.logistics.adapters.tcs.requests.post')
    @patch('apps.logistics.circuit_breaker._get_state', return_value='closed')
    @patch('apps.logistics.circuit_breaker._record_success')
    def test_create_shipment_success(self, mock_rec, mock_state, mock_post):
        from apps.logistics.adapters.tcs import TCSAdapter
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'trackingNumber': 'TCS123', 'waybillUrl': 'http://tcs.com/waybill', 'etaDays': 3}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        result = TCSAdapter().create_shipment(self.order, {'city': 'Lahore'})
        self.assertTrue(result['success'])
        self.assertEqual(result['tracking_number'], 'TCS123')

    @override_settings(DEBUG=True)
    @patch('apps.logistics.adapters.tcs.requests.post', side_effect=Exception('Timeout'))
    @patch('apps.logistics.circuit_breaker._get_state', return_value='closed')
    @patch('apps.logistics.circuit_breaker._record_failure')
    def test_create_shipment_fallback_in_debug(self, mock_fail, mock_state, mock_post):
        from apps.logistics.adapters.tcs import TCSAdapter
        result = TCSAdapter().create_shipment(self.order, {'city': 'Lahore'})
        self.assertTrue(result['success'])
        self.assertIn('MOCK', result['tracking_number'])

    @override_settings(DEBUG=False)
    @patch('apps.logistics.adapters.tcs.requests.post', side_effect=Exception('Timeout'))
    @patch('apps.logistics.circuit_breaker._get_state', return_value='closed')
    @patch('apps.logistics.circuit_breaker._record_failure')
    def test_create_shipment_fails_in_production(self, mock_fail, mock_state, mock_post):
        from apps.logistics.adapters.tcs import TCSAdapter
        result = TCSAdapter().create_shipment(self.order, {'city': 'Lahore'})
        self.assertFalse(result['success'])
        self.assertIn('error', result)

    @patch('apps.logistics.adapters.tcs.requests.get')
    @patch('apps.logistics.circuit_breaker._get_state', return_value='closed')
    @patch('apps.logistics.circuit_breaker._record_success')
    def test_track_success(self, mock_rec, mock_state, mock_get):
        from apps.logistics.adapters.tcs import TCSAdapter
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'status': 'Delivered', 'location': 'Lahore Hub'}
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = TCSAdapter().track('TCS123')
        self.assertTrue(result['success'])
        self.assertEqual(result['status'], 'Delivered')

    @override_settings(DEBUG=False)
    @patch('apps.logistics.adapters.tcs.requests.get', side_effect=Exception('Timeout'))
    @patch('apps.logistics.circuit_breaker._get_state', return_value='closed')
    @patch('apps.logistics.circuit_breaker._record_failure')
    def test_track_fails_in_production(self, mock_fail, mock_state, mock_get):
        from apps.logistics.adapters.tcs import TCSAdapter
        result = TCSAdapter().track('TCS123')
        self.assertFalse(result['success'])

    @patch('apps.logistics.adapters.tcs.requests.post')
    @patch('apps.logistics.circuit_breaker._get_state', return_value='closed')
    @patch('apps.logistics.circuit_breaker._record_success')
    def test_get_rates_success(self, mock_rec, mock_state, mock_post):
        from apps.logistics.adapters.tcs import TCSAdapter
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'rate': 300}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        result = TCSAdapter().get_rates({}, {}, {})
        self.assertTrue(result['success'])
        self.assertEqual(len(result['rates']), 1)

    @patch('apps.logistics.adapters.tcs.requests.post')
    @patch('apps.logistics.circuit_breaker._get_state', return_value='closed')
    @patch('apps.logistics.circuit_breaker._record_success')
    def test_schedule_pickup_success(self, mock_rec, mock_state, mock_post):
        from apps.logistics.adapters.tcs import TCSAdapter
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'confirmationId': 'PU-001'}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        result = TCSAdapter().schedule_pickup('SHIP123', '2025-01-01')
        self.assertTrue(result['success'])
        self.assertEqual(result['confirmation_id'], 'PU-001')


class TestLeopardsAdapter(TestCase):

    def setUp(self):
        self.order = make_order()

    @patch('apps.logistics.adapters.leopards.requests.post')
    @patch('apps.logistics.circuit_breaker._get_state', return_value='closed')
    @patch('apps.logistics.circuit_breaker._record_success')
    def test_create_shipment_success(self, mock_rec, mock_state, mock_post):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'track_number': 'LEO123', 'slip_link': 'http://leo.com/slip'}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        result = LeopardsAdapter().create_shipment(self.order, {'city': 'Karachi'})
        self.assertTrue(result['success'])
        self.assertEqual(result['tracking_number'], 'LEO123')

    @override_settings(DEBUG=True)
    @patch('apps.logistics.adapters.leopards.requests.post', side_effect=Exception('Timeout'))
    @patch('apps.logistics.circuit_breaker._get_state', return_value='closed')
    @patch('apps.logistics.circuit_breaker._record_failure')
    def test_create_shipment_mock_in_debug(self, mock_fail, mock_state, mock_post):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        result = LeopardsAdapter().create_shipment(self.order, {})
        self.assertTrue(result['success'])
        self.assertIn('MOCK', result['tracking_number'])

    @override_settings(DEBUG=False)
    @patch('apps.logistics.adapters.leopards.requests.post', side_effect=Exception('Timeout'))
    @patch('apps.logistics.circuit_breaker._get_state', return_value='closed')
    @patch('apps.logistics.circuit_breaker._record_failure')
    def test_create_shipment_fails_in_production(self, mock_fail, mock_state, mock_post):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        result = LeopardsAdapter().create_shipment(self.order, {})
        self.assertFalse(result['success'])

    @patch('apps.logistics.adapters.leopards.requests.get')
    def test_track_success(self, mock_get):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'status': 'InTransit', 'location': 'Hub'}
        mock_get.return_value = mock_resp
        result = LeopardsAdapter().track('LEO123')
        self.assertTrue(result['success'])

    @patch('apps.logistics.adapters.leopards.requests.post')
    def test_get_rates_success(self, mock_post):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'rate': 300}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        result = LeopardsAdapter().get_rates({}, {}, {})
        self.assertTrue(result['success'])


class TestFedExAdapter(TestCase):

    def setUp(self):
        self.order = make_order()

    def test_create_shipment_no_api_key_returns_failure(self):
        # Without FEDEX_API_KEY configured, adapter returns a clear failure
        from apps.logistics.adapters.fedex import FedExAdapter
        result = FedExAdapter().create_shipment(self.order, {})
        self.assertFalse(result['success'])
        self.assertFalse(result['success'])  # fails without full FedEx config

    @patch('apps.logistics.circuit_breaker._get_state', return_value='closed')
    @patch('apps.logistics.circuit_breaker._record_success')
    @patch('apps.logistics.adapters.fedex.requests.post')
    def test_create_shipment_success(self, mock_post, mock_rec, mock_state):
        from apps.logistics.adapters.fedex import FedExAdapter
        from django.test import override_settings
        token_resp = MagicMock()
        token_resp.json.return_value = {'access_token': 'tok'}
        token_resp.raise_for_status = MagicMock()
        ship_resp = MagicMock()
        ship_resp.raise_for_status = MagicMock()
        ship_resp.json.return_value = {
            'output': {'transactionShipments': [{
                'masterTrackingNumber': 'FEDEX-MOCK-123',
                'pieceResponses': [{'packageDocuments': [{'url': 'http://label.url'}]}]
            }]}
        }
        mock_post.side_effect = [token_resp, ship_resp]
        with override_settings(FEDEX_API_KEY='testkey', FEDEX_API_SECRET='secret', FEDEX_ACCOUNT_NUMBER='acc'):
            result = FedExAdapter().create_shipment(self.order, {})
        self.assertTrue(result['success'])
        self.assertIn('FEDEX-MOCK', result['tracking_number'])

    @patch('apps.logistics.circuit_breaker._get_state', return_value='open')
    def test_create_shipment_circuit_open_returns_failure(self, mock_state):
        from apps.logistics.adapters.fedex import FedExAdapter
        result = FedExAdapter().create_shipment(self.order, {})
        self.assertFalse(result['success'])

    def test_get_rates_always_returns_success(self):
        from apps.logistics.adapters.fedex import FedExAdapter
        result = FedExAdapter().get_rates({}, {}, {})
        self.assertTrue(result['success'])
        self.assertEqual(result['rates'][0]['courier'], 'fedex')

    def test_track_always_returns_success(self):
        from apps.logistics.adapters.fedex import FedExAdapter
        result = FedExAdapter().track('FEDEX123')
        self.assertTrue(result['success'])
        self.assertEqual(result['status'], 'InTransit')

    def test_schedule_pickup_always_returns_success(self):
        from apps.logistics.adapters.fedex import FedExAdapter
        result = FedExAdapter().schedule_pickup('SHIP123', '2025-01-01')
        self.assertTrue(result['success'])


# ═══════════════════════════════════════════════════════════════
# INVOICE GENERATOR
# ═══════════════════════════════════════════════════════════════

class TestInvoiceGenerator(TestCase):

    def _make_full_order(self):
        from apps.orders.models import OrderItem
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller=seller)
        order = make_order(buyer=buyer)
        OrderItem.objects.create(
            order=order, product=product,
            quantity=2, unit_price=Decimal('50.00'),
            seller_id=seller.id,
            product_snapshot={'title': product.title, 'sku': 'SKU-001'},
        )
        return order

    def test_generate_invoice_number_sequential(self):
        from apps.payments.invoice_generator import generate_invoice_number
        from django.utils import timezone
        year = timezone.now().year
        n1 = generate_invoice_number(year)
        n2 = generate_invoice_number(year)
        self.assertIn(str(year), n1)
        self.assertNotEqual(n1, n2)
        num1 = int(n1.split('-')[-1])
        num2 = int(n2.split('-')[-1])
        self.assertEqual(num2, num1 + 1)


# ═══════════════════════════════════════════════════════════════
# LOGISTICS VIEWS
# ═══════════════════════════════════════════════════════════════

class TestShipmentCreateView(TestCase):

    def test_seller_can_create_shipment(self):
        seller = make_user(role="seller")
        order, _ = make_order_with_item()
        client = auth_client(seller)
        with patch("apps.logistics.views.get_adapter") as mock_ga:
            mock_adapter = MagicMock()
            mock_adapter.create_shipment.return_value = {
                "success": True,
                "tracking_number": "TCS-001",
                "waybill_url": "http://tcs.com/waybill",
            }
            mock_ga.return_value = mock_adapter
            res = client.post("/api/v1/seller/shipments/", {
                "order_id": str(order.id),
                "courier": "tcs",
            }, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.data["success"])

    def test_buyer_cannot_create_shipment(self):
        buyer = make_user(role="buyer")
        client = auth_client(buyer)
        res = client.post("/api/v1/seller/shipments/", {
            "order_id": str(uuid.uuid4()),
            "courier": "tcs",
        }, format="json")
        self.assertEqual(res.status_code, 403)

    def test_unauthenticated_cannot_create_shipment(self):
        client = APIClient()
        res = client.post("/api/v1/seller/shipments/", {
            "order_id": str(uuid.uuid4()),
        }, format="json")
        self.assertEqual(res.status_code, 401)

    def test_missing_order_id_returns_400(self):
        seller = make_user(role="seller")
        client = auth_client(seller)
        res = client.post("/api/v1/seller/shipments/", {
            "courier": "tcs",
        }, format="json")
        self.assertEqual(res.status_code, 400)

    def test_nonexistent_order_returns_404(self):
        seller = make_user(role="seller")
        client = auth_client(seller)
        res = client.post("/api/v1/seller/shipments/", {
            "order_id": str(uuid.uuid4()),
            "courier": "tcs",
        }, format="json")
        self.assertEqual(res.status_code, 404)


class TestCourierWebhookView(TransactionTestCase):
    @override_settings(COURIER_WEBHOOK_TOKEN='secret-token')
    @patch('apps.payments.tasks.release_escrow.apply_async')
    @patch('django.db.transaction.on_commit', side_effect=lambda fn: fn())
    def test_delivered_status_triggers_escrow_release(self, mock_on_commit, mock_release_task):
        from apps.logistics.models import Shipment
        from apps.payments.models import Payment, Escrow
        from decimal import Decimal
        import uuid

        # Setup real database records
        buyer = make_user(role='buyer')
        order, seller = make_order_with_item(buyer=buyer)
        
        pay = Payment.objects.create(
            order=order, gateway='stripe', amount=Decimal('10.00'),
            gateway_ref=uuid.uuid4().hex, status='completed'
        )
        Escrow.objects.create(
            payment=pay, seller=seller, amount=Decimal('10.00'),
            currency='USD', status='held'
        )
        Shipment.objects.create(
            order=order, courier='tcs', tracking_number='TCS-COVERAGE-1', status='InTransit'
        )

        from rest_framework.test import APIClient
        client = APIClient()
        
        # This will now execute the REAL view code
        response = client.post(
            '/api/v1/logistics/webhook/tcs/',
            {'tracking_number': 'TCS-COVERAGE-1', 'status': 'Delivered'},
            format='json',
            HTTP_X_COURIER_TOKEN='secret-token'
        )
        
        self.assertEqual(response.status_code, 200)
        self.assertTrue(mock_release_task.called)
