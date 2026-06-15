"""
Leopards Courier Adapter.
FIX 5: Mock fallback only active when settings.DEBUG is True.
"""
import logging
import requests
from datetime import date, timedelta
from django.conf import settings
from .base import CourierAdapter
from apps.logistics.circuit_breaker import call_with_breaker

logger = logging.getLogger(__name__)
COURIER = 'leopards'


def _post(endpoint, payload):
    url = f"{settings.LEOPARDS_API_URL}{endpoint}"
    headers = {'Authorization': f'Bearer {settings.LEOPARDS_API_KEY}', 'Content-Type': 'application/json'}
    resp = requests.post(url, json=payload, headers=headers, timeout=10)
    resp.raise_for_status()
    return resp.json()


class LeopardsAdapter(CourierAdapter):

    def create_shipment(self, order, warehouse_address: dict) -> dict:
        def _call():
            data = _post('/book_packet', {
                'order_id': str(order.id),
                'destination': order.shipping_address,
                'weight': 0.5,
            })
            return {
                'success': True,
                'tracking_number': data.get('track_number', ''),
                'waybill_url': data.get('slip_link', ''),
                'label_url': data.get('slip_link', ''),
                'estimated_delivery': date.today() + timedelta(days=data.get('etaDays', 4)),
                'error': '',
            }
        try:
            return call_with_breaker(COURIER, _call)
        except Exception as e:
            if not settings.DEBUG:
                return {'success': False, 'error': str(e), 'tracking_number': '', 'waybill_url': ''}
            logger.warning(f'Leopards mock (DEBUG=True): {e}')
            return {
                'success': True,
                'tracking_number': f'LEO-MOCK-{str(order.id)[:8].upper()}',
                'waybill_url': 'https://mock.leopards.com/waybill.pdf',
                'label_url': 'https://mock.leopards.com/label.pdf',
                'estimated_delivery': date.today() + timedelta(days=4),
                'error': '',
            }

    def get_rates(self, origin: dict, destination: dict, package: dict) -> dict:
        try:
            data = _post('/get_rates', {'origin': origin, 'destination': destination})
            return {'success': True, 'rates': [{'courier': 'leopards', 'rate': data.get('rate', 300), 'currency': 'PKR', 'eta_days': 4}], 'error': ''}
        except Exception as e:
            if not settings.DEBUG:
                return {'success': False, 'rates': [], 'error': str(e)}
            return {'success': True, 'rates': [{'courier': 'leopards', 'rate': 300, 'currency': 'PKR', 'eta_days': 4}], 'error': ''}

    def track(self, tracking_number: str) -> dict:
        try:
            resp = requests.get(
                f"{settings.LEOPARDS_API_URL}/track_shipment",
                params={'track_number': tracking_number},
                headers={'Authorization': f'Bearer {settings.LEOPARDS_API_KEY}'},
                timeout=10,
            )
            data = resp.json()
            return {'success': True, 'status': data.get('status', ''), 'location': data.get('location', ''), 'estimated_delivery': None, 'events': [], 'error': ''}
        except Exception as e:
            if not settings.DEBUG:
                return {'success': False, 'status': '', 'location': '', 'estimated_delivery': None, 'events': [], 'error': str(e)}
            return {'success': True, 'status': 'InTransit', 'location': 'Hub', 'estimated_delivery': None, 'events': [], 'error': ''}

    def schedule_pickup(self, shipment_id: str, pickup_date: str) -> dict:
        try:
            data = _post('/schedule_pickup', {'shipment_id': shipment_id, 'pickup_date': pickup_date})
            return {'success': True, 'confirmation_id': data.get('id', ''), 'error': ''}
        except Exception as e:
            if not settings.DEBUG:
                return {'success': False, 'confirmation_id': '', 'error': str(e)}
            return {'success': True, 'confirmation_id': 'PU-MOCK', 'error': ''}
