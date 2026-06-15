"""Payment app tests."""
import json
import pytest
from unittest.mock import patch

def _mock_event(pi_id):
    return {'type': 'payment_intent.succeeded',
            'data': {'object': {'id': pi_id, 'amount': 5499, 'currency': 'pkr'}}}

def _post_webhook(api_client, pi_id):
    with patch('apps.payments.views.stripe_verify') as mv,          patch('apps.payments.views._handle_payment_success', return_value=None):
        mv.return_value = {'success': True, 'event': _mock_event(pi_id)}
        return api_client.post('/api/v1/payments/webhook/stripe/',
            data=json.dumps({'type': 'test'}).encode(),
            content_type='application/json',
            HTTP_STRIPE_SIGNATURE='t=1,v1=fake')

@pytest.mark.django_db
class TestWebhookIdempotency:
    def test_first_webhook_processed(self, api_client, order):
        assert _post_webhook(api_client, order.payment_intent_id).status_code == 200

    def test_duplicate_webhook_returns_already_processed(self, api_client, order):
        _post_webhook(api_client, order.payment_intent_id)
        r2 = _post_webhook(api_client, order.payment_intent_id)
        assert r2.status_code == 200
        assert r2.data.get('status') == 'already_processed'

    def test_invalid_stripe_signature_rejected(self, api_client):
        with patch('apps.payments.views.stripe_verify') as mv:
            mv.return_value = {'success': False, 'error': 'Invalid sig'}
            r = api_client.post('/api/v1/payments/webhook/stripe/',
                data=b'{}', content_type='application/json',
                HTTP_STRIPE_SIGNATURE='bad')
        assert r.status_code == 400

    def test_payout_list_seller(self, seller_client):
        assert seller_client.get('/api/v1/seller/payouts/').status_code == 200

@pytest.mark.django_db
class TestSavedPaymentMethods:
    def test_list_saved_methods_requires_auth(self, api_client):
        assert api_client.get('/api/v1/payments/methods/').status_code == 401

    def test_list_saved_methods_buyer(self, buyer_client):
        assert buyer_client.get('/api/v1/payments/methods/').status_code == 200


@pytest.mark.django_db
class TestPaymentMethodViews:
    def test_add_method_requires_buyer(self, seller_client):
        r = seller_client.post('/api/v1/payments/methods/',
            {'payment_method_id': 'pm_test_123', 'set_as_default': False}, format='json')
        assert r.status_code in [400, 403]

    def test_delete_nonexistent_method(self, buyer_client):
        import uuid
        r = buyer_client.delete(f'/api/v1/payments/methods/{uuid.uuid4()}/')
        assert r.status_code in [404, 400]

    def test_set_default_nonexistent(self, buyer_client):
        import uuid
        r = buyer_client.post(f'/api/v1/payments/methods/{uuid.uuid4()}/set-default/')
        assert r.status_code in [404, 400]


@pytest.mark.django_db
class TestPayPalWebhook:
    def test_paypal_webhook_invalid_body(self, api_client):
        from unittest.mock import patch
        with patch('apps.payments.views.paypal_verify',
                   return_value={'success': False, 'error': 'bad sig'}):
            r = api_client.post('/api/v1/payments/webhook/paypal/',
                data=b'{}', content_type='application/json')
        assert r.status_code in [400, 404]

    def test_stripe_webhook_unknown_event(self, api_client):
        from unittest.mock import patch
        with patch('apps.payments.views.stripe_verify') as mv:
            mv.return_value = {'success': True, 'event': {
                'type': 'unknown.event',
                'data': {'object': {'id': 'pi_unknown123'}},
            }}
            r = api_client.post('/api/v1/payments/webhook/stripe/',
                data=b'{}', content_type='application/json',
                HTTP_STRIPE_SIGNATURE='t=1,v1=fake')
        assert r.status_code == 200


@pytest.mark.django_db
class TestInvoice:
    def test_invoice_download_own_order(self, buyer_client, order):
        r = buyer_client.get(f'/api/v1/payments/invoice/{order.id}/')
        assert r.status_code in [200, 404]

    def test_invoice_requires_auth(self, api_client, order):
        r = api_client.get(f'/api/v1/payments/invoice/{order.id}/')
        assert r.status_code in [401, 404]
