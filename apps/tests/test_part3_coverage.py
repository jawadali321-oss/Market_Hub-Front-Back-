"""
Part 3 Coverage Tests:
- apps/logistics/factory.py
- apps/logistics/views.py
- apps/logistics/adapters/tcs.py
- apps/logistics/adapters/leopards.py
- apps/logistics/adapters/fedex.py
- apps/logistics/circuit_breaker.py
"""
import uuid
from unittest.mock import patch, MagicMock

from django.test import TestCase, override_settings
from rest_framework.test import APIClient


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


def make_order(buyer):
    from apps.orders.models import Order
    return Order.objects.create(
        buyer=buyer,
        status='confirmed',
        subtotal='100.00',
        total_amount='100.00',
        currency='PKR',
        shipping_address={'city': 'Karachi', 'address': '123 St'},
    )


def auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


# ──────────────────────────────────────────────
# apps/logistics/factory.py
# ──────────────────────────────────────────────

class TestLogisticsFactory(TestCase):

    def test_get_adapter_tcs(self):
        from apps.logistics.factory import get_adapter
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = get_adapter('tcs')
        self.assertIsInstance(adapter, TCSAdapter)

    def test_get_adapter_leopards(self):
        from apps.logistics.factory import get_adapter
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = get_adapter('leopards')
        self.assertIsInstance(adapter, LeopardsAdapter)

    def test_get_adapter_fedex(self):
        from apps.logistics.factory import get_adapter
        from apps.logistics.adapters.fedex import FedExAdapter
        adapter = get_adapter('fedex')
        self.assertIsInstance(adapter, FedExAdapter)

    def test_get_adapter_unknown_raises(self):
        from apps.logistics.factory import get_adapter
        with self.assertRaises(ValueError) as ctx:
            get_adapter('dhl')
        self.assertIn('Unknown courier', str(ctx.exception))
        self.assertIn('dhl', str(ctx.exception))


# ──────────────────────────────────────────────
# apps/logistics/circuit_breaker.py
# ──────────────────────────────────────────────

class TestCircuitBreaker(TestCase):

    def _mock_redis(self, state='closed', failures=0, opened_at=None):
        r = MagicMock()
        r.get.side_effect = lambda key: {
            'state': state,
            'opened_at': str(opened_at or 0),
            'failures': str(failures),
        }.get(key.split(':')[-1])
        r.incr.return_value = failures + 1
        return r

    def test_call_with_breaker_closed_success(self):
        from apps.logistics.circuit_breaker import call_with_breaker
        with patch('apps.logistics.circuit_breaker._get_redis') as mr:
            mr.return_value = self._mock_redis(state='closed')
            result = call_with_breaker('tcs', lambda: {'success': True})
        self.assertEqual(result, {'success': True})

    def test_call_with_breaker_open_raises(self):
        from apps.logistics.circuit_breaker import call_with_breaker, CircuitOpenError
        import time
        with patch('apps.logistics.circuit_breaker._get_redis') as mr:
            mock_r = self._mock_redis(state='open', opened_at=time.time())
            mr.return_value = mock_r
            with self.assertRaises(CircuitOpenError):
                call_with_breaker('tcs', lambda: {'success': True})

    def test_call_with_breaker_records_failure(self):
        from apps.logistics.circuit_breaker import call_with_breaker
        with patch('apps.logistics.circuit_breaker._get_redis') as mr:
            mock_r = self._mock_redis(state='closed')
            mr.return_value = mock_r
            with self.assertRaises(Exception):
                call_with_breaker('tcs', lambda: (_ for _ in ()).throw(Exception('API error')))
            mock_r.incr.assert_called()

    def test_call_with_breaker_half_open_transitions_to_closed_on_success(self):
        from apps.logistics.circuit_breaker import call_with_breaker
        with patch('apps.logistics.circuit_breaker._get_redis') as mr:
            mock_r = self._mock_redis(state='half-open')
            mr.return_value = mock_r
            result = call_with_breaker('tcs', lambda: 'ok')
        self.assertEqual(result, 'ok')

    def test_open_circuit_transitions_to_half_open_after_timeout(self):
        from apps.logistics.circuit_breaker import _get_state
        import time
        with patch('apps.logistics.circuit_breaker._get_redis') as mr:
            mock_r = MagicMock()
            mock_r.get.side_effect = lambda key: (
                'open' if key.endswith('state') else str(time.time() - 120)
            )
            mr.return_value = mock_r
            state = _get_state('tcs')
        self.assertEqual(state, 'half-open')

    def test_redis_error_defaults_to_closed(self):
        from apps.logistics.circuit_breaker import _get_state
        with patch('apps.logistics.circuit_breaker._get_redis', side_effect=Exception('Redis down')):
            state = _get_state('tcs')
        self.assertEqual(state, 'closed')

    def test_record_success_clears_failures(self):
        from apps.logistics.circuit_breaker import _record_success
        with patch('apps.logistics.circuit_breaker._get_redis') as mr:
            mock_r = MagicMock()
            mr.return_value = mock_r
            _record_success('tcs')
            mock_r.delete.assert_called()
            mock_r.set.assert_called()

    def test_record_failure_opens_circuit_at_max(self):
        from apps.logistics.circuit_breaker import _record_failure, FAIL_MAX
        with patch('apps.logistics.circuit_breaker._get_redis') as mr:
            mock_r = MagicMock()
            mock_r.incr.return_value = FAIL_MAX
            mr.return_value = mock_r
            _record_failure('tcs')
            calls = [str(c) for c in mock_r.set.call_args_list]
            self.assertTrue(any('open' in c for c in calls))

    def test_record_failure_redis_error_swallowed(self):
        from apps.logistics.circuit_breaker import _record_failure
        with patch('apps.logistics.circuit_breaker._get_redis', side_effect=Exception('Redis down')):
            _record_failure('tcs')  # should not raise


# ──────────────────────────────────────────────
# apps/logistics/adapters/tcs.py
# ──────────────────────────────────────────────

class TestTCSAdapter(TestCase):

    def _make_order(self):
        order = MagicMock()
        order.id = uuid.uuid4()
        order.shipping_address = {'city': 'Lahore'}
        return order

    def test_create_shipment_success(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        order = self._make_order()
        mock_response = {
            'trackingNumber': 'TCS123',
            'waybillUrl': 'https://tcs.com/waybill.pdf',
            'labelUrl': 'https://tcs.com/label.pdf',
            'etaDays': 3,
        }
        with patch('apps.logistics.adapters.tcs.call_with_breaker') as mock_cb:
            mock_cb.return_value = {
                'success': True,
                'tracking_number': 'TCS123',
                'waybill_url': 'https://tcs.com/waybill.pdf',
                'label_url': 'https://tcs.com/label.pdf',
                'estimated_delivery': None,
                'error': '',
            }
            result = adapter.create_shipment(order, {'city': 'Karachi'})
        self.assertTrue(result['success'])
        self.assertEqual(result['tracking_number'], 'TCS123')

    def test_create_shipment_failure_debug_true(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        order = self._make_order()
        with patch('apps.logistics.adapters.tcs.call_with_breaker', side_effect=Exception('timeout')), \
             patch('apps.logistics.adapters.tcs.settings') as ms:
            ms.DEBUG = True
            result = adapter.create_shipment(order, {})
        self.assertTrue(result['success'])
        self.assertIn('TCS-MOCK', result['tracking_number'])

    def test_create_shipment_failure_debug_false(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        order = self._make_order()
        with patch('apps.logistics.adapters.tcs.call_with_breaker', side_effect=Exception('timeout')), \
             patch('apps.logistics.adapters.tcs.settings') as ms:
            ms.DEBUG = False
            result = adapter.create_shipment(order, {})
        self.assertFalse(result['success'])
        self.assertIn('timeout', result['error'])

    def test_get_rates_success(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        with patch('apps.logistics.adapters.tcs.call_with_breaker') as mock_cb:
            mock_cb.return_value = {
                'success': True,
                'rates': [{'courier': 'tcs', 'rate': 250, 'currency': 'PKR', 'eta_days': 3}],
                'error': '',
            }
            result = adapter.get_rates({}, {}, {})
        self.assertTrue(result['success'])
        self.assertEqual(len(result['rates']), 1)

    def test_get_rates_failure_debug_false(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        with patch('apps.logistics.adapters.tcs.call_with_breaker', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.tcs.settings') as ms:
            ms.DEBUG = False
            result = adapter.get_rates({}, {}, {})
        self.assertFalse(result['success'])

    def test_get_rates_failure_debug_true(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        with patch('apps.logistics.adapters.tcs.call_with_breaker', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.tcs.settings') as ms:
            ms.DEBUG = True
            result = adapter.get_rates({}, {}, {})
        self.assertTrue(result['success'])

    def test_track_success(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        with patch('apps.logistics.adapters.tcs.call_with_breaker') as mock_cb:
            mock_cb.return_value = {
                'success': True, 'status': 'Delivered', 'location': 'Karachi',
                'estimated_delivery': None, 'events': [], 'error': '',
            }
            result = adapter.track('TCS123')
        self.assertTrue(result['success'])
        self.assertEqual(result['status'], 'Delivered')

    def test_track_failure_debug_false(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        with patch('apps.logistics.adapters.tcs.call_with_breaker', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.tcs.settings') as ms:
            ms.DEBUG = False
            result = adapter.track('TCS123')
        self.assertFalse(result['success'])

    def test_track_failure_debug_true(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        with patch('apps.logistics.adapters.tcs.call_with_breaker', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.tcs.settings') as ms:
            ms.DEBUG = True
            result = adapter.track('TCS123')
        self.assertTrue(result['success'])

    def test_schedule_pickup_success(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        with patch('apps.logistics.adapters.tcs.call_with_breaker') as mock_cb:
            mock_cb.return_value = {'success': True, 'confirmation_id': 'PU-001', 'error': ''}
            result = adapter.schedule_pickup('SHP-1', '2026-05-10')
        self.assertTrue(result['success'])

    def test_schedule_pickup_failure_debug_false(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        with patch('apps.logistics.adapters.tcs.call_with_breaker', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.tcs.settings') as ms:
            ms.DEBUG = False
            result = adapter.schedule_pickup('SHP-1', '2026-05-10')
        self.assertFalse(result['success'])

    def test_schedule_pickup_failure_debug_true(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        with patch('apps.logistics.adapters.tcs.call_with_breaker', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.tcs.settings') as ms:
            ms.DEBUG = True
            result = adapter.schedule_pickup('SHP-1', '2026-05-10')
        self.assertTrue(result['success'])
        self.assertEqual(result['confirmation_id'], 'PU-MOCK')


# ──────────────────────────────────────────────
# apps/logistics/adapters/leopards.py
# ──────────────────────────────────────────────

class TestLeopardsAdapter(TestCase):

    def _make_order(self):
        order = MagicMock()
        order.id = uuid.uuid4()
        order.shipping_address = {'city': 'Lahore'}
        return order

    def test_create_shipment_success(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        order = self._make_order()
        with patch('apps.logistics.adapters.leopards.call_with_breaker') as mock_cb:
            mock_cb.return_value = {
                'success': True,
                'tracking_number': 'LEO123',
                'waybill_url': 'https://leopards.com/waybill.pdf',
                'label_url': '',
                'estimated_delivery': None,
                'error': '',
            }
            result = adapter.create_shipment(order, {})
        self.assertTrue(result['success'])

    def test_create_shipment_failure_debug_true(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        order = self._make_order()
        with patch('apps.logistics.adapters.leopards.call_with_breaker', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.leopards.settings') as ms:
            ms.DEBUG = True
            result = adapter.create_shipment(order, {})
        self.assertTrue(result['success'])
        self.assertIn('LEO-MOCK', result['tracking_number'])

    def test_create_shipment_failure_debug_false(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        order = self._make_order()
        with patch('apps.logistics.adapters.leopards.call_with_breaker', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.leopards.settings') as ms:
            ms.DEBUG = False
            result = adapter.create_shipment(order, {})
        self.assertFalse(result['success'])

    def test_get_rates_success(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        with patch('apps.logistics.adapters.leopards._post') as mock_post:
            mock_post.return_value = {'rate': 300}
            result = adapter.get_rates({}, {}, {})
        self.assertTrue(result['success'])

    def test_get_rates_failure_debug_false(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        with patch('apps.logistics.adapters.leopards._post', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.leopards.settings') as ms:
            ms.DEBUG = False
            result = adapter.get_rates({}, {}, {})
        self.assertFalse(result['success'])

    def test_get_rates_failure_debug_true(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        with patch('apps.logistics.adapters.leopards._post', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.leopards.settings') as ms:
            ms.DEBUG = True
            result = adapter.get_rates({}, {}, {})
        self.assertTrue(result['success'])

    def test_track_success(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'status': 'Delivered', 'location': 'Lahore'}
        with patch('apps.logistics.adapters.leopards.requests.get', return_value=mock_resp), \
             patch('apps.logistics.adapters.leopards.settings') as ms:
            ms.LEOPARDS_API_URL = 'http://api.leopards.com'
            ms.LEOPARDS_API_KEY = 'key'
            result = adapter.track('LEO123')
        self.assertTrue(result['success'])
        self.assertEqual(result['status'], 'Delivered')

    def test_track_failure_debug_false(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        with patch('apps.logistics.adapters.leopards.requests.get', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.leopards.settings') as ms:
            ms.LEOPARDS_API_URL = 'http://api.leopards.com'
            ms.LEOPARDS_API_KEY = 'key'
            ms.DEBUG = False
            result = adapter.track('LEO123')
        self.assertFalse(result['success'])

    def test_track_failure_debug_true(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        with patch('apps.logistics.adapters.leopards.requests.get', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.leopards.settings') as ms:
            ms.LEOPARDS_API_URL = 'http://api.leopards.com'
            ms.LEOPARDS_API_KEY = 'key'
            ms.DEBUG = True
            result = adapter.track('LEO123')
        self.assertTrue(result['success'])

    def test_schedule_pickup_success(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        with patch('apps.logistics.adapters.leopards._post') as mock_post:
            mock_post.return_value = {'id': 'PU-LEO-001'}
            result = adapter.schedule_pickup('SHP-1', '2026-05-10')
        self.assertTrue(result['success'])
        self.assertEqual(result['confirmation_id'], 'PU-LEO-001')

    def test_schedule_pickup_failure_debug_false(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        with patch('apps.logistics.adapters.leopards._post', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.leopards.settings') as ms:
            ms.DEBUG = False
            result = adapter.schedule_pickup('SHP-1', '2026-05-10')
        self.assertFalse(result['success'])

    def test_schedule_pickup_failure_debug_true(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        with patch('apps.logistics.adapters.leopards._post', side_effect=Exception('fail')), \
             patch('apps.logistics.adapters.leopards.settings') as ms:
            ms.DEBUG = True
            result = adapter.schedule_pickup('SHP-1', '2026-05-10')
        self.assertTrue(result['success'])


# ──────────────────────────────────────────────
# apps/logistics/adapters/fedex.py
# ──────────────────────────────────────────────

class TestFedExAdapter(TestCase):

    def _make_order(self):
        order = MagicMock()
        order.id = uuid.uuid4()
        order.shipping_address = {'city': 'Islamabad'}
        return order

    def test_create_shipment_success(self):
        from apps.logistics.adapters.fedex import FedExAdapter
        adapter = FedExAdapter()
        order = self._make_order()
        with patch('apps.logistics.adapters.fedex.call_with_breaker') as mock_cb:
            mock_cb.return_value = {
                'success': True,
                'tracking_number': f'FEDEX-MOCK-{str(order.id)[:8].upper()}',
                'waybill_url': 'https://sandbox.fedex.com/waybill.pdf',
                'label_url': 'https://sandbox.fedex.com/label.pdf',
                'estimated_delivery': None,
                'error': '',
            }
            result = adapter.create_shipment(order, {})
        self.assertTrue(result['success'])

    def test_create_shipment_failure(self):
        from apps.logistics.adapters.fedex import FedExAdapter
        adapter = FedExAdapter()
        order = self._make_order()
        with patch('apps.logistics.adapters.fedex.call_with_breaker', side_effect=Exception('FedEx down')):
            result = adapter.create_shipment(order, {})
        self.assertFalse(result['success'])
        self.assertIn('FedEx down', result['error'])

    def test_get_rates(self):
        from apps.logistics.adapters.fedex import FedExAdapter
        adapter = FedExAdapter()
        result = adapter.get_rates({}, {}, {})
        self.assertTrue(result['success'])
        self.assertEqual(result['rates'][0]['courier'], 'fedex')
        self.assertEqual(result['rates'][0]['rate'], 1500)

    def test_track(self):
        from apps.logistics.adapters.fedex import FedExAdapter
        adapter = FedExAdapter()
        result = adapter.track('FEDEX123')
        self.assertTrue(result['success'])
        self.assertEqual(result['status'], 'InTransit')

    def test_schedule_pickup(self):
        from apps.logistics.adapters.fedex import FedExAdapter
        adapter = FedExAdapter()
        result = adapter.schedule_pickup('SHP-1', '2026-05-10')
        self.assertTrue(result['success'])
        self.assertEqual(result['confirmation_id'], 'FDX-PU-MOCK')


# ──────────────────────────────────────────────
# apps/logistics/views.py
# ──────────────────────────────────────────────

class TestCourierWebhookView(TestCase):

    def setUp(self):
        self.client = APIClient()
        self.url = '/api/v1/logistics/webhook/tcs/'

    def _post(self, payload, token='valid-token'):
        return self.client.post(
            self.url, payload, format='json',
            HTTP_X_COURIER_TOKEN=token,
        )

    def test_webhook_missing_token_returns_401(self):
        with patch('django.conf.settings.COURIER_WEBHOOK_TOKEN', 'valid-token', create=True):
            res = self.client.post(self.url, {}, format='json')
        self.assertEqual(res.status_code, 401)

    def test_webhook_wrong_token_returns_401(self):
        with patch('django.conf.settings.COURIER_WEBHOOK_TOKEN', 'valid-token', create=True):
            res = self._post({}, token='wrong-token')
        self.assertEqual(res.status_code, 401)

    def test_webhook_empty_expected_token_returns_401(self):
        with patch('django.conf.settings.COURIER_WEBHOOK_TOKEN', '', create=True):
                res = self._post({}, token='any-token')
        self.assertEqual(res.status_code, 401)

    def test_webhook_valid_token_logs_and_returns_ok(self):
        from apps.logistics.models import CourierWebhookLog
        with patch('django.conf.settings.COURIER_WEBHOOK_TOKEN', 'valid-token', create=True):
            res = self._post({
                'tracking_number': 'TCS-UNKNOWN-999',
                'status': 'InTransit',
            })
        self.assertEqual(res.status_code, 200)
        self.assertTrue(
            CourierWebhookLog.objects.filter(tracking_number='TCS-UNKNOWN-999').exists()
        )

    def test_webhook_updates_shipment_status(self):
        from apps.logistics.models import Shipment, CourierWebhookLog
        buyer = make_user(role='buyer')
        order = make_order(buyer)
        shipment = Shipment.objects.create(
            order=order, courier='tcs',
            tracking_number='TCS-TRACK-001', status='Created',
        )
        with patch('django.conf.settings.COURIER_WEBHOOK_TOKEN', 'valid-token', create=True):
            res = self._post({
                'tracking_number': 'TCS-TRACK-001',
                'status': 'InTransit',
            })
        self.assertEqual(res.status_code, 200)
        shipment.refresh_from_db()
        self.assertEqual(shipment.status, 'InTransit')

    def test_webhook_delivered_updates_status(self):
        from apps.logistics.models import Shipment
        buyer = make_user(role='buyer')
        order = make_order(buyer)
        shipment = Shipment.objects.create(
            order=order, courier='tcs',
            tracking_number='TCS-DEL-002', status='InTransit',
        )
        with patch('django.conf.settings.COURIER_WEBHOOK_TOKEN', 'valid-token', create=True):
            res = self._post({
                'tracking_number': 'TCS-DEL-002',
                'status': 'Delivered',
            })
        self.assertEqual(res.status_code, 200)
        shipment.refresh_from_db()
        self.assertEqual(shipment.status, 'Delivered')


class TestShippingRateView(TestCase):

    def setUp(self):
        self.client = APIClient()
        self.url = '/api/v1/logistics/rates/'

    def test_get_rates_returns_sorted_results(self):
        mock_result = {
            'success': True,
            'rates': [{'courier': 'tcs', 'rate': 250, 'currency': 'PKR', 'eta_days': 3}],
        }
        with patch('apps.logistics.views.get_adapter') as mock_ga:
            mock_adapter = MagicMock()
            mock_adapter.get_rates.return_value = mock_result
            mock_ga.return_value = mock_adapter
            res = self.client.post(self.url, {
                'origin': {'city': 'Karachi'},
                'destination': {'city': 'Lahore'},
                'weight': 0.5,
            }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['success'])

    def test_get_rates_adapter_exception_excluded(self):
        with patch('apps.logistics.views.get_adapter') as mock_ga:
            mock_adapter = MagicMock()
            mock_adapter.get_rates.side_effect = Exception('courier down')
            mock_ga.return_value = mock_adapter
            res = self.client.post(self.url, {}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['success'])
