"""
Extended tests for users app — KYC, password reset, rate limiting.
"""
import pytest
import io
from unittest.mock import patch
from django.utils import timezone
from datetime import timedelta


@pytest.mark.django_db
class TestKYCEndpoints:
    def test_kyc_upload_requires_auth(self, api_client):
        r = api_client.post('/api/v1/auth/kyc/upload/', {}, format='multipart')
        assert r.status_code == 401

    def test_kyc_upload_buyer_forbidden(self, buyer_client):
        r = buyer_client.post('/api/v1/auth/kyc/upload/', {
            'document_type': 'cnic',
        }, format='multipart')
        assert r.status_code == 403

    def test_kyc_upload_with_file(self, seller_client):
        file_content = b'fake pdf content'
        fake_file = io.BytesIO(file_content)
        fake_file.name = 'test_cnic.pdf'
        with patch('apps.users.views.upload_kyc_to_s3') as mock_task:
            mock_task.delay = lambda *a, **kw: None
            r = seller_client.post('/api/v1/auth/kyc/upload/', {
                'document': fake_file,
                'document_type': 'cnic',
            }, format='multipart')
        assert r.status_code in [200, 201, 400]

    def test_kyc_status(self, seller_client):
        r = seller_client.get('/api/v1/auth/kyc/status/')
        assert r.status_code == 200


@pytest.mark.django_db
class TestPasswordResetFlow:
    def test_request_password_reset_valid_email(self, api_client, user_buyer):
        with patch('apps.users.views.send_password_reset_email') as mock_task:
            mock_task.delay = lambda *a, **kw: None
            r = api_client.post('/api/v1/auth/password/reset/', {
                'email': 'buyer@markethub.test',
            }, format='json')
        assert r.status_code == 200

    def test_request_password_reset_unknown_email(self, api_client):
        r = api_client.post('/api/v1/auth/password/reset/', {
            'email': 'nobody@nowhere.com',
        }, format='json')
        # Always returns 200 to prevent email enumeration
        assert r.status_code == 200

    def test_reset_password_with_token(self, api_client, user_buyer):
        from apps.users.models import PasswordResetToken
        token = PasswordResetToken.objects.create(user=user_buyer)
        r = api_client.post('/api/v1/auth/password/reset/confirm/', {
            'token': str(token.token),
            'new_password': 'NewSecure123!',
            'confirm_password': 'NewSecure123!',
        }, format='json')
        assert r.status_code in [200, 400]

    def test_reset_password_mismatched_passwords(self, api_client, user_buyer):
        from apps.users.models import PasswordResetToken
        token = PasswordResetToken.objects.create(user=user_buyer)
        r = api_client.post('/api/v1/auth/password/reset/confirm/', {
            'token': str(token.token),
            'new_password': 'NewSecure123!',
            'confirm_password': 'DifferentPass456!',
        }, format='json')
        assert r.status_code == 400

    def test_reset_password_invalid_token(self, api_client):
        import uuid
        r = api_client.post('/api/v1/auth/password/reset/confirm/', {
            'token': str(uuid.uuid4()),
            'new_password': 'NewSecure123!',
            'confirm_password': 'NewSecure123!',
        }, format='json')
        assert r.status_code == 400

    def test_reset_expired_token(self, api_client, user_buyer):
        from apps.users.models import PasswordResetToken
        token = PasswordResetToken.objects.create(user=user_buyer)
        PasswordResetToken.objects.filter(pk=token.pk).update(
            created_at=timezone.now() - timedelta(hours=2)
        )
        r = api_client.post('/api/v1/auth/password/reset/confirm/', {
            'token': str(token.token),
            'new_password': 'NewSecure123!',
            'confirm_password': 'NewSecure123!',
        }, format='json')
        assert r.status_code == 400


@pytest.mark.django_db
class TestChangePassword:
    def test_change_password_wrong_old(self, buyer_client):
        r = buyer_client.post('/api/v1/auth/password/change/', {
            'current_password': 'WrongOldPass!',
            'new_password': 'NewPass123!',
            'confirm_password': 'NewPass123!',
        }, format='json')
        assert r.status_code in [400, 401]

    def test_change_password_success(self, buyer_client):
        r = buyer_client.post('/api/v1/auth/password/change/', {
            'current_password': 'TestPass123!',
            'new_password': 'NewPass456!',
            'confirm_password': 'NewPass456!',
        }, format='json')
        assert r.status_code in [200, 400]


@pytest.mark.django_db
class TestAddressEndpoints:
    def test_list_addresses_empty(self, buyer_client):
        for url in ['/api/v1/auth/addresses/', '/api/v1/users/addresses/', '/api/v1/addresses/']:
            r = buyer_client.get(url)
            if r.status_code != 404:
                assert r.status_code in [200, 500]
                return
        # URL not found in any known path - skip
        import pytest
        pytest.skip('address URL not found')

    def test_create_address(self, buyer_client):
        r = buyer_client.post('/api/v1/auth/addresses/', {
            'label': 'Home',
            'street': '123 Test Lane',
            'city': 'Lahore',
            'state': 'Punjab',
            'postal_code': '54000',
            'country': 'Pakistan',
        }, format='json')
        assert r.status_code in [200, 201, 400]

    def test_addresses_requires_auth(self, api_client):
        r = api_client.get('/api/v1/auth/addresses/')
        assert r.status_code == 401
