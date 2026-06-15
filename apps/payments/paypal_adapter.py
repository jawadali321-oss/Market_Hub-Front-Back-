"""
MarketHub PayPal Adapter.
FIX 6: Access token is cached in Redis for its TTL duration
       (tokens are valid for ~9 hours; previously fetched on every call).
"""
import logging
import requests
from django.conf import settings
from .circuit_breaker import call_with_breaker

logger = logging.getLogger(__name__)

PAYPAL_BASE_URL = {
    'sandbox': 'https://api-m.sandbox.paypal.com',
    'live': 'https://api-m.paypal.com',
}.get(getattr(settings, 'PAYPAL_MODE', 'sandbox'), 'https://api-m.sandbox.paypal.com')

_TOKEN_CACHE_KEY = 'paypal:access_token'


def _get_access_token() -> str:
    """
    Returns a valid PayPal access token.
    Caches in Redis for the token's expires_in duration minus a 60s buffer.
    """
    from django.core.cache import cache
    cached = cache.get(_TOKEN_CACHE_KEY)
    if cached:
        return cached

    resp = requests.post(
        f'{PAYPAL_BASE_URL}/v1/oauth2/token',
        auth=(settings.PAYPAL_CLIENT_ID, settings.PAYPAL_CLIENT_SECRET),
        data={'grant_type': 'client_credentials'},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    token = data['access_token']
    expires_in = int(data.get('expires_in', 32400)) - 60  # buffer
    cache.set(_TOKEN_CACHE_KEY, token, timeout=expires_in)
    return token


def _headers() -> dict:
    return {
        'Authorization': f'Bearer {_get_access_token()}',
        'Content-Type': 'application/json',
    }


def create_order(amount: str, currency: str):
    def _call():
        resp = requests.post(
            f'{PAYPAL_BASE_URL}/v2/checkout/orders',
            headers=_headers(),
            json={
                'intent': 'CAPTURE',
                'purchase_units': [{'amount': {'currency_code': currency, 'value': amount}}],
            },
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()
    try:
        result = call_with_breaker('paypal', _call)
        return {'success': True, 'order': result}
    except Exception as e:
        logger.error(f'PayPal create_order failed: {e}')
        return {'success': False, 'error': str(e)}


def capture_order(order_id: str):
    def _call():
        resp = requests.post(
            f'{PAYPAL_BASE_URL}/v2/checkout/orders/{order_id}/capture',
            headers=_headers(),
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()
    try:
        result = call_with_breaker('paypal', _call)
        return {'success': True, 'capture': result}
    except Exception as e:
        logger.error(f'PayPal capture failed: {e}')
        return {'success': False, 'error': str(e)}


def create_refund(capture_id: str, amount: str = None, currency: str = None):
    def _call():
        body = {}
        if amount and currency:
            body['amount'] = {'value': amount, 'currency_code': currency}
        resp = requests.post(
            f'{PAYPAL_BASE_URL}/v2/payments/captures/{capture_id}/refund',
            headers=_headers(),
            json=body,
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()
    try:
        result = call_with_breaker('paypal', _call)
        return {'success': True, 'refund': result}
    except Exception as e:
        logger.error(f'PayPal refund failed: {e}')
        return {'success': False, 'error': str(e)}


def verify_webhook(headers: dict, body: bytes, webhook_id: str):
    """Verify PayPal webhook signature via PayPal API."""
    try:
        resp = requests.post(
            f'{PAYPAL_BASE_URL}/v1/notifications/verify-webhook-signature',
            headers=_headers(),
            json={
                'auth_algo': headers.get('PAYPAL-AUTH-ALGO', ''),
                'cert_url': headers.get('PAYPAL-CERT-URL', ''),
                'transmission_id': headers.get('PAYPAL-TRANSMISSION-ID', ''),
                'transmission_sig': headers.get('PAYPAL-TRANSMISSION-SIG', ''),
                'transmission_time': headers.get('PAYPAL-TRANSMISSION-TIME', ''),
                'webhook_id': webhook_id,
                'webhook_event': body.decode('utf-8'),
            },
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        if data.get('verification_status') == 'SUCCESS':
            return {'success': True}
        return {'success': False, 'error': 'Signature verification failed'}
    except Exception as e:
        return {'success': False, 'error': str(e)}
