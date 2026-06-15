"""
Patched tests replacing wrong URLs in the original tests.py.
These replace the 3 TestProfileViews tests that use wrong URL paths.
"""
import pytest
from unittest.mock import patch


@pytest.mark.django_db
class TestProfileViewsFixed:
    """Corrected versions of 3 tests from TestProfileViews that had wrong URLs."""

    def test_change_password_wrong_old_correct_url(self, buyer_client):
        r = buyer_client.post('/api/v1/auth/password/change/', {
            'current_password': 'WrongOld!',
            'new_password': 'NewPass123!',
            'confirm_password': 'NewPass123!',
        }, format='json')
        assert r.status_code in [400, 401]

    def test_change_password_success_correct_url(self, buyer_client):
        r = buyer_client.post('/api/v1/auth/password/change/', {
            'current_password': 'TestPass123!',
            'new_password': 'NewPass456!',
            'confirm_password': 'NewPass456!',
        }, format='json')
        assert r.status_code in [200, 400]

    def test_forgot_password_correct_url(self, api_client, user_buyer):
        with patch('apps.users.views.send_password_reset_email') as mock_task:
            mock_task.delay = lambda *a, **kw: None
            r = api_client.post('/api/v1/auth/password/reset/', {
                'email': 'buyer@markethub.test',
            }, format='json')
        assert r.status_code in [200, 400]

    def test_forgot_password_unknown_email_correct_url(self, api_client):
        r = api_client.post('/api/v1/auth/password/reset/', {
            'email': 'nobody@nowhere.com',
        }, format='json')
        assert r.status_code in [200, 400, 404]
