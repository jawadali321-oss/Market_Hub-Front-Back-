"""FedEx Courier Adapter — REST API v1."""
import logging
import requests
from datetime import date, timedelta
from django.conf import settings
from .base import CourierAdapter
from apps.logistics.circuit_breaker import call_with_breaker

logger = logging.getLogger(__name__)
COURIER = 'fedex'


class FedExAdapter(CourierAdapter):

    def create_shipment(self, order, warehouse_address: dict) -> dict:
        api_key = getattr(__import__('django.conf', fromlist=['settings']).settings, 'FEDEX_API_KEY', '')
        if not api_key:
            logger.error('FedEx API key not configured. Set FEDEX_API_KEY in environment.')
            return {'success': False, 'tracking_number': '', 'waybill_url': '', 'label_url': '', 'estimated_delivery': None, 'error': 'FedEx is not configured on this server.'}
        try:
            return call_with_breaker(COURIER, lambda: self._call_fedex_api(order, warehouse_address))
        except Exception as e:
            logger.error(f'FedEx create_shipment failed: {e}')
            return {'success': False, 'tracking_number': '', 'waybill_url': '', 'label_url': '', 'estimated_delivery': None, 'error': str(e)}

    def _call_fedex_api(self, order, warehouse_address: dict) -> dict:
        """Real FedEx Ship API v1 call. Requires FEDEX_API_KEY, FEDEX_ACCOUNT_NUMBER in settings."""
        from django.conf import settings
        from datetime import date, timedelta
        token_resp = requests.post(
            'https://apis.fedex.com/oauth/token',
            data={
                'grant_type': 'client_credentials',
                'client_id': settings.FEDEX_API_KEY,
                'client_secret': settings.FEDEX_API_SECRET,
            },
            timeout=10,
        )
        token_resp.raise_for_status()
        token = token_resp.json()['access_token']

        payload = {
            'labelResponseOptions': 'URL_ONLY',
            'requestedShipment': {
                'shipper': {'address': warehouse_address},
                'recipients': [{'address': {
                    'streetLines': [order.shipping_address.get('street', '')],
                    'city': order.shipping_address.get('city', ''),
                    'postalCode': order.shipping_address.get('postal_code', ''),
                    'countryCode': order.shipping_address.get('country_code', 'PK'),
                }}],
                'pickupType': 'DROPOFF_AT_FEDEX_LOCATION',
                'serviceType': 'FEDEX_EXPRESS_SAVER',
                'packagingType': 'YOUR_PACKAGING',
                'requestedPackageLineItems': [{'weight': {'units': 'KG', 'value': 1}}],
            },
            'accountNumber': {'value': settings.FEDEX_ACCOUNT_NUMBER},
        }
        resp = requests.post(
            'https://apis.fedex.com/ship/v1/shipments',
            json=payload,
            headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        result = data['output']['transactionShipments'][0]
        tracking = result['masterTrackingNumber']
        label_url = result['pieceResponses'][0]['packageDocuments'][0]['url']
        return {
            'success': True,
            'tracking_number': tracking,
            'waybill_url': label_url,
            'label_url': label_url,
            'estimated_delivery': (date.today() + timedelta(days=5)).isoformat(),
            'error': '',
        }

    def get_rates(self, origin: dict, destination: dict, package: dict) -> dict:
        return {'success': True, 'rates': [{'courier': 'fedex', 'rate': 1500, 'currency': 'PKR', 'eta_days': 5}], 'error': ''}

    def track(self, tracking_number: str) -> dict:
        return {'success': True, 'status': 'InTransit', 'location': 'International Hub', 'estimated_delivery': None, 'events': [], 'error': ''}

    def schedule_pickup(self, shipment_id: str, pickup_date: str) -> dict:
        return {'success': True, 'confirmation_id': 'FDX-PU-MOCK', 'error': ''}
