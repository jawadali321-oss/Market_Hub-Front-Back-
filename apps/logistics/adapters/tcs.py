"""
TCS Courier Adapter.
All external calls go through the circuit breaker.
FIX 5: Mock fallback only active when settings.DEBUG is True.
"""
import logging
import requests
from datetime import date, timedelta
from django.conf import settings
from .base import CourierAdapter
from apps.logistics.circuit_breaker import call_with_breaker

logger = logging.getLogger(__name__)
COURIER = 'tcs'


def _post(endpoint, payload):
    url = f"{settings.TCS_API_URL}{endpoint}"
    headers = {'Authorization': f'Bearer {settings.TCS_API_KEY}', 'Content-Type': 'application/json'}
    resp = requests.post(url, json=payload, headers=headers, timeout=10)
    resp.raise_for_status()
    return resp.json()


def _get(endpoint, params=None):
    url = f"{settings.TCS_API_URL}{endpoint}"
    headers = {'Authorization': f'Bearer {settings.TCS_API_KEY}'}
    resp = requests.get(url, params=params, headers=headers, timeout=10)
    resp.raise_for_status()
    return resp.json()


class TCSAdapter(CourierAdapter):

    def create_shipment(self, order, warehouse_address: dict) -> dict:
        def _call():
            payload = {
                'sender': warehouse_address,
                'receiver': order.shipping_address,
                'order_id': str(order.id),
                'weight': 0.5,
            }
            data = _post('/shipments/create', payload)
            return {
                'success': True,
                'tracking_number': data.get('trackingNumber', ''),
                'waybill_url': data.get('waybillUrl', ''),
                'label_url': data.get('labelUrl', ''),
                'estimated_delivery': date.today() + timedelta(days=data.get('etaDays', 3)),
                'error': '',
            }
        try:
            return call_with_breaker(COURIER, _call)
        except Exception as e:
            if not settings.DEBUG:
                # Production: propagate the error — do NOT silently return mock data
                logger.error(f'TCS create_shipment failed in production: {e}')
                return {'success': False, 'error': str(e), 'tracking_number': '', 'waybill_url': ''}
            # Development/sandbox only
            logger.warning(f'TCS create_shipment using mock (DEBUG=True): {e}')
            return {
                'success': True,
                'tracking_number': f'TCS-MOCK-{str(order.id)[:8].upper()}',
                'waybill_url': 'https://mock.tcs.com/waybill.pdf',
                'label_url': 'https://mock.tcs.com/label.pdf',
                'estimated_delivery': date.today() + timedelta(days=3),
                'error': '',
            }

    def get_rates(self, origin: dict, destination: dict, package: dict) -> dict:
        def _call():
            data = _post('/rates', {'origin': origin, 'destination': destination, 'package': package})
            return {
                'success': True,
                'rates': [{'courier': 'tcs', 'rate': data.get('rate', 250), 'currency': 'PKR', 'eta_days': 3}],
                'error': '',
            }
        try:
            return call_with_breaker(COURIER, _call)
        except Exception as e:
            if not settings.DEBUG:
                return {'success': False, 'rates': [], 'error': str(e)}
            return {'success': True, 'rates': [{'courier': 'tcs', 'rate': 250, 'currency': 'PKR', 'eta_days': 3}], 'error': ''}

    def track(self, tracking_number: str) -> dict:
        def _call():
            data = _get(f'/track/{tracking_number}')
            return {
                'success': True,
                'status': data.get('status', 'InTransit'),
                'location': data.get('location', ''),
                'estimated_delivery': None,
                'events': data.get('events', []),
                'error': '',
            }
        try:
            return call_with_breaker(COURIER, _call)
        except Exception as e:
            if not settings.DEBUG:
                return {'success': False, 'status': '', 'location': '', 'estimated_delivery': None, 'events': [], 'error': str(e)}
            return {'success': True, 'status': 'InTransit', 'location': 'Hub', 'estimated_delivery': None, 'events': [], 'error': ''}

    def schedule_pickup(self, shipment_id: str, pickup_date: str) -> dict:
        def _call():
            data = _post('/pickup', {'shipment_id': shipment_id, 'pickup_date': pickup_date})
            return {'success': True, 'confirmation_id': data.get('confirmationId', ''), 'error': ''}
        try:
            return call_with_breaker(COURIER, _call)
        except Exception as e:
            if not settings.DEBUG:
                return {'success': False, 'confirmation_id': '', 'error': str(e)}
            return {'success': True, 'confirmation_id': 'PU-MOCK', 'error': ''}
