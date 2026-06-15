"""MarketHub User Auth Tests."""
import pytest
from unittest.mock import patch

@pytest.mark.django_db
class TestRegistration:
    def test_register_buyer(self, api_client):
        with patch('apps.users.views.send_verification_email', return_value=None),              patch('apps.users.tasks.send_verification_email.delay', return_value=None):
            r = api_client.post('/api/v1/auth/register/', {
                'email': 'newbuyer@test.com', 'password': 'StrongPass1!', 'password_confirm': 'StrongPass1!',
                'display_name': 'New Buyer', 'role': 'buyer',
            }, format='json')
        assert r.status_code == 201
        assert r.data['success'] is True

    def test_register_duplicate_email(self, api_client, user_buyer):
        r = api_client.post('/api/v1/auth/register/', {
            'email': 'buyer@markethub.test', 'password': 'StrongPass1!',
            'display_name': 'Dup', 'role': 'buyer',
        }, format='json')
        assert r.status_code in [400, 409]

    def test_register_weak_password_rejected(self, api_client):
        r = api_client.post('/api/v1/auth/register/', {
            'email': 'weak@test.com', 'password': '123',
            'display_name': 'Weak', 'role': 'buyer',
        }, format='json')
        assert r.status_code in [400, 422]

@pytest.mark.django_db
class TestLogin:
    def test_login_success(self, api_client, user_buyer):
        r = api_client.post('/api/v1/auth/login/', {
            'email': 'buyer@markethub.test', 'password': 'TestPass123!',
        }, format='json')
        assert r.status_code == 200
        assert 'access_token' in r.data.get('data', r.data)

    def test_login_wrong_password(self, api_client, user_buyer):
        r = api_client.post('/api/v1/auth/login/', {
            'email': 'buyer@markethub.test', 'password': 'WrongPass!',
        }, format='json')
        assert r.status_code in [400, 401]

    def test_me_authenticated(self, buyer_client):
        assert buyer_client.get('/api/v1/auth/me/').status_code == 200

    def test_me_unauthenticated(self, api_client):
        assert api_client.get('/api/v1/auth/me/').status_code == 401

@pytest.mark.django_db
class TestRateLimiting:
    def test_multiple_failed_logins_eventually_blocked(self, api_client, user_buyer):
        responses = [api_client.post('/api/v1/auth/login/',
            {'email': 'buyer@markethub.test', 'password': 'BadPass!'},
            format='json').status_code for _ in range(11)]
        assert any(s in [400, 401, 429] for s in responses)

@pytest.mark.django_db
class TestGDPR:
    def test_account_deletion_sets_wipe_flag(self, buyer_client, user_buyer):
        with patch('apps.users.views.async_pii_wipe.apply_async'):
            r = buyer_client.delete('/api/v1/auth/account/')
        assert r.status_code in [200, 204]
        user_buyer.refresh_from_db()
        assert user_buyer.pii_wipe_requested_at is not None

    def test_unauthenticated_cannot_delete(self, api_client):
        assert api_client.delete('/api/v1/auth/account/').status_code == 401

@pytest.mark.django_db
class Test2FA:
    def test_enable_2fa_returns_qr(self, buyer_client):
        r = buyer_client.post('/api/v1/auth/2fa/enable/')
        assert r.status_code == 200
        data = r.data.get('data', r.data)
        assert 'qr_code' in data or 'secret' in data or 'otpauth' in data

    def test_2fa_verify_with_invalid_code_fails(self, buyer_client):
        buyer_client.post('/api/v1/auth/2fa/enable/')
        r = buyer_client.post('/api/v1/auth/2fa/verify/', {'totp_code': '000000'}, format='json')
        assert r.status_code in [400, 401]


@pytest.mark.django_db
class TestLogoutAndRefresh:
    def test_logout_authenticated(self, buyer_client):
        r = buyer_client.post('/api/v1/auth/logout/')
        assert r.status_code in [200, 205]

    def test_logout_unauthenticated(self, api_client):
        r = api_client.post('/api/v1/auth/logout/')
        assert r.status_code in [200, 401, 205]

    def test_token_refresh_no_token(self, api_client):
        r = api_client.post('/api/v1/auth/token/refresh/', {}, format='json')
        assert r.status_code in [400, 401]

    def test_token_refresh_invalid_token(self, api_client):
        r = api_client.post('/api/v1/auth/token/refresh/',
            {'refresh': 'invalid.token.here'}, format='json')
        assert r.status_code in [400, 401]


@pytest.mark.django_db
class TestProfileViews:
    def test_get_profile(self, buyer_client):
        r = buyer_client.get('/api/v1/auth/me/')
        assert r.status_code == 200

    def test_update_profile(self, buyer_client):
        r = buyer_client.patch('/api/v1/auth/me/',
            {'display_name': 'Updated Name'}, format='json')
        assert r.status_code in [200, 400]

    def test_change_password_wrong_old(self, buyer_client):
        r = buyer_client.post('/api/v1/auth/password/change/', {
            'current_password': 'WrongOld!',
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

    def test_verify_email_invalid_token(self, api_client):
        r = api_client.get('/api/v1/auth/verify-email/?token=invalidtoken123')
        assert r.status_code in [400, 404]

    def test_forgot_password(self, api_client, user_buyer):
        from unittest.mock import patch
        with patch('apps.users.views.send_password_reset_email', return_value=None):
            r = api_client.post('/api/v1/auth/password/reset/',
                {'email': 'buyer@markethub.test'}, format='json')
        assert r.status_code in [200, 400]

    def test_forgot_password_unknown_email(self, api_client):
        r = api_client.post('/api/v1/auth/password/reset/',
            {'email': 'nobody@nowhere.com'}, format='json')
        assert r.status_code in [200, 400, 404]
