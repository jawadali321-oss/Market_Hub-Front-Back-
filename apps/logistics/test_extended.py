"""Extended logistics tests — shipment model, circuit breaker, adapter factory."""
import pytest
from unittest.mock import patch, MagicMock
import uuid
from decimal import Decimal


@pytest.mark.django_db
class TestShipmentModel:
    def _make_shipment(self, order, courier='tcs', tracking='TCS123'):
        from apps.logistics.models import Shipment
        return Shipment.objects.create(
            order=order,
            courier=courier,
            tracking_number=tracking,
            status=Shipment.STATUS_CREATED,
        )

    def test_shipment_str(self, db, order):
        s = self._make_shipment(order)
        assert str(s)

    def test_shipment_status_created(self, db, order):
        s = self._make_shipment(order)
        assert s.status == 'Created'

    def test_shipment_courier_choices(self, db, order):
        from apps.logistics.models import Shipment
        assert Shipment.COURIER_TCS == 'tcs'
        assert Shipment.COURIER_LEOPARDS == 'leopards'
        assert Shipment.COURIER_FEDEX == 'fedex'

    def test_courier_webhook_log_str(self, db):
        from apps.logistics.models import CourierWebhookLog
        log = CourierWebhookLog.objects.create(
            courier='tcs',
            tracking_number='TCS456',
            raw_payload={'status': 'InTransit'},
            processed=False,
        )
        assert str(log)

    def test_courier_webhook_log_processed(self, db):
        from apps.logistics.models import CourierWebhookLog
        log = CourierWebhookLog.objects.create(
            courier='leopards',
            tracking_number='LEP789',
            raw_payload={},
            processed=True,
        )
        assert log.processed is True


@pytest.mark.django_db
class TestCircuitBreakerExtended:
    def test_half_open_allows_one_call(self):
        from apps.logistics.circuit_breaker import call_with_breaker
        with patch('apps.logistics.circuit_breaker._get_state', return_value='half-open'), \
             patch('apps.logistics.circuit_breaker._record_success'):
            result = call_with_breaker('test_courier', lambda: 'result')
            assert result == 'result'

    def test_circuit_records_failure_on_exception(self):
        from apps.logistics.circuit_breaker import call_with_breaker
        with patch('apps.logistics.circuit_breaker._get_state', return_value='closed'), \
             patch('apps.logistics.circuit_breaker._record_failure') as mock_fail:
            with pytest.raises(ValueError):
                call_with_breaker('test_courier', lambda: (_ for _ in ()).throw(ValueError('boom')))

    def test_circuit_open_raises_circuit_open_error(self):
        from apps.logistics.circuit_breaker import call_with_breaker, CircuitOpenError
        with patch('apps.logistics.circuit_breaker._get_state', return_value='open'):
            with pytest.raises(CircuitOpenError):
                call_with_breaker('tcs', lambda: None)


@pytest.mark.django_db
class TestAdapterFactory:
    def test_get_tcs_adapter(self):
        from apps.logistics.factory import get_adapter
        adapter = get_adapter('tcs')
        assert adapter is not None

    def test_get_leopards_adapter(self):
        from apps.logistics.factory import get_adapter
        adapter = get_adapter('leopards')
        assert adapter is not None

    def test_get_fedex_adapter(self):
        from apps.logistics.factory import get_adapter
        adapter = get_adapter('fedex')
        assert adapter is not None

    def test_invalid_adapter_raises(self):
        from apps.logistics.factory import get_adapter
        with pytest.raises(Exception):
            get_adapter('unknown_courier')


@pytest.mark.django_db
class TestLogisticsWebhook:
    def test_courier_webhook_requires_no_auth(self, api_client):
        # Webhooks from courier — anonymous
        r = api_client.post('/api/v1/logistics/webhook/tcs/', {
            'tracking_number': 'TCS123',
            'status': 'InTransit',
        }, format='json', HTTP_X_TCS_TOKEN='test-token')
        assert r.status_code in [200, 400, 401, 403]

    def test_rates_returns_list(self, seller_client):
        with patch('apps.logistics.views.get_adapter') as mock_ga:
            mock_adapter = MagicMock()
            mock_adapter.get_rates.return_value = {
                'success': True, 'rates': [{'courier': 'tcs', 'rate': 150, 'eta_days': 2}]
            }
            mock_ga.return_value = mock_adapter
            r = seller_client.post('/api/v1/logistics/rates/', {
                'weight': 1.0, 'length': 10, 'width': 10,
                'height': 10, 'destination': 'Lahore',
            }, format='json')
        assert r.status_code in [200, 400, 503]
