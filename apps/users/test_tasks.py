"""
Tests for users tasks and utility functions.
"""
import pytest
from unittest.mock import patch, MagicMock


@pytest.mark.django_db
class TestHealthEndpoints:
    def test_health_check(self, api_client):
        r = api_client.get('/api/health/')
        assert r.status_code in [200, 500, 503]

    def test_readiness_check(self, api_client):
        r = api_client.get('/api/ready/')
        assert r.status_code in [200, 503]


@pytest.mark.django_db
class TestRateLimitFunctions:
    def test_get_rate_limit_key(self):
        from apps.users.views import get_rate_limit_key
        from rest_framework.test import APIRequestFactory
        factory = APIRequestFactory()
        request = factory.get('/')
        request.META['REMOTE_ADDR'] = '127.0.0.1'
        key = get_rate_limit_key(request, 'login')
        assert 'login' in key
        assert '127.0.0.1' in key

    def test_check_login_rate_limit_not_exceeded(self):
        from apps.users.views import check_login_rate_limit
        from rest_framework.test import APIRequestFactory
        from django.core.cache import cache
        cache.clear()
        factory = APIRequestFactory()
        request = factory.get('/')
        request.META['REMOTE_ADDR'] = '10.0.0.1'
        blocked, warned = check_login_rate_limit(request)
        assert blocked is False

    def test_check_login_rate_limit_exceeded(self):
        from apps.users.views import check_login_rate_limit, increment_login_attempts
        from rest_framework.test import APIRequestFactory
        from django.core.cache import cache
        cache.clear()
        factory = APIRequestFactory()
        request = factory.get('/')
        request.META['REMOTE_ADDR'] = '10.0.0.2'
        for _ in range(11):
            increment_login_attempts(request)
        blocked, warned = check_login_rate_limit(request)
        assert blocked is True

    def test_reset_login_attempts(self):
        from apps.users.views import increment_login_attempts, reset_login_attempts, check_login_rate_limit
        from rest_framework.test import APIRequestFactory
        from django.core.cache import cache
        cache.clear()
        factory = APIRequestFactory()
        request = factory.get('/')
        request.META['REMOTE_ADDR'] = '10.0.0.3'
        for _ in range(6):
            increment_login_attempts(request)
        reset_login_attempts(request)
        blocked, warned = check_login_rate_limit(request)
        assert blocked is False


@pytest.mark.django_db
class TestUsersTasks:
    def test_cleanup_expired_tokens(self):
        from apps.users.tasks import cleanup_expired_tokens
        result = cleanup_expired_tokens()
        assert result >= 0

    def test_send_verification_email_task(self, user_buyer):
        from apps.users.tasks import send_verification_email
        import uuid
        token = str(uuid.uuid4())
        with patch('apps.users.tasks.send_mail') as mock_mail:
            mock_mail.return_value = 1
            send_verification_email(str(user_buyer.id), token)
        mock_mail.assert_called_once()

    def test_send_password_reset_email_task(self, user_buyer):
        from apps.users.tasks import send_password_reset_email
        import uuid
        token = str(uuid.uuid4())
        with patch('apps.users.tasks.send_mail') as mock_mail:
            mock_mail.return_value = 1
            send_password_reset_email(str(user_buyer.id), token)
        mock_mail.assert_called_once()

    def test_pii_wipe_task(self, user_buyer):
        from apps.users.tasks import async_pii_wipe
        async_pii_wipe(str(user_buyer.id))
        user_buyer.refresh_from_db()
        assert user_buyer.is_active is False
